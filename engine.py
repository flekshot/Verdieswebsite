"""Deterministic campaign transitions except timestamp, record id and d10.

The HTTP layer commits the returned value under an optimistic version check.
A rejected action leaves the caller's input untouched.
"""
import council
import frontline
import fieldwork
import strategy
import defense
import cadence
import formations
import planet_features
import commerce
import access
import integrity
import combat
import installations
import military
import logistics
import industry
import governance
import autonomy
import reserve as reserve_army
from collections import deque
from copy import deepcopy
from secrets import randbelow, token_hex

import situation

import orders

from seed import BRIEFING, CATALOG, D10, DEPOTS, EDGES, GROUPS, SCENARIO_VERSION, SIDES, SUGGESTIONS, TARIFFS, WORLDS, NEUTRALS, FEATURES, WORLD_LORE

GM = {"owner", "admin", "gm", "lead"}
KINDS = {"infantry", "repair", "fortify", "rescue", "diplomacy", "defense", "trade", "other", *TARIFFS}
COMBAT = {"assault", "space", "defense", "sabotage"}
CARE = {"draft", "published", "active"}
ASSET_NAMES = {"crew": "Личный состав", "garrison":"Гарнизон", "at-te": "AT-TE",
               "transport":"Транспорт", "droids":"Дроиды B1/B2", "heavy":"Тяжёлое подразделение",
               "repairKit":"Ремкомплект", "engineerKit":"Инженерный комплект",
               "artillery":"Комплект артиллерии", "shield":"Комплект щитов", "armor":"Бронетехника",
               "infantry":"Пехота", "air":"Авиационная поддержка", "orbital":"Орбитальная поддержка"}
ASSET_STATUSES = {"ready", "damaged", "lost", "repairing"}
COEFFICIENTS = (0, 25, 50, 100, 100)


def uid():
    return token_hex(7)


def now():
    return orders.clock().isoformat()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def word(value, default="", limit=2000):
    if value is None:
        return default
    require(isinstance(value, str), "Проверьте текстовое поле")
    value = value.strip()
    require(len(value) <= limit, f"Максимальная длина текста — {limit} символов")
    return value or default


def number(value, low, high, label="Значение"):
    require(type(value) is int and low <= value <= high, f"{label}: укажите целое число от {low} до {high}")
    return value


def flag(value, label):
    require(type(value) is bool, f"Проверьте флаг «{label}»")
    return value


def find(rows, key, label):
    for row in rows:
        if row["id"] == key:
            return row
    raise ValueError(f"{label}: запись не найдена")


def entry(state, kind, text, private=False, ref=None):
    state["history"].append({"id":uid(),"time":now(),"turn":state["turn"]["number"],
                             "kind":kind,"text":text,"private":private,"ref":ref})


def movement(s, side, amount, label, ref=None, private=False, at=None):
    if amount == 0:
        return
    remaining = s["treasury"][side] + amount
    free=commerce.available(s,side,at or orders.clock()) if amount<0 else s["treasury"][side]
    require(remaining >= 0 and (amount>=0 or free+amount>=0), f"Недостаточно свободных ОР. Требуется {-amount}, доступно {free} после резервов.")
    s["treasury"][side] = remaining
    s["ledger"].append({"id":uid(), "turn":s["turn"]["number"], "time":cadence.stamp(at) if at else now(), "side":side,
                        "amount":amount,"balance":remaining,"reason":label,"ref":ref,"private":private})


def initial_state():
    planets = []
    for pid, name, owner, base, defense, difficulty, desc, bonus, production, stages in WORLDS:
        planets.append({"id":pid,"name":name,"owner":owner,"originalOwner":owner,"description":desc,
                        "base":base,"defense":defense,"stability":4 if owner=="republic" else 3,"difficulty":difficulty,"bonus":bonus,
                        "productionIndex":production,"blocked":False,"restored":True,"handedOver":False,
                        "corridor":None, "handoverReason":"","garrison":True,
                        "stages":[{"name":x,"owner":owner,"working":True,"attempts":0} for x in stages]})
    s = {"title":"Война за Внешнее Кольцо","rulesVersion":"3.0 / LEAD-036–038", "rulesSchema":"3.0","briefing":BRIEFING,
         "turn":{"number":1,"status":"ready","used":0,"offensiveUsed":False},
         "treasury":{"republic":50,"cis":20},"rotation":{"index":0,"cycle":1,"flights":0},
         "startupGrant":{"amounts":{"republic":50,"cis":20},"credited":True,"pending":True},
         "startingTemplate":True,"scenarioVersion":SCENARIO_VERSION,"nominalIncome":{"republic":7,"cis":16},
         "groups":[dict(zip(("id","name","members","role","duration"),g)) for g in GROUPS],
         "edges":[list(e) for e in EDGES],"blockedEdges":[],"planets":planets,
         "tariffs":dict(TARIFFS),"suggestions":deepcopy(SUGGESTIONS),
         "catalog":[dict(zip(("id","group","title","outcome","kind","effect"),x)) for x in CATALOG],
         "operations":[],"history":[],"ledger":[],"effects":[],"agreements":[],
         "inventory":{side:{key:{mode:0 for mode in sorted(ASSET_STATUSES)} for key in ASSET_NAMES} for side in SIDES},
         "assetNames":dict(ASSET_NAMES),"quotas":[],"initiative":[],
         "intelligence":[],"initiativeOptions":list(D10),"summaries":[],
         "streaks":{"win":0,"loss":0},"endings":[],"ended":None}
    add_neutrals(s)
    apply_world_lore(s)
    for p in s["planets"]:
        p["bonus"] = FEATURES.get(p["id"],p["bonus"])
    logistics.ensure(s,fresh=True)
    industry.ensure(s,fresh=True)
    governance.ensure(s)
    reserve_army.ensure(s)
    recompute(s)
    integrity.ensure(s, fresh=True)
    combat.ensure(s, fresh=True)
    installations.ensure(s)
    military.ensure(s)
    council.prepare_starting_forces(s, orders.clock(), initialize=True)
    return s


def add_neutrals(s):
    present = {p["id"] for p in s["planets"]}
    for pid, name, feature in NEUTRALS:
        if pid not in present:
            s["planets"].append({"id":pid,"name":name,"owner":"neutral","originalOwner":"neutral",
                "isNeutral":True,"originalNeutral":True,"description":"Исходно независимый мир. Доступ через соглашение либо завершённый военный захват трёх рубежей.",
                "base":0,"defense":3,"stability":4,"difficulty":None,"bonus":feature,"productionIndex":2,
                "blocked":False,"restored":True,"handedOver":False,"corridor":None,"handoverReason":"",
                "garrison":True,"stages":[{"name":name,"owner":"neutral","working":True,"attempts":0}
                    for name in ("Орбитальный доступ","Основной наземный узел","Административный центр и объект особенности")]})


def apply_world_lore(s):
    for world in s.get("planets",[]):
        if world.get("loreVersion")=="2.8" or world["id"] not in WORLD_LORE:continue
        reference=deepcopy(WORLD_LORE[world["id"]])
        world["description"]=reference.pop("description")
        world["lore"]=reference
        world["loreVersion"]="2.8"


def upgrade_state(s):
    if s.get("rulesSchema") in {"2.8","3.0"}:
        previous=s.get('rulesSchema')
        integrity.ensure(s);combat.ensure(s);installations.ensure(s);military.ensure(s)
        logistics.ensure(s);industry.ensure(s);governance.ensure(s);autonomy.ensure(s);reserve_army.ensure(s)
        if previous!='3.0':
            at=orders.clock()
            s['supplyUpgrade']={'from':previous,'at':cadence.stamp(at),'preservedHistory':True,
                'notice':'Оплаты, потери и время сохранены. Неподтверждённые запасы, борта и паспорта требуют фактической сверки A.'}
            if cadence.active(s):
                index=max(0,int((at-cadence.instant(s['cadence']['anchor'])).total_seconds()//43200))
                s['cadence'].setdefault('processed',{})['supply']=index
                s['timelineAt']=cadence.stamp(at)
            s['rulesSchema']='3.0';s['rulesVersion']='3.0 / LEAD-036–038';s['briefing']=BRIEFING
        for p in s.get('planets',[]):
            if p.get('originalOwner')=='neutral':
                planet_features.ensure(s).setdefault('config',{}).setdefault(p['id'],{})['developmentDays']=3
        apply_world_lore(s)
        return s
    if s.get("rulesSchema") in ("2.6","2.7"):
        integrity.ensure(s)
        combat.ensure(s)
        s["rulesSchema"]="2.8"
        s["rulesVersion"]="2.8 / LEAD-034"
        s["briefing"]=BRIEFING
        s.setdefault("tariffs",{}).update(TARIFFS)
        s["engineeringUpgrade"]={"from":"2.6","source":"LEAD-030–034","preservedHistory":True,
            "notice":"Исторические оплаты и потери сохранены; новые цены применяются к новым действиям. Срок освоения нейтралов требует настройки."}
        installations.ensure(s)
        military.ensure(s)
        apply_world_lore(s)
        return upgrade_state(s)
    if s.get("rulesSchema") == "2.5":
        integrity.ensure(s)
        combat.ensure(s)
        s["rulesSchema"] = "2.6"
        s["rulesVersion"] = "2.6 / LEAD-028/029"
        s["briefing"] = BRIEFING
        s["combatUpgrade"] = {"from":"2.5", "source":"LEAD-028/029", "preservedHistory":True,
                              "notice":"Неподтверждённая прочность сыгранных сил требует фактического учёта; потери и деньги сохранены."}
        return upgrade_state(s)
    previous=s.get("rulesSchema",s.get("rulesVersion","2.0"))
    # Remap stable references only. Historical prose and already played losses stay intact.
    aliases={"kamino":"ord-cestus","rishi":"orto-plutonia","rothana":"abafar"}
    def remap(value):
        if isinstance(value,str):return aliases.get(value,value)
        if isinstance(value,list):return [remap(x) for x in value]
        if isinstance(value,dict):return {aliases.get(k,k):remap(v) for k,v in value.items()}
        return value
    migrated=remap(s);s.clear();s.update(migrated)
    definitions={row[0]:row for row in WORLDS}
    for p in s.get("planets",[]):
        if p["id"] in aliases.values():
            data=definitions[p["id"]]
            p.update(name=data[1],description=data[6],productionIndex=data[8],legacyId=next(k for k,v in aliases.items() if v==p["id"]))
            for old,name in zip(p["stages"],data[9]):old["name"]=name
        if p.get("isNeutral") and not p.get("stages"):
            p.update(originalNeutral=True,defense=3,stability=4,productionIndex=2,garrison=True)
            p["stages"]=[{"name":n,"owner":"neutral","working":True,"attempts":0} for n in
                ("Орбитальный доступ","Основной наземный узел","Административный центр и объект особенности")]
    old_edges=s.get("edges",[])
    s["legacyEdges"]=deepcopy(old_edges)
    s["edges"]=[list(e) for e in EDGES]
    s["blockedEdges"]=[e for e in s.get("blockedEdges",[]) if e in s["edges"] or list(reversed(e)) in s["edges"]]
    add_neutrals(s)
    s["rulesSchema"] = "2.5"
    s["rulesUpgrade"] = {"from":previous,"turn":s["turn"]["number"],"preservedHistory":True,"source":"LEAD-027"}
    s["rulesVersion"] = "2.5 / LEAD-027"
    s["briefing"]=BRIEFING
    s["startingTemplate"]=False
    s["startupGrant"]={"credited":False,"pending":False,"legacy":True}
    s["tariffs"].update(TARIFFS)
    for obsolete in ("infantry","repair","fortify"):
        s["tariffs"].pop(obsolete,None)
    for p in s["planets"]:
        p["bonus"] = FEATURES.get(p["id"],p.get("bonus",""))
    # Preserve old financial and combat facts, but never silently guess missing
    # arrival timestamps or perpetuate explicitly removed bonus generators.
    reviews=[]
    model=s.get("strategy",{})
    for row in model.get("agreements",[]):
        if not row.get("startAt") and row.get("at"):
            try:
                from datetime import timedelta
                row.update(startAt=cadence.stamp(row["at"]),expiresAt=cadence.stamp(cadence.instant(row["at"])+timedelta(hours=72)))
            except ValueError:reviews.append({"type":"agreement","id":row.get("id"),"reason":"Не подтверждено фактическое время начала"})
    for row in model.get("temporary",[]):
        if not row.get("expiresAt"):
            row["legacyStatus"]=row.get("status");row["status"]="timing_review"
            reviews.append({"type":"temporary","id":row.get("id"),"reason":"Нужно подтвердить фактическое прибытие; старый номер хода не заменяет время"})
    for code in ("ord-cestus","orto-plutonia","abafar"):
        if code in model.get("config",{}):
            model.setdefault("legacyConfig",{})[code]=model["config"].pop(code)
    for row in model.get("grants",[]):
        if row.get("kind") in ("free_group","automatic_sabotage","equipment_discount") and not row.get("used"):
            row.update(used="retired-by-LEAD-026",retired=True)
    s["migrationReview"]=reviews
    recompute(s)
    return upgrade_state(s)


def worlds(s):
    return {p["id"]:p for p in s["planets"]}


def neighbors(s, node):
    for edge in s["edges"]:
        if edge not in s["blockedEdges"] and edge[::-1] not in s["blockedEdges"] and node in edge:
            yield edge[1] if edge[0] == node else edge[0]


def allowed_transit(p, side):
    if p["blocked"]:
        return False
    if p.get("originalOwner")=="neutral" and p["owner"]=="neutral":
        return side in p.get("transitSides",[]) and p["stages"][0]["owner"] in ("neutral",side)
    if p["corridor"] == side:
        return True
    return p["owner"] == side and p["stages"][0]["owner"] == side


def production(p):
    if p.get("productionIndex") is None or not p.get("stages"):
        return False
    obj = p["stages"][p["productionIndex"]]
    return p["restored"] and obj["working"] and not obj.get("destroyed") and obj["owner"] == p["owner"]


def controlled(p, side):
    return p["owner"] == side and all(x["owner"] == side for x in p["stages"])


def paths_for(s, side, at=None):
    ws = worlds(s)
    queue = deque()
    routes = {}
    hub=logistics.ensure(s)['hubs'][side]
    roots=[hub['planet']] if logistics._hub_ready(s,side,at or orders.clock()) else []
    for depot in roots:
        p = ws.get(depot)
        if p is None:continue
        if p["owner"] == side and allowed_transit(p,side):
            routes[depot] = [depot]
            queue.append(depot)
    visited = dict(routes)
    while queue:
        node = queue.popleft()
        for other in neighbors(s,node):
            if other in visited:
                continue
            p = ws[other]
            endpoint_ok = allowed_transit(p,side)
            through_ok = endpoint_ok
            if side == 'cis':
                if logistics._blocked(s,other,side,at):
                    continue
                if p.get('owner') == 'neutral':
                    through_ok = logistics._passage(s,other,side,at or orders.clock(),transit=True)
            if endpoint_ok or through_ok:
                path = visited[other] = [other, *visited[node]]
                if endpoint_ok:
                    routes[other] = path
                if through_ok:
                    queue.append(other)
    return routes


def recompute(s,at=None):
    at=at or orders.clock()
    planet_features.sync_transit(s,at)
    routes = {side:paths_for(s,side,at) for side in SIDES}
    s["income"] = {side:0 for side in SIDES}
    for p in s["planets"]:
        side = p["owner"]
        if side=="neutral":
            rights=p.get("transitSides",[])
            route=next((routes[x].get(p["id"],[]) for x in rights if routes[x].get(p["id"])),[])
            p.update(supplied=bool(route),supplyPath=route,progress=sum(x["owner"]!="neutral" for x in p["stages"]),
                     status="Независимый мир",productionActive=bool(route) and production(p),income=0,
                     supplyReason="Договорный маршрут открыт" if route else "Нужен договор или подтверждённое разрешение на проход")
            continue
        route = routes[side].get(p["id"],[])
        p["supplied"] = bool(route)
        p["supplyPath"] = route
        target = "cis" if p["originalOwner"] == "republic" else "republic"
        p["progress"] = sum(x["owner"] == target for x in p["stages"])
        contested = any(x["owner"] != side for x in p["stages"])
        p["status"] = ("Блокирована" if p["blocked"] else "Оспаривается" if contested else
                       "Восстановление" if not p["restored"] else "Республика" if side == "republic" else "КНС")
        q=logistics.stock(s,p['id']);bonus=industry.income_addition(s,p['id'])
        neutral=p.get('originalOwner')=='neutral'
        development=planet_features.development_status(s,p['id'],at)
        base=2 if neutral else p['base']
        income_obj=p['stages'][p['productionIndex']] if p.get('productionIndex') is not None else {}
        consumer=industry._consumer(s,'income:'+p['id'])
        powered=industry.power_available(s,'income:'+p['id'],at) if consumer else income_obj.get('powered',True) is True
        gate=('not_controlled' if not controlled(p,side) else 'developing' if neutral and not development['ready'] else
              'income_node' if not production(p) else 'power' if not powered else
              'route' if not route or p.get('blocked') else 'unconfirmed_stock' if not q.get('known') else
              'empty_stock' if q['free']<=0 else 'active')
        p.update(economicBonus=bonus,economicBase=base,economicGate=gate,development=development,
                 supplyStock={key:deepcopy(q[key]) for key in ('free','reserved','incoming','known')},
                 productionActive=production(p) and powered and q.get('known') and q['free']>0,
                 income=(base+bonus)*COEFFICIENTS[p['stability']]//100 if gate=='active' else 0)
        p["supplyReason"] = ("Орбитальная блокада" if p["blocked"] else
                             "Орбита переходит противнику" if not allowed_transit(p,side) else
                             "Нет пути к действующему тыловому центру" if not route else "Маршрут открыт")
        s["income"][side] += p["income"]
    for p in s['planets']:
        p.pop('supplyProvisional',None);p.pop('templateIncome',None)
    planet_features.apply_supply_reserves(s,at)
    for p in s["planets"]:
        p["temporaryDefense"]=planet_features.defense_bonus(s,p["id"],at)
        p["groundBattle"]=planet_features.ground_battle(s,p["id"])


def is_open(s):
    require(s["turn"]["status"] == "open", "Сначала откройте стратегический ход")


def available(s, world_id, side="republic"):
    p = worlds(s)[world_id]
    return p["owner"] == side and p["productionActive"]


def quota(s, pid, side, effect):
    return f"{s['turn']['number']}:{side}:{pid}:{effect}"


def activate_quota(s, pid, side, effect):
    key = quota(s,pid,side,effect)
    require(key not in s["quotas"], "Этот бонус уже использован в текущем ходе")
    s["quotas"].append(key)


def gain_asset(s, side, key, count=1):
    s["inventory"][side][key]["ready"] += count


def open_turn(s):
    if s.get("rulesSchema") in ("2.5","2.6","2.7","2.8","3.0"):
        require(cadence.active(s),"Задайте единое начало кампании T0; доход начисляется по реальным суткам.")
        require(orders.clock()>=cadence.instant(s["cadence"]["anchor"]),"Время T0 ещё не наступило.")
        require(s["turn"]["status"]!="open","Текущие сутки уже открыты; новая выплата наступит через 24 часа от T0.")
        s["turn"]["status"]="open"
        return
    require(s["turn"]["status"] in {"ready", "closed"}, "Ход уже открыт")
    turn = s["turn"]["number"] + (s["turn"]["status"] == "closed")
    s["turn"] = {"number":turn, "status":"open", "used":0, "offensiveUsed":False}
    strategy.expire(s, orders.clock())
    recompute(s)
    for side in SIDES:
        movement(s,side,s["income"][side],"Доход планет в начале хода")
    for agreement in s["agreements"]:
        if agreement["start"] <= turn <= agreement["end"]:
            movement(s,"republic",1,"Поставка по торговому соглашению",agreement["id"])
    for pid, side, item in [("hypori","cis","droids"),("hypori","republic","repairKit")]:
        if available(s,pid,side):
            activate_quota(s,pid,side,"production")
            if pid == "hypori" and side == "cis":
                fieldwork.issue(s)
            else:
                gain_asset(s,side,item)
    strategy.open_turn(s, orders.clock())
    entry(s,"turn",f"Открыт стратегический ход {turn}. Начислен доход планет.")


def close_turn(s):
    is_open(s)
    if cadence.active(s):
        require(not any(o["status"]=="active" for o in s["operations"]),"Сначала завершите текущий вылет.")
        evaluate_endings(s,orders.clock())
        s["turn"]["status"]="closed"
        entry(s,"turn","Суточная сводка закрыта. Расписание и доход продолжаются по T0.")
        return
    require(1<=s["turn"]["used"]<=2,"Для завершения хода нужен хотя бы один сыгранный вылет")
    require(not any(o["status"]=="active" for o in s["operations"]), "Сначала завершите текущий вылет")
    w = worlds(s)
    captured = sum(controlled(p,"republic") for p in w.values() if not p.get("isNeutral"))
    lost = all(controlled(w[x],"cis") for x in DEPOTS["republic"])
    stopped = all(not available(s,x,"cis") for x in DEPOTS["cis"])
    s["streaks"]["win"] = s["streaks"]["win"] + 1 if captured >= 7 and stopped else 0
    s["streaks"]["loss"] = s["streaks"]["loss"] + 1 if lost else 0
    evaluate_endings(s,orders.clock())
    s["turn"]["status"]="closed"
    s["summaries"].append({"turn":s["turn"]["number"],"used":s["turn"]["used"],"rules":s["rulesVersion"],
                           "treasury":dict(s["treasury"]),"income":dict(s["income"]),
                           "worlds":{k:{"owner":p["owner"],"status":p["status"],"income":p["income"],"progress":p["progress"],
                                        "defense":p["defense"],"stability":p["stability"]} for k,p in w.items()},
                           "rotation":dict(s["rotation"]),"endings":list(s["endings"])})
    entry(s,"turn",f"Завершён стратегический ход {s['turn']['number']}.")


def get_template(s, tid):
    return find(s["catalog"],tid,"Шаблон") if tid else {}


def compatible_operation_template(template, kind, stage):
    # The starting scenario explicitly uses its invasion template for two orbital sorties.
    return template["kind"] == kind or any(
        row.get("template") == template["id"] and row.get("kind") == kind and row.get("stage") == stage
        for row in SUGGESTIONS)


def _operation_draft(s, a):
    p = find(s["planets"],a.get("planet"),"Планета")
    template = get_template(s,a.get("template"))
    current = s["groups"][s["rotation"]["index"]]
    group = find(s["groups"], a.get("group") or template.get("group") or current["id"],"Группа")
    members=a.get("members",group["members"])
    require(isinstance(members,list) and 0<len(members)<=len(group["members"]) and
            all(isinstance(m,str) and m in group["members"] for m in members) and len(set(members))==len(members),
            "Выберите хотя бы одно формирование из указанной группы")
    kind = a.get("kind") or template.get("kind") or "other"
    require(isinstance(kind,str) and kind in KINDS,"Неизвестный тип вылета")
    require(kind!="infantry", "Отдельная покупка пехоты отменена. Состав основных сил учитывается в резерве.")
    if template:
        require(template["group"]==group["id"],"Выберите шаблон, подходящий группе")
        require(compatible_operation_template(template,kind,a.get("stage")),"Выберите шаблон для текущего типа операции.")
    emergency = flag(a.get("emergency",False),"внеочередной вылет")
    reason=word(a.get("reason"),limit=500)
    require(not emergency or reason,"Укажите причину внеочередного вылета")
    stage=a.get("stage")
    if stage is not None:
        number(stage,0,len(p["stages"])-1,"Этап")
        require(kind in COMBAT or group["id"]=="g3" and kind=="other","Обязательная цель требует боевой операции")
    army=word(a.get("army"),"5" if stage in (0,1) else "4",8)
    require(army in ("4","5"),"Укажите 4-ю или 5-ю армию")
    if stage is not None and kind != "defense":
        require(army==("5" if stage<2 else "4"),"Выбранная армия не отвечает за этот этап")
    title=word(a.get("title"),template.get("title",""),180)
    require(title,"Укажите название операции")
    landing_corridor = None
    if stage == 1 and kind in ("assault", "space"):
        landing_corridor = word(a.get("landingCorridor"),limit=200) or None
    op={"id":uid(),"title":title,"planet":p["id"],"template":template.get("id"),
        "group":group["id"],"members":list(members),"kind":kind,"army":army,"stage":stage,
        "status":"draft","briefing":word(a.get("briefing",template.get("outcome","")),limit=4000),
        "privateNote":word(a.get("privateNote"),limit=4000),"emergency":emergency,"reason":reason,
        "outcome":"","report":"","intensity":word(a.get("intensity"),limit=80),
        "primaryGoal":word(a.get("primaryGoal"),p["stages"][stage]["name"] if stage is not None else title,300),
        "extraGoal":word(a.get("extraGoal"),limit=450),
        "cost":s["tariffs"].get(kind,0),"turn":None,"created":now(),"rulesVersion":None,
        "achieved":False,"initiativeId":None,"strategyBonus":word(a.get("strategyBonus"),limit=120) or None,
        "neutralAgreement":a.get("neutralAgreement"),"landingCorridor":landing_corridor}
    return op


def create_operation(s, a):
    op = _operation_draft(s, a)
    s["operations"].append(op)
    entry(s,"draft","Черновик: "+op["title"],True,op["id"])


_OPERATION_EDIT = ("title", "planet", "group", "members", "kind", "army", "stage",
                   "briefing", "primaryGoal", "extraGoal", "emergency", "reason", "landingCorridor")


def edit_operation(s, op, action):
    require(op["status"] == "draft", "Можно редактировать только черновик вылета.")
    merged = {key: op[key] for key in _OPERATION_EDIT if key in op}
    merged.update({key: action[key] for key in _OPERATION_EDIT if key in action})
    if merged.get("group") == op.get("group"):
        template = next((row for row in s["catalog"] if row["id"] == op.get("template")), None)
        if template and compatible_operation_template(template, merged.get("kind"), merged.get("stage")):
            merged["template"] = template["id"]
    elif "members" not in action:
        merged.pop("members", None)
    if merged.get("planet") != op.get("planet") and "landingCorridor" not in action:
        merged["landingCorridor"] = None
    prepared = _operation_draft(s, merged)
    op.update({key: prepared[key] for key in (*_OPERATION_EDIT, "template", "cost")})
    entry(s,"draft","Изменён черновик: "+op["title"],True,op["id"])



def linked(s,p,side):
    routes=paths_for(s,side)
    return p["id"] in routes or any(n in routes for n in neighbors(s,p["id"]))


def stage_precheck(s,op,p):
    i=op["stage"]
    if i is None:
        return
    stage=p["stages"][i]
    if op["kind"]=="defense":
        require(p["owner"]=="republic","Для обороны выберите подконтрольный мир")
        return
    require(stage["owner"]!="republic","Эта цель уже находится под контролем Республики")
    require(all(x["owner"]=="republic" for x in p["stages"][:i]),"Завершите предыдущие этапы")
    if i >= 2:
        require(p["handedOver"],"Плацдарм должна принять 4-я армия")
    if i==0:
        require(not any(q is not p and q["originalOwner"]=="cis" and q["progress"] and not q["handedOver"] and q["owner"]=="cis" for q in s["planets"]),
                "5-я армия должна передать действующий плацдарм 4-й армии перед новым вторжением")
    if i==1 and op["kind"] in ("assault","space"):
        military.require_landing(s,p["id"],"republic",op.get("landingCorridor"),orders.clock())


def price(s,op):
    return strategy.quote_operation(s,op)


def start_operation(s,op):
    is_open(s)
    require(op["status"]=="published","Сначала опубликуйте брифинг")
    if cadence.active(s):cadence.claim_sortie(s,op,orders.clock())
    else:require(s["turn"]["used"]<2,"Уже проведены два события. Закройте ход и откройте следующий.")
    require(not any(o["status"]=="active" for o in s["operations"]), "Уже проводится вылет")
    group=s["groups"][s["rotation"]["index"]]
    require(op["emergency"] or op["group"]==group["id"],"Следующая штатная группа: "+group["name"])
    p=worlds(s)[op["planet"]]
    require(linked(s,p,"republic") or op["kind"]=="defense" and p["owner"]=="republic",
            "Цель недостижима по доступным маршрутам Республики")
    stage_precheck(s,op,p)
    cost,discount=price(s,op)
    movement(s,"republic",-cost,"Начало вылета: "+op["title"],op["id"])
    if discount:
        strategy.consume_operation(s,op,discount)
    if op["kind"]=="repair":
        engineer=next((e for e in s["effects"] if e["type"]=="engineers" and e["planet"]==p["id"] and not e["used"]),None)
        if engineer:
            engineer["used"]=True
    if op["kind"] in COMBAT:
        ally=next((e for e in s["effects"] if e["type"]=="allies" and e["planet"]==p["id"] and not e["used"]),None)
        if ally:
            ally["used"]=True
            op["alliedSupport"]=True
    op.update(status="active",turn=s["turn"]["number"],rulesVersion=s["rulesVersion"],cost=cost,started=now())
    entry(s,"operation","Начат вылет: "+op["title"],ref=op["id"])


def needs_restoration(p):
    return not p["restored"] or any(not obj["working"] and not obj.get("destroyed") for obj in p["stages"])


def restore(s,p,charge=True,side="republic"):
    require(side in SIDES and controlled(p,side),"Сначала завершите бои за объекты планеты")
    require(p["supplied"] and not p["blocked"],"Для восстановления нужно снабжение")
    require(needs_restoration(p), "Нет доступных объектов для обычного восстановления. Для уничтоженного объекта нужно отдельное решение.")
    engineer=next((e for e in s["effects"] if side=="republic" and e["type"]=="engineers" and e["planet"]==p["id"] and not e["used"]),None)
    if engineer:
        engineer["used"]=True
    p["restored"]=True
    for obj in p["stages"]:
        if not obj.get("destroyed"):
            obj["working"]=True
    entry(s,"world","Восстановлена уцелевшая инфраструктура: "+p["name"])


def apply_effect(s,effect,p,op,a):
    if not effect:
        return
    agreement_key=word(a.get("agreement"),p["id"]+":"+op["title"].casefold(),400)
    used=effect not in ("allies","engineers","intel")
    if effect=="trade":
        if p.get("isNeutral"):
            return
        if any(x["key"]==agreement_key for x in s["agreements"]):
            return
        n=s["turn"]["number"]
        s["agreements"].append({"id":op["id"],"key":agreement_key,"planet":p["id"],"start":n+1,"end":n+3,
                                "title":op["title"]})
    elif effect=="stability" and not p.get("isNeutral"):
        p["stability"]=min(4,p["stability"]+1)
    elif effect=="defense":
        p["defense"]=max(p["defense"],min(3,p["defense"]+1))
    elif effect=="intel":
        hidden=next((x for x in s["initiative"] if not x["revealed"] and x["turn"]==s["turn"]["number"] and x["status"]=="confirmed"),None)
        if hidden:
            disclose(s,hidden)
            used=True
    elif effect=="garrison":
        p["garrison"]=True
    elif effect=="disable" and a.get("object") is not None:
        i=number(a["object"],0,len(p["stages"])-1,"Объект")
        p["stages"][i]["working"]=False
        p["stages"][i].pop("strategyDisabled",None)
    elif effect in ("crew","reserves"):
        n=number(a.get("rescued",1),0,10000,"Спасённые")
        gain_asset(s,"republic","crew",n)
        op["rescued"]=n
    if effect!="objective":
        s["effects"].append({"id":op["id"],"type":effect,"title":op["title"],"planet":p["id"],
                             "turn":s["turn"]["number"],"used":used})


def _asset_transfer(s,side,item,src,dst,n):
    require(isinstance(side,str) and side in SIDES and isinstance(item,str) and item in ASSET_NAMES, "Неизвестная сторона или имущество")
    require(isinstance(src,str) and src in ASSET_STATUSES and isinstance(dst,str) and dst in ASSET_STATUSES and src!=dst,
            "Неверное изменение состояния резерва")
    number(n,1,10000,"Количество")
    stock=s["inventory"][side][item]
    require(stock[src]>=n,"Недостаточно единиц в указанном состоянии")
    stock[src]-=n
    stock[dst]+=n


def finish_operation(s,op,a):
    is_open(s)
    frontline.guard_linked_result(s, {**a, "type": "finish_operation", "id": op["id"]})
    require(op["status"]=="active" and (cadence.active(s) or op["turn"]==s["turn"]["number"]),"Этот вылет сейчас не проводится")
    outcome=a.get("outcome")
    require(outcome in ("success","partial","failure"),"Выберите исход вылета")
    report=word(a.get("report"),limit=4000)
    require(report,"Введите фактический результат")
    achieved=flag(a.get("achieved",outcome=="success"),"главная цель")
    require(not (outcome=="failure" and achieved),"При поражении основная цель не может быть достигнута")
    p=worlds(s)[op["planet"]]
    stage=op["stage"]
    if stage is not None:
        p["stages"][stage]["attempts"]+=1
        if achieved:
            stage_precheck(s,op,p)
            obj=p["stages"][stage]
            obj["owner"]="republic"
            destroyed = flag(a.get("destroyed",False),"разрушение объекта")
            if destroyed:
                obj["destroyed"] = True
                op["destroyedStage"] = stage
            obj["working"] = not obj.get("destroyed", False) and obj["working"]
            if stage==0:
                p["blocked"]=False
            if stage==1:
                p["corridor"]="republic"
            if p["owner"]!="republic" and all(x["owner"]=="republic" for x in p["stages"]):
                p.update(owner="republic",defense=1,restored=False,blocked=False,corridor=None)
                entry(s,"world","Освобождена планета: "+p["name"],ref=op["id"])
    recompute(s)
    additional=bool((op.get("extraGoal") or "").strip()) and flag(a.get("additionalAchieved",False),"дополнительная цель")
    op.update(achieved=achieved, additionalAchieved=additional, report=report,outcome=outcome,status="done",finished=now())
    if additional:
        effect=get_template(s,op["template"]).get("effect")
        if not effect:
            effect={"diplomacy":"stability","trade":"trade","rescue":"crew","recon":"intel","fortify":"defense"}.get(op["kind"])
        apply_effect(s,effect,p,op,a)
    if achieved and op["kind"]=="repair":
        if needs_restoration(p):
            restore(s,p,False)
        else:
            p["defense"]=max(p["defense"],min(3,p["defense"]+1))
    losses=a.get("losses",[])
    require(isinstance(losses,list) and len(losses)<=40,"Проверьте перечень потерь")
    op["losses"]=[]
    for loss in losses:
        require(isinstance(loss,dict),"Некорректная запись потерь")
        dst=loss.get("status","lost")
        require(dst in ("lost","damaged"),"Выберите потерю или повреждение")
        side,item,qty=loss.get("side","republic"),loss.get("item"),loss.get("count",1)
        _asset_transfer(s,side,item,"ready",dst,qty)
        op["losses"].append({"side":side,"item":item,"count":qty,"status":dst})
    s["turn"]["used"]+=1
    if not op["emergency"]:
        r=s["rotation"]
        r["flights"]+=1
        r["index"]=r["flights"] % len(s["groups"])
        r["cycle"]=r["flights"]//len(s["groups"])+1
    entry(s,"result","Завершён вылет: "+op["title"],ref=op["id"])


def disclose(s,init):
    init["revealed"]=True
    s["intelligence"].append({"id":init["id"],"turn":init["turn"],"planet":init["planet"],
                              "text":init["title"]})
    entry(s,"intel","Разведка раскрыла действие КНС: "+init["title"])


def initiative(s,a):
    is_open(s)
    if a["type"]=="roll_initiative":
        n=randbelow(10)+1
        s["initiative"].append({"id":uid(),"turn":s["turn"]["number"],"roll":n,"choice":None,
                                "title":D10[n-1],"status":"suggested","planet":None,"revealed":False,"response":None})
        return
    n=number(a.get("roll"),1,10,"Вариант d10")
    p=find(s["planets"],a.get("planet"),"Цель инициативы")
    offensive=n in (1,2,3,5,9,10)
    if n==1:
        require(p["id"]=="orto-plutonia","Действие №1 нацелено на Орто-Плутонию")
    if n==2:
        require(p["id"]=="abafar","Действие №2 нацелено на Абафар")
    target_has_republic=any(x["owner"]=="republic" for x in p["stages"])
    if offensive:
        require(target_has_republic or (n in (1,2,9,10) and p["owner"]=="republic"),
                "На выбранной цели нет объектов Республики")
        require(linked(s,p,"cis"),"КНС не имеет доступного пути к выбранной цели")
    else:
        require(p["owner"]=="cis" and p["supplied"],"Требуется снабжаемый мир КНС")
    if n==9:
        require(not p["blocked"],"Мир уже блокирован")
    if n in (4,6):
        require(p["defense"]<3,"Оборона цели уже достигла максимума")
    if n==7:
        require(s["inventory"]["cis"]["heavy"]["ready"]>0,"Нет тяжёлого резерва КНС для переброски")
    mapping={1:"space",2:"space",3:"sabotage",4:"infantry",5:"assault",6:"fortify",7:"armor",9:"space",10:"sabotage"}
    source=a.get("id")
    if source:
        init=find(s["initiative"],source,"Бросок")
        require(init["status"]=="suggested" and init["turn"]==s["turn"]["number"],"Этот бросок уже обработан или устарел")
    else:
        init=next((x for x in reversed(s["initiative"]) if x["turn"]==s["turn"]["number"] and x["status"]=="suggested"),None)
        if init is None:
            init={"id":uid(),"turn":s["turn"]["number"],"roll":None,"revealed":False,"response":None}
            s["initiative"].append(init)
    if n not in (4,6):
        movement(s,"cis",-s["tariffs"].get(mapping.get(n,""),0),"Решение штаба КНС",init["id"],True)
    init.update(choice=n,planet=p["id"],title=D10[n-1],status="confirmed",offensive=offensive)
    if offensive:
        s["turn"]["offensiveUsed"]=True
        scout=next((e for e in s["effects"] if e["type"]=="intel" and not e["used"]),None)
        if scout:
            scout["used"]=True
            disclose(s,init)
    elif n in (4,6):
        defense.apply(s,{"type":"defense_upgrade","planet":p["id"],"side":"cis"},"gm","Штаб КНС",{},orders.clock())
    elif n==7:
        s["inventory"]["cis"]["heavy"]["ready"]-=1
        p["heavyGarrison"]=p.get("heavyGarrison",0)+1
    entry(s,"cis","Штаб КНС: "+D10[n-1],True,init["id"])


def cis_response(s,a):
    is_open(s)
    init=find(s["initiative"],a.get("id"),"Инициатива")
    require(init["turn"]==s["turn"]["number"] and init["status"]=="confirmed" and init.get("offensive"),"Нет действующего наступления")
    require(not init.get("response"),"Ответ уже принят")
    resp=a.get("response")
    require(resp in ("battle","reserve","concede"),"Выберите бой, резерв или уступку объекта")
    p=worlds(s)[init["planet"]]
    if resp=="concede":
        i=number(a.get("stage"),0,len(p["stages"])-1,"Объект")
        obj=p["stages"][i]
        require(obj["owner"]=="republic","Выберите республиканский объект")
        obj["owner"]="cis"
        if i<=1:
            p["handedOver"]=False
            p["corridor"]=None
        p["defense"]=max(0,p["defense"]-1)
    elif resp=="reserve":
        item=word(a.get("item"),"infantry",40)
        require(isinstance(item,str) and item in ASSET_NAMES and s["inventory"]["republic"][item]["ready"]>0, "Выбранный резерв недоступен")
        s["inventory"]["republic"][item]["ready"]-=1
        p["garrison"]=True
    elif init["choice"]==9:
        p["blocked"]=True
    init["response"]=resp
    entry(s,"front","Ответ на действие КНС в системе "+p["name"],ref=init["id"])


def _world_action(s,a,role=None):
    kind=a["type"]
    # The owner may set baseline defense as part of initial setup, before T0 exists.
    turn=s["turn"]
    setup_defense=(kind=="set_defense" and role=="owner" and turn["status"]=="ready"
                   and turn["number"]==1 and not cadence.active(s)
                   and not s.get("cadence",{}).get("activatedAt"))
    if not setup_defense:
        is_open(s)
    p=find(s["planets"],a.get("planet"),"Планета")
    if kind=="restore_planet":
        restore(s,p,side=a.get("side",p["owner"]))
        return
    if kind=="handover":
        require(not p["handedOver"],"Плацдарм уже передан 4-й армии")
        require(p["owner"]!="republic" and all(x["owner"]=="republic" for x in p["stages"][:2]),"Требуются орбитальный доступ и захваченный плацдарм")
        reason=word(a.get("reason"),limit=600)
        require(reason,"Укажите достаточные силы и основание передачи")
        require(linked(s,p,"republic"),"Плацдарм не обеспечен снабжением")
        p.update(handedOver=True,handoverReason=reason)
        entry(s,"front","4-я армия приняла фронт: "+p["name"]+" — "+reason)
        return
    if kind=="set_blockade":
        p["blocked"]=flag(a.get("blocked"),"блокада")
        entry(s,"route",("Установлена" if p["blocked"] else "Снята")+" блокада: "+p["name"])
        return
    reason=word(a.get("reason"),limit=700)
    require(reason,"Укажите основание изменения")
    if kind=="set_object":
        i=number(a.get("stage"),0,len(p["stages"])-1,"Объект")
        obj=p["stages"][i]
        if flag(a.get("destroyed", False), "разрушение объекта"):
            obj.update(destroyed=True, working=False)
        elif "working" in a:
            working = flag(a["working"], "работоспособность")
            require(not (working and obj.get("destroyed")), "Для восстановления уничтоженного объекта нужно отдельное согласование")
            obj["working"] = working
        if a.get("owner") is not None:
            require(a["owner"] in SIDES,"Укажите сторону объекта")
            require(a["owner"]=="cis" or obj["owner"]=="republic",
                    "Захват объекта Республикой нужно оформить результатом вылета")
            obj["owner"]=a["owner"]
            if i<2 and obj["owner"]=="cis":
                p.update(handedOver=False,corridor=None)
    elif kind=="confirm_cis_capture":
        require(p["owner"]!="cis" and all(x["owner"]=="cis" for x in p["stages"]),
                "Для перехода планеты КНС должен контролировать все её объекты")
        p.update(owner="cis",defense=1,restored=False,blocked=False,handedOver=False,corridor=None)
    elif kind=="set_transit":
        side=a.get("side")
        require(side is None or side in SIDES,"Укажите доступную сторону")
        p["corridor"]=side
        p["corridorReason"]=reason
    else:
        field="defense" if kind=="set_defense" else "stability"
        p[field]=number(a.get("value"),0,3 if field=="defense" else 4)
    entry(s,"world",p["name"]+" — "+reason,private=kind=="set_defense")


def reserve(s,a):
    is_open(s)
    side=a.get("side","republic")
    item=word(a.get("item"),limit=50)
    require(side in SIDES and item in ASSET_NAMES,"Укажите сторону и вид имущества")
    count=number(a.get("count",1),1,10000,"Количество")
    reason=word(a.get("reason"),limit=500)
    require(reason,"Укажите основание изменения резерва")
    source=a.get("from")
    dst=a.get("to","ready")
    require(isinstance(dst,str) and dst in ASSET_STATUSES,"Неизвестное состояние имущества")
    if source is None:
        # Initial reserves and replenishment quantities are referee-configured in v2.
        require(dst=="ready","Новое имущество должно поступать в строй")
        if a.get("planet"):
            p=find(s["planets"],a["planet"],"Планета")
            require(p["owner"]==side and p["supplied"],"Изолированный гарнизон не получает подкрепления")
        gain_asset(s,side,item,count)
    else:
        legal=isinstance(source,str) and (source,dst) in {("ready","lost"),("ready","damaged"),("damaged","repairing"),("repairing","ready"),("lost","ready"),("damaged","ready")}
        require(legal,"Невозможный переход состояния")
        _asset_transfer(s,side,item,source,dst,count)
    entry(s,"asset",ASSET_NAMES[item]+" × "+str(count)+" — "+reason)


def bonus(s,a):
    is_open(s)
    pid=a.get("planet")
    choices={"geonosis":("heavy","engineerKit")}
    require(isinstance(pid,str) and pid in choices and available(s,pid),"Этот заводской бонус сейчас недоступен")
    item=a.get("item")
    require(item in choices[pid],"Выберите один доступный комплект")
    activate_quota(s,pid,"republic","production")
    gain_asset(s,"republic",item)
    entry(s,"asset","Получено: "+ASSET_NAMES[item])


def player_action(kind):
    return kind in ("council_vote","council_recon","council_proposal","council_order","council_clear_order","council_recall","front_response",
        "formation_split_request","formation_merge_request","combat_retreat","combat_resume","military_evacuation",
        "feature_use","feature_priority","feature_upkeep","create_operation","edit_operation","start_operation","cancel_operation","set_operation_bonus") \
        or kind in fieldwork.PLAYER_COMMANDS or isinstance(kind,str) and kind.startswith(("commerce_","advisory_","industry_","logistics_"))


def fulfill_purchases(s,at):
    """Apply each paid, physically fulfilled result once inside the transaction."""
    for row in commerce.pending_fulfillments(s):
        spec=row["spec"];kind=row["kind"];side=row["side"]
        pid=spec.get("planet") or spec.get("target")
        if kind.startswith("defense_"):
            p=worlds(s)[pid];tier=int(kind[-1])
            require(p["owner"]==side and p["defense"]==tier-1 and p["supplied"] and not p["blocked"],"Условия покупки обороны изменились.")
            p.update(defense=tier,garrison=True)
        elif kind=="agreement":
            strategy.agreement(s,{"planet":pid,"side":side,"_prepaid":True,"_fulfillmentId":row["id"]},at)
        elif kind=="recon":
            defense.observe(s,pid,side,"Подтверждённая разведка из магазина",at,"commerce:"+row["id"])
        elif kind=="sabotage":
            strategy.ensure(s)["purchases"].append({"id":row["id"],"side":side,"item":"sabotage","planet":pid,
                "stage":spec.get("stage"),"turn":s["turn"]["number"],"cost":row["paid"],"status":"pending","at":cadence.stamp(at)})
        elif kind.startswith("group_"):
            p=worlds(s)[pid];stage=spec.get("stage")
            require(type(stage) is int and 0<=stage<len(p["stages"]),"Укажите конкретный рубеж отдельной группы.")
            require(p["stages"][stage]["owner"]!=side,"Целевой рубеж уже свой.")
            require(stage==0 or p["stages"][stage-1]["owner"]==side,"Не обеспечен доступ к предыдущему рубежу.")
            tier=int(kind[-1]);composition=deepcopy(strategy.COMPOSITIONS[tier])
            group={"id":row["id"],"side":side,"tier":tier,"planet":pid,"stage":stage,"title":spec.get("title","Отдельная группа"),
                "turn":s["turn"]["number"],"status":"active","cost":row["paid"],"composition":composition,"remaining":deepcopy(composition),
                "at":cadence.stamp(at),"outcome":None,"report":None,"releases":[],"effects":[],"source":spec.get("source")}
            strategy.ensure(s)["groups"].append(group)
            formations.register_recipient(s,group["id"],side,"group",group["title"])
            import autonomy
            autonomy.register_arrival(s,group,at,fresh=True)
        elif kind=="stabilization":
            p=worlds(s)[pid]
            require(p["owner"]==side and p.get("supplied") and not p.get("blocked") and not planet_features.ground_battle(s,pid),"Условия гражданского восстановления сорваны.")
            p["stability"]=min(4,p["stability"]+1)
        elif kind.startswith("repair_"):
            a=commerce.ensure(s)["assets"].get(spec.get("asset"))
            require(a and a.get("alive") and a.get("damaged"),"Ремонтируемый объект утрачен или уже восстановлен.")
            a.update(damaged=False,repairedAt=cadence.stamp(at))
            if a["id"] in s.get("features",{}).get("assets",{}):
                s["features"]["assets"][a["id"]].update(damaged=False,repairedAt=cadence.stamp(at))
        elif kind=="route_recon":
            s["intelligence"].append({"id":row["id"],"scope":side,"side":side,"at":cadence.stamp(at),"route":spec.get("route"),
                "text":row.get("result",{}).get("report","Подтверждено фактическое обследование указанного маршрута"),"source":"route_recon"})
        # Reinforcement power and unique components are already credited by formations.
        # Consumables/supply remain real, one-use inventories in their order records.
        commerce.acknowledge(s,row["id"])
        entry(s,"purchase","Подтверждено исполнение закупки: "+spec.get("title",kind),True,row["id"])
        s["history"][-1].update(scope=side,planetIds=[pid] if pid else [])


def evaluate_endings(s,at):
    return governance.evaluate(s,at)


def _settle_effects(s,at,bonuses=True,open_work=True):
    # Close previous work at its saved rate; actual arrivals precede new shifts.
    s['_timelineBatch']=True
    try:
        industry.close_work(s,at)
        combat.settle(s,at)
        strategy.expire(s,at);defense.expire(s,at);formations.expire(s,at)
        commerce.settle(s,at)
        logistics.settle(s,at)
        reserve_army.settle(s,at)
        military.settle(s,at)
        recompute(s,at)
        planet_features.sync_assets(s)
        planet_features.settle(s,at,bonuses=bonuses)
        if hasattr(council,'settle_time'):council.settle_time(s,at)
    finally:s.pop('_timelineBatch',None)
    if open_work:industry.open_work(s,at)
    recompute(s,at)
    combat.changed(s,at);combat.settle(s,at)
    orders.observe(s,at);evaluate_endings(s,at)


def _calendar_event(s,event,moment,turn_opened=None):
    kind=event['kind']
    if kind=='activate':
        data=cadence.ensure(s);grant=s.setdefault('startupGrant',{})
        if data.get('startupEligible') and not data.get('startupGranted') and not grant.get('legacy'):
            for side,amount in (('republic',50),('cis',20)):movement(s,side,amount,'Стартовая казна LEAD-026',at=moment)
            grant.update(amounts={'republic':50,'cis':20},credited=True)
        grant.update(pending=False,at=event['at']);data['startupGranted']=bool(grant.get('credited'))
        s['startingTemplate']=False
        s['turn'].update(number=data['baseTurn'],status='open',openedAt=event['at'])
        if turn_opened:
            turn_opened(s, moment)
    elif kind=='supply':logistics.process_supply_tick(s,moment)
    elif kind=='economy':
        data=s['cadence']
        s['turn']={'number':data['baseTurn']+event['index']-data['baseDay'],'status':'open','used':0,'offensiveUsed':False,'openedAt':event['at']}
        if turn_opened:
            turn_opened(s, moment)
        recompute(s,moment)
        for side in SIDES:movement(s,side,s['income'][side],'Суточный доход планет',at=moment)
        planet_features.settle_upkeep(s,moment)
        planet_features.periodic(s,moment)
        fieldwork.issue(s,at=moment)
        if available(s,'hypori','republic'):gain_asset(s,'republic','repairKit')
    elif kind in SIDES:
        council.autonomous(s,kind,event['index'],moment)
        planet_features.bind_battles(s,moment);combat.changed(s,moment);combat.settle(s,moment)
    cadence.commit(s,event)


def settle(s,at=None,*,turn_opened=None):
    """One chronological, idempotent physical/supply/economy timeline."""
    if s.get("ended"):
        return s
    at=cadence.instant(at or orders.clock())
    cursor=access.stamp(s.get('timelineAt'))
    pending=cadence.events(s,at)
    if cursor is None:
        cursor=min([at]+[cadence.instant(e['at']) for e in pending])
    if cursor>at:return s
    first=True
    while first or cursor<at or cadence.events(s,at):
        first=False;pending=cadence.events(s,at)
        choices=[at]
        if pending:choices.append(cadence.instant(pending[0]['at']))
        for module in (industry,logistics,council,combat,commerce,formations,defense,military,fieldwork,reserve_army):
            value=module.next_deadline(s,cursor) if hasattr(module,'next_deadline') else None
            if value and cursor<cadence.instant(value)<=at:choices.append(cadence.instant(value))
        value=planet_features.next_deadline(s)
        if value and cursor<value<=at:choices.append(value)
        moment=min(choices)
        batch=[e for e in pending if cadence.instant(e['at'])==moment]
        _settle_effects(s,moment,bonuses=False,open_work=False)
        for event in batch:
            if event['kind'] in {'activate','supply'}:_calendar_event(s,event,moment,turn_opened)
        fieldwork.issue(s,moment);fieldwork.ensure_production(s,moment)
        industry.open_work(s,moment)
        recompute(s,moment)
        for event in batch:
            if event['kind'] not in {'activate','supply'}:_calendar_event(s,event,moment,turn_opened)
        if cadence.active(s) and s['cadence'].get('activatedAt'):
            logistics.plan_due_waves(s,moment)
        planet_features.periodic(s,moment)
        recompute(s,moment);evaluate_endings(s,moment)
        cursor=moment;s['timelineAt']=cadence.stamp(moment)
        if moment>=at:break
    return s


def next_deadline(s,at=None):
    if s.get("ended"):
        return None
    at=at or orders.clock();deadlines=[]
    active_order=next((o for o in s.get("majorOrders",[]) if o.get("status")=="active"),None)
    if active_order:deadlines.append(cadence.instant(active_order["deadline"]))
    for module in (cadence,formations,commerce,council,defense,combat,installations,military,logistics,industry,fieldwork,reserve_army):
        if hasattr(module,"next_deadline"):
            value=module.next_deadline(s,at)
            if value:deadlines.append(cadence.instant(value))
    value=planet_features.next_deadline(s)
    if value:deadlines.append(value)
    return min(deadlines) if deadlines else None


def apply_action(state, action, role, actor=None, rights=None, *, turn_opened=None):
    require(isinstance(action,dict),"Некорректный формат команды")
    kind=action.get("type")
    require(isinstance(kind,str),"Не указано действие")
    require(not state.get("ended"),"Кампания завершена")
    s=upgrade_state(deepcopy(state))
    before=deepcopy(s)
    require(role in GM or (actor and player_action(kind)), "Действие доступно уполномоченному участнику")
    actor=word(actor,role,150)
    rights=access.scoped_rights("admin" if role in GM else role,actor,rights)
    at = orders.clock()
    access.command_guard(s,action,"admin" if role in GM else role,actor,rights,at)
    control_event=kind in {'set_blockade','set_object','set_transit','set_route','set_stability','set_defense','restore_planet','feature_transit','confirm_cis_capture','handover',
        'finish_operation','front_resolve','council_resolve','combat_close','strategy_resolve','feature_independence',
        'logistics_configure','logistics_damage','logistics_retreat_damage','industry_damage','installations_damage',
        'combat_damage','combat_blockade','combat_position','formation_configure','reserve_close','industry_configure','installations_configure'}
    if kind in {'feature_asset','feature_configure'} or kind=='commerce_config' and action.get('kind') in {'asset','repair_point'}:
        control_event=True
    if kind=="commerce_complete":
        order=next((x for x in s.get("commerce",{}).get("orders",[]) if x.get("id")==action.get("id")),{})
        control_event=order.get("category") in {"agreement","stabilization","infrastructure"}
    if kind=="commerce_loss":
        order=next((x for x in s.get("commerce",{}).get("orders",[]) if x.get("id")==action.get("id")),{})
        control_event=order.get("category")=="repair"
    if control_event:
        from datetime import timedelta
        settle(s,at-timedelta(microseconds=1),turn_opened=turn_opened)
        s['_deferWorkCompletionAt']=cadence.stamp(at)
        industry.close_work(s,at)
    else:settle(s,at,turn_opened=turn_opened)
    if kind in ("commerce_pay","commerce_order","feature_use","feature_upkeep","start_operation","combat_create"):
        require(s.get("cadence",{}).get("activatedAt"),"Сначала настройте и дождитесь T0. Стартовая казна ещё не доступна для расходования.")
    if kind in ("finish_operation","council_resolve","front_resolve"):
        frontline.guard_linked_result(s, action)
    if kind in ("council_force","council_dispatch","council_order","council_arrive","front_response"):
        unit_id=action.get("unit")
        if unit_id in s.get("formations",{}).get("units",{}):
            require(not integrity.describe(s,unit_id,at).get("retreatLocked"),
                    "Действует приказ отхода. Сначала завершите реальный выход и восстановление боеспособности.")
    orders.observe(s, at)
    if kind.startswith('advisory_') or kind=='campaign_confirm_control':
        governance.apply(s,action,'admin' if role in GM else role,actor,rights,at)
    elif kind.startswith('reserve_'):
        reserve_army.apply(s,action,'admin' if role in GM else role,actor,rights,at)
    elif kind.startswith('autonomy_'):
        autonomy.apply(s,action,'admin' if role in GM else role,actor,rights,at)
    elif kind.startswith('logistics_'):
        logistics.apply(s,action,'admin' if role in GM else role,actor,rights,at)
    elif kind.startswith('industry_'):
        industry.apply(s,action,'admin' if role in GM else role,actor,rights,at)
    elif kind.startswith("installations_"):
        installations.apply(s,action,"admin" if role in GM else role,actor,rights,at)
    elif kind.startswith("military_"):
        military.apply(s,action,"admin" if role in GM else role,actor,rights,at)
    elif kind.startswith("combat_"):
        combat.apply(s,action,"admin" if role in GM else role,actor,rights,at)
        if kind=="combat_close":
            commerce.settle(s,at)
    elif kind.startswith("commerce_"):
        commerce.apply(s,action,"admin" if role in GM else role,actor,rights,at)
        fulfill_purchases(s,at)
    elif kind.startswith("formation_"):
        formations.apply(s,action,"admin" if role in GM else role,actor,rights,at)
    elif kind.startswith("feature_"):
        planet_features.apply(s,action,role,actor,rights,at)
    elif kind=="cadence_configure":
        require(role in GM,"T0 задаёт администратор.")
        recompute(s,at)
        cadence.configure(s,action,at)
        settle(s,at,turn_opened=turn_opened)
    elif kind=="cadence_tick":
        require(role in GM,"Календарную обработку вручную запускает администратор.")
    elif kind.startswith("strategy_"):
        require(kind not in ("strategy_launch","strategy_buy","strategy_agreement"),"Оформите покупку через магазин и командирское голосование.")
        strategy.apply(s,action,role,actor,rights,at)
    elif kind.startswith("defense_"):
        require(kind!="defense_upgrade","Следующая ступень обороны приобретается через магазин и утверждённый план.")
        defense.apply(s,action,role,actor,rights,at)
    elif kind.startswith("council_"):
        council.apply(s, action, role, actor, rights, at)
    elif kind.startswith("front_"):
        frontline.apply(s, action, role, actor, rights, at)
    elif kind.startswith("field_"):
        fieldwork.command(s, action, role, actor, rights, at.isoformat())
    elif kind.startswith("order_"):
        orders.command(s, action, at)
    elif kind=="open_turn":
        open_turn(s)
    elif kind=="close_turn":
        close_turn(s)
    elif kind=="create_operation":
        create_operation(s,action)
        s["operations"][-1]["author"]=actor
    elif kind=="edit_operation":
        edit_operation(s,find(s["operations"],action.get("id"),"Вылет"),action)
    elif kind=="set_operation_bonus":
        op=find(s["operations"],action.get("id"),"Вылет")
        require(op["status"] in {"draft","published"},"Бонус можно изменить до начала вылета")
        op["strategyBonus"]=word(action.get("bonus"),limit=120) or None
        op["cost"]=price(s,op)[0]
        entry(s,"draft","Изменён источник бонуса для вылета: "+op["title"],True,op["id"])
    elif kind in ("publish_operation","start_operation","cancel_operation","finish_operation"):
        op=find(s["operations"],action.get("id"),"Вылет")
        if kind=="publish_operation":
            require(op["status"]=="draft","Можно опубликовать только черновик")
            op["status"]="published"
            entry(s,"briefing","Опубликован брифинг: "+op["title"],ref=op["id"])
        elif kind=="start_operation":
            start_operation(s,op)
        elif kind=="finish_operation":
            finish_operation(s,op,action)
            op["reportAuthor"]=actor
        else:
            require(op["status"] in CARE,"Завершённый вылет закрыт для изменений")
            private=op["status"]=="draft"
            op["status"]="cancelled"
            op["unpublished"]=private
            entry(s,"operation","Отменён вылет: "+op["title"],private,op["id"])
    elif kind in ("set_blockade","set_stability","set_defense","set_object","set_transit",
                  "confirm_cis_capture","handover","restore_planet"):
        _world_action(s,action,role=role)
    elif kind=="set_situation":
        situation.set_situation(s, action, entry)
    elif kind=="set_route":
        is_open(s)
        ends=(action.get("a"),action.get("b"))
        edge=next((e for e in s["edges"] if tuple(e)==ends or tuple(reversed(e))==ends),None)
        require(edge,"Маршрут не найден")
        opened=flag(action.get("open"),"состояние маршрута")
        if not opened and edge not in s["blockedEdges"]:
            s["blockedEdges"].append(edge)
        if opened and edge in s["blockedEdges"]:
            s["blockedEdges"].remove(edge)
        names=worlds(s)
        entry(s,"route",("Открыт" if opened else "Перекрыт")+" маршрут "+names[edge[0]]["name"]+" — "+names[edge[1]]["name"])
    elif kind in ("roll_initiative","confirm_initiative"):
        initiative(s,action)
    elif kind=="respond_initiative":
        cis_response(s,action)
    elif kind=="reserve":
        reserve(s,action)
    elif kind=="claim_bonus":
        bonus(s,action)
    elif kind=="correction":
        is_open(s)
        require(role in {"owner","admin","gm"},"Исправление требует прав владельца или ведущего")
        reason=word(action.get("reason"),limit=700)
        side=action.get("side","republic")
        require(side in SIDES and reason,"Укажите сторону и обоснование поправки")
        ref=word(action.get("ref"),limit=120)
        require(ref and any(x["id"]==ref for rows in (s["ledger"],s["operations"],s["history"]) for x in rows),"Укажите исходную запись")
        amount=number(action.get("amount"),-10000,10000,"Поправка")
        require(amount!=0,"Поправка должна изменять остаток")
        movement(s,side,amount,"Поправка: "+reason,ref)
        entry(s,"correction",f"Поправка {amount:+d} ОР — "+reason,ref=ref)
    elif kind=="end_campaign":
        require(role in {"owner","admin"},"Кампанию завершает владелец")
        result=word(action.get("result"),limit=150)
        reason=word(action.get("reason"),limit=900)
        require((cadence.active(s) or s["turn"]["status"]=="closed") and (result in s["endings"] or result=="Затяжная война") and reason,
                "Выберите подтверждённый региональный исход и запишите основание")
        require(not any(o["status"]=="active" for o in s["operations"]),"Сначала завершите начатый вылет и сохраните его реальный результат.")
        s["ended"]={"result":result,"reason":reason,"turn":s["turn"]["number"],"time":now()}
        entry(s,"ending",result+" — "+reason)
        orders.end_campaign(s, at)
    else:
        raise ValueError("Неизвестное действие кампании")
    planet_features.sync_assets(s,action)
    recompute(s,at)
    strategy.after(before,s,action,at)
    planet_features.after(before,s,action,at)
    recompute(s,at)
    situation.reconcile(before, s, action)
    frontline.after(before, s, action, role, actor, rights, at)
    defense.after(before,s,action,at)
    fieldwork.after(before, s, action, at.isoformat())
    combat.changed(s,at)
    combat.settle(s,at)
    orders.observe(s, at)
    fieldwork.ensure_production(s,at)
    s.pop("_deferWorkCompletionAt",None)
    if control_event:settle(s,at,turn_opened=turn_opened)
    else:industry.open_work(s,at)
    recompute(s,at)
    if governance.control_signature(before)!=governance.control_signature(s):
        governance.record_control(s,action.get('eventId') or 'control:'+uid(),at)
    evaluate_endings(s,at)
    for stream in ("history","ledger"):
        for row in s[stream][len(state[stream]):]:
            row.setdefault("author", actor)
    return s


def public_state(state, role, actor=None, rights=None):
    state=upgrade_state(deepcopy(state))
    rights=access.scoped_rights("admin" if role in GM else role,actor,rights)
    keys=("title","briefing","rulesVersion","turn","rotation","groups","edges","blockedEdges",
          "planets","income","treasury","catalog","suggestions","operations","history","ledger",
          "effects","agreements","inventory","assetNames","tariffs","summaries","endings","ended","intelligence")
    out={key:deepcopy(state[key]) for key in keys if key in state}
    if role in GM:
        out.update(initiative=deepcopy(state["initiative"]),initiativeOptions=list(D10),quotas=list(state["quotas"]))
        for op in out["operations"]:
            if op["status"] in {"draft","published"}:
                try:
                    op["cost"]=price(state,op)[0]
                except ValueError as exc:
                    op["cost"]=state["tariffs"].get(op["kind"],0)
                    op["costError"]=str(exc)+" Уберите недоступный бонус перед запуском."
    else:
        principal=access.principal(role,actor,rights)
        out["operations"]=[o for o in out["operations"] if
            (o["status"]!="draft" and not o.get("unpublished")) or
            (principal["republicCommander"] and o.get("side","republic")=="republic" and o.get("army")=="5"
             and o["status"]=="draft" and not o.get("scenarioDraft"))]
        for op in out["operations"]:
            op.pop("privateNote",None)
            if principal["republicCommander"] and op.get("army")=="5" and op["status"] in {"draft","published"}:
                try:op["cost"]=price(state,op)[0]
                except ValueError as exc:op["costError"]=str(exc)+" Уберите недоступный бонус перед запуском."
        out["history"]=[x for x in out["history"] if not x["private"]]
        out["ledger"]=[x for x in out["ledger"] if not x["private"]]
        out["turn"].pop("offensiveUsed",None)
    for op in out["operations"]:
        op["canEditDraft"] = not state.get("ended") and access.can_edit_operation(
            state, op, "admin" if role in GM else role, actor, rights)
    situation.project(out)
    at = orders.clock()
    orders.project(state, out, role in GM, at)
    out["council"] = council.project(state, role, actor, rights or {}, at)
    out["frontline"] = frontline.project(state, role, actor, rights or {}, at)
    out["fieldwork"] = fieldwork.project(state, role, rights or {})
    out["strategy"] = strategy.project(state,role,actor,rights or {},at)
    out["features"] = planet_features.project(state,role,rights or {},at)
    out["cadence"] = cadence.project(state,"admin" if role in GM else role,at)
    out["formations"] = formations.project(state,"admin" if role in GM else role,actor,rights or {},at)
    out["commerce"] = commerce.project(state,"admin" if role in GM else role,actor,rights or {},at)
    out["combat"] = combat.project(state,"admin" if role in GM else role,actor,rights or {},at)
    out["installations"] = installations.project(state,"admin" if role in GM else role,actor,rights or {},at)
    out["military"] = military.project(state,"admin" if role in GM else role,actor,rights or {},at)
    for module in (logistics,industry,governance,reserve_army):
        out[module.__name__]=module.project(state,'admin' if role in GM else role,actor,rights or {},at)
    out['victory']=deepcopy(state.get('victory',{}))
    out["guides"] = [
        {"side":"republic", "audience":"commander", "title":"Системная война — руководство командиров Республики", "url":"https://docs.google.com/document/d/1wZpyI0ozM2tqnTWz_PcuSCEYRQ9GnrZLjCXI7J-_0Eg/edit"},
        {"side":"cis", "audience":"member", "title":"Системная война — руководство участников КНС", "url":"https://docs.google.com/document/d/1Vaxosq-OQnLTZfbdE23rsrMkHqHsSRBYVB1jpOwmtUs/edit"}]
    out["startupGrant"]=deepcopy(state.get("startupGrant"))
    out["nominalIncome"]=deepcopy(state.get("nominalIncome",{"republic":7,"cis":16}))
    defense.project(state,out,role,actor,rights or {},at)
    view = access.filter_state(state,out,"admin" if role in GM else role,actor,rights or {},at)
    completed = {op["id"]: op for op in view.get("operations", []) if op.get("status") == "done"}
    for event in view.get("history", []):
        operation = completed.get(event.get("operationId") or event.get("ref"))
        if event.get("kind") == "result" and operation:
            event["operationId"] = operation["id"]
            event.update({key: operation[key] for key in ("report", "cost", "outcome") if key in operation})
    return view

def forecast_income(state, flips):
    """Forecast full control and restored production on the selected worlds."""
    require(isinstance(flips, list) and all(isinstance(x, str) for x in flips), "Некорректный список миров")
    planets = {p["id"] for p in state["planets"]}
    require(len(flips) == len(set(flips)) and len(flips) <= len(planets) and set(flips) <= planets,
            "Неизвестная или повторяющаяся система")
    scenario = deepcopy(state)
    if flips:scenario["startingTemplate"]=False
    for world in scenario["planets"]:
        if world["id"] in flips and not world.get("isNeutral"):
            owner = "cis" if world["owner"] == "republic" else "republic"
            world.update(owner=owner, restored=True, blocked=False, stability=3, corridor=None)
            for obj in world["stages"]:
                obj.update(owner=owner, working=not obj.get("destroyed", False))
    recompute(scenario)
    return scenario["income"]
