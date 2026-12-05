"""Unified planetary shields and immutable, audience-scoped reconnaissance snapshots."""
from copy import deepcopy
from datetime import timedelta
from secrets import token_hex

import orders

STAFF = {"owner", "admin", "gm", "lead"}
SIDES = ("republic", "cis")
SCOPES = ("staff", "public", *SIDES)
UPGRADE_COSTS = {"republic": (12, 11, 8), "cis": (15, 15, 15)}


def require(value, message):
    if not value:
        raise ValueError(message)


def ensure(state):
    return state.setdefault("defenseIntel", {"observations": [], "log": []})


def planet(state, pid):
    result = next((p for p in state["planets"] if p["id"] == pid), None)
    require(result is not None, "Планета не найдена.")
    return result


def total(p):
    base = p.get("defense")
    if p.get("owner") not in (*SIDES, "neutral") or type(base) is not int:
        return None
    temporary = max(0, min(1, p.get("temporaryDefense", 0) or 0))
    return base + min(temporary, max(0, 3 - base)) + int(p["id"] == "geonosis" and p["owner"] == "cis")


def sides_for(rights):
    rights = rights or {}
    return {side for side, member in (("republic", "repMember"), ("cis", "cisMember"))
            if rights.get(side) is True or rights.get(member) is True}


def audience(role, rights):
    return set(SCOPES) if role in STAFF else {"public", *sides_for(rights)}


def timestamp(at):
    return orders.stamp(at or orders.clock())


def features(p):
    result = []
    if p["id"] == "geonosis" and p["owner"] == "cis":
        result.append("Джеонозис добавляет один обычный щит при контроле КНС.")
    if p.get("productionActive") and p.get("bonus"):
        result.append(p["bonus"])
    return result


def observe(state, planet_id, scope, kind, at=None, ref=None, include_combat=False):
    """Record an actual observation once. Later publication retains its original age."""
    require(isinstance(scope, str) and scope in SCOPES, "Укажите получателя разведданных.")
    require(isinstance(kind, str) and 0 < len(kind.strip()) <= 500, "Укажите источник фактических сведений.")
    require(ref is None or isinstance(ref, str) and len(ref) <= 180, "Проверьте ссылку на источник.")
    p = planet(state, planet_id)
    require(total(p) is not None, "Фактическая оборона этого мира ещё не задана.")
    data = ensure(state)
    if ref:
        existing = next((r for r in data["observations"] if r.get("ref") == ref and r["planet"] == planet_id), None)
        if existing:
            publish(state, existing["id"], scope, at, duplicate_ok=True)
            return existing
    from fieldwork import public_snapshot
    ident = token_hex(8)
    base = p["defense"]
    observed = at or orders.clock()
    record = {"id": ident, "planet": planet_id, "owner": p["owner"], "observedTurn": state["turn"]["number"],
              "at": timestamp(observed), "observedAt": timestamp(observed),
              "expiresAt": timestamp(observed + timedelta(hours=72)),
              "source": kind.strip(), "ref": ref, "base": base, "total": total(p),
              "extra": total(p) - base, "garrison": p.get("garrison"),
              "features": features(p), "map": public_snapshot(p), "publications": []}
    record['controlSnapshot']={'owner':p.get('owner'),'stages':[{k:deepcopy(o.get(k)) for k in ('owner','working','destroyed')} for o in p.get('stages',[])]}
    if 'logistics' in state:
        import logistics,industry,hashlib
        # A saved random ID determines completeness once. No refresh rerolls it.
        categories=('supply','economy','infrastructure')
        digest=hashlib.sha256((ident+':v3-recon').encode()).digest()
        selected=sorted(categories,key=lambda key:hashlib.sha256((ident+key).encode()).digest())[:1+digest[0]%len(categories)]
        snapshot={'categories':selected,'observedAt':timestamp(observed),'expiresAt':timestamp(observed+timedelta(hours=72))}
        if 'supply' in selected:snapshot['supply']=logistics.observation_snapshot(state,planet_id,observed)
        if 'economy' in selected:
            row=industry.economy(state,planet_id)
            snapshot['economy']={'planet':planet_id,'modules':[{k:deepcopy(m.get(k)) for k in ('id','title','level','status','operational','damageClass','workProgress')} for m in row['modules'].values()]}
        if 'infrastructure' in selected:
            snapshot['infrastructure']=[{k:deepcopy(obj.get(k)) for k in ('id','type','side','planet','status','health','maxHealth','operational','sector')}
                for obj in state.get('installations',{}).get('objects',{}).values() if obj.get('planet')==planet_id]
        record['v30Snapshot']=snapshot
    if include_combat:
        import combat
        record["combat"] = deepcopy(combat.observation_snapshot(state,planet_id,observed))
    data["observations"].append(record)
    publish(state, ident, scope, at)
    return record


def publish(state, ident, scope, at=None, duplicate_ok=False):
    require(isinstance(scope, str) and scope in SCOPES, "Укажите аудиторию публикации.")
    data = ensure(state)
    record = next((r for r in data["observations"] if r["id"] == ident), None)
    require(record is not None, "Наблюдение не найдено.")
    duplicate = any(p["scope"] == scope for p in record["publications"])
    if duplicate and duplicate_ok:
        return
    require(not duplicate, "Эта сторона уже получила наблюдение.")
    record["publications"].append({"scope": scope, "at": timestamp(at)})


def apply(state, action, role, actor=None, rights=None, at=None):
    require(role in STAFF, "Подтверждать оборону и разведданные может ведущий.")
    kind = action.get("type")
    if kind == "defense_publish":
        publish(state, action.get("id"), action.get("scope"), at)
        return
    if kind == "defense_observe":
        require(type(action.get("includeCombat",False)) is bool,"Подтвердите, какие боевые характеристики действительно наблюдались.")
        observe(state, action.get("planet"), action.get("scope", "staff"), action.get("source"), at,
                include_combat=action.get("includeCombat",False))
        return
    require(kind == "defense_upgrade", "Неизвестное действие обороны.")
    from engine import is_open, movement, entry
    is_open(state)
    p = planet(state, action.get("planet"))
    side = action.get("side")
    require(isinstance(side, str) and side in SIDES and p["owner"] == side,
            "Оборону можно приобрести на своей планете.")
    require(p["supplied"] and not p["blocked"], "Для пополнения обороны требуется открытое снабжение.")
    base = p.get("defense")
    require(type(base) is int and 0 <= base < 3, "Покупаемая базовая оборона ограничена уровнем III.")
    cost = UPGRADE_COSTS[side][base]
    movement(state, side, -cost, "Оборона «" + p["name"] + "» · уровень " + str(base + 1), private=True)
    state["ledger"][-1]["scope"] = side
    p["defense"] = base + 1
    p["garrison"] = True
    message = p["name"] + " · Базовая оборона повышена до " + str(base + 1) + " щитов."
    entry(state, "defense", message, private=True, ref=p["id"])
    state["history"][-1]["scope"] = side
    ensure(state)["log"].append({"id": token_hex(8), "planet": p["id"], "scope": side,
                                "at": timestamp(at), "text": message})


def after(before, state, action, at=None):
    """A combat report or successful reconnaissance establishes a new observed state."""
    kind = action.get("type")
    if kind == "set_defense":
        p = planet(state, action.get("planet"))
        for row in state["history"][len(before["history"]):]:
            row.update(private=True, scope=p["owner"])
        return
    if kind == "finish_operation":
        op = next((o for o in state["operations"] if o["id"] == action.get("id")), None)
        if not op or op["status"] != "done":
            return
        combat = op["kind"] in ("assault", "space", "defense", "sabotage")
        recon = op["kind"] == "recon" and bool(op.get("achieved"))
        p = planet(state, op["planet"])
        if (combat or recon) and p.get("owner") in SIDES:
            observe(state, p["id"], "republic", "Боевой контакт" if combat else "Завершённая разведка", at, "operation:" + op["id"])
    if kind == "front_resolve":
        threat = next((t for t in state.get("frontline", {}).get("threats", []) if t["id"] == action.get("id")), None)
        if threat and threat["status"] == "resolved" and threat["result"] != "withdrawn":
            for side in SIDES:
                observe(state, threat["planet"], side, "Разрешённое сражение", at, "front:" + threat["id"])
    if kind == 'council_resolve':
        battle=next((row for row in state.get('council',{}).get('actions',[]) if row['id']==action.get('id')),None)
        if battle and battle.get('status')=='resolved' and battle.get('result')!='withdrawn':
            for side in SIDES:
                observe(state,battle['planet'],side,'Подтверждённый самостоятельный бой',at,'autonomous:'+battle['id'])


def known_record(records, pid, turn, scopes):
    visible = [r for r in records if r["planet"] == pid and any(p["scope"] in scopes for p in r["publications"])]
    return max(visible, key=lambda r: orders.instant(r.get("observedAt") or r["at"]), default=None)


def observation_time(record, at=None):
    """Legacy records already contain their actual observation timestamp in at."""
    observed = orders.instant(record.get("observedAt") or record["at"])
    expires = observed + timedelta(hours=72)
    now = at or orders.clock()
    hours = max(0, (now - observed).total_seconds() / 3600)
    return {"observedAt": orders.stamp(observed), "expiresAt": orders.stamp(expires),
            "ageHours": hours, "age": int(hours // 24), "stale": now >= expires}


def expire(state, at):
    data = ensure(state)
    processed = data.setdefault("expiryProcessed", [])
    due = [row["id"] for row in data["observations"] if row["id"] not in processed and observation_time(row, at)["stale"]]
    processed.extend(due)
    return bool(due)


def next_deadline(state, at=None):
    data = state.get("defenseIntel", {})
    return min((orders.instant(row.get("observedAt") or row["at"]) + timedelta(hours=72)
                for row in data.get("observations", []) if row["id"] not in data.get("expiryProcessed", [])), default=None)


def knowledge(p, record, turn, live=False, own=False, at=None):
    if live and total(p) is not None:
        base = p["defense"]
        return {"known": True, "stale": False, "own": own, "observedTurn": turn, "age": 0, "ageHours": 0,
                "observedAt": timestamp(at), "expiresAt": None,
                "source": "Собственная оборона" if own else "Учёт ведущего", "base": base,
                "total": total(p), "extra": total(p) - base, "legacy": base > 3}
    if record:
        timing = observation_time(record, at)
        stale = timing["stale"]
        return {"known": not stale, "stale": stale, "own": False, "observedTurn": record["observedTurn"],
                **timing, "source": record["source"], "base": None if stale else record["base"],
                "total": None if stale else record["total"], "extra": None if stale else record["extra"],
                "legacy": record["base"] > 3}
    return {"known": False, "stale": False, "own": False, "observedTurn": None, "age": None, "ageHours": None,
            "observedAt": None, "expiresAt": None, "source": "Нет наблюдения обороны",
            "base": None, "total": None, "extra": None, "legacy": False}


def project(state, out, role, actor=None, rights=None, at=None):
    """Run last, after all views, to close indirect state and summary leaks."""
    staff = role in STAFF
    scopes = audience(role, rights)
    own_sides = sides_for(rights)
    turn = state["turn"]["number"]
    raw = state.get("defenseIntel", {"observations": [], "log": []})
    observations = []
    for record in raw["observations"]:
        publications = [p for p in record["publications"] if p["scope"] in scopes]
        if publications:
            row = deepcopy(record)
            row["publications"] = deepcopy(publications)
            row.update(observation_time(row, at))
            if row["stale"] and not staff:row.pop("v30Snapshot",None)
            observations.append(row)
    out["defense"] = {"staff": staff, "upgradeCosts": deepcopy(UPGRADE_COSTS), "observations": observations,
                      "log": [deepcopy(r) for r in raw["log"] if r["scope"] in scopes]}
    by_id = {p["id"]: p for p in state["planets"]}
    for p in out["planets"]:
        actual = by_id[p["id"]]
        own = actual["owner"] in own_sides
        live = staff or own
        record = known_record(raw["observations"], p["id"], turn, scopes)
        seen = knowledge(actual, record, turn, live, own, at)
        p.update(defense=seen["base"], defenseTotal=seen["total"], defenseKnowledge=seen)
        if not live:
            p["garrison"] = record.get("garrison") if record and seen["known"] else None
            p.pop("heavyGarrison", None)
            p["bonus"] = " ".join(record["features"]) if record and seen["known"] else "Доступные военные особенности требуют свежего наблюдения."
            support_map = out.get("frontline", {}).get("worldSupport", {})
            if p["id"] in support_map and not p.get("isNeutral"):
                support_map[p["id"]] = [entry for entry in support_map[p["id"]] if entry["id"] != "garrison"]
                support_map[p["id"]].insert(0, {"id":"garrison", "side":p["owner"], "domain":"ground",
                    "name":"Базовая оборона", "benefit":"По разведданным · " + str(seen["total"]) + " щитов" if seen["known"] else "Состав базовой обороны неизвестен.",
                    "ends":"До нового подтверждённого наблюдения"})
        if p.get("isNeutral"):
            p["bonus"] = actual.get("bonus", "")
    if not staff:
        for report in out.get("summaries", []):
            for pid, row in report.get("worlds", {}).items():
                if row.get("owner") not in own_sides:
                    row["defense"] = None
        # Side-scoped own spending and corrections retain their audit trail.
        for key in ("history", "ledger"):
            present = {r["id"] for r in out.get(key, [])}
            out.setdefault(key, []).extend(deepcopy(r) for r in state.get(key, [])
                                          if r["id"] not in present and r.get("scope") in own_sides)
    timeline = out.get("fieldwork", {}).get("chronicle")
    if timeline is not None:
        for row in observations:
            for publication in row["publications"]:
                if publication["scope"] == "staff":
                    continue
                snapshot = deepcopy(row["map"])
                if "combat" in row:
                    snapshot["combat"]=deepcopy(row["combat"])
                snapshot.update(defense=row["base"], defenseTotal=row["total"], observedTurn=row["observedTurn"],
                                observedAt=row['observedAt'],expiresAt=row['expiresAt'],ageHours=row['ageHours'],stale=row['stale'])
                timeline.append({"id": "defense:" + row["id"] + ":" + publication["scope"], "at": publication["at"],
                                 "scope": publication["scope"], "planet": row["planet"], "snapshot": snapshot,
                                 "text": "Получены сведения об обороне, ход наблюдения " + str(row["observedTurn"]) + ". " + row["source"]})
        timeline.sort(key=lambda r: orders.instant(r["at"]))
