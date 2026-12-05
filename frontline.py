"""Strategic frontline adjudication, confirmed physical support and private balance ledger."""
from collections import deque
from copy import deepcopy
from datetime import timedelta, timezone
from secrets import token_hex

import orders

STAFF = {"owner", "admin", "gm", "lead"}
SIDES = ("republic", "cis")
SCOPE = ("staff", "republic", "cis", "public")
LABELS = {"rep_army4": "4-я секториальная армия", "rep_fleet5": "5-й флот",
          "rep_battalion_a": "Батальон А · 4-я армия", "rep_battalion_b": "Батальон Б · 4-я армия",
          "cis_army1": "Армия дроидов №1", "cis_army2": "Армия дроидов №2",
          "cis_fleet1": "Флот КНС №1", "cis_fleet2": "Флот КНС №2"}
GROUND = {"infantry", "armor", "heavy", "droids", "at-te", "garrison", "artillery", "shield"}
ORBIT = {"air", "orbital", "transport"}


def require(condition, text):
    if not condition:
        raise ValueError(text)


def text(value, label, maximum=800):
    require(isinstance(value, str) and 0 < len(value.strip()) <= maximum,
            f"{label}: требуется текст до {maximum} символов.")
    return value.strip()


def integer(value, low, high, label):
    require(type(value) is int and low <= value <= high,
            f"{label}: требуется целое число от {low} до {high}.")
    return value


def choice(value, options, label):
    require(isinstance(value, str) and value in options, label)
    return value


def moment(now):
    return now or orders.clock()


def stamp(now):
    return now.astimezone(timezone.utc).isoformat(timespec="microseconds")


def fresh():
    return {"threats": [], "deployments": [], "records": [], "events": []}


def row(rows, key, label):
    value = next((r for r in rows if r["id"] == key), None)
    require(value is not None, label)
    return value


def event(front, at, planet, scope, message, ref):
    front["events"].append({"id": token_hex(8), "at": stamp(at), "planet": planet,
                            "scope": scope, "text": message, "ref": ref})


def units(state):
    return state.get("council", {}).get("units", {})


def attacks(state):
    return [a for a in state.get("council", {}).get("actions", [])
            if a["action"] == "attack" and a["side"] == "cis" and a["status"] == "confirmed"]


def linked_combat(state, action):
    """Follow a threat's underlying attacks as well as its own direct contact."""
    kind = action.get("type")
    ident = action.get("id", action.get("operation"))
    require(isinstance(ident, str) and ident, "Укажите существующий боевой эпизод.")
    references = {ident}
    if kind == "front_resolve":
        threat = next((t for t in state.get("frontline", {}).get("threats", []) if t["id"] in references), {})
        references.update(threat.get("actions", []))
        if action.get("operation"):
            references.add(action["operation"])
    return [b for b in state.get("combat", {}).get("battles", {}).values() if b.get("ref") in references]


def guard_linked_result(state, action):
    """A closed combat ledger owns losses; legacy forms finalize its other facts."""
    battles = linked_combat(state, action)
    require(not any(b.get("status") == "active" for b in battles),
            "Сначала завершите связанный боевой контакт. Потери этого эпизода фиксируются в его едином журнале.")
    if battles:
        require(not action.get("losses"), "Потери связанного боя уже относятся к его единому журналу; повторное списание через итог вылета запрещено.")
        effects = action.get("effects", [])
        require(isinstance(effects, list), "Проверьте перечень фактических последствий.")
        require(not any(isinstance(effect, dict) and isinstance(effect.get("kind"), str) and effect["kind"] in
                        {"power", "force", "defense", "garrison", "deployment"} for effect in effects),
                "P/H, гарнизон и потери состава связанного боя подтверждаются одним боевым результатом; здесь укажите только контроль и состояние объектов.")
    return battles


def _finish_force_action(state, source, contacts):
    """Finalize only this old task, preserving any newer battle or retreat."""
    actor = units(state).get(source['unit'], {})
    old_ids = {source['id'], *(b['id'] for b in contacts)}
    owned = actor.get('activeAction') == source['id'] or actor.get('inBattle') in old_ids
    if actor.get('inBattle') in old_ids:
        actor.pop('inBattle', None)
    if actor.get('activeAction') == source['id']:
        actor.pop('activeAction', None)
    if owned and actor.get('action') != 'retreat' and not actor.get('inBattle') and actor.get('status') != 'transit':
        actor.update(action='hold', objective=None)


def effective_zone(u):
    if u.get("status") == "ready" and u.get("action") in ("attack", "support"):
        return u.get("objective") or u.get("planet")
    return u.get("planet")


def match_containment(unit, dep):
    return (unit and dep["count"] > 0 and not dep.get("suppressedBy") and effective_zone(unit) == dep["planet"]
            and unit.get("status") != "transit" and unit.get("available")
            and unit["side"] != dep["side"]
            and dep["domain"] == ("ground" if unit["kind"] == "army" else "orbit"))


def restrictions(code, p, deployments):
    return [d["containment"] for d in deployments if d["count"] and not d.get("suppressedBy") and d["planet"] == p
            and d.get("containment") and d["containment"]["unit"] == code]


def contain(state, front, a, at):
    dep = row(front["deployments"], a.get("id"), "Усиление не найдено.")
    target = a.get("unit")
    if not target:
        require(dep.get("containment"), "Сдерживание уже снято.")
        dep["containment"] = None
        message = "Сдерживание снято. "
    else:
        unit = units(state).get(target) if isinstance(target, str) else None
        require(match_containment(unit, dep), "Нужны развёрнутое усиление и действующее в той же зоне противостоящее соединение соответствующего типа.")
        extent = choice(a.get("extent"), ("partial", "full"), "Укажите степень сдерживания.")
        dep["containment"] = {"unit": target, "extent": extent, "note": text(a.get("note"), "Подтверждённый результат"), "at": stamp(at)}
        message = ("Поддержка ограничена" if extent == "partial" else "Вклад в данный бой пресечён") + " · " + unit.get('name',LABELS.get(target,target)) + ". "
    event(front, at, dep["planet"], dep["scope"], message + text(a.get("note"), "Основание"), dep["id"])


def attacker_present(state, threat, action):
    """An already executed departure or changed task cannot lend imaginary forces."""
    unit = units(state).get(action["unit"], {})
    if not unit.get("available") or not unit.get("supplied") or unit.get("status") == "transit":
        return False
    loc, target = unit.get("planet"), threat["planet"]
    if not loc:
        return False
    later = next((a for a in reversed(state["council"]["actions"]) if a["unit"] == action["unit"] and a["status"] == "confirmed"), None)
    if not later or later["id"] != action["id"]:
        return False
    if any(r["extent"] == "full" for r in restrictions(action["unit"], target, state.get("frontline", {}).get("deployments", []))):
        return False
    if loc == target:
        return True
    from engine import neighbors, worlds
    return (unit.get("kind") == "fleet" and not worlds(state)[loc]["blocked"]
            and target in neighbors(state, loc) and action["planet"] == target)


def support(state, p, visible_units, deployments, temporary=None):
    """Only calculate support from the caller's known unit projection."""
    result = []
    if p.get("owner") in SIDES and p.get("defense") is not None:
        from defense import total
        result.append({"id": "garrison", "side": p["owner"], "domain": "ground", "name": "Базовая оборона",
                       "benefit": str(total(p)) + " щитов. Гарнизон, укрепления и подготовленный резерв учтены вместе.",
                       "ends": "До подтверждённых потерь или усиления"})
    if p["blocked"]:
        result.append({"id": "blockade", "side": None, "domain": "orbit", "name": "Действующая блокада",
                       "benefit": "Нарушает снабжение и подкрепления", "ends": "До подтверждённого снятия блокады"})
    for code, u in visible_units.items():
        if not isinstance(u, dict) or u.get('aggregate') or u.get('sortieArmy') or u.get('status') in ('split','closed','destroyed'):
            continue
        if effective_zone(u) != p["id"]:
            continue
        if u.get("sighting"):
            if u.get("status") == "current" and u.get("certainty") == "confirmed":
                result.append({"id":code,"side":u["side"],"domain":"ground" if u["kind"]=="army" else "orbit",
                               "name":u["name"],"benefit":"Разведка подтвердила местоположение. Боеготовность неизвестна.",
                               "ends":"Сведения на " + (u.get("observedAt") or u.get("at") or "дату донесения")})
            continue
        if not u.get("available") or u.get("status") == "transit":
            continue
        kind = u.get("kind")
        if kind not in ("army", "fleet"):
            continue
        action = u.get("action")
        if action not in (None,"hold","support","attack","move","prepare"):
            continue
        domain = "ground" if kind == "army" else "orbit"
        if action == "attack":
            effect = "Воздействует на выбранный рубеж согласно подтверждённой задаче"
        elif code == "rep_army4":
            effect = "Укрепляет наземную оборону и поддерживает атаку 5-й армии в этой зоне"
        elif kind == "army":
            effect = "Полевое усиление наземной обороны сверх гарнизона"
        else:
            effect = "Может прикрыть орбиту и доставку либо противодействовать высадке"
        if not u.get("supplied"):
            effect = "Возможности ограничены снабжением; доступный вклад определяет ведущий"
        limits = restrictions(code, p["id"], deployments)
        if limits:
            full = any(r["extent"] == "full" for r in limits)
            effect = ("Вклад в данный бой пресечён" if full else "Поддержка ограничена") + ". " + " ".join(r["note"] for r in limits)
        result.append({"id": code, "side": u["side"], "domain": domain, "name": LABELS.get(code, code),
                       "benefit": effect, "task": u.get("task",""), "ends": "До ухода, потери готовности или смены задачи"})
    for dep in deployments:
        if dep["planet"] == p["id"] and dep["count"]:
            result.append({"id": dep["id"], "side": dep["side"], "domain": dep["domain"],
                           "name": f"{state['assetNames'][dep['asset']]} × {dep['count']}",
                           "benefit": "Поддержка отключена диверсией на одну битву" if dep.get("suppressedBy") else dep["task"],
                           "disabled": bool(dep.get("suppressedBy")), "ends": "До отзыва или потери усиления"})
    if temporary is None:
        from strategy import support_rows
        temporary = support_rows(state, p["id"])
    result.extend(deepcopy(temporary))
    return result


def deploy(state, front, a, at):
    from engine import linked
    p = row(state["planets"], a.get("planet"), "Планета не найдена.")
    side = choice(a.get("side"), SIDES, "Укажите сторону.")
    asset = choice(a.get("asset"), GROUND | ORBIT, "Выберите боевой резерв.")
    n = integer(a.get("count"), 1, 10000, "Количество")
    require(linked(state, p, side) and not p["blocked"], "Для прибытия подкреплений нужен открытый маршрут.")
    require(p["owner"] != side or p["supplied"], "Изолированный гарнизон не может получить подкрепление.")
    stock = state["inventory"][side][asset]
    require(stock["ready"] >= n, "Такого количества готовых сил нет в резерве.")
    task = text(a.get("task"), "Фактически назначенная задача")
    scope = choice(a.get("scope", side), SCOPE, "Укажите видимость развёртывания.")
    stock["ready"] -= n
    dep = {"id": token_hex(8), "planet": p["id"], "side": side, "asset": asset, "count": n, "initial": n,
           "domain": "ground" if asset in GROUND else "orbit", "task": task, "scope": scope, "at": stamp(at)}
    front["deployments"].append(dep)
    event(front,at,p["id"],scope,"Прибыло усиление: " + state["assetNames"][asset] + ". " + task,dep["id"])


def register(state, front, a, at):
    ids = a.get("actions")
    actual=[u for u in units(state).values() if u.get('side')=='cis' and u.get('status') not in ('split','closed','destroyed')]
    require(isinstance(ids,list) and 0 < len(ids) <= len(actual) and all(isinstance(x,str) for x in ids)
            and len(set(ids)) == len(ids), "Выберите одно или несколько отдельных подтверждённых действий КНС.")
    source = [row(attacks(state),i,"Подтверждённое наступление КНС не найдено.") for i in ids]
    require(len({x['unit'] for x in source})==len(source),"Одно реальное соединение не участвует в совместной угрозе дважды.")
    require(len({x["planet"] for x in source})==1 and len({x["slot"] for x in source})==1,
            "Совместные действия должны относиться к одной цели и одному циклу.")
    require(not any(set(ids).intersection(t["actions"]) for t in front["threats"]), "Действие уже учтено в угрозе.")
    p = row(state["planets"],source[0]["planet"],"Планета не найдена.")
    target = integer(a.get("stage"),0,len(p["stages"])-1,"Объект")
    defenders = support(state, p, units(state), front["deployments"])
    require(p["stages"][target]["owner"] == "republic" or any(x["side"] == "republic" and not x.get("disabled") for x in defenders),
            "Для угрозы нужны республиканский объект или фактически присутствующие силы Республики.")
    deadline = orders.instant(a.get("deadline"))
    require(deadline>at,"Срок реакции должен быть в будущем.")
    threat = {"id":token_hex(8),"planet":p["id"],"stage":target,"actions":list(ids),"at":stamp(at),
              "deadline":stamp(deadline),"warnings":text(a.get("warnings"),"Возможные последствия"),
              "title":text(a.get("title"),"Название",160),"plan":integer(a.get("plan",0),0,100000,"Плановое воздействие"),
              "status":"threat","disclosed":{},"response":None,"closedAt":None,"result":None,
              "_priorDone":[o["id"] for o in state["operations"] if o["status"]=="done"]}
    from defense import total
    threat["initialDefense"] = {"defense": total(p), "baseDefense":p["defense"], "supplied": p["supplied"], "blocked": p["blocked"],
                               "support": defenders}
    front["threats"].append(threat)
    event(front,at,p["id"],"staff","Зарегистрирована угроза: "+threat["title"],threat["id"])


def threat_phase(threat):
    if threat.get("begunAt") and threat["status"] in ("threat", "response"):
        return "attack"
    return threat["status"]


def disclose(front, t, a, at):
    scope = choice(a.get("scope"), ("cis","republic","public"), "Укажите получателя сводки.")
    note = text(a.get("notice"), "Проверенные сведения")
    phase = threat_phase(t)
    if scope in t["disclosed"] and t["disclosed"][scope]["notice"] == note and t["disclosed"][scope]["status"] == phase:
        raise ValueError("Эта сводка уже опубликована.")
    old=t["disclosed"].get(scope,{})
    t["disclosed"][scope]={"at":stamp(at),"firstAt":old.get("firstAt",stamp(at)),"notice":note,"status":phase,"closedAt":t["closedAt"]}
    event(front,at,t["planet"],scope,note,t["id"])


def visibility(scope, rights, staff):
    member_key = {"republic":"repMember","cis":"cisMember"}.get(scope)
    return staff or scope == "public" or scope in SIDES and bool(rights.get(scope) or rights.get(member_key))


def affects(state,front,t, effects, at):
    p=row(state["planets"],t["planet"],"Планета не найдена.")
    stage=t["stage"]; obj=p["stages"][stage]
    sources=[x for x in attacks(state) if x["id"] in t["actions"] and attacker_present(state,t,x)]
    result=[]
    action_kinds={units(state)[a["unit"]]["kind"] for a in sources}
    require(not effects or sources, "Атакующие соединения больше не могут действовать у этой цели. Зафиксируйте фактический исход.")
    seen=set()
    require(all(isinstance(effect,dict) for effect in effects),"Некорректное последствие.")
    # Apply changes to the defender before transferring title to the attacked site.
    for effect in sorted(effects,key=lambda e:e.get("kind")=="capture"):
        kind=choice(effect.get("kind"),("capture","disable","destroy","blockade","defense","garrison","deployment","force","batch"),"Неизвестное последствие.")
        key=(kind,effect.get("target",""))
        require(isinstance(key[1],str) and key not in seen,"Последствие уже включено в протокол.")
        require(not (kind in ("disable","destroy") and any(k[0] in ("disable","destroy") for k in seen)),
                "Укажите одно итоговое состояние объекта.")
        seen.add(key)
        if kind=="blockade":
            require("fleet" in action_kinds and not p["blocked"],"Нужен атакующий флот и открытая орбита.")
            p["blocked"]=True; desc="Установлена орбитальная блокада"
        elif kind=="capture":
            domain="fleet" if stage==0 else "army"
            require(domain in action_kinds and obj["owner"]=="republic","Для захвата нужен республиканский объект и действующая атака соответствующего соединения.")
            require(stage==0 or p["stages"][stage-1]["owner"]=="cis" or p["owner"]=="cis",
                    "Сначала обеспечьте доступ к предшествующему рубежу.")
            obj["owner"]="cis"
            if stage<=1: p.update(corridor=None,handedOver=False)
            desc="КНС заняла объект «"+obj["name"]+"»"
        elif kind in ("disable","destroy"):
            require(("fleet" if stage==0 else "army") in action_kinds,"Тип атакующего соединения не соответствует рубежу.")
            require(obj.get("owner")=="republic" and not obj.get("destroyed") and (obj["working"] or kind=="destroy"),
                    "Такое изменение невозможно для текущего состояния объекта.")
            obj["working"]=False
            if kind=="destroy": obj["destroyed"]=True
            desc=("Уничтожен" if kind=="destroy" else "Остановлен")+" объект «"+obj["name"]+"»"
        elif kind=="defense":
            n=integer(effect.get("count"),1,4,"Потеря обороны")
            require("army" in action_kinds and p["owner"]=="republic" and p["defense"]>=n,"На цели нет такой доступной наземной обороны.")
            p["defense"]-=n; desc=f"Оборона снижена на {n}"
        elif kind=="garrison":
            require("army" in action_kinds and p["owner"]=="republic" and p["garrison"],"Гарнизон этой цели недоступен.")
            p["garrison"]=False; desc="Подтверждена потеря гарнизона"
        elif kind=="deployment":
            dep=row(front["deployments"],effect.get("target"),"Развёрнутое усиление не найдено.")
            n=integer(effect.get("count"),1,10000,"Потеря усиления")
            require(dep["planet"]==p["id"] and dep["count"]>=n,"Подтвердите реально находившиеся в системе силы.")
            dep["count"]-=n; state["inventory"][dep["side"]][dep["asset"]]["lost"]+=n
            desc=f"Потеря усиления: {state['assetNames'][dep['asset']]} × {n}"
        elif kind=="force":
            unit=units(state).get(effect.get("target"))
            require(unit and unit.get("available") and (unit.get("planet")==p["id"] or unit["id"] in {s["unit"] for s in sources}),
                    "Соединение должно быть боеспособным и реально участвовать в операции.")
            unit["available"]=False
            desc="Потеря боеготовности: "+LABELS.get(unit["id"],unit["id"])
        else:
            from fieldwork import intercept
            batches=state.get("fieldwork",{}).get("batches",[])
            if isinstance(batches,dict): batches=list(batches.values())
            batch=row(batches,effect.get("target"),"Партия не найдена.")
            cover = any(d["planet"] == p["id"] and d["side"] == "republic" and d["asset"] in ("air", "orbital") and d["count"] and not d.get("suppressedBy") for d in front["deployments"])
            fleet = units(state).get("rep_fleet5", {})
            if effective_zone(fleet) == p["id"] and fleet.get("supplied") and fleet.get("available") and fleet.get("status") != "transit":
                cover |= not any(r["extent"] == "full" for r in restrictions("rep_fleet5", p["id"], front["deployments"]))
            sightings=batch.get("sightings",[])
            observed=any(isinstance(r,dict) and r.get("planet")==p["id"] and r.get("status")=="seen" and orders.instant(r["at"]) >= orders.instant(batch["history"][-1]["at"]) for r in sightings)
            require(cover and observed and p["id"] in batch.get("route", []),
                    "Перехват партии КНС требует подтверждённого обнаружения и противодействующих сил Республики на маршруте.")
            intercept(state,batch["id"],1)
            desc="Перехвачена партия "+batch["id"]
        result.append(desc)
    return result


def record(front,key,at,planet,source,description):
    if not any(x["id"]==key for x in front["records"]):
        front["records"].append({"id":key,"at":stamp(at),"planet":planet,"source":source,
                                 "description":description,"impact":None})


def eligible_operations(state, front, t):
    from engine import COMBAT
    consumed = {x.get("operation") for x in front["threats"]}
    before = set(t.get("_priorDone", []))
    return [o["id"] for o in state["operations"] if o["status"] == "done" and o["planet"] == t["planet"]
            and o["kind"] in COMBAT and o.get("stage") in (None, t["stage"])
            and o["id"] not in consumed and o["id"] not in before]


def resolve(state,front,t,a,at):
    require(not t["closedAt"],"Угроза уже разрешена.")
    contacts = guard_linked_result(state, {**a, "type": "front_resolve", "id": t["id"]})
    op_id=a.get("operation")
    effects=a.get("effects",[])
    require(isinstance(effects,list) and len(effects)<=16,"Проверьте перечень последствий.")
    if op_id:
        op=row(state["operations"],op_id,"Вылет не найден.")
        require(op_id in eligible_operations(state,front,t), "Нужен подтверждённый боевой вылет по данному рубежу после регистрации угрозы.")
        require(not effects and not any(x.get("operation")==op_id for x in front["threats"]),"Результат вылета учитывается один раз. Не списывайте его потери повторно.")
        require(op.get("stage") in (None,t["stage"]),"Вылет относится к другому объекту.")
    else:
        require(at>=orders.instant(t["deadline"]),"До срока реакции требуется подтверждённый результат сыгранного вылета.")
    result=choice(a.get("outcome"),("repelled","partial","success","withdrawn"),"Укажите подтверждённый исход.")
    require(result!="withdrawn" or not effects,"Отзыв атаки не наносит потерь.")
    if not op_id and result in ("success", "partial"):
        require(effects, "Укажите фактическое последствие подтверждённого успеха КНС.")
    if result == "repelled":
        require(not any(isinstance(e, dict) and e.get("kind") in ("capture", "blockade") for e in effects),
                "Если КНС захватила рубеж или установила блокаду, зафиксируйте её полный или частичный успех.")
    note=text(a.get("summary"),"Обоснование с учётом сил и защиты")
    p=row(state["planets"],t["planet"],"Планета не найдена.")
    t["assessedSupport"]=support(state,p,units(state),front["deployments"])
    t.update(result=result,summary=note,closedAt=stamp(at),status="resolved",operation=op_id,
             effects=affects(state,front,t,effects,at))
    if op_id:
        record(front,"op:"+op_id,orders.instant(op["finished"]),p["id"],"sortie",op["title"])
    else:
        record(front,"threat:"+t["id"],at,p["id"],"threat",note)
    for action in state.get('council',{}).get('actions',[]):
        if action['id'] in t['actions'] and action.get('autonomous'):
            action.update(status='resolved',resolvedAt=stamp(at),result=result,summary=note,threat=t['id'])
            _finish_force_action(state, action, contacts)
    event(front,at,p["id"],"staff","Исход подтверждён: "+note,t["id"])


def resolve_autonomous(state, action, at):
    """Apply one referee-confirmed battlefield result without a player sortie."""
    c=state['council']; front=state.setdefault('frontline',fresh())
    source=row(c['actions'],action.get('id'),'Самостоятельная атака не найдена.')
    require(source.get('autonomous') and source['action']=='attack' and source['status']=='confirmed', 'Этот бой уже разрешён или не является действующей самостоятельной атакой.')
    require(not any(source['id'] in t['actions'] for t in front['threats']), 'Атака уже связана с карточкой угрозы; разрешите её один раз через эту карточку.')
    require(at>=orders.instant(source['deadline']), 'До установленного срока реакции нельзя объявлять стратегический исход таймером.')
    actor=units(state).get(source['unit'],{})
    contacts = guard_linked_result(state, {**action, "type": "council_resolve"})
    recorded = any(b.get('planet') == source['planet'] and b.get('stage') == source['stage']
                   and any(p['unit'] == source['unit'] for p in b.get('participants', [])) for b in contacts)
    require(recorded or actor.get('inBattle')==source['id'] and actor.get('planet')==source['planet'] and actor.get('status')!='transit',
            'Для результата требуется реальное участие соединения у указанной цели.')
    outcome=choice(action.get('outcome'),('success','partial','failure','withdrawn'),'Укажите подтверждённый исход.')
    note=text(action.get('summary'),'Фактический результат и реальные силы',1500)
    effects=action.get('effects',[])
    require(isinstance(effects,list) and len(effects)<=16 and all(isinstance(e,dict) for e in effects),'Проверьте реальные последствия.')
    require(outcome not in ('success','partial') or effects,'Подтвердите фактическое последствие успеха, не автоматический урон по калибровке.')
    require(outcome!='withdrawn' or not effects,'Отзыв наступления не создаёт потерь.')
    require(outcome not in ('failure','withdrawn') or not any(e.get('kind') in ('capture','blockade') for e in effects), 'Поражение атакующего не означает захват им рубежа.')
    p=row(state['planets'],source['planet'],'Цель боя не найдена.')
    index=source['stage']; objective=p['stages'][index]; side=source['side']
    source['assessedSupport']=support(state,p,units(state),front['deployments'])
    seen=set(); descriptions=[]
    for effect in sorted(effects,key=lambda item:item.get('kind')=='capture'):
        kind=choice(effect.get('kind'),('capture','disable','destroy','defense','force','power','deployment','blockade'),'Неизвестное последствие.')
        identity=(kind,effect.get('target'))
        require(identity not in seen,'Один результат не списывается повторно.')
        seen.add(identity)
        if kind in ('capture','disable','destroy'):
            require(actor['kind']==('fleet' if index==0 else 'army'),'Соединение не подходит для этого рубежа.')
            require(objective['owner']!=side,'Объект уже находится под контролем атакующей стороны.')
            if kind=='capture':
                if contacts:
                    require(actor.get('planet') == p['id'] and actor.get('available') and actor.get('status') not in ('transit','destroyed','closed','split'),
                            'Захват требует сохранившихся сил у объекта; завершённый отход не занимает его автоматически.')
                if side=='republic' and actor['kind']=='army':
                    require(index>=2 and p.get('handedOver') and all(x['owner']==side for x in p['stages'][:index]),'Реального доступного плацдарма для 4-й армии нет.')
                elif index:
                    require(p['owner']==side or all(x['owner']==side for x in p['stages'][:index]),'Предыдущие рубежи ещё не открывают доступ.')
                objective['owner']=side
                if index==0:p['blocked']=False
                if index==1:p['corridor']=side
                descriptions.append('Занят объект «'+objective['name']+'»')
            else:
                require(not objective.get('destroyed') and (objective.get('working') or kind=='destroy'),'Объект уже не имеет указанной работоспособности.')
                objective['working']=False
                if kind=='destroy':objective['destroyed']=True
                descriptions.append(('Уничтожен' if kind=='destroy' else 'Остановлен')+' объект «'+objective['name']+'»')
        elif kind=='blockade':
            if contacts:
                require(actor.get('planet') == p['id'] and actor.get('available') and actor.get('status') not in ('transit','destroyed','closed','split'),
                        'Ушедший или небоеспособный флот не устанавливает блокаду.')
            require(actor['kind']=='fleet' and not p['blocked'],'Блокада требует фактического флота и доступной цели.')
            p['blocked']=True;descriptions.append('Установлена фактическая блокада')
        elif kind=='defense':
            n=integer(effect.get('count'),1,4,'Подтверждённая потеря обороны')
            require(actor['kind']=='army' and p['owner']!=side and isinstance(p.get('defense'),int) and p['defense']>=n,'На цели нет указанной доступной обороны.')
            p['defense']-=n;descriptions.append('Оборона уменьшилась на '+str(n))
        elif kind in ('force','power'):
            unit=units(state).get(effect.get('target'),{})
            require(unit and unit.get('planet')==p['id'] and unit.get('status') not in ('transit','closed','split') and not unit.get('aggregate'), 'Потеря относится только к реально участвующему соединению.')
            if kind=='force':
                unit['available']=False
            else:
                import formations
                formations.apply(state,{'type':'formation_loss','unit':unit['id'],'power':effect.get('count'),'reason':note},'owner','combat',{},at)
                # The atomic formation helper replaces the shared state object.
                c=state['council'];front=state['frontline'];source=row(c['actions'],source['id'],'Атака');p=row(state['planets'],p['id'],'Планета');objective=p['stages'][index];actor=units(state)[source['unit']]
            descriptions.append('Подтверждены потери соединения '+unit.get('name',unit['id']))
        else:
            dep=row(front['deployments'],effect.get('target'),'Развёрнутое усиление не найдено.')
            n=integer(effect.get('count'),1,10000,'Фактическая потеря состава')
            require(dep['planet']==p['id'] and dep['count']>=n,'Такого состава у цели нет.')
            dep['count']-=n;state['inventory'][dep['side']][dep['asset']]['lost']+=n
            descriptions.append('Подтверждена потеря усиления '+str(n))
    if all(obj['owner']==side for obj in p['stages']) and p['owner']!=side:
        p.update(owner=side,defense=1,restored=False,blocked=False,corridor=None)
        if side=='cis':p['handedOver']=False
    source.update(status='resolved',result=outcome,summary=note,resolvedAt=stamp(at),effects=descriptions,needsResolution=False)
    _finish_force_action(state, source, contacts)
    record(front,'autonomous:'+source['id'],at,p['id'],side+'-autonomous',note)
    event(front,at,p['id'],side,'Подтверждён самостоятельный боевой исход: '+note,source['id'])


def after(before,after,action,role,actor,rights,now=None):
    front = after.get("frontline")
    for dep in (front or {}).get("deployments", []):
        binding = dep.get("containment")
        if binding and not match_containment(units(after).get(binding["unit"]), dep):
            dep["containment"] = None
            event(front, moment(now), dep["planet"], dep["scope"], "Сдерживание окончено после изменения положения сил.", dep["id"])
    if action.get("type")=="finish_operation":
        op=row(after["operations"],action["id"],"Вылет не найден.")
        front=after.setdefault("frontline",fresh())
        record(front,"op:"+op["id"],orders.instant(op["finished"]),op["planet"],"sortie",op["title"])


def apply(state,action,role,actor,rights,now=None):
    at=moment(now); rights=rights or {}; kind=action.get("type")
    staff=role in STAFF
    require(staff or kind=="front_response" and rights.get("republic") and actor,
            "Это действие доступно ведущему или допущенному командиру.")
    front=state.setdefault("frontline",fresh())
    if kind=="front_register":
        register(state,front,action,at); return
    if kind=="front_deploy":
        deploy(state,front,action,at); return
    if kind=="front_contain":
        contain(state,front,action,at); return
    if kind=="front_release":
        from engine import linked
        dep=row(front["deployments"],action.get("id"),"Усиление не найдено.")
        p=row(state["planets"],dep["planet"],"Планета не найдена.")
        require(dep["count"]>0 and linked(state,p,dep["side"]) and not p["blocked"],"Нет сил или открытого пути для возврата.")
        state["inventory"][dep["side"]][dep["asset"]]["ready"]+=dep["count"]
        dep["count"]=0; event(front,at,p["id"],dep["scope"],"Усиление отозвано",dep["id"]); return
    if kind=="front_evaluate":
        r=row(front["records"],action.get("id"),"Сначала зарегистрируйте подтверждённый исход.")
        require(r["impact"] is None,"Данный исход уже учтён.")
        r["impact"]={side:integer(action.get(side),0,100000,"Боевая ценность") for side in SIDES}
        r["impact"]["note"]=text(action.get("note"),"Основание сопоставимой оценки и косвенные результаты")
        return
    t=row(front["threats"],action.get("id"),"Угроза не найдена.")
    if kind=="front_notice":
        disclose(front,t,action,at); return
    require(not t["closedAt"],"Угроза уже разрешена.")
    if kind=="front_begin":
        require(t["status"] in ("threat","response") and not t.get("begunAt"),"Атака уже начата.")
        t.update(status="attack",begunAt=stamp(at))
        event(front,at,t["planet"],"staff","Подтверждено начало атаки: "+t["title"],t["id"]);return
    if kind=="front_response":
        require(staff or any(key in t["disclosed"] for key in ("public","republic")),"Угроза не раскрыта стороне.")
        require(at<=orders.instant(t["deadline"]),"Срок для планирования ответа истёк.")
        t["response"]={"text":text(action.get("response"),"Решение командования"),"at":stamp(at)}
        t["status"]="attack" if threat_phase(t)=="attack" else "response"
        event(front,at,t["planet"],"republic","Ответ командования: "+t["response"]["text"],t["id"]);return
    if kind=="front_resolve":
        resolve(state,front,t,action,at);return
    raise ValueError("Неизвестное действие штаба фронта.")


def compare(rows,start,end):
    selected=[r for r in rows if start<=orders.instant(r["at"])<end]
    sums={s:sum(r["impact"][s] for r in selected if r["impact"] is not None) for s in SIDES}
    pending=sum(r["impact"] is None for r in selected)
    return {**sums,"pending":pending,"records":len(selected),
            "ratio":round(sums["cis"]/sums["republic"],3) if sums["republic"] and not pending else None}


def balance(front,at):
    here=timedelta(hours=48); rows=front["records"]
    start = at - timedelta(days=10)
    valued = sorted(((orders.instant(r["at"]), r["impact"]) for r in rows if r["impact"] is not None), key=lambda item:item[0])
    active = deque()
    totals = dict.fromkeys(SIDES, 0)
    peaks = dict.fromkeys(SIDES, 0)
    # The peak may fall exactly at the left boundary when older receipts still count.
    for t, impact in sorted([*(v for v in valued if start-here < v[0] <= at), (start, None)], key=lambda item:item[0]):
        while active and active[0][0] <= t-here:
            _, old = active.popleft()
            for side in SIDES: totals[side] -= old[side]
        if impact is not None:
            active.append((t,impact))
            for side in SIDES: totals[side] += impact[side]
        if t >= start:
            for side in SIDES: peaks[side] = max(peaks[side],totals[side])
    return {"current":compare(rows,at-here,at),"rotation":compare(rows,at-timedelta(days=10),at),
            "calibration":{"source":"LEAD-021","cis":25,"republic":55,"sortie":60,
                           "autonomous48":{"republic":110,"cis":100},"withSortie48":{"republic":170,"cis":100},"guaranteed":False},
            "cycles":[compare(rows,at-timedelta(hours=12*(i+1)),at-timedelta(hours=12*i)) for i in (3,2,1,0)],
            "peakCis":peaks["cis"], "peakRepublic":peaks["republic"],
            "plan":sum(t["plan"] for t in front["threats"] if at-here<orders.instant(t["at"])<=at)}


def project(state,role,actor,rights,now=None):
    at=moment(now);front=state.get("frontline") or fresh();staff=role in STAFF;rights=rights or {}
    out={"staff":staff,"canRespond":staff or bool(actor and rights.get("republic")),"threats":[]}
    deps=[deepcopy(d) for d in front["deployments"] if visibility(d["scope"],rights,staff)]
    known=units(state)
    if known and not staff:
        from council import project as council_view
        known=council_view(state,role,actor,rights,at)["units"]
    from strategy import support_rows
    out["worldSupport"]={p["id"]:support(state,p,known,deps,
        [r for r in support_rows(state,p["id"]) if visibility(r.get("scope",r["side"]),rights,staff)])
        for p in state["planets"]}
    out["deployments"]=deps
    out["events"]=[deepcopy(e) for e in front["events"] if visibility(e["scope"],rights,staff)]
    for t in reversed(front["threats"]):
        notices=[v for scope,v in t["disclosed"].items() if visibility(scope,rights,staff)]
        if not staff and not notices: continue
        info={k:deepcopy(v) for k,v in t.items() if not k.startswith("_")} if staff else {k:t[k] for k in ("id","title","planet","stage","deadline","warnings")}
        if not staff:
            last=max(notices,key=lambda n:n["at"])
            info.update(notice=last["notice"],publicAt=last["at"],status=last["status"],closedAt=last.get("closedAt"))
            if info["status"]=="resolved":info["summary"]=last["notice"]
            if (rights.get("repMember") or rights.get("republic")) and t.get("response") and info["status"]!="resolved":
                info["response"]=deepcopy(t["response"])
                if info["status"]=="threat":
                    info["status"]="response"
        else:
            info["status"]=threat_phase(t)
            info["summary"]=info.get("summary","")
            info["eligibleOperations"]=[] if t["closedAt"] else eligible_operations(state,front,t)
        info["due"]=info["status"]!="resolved" and orders.instant(info["deadline"])<=at
        out["threats"].append(info)
    if staff:
        claimed={id_ for t in front["threats"] for id_ in t["actions"]}
        out.update(pendingAttacks=[deepcopy(a) for a in attacks(state) if a["id"] not in claimed],
                   records=deepcopy(front["records"]),balance=balance(front,at))
    return out
