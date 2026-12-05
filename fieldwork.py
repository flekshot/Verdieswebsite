"""Factory consignments, settlement agreements, emergency power and dated map evidence."""
from copy import deepcopy
from collections import deque
from datetime import datetime, timezone
from secrets import token_hex

from situation import LABELS, object_control, planet_control
import access

SIDES = {"cis", "republic"}
GM = {"owner", "admin", "lead", "gm"}
PLAYER_COMMANDS = {"field_allocate", "field_promise", "field_power_select"}
STATUS = {"issued": "Выпущена", "loaded": "Погружена", "travel": "В пути", "returning":"Возвращается", "arrived": "Доставлена", "lost": "Перехвачена"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def txt(v, label, limit=400):
    require(isinstance(v, str) and 0 < len(v.strip()) <= limit, "Проверьте поле «" + label + "».")
    return v.strip()


def integer(v, low, high, label):
    require(type(v) is int and low <= v <= high, "Проверьте поле «" + label + "».")
    return v


def date(value):
    try:
        value = datetime.fromisoformat(value.replace('Z','+00:00'))
        if value.tzinfo is None: raise ValueError
        return value.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, AttributeError, OverflowError):
        raise ValueError("Укажите дату, время и часовой пояс.") from None


def model(state):
    return state.setdefault("fieldwork", {})


def rows(state, key):
    return model(state).setdefault(key, [])


def find(items, ident):
    value = next((x for x in items if x["id"] == ident), None)
    require(value is not None, "Запись не найдена.")
    return value


def planet(state, pid):
    return find(state["planets"], pid)


def scope_allowed(scope, rights, staff):
    membership = {"republic":"repMember","cis":"cisMember"}.get(scope)
    rights = rights or {}
    return scope == "public" or staff or (scope in SIDES and bool(rights.get(scope) or rights.get(membership)))


def ensure_production(state,at=None):
    """Only a confirmed factory duration starts real work; a quota is not a duration."""
    import orders,cadence,industry
    from datetime import timedelta
    at=at or orders.clock()
    if not state.get('cadence',{}).get('activatedAt'):return
    p=planet(state,'hypori');cfg=state.get('features',{}).get('config',{}).get('hypori',{})
    count=cfg.get('heavyCount') or cfg.get('count');hours=cfg.get('productionHours')
    if p.get('owner')!='cis' or type(count) is not int or count<=0:return
    data=model(state);jobs=data.setdefault('jobs',{})
    if type(hours) not in (int,float) or not 0<hours<=8760:
        data['productionReview']='Для реального выпуска Хайпори нужно подтвердить базовую длительность работы; число партии не задаёт часы.'
        return
    data.pop('productionReview',None)
    if any(j.get('spec',{}).get('planet')=='hypori' and j.get('status') not in {'completed','cancelled','lost'} for j in jobs.values()):return
    slot=cadence.slot(state,at,24);index=slot['index']
    if index is None:return
    turn=state['cadence'].get('baseTurn',1)+index-state['cadence'].get('baseDay',0)+1
    ident='production:hypori:'+str(index);batch='hypori-'+str(turn)
    if ident in jobs:return
    due=cadence.instant(slot['end']);spec=dict(planet='hypori',kind='factory',factory='hypori:production',
        count=count,asset=cfg.get('heavyAsset','droids'),powerDelta=cfg.get('powerDelta'),hours=hours,batch=batch,batchTurn=turn)
    job=dict(id=ident,side='cis',planet='hypori',spec=spec,status='queued',requiredSeconds=hours*3600,
        workSeconds=0,startedAt=at.isoformat(),lastWorkAt=at.isoformat(),releaseAt=due.isoformat())
    jobs[ident]=job
    industry.register_work(state,job,queue='factory:hypori:production',kind='factory',accelerated=True,engineer=False,at=at,source='fieldwork')


def work_condition(state,job,at):
    import engine,planet_features,industry
    p=planet(state,job['spec']['planet'])
    if p.get('owner')!=job['side'] or not engine.production(p):return 'Нет собственного работающего завода.'
    if planet_features.ground_battle(state,p['id']):return 'Реальная заводская линия находится в наземном бою.'
    if not industry.power_available(state,'income:'+p['id'],at):return 'Заводская линия не обеспечена энергией.'
    return None


def complete_material_work(state,job,at):
    job.update(status='completed',workRate=0,completedAt=at.isoformat())
    issue(state,at)


def issue(state,at=None):
    """Release an actually completed batch once, preserving its calendar quota."""
    import orders
    at=at or orders.clock()
    for job in model(state).setdefault('jobs',{}).values():
        if job.get('status')!='completed' or job.get('releasedAt') or at<orders.instant(job['releaseAt']):continue
        spec=job['spec'];batches=rows(state,'batches')
        if not any(b['id']==spec['batch'] for b in batches):
            batches.append(dict(id=spec['batch'],turn=spec['batchTurn'],source=spec['planet'],side=job['side'],
                asset=spec['asset'],status='issued',count=spec['count'],powerDelta=spec['powerDelta'],
                at=at.isoformat(),completedAt=job['completedAt'],productionJob=job['id'],recipient=None,destination=None,carrier=False))
        job['releasedAt']=at.isoformat()


def next_deadline(state,at=None):
    import orders
    at=at or orders.clock()
    dates=[orders.instant(j['releaseAt']) for j in state.get('fieldwork',{}).get('jobs',{}).values()
           if j.get('status')=='completed' and not j.get('releasedAt') and orders.instant(j['releaseAt'])>at]
    return min(dates,default=None)


def beneficiary(state, batch):
    if batch["recipient"] == "garrison":
        return batch["source"]
    unit = state.get("council", {}).get("units", {}).get(batch["recipient"], {})
    return unit.get("planet") if unit.get("status") != "transit" else None


def delivery_route(state, src, dst):
    from engine import neighbors, paths_for
    supplied = paths_for(state, "cis")
    if src not in supplied or dst not in supplied:
        return []
    parents = {src: None}
    pending = deque([src])
    while pending:
        node = pending.popleft()
        if node == dst:
            path = []
            while node is not None:
                path.append(node)
                node = parents[node]
            return list(reversed(path))
        for other in neighbors(state, node):
            if other in supplied and other not in parents:
                parents[other] = node
                pending.append(other)
    return []


def reachable(state, src, dst):
    return bool(delivery_route(state, src, dst))


def release_carrier(state,batch):
    if batch["carrier"]:
        state["inventory"]["cis"]["transport"]["ready"]+=1
        batch["carrier"]=False


def intercept(state,batch_id,qty=1):
    batch=find(rows(state,"batches"),batch_id)
    require(batch["status"]=="travel" and type(qty) is int and qty==batch["count"],"Можно перехватить реальную партию в пути один раз.")
    batch["status"]="lost"
    if batch.get("reservation"):
        import formations
        formations.release(state,batch["reservation"])
    release_carrier(state,batch)


def shipment(state,a,at=None):
    import orders,formations,planet_features as pf
    at=orders.clock() if at is None else pf.instant(at)
    batch=find(rows(state,"batches"),a.get("id"))
    if a["type"]=="field_allocate":
        require(batch.get("side")=="cis" and batch.get("source")=="hypori" and type(batch.get("count")) is int and batch["count"]>0,
                "Выбор относится только к одной реально выпущенной заводской партии КНС.")
        require(planet(state,batch["source"]).get("owner")=="cis","Источник партии больше не доступен КНС.")
        require(batch["status"]=="issued","Погруженная партия уже получила назначение.")
        dest=a.get("recipient")
        require(dest in ("garrison","cis_army1","cis_army2"),"Укажите гарнизон или полевую армию.")
        if dest!="garrison":
            delta=batch.get("powerDelta")
            require(isinstance(delta,(int,float)),"Сначала задайте утверждённый прирост мощности фактической партии.")
            formations.guard(state,dest,delta,slots=0,at=at)
        batch["recipient"]=dest
        return
    transitions={"issued":"loaded","loaded":"travel","travel":"arrived"}
    old=batch["status"]
    require(old in transitions and a.get("next")==transitions[old],"Порядок доставки изменился. Обновите карточку.")
    dst=beneficiary(state,batch)
    require(dst and batch["recipient"],"Сначала назначьте получателя с известным местоположением.")
    route = delivery_route(state,batch["source"],dst)
    require(route,"Для доставки требуется открытый снабжаемый маршрут КНС.")
    if old=="issued":
        batch["destination"]=dst
        if dst!=batch["source"]:
            vessels=state["inventory"]["cis"]["transport"]
            require(vessels["ready"]>0,"Для межпланетной доставки нужен транспорт в строю.")
            vessels["ready"]-=1;batch["carrier"]=True
        if batch["recipient"]!="garrison":
            batch["shipmentNumber"]=batch.get("shipmentNumber",0)+1
            batch["reservation"]="factory:"+batch["id"]+":"+str(batch["shipmentNumber"])
            formations.reserve(state,batch["recipient"],batch["powerDelta"],0,batch["reservation"],at=at)
    else:
        require(dst==batch["destination"],"Получатель сменил позицию. Ведущий может вернуть партию для нового назначения.")
    batch["route"]=route
    if old=="loaded":
        from datetime import timedelta
        duration=pf.route_hours(state,route,"cis")
        batch.update(departedAt=at.isoformat(),arrivalAt=(at+timedelta(hours=duration)).isoformat())
    if old=="travel":
        require(batch.get("arrivalAt") and at>=pf.instant(batch["arrivalAt"]),"Время реального маршрута ещё не прошло.")
        if batch["recipient"]!="garrison" and not formations.arrive(state,batch["reservation"],at=at):
            batch["waitingReason"]="Соединение разделено: партия ждёт объединения без повторного начисления.";return
    batch["status"]=transitions[old]
    if batch["status"]=="arrived":
        release_carrier(state,batch)
        reserve=state["inventory"]["cis"][batch.get("asset","droids")]
        reserve["ready"]+=batch["count"]


def convoy_report(state, a, at):
    batch = find(rows(state, "batches"), a.get("id"))
    pid = a.get("planet")
    require(batch["status"] == "travel" and batch["carrier"] and pid in batch.get("route", []),
            "Укажите систему на маршруте отправленного межпланетного транспорта.")
    notes = batch.setdefault("sightings", [])
    if a["type"] == "field_reveal":
        source = txt(a.get("source"), "Источник сведений")
        require(not any(n["planet"] == pid and n["status"] == "seen" and n["at"] >= batch["history"][-1]["at"] for n in notes),
                "Обнаружение в этой системе уже опубликовано.")
        message = "Разведка обнаружила транспорт с дроидами. Источник — " + source
        status = "seen"
    else:
        op = find(state["operations"], a.get("operation"))
        require(op["planet"] == pid and op["status"] == "done" and op.get("achieved") and op["kind"] in ("space","sabotage","assault","defense"),
                "Нужен подходящий завершённый вылет с достигнутой целью в этой системе.")
        require(any(n["planet"] == pid and n["status"] == "seen" and date(op["finished"]) >= date(n["at"]) >= date(batch["history"][-1]["at"]) for n in notes),
                "Этот вылет должен состояться после получения разведданных о текущей отправке.")
        require(not any(b.get("interceptOperation") == op["id"] for b in rows(state, "batches")),
                "Результат вылета уже использован для перехвата.")
        message = "Подтверждён перехват транспорта с дроидами. " + txt(a.get("report"), "Итог вылета")
        intercept(state, batch["id"])
        batch["interceptOperation"] = op["id"]
        status = "lost"
    notes.append(dict(planet=pid, at=at, status=status, text=message))
    rows(state, "reports").append(dict(id=token_hex(7),planet=pid,scope="republic",at=at,text=message))


def power_choices(state,pid,stage,side):
    if side not in SIDES:
        return []
    p=planet(state,pid)
    names=[obj.get("name") for n,obj in enumerate(p["stages"]) if n!=stage and obj.get("owner")==side and not obj.get("destroyed")]
    consumers=state.get("industry",{}).get("consumers",{})
    names.extend(obj.get("title") or obj.get("name") for obj in consumers.values()
        if obj.get("planet")==pid and obj.get("side")==side and obj.get("functional") is True
        and not obj.get("mainPowered"))
    return list(dict.fromkeys(name for name in names if isinstance(name,str) and name and len(name)<=100))


def local_action(state,a,actor,at):
    data=model(state);kind=a["type"]
    if kind=="field_fulfil":
        prom=find(rows(state,"promises"),a.get("id"))
        require(not prom.get("closed"),"Договорённость уже закрыта.")
        report=txt(a.get("report"),"Фактический результат")
        if prom["evacuees"]:
            op=find(state["operations"],a.get("operation"))
            manifest=op.get("evacTransport")
            require(op["status"]=="done" and op["planet"]==prom["planet"] and manifest,"Выберите завершённый вылет с подтверждённым прибытием транспорта.")
            allocated=[e for p in rows(state,"promises") for e in p["results"] if e.get("operation")==op["id"]]
            capacity=manifest["capacity"]
            confirmed=a.get("people")
            require(isinstance(confirmed,list) and confirmed and all(isinstance(x,str) for x in confirmed),"Укажите вывезенные группы.")
            used={x for e in prom["results"] for x in e.get("people",[])}
            require(set(confirmed)<=set(prom["evacuees"])-used and len(set(confirmed))==len(confirmed),"Кого-то уже вывезли или не было в договорённости.")
            earlier = {n for promise in rows(state,"promises") if promise["planet"] == prom["planet"]
                       for result in promise["results"] for n in result.get("people", [])}
            require(not earlier.intersection(confirmed),"Эвакуация этих пассажиров из поселения уже подтверждена.")
            require(len(confirmed)+sum(len(x["people"]) for x in allocated)<=capacity,"У подтверждённого рейса не хватает мест.")
            prom["results"].append(dict(report=report,time=at,operation=op["id"],capacity=capacity,carrier=manifest["carrier"],people=confirmed))
            prom["closed"]=len(used)+len(confirmed)==len(prom["evacuees"])
        else:
            prom["results"].append(dict(report=report,time=at));prom["closed"]=True
        return prom["planet"]
    p=planet(state,a.get("planet")); i=integer(a.get("stage"),0,len(p["stages"])-1,"Объект")
    obj=p["stages"][i]
    if kind=="field_promise":
        who=a.get("evacuees",[])
        require(isinstance(who,list) and len(who)<=100,"Проверьте список мест.")
        names=[txt(x,"Пассажир или группа на одно место",100) for x in who]
        require(len(set(names))==len(names),"Группы должны различаться.")
        rows(state,"promises").append(dict(id=token_hex(7),planet=p["id"],stage=i,actor=actor,
            local=txt(a.get("local"),"Условие жителей"),pledge=txt(a.get("pledge"),"Ответное обязательство"),
            due=date(a.get("due")),evacuees=names,closed=False,results=[],at=at))
    else:
        key=f"{p['id']}/{i}"
        powers=data.setdefault("power",{})
        require(not obj.get("destroyed") and not obj["working"],"Требуется повреждённый или остановленный объект.")
        if kind=="field_power_open":
            require(key not in powers or powers[key]["closed"],"На объекте уже действует аварийное питание.")
            options=a.get("options")
            require(isinstance(options,list) and len(options)==2,"Укажите два потребителя.")
            options=[txt(x,"Потребитель",100) for x in options]
            choices=power_choices(state,p["id"],i,a.get("side"))
            require(options[0]!=options[1] and set(options)<=set(choices),"Выберите два доступных объекта на этой планете.")
            powers[key]=dict(planet=p["id"],stage=i,options=options,chosen=None,closed=False,side=a.get("side"),at=at)
            require(a.get("side") in ("republic","cis"),"Укажите сторону дежурной смены.")
        else:
            mode=powers.get(key)
            require(mode and not mode["closed"],"Нет активного режима аварийного питания.")
            mode["chosen"]=integer(a.get("chosen"),0,1,"Выбранный потребитель")
            mode["at"]=at
    return p["id"]


def command(state,a,role,actor,rights,at):
    kind=a["type"]; staff=role in GM; rights=rights or {}
    if not staff:
        require(actor and kind in PLAYER_COMMANDS,"Действие доступно ведущему.")
        access.command_guard(state,a,role,actor,rights,at)
    if kind in ("field_allocate","field_ship"):
        shipment(state,a)
        b=find(rows(state,"batches"),a["id"])
        b.setdefault("history",[]).append({"at":at,"status":b["status"],"recipient":b["recipient"]})
    elif kind in ("field_reveal", "field_intercept"):
        convoy_report(state, a, at)
    elif kind=="field_return":
        batch=find(rows(state,"batches"),a.get("id"))
        require(batch["status"] in ("loaded","travel","returning"),"Доступна только подготовленная или отправленная партия.")
        txt(a.get("reason"),"Основание возвращения")
        require(reachable(state,batch["source"],batch["source"]),"Завод недоступен для возврата партии.")
        if batch["status"]=="travel":
            import planet_features as pf
            from datetime import timedelta
            position=a.get("returnFrom")
            require(position in batch.get("route",[]),"Укажите фактический текущий узел конвоя для обратного маршрута.")
            route=list(reversed(batch["route"][:batch["route"].index(position)+1]))
            duration=pf.route_hours(state,route,"cis")
            batch.update(status="returning",returnRoute=route,returnAt=(pf.instant(at)+timedelta(hours=duration)).isoformat())
            return
        if batch["status"]=="returning":
            import planet_features as pf
            require(pf.instant(at)>=pf.instant(batch["returnAt"]),"Время фактического обратного маршрута ещё не прошло.")
            pf.route_hours(state,batch["returnRoute"],"cis")
        if batch.get("reservation"):
            import formations
            formations.release(state,batch["reservation"],at=at)
        release_carrier(state,batch)
        batch.update(status="issued",recipient=None,destination=None)
        for key in ("departedAt","arrivalAt","returnAt","returnRoute","waitingReason"):batch.pop(key,None)
        batch.setdefault("history",[]).append({"at":at,"status":"issued","reason":a["reason"]})
    elif kind in ("field_promise","field_fulfil","field_power_open","field_power_select"):
        pid=local_action(state,a,actor,at)
        from engine import entry
        if kind == "field_promise":
            label = "Договорённость с жителями. " + txt(a["local"],"Условие жителей") + " / " + txt(a["pledge"],"Обязательство")
        elif kind == "field_fulfil":
            label = "Подтверждено исполнение. " + txt(a["report"],"Отчёт")
            if a.get("people"):
                label += " · Вывезены: " + ", ".join(a["people"])
        else:
            mode = model(state)["power"][f"{pid}/{a['stage']}"]
            label = ("Аварийное питание. На выбор: " + " / ".join(mode["options"]) if kind == "field_power_open"
                     else "Аварийное питание переключено на " + mode["options"][mode["chosen"]])
        entry(state,"field",planet(state,pid)["name"]+" · "+label,ref=pid)
        state["history"][-1]["planetIds"]=[pid]
    else:raise ValueError("Неизвестное действие объекта.")


def public_snapshot(p):
    return {"planet":p["id"],"name":p["name"],"control":LABELS[planet_control(p)],"blocked":p["blocked"],
            "supplied":p["supplied"],"objects":[{"name":x["name"],"control":LABELS[object_control(p,i)],"condition":
                "Уничтожен" if x.get("destroyed") else "Работает" if x["working"] else "Остановлен"} for i,x in enumerate(p["stages"])]}


def after(before,state,a,at):
    data=model(state)
    if a["type"]=="finish_operation" and a.get("evacTransport") is not None:
        m=a["evacTransport"]
        require(isinstance(m,dict),"Проверьте транспорт вылета.")
        require(before["inventory"]["republic"]["transport"]["ready"]>0,"В составе нет доступного транспорта для подтверждения рейса.")
        op=find(state["operations"],a["id"])
        op["evacTransport"]={"carrier":txt(m.get("carrier"),"Фактически прибывший транспорт",160),
                             "capacity":integer(m.get("capacity"),1,10000,"Число подтверждённых мест")}
    for mode in data.get("power",{}).values():
        obj=planet(state,mode["planet"])["stages"][mode["stage"]]
        if not mode["closed"] and (obj.get("destroyed") or obj["working"]):
            mode.update(closed=True,ending="Объект уничтожен" if obj.get("destroyed") else "Полное питание восстановлено",at=at)
    # Store facts visible at publication. Later reports never rewrite an older snapshot.
    additions=[]
    for row in state["history"][len(before["history"]):]:
        if row.get("private"):continue
        for pid in row.get("planetIds",[]):
            additions.append((row["id"],row["time"],"public",pid,row["text"]))
    for section,key in (("council","log"),("frontline","events"),("fieldwork","reports"),
                        ("strategy","events"),("defenseIntel","log")):
        old_rows=before.get(section,{}).get(key,[])
        for row in state.get(section,{}).get(key,[])[len(old_rows):]:
            if row.get("planet") and row.get("scope") in ("public","republic","cis"):
                additions.append((row["id"],row["at"],row["scope"],row["planet"],row["text"]))
    known = {}
    previous_batches = {b["id"]: b for b in before.get("fieldwork",{}).get("batches",[])}
    for batch in data.get("batches",[]):
        old = previous_batches.get(batch["id"])
        if old and (old["status"],old["recipient"]) == (batch["status"],batch["recipient"]):
            continue
        recipient = {"garrison":"местный гарнизон","cis_army1":"армия дроидов №1","cis_army2":"армия дроидов №2"}.get(batch["recipient"])
        message = planet(state,batch["source"])["name"]+" · Фактическая партия "+state["assetNames"].get(batch.get("asset","droids"),batch.get("asset","droids"))+", сутки " + str(batch["turn"]) + ". " + STATUS[batch["status"]]
        if recipient:
            message += ". Получатель — " + recipient
        places = {batch["source"]}
        if batch["status"] == "arrived" and batch.get("destination"):
            places.add(batch["destination"])
        for pid in sorted(places):
            additions.append((token_hex(7),at,"cis",pid,message))
    for ident,published,scope,pid,text in additions:
        current=next((p for p in state["planets"] if p["id"]==pid),None)
        if current:
            if scope not in known:
                import council
                view = council.project(state, "player", rights={scope: True}, now=datetime.fromisoformat(at))
                known[scope] = list(view["units"].values())
            snapshot = public_snapshot(current)
            snapshot["forces"] = [u["name"] for u in known[scope] if u.get("planet") == pid]
            rows(state,"chronicle").append({"id":str(ident)+"/"+pid,"at":published,"scope":scope,"planet":pid,"text":text,"snapshot":snapshot})


def project(state,role,rights):
    d=state.get("fieldwork",{});staff=role in GM
    items=list(d.get("chronicle",[]))
    indexed={(e["id"],e["planet"]) for e in items}
    # Older saves may have historical entries but no saved contemporary snapshot.
    for row in state["history"]:
        if row.get("private"):continue
        for pid in row.get("planetIds",[]):
            ident=str(row["id"])+"/"+pid
            if (ident,pid) not in indexed:items.append(dict(id=ident,at=row["time"],scope="public",planet=pid,text=row["text"],snapshot=None))
    public_promises=[{k:v for k,v in p.items() if staff or k!="actor"} for p in d.get("promises",[])]
    shipments = [{k:v for k,v in batch.items() if staff or k not in ("sightings","interceptOperation")}
                 for batch in d.get("batches",[])] if scope_allowed("cis",rights,staff) else []
    power_options={}
    if staff:
        for world in state["planets"]:
            groups=power_options[world["id"]]={}
            for i,obj in enumerate(world["stages"]):
                if obj.get("working") or obj.get("destroyed"):continue
                sides={side:power_choices(state,world["id"],i,side) for side in sorted(SIDES)}
                groups[i]={side:choices for side,choices in sides.items() if len(choices)>=2}
    return deepcopy({"powerOptions":power_options,"batches":shipments,
                     "productionReview":d.get("productionReview") if staff or rights.get("cisCommander") else None,
                     "reports":[r for r in d.get("reports",[]) if scope_allowed(r["scope"],rights,staff)],
                     "promises":public_promises,"power":list(d.get("power",{}).values()),
                     "chronicle":sorted((e for e in items if scope_allowed(e["scope"],rights,staff)),key=lambda x:x["at"])})
