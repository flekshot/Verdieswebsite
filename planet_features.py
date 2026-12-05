"""LEAD-022/026: planet-global cooldowns and physical, dated feature effects.

No guessed unit counts, routes, resurrection or timer-only capture. Administrative
records describe physical facts; each operation is atomic through engine/store.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from secrets import token_hex

SIDES=("republic","cis")
NEUTRALS=("mandalore","toydaria","nal-hutta","ord-mantell")
SPECS={
 "ord-cestus":[("hospital","Тыловой госпиталь",72),("evacuation","Эвакуационная служба",72)],
 "orto-plutonia":[("watch","Полярный дозор",24),("ice","Подготовленный ледяной рубеж",72)],
 "abafar":[("fuel","Аварийный топливный резерв",72),("transport","Топливное обеспечение рейса",72)],
 "ukio":[("income","Аграрный доход +1 ОР",48),("stabilize","Местная стабилизация за 2 ОР",72)],
 "molavar":[("discount","Группа дешевле на 3 ОР",72),("fast_departure","Ускоренный первый участок",72)],
 "rodia":[("recon","Бесплатная разведка",72),("security","Защита от первой платной диверсии",72)],
 "christophsis":[("heavy","Фактическое тяжёлое подкрепление",24),("orbital_deny","Городской щит: один наземный бой",72)],
 "ryloth":[("resistance","Местное сопротивление",72),("withdraw","Скрытый отвод гарнизона",72)],
 "hypori":[("discount","Группа I КНС дешевле на 5 ОР",48),("repair","Ускоренный лёгкий ремонт",72)],
 "geonosis":[("shield","Дополнительный обычный щит КНС",0),("support_discount","Местная поддержка за 4 ОР",72)],
 "mandalore":[("reinforcement","Временное оборонительное подразделение",72),("aura","Защита двух соседних миров",24)],
 "toydaria":[("income","Торговый доход +2 ОР",48),("supply","Резерв одного соседнего мира",0)],
 "nal-hutta":[("sabotage","Бесплатная диверсия",72),("surveillance","Два последующих разведснимка",0)],
 "ord-mantell":[("armor","Временная бронетехника",72),("repair","Бесплатный ремонт одной машины",72)],
}

def require(ok,message):
    if not ok:raise ValueError(message)

def instant(value):
    if isinstance(value,datetime):return value.astimezone(timezone.utc)
    try:
        value=datetime.fromisoformat(value.replace("Z","+00:00"))
        require(value.tzinfo is not None,"Укажите часовой пояс времени.")
        return value.astimezone(timezone.utc)
    except (ValueError,TypeError,AttributeError):raise ValueError("Укажите дату и время с часовым поясом.") from None

def stamp(at):return instant(at).isoformat()
def ident():return token_hex(8)

def ensure(s):
    m=s.setdefault("features",{})
    for k in ("cooldowns","config","assets","routes","permits","periodic"):m.setdefault(k,{})
    for k in ("tasks","events","dues","observations"):m.setdefault(k,[])
    m.setdefault("occupationPriority",[])
    return m

def world(s,pid):
    p=next((x for x in s["planets"] if x["id"]==pid),None)
    require(p is not None,"Неизвестный мир.");return p

def event(s,pid,side,text,at,ref=None):
    ensure(s)["events"].append({"id":ident(),"planet":pid,"side":side,"text":text,"at":stamp(at),"ref":ref})

def agreement(s,pid,at):
    return next((a for a in reversed(s.get("strategy",{}).get("agreements",[]))
        if a["planet"]==pid and a.get("status")!="ended" and a.get("startAt") and
        instant(a["startAt"])<=instant(at)<instant(a["expiresAt"])),None)

def sync_transit(s,at):
    permits=s.get("features",{}).get("permits",{})
    for p in s.get("planets",[]):
        if p.get("originalOwner")!="neutral":continue
        sides=[side for side,row in permits.get(p["id"],{}).items() if row.get("enabled")]
        a=agreement(s,p["id"],at)
        if a and a["side"] not in sides:sides.append(a["side"])
        p["transitSides"]=sides if p["owner"]=="neutral" else []

def occupation_count(s):
    return sum(p.get("originalOwner")=="neutral" and p["owner"]=="republic" and
        all(o["owner"]=="republic" for o in p["stages"]) for p in s["planets"])

def agreement_price(s,side):return 5+2*occupation_count(s) if side=="republic" else 5

def development_status(s,pid,at):
    """LEAD-031: full 24-hour periods from confirmed full conquest; no default N."""
    p=world(s,pid)
    if pid not in NEUTRALS or p.get("owner")=="neutral":
        return {"status":"not_required","requiredDays":None,"readyAt":None,"ready":True}
    days=3 if s.get("rulesSchema")=="3.0" else s.get("features",{}).get("config",{}).get(pid,{}).get("developmentDays")
    start=p.get("capturedAt")
    result={"status":"unconfigured","requiredDays":days,"startedAt":start,"readyAt":None,"ready":False,
            "reason":"Срок освоения не задан"}
    if type(days) is not int or days<=0:return result
    if not start or not all(o["owner"]==p["owner"] for o in p["stages"]):
        return {**result,"status":"control_unconfirmed","reason":"Нет подтверждённого времени полного контроля"}
    due=instant(start)+timedelta(days=days)
    ready=instant(at)>=due
    return {**result,"status":"completed" if ready else "developing","ready":ready,"readyAt":stamp(due),
            "completedDays":min(days,max(0,int((instant(at)-instant(start)).total_seconds()//86400))),
            "reason":None if ready else "Не завершены полные сутки освоения после захвата"}

def access(s,pid,side,at):
    if not any(p["id"]==pid for p in s.get("planets",[])):return False
    p=world(s,pid)
    if side not in SIDES:return False
    held=p["owner"]==side and (pid not in NEUTRALS or all(o["owner"]==side for o in p["stages"]))
    a=agreement(s,pid,at)
    granted=p["owner"]=="neutral" and a and a["side"]==side
    if not (held or granted):return False
    i=p.get("productionIndex")
    if i is None:return False
    obj=p["stages"][i]
    good=bool(obj["working"] and obj["owner"]==(side if held else "neutral") and not obj.get("destroyed") and p.get("restored") and p.get("supplied") and not p.get("blocked"))
    if pid in NEUTRALS:
        good=good and p.get("stability",0)>=2 and not p.get("occupationUnpaid")
        if held:good=good and development_status(s,pid,at)["ready"]
    if pid in ("ord-cestus","orto-plutonia","abafar") and side!="republic":return False
    return bool(good)

def beneficiary(s,pid,at):
    p=world(s,pid)
    if p["owner"] in SIDES:return p["owner"]
    a=agreement(s,pid,at)
    return a["side"] if a else None

def ready(s,pid,effect,at):
    row=s.get("features",{}).get("cooldowns",{}).get(pid+"/"+effect)
    return not row or instant(at)>=instant(row["nextAt"])

def consume(s,pid,effect,at,ref):
    hours=next((h for k,_,h in SPECS[pid] if k==effect),None)
    require(hours is not None,"Неизвестная особенность.")
    require(ready(s,pid,effect,at),"Перезарядка этой особенности ещё не завершена.")
    ensure(s)["cooldowns"][pid+"/"+effect]={"lastAt":stamp(at),"nextAt":stamp(instant(at)+timedelta(hours=hours)),"ref":ref}

def debit(s,side,amount,reason,ref):
    from engine import movement
    movement(s,side,-amount,reason,ref,private=True)
    if amount:s["ledger"][-1]["scope"]=side

def settle_upkeep(s,at):
    from engine import movement
    m=ensure(s);day=stamp(at)
    held=[p for p in s["planets"] if p.get("originalOwner")=="neutral" and p["owner"]=="republic"]
    priority=m["occupationPriority"]
    held.sort(key=lambda p:(priority.index(p["id"]) if p["id"] in priority else len(priority),p.get("capturedAt",""),p["name"]))
    for p in held:
        key=day+"/"+p["id"]
        if any(x["id"]==key for x in m["dues"]):continue
        row={"id":key,"planet":p["id"],"at":day,"amount":1,"paid":False}
        try:
            movement(s,"republic",-1,"Гражданская администрация · "+p["name"],key,True,at=at)
            row["paid"]=True;p["occupationPaidAt"]=day
        except ValueError:pass
        m["dues"].append(row)
        p["occupationUnpaid"]=any(x["planet"]==p["id"] and not x["paid"] for x in m["dues"])

def pay_arrears(s,pid,at):
    p=world(s,pid);require(p["owner"]=="republic" and pid in NEUTRALS,"Нет республиканской оккупационной администрации.")
    unpaid=[x for x in ensure(s)["dues"] if x["planet"]==pid and not x["paid"]]
    require(unpaid,"Неоплаченных суток нет.")
    debit(s,"republic",len(unpaid),"Оплата гражданской администрации · "+p["name"],pid)
    for row in unpaid:row.update(paid=True,paidAt=stamp(at))
    p["occupationUnpaid"]=False

def edge_key(a,b):return "|".join(sorted((a,b)))

def route_hours(s,route,side,*,military=True):
    from engine import allowed_transit
    require(isinstance(route,list) and route and all(isinstance(p,str) for p in route),"Укажите фактический маршрут.")
    require(len(route)==len(set(route)),"Маршрут не должен содержать циклы.")
    edges={frozenset(e) for e in s["edges"]};blocked={frozenset(e) for e in s["blockedEdges"]}
    hours=0
    for n,pid in enumerate(route):
        p=world(s,pid);require(not p.get("blocked"),"Маршрут перекрыт блокадой.")
        require(allowed_transit(p,side),"Нет подтверждённого права прохода через "+p["name"]+".")
        if n:
            edge=frozenset(route[n-1:n+1]);require(edge in edges and edge not in blocked,"Участок маршрута отсутствует или закрыт.")
            value=ensure(s)["routes"].get(edge_key(route[n-1],pid))
            require(value and isinstance(value.get("hours"),(int,float)) and value["hours"]>0,"Время конкретного участка маршрута ещё не задано.")
            hours+=value["hours"]
    return hours

def feature_route(s,origin,destination,side):
    from heapq import heappop, heappush
    from engine import neighbors
    require(isinstance(destination,str) and destination,"Выберите систему назначения.")
    route_hours(s,[origin],side)
    queue=[(0,[origin])];visited=set()
    while queue:
        cost,path=heappop(queue);current=path[-1]
        if current==destination:return path
        if current in visited:continue
        visited.add(current)
        for nxt in sorted(set(neighbors(s,current))-visited):
            try:hours=route_hours(s,[current,nxt],side)
            except ValueError:continue
            heappush(queue,(cost+hours,path+[nxt]))
    raise ValueError("Нет открытого подтверждённого маршрута к выбранной системе.")

def asset(s,aid):
    a=ensure(s)["assets"].get(aid);require(a is not None,"Нужна зарегистрированная физическая единица.")
    require(a.get("surviving",True) and not a.get("lost"),"Уничтоженный, погибший или потерянный объект нельзя восстановить.")
    return a

def available_asset(s,aid,side,location=None):
    a=asset(s,aid)
    require(a["side"]==side and not a.get("inBattle") and not a.get("task") and not a.get("consumed"),"Единица другой стороны, занята, уже израсходована или участвует в бою.")
    require(not any(o.get("asset")==aid and o.get("category")=="repair" and o.get("status") not in ("completed","lost","withdrawn","cancelled","failed")
        for o in s.get("commerce",{}).get("orders",[])),"Эта же физическая единица уже занята оплаченной ремонтной услугой.")
    if location:require(a["planet"]==location,"Единица должна фактически прибыть к месту услуги.")
    return a

def power_reserve(s,a,task_id,at):
    recipient=a.get("recipient")
    require(recipient,"Укажите существующего получателя и восстановимый прирост мощности.")
    delta=a.get("powerDelta")
    require(isinstance(delta,(int,float)) and not isinstance(delta,bool) and delta>=0,"Прирост мощности не утверждён.")
    import formations
    formations.guard(s,recipient,delta,slots=0,at=at)
    formations.reserve(s,recipient,delta,0,task_id,at=at,physicalIds=[a["id"]])

def new_task(s,pid,effect,side,at,**kwargs):
    row={"id":ident(),"planet":pid,"effect":effect,"side":side,"status":"active","at":stamp(at),"progressHours":0,**kwargs}
    ensure(s)["tasks"].append(row);return row

def _register_feature_repair(s,t,at):
    """Keep the existing task and its credited history in the shared material engine."""
    import commerce,industry
    unit=ensure(s)["assets"].get(t.get("asset"),{})
    point=t.get("repairPoint") or unit.get("repairPoint")
    passport=s.get("commerce",{}).get("repairPoints",{}).get(point,{})
    queue=commerce.repair_queue(s,point) if point else None
    if point:t["repairPoint"]=point
    t.setdefault("requiredSeconds",float(t.get("hours",24))*3600)
    t.setdefault("workSeconds",float(t.get("progressHours",0))*3600)
    t.setdefault("startedAt",t.get("at",stamp(at)))
    industry.register_work(s,t,queue=queue or "unconfirmed-feature:"+t["id"],
        kind="feature_"+t["effect"],accelerated=passport.get("domain")=="ground",
        engineer=False,materials=3,at=at,source="features")

def work_condition(s,t,at):
    """Physical feature repair shares the same position as ordinary paid repair."""
    import commerce,installations
    unit=ensure(s)["assets"].get(t.get("asset"))
    if not unit or unit.get("lost") or not unit.get("surviving",True):
        return "Реальная единица утрачена; погибших и уничтоженное восстановить нельзя."
    if unit.get("side")!=t.get("side") or unit.get("planet")!=t.get("planet") or unit.get("task")!=t["id"]:
        return "Уцелевшая единица должна оставаться у своей фактической ремонтной позиции."
    if unit.get("inBattle"):return "Ремонтируемая единица участвует в бою."
    point=t.get("repairPoint")
    passport=s.get("commerce",{}).get("repairPoints",{}).get(point,{})
    if not passport:return "Подтвердите паспорт фактической ремонтной позиции и repairPoint единицы."
    if t["effect"]=="hospital" and passport.get("domain")!="ground":
        return "Нужен подтверждённый паспорт наземной госпитальной позиции; медицинская станция не считается наземным объектом автоматически."
    p=world(s,t["planet"]);side=t["side"]
    held=p.get("owner")==side and all(o.get("owner")==side for o in p.get("stages",[]))
    treaty=agreement(s,p["id"],at)
    granted=p.get("owner")=="neutral" and treaty and treaty.get("side")==side
    if not (held or granted):return "Утрачено право на планетарную ремонтную особенность."
    if p["id"]=="ord-mantell" and t["effect"]=="repair" and installations._blocked(s,p["id"],side,at):
        return "Блокада Орд-Мантелла приостанавливает бесплатный ремонт мастерской."
    reason=commerce.repair_point_condition(s,point,side,t["planet"],unit.get("kind"),at,neutral_agreement=bool(granted))
    if reason:return reason
    if p["id"] in NEUTRALS:
        if p.get("stability",0)<2 or p.get("occupationUnpaid"):
            return "Планетарная услуга ждёт допустимой стабильности и оплаченного содержания администрации."
        if held and not development_status(s,p["id"],at)["ready"]:
            return "Не завершены 72 часа освоения исходного нейтрального мира."
    index=p.get("productionIndex")
    obj=p.get("stages",[])[index] if type(index) is int and 0<=index<len(p.get("stages",[])) else {}
    if not p.get("restored") or obj.get("working") is not True or obj.get("destroyed"):
        return "Профильный госпиталь или мастерская не работает."
    if passport.get("domain")!="ground" and not access(s,p["id"],side,at):
        return "Орбитальная ремонтная позиция недоступна."
    return None

def complete_material_work(s,t,at):
    """Commit the old physical recovery once, only after real material work."""
    if t.get("status") in ("done","lost","cancelled"):return
    reason=work_condition(s,t,at)
    if reason:
        t.update(status="paused",pauseReason=reason,workRate=0)
        return
    import formations
    if not formations.arrive(s,t["id"],at=at):
        t.update(status="paused",workRate=0,pauseReason="Фактический получатель пока не может принять восстановленный состав.")
        return
    unit=ensure(s)["assets"][t["asset"]]
    unit.update(damaged=False,wounded=False,unavailable=False,task=None)
    t.update(status="done",finishedAt=stamp(at),completedAt=stamp(at),workRate=0,
        progressHours=t.get("workSeconds",0)/3600)
    t.pop("pauseReason",None)
    linked=s.get("commerce",{}).get("assets",{}).get(unit["id"])
    if linked:linked.update(damaged=False,featureTask=None,repairedAt=stamp(at))

def battle(s,operation):
    collections=(("combat",s.get("combat",{}).get("battles",{}).values()),
        ("operation",s.get("operations",[])),("frontline",s.get("frontline",{}).get("threats",[])),
        ("group",s.get("strategy",{}).get("groups",[])),("council",s.get("council",{}).get("actions",[])))
    for source,rows in collections:
        for row in rows:
            if row["id"]==operation:
                require(row.get("status") not in ("done","resolved","closed","cancelled","completed","lost","withdrawn","failed"),"Боевой эпизод уже завершён.")
                if source=="combat":require(row.get("status")=="active","Нужен фактически начавшийся боевой контакт.")
                if source=="operation":
                    require(row.get("kind") in ("assault","space","defense","sabotage") and row.get("status") in ("published","active"),"Нужен существующий опубликованный боевой эпизод.")
                if source=="council":
                    unit=s.get("council",{}).get("units",{}).get(row.get("unit"),{})
                    require(row.get("autonomous") and row.get("action")=="attack" and row.get("status")=="confirmed"
                        and unit.get("inBattle")==row["id"] and unit.get("planet")==row.get("planet"),
                        "Нужна фактически начавшаяся самостоятельная атака существующего соединения.")
                domain="orbit" if row.get("kind")=="space" or row.get("domain")=="orbit" or row.get("stage")==0 else "ground"
                return {**row,"domain":domain,"battleSource":source}
    raise ValueError("Укажите существующий предстоящий боевой эпизод.")


def bind_battles(s,at):
    """Bind physical neutral support to its recipient's first actual battle.

    Merely sharing a planet is not evidence of participation. Other defensive
    participation is explicitly recorded by feature_task/battle_start.
    """
    for t in s.get("features",{}).get("tasks",[]):
        if t.get("effect") not in ("reinforcement","armor") or t.get("status")!="arrived" or t.get("operation"):
            continue
        reservation=s.get("formations",{}).get("reservations",{}).get(t["id"],{})
        recipient=reservation.get("recipient",t.get("recipient"))
        unit=s.get("council",{}).get("units",{}).get(recipient,{})
        aid=unit.get("inBattle")
        if not aid:continue
        try:b=battle(s,aid)
        except ValueError:continue
        physical=s.get("features",{}).get("assets",{}).get(t.get("asset"),{})
        participates=(b["battleSource"]=="council" and b.get("unit")==recipient or
            b["battleSource"]=="combat" and any(p.get("unit")==recipient for p in b.get("participants",[])))
        if not participates or b["domain"]!="ground" or physical.get("planet")!=b["planet"]:
            continue
        if physical.get("lost") or not physical.get("surviving",True):continue
        start=max(instant(b.get("startedAt",b.get("at"))),instant(t["arrivedAt"]))
        if start>instant(at) or start>=instant(t["expiresAt"]):continue
        t.update(recipient=recipient,operation=aid,battleStartedAt=stamp(start),battleBinding="recipient-"+b["battleSource"])
        physical["inBattle"]=aid

def begin_use(s,a,at):
    pid=a.get("planet");require(pid in SPECS,"Выберите мир.")
    effect=a.get("effect");require(effect in [x[0] for x in SPECS[pid]],"Выберите особенность.")
    side=a.get("side") or beneficiary(s,pid,at)
    require(access(s,pid,side,at),"Нужны законное владение/соглашение, работающий профильный объект, снабжение и допустимая стабильность.")
    require(ready(s,pid,effect,at),"Особенность ещё на перезарядке.")
    p=world(s,pid);m=ensure(s)
    reason=a.get("reason");require(isinstance(reason,str) and reason.strip(),"Запишите основание и фактические условия применения.")
    if effect in ("hospital","repair"):
        unit=available_asset(s,a.get("asset"),side,pid)
        require(unit.get("wounded") if effect=="hospital" else unit.get("damaged"),"Нет живых раненых или ремонтопригодного повреждения.")
        require(unit["kind"]=="infantry" if effect=="hospital" else unit["kind"] in ("light","heavy","air"),"Тип единицы не подходит услуге.")
        if pid=="hypori":require(unit["kind"]=="light","Ускорение Хайпори относится только к одной лёгкой машине.")
        require(not any(t["planet"]==pid and t["effect"] in ("hospital","repair") and t["status"] in ("active","paused") for t in m["tasks"]),"Ремонтная позиция уже занята.")
        point=a.get("repairPoint") or unit.get("repairPoint",pid)
        require(not any(o.get("repairPoint")==point and o.get("category")=="repair" and o.get("status") not in ("completed","lost","withdrawn","cancelled","failed")
            for o in s.get("commerce",{}).get("orders",[])),"Эта ремонтная позиция уже занята оплаченной услугой.")
        t=new_task(s,pid,effect,side,at,asset=unit["id"],recipient=unit.get("recipient"),hours=12 if pid=="hypori" else 24,lastChecked=stamp(at))
        power_reserve(s,unit,t["id"],at)
        if pid=="hypori":debit(s,side,3,"Ускоренный ремонт лёгкой техники",t["id"])
        unit["task"]=t["id"];unit["unavailable"]=True
        if s.get("rulesSchema")=="3.0":
            t["repairPoint"]=a.get("repairPoint") or unit.get("repairPoint")
            _register_feature_repair(s,t,at)
            import industry
            industry.open_work(s,at)
    elif effect=="stabilize":
        require(p["stability"]<4,"Стабильность уже максимальна.")
        require(not ground_battle(s,pid),"На планете идёт наземный бой.")
        require(ready(s,pid,"civil",at),"Общая перезарядка гражданского восстановления ещё не завершена.")
        t=new_task(s,pid,effect,side,at,hours=24,completesAt=stamp(instant(at)+timedelta(hours=24)))
        debit(s,side,2,"Местная стабилизация Укио",t["id"])
        m["cooldowns"][pid+"/civil"]={"lastAt":stamp(at),"nextAt":stamp(instant(at)+timedelta(hours=72)),"ref":t["id"]}
    elif effect=="watch":
        target=a.get("target")
        from engine import neighbors
        require(target in list(neighbors(s,pid)),"Дозор наблюдает только соседний узел.")
        require(a.get("observed") is True and a.get("domain") in ("ground","fleet"),"Нужно фактическое обнаружение входа и тип сил.")
        t=new_task(s,pid,effect,side,at,status="done",target=target,domain=a["domain"])
        m["observations"].append({"id":t["id"],"side":side,"planet":target,"at":stamp(at),"domain":a["domain"],"text":"Дозор обнаружил вход противника"})
    elif effect in ("ice","orbital_deny","support_discount"):
        b=battle(s,a.get("operation"));require(b["planet"]==pid,"Особенность относится к местному бою.")
        require(b.get("kind")!="space" and b.get("domain")!="orbit","Требуется наземный бой.")
        if effect in ("ice","support_discount"):require(p["owner"]==side and p.get("garrison"),"Нужны оборона своей планеты и фактический гарнизон.")
        require(not any(x.get("operation")==b["id"] and x.get("status") in ("paid","active","delivered") and x.get("sku")=="support_orbital" for x in s.get("commerce",{}).get("orders",[])),"Орбитальная поддержка уже оплачена; задним числом запрет не вводится.")
        t=new_task(s,pid,effect,side,at,operation=b["id"],target=pid)
    elif effect=="aura":
        targets=a.get("targets",[])
        require(isinstance(targets,list) and 1<=len(targets)<=2 and len(set(targets))==len(targets),"Выберите один или два разных соседних мира.")
        from engine import neighbors
        for target in targets:
            q=world(s,target);require(target in list(neighbors(s,pid)) and q["owner"]==side and q.get("garrison") and q.get("supplied"),"Для прибавки нужны соседний свой мир, гарнизон и открытое снабжение.")
        for old in m["tasks"]:
            if old["planet"]==pid and old["effect"]==effect and old["status"]=="active":old["status"]="replaced"
        t=new_task(s,pid,effect,side,at,targets=targets)
    elif effect=="supply" and s.get("rulesSchema")=="3.0":
        import logistics
        batch=a.get("batch")
        require(isinstance(batch,str) and batch.strip(),"Укажите ID фактически доставленной партии batch на 20 ЕС.")
        prior=next((x for x in m["tasks"] if x.get("effect")=="supply" and x.get("logisticsReserve")==batch),None)
        if prior:
            require(prior.get("side")==side and prior.get("target")==a.get("target"),"Партия уже закреплена за одним прежним получателем.")
            logistics.register_toydaria_reserve(s,side,a.get("target"),batch,at)
            return prior
        reserves=logistics.ensure(s)["toydariaReserves"]
        require(not any(x.get("planet")==pid and x.get("effect")==effect and
            x.get("logisticsReserve") in reserves and reserves[x["logisticsReserve"]].get("remaining",0)>0 and
            (not reserves[x["logisticsReserve"]].get("expiresAt") or instant(at)<=instant(reserves[x["logisticsReserve"]]["expiresAt"]))
            for x in m["tasks"]),"Одна фактическая партия уже закреплена за получателем.")
        reserve=logistics.register_toydaria_reserve(s,side,a.get("target"),batch,at)
        t=new_task(s,pid,effect,side,at,status="prepared",target=a.get("target"),batch=batch,
            logisticsReserve=reserve["id"],hours=48,remaining=reserve["remaining"],materialKnown=True)
        reserve["featureTask"]=t["id"]
    elif effect in ("fuel","supply"):
        stock=available_asset(s,a.get("asset"),side,pid)
        require(stock["kind"]=="supply" and stock.get("loaded") is True,"Нужна реально доставленная и погруженная партия запаса.")
        require(not any(t["planet"]==pid and t["effect"]==effect and t["status"] in ("active","prepared") for t in m["tasks"]),"Одна подготовленная партия уже закреплена за получателем.")
        target=a.get("target");recipient=a.get("recipient")
        if effect=="supply":
            from engine import neighbors
            require(target in list(neighbors(s,pid)) and world(s,target)["owner"]==side,"Тойдария страхует один соседний свой мир.")
        else:
            import formations
            info=formations.recipient_info(s,recipient)
            require(info["side"]==side,"Получатель должен быть существующим своим соединением.")
        t=new_task(s,pid,effect,side,at,status="prepared",asset=stock["id"],target=target,recipient=recipient,hours=24 if effect=="fuel" else 48)
        stock["task"]=t["id"]
    elif effect=="surveillance":
        target=a.get("target");from engine import neighbors
        require(target in list(neighbors(s,pid)),"Нужна соседняя цель.")
        snapshots=s.get("defenseIntel",s.get("defense",{})).get("observations",[]) if isinstance(s.get("defenseIntel",s.get("defense",{})),dict) else []
        # defense module owns real snapshots; never accept an asserted snapshot body.
        all_rows=[]
        for key in ("defenseIntel","defense"):
            value=s.get(key,{})
            if isinstance(value,dict):
                for rows in value.values():
                    if isinstance(rows,list):all_rows.extend(x for x in rows if isinstance(x,dict))
        snapshot=next((x for x in all_rows if x.get("id")==a.get("snapshot") and x.get("planet")==target and
            (x.get("side",x.get("scope"))==side or any(pub.get("scope")==side for pub in x.get("publications",[])))),None)
        require(snapshot is not None,"Укажите собственный исходный снимок обычной разведки.")
        require(not any(t.get("snapshot")==snapshot["id"] for t in m["tasks"]),"Этот исходный снимок уже использован для сопровождения.")
        active=[t for t in m["tasks"] if t["effect"]==effect and t["status"]=="active"]
        require(len(active)<2 and all(t["target"]!=target for t in active),"Одновременно сопровождаются не более двух разных соседних целей.")
        origin=instant(snapshot.get("at",snapshot.get("observedAt")))
        require(instant(at)<origin+timedelta(hours=24),"Первый срок сопровождения уже прошёл; нужна новая исходная разведка.")
        t=new_task(s,pid,effect,side,at,target=target,snapshot=snapshot["id"],due=[stamp(origin+timedelta(hours=24)),stamp(origin+timedelta(hours=48))],issued=[])
    elif effect=="withdraw":
        unit=available_asset(s,a.get("asset"),side,pid)
        require(unit.get("garrison") is True and unit["kind"] not in ("army","fleet"),"Отвод относится к реальному элементу гарнизона, не полевой армии.")
        stage=a.get("stage");require(type(stage) is int and 0<=stage<len(p["stages"]) and p["stages"][stage]["owner"]==side and stage!=unit.get("stage"),"Нужен другой свой местный объект.")
        require(a.get("pathOpen") is True,"Подтвердите фактический местный путь до нового объекта.")
        t=new_task(s,pid,effect,side,at,asset=unit["id"],stage=stage,completesAt=stamp(instant(at)+timedelta(hours=24)))
        unit.update(stage=stage,unavailable=True,task=t["id"])
    elif effect=="resistance":
        dep=next((x for x in s.get("frontline",{}).get("deployments",[]) if x["id"]==a.get("asset")),None)
        require(p["owner"]=="cis" and dep and dep["side"]=="cis" and dep["planet"]==pid and dep.get("count",0)>0 and dep.get("asset")!="orbital","Нужна фактическая наземная или авиационная поддержка оккупанта.")
        if a.get("operation"):
            b=battle(s,a["operation"])
            require(b["planet"]==pid and b["domain"]=="ground","Сопротивление относится к одному реальному местному наземному бою.")
        t=new_task(s,pid,effect,"republic",at,asset=dep["id"],operation=a.get("operation"));dep["suppressedBy"]=t["id"]
    elif effect in ("evacuation","reinforcement","armor"):
        unit=available_asset(s,a.get("asset"),side)
        route=a.get("route") or feature_route(s,unit["planet"],a.get("destination"),side);hours=route_hours(s,route,side)
        require(route[0]==unit["planet"],"Маршрут начинается в реальном месте нахождения единицы.")
        transport=available_asset(s,a.get("transport"),side,route[0])
        require(transport["kind"]=="transport","Нужен реальный подходящий транспорт.")
        if effect=="evacuation":
            from engine import neighbors
            require(unit["kind"]=="infantry" and unit.get("wounded") and route[-1]==pid and route[0] in [pid,*neighbors(s,pid)],"Эвакуация доставляет реальных уцелевших раненых из своего или соседнего мира в госпиталь.")
        else:
            require(unit["planet"]==pid and unit["kind"] in (("garrison","infantry") if effect=="reinforcement" else ("light","heavy")),"Нужен фактически выделенный состав нейтрального усиления.")
            import formations
            recipient=a.get("recipient");delta=unit.get("powerDelta")
            require(delta is not None,"Не утверждён вклад усиления в мощь.")
            formations.guard(s,recipient,delta,slots=1,at=at)
        t=new_task(s,pid,effect,side,at,status="prepared",asset=unit["id"],recipient=a.get("recipient"),transport=transport["id"],route=route,hours=hours)
        if effect!="evacuation":
            import formations
            formations.reserve(s,a["recipient"],unit["powerDelta"],1,t["id"],at=at,physicalIds=[unit["id"]])
        unit["task"]=t["id"];transport["task"]=t["id"]
    elif effect=="fast_departure":
        group=next((g for g in s.get("strategy",{}).get("groups",[]) if g["id"]==a.get("recipient")),None)
        require(group and group["side"]==side and group.get("source",group.get("location"))==pid,"Нужна отдельная группа, фактически отправляющаяся с Молавара.")
        route=a.get("route") or feature_route(s,pid,a.get("destination"),side);hours=route_hours(s,route[:2],side)
        require(route[0]==pid and hours>=24,"Первый участок должен начинаться на Молаваре и обычно занимать не менее 24 часов.")
        t=new_task(s,pid,effect,side,at,status="done",recipient=group["id"],route=route,hours=hours-12)
        group["firstLegHours"]=hours-12;group["departureBonus"]=t["id"]
    else:
        raise ValueError("Эта особенность применяется автоматически или через соответствующую покупку магазина.")
    if effect not in ("supply","surveillance"):consume(s,pid,effect,at,t["id"])
    t["reason"]=reason.strip();event(s,pid,side,"Применена особенность: "+next(label for k,label,h in SPECS[pid] if k==effect),at,t["id"])
    return t

def ground_battle(s,pid):
    for b in s.get("combat",{}).get("battles",{}).values():
        if b.get("planet")!=pid or b.get("domain")!="ground" or b.get("status")!="active":continue
        for part in b.get("participants",[]):
            u=s.get("council",{}).get("units",{}).get(part.get("unit"),{})
            h=s.get("formations",{}).get("units",{}).get(part.get("unit"),{}).get("health")
            if u.get("planet")==pid and u.get("stage")==b.get("stage") and u.get("inBattle")==b["id"] and h is not None and h>0:
                return True
    if any(o["planet"]==pid and o.get("status")=="active" and o.get("kind") in ("assault","defense","sabotage") and o.get("stage")!=0 for o in s.get("operations",[])):
        return True
    if any(t["planet"]==pid and (t.get("status")=="attack" or t.get("status")=="response" and t.get("begunAt"))
           and t.get("stage")!=0 and t.get("domain")!="orbit" for t in s.get("frontline",{}).get("threats",[])):
        return True
    if any(g["planet"]==pid and g.get("status")=="active" and g.get("stage")!=0 for g in s.get("strategy",{}).get("groups",[])):
        return True
    for row in s.get("council",{}).get("actions",[]):
        if row.get("planet")!=pid or row.get("stage")==0 or not row.get("autonomous") or row.get("action")!="attack" or row.get("status")!="confirmed":continue
        unit=s.get("council",{}).get("units",{}).get(row.get("unit"),{})
        if unit.get("inBattle")==row["id"] and unit.get("planet")==pid:return True
    return False

def task_command(s,a,at):
    t=next((t for t in ensure(s)["tasks"] if t["id"]==a.get("id")),None);require(t,"Задача не найдена.")
    require(not (s.get("rulesSchema")=="3.0" and t.get("effect")=="supply"),
        "Резерв Тойдарии расходуется только фактическими порциями; его срок нельзя менять вручную.")
    status=a.get("next");unit=asset(s,t["asset"]) if t.get("asset") in ensure(s)["assets"] else None
    if status=="depart":
        require(t["status"]=="prepared" and t.get("route"),"Поставка не подготовлена.")
        hours=route_hours(s,t["route"],t["side"])
        require(access(s,t["planet"],t["side"],at),"Право на отправку или снабжение источника утрачено.")
        t.update(status="transit",departedAt=stamp(at),arrivalAt=stamp(instant(at)+timedelta(hours=hours)))
    elif status=="arrive":
        require(t["status"] in ("transit","waiting") and instant(at)>=instant(t["arrivalAt"]),"Доставка ещё не прибыла.")
        route_hours(s,t["route"],t["side"])
        if t["effect"]!="evacuation":
            import formations
            info=formations.recipient_info(s,t["recipient"])
            require(info.get("planet")==t["route"][-1],"Получатель должен находиться в месте фактического прибытия.")
            if not formations.arrive(s,t["id"],at=at):
                t["status"]="waiting"
                unit.update(planet=t["route"][-1],task=t["id"])
                asset(s,t["transport"]).update(planet=t["route"][-1],task=None)
                return
        unit.update(planet=t["route"][-1],task=None if t["effect"]=="evacuation" else t["id"])
        transport=asset(s,t["transport"]);transport.update(planet=t["route"][-1],task=None)
        t.update(status="done" if t["effect"]=="evacuation" else "arrived",arrivedAt=stamp(at))
        if t["effect"]!="evacuation":
            t["expiresAt"]=stamp(instant(at)+timedelta(hours=48))
            s["formations"]["reservations"][t["id"]]["expiresAt"]=t["expiresAt"]
    elif status=="battle_start":
        require(t["effect"] in ("reinforcement","armor") and t["status"]=="arrived","На бой назначается фактически прибывшая нейтральная поддержка.")
        require(not t.get("operation") and instant(at)<instant(t["expiresAt"]),"Поддержка уже назначена на один бой или её срок истёк.")
        b=battle(s,a.get("operation"))
        require(b.get("status") in ("active","attack","confirmed") and (b.get("action") in (None,"attack")),"Нужен фактически начавшийся боевой эпизод.")
        require(b.get("kind")!="space" and b.get("domain")!="orbit","Нейтральное наземное подразделение не участвует в космическом бою.")
        import formations
        reservation=s["formations"]["reservations"][t["id"]]
        t["recipient"]=reservation["recipient"]
        info=formations.recipient_info(s,t["recipient"])
        require(unit and unit["planet"]==b["planet"]==info.get("planet"),"Поддержка и реальный получатель должны находиться в месте боя.")
        require(a.get("reason"),"Запишите основание фактического участия.")
        t.update(operation=b["id"],battleStartedAt=stamp(at),battleReason=a["reason"])
    elif status=="loss":
        require(t["status"] in ("prepared","transit","waiting","arrived","active","paused","withdrawing","returning","finishing_battle"),"Эта задача уже завершена.")
        require(a.get("reason"),"Нужно фактическое основание потери.")
        t.update(status="lost",lossReason=a["reason"],lostAt=stamp(at))
        if unit:unit.update(lost=True,surviving=False,task=None)
        import formations
        if t["id"] in s.get("formations",{}).get("reservations",{}):formations.release(s,t["id"],at=at)
    elif status=="finish":
        require(t["status"] in ("active","arrived","withdrawing","returning"),"Задача недоступна для завершения.")
        require(a.get("reason"),"Запишите фактическое завершение и доступный путь вывода.")
        if t["effect"] in ("reinforcement","armor"):
            import formations
            reservation=s["formations"]["reservations"][t["id"]]
            t["recipient"]=reservation["recipient"]
            recipient=s.get("council",{}).get("units",{}).get(t["recipient"],{})
            busy=bool(unit.get("inBattle") or recipient.get("inBattle") or recipient.get("status") in ("battle","combat"))
            if t.get("operation"):
                try:
                    b=battle(s,t["operation"])
                    busy=busy or b.get("status") in ("active","attack","confirmed")
                except ValueError:pass
            require(not busy,"Сначала завершите фактический бой; поддержка не исчезает во время сражения.")
            if t["status"]=="returning":
                require(instant(at)>=instant(t["returnAt"]),"Фактический срок обратного пути ещё не наступил.")
                route_hours(s,t["returnRoute"],t["side"])
                carrier=asset(s,t["returnTransport"])
                require(carrier.get("task")==t["id"] and not carrier.get("inBattle"),"Подтвердите сохранившийся транспорт вывода.")
                destination=t["returnRoute"][-1]
                unit.update(planet=destination,task=None,unavailable=False)
                carrier.update(planet=destination,task=None,unavailable=False)
                formations.release(s,t["id"],at=at)
            else:
                route=a.get("route") or feature_route(s,unit["planet"],a.get("destination"),t["side"]);hours=route_hours(s,route,t["side"])
                require(len(route)>1 and route[0]==unit["planet"] and hours>0,"Вывод начинается в фактическом месте поддержки и проходит реальный участок маршрута.")
                carrier=available_asset(s,a.get("transport") or t.get("transport"),t["side"],route[0])
                require(carrier["kind"]=="transport","Нужен реальный свободный транспорт для вывода.")
                carrier.update(task=t["id"],unavailable=True)
                unit.update(task=t["id"],unavailable=True)
                reservation.update(status="returning",withdrawalStartedAt=stamp(at))
                t.update(status="returning",returnRoute=route,returnTransport=carrier["id"],returnDepartedAt=stamp(at),returnAt=stamp(instant(at)+timedelta(hours=hours)),withdrawalReason=a["reason"])
                return
        else:
            require(t["effect"] not in ("hospital","repair","stabilize","withdraw","surveillance"),"Эта услуга завершается после фактического срока и условий, а не вручную.")
        t.update(status="done",finishedAt=stamp(at),report=a["reason"])
    else:raise ValueError("Неизвестный этап задачи.")

def apply_supply_reserves(s,at):
    for t in s.get("features",{}).get("tasks",[]):
        if t["effect"] not in ("fuel","supply"):continue
        if t["status"] not in ("prepared","active") and not (s.get("rulesSchema")=="3.0" and
            t["effect"]=="supply" and t.get("logisticsReserve")):continue
        if s.get("rulesSchema")=="3.0" and t["effect"]=="supply":
            import logistics
            data=logistics.ensure(s);reserve=data["toydariaReserves"].get(t.get("logisticsReserve"))
            if not reserve or reserve.get("side")!=t.get("side") or reserve.get("target")!=t.get("target"):
                t.update(needsConfirmation=True,materialKnown=False,
                    pauseReason="Не подтверждена отдельная фактически доставленная партия на 20 ЕС; старая запись не создаёт материал.")
                continue
            target=world(s,reserve["target"])
            hub=data["hubs"][reserve["side"]]["planet"]
            if not reserve.get("activatedAt") and (not target.get("supplied") or
                logistics.find_route(s,hub,reserve["target"],reserve["side"],at) is None):
                logistics.mark_toydaria_break(s,reserve["id"],at)
            t.update(materialKnown=True,remaining=reserve["remaining"],portions=deepcopy(reserve["portions"]))
            t.pop("needsConfirmation",None);t.pop("pauseReason",None)
            if reserve.get("activatedAt"):
                t.update(status="active",activatedAt=reserve["activatedAt"],expiresAt=reserve["expiresAt"])
                if reserve["remaining"]<=0:t.update(status="done",finishedAt=stamp(at))
                elif instant(at)>=instant(reserve["expiresAt"]):t.update(status="expired",finishedAt=reserve["expiresAt"])
            continue
        if t["effect"]=="supply":
            p=world(s,t["target"])
            usable=access(s,t["planet"],t["side"],at) and not p.get("blocked") and frozenset((t["planet"],p["id"])) not in {frozenset(e) for e in s["blockedEdges"]}
            if not usable:
                if t["status"]=="active":t["status"]="stopped"
                continue
            supplied=p.get("supplied",False)
        else:
            unit=s.get("council",{}).get("units",{}).get(t.get("recipient"),{})
            if not unit.get("planet"):continue
            p=world(s,unit["planet"]);supplied=p.get("supplied",False)
        if t["status"]=="prepared" and not supplied:
            start=instant(at)
            if t["effect"]=="fuel":
                breaks=s.setdefault("commerce",{}).setdefault("supplyBreaks",{})
                prior=breaks.get(t["recipient"])
                if prior and prior.get("startedAt"):start=min(start,instant(prior["startedAt"]))
                breaks.setdefault(t["recipient"],{"startedAt":stamp(start),"endsAt":stamp(start+timedelta(hours=24)),"orders":[]})
            t.update(status="active",activatedAt=stamp(start),expiresAt=stamp(start+timedelta(hours=t["hours"])))
            a=ensure(s)["assets"].get(t.get("asset"))
            if a:a.update(consumed=True,task=None)
        if t["status"]=="active":
            if instant(at)>=instant(t["expiresAt"]):t["status"]="expired";continue
            if t["effect"]=="supply":
                p.update(supplied=True,reserveSupply=t["id"],supplyReason="Фактически доставленный резерв Тойдарии до "+t["expiresAt"])
                from engine import production,COEFFICIENTS
                p["productionActive"]=production(p)
                old=p.get("income",0);p["income"]=p["base"]*COEFFICIENTS[p["stability"]]//100 if production(p) else 0
                s["income"][p["owner"]]+=p["income"]-old
            else:
                unit["reserveSupplyUntil"]=t["expiresAt"]

def periodic(s,at):
    m=ensure(s);anchor=s.get("cadence",{}).get("anchor")
    if not anchor:return
    from engine import movement
    for pid,effect,period,amount in (("ukio","income",48,1),("toydaria","income",48,2),("christophsis","heavy",24,0)):
        side=beneficiary(s,pid,at)
        if not access(s,pid,side,at) or pid=="christophsis" and side!="cis":continue
        last=m["periodic"].get(pid)
        first=instant(anchor)+timedelta(hours=period)
        if pid in NEUTRALS and not last:first=instant(at)
        due=instant(last)+timedelta(hours=period) if last else first
        if instant(at)<due or not ready(s,pid,effect,at):continue
        if amount:movement(s,side,amount,"Особенность "+world(s,pid)["name"],pid+"/"+stamp(at),True,at=at)
        else:
            config=m["config"].get(pid,{})
            if not config.get("heavyAsset") or not config.get("heavyCount"):continue
            # Actual production remains a physical batch; no direct army/power award.
            batch={"id":"christophsis/"+stamp(at),"turn":s["turn"]["number"],"source":pid,"side":"cis","status":"issued","asset":config["heavyAsset"],
                "count":config["heavyCount"],"powerDelta":config.get("powerDelta"),"at":stamp(at),"recipient":None,"destination":None,"carrier":False}
            s.setdefault("fieldwork",{}).setdefault("batches",[]).append(batch)
        consume(s,pid,effect,at,pid+"/"+stamp(at));m["periodic"][pid]=stamp(at)
    # Free intelligence tokens have an independent48h shelf life and do not stack.
    for pid,effect,kind in (("rodia","recon","free_recon"),("nal-hutta","sabotage","free_sabotage")):
        side=beneficiary(s,pid,at)
        if not access(s,pid,side,at) or not ready(s,pid,effect,at):continue
        grants=s.setdefault("strategy",{}).setdefault("grants",[])
        if any(g["source"]==pid and not g.get("used") and g.get("expiresAt") and instant(at)<instant(g["expiresAt"]) for g in grants):continue
        # Rodia is a one-shot ready at T0; issue token when first used, not periodic extra stock.
        if pid=="rodia":continue
        g={"id":ident(),"source":pid,"side":side,"kind":kind,"at":stamp(at),"expiresAt":stamp(instant(at)+timedelta(hours=48)),"used":None}
        grants.append(g);consume(s,pid,effect,at,g["id"])
    support=m["config"].get("ryloth",{}).get("targetSupport")
    if support and ready(s,"ryloth","resistance",at) and access(s,"ryloth","cis",at):
        present=next((d for d in s.get("frontline",{}).get("deployments",[]) if d.get("id")==support),None)
        if present and not present.get("suppressedBy") and present.get("count",0)>0:
            begin_use(s,{"planet":"ryloth","effect":"resistance","side":"cis","asset":support,
                "reason":"Подтверждённая цель сопротивления по текущей настройке"},at)

def settle(s,at,bonuses=True):
    m=ensure(s)
    bind_battles(s,at)
    for t in m["tasks"]:
        if s.get("rulesSchema")=="3.0" and t.get("effect") in ("hospital","repair") and t.get("status") in ("active","paused","working","queued"):
            _register_feature_repair(s,t,at)
            t["progressHours"]=t.get("workSeconds",0)/3600
            unit=m["assets"].get(t.get("asset"))
            if not unit or unit.get("lost") or not unit.get("surviving",True):
                import industry,formations
                industry._release_shift(s,t,instant(at))
                formations.release(s,t["id"],at=at)
                t.update(status="lost",stoppedAt=stamp(at),workRate=0,
                    pauseReason="Реальная единица утрачена; восстановление прекращено.")
            continue
        if t["status"] not in ("active","paused","arrived","finishing_battle"):continue
        effect=t["effect"];pid=t["planet"]
        permitted=access(s,pid,t["side"],at)
        if effect in ("hospital","repair"):
            a=m["assets"].get(t.get("asset"))
            if not a or a.get("lost") or not a.get("surviving",True):t["status"]="lost";continue
            current=instant(at);previous=instant(t.get("lastChecked",t["at"]))
            if t["status"]=="active" and permitted and not a.get("inBattle"):
                t["progressHours"]+=max(0,(current-previous).total_seconds()/3600)
            t["lastChecked"]=stamp(at);t["status"]="active" if permitted and not a.get("inBattle") else "paused"
            if t["progressHours"]>=t["hours"] and permitted:
                import formations
                if not formations.arrive(s,t["id"],at=at):t["status"]="paused";continue
                a.update(damaged=False,wounded=False,unavailable=False,task=None);t.update(status="done",finishedAt=stamp(at))
                linked=s.get("commerce",{}).get("assets",{}).get(a["id"])
                if linked:linked.update(damaged=False,featureTask=None,repairedAt=stamp(at))
        elif effect=="stabilize":
            if not permitted or ground_battle(s,pid):t.update(status="interrupted",stoppedAt=stamp(at));continue
            if instant(at)>=instant(t["completesAt"]):
                p=world(s,pid);p["stability"]=min(4,p["stability"]+1);t.update(status="done",finishedAt=stamp(at))
        elif effect=="surveillance":
            if not permitted:t["status"]="cancelled";continue
            for due in t["due"]:
                if due not in t["issued"] and instant(at)>=instant(due):
                    from defense import observe
                    observe(s,t["target"],t["side"],"Разведсопровождение Нал Хатты",instant(due),t["id"]+due)
                    t["issued"].append(due)
            if len(t["issued"])==2:t["status"]="done"
        elif effect=="aura" and not permitted:t["status"]="stopped"
        elif effect=="withdraw" and instant(at)>=instant(t["completesAt"]):
            a=m["assets"].get(t["asset"])
            if a:a.update(unavailable=False,task=None)
            t["status"]="done"
        elif effect in ("reinforcement","armor") and t.get("expiresAt") and instant(at)>=instant(t["expiresAt"]):
            a=m["assets"].get(t["asset"],{})
            reservation=s.get("formations",{}).get("reservations",{}).get(t["id"],{})
            recipient=s.get("council",{}).get("units",{}).get(reservation.get("recipient",t.get("recipient")),{})
            busy=bool(a.get("inBattle") or recipient.get("inBattle") or recipient.get("status") in ("battle","combat"))
            if t.get("operation"):
                try:
                    b=battle(s,t["operation"])
                    busy=busy or b.get("status") in ("active","attack","confirmed")
                except ValueError:pass
            t["status"]="finishing_battle" if busy else "withdrawing"
            if reservation.get("status")!="released":reservation["status"]="finishing" if busy else "expired"
        elif effect in ("ice","orbital_deny","support_discount","resistance") and t.get("operation"):
            try:battle(s,t["operation"])
            except ValueError:
                t["status"]="done"
                if effect=="resistance":
                    for d in s.get("frontline",{}).get("deployments",[]):
                        if d.get("suppressedBy")==t["id"]:d.pop("suppressedBy",None)
    if bonuses:periodic(s,at)

def defense_bonus(s,pid,at):
    p=world(s,pid)
    for t in s.get("features",{}).get("tasks",[]):
        if t["status"]!="active":continue
        if t["effect"]=="ice" and t["planet"]==pid and access(s,pid,t["side"],at):return int(p.get("defense",0)<3)
        if t["effect"]=="aura" and pid in t["targets"] and access(s,t["planet"],t["side"],at):
            if p["owner"]==t["side"] and p.get("garrison") and p.get("supplied") and not p.get("blocked"):
                edge=frozenset((t["planet"],pid))
                if edge not in {frozenset(e) for e in s["blockedEdges"]}:return int(p.get("defense",0)<3)
    return 0

def offers(s,side,item,at):
    sku=item.get("sku",item.get("item"));out=[]
    def add(pid,effect,amount,reason):
        if access(s,pid,side,at) and ready(s,pid,effect,at):out.append({"id":"feature/"+pid+"/"+effect,"source":pid,"amount":amount,"reason":reason})
    if sku in ("group_1","group_2","group_3"):
        add("molavar","discount",3,"Молавар: отдельная группа")
        if sku=="group_1" and side=="cis":add("hypori","discount",5,"Хайпори: отдельная группа I")
    if sku=="recon":add("rodia","recon",item.get("basePrice",5),"Бесплатная разведка Родии")
    if sku=="sabotage":
        for g in s.get("strategy",{}).get("grants",[]):
            if g.get("kind")=="free_sabotage" and g["side"]==side and not g.get("used") and g.get("expiresAt") and instant(at)<instant(g["expiresAt"]) and access(s,g["source"],side,at):
                out.append({"id":"grant/"+g["id"],"source":g["source"],"amount":item.get("basePrice",7),"reason":"Выданная бесплатная диверсия"})
    route=item.get("route")
    path=s.get("commerce",{}).get("routes",{}).get(route,{}).get("path",[]) if isinstance(route,str) else route or []
    if sku in ("transport","transport_flight") and item.get("source")=="abafar" and "abafar" in path:add("abafar","transport",2,"Рейс фактически обеспечен Абафаром")
    if sku in ("support_armor","support_air","support_orbital") and item.get("planet",item.get("target"))=="geonosis":
        b=next((t for t in ensure(s)["tasks"] if t["effect"]=="support_discount" and t.get("operation")==item.get("operation") and t["status"]=="active" and not t.get("used")),None)
        if b:out.append({"id":"task/"+b["id"],"source":"geonosis","amount":1,"reason":"Местный оборонительный бой"})
    return out

def consume_offer(s,oid,order,at):
    if oid.startswith("feature/"):
        _,pid,effect=oid.split("/");consume(s,pid,effect,at,order)
    elif oid.startswith("grant/"):
        g=next((g for g in s.get("strategy",{}).get("grants",[]) if g["id"]==oid[6:]),None)
        require(g and not g.get("used") and instant(at)<instant(g["expiresAt"]),"Бесплатная услуга уже использована или истекла.");g["used"]=order
    elif oid.startswith("task/"):
        t=next((t for t in ensure(s)["tasks"] if t["id"]==oid[5:]),None)
        require(t and not t.get("used") and t["status"]=="active","Скидка уже использована.");t["used"]=order

def sabotage_surcharge(s,item,at):
    target=item.get("planet") or item.get("target")
    return 2 if item.get("sku")=="sabotage" and target=="rodia" and world(s,"rodia")["stability"]>=2 and access(s,"rodia",world(s,"rodia")["owner"],at) and ready(s,"rodia","security",at) else 0

def consume_sabotage_surcharge(s,item,order,at):
    if sabotage_surcharge(s,item,at):consume(s,"rodia","security",at,order)

def validate_support(s,item,at):
    if item.get("sku")!="support_orbital":return
    require(not any(t["effect"]=="orbital_deny" and t["status"]=="active" and t.get("operation")==item.get("operation") for t in ensure(s)["tasks"]),"Для этого боя обычная орбитальная поддержка обеих сторон запрещена городским щитом Кристофсиса.")

def after(before,s,action,at):
    old={p["id"]:p for p in before.get("planets",[])}
    for p in s["planets"]:
        prior=old.get(p["id"],{})
        if p.get("originalOwner")=="neutral" and p["owner"] in SIDES and p["owner"]!=prior.get("owner") and all(x["owner"]==p["owner"] for x in p["stages"]):
            p.update(originalNeutral=True,isNeutral=True,capturedAt=stamp(at),defense=1,stability=1 if p["owner"]=="republic" else 2,occupationUnpaid=False)
            for a in s.get("strategy",{}).get("agreements",[]):
                if a["planet"]==p["id"] and a.get("status")!="ended":a.update(status="ended",endedAt=stamp(at),endedReason="Завершён военный захват")
        if p.get("owner")!="republic":p["occupationUnpaid"]=False
    collections={"finish_operation":s.get("operations",[]),"front_resolve":s.get("frontline",{}).get("threats",[]),
        "strategy_resolve":s.get("strategy",{}).get("groups",[]),"council_resolve":s.get("council",{}).get("actions",[]),
        "combat_close":s.get("combat",{}).get("battles",{}).values()}
    if action.get("type") in collections:
        b=next((row for row in collections[action["type"]] if row["id"]==action.get("id")),{})
        aliases={b.get("id"),*b.get("actions",[])}
        if action["type"]=="combat_close" and b.get("ref"):aliases.add(b["ref"])
        is_ground=b.get("stage")!=0 and b.get("domain")!="orbit" and b.get("kind")!="space"
        if action["type"]=="finish_operation":is_ground=is_ground and b.get("kind") in ("assault","defense","sabotage")
        for t in ensure(s)["tasks"]:
            bound=t.get("operation") is not None and t["operation"] in aliases
            resistance=t["effect"]=="resistance" and t["planet"]==b.get("planet") and is_ground and (bound or not t.get("operation"))
            if t["status"]=="active" and (bound and t["effect"] in ("ice","orbital_deny","support_discount") or resistance):
                t.update(status="done",battle=b.get("id"),battleEndedAt=stamp(at))
                for d in s.get("frontline",{}).get("deployments",[]):
                    if d.get("suppressedBy")==t["id"]:d.pop("suppressedBy",None)
            elif bound and t["effect"] in ("reinforcement","armor") and t["status"] in ("arrived","finishing_battle"):
                t.update(status="withdrawing",battleEndedAt=stamp(at))
                reservation=s.get("formations",{}).get("reservations",{}).get(t["id"])
                if reservation and reservation.get("status") in ("active","finishing"):
                    reservation.update(status="expired",usedBattle=b.get("id"),battleEndedAt=stamp(at))
                unit=ensure(s)["assets"].get(t.get("asset"))
                if unit:
                    unit.update(unavailable=True,task=t["id"])
                    if unit.get("inBattle") in aliases or unit.get("inBattle") is True:unit.pop("inBattle",None)
    bind_battles(s,at)
    settle(s,at)


def sync_assets(s,action=None):
    """One physical ID across paid services and planetary services."""
    m=ensure(s);c=s.setdefault("commerce",{}).setdefault("assets",{})
    action=action or {};kind=action.get("type")
    if kind=="commerce_config" and action.get("kind")=="asset":
        keys=[action.get("record",{}).get("id")]
        for key in keys:
            if key not in c:continue
            row=c[key];prior=m["assets"].get(key,{})
            m["assets"][key]={**prior,**deepcopy(row),"planet":row.get("location",prior.get("planet")),
                "surviving":row.get("alive",True),"powerDelta":row.get("repairPower",prior.get("powerDelta"))}
    elif kind=="feature_asset":
        key=action.get("asset",{}).get("id")
        if key in m["assets"]:
            row=m["assets"][key];prior=c.get(key,{})
            p=world(s,row["planet"])
            c[key]={**prior,**deepcopy(row),"location":row["planet"],"alive":row.get("surviving",True) and not row.get("lost",False),
                "repairPower":row.get("powerDelta"),"repairPoint":row.get("repairPoint",row["planet"]),
                "repairAvailable":bool(p.get("productionActive")),"supplied":bool(p.get("supplied"))}
    for key,row in m["assets"].items():
        other=c.get(key)
        if not other:continue
        if row.get("lost") or not row.get("surviving",True):other["alive"]=False
        if other.get("alive") is False:row.update(surviving=False,lost=True)
        if row.get("task"):other["featureTask"]=row["task"]
        else:other.pop("featureTask",None)
        p=next((x for x in s["planets"] if x["id"]==row.get("planet")),None)
        if p:
            other["supplied"]=bool(p.get("supplied"));other["repairAvailable"]=bool(p.get("productionActive"))

def apply(s,a,role,actor,rights,at):
    import access as permissions
    staff=role in ("owner","admin","gm","lead")
    if not staff:
        permissions.command_guard(s,a,role,actor,rights,at)
        require(a.get("type") in ("feature_use","feature_priority","feature_upkeep"),"Фактические настройки и результаты подтверждает администратор.")
        require(a.get("effect") not in ("watch","withdraw"),"Разведрезультат и фактический путь отвода подтверждает администратор.")
    kind=a["type"];m=ensure(s);pid=a.get("planet")
    if kind=="feature_use":begin_use(s,a,at)
    elif kind=="feature_task":task_command(s,a,at)
    elif kind=="feature_asset":
        row=deepcopy(a.get("asset"))
        if isinstance(row,dict) and not row.get("id"):
            label=row.get("name")
            require(isinstance(label,str) and 0<len(label.strip())<=100,"Введите короткое название.")
            row.update(id="unit-"+ident(),name=label.strip())
        require(isinstance(row,dict) and isinstance(row.get("id"),str) and 0<len(row["id"])<=100,"Укажите устойчивый уникальный ID реальной единицы.")
        require(row.get("side") in SIDES and row.get("kind") in ("infantry","garrison","light","heavy","air","transport","supply"),"Выберите сторону и тип реального имущества.")
        world(s,row.get("planet"));require(a.get("reason"),"Нужно основание фактического состава/состояния.")
        old=m["assets"].get(row["id"])
        if old:
            require(not (old.get("lost") and not row.get("lost")),"Уничтоженную единицу нельзя воскресить; новый состав оформляется отдельно.")
            if old.get("task"):require(row.get("task")==old["task"] and row.get("planet")==old["planet"],"Занятая единица перемещается через карточку задачи.")
        row.update(reason=a["reason"],updatedAt=stamp(at));m["assets"][row["id"]]=row
    elif kind=="feature_route":
        left,right=a.get("a"),a.get("b");hours=a.get("hours")
        require(frozenset((left,right)) in {frozenset(e) for e in s["edges"]},"Ребро не входит в карту.")
        require(isinstance(hours,(int,float)) and not isinstance(hours,bool) and 0<hours<=8760 and a.get("reason"),"Укажите подтверждённые часы и основание маршрута.")
        m["routes"][edge_key(left,right)]={"hours":hours,"reason":a["reason"]}
    elif kind=="feature_configure":
        require(pid in SPECS and isinstance(a.get("config"),dict) and a.get("reason"),"Нужны мир, параметры и основание.")
        cfg=deepcopy(a["config"])
        if "productionHours" in cfg:
            require(type(cfg["productionHours"]) in (int,float) and 0<cfg["productionHours"]<=8760,"Нужна фактическая базовая длительность производства.")
        if "developmentDays" in cfg:
            if s.get("rulesSchema")=="3.0":require(cfg["developmentDays"]==3,"Освоение исходного нейтрала длится 72 часа.")
            require(pid in NEUTRALS and (cfg["developmentDays"] is None or type(cfg["developmentDays"]) is int and cfg["developmentDays"]>0),
                    "Срок освоения должен быть подтверждённым целым числом полных суток; неизвестный срок оставьте пустым.")
        if cfg.get("heavyCount") is not None:require(type(cfg["heavyCount"]) is int and 0<cfg["heavyCount"]<=10000 and cfg.get("heavyAsset") in s["assetNames"],"Укажите утверждённый состав фактического выпуска.")
        m["config"][pid]={**cfg,"reason":a["reason"]}
    elif kind=="feature_transit":
        p=world(s,pid);require(pid in NEUTRALS and p["owner"]=="neutral" and a.get("side") in SIDES and type(a.get("enabled")) is bool and a.get("reason"),"Укажите независимый мир, сторону и основание разрешения на проход.")
        m["permits"].setdefault(pid,{})[a["side"]]={"enabled":a["enabled"],"reason":a["reason"],"at":stamp(at)}
    elif kind=="feature_upkeep":pay_arrears(s,pid,at)
    elif kind=="feature_priority":
        order=a.get("planets");require(isinstance(order,list) and len(order)==len(set(order)) and set(order)<=set(NEUTRALS),"Проверьте приоритет исходных нейтралов.");m["occupationPriority"]=order
    elif kind=="feature_independence":
        p=world(s,pid);require(pid in NEUTRALS and p["owner"] in SIDES and a.get("administrationWithdrawn") is True and a.get("reason"),"Подтвердите реальный возврат независимости и вывод оккупационной администрации.")
        require(all(o["owner"]==p["owner"] for o in p["stages"]),"Нельзя вернуть независимость за незавершённые бои.")
        p.update(owner="neutral",occupationUnpaid=False,corridor=None)
        for o in p["stages"]:o["owner"]="neutral"
        event(s,pid,"public","Возвращена независимость. "+a["reason"],at)
    else:raise ValueError("Неизвестная команда особенностей.")

def next_deadline(s):
    dates=[]
    for t in s.get("features",{}).get("tasks",[]):
        if t.get("materialEngine"):continue
        if t["status"] not in ("active","arrived"):continue
        if t.get("completesAt"):dates.append(instant(t["completesAt"]))
        if t.get("expiresAt"):dates.append(instant(t["expiresAt"]))
        if t["effect"] in ("hospital","repair"):dates.append(instant(t["lastChecked"])+timedelta(hours=max(0,t["hours"]-t["progressHours"])))
        if t.get("due"):dates.extend(instant(d) for d in t["due"] if d not in t["issued"])
    for a in s.get("strategy",{}).get("agreements",[]):
        if a.get("status") not in ("ended","expired") and a.get("expiresAt"):dates.append(instant(a["expiresAt"]))
    return min(dates) if dates else None

def project(s,role,rights,at):
    staff=role in ("owner","admin","gm","lead");rights=rights or {};m=ensure(deepcopy(s))
    sides=[side for side in SIDES if rights.get(side) or rights.get("repMember" if side=="republic" else "cisMember")]
    visible=lambda side:staff or side=="public" or side in sides
    worlds=[]
    for pid,features in SPECS.items():
        p=world(s,pid);side=beneficiary(s,pid,at)
        row={"id":pid,"name":p["name"],"side":side,"description":p["bonus"],"originalNeutral":pid in NEUTRALS,"features":[]}
        for code,label,hours in features:
            data={"id":code,"label":label,"hours":hours}
            if visible(side):data.update(ready=ready(s,pid,code,at),**deepcopy(m["cooldowns"].get(pid+"/"+code,{})))
            row["features"].append(data)
        if visible(side):row.update(accessible=access(s,pid,side,at),occupationUnpaid=p.get("occupationUnpaid",False),capturedAt=p.get("capturedAt"),config=deepcopy(m["config"].get(pid,{})),development=development_status(s,pid,at))
        worlds.append(row)
    return {"canManage":staff,"worlds":worlds,"tasks":[deepcopy(t) for t in m["tasks"] if visible(t["side"])],
        "assets":[deepcopy(a) for a in m["assets"].values() if visible(a["side"])],
        "events":[deepcopy(e) for e in m["events"] if visible(e["side"])],"observations":[deepcopy(e) for e in m["observations"] if visible(e["side"])],
        "routes":deepcopy(m["routes"]) if staff else {},"occupation":{"count":occupation_count(s),"upkeep":occupation_count(s),
        "agreementPrices":{side:agreement_price(s,side) for side in SIDES},"priority":list(m.get("occupationPriority",[])) if staff or "republic" in sides else [],"dues":deepcopy(m["dues"]) if staff or "republic" in sides else []}}
