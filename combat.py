"""LEAD-028/029: dated physical contacts, shared garrisons and real retreats.

Automatic rates are frozen for the current twelve-hour contact phase. Reads do
not create extra phases: thresholds, component death and physical events split
the phase, and every elapsed interval is recorded once. This module never
captures a planet and never invents a formation's power or a transport's load.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from math import isfinite
from secrets import token_hex
import json

import access
import cadence
import formations
import integrity
import planet_features

STAFF = {"owner", "admin", "gm", "lead"}
SIDES = {"republic", "cis", "neutral"}
EPS = 1e-8
PHASE = timedelta(hours=12)
INITIAL = {"ord-cestus": ("republic", 80), "orto-plutonia": ("republic", 60),
           "abafar": ("republic", 80), "ukio": ("cis", 40), "molavar": ("cis", 20),
           "rodia": ("cis", 40), "christophsis": ("cis", 60), "ryloth": ("cis", 40),
           "hypori": ("cis", 60), "geonosis": ("cis", 100),
           **{pid: ("neutral", 80) for pid in ("mandalore", "toydaria", "nal-hutta", "ord-mantell")}}
CONDITIONS = {"openTerrain", "vehicleRoute", "fortified", "firePositions", "spotting",
              "firstLanding", "delivered", "defenseTask", "heldOrbit", "station", "ownConvoy",
              "orbitAccess", "coordination"}
RETREAT_ACTIVE = {"ordered", "blocked", "loading", "transit", "interrupted"}
LABELS = {"battle": "В бою", "ordered": "Отступает", "blocked": "Отход заблокирован",
          "loading": "Эвакуируется", "transit": "В пути", "arrived": "Прибыл",
          "destroyed": "Небоеспособен", "interrupted": "Перелёт прерван", "ready": "Готов"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def moment(at=None):
    return cadence.instant(at or datetime.now(timezone.utc))


def stamp(at):
    return cadence.stamp(moment(at))


def number(value, label, maximum=1e9, minimum=0):
    require(type(value) in (int, float) and isfinite(value) and minimum <= value <= maximum,
            label + ": требуется конечное число в допустимых пределах.")
    return float(value)


def text(value, label="Основание", limit=1500):
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit, label + ": укажите текст.")
    return value.strip()


def unit(state, uid):
    result = state.get("council", {}).get("units", {}).get(uid)
    require(result is not None, "Нужно существующее физическое соединение.")
    return result


def world(state, pid):
    return planet_features.world(state, pid)


def ensure(state, fresh=False):
    integrity.ensure(state, fresh=fresh)
    data = state.setdefault("combat", {})
    for key in ("battles", "garrisons", "retreats", "retreatPlans", "blockades"):
        data.setdefault(key, {})
    for key in ("ledger", "events"):
        data.setdefault(key, [])
    data.setdefault("cursor", None)
    data.setdefault("rates", None)
    data.setdefault("schema", 1)
    for p in state.get("planets", []):
        if p["id"] in data["garrisons"]:
            continue
        initial = INITIAL.get(p["id"])
        old_h = p.get("garrisonHealth")
        old_max = p.get("garrisonMaxHealth")
        known_old = type(old_h) in (int, float) and isfinite(old_h) and old_h >= 0
        clean = fresh or state.get("startingTemplate") is True
        known = known_old or bool(clean and initial)
        hmax = float(old_max) if type(old_max) in (int, float) and isfinite(old_max) and old_max > 0 else 100.0
        health = min(float(old_h), hmax) if known_old else (hmax if known else None)
        data["garrisons"][p["id"]] = {"planet": p["id"], "side": p.get("owner", initial[0] if initial else None),
            "maxHealth": hmax, "health": health, "freeHealth": health, "freeMaxHealth": hmax,
            "allocations": {}, "complete": known, "remnants": [], "deployedAssets": [],
            "power": initial[1] if clean and initial else None}
    _sync_garrisons(state)
    return data


def _sync_garrisons(state):
    for p in state.get("planets", []):
        g = state.get("combat", {}).get("garrisons", {}).get(p["id"])
        if not g:
            continue
        if g.get("freeHealth") is not None:
            g["health"] = g["freeHealth"] + sum(a["health"] for a in g["allocations"].values())
        # A new owner never inherits enemy soldiers, nor resets the old H pool.
        g["controlled"] = g["side"] == p.get("owner")
        g["complete"] = g.get("health") is not None


def garrison_power(state, pid, at=None):
    p = world(state, pid)
    base = p.get("defense")
    if type(base) is not int or not 0 <= base <= 3:
        return None
    at = moment(at)
    # Expiry is an internal combat boundary; the outer feature service may not
    # have changed its stored status yet during a long offline catch-up.
    tasks = state.get("features", {}).get("tasks", [])
    active_tasks = [t for t in tasks if not t.get("expiresAt") or moment(t["expiresAt"]) > at]
    feature_state = {**state, "features": {**state.get("features", {}), "tasks": active_tasks}}
    temporary = planet_features.defense_bonus(feature_state, pid, at)
    effective = base + min(1, temporary, max(0, 3 - base))
    return 20.0 * (effective + 1 + int(pid == "geonosis" and p.get("owner") == "cis"))


def _event(state, kind, at, side=None, **fields):
    row = {"id": token_hex(8), "kind": kind, "at": stamp(at), "side": side, **fields}
    state["combat"]["events"].append(row)
    return row


def _signature(state, at):
    values = {"units": {}, "garrisons": {}, "blockades": state["combat"]["blockades"],
              "battles": {k: {field: v.get(field) for field in ("status", "mode", "participants", "supports", "garrisons", "installations", "sector", "targetKinds", "damageSources")}
                          for k, v in state["combat"]["battles"].items()},
              "edges": state.get("edges", []), "blockedEdges": state.get("blockedEdges", []),
              "routes": state.get("features", {}).get("routes", {}),
              "carriers": {k: v for k, v in state.get("features", {}).get("assets", {}).items() if v.get("kind") == "transport"},
              "installations": state.get("installations",{}).get("objects",{}),
              "installationSites": {key:{field:row.get(field) for field in
                    ("planet","side","controlled","accessible","supplied","powered","powerSource")}
                    for key,row in state.get("installations",{}).get("sites",{}).items()},
              "installationCrews": {key:{field:row.get(field) for field in
                    ("side","location","available","physicalIds")}
                    for key,row in state.get("installations",{}).get("crews",{}).items()}}
    for uid, u in state.get("council", {}).get("units", {}).items():
        try:
            health = integrity.describe(state, uid, at)
        except ValueError:
            health = None
        values["units"][uid] = {"health": health, **{k: u.get(k) for k in
            ("planet", "stage", "domain", "status", "available", "supplied", "inBattle", "mobile", "canDisengage", "transportLoad", "engineeringLock", "militaryTask")}}
    for p in state.get("planets", []):
        g = state["combat"]["garrisons"][p["id"]]
        values["garrisons"][p["id"]] = {"power": garrison_power(state, p["id"], at), "owner": p.get("owner"),
            "garrison": g, "transit": p.get("transitSides"), "blocked": p.get("blocked"),
            "supplied":p.get("supplied"), "stageOwners":[stage.get("owner") for stage in p.get("stages",[])]}
    if "logistics" in state:
        import logistics
        values["supplyDefense"]={p["id"]:logistics.defense_multiplier(state,p["id"]) for p in state.get("planets",[])}
    return json.dumps(values, sort_keys=True, ensure_ascii=False, default=str)


def changed(state, at=None):
    """Invalidate only an actual physical mutation, not an ordinary timer read."""
    data = ensure(state)
    current = _signature(state, moment(at))
    if current != data.get("physicalSignature"):
        data["rates"] = None
        data["physicalSignature"] = current


def _blockade_position(u, pid):
    return bool(pid and u.get("kind") == "fleet" and u.get("planet") == pid and u.get("domain") == "space"
                and u.get("available") is True and not u.get("engineeringLock") and not u.get("militaryTask")
                and u.get("status") not in ("transit", "destroyed", "closed", "split", "unplaced", "repair"))


def active_blockades(state, pid, side, at=None):
    result = []
    now = moment(at)
    for b in state.get("combat", {}).get("blockades", {}).values():
        if not b.get("active") or b.get("planet") != pid or b.get("side") == side or b.get("canBlock") is not True:
            continue
        if moment(b["startedAt"]) > now or b.get("endedAt") and moment(b["endedAt"]) <= now:
            continue
        u = state.get("council", {}).get("units", {}).get(b["unit"], {})
        if not _blockade_position(u, pid):
            continue
        try:
            h = integrity.describe(state, b["unit"], now)
        except ValueError:
            continue
        if h.get("health") is not None and h["health"] > EPS:
            result.append(b)
    return result


def _physical_ids(state, uid):
    data = state.get("formations", {})
    u = data.get("units", {}).get(uid, {})
    family = data.get("families", {}).get(u.get("family"), {})
    members = family.get("children", []) if uid == "rep_army4" else [uid]
    ids = {x["id"] for member in members for x in data.get("units", {}).get(member, {}).get("roster", []) if isinstance(x.get("id"), str)}
    for row in data.get("reservations", {}).values():
        if row.get("recipient") in members and row.get("status") in ("active", "finishing"):
            ids.update(row.get("physicalIds", []))
    return ids


def physical_in_use(state, physical_ids, omit=None):
    ids = set(physical_ids)
    return any(b["id"] != omit and b.get("status") == "active" and ids.intersection(s.get("physicalIds", []))
               for b in state.get("combat", {}).get("battles", {}).values() for s in b.get("supports", []))


def _contribution(info):
    if not info.get("complete"):
        return None
    return sum(c["power"] * c["health"] / c["maxHealth"] for c in info["components"] if c["maxHealth"] > 0)


def _available_components(info):
    return [c for c in info.get("components", []) if c.get("available", True) and c.get("health", 0) > EPS]


def _profile(info, part, battle):
    c, profile = part.get("conditions", {}), info.get("profile")
    attack = part["task"] == "attack"
    ground = battle["domain"] == "ground"
    bonus = (profile == "infantry" and ground and not attack
        or profile == "armor" and ground and attack and c.get("openTerrain") and c.get("vehicleRoute")
        or profile == "artillery" and ground and attack and all(c.get(k) for k in ("fortified", "firePositions", "spotting"))
        or profile == "assault" and ground and attack and c.get("firstLanding") and c.get("delivered")
        or profile == "heavy_fleet" and not ground and attack
        or profile == "defense_fleet" and not ground and not attack and c.get("defenseTask") and any(c.get(k) for k in ("heldOrbit", "station", "ownConvoy")))
    return 1.15 if bonus else 1.0


def _present(state, battle, uid):
    u = unit(state, uid)
    return (u.get("planet") == battle["planet"] and u.get("stage") == battle["stage"]
            and u.get("domain") == battle["domain"] and u.get("available") is True and u.get("supplied") is True
            and not u.get("engineeringLock") and u.get("status") not in ("transit", "closed", "split", "destroyed", "unplaced", "repair"))


def _support_available(state, battle, support, at):
    u = unit(state, support["unit"])
    if (u.get("planet") != battle["planet"] or u.get("domain") != "space" or u.get("available") is not True
            or u.get("supplied") is not True or u.get("engineeringLock") or u.get("militaryTask") or u.get("status") in ("transit", "closed", "split", "destroyed", "unplaced", "repair")
            or active_blockades(state, battle["planet"], u["side"], at)):
        return False
    if not all(support.get("conditions", {}).get(k) is True for k in ("orbitAccess", "coordination")):
        return False
    if any(b.get("status") == "active" and b["domain"] == "space" and any(p["unit"] == u["id"] for p in b["participants"])
           for b in state["combat"]["battles"].values()):
        return False
    # A previous space episode owned by another subsystem also prevents support.
    if u.get("inBattle") and u["inBattle"] != battle["id"]:
        return False
    info = integrity.describe(state, u["id"], at)
    return info.get("profile") == "landing_fleet" and info.get("health") is not None and info["health"] > EPS


def _installation_live(state, obj, battle, at):
    """Only a completed, supplied physical position in the actual firing sector."""
    if not obj or obj.get("kind")!="structure" or obj.get("inBaseG"):
        return False
    if obj.get("planet")!=battle.get("planet") or obj.get("sector")!=battle.get("sector"):
        return False
    if obj.get("status") in ("building","destroyed","repair","lost","captured") or obj.get("job") or obj.get("suppressed"):
        return False
    if obj.get("health",0)<=EPS or obj.get("maxHealth",0)<=0:
        return False
    keys=("controlled","operational","crewReady") if "logistics" in state else ("controlled","operational","supplied","powered","crewReady")
    if not all(obj.get(k) is True for k in keys):return False
    import installations
    if not installations.eligible(state,obj,battle,at):return False
    p=world(state,obj["planet"])
    stage=obj.get("stage")
    if type(stage) is int and (not 0<=stage<len(p["stages"]) or p["stages"][stage].get("owner")!=obj["side"]):
        return False
    return True


def _installation_fires(state,obj,battle,at):
    if not _installation_live(state,obj,battle,at) or obj.get("type")=="shield":return False
    enemy_types=set()
    for side,kinds in battle.get("targetKinds",{}).items():
        if side!=obj["side"]:enemy_types.update(kinds)
    if not enemy_types:
        enemy_types={"ground" if battle["domain"]=="ground" else "capital_ship"}
    allowed={"position":{"ground","armor"},"artillery":{"ground","armor"},"antiAir":{"air","aircraft","transport"},
             "antiLanding":{"transport","landing_transport"}}.get(obj.get("type"),set())
    return bool(allowed & enemy_types & set(obj.get("targetKinds",allowed)))


def _garrison_target_key(battle):
    return "garrison:"+battle["planet"]+":"+battle["id"]


def _garrison_shield_binding(state,battle,obj,allocated=True):
    """One physical defended object maps to this battle's existing G slice."""
    if not obj or battle.get("domain")!="ground" or obj.get("planet")!=battle.get("planet"):
        return False
    if obj.get("kind")!="infrastructure" and not (obj.get("kind")=="structure" and obj.get("inBaseG") is True):
        return False
    if type(obj.get("stage")) is not int or obj["stage"]!=battle.get("stage"):
        return False
    if obj.get("sector") is not None and obj["sector"]!=battle.get("sector"):
        return False
    g=state.get("combat",{}).get("garrisons",{}).get(battle["planet"],{})
    if obj.get("side")!=g.get("side") or not g.get("controlled"):
        return False
    if not any(row.get("planet")==battle["planet"] for row in battle.get("garrisons",[])):
        return False
    if allocated:
        part=g.get("allocations",{}).get(battle.get("id"))
        return bool(part and part.get("stage")==obj["stage"] and part.get("health",0)>EPS)
    # During create/configure the same allocation is already checked by
    # _garrison_allocations; it is committed only after all bindings validate.
    return True


def _shield_fraction(state,battle,target_key,at,sources=None):
    records=sources if sources is not None else battle.get("damageSources",{}).get(target_key,[])
    absorbed=0.0
    for record in records:
        if record.get("kind") not in ("external_artillery","external_air") or record.get("external") is not True:continue
        protected=record.get("object")
        victim=state.get("installations",{}).get("objects",{}).get(protected,{})
        if target_key.startswith("garrison:") and (not battle.get("id") or
                target_key!=_garrison_target_key(battle) or not _garrison_shield_binding(state,battle,victim)):
            continue
        best=0.0
        for obj in state.get("installations",{}).get("objects",{}).values():
            if obj.get("type")!="shield" or obj.get("protectedObject")!=protected or not _installation_live(state,obj,battle,at):continue
            if victim.get("side")!=obj.get("side"):continue
            best=max(best,.25*obj["health"]/obj["maxHealth"])
        absorbed+=record.get("fraction",0)*min(.25,best)
    return min(.25,max(0,absorbed))


def _validate_installations(state,battle,action,at):
    ids=action.get("installations",battle.get("installations",[]))
    require(isinstance(ids,list) and all(isinstance(x,str) for x in ids) and len(ids)==len(set(ids)),"Укажите уникальные сооружения этого боя.")
    if ids:
        battle["sector"]=text(action.get("sector",battle.get("sector")),"Реальный сектор боя",200)
    elif "sector" in action:battle["sector"]=text(action["sector"],"Реальный сектор боя",200)
    objects=state.get("installations",{}).get("objects",{})
    for ident in ids:
        obj=objects.get(ident)
        require(obj and obj.get("kind")=="structure" and not obj.get("inBaseG"),"Нужна отдельная реальная установка, ещё не включённая в G.")
        require(obj.get("planet")==battle["planet"] and obj.get("sector")==battle.get("sector"),"Сооружение находится вне указанного сектора боя.")
        require(not any(b.get("status")=="active" and b["id"]!=battle["id"] and ident in b.get("installations",[]) for b in state["combat"]["battles"].values()),
                "Установка уже занята другим боем.")
    kinds=action.get("targetKinds",battle.get("targetKinds",{}))
    require(isinstance(kinds,dict) and set(kinds)<=set(SIDES)|{"neutral"},"Проверьте стороны фактически доступных целей.")
    for values in kinds.values():
        require(isinstance(values,list) and values and all(x in ("ground","armor","air","aircraft","transport","landing_transport","capital_ship") for x in values),
                "Подтвердите фактически присутствующие виды целей.")
    damage_sources=action.get("damageSources",battle.get("damageSources",{}))
    require(isinstance(damage_sources,dict),"Источники урона задаются отдельно для каждой цели.")
    normalized={}
    for key,records in damage_sources.items():
        require(isinstance(key,str) and isinstance(records,list),"Проверьте происхождение урона.")
        if key=="garrison:"+battle["planet"]:key=_garrison_target_key(battle)
        require(key not in normalized,"Одна цель имеет одну разметку источников урона; короткая и полная ссылки не дублируются.")
        total=0
        for row in records:
            require(isinstance(row,dict) and row.get("object") in objects and row.get("kind") in ("external_artillery","external_air","internal","other"),"Нужны реальный защищаемый объект и источник урона.")
            obj=objects[row["object"]]
            require(obj.get("planet")==battle["planet"],"Защищаемый объект находится на другой планете.")
            # A generator protects one physical object, never arbitrary armies elsewhere.
            separate=(key=="installation:"+row["object"] and obj.get("kind")=="structure"
                      and obj.get("inBaseG") is False and row["object"] in ids)
            garrison=(key==_garrison_target_key(battle) and _garrison_shield_binding(state,battle,obj,allocated=False))
            require(separate or garrison,"Разметка относится к отдельной участвующей установке или реальному объекту той же стадии/стороны с выделенной этому бою долей G.")
            total+=number(row.get("fraction"),"Доля соответствующего урона",maximum=1)
            require(type(row.get("external")) is bool,"Подтвердите внешнее или внутреннее происхождение огня.")
        require(total<=1+EPS,"Суммарные доли одного урона не превышают 100%.")
        normalized[key]=deepcopy(records)
    battle.update(installations=deepcopy(ids),targetKinds=deepcopy(kinds),damageSources=normalized)


def _assessment(state, battle, at):
    import logistics
    supply_factor=lambda pid:logistics.defense_multiplier(state,pid) if "logistics" in state else 1.0
    strengths, targets, incomplete = {}, {}, []
    for part in battle["participants"]:
        uid = part["unit"]
        if not _present(state, battle, uid):
            continue
        u, info = unit(state, uid), integrity.describe(state, uid, at)
        if not info.get("complete"):
            incomplete.append(uid)
            continue
        if info["health"] <= EPS:
            continue
        components = _available_components(info)
        if not components:
            continue
        side = u["side"]
        strengths[side] = strengths.get(side, 0) + _contribution(info) * _profile(info, part, battle)
        targets.setdefault(side, []).append({"key": "unit:" + uid, "unit": uid,
            "health": sum(c["health"] for c in components), "maxHealth": sum(c["maxHealth"] for c in components),
            "components": components})
    for entry in battle["garrisons"]:
        g = state["combat"]["garrisons"][entry["planet"]]
        allocation = g["allocations"].get(battle["id"])
        if not allocation or not g.get("controlled") or allocation["health"] <= EPS:
            continue
        power = garrison_power(state, entry["planet"], at)
        if power is None:
            incomplete.append("garrison:" + entry["planet"])
            continue
        side = g["side"]
        strengths[side] = strengths.get(side, 0) + power * allocation["health"] / g["maxHealth"] * supply_factor(entry["planet"])
        targets.setdefault(side, []).append({"key": "garrison:" + entry["planet"] + ":" + battle["id"],
            "planet": entry["planet"], "battle": battle["id"], "health": allocation["health"], "maxHealth": allocation["maxHealth"]})
    for support in battle["supports"]:
        if not _support_available(state, battle, support, at):
            continue
        u, info = unit(state, support["unit"]), integrity.describe(state, support["unit"], at)
        value = _contribution(info)
        if value is not None:
            strengths[u["side"]] = strengths.get(u["side"], 0) + value * support["fraction"]
        else:
            incomplete.append(support["unit"])
    for ident in battle.get("installations",[]):
        obj=state.get("installations",{}).get("objects",{}).get(ident)
        if not _installation_fires(state,obj,battle,at):continue
        side=obj["side"]
        strengths[side]=strengths.get(side,0)+obj["power"]*obj["health"]/obj["maxHealth"]*supply_factor(obj["planet"])
        targets.setdefault(side,[]).append({"key":"installation:"+ident,"installation":ident,"health":obj["health"],"maxHealth":obj["maxHealth"]})
    return strengths, targets, incomplete


def _snapshot_rates(state, at):
    data = state["combat"]
    rates, upcoming = [], []
    for battle in data["battles"].values():
        if battle.get("status") != "active" or battle["mode"] != "auto":
            continue
        end = moment(battle["phaseEnd"])
        while end <= at:
            end += PHASE
        battle["phaseEnd"] = stamp(end)
        strengths, targets, incomplete = _assessment(state, battle, at)
        battle["incomplete"] = incomplete
        battle["assessment"] = {"at": stamp(at), "strengths": strengths}
        present = [side for side in targets if targets[side]]
        if incomplete or len(present) != 2:
            battle["contact"] = False
            continue
        battle["contact"] = True
        upcoming.append(end)
        weak, strong = sorted(present, key=lambda side: strengths.get(side, 0))
        rate = max(0.0, strengths[strong] - strengths[weak]) * .1 / 12
        total_max = sum(t["maxHealth"] for t in targets[weak])
        row = {"battle": battle["id"], "strengths": strengths, "weak": weak, "hourlyLoss": rate, "targets": []}
        for target in targets[weak]:
            target = deepcopy(target)
            target["rawHourlyLoss"] = rate * target["maxHealth"] / total_max
            target["shieldFraction"] = _shield_fraction(state,battle,target["key"],at)
            target["hourlyLoss"] = target["rawHourlyLoss"]*(1-target["shieldFraction"])
            row["targets"].append(target)
        rates.append(row)
    data["rates"] = {"at": stamp(at), "battles": rates, "phaseEnd": stamp(min(upcoming)) if upcoming else None}
    return data["rates"]


def _target_health(state, target, at):
    if "unit" in target:
        return integrity.describe(state, target["unit"], at)
    if "installation" in target:
        return state["installations"]["objects"][target["installation"]]
    g = state["combat"]["garrisons"][target["planet"]]
    return g["allocations"][target["battle"]]


def _rate_deadline(state, rates, cursor):
    dates = [moment(rates["phaseEnd"])] if rates.get("phaseEnd") else []
    for row in rates["battles"]:
        for target in row["targets"]:
            rate = target["hourlyLoss"]
            if rate <= EPS:
                continue
            h = _target_health(state, target, cursor)
            available_health = sum(c["health"] for c in _available_components(h)) if "unit" in target else h["health"]
            if available_health > EPS:
                dates.append(cursor + timedelta(hours=available_health / rate))
            if "unit" in target:
                u = unit(state, target["unit"])
                if u["kind"] == "army" and not h.get("retreatLocked") and h["health"] > .5 * h["maxHealth"] + EPS:
                    dates.append(cursor + timedelta(hours=(h["health"] - .5 * h["maxHealth"]) / rate))
                available = _available_components(h)
                total_max = sum(c["maxHealth"] for c in available)
                for component in available:
                    component_rate = rate * component["maxHealth"] / total_max
                    dates.append(cursor + timedelta(hours=component["health"] / component_rate))
    return min(dates) if dates else None


def _damage_target(state, target, amount, at):
    if "unit" in target:
        return integrity.damage(state, target["unit"], amount, at)
    if "installation" in target:
        import installations
        return installations.damage(state,target["installation"],amount,at,source="combat")
    allocation = state["combat"]["garrisons"][target["planet"]]["allocations"][target["battle"]]
    actual = min(max(amount, 0), allocation["health"])
    allocation["health"] = max(0.0, allocation["health"] - actual)
    return actual


def _advance(state, rates, start, end):
    hours = (end - start).total_seconds() / 3600
    if hours <= 0:
        return
    for row in rates["battles"]:
        battle = state["combat"]["battles"][row["battle"]]
        losses = []
        # All rates were computed from the same pre-interval state.
        for target in row["targets"]:
            # The interval's old components take its result before an expiry or
            # departure at its right boundary changes physical availability.
            damage = _damage_target(state, target, target["hourlyLoss"] * hours, start)
            if damage > EPS:
                losses.append({"unit": target.get("unit"), "planet": target.get("planet"), "installation":target.get("installation"),
                    "side": row["weak"], "damage": damage,"shieldAbsorbed":target.get("rawHourlyLoss",target["hourlyLoss"])*hours-damage})
        state["combat"]["ledger"].append({"id": token_hex(8), "battle": battle["id"], "mode": "auto",
            "fromAt": stamp(start), "toAt": stamp(end), "strengths": deepcopy(row["strengths"]),
            "damage": sum(x["damage"] for x in losses), "losses": losses})
        battle["resolvedUntil"] = stamp(end)
    _sync_garrisons(state)


def _own_commander(state, uid, role, actor, rights):
    require(access.can_command_unit(state,uid,role,actor,rights),
            "Приказ доступен RC/KC для своего управляемого соединения; автономные силы ведёт система/A.")


def _active_retreat(state, uid):
    return next((r for r in state["combat"]["retreats"].values() if r["unit"] == uid and r["status"] in RETREAT_ACTIVE), None)


def _completed_retreat(state, uid):
    """An actual exit follows its components through a later split or merge."""
    u = unit(state, uid)
    f = state["formations"]["units"].get(uid, {})
    family = state["formations"]["families"].get(f.get("family"), {})
    lineage = {uid}
    if family.get("id") != "rep_army4":
        if uid == family.get("id"):
            lineage.update(family.get("priorChildren", []))
        elif u.get("parentId"):
            lineage.add(u["parentId"])
    return next((r for r in reversed(list(state["combat"]["retreats"].values()))
        if r["unit"] in lineage and r["status"] == "arrived" and not r.get("resumedAt")
        and r.get("destination") == u.get("planet")), None)


def _new_retreat(state, uid, at, automatic=False, reason="Порог 50% прочности"):
    existing = _active_retreat(state, uid)
    if existing:
        return existing
    u = unit(state, uid)
    integrity.set_retreat(state, uid, True)
    row = {"id": token_hex(8), "unit": uid, "side": u["side"], "origin": u.get("planet"),
           "status": "ordered", "at": stamp(at), "automatic": automatic, "reason": reason,
           "penaltyApplied": False, "plan": deepcopy(state["combat"]["retreatPlans"].get(uid))}
    state["combat"]["retreats"][row["id"]] = row
    u.update(action="retreat", task="Отход", retreatOrder=row["id"])
    _event(state, "retreat_order", at, u["side"], unit=uid, ref=row["id"], automatic=automatic)
    return row


def _route(state, route, side, origin, at, fleet=False, in_transit=False):
    require(isinstance(route, list) and len(route) >= 2 and all(isinstance(p, str) for p in route)
            and len(route) == len(set(route)), "Закрыт маршрут: нужен фактический путь без циклов.")
    require(route[0] == origin, "Закрыт маршрут: начальная точка не совпадает с положением сил.")
    from engine import allowed_transit
    edges = {frozenset(e) for e in state.get("edges", [])}
    closed = {frozenset(e) for e in state.get("blockedEdges", [])}
    hours = 0
    for index, pid in enumerate(route):
        p = world(state, pid)
        if not index:
            if not fleet and not in_transit:
                require(not active_blockades(state, pid, side, at), "Вражеская блокада закрывает выход.")
            continue
        require(allowed_transit(p, side), "Нет допустимого места сбора или права прохода.")
        require(not active_blockades(state, pid, side, at), "Закрыт маршрут: подтверждена вражеская блокада.")
        edge = frozenset(route[index-1:index+1])
        require(edge in edges and edge not in closed, "Закрыт маршрут: участок недоступен.")
        previous = route[index-1]
        link = state.get("features", {}).get("routes", {}).get(planet_features.edge_key(previous, pid), {})
        section = world(state, previous)["name"] + " → " + p["name"]
        try:
            hours += number(link.get("hours"), "Время конкретного маршрута", minimum=EPS)
        except ValueError:
            raise ValueError("Не подтверждено время перелёта: " + section +
                             ". Время рейса снабжения его не заменяет. Ведущему нужно указать длительность участка.") from None
    destination = world(state, route[-1])
    require(destination.get("owner") == side or destination.get("owner") == "neutral" and allowed_transit(destination, side),
            "Нет допустимого места сбора.")
    return hours


def _carrier_load(state, carrier, omit=None):
    return sum(r.get("load", 0) for r in state["combat"]["retreats"].values()
               if r["id"] != omit and r.get("carrier") == carrier and r.get("reserved")
               and r["status"] in RETREAT_ACTIVE)


def _retreat_requirements(state, row, at, transit=False):
    u = unit(state, row["unit"])
    require(u.get("status") not in ("closed", "split", "unplaced") and not u.get("aggregate"),
            "Отход относится только к действующей физической командной единице.")
    plan = row.get("plan") or {}
    h = integrity.describe(state, u["id"], at)
    require(h.get("health") is not None and h["health"] > EPS, "Соединение небоеспособно.")
    fleet = u["kind"] == "fleet"
    if not fleet and not transit:
        require(not active_blockades(state, row["origin"], u["side"], at), "Вражеская блокада закрывает выход.")
    require(plan.get("route"), "Нет допустимого места сбора и подтверждённого маршрута.")
    hours = _route(state, plan["route"], u["side"], row["origin"], at, fleet, transit)
    carrier = None
    if fleet:
        require(u.get("mobile") is True and u.get("canDisengage") is True, "Флот не может двигаться или разорвать контакт.")
        loading = 0
    else:
        carrier = state.get("features", {}).get("assets", {}).get(plan.get("transport"))
        require(carrier is not None and carrier.get("kind") == "transport" and carrier.get("side") == u["side"], "Нет подходящего реального транспорта.")
        require(not carrier.get("lost") and carrier.get("surviving", True) is True and carrier.get("mobile") is True,
                "Нет транспорта, способного выполнить рейс.")
        require(carrier.get("planet") == row["origin"] or transit and carrier.get("combatTransit") == row["id"], "Транспорт не прибыл к погрузке.")
        capacity = number(carrier.get("capacity"), "Вместимость транспорта", minimum=EPS)
        load = number(u.get("transportLoad"), "Погрузочный объём соединения", minimum=EPS)
        require(_carrier_load(state, carrier["id"], row["id"]) + load <= capacity + EPS, "Нет свободной вместимости транспорта.")
        require(not carrier.get("task") or carrier.get("task") == "combat:" + row["id"], "Транспорт занят другой задачей.")
        require(not physical_in_use(state, [carrier["id"]]), "Те же физические средства заняты поддержкой боя.")
        loading = number(plan.get("loadingHours", carrier.get("loadingHours")), "Время реальной погрузки", maximum=8760)
        row["load"] = load
    return hours, loading, carrier


def _release_carrier(state, row):
    if not row.get("departedAt"):
        carrier = state.get("features", {}).get("assets", {}).get(row.get("carrier"))
        if carrier and carrier.get("task") == "combat:" + row["id"]:
            carrier["task"] = None
    row["reserved"] = False


def _in_contact(state, uid, at):
    for b in state["combat"]["battles"].values():
        if b.get("status") == "active" and any(p["unit"] == uid for p in b["participants"]):
            _, targets, incomplete = _assessment(state, b, at)
            if not incomplete and len([t for t in targets.values() if t]) == 2:
                return True
    return False


def _depart(state, row, at, hours, carrier):
    u = unit(state, row["unit"])
    h = integrity.describe(state, u["id"], at)
    contact = _in_contact(state, u["id"], at)
    if contact and not row["penaltyApplied"]:
        damage = integrity.damage(state, u["id"], h["maxHealth"] * (.1 if u["kind"] == "fleet" else .02), at)
        row.update(penaltyApplied=True, penalty=damage, penaltyAt=stamp(at))
        _event(state, "retreat_damage", at, u["side"], unit=u["id"], ref=row["id"], damage=damage)
    if integrity.describe(state, u["id"], at)["health"] <= EPS:
        _release_carrier(state, row)
        row.update(status="destroyed", blockedReason="Соединение утратило боеспособность при выходе.")
        u.update(status="destroyed", available=False)
        return
    route = row["plan"]["route"]
    row.update(status="transit", departedAt=stamp(at), arrivalAt=stamp(at + timedelta(hours=hours)),
               travelHours=hours, destination=route[-1], blockedReason=None)
    u.update(planet=None, status="transit", origin=row["origin"], objective=route[-1], action="retreat",
             route=deepcopy(route), departedAt=row["departedAt"], readyAt=row["arrivalAt"], at=stamp(at))
    u.pop("inBattle", None)
    for b in state["combat"]["blockades"].values():
        if b["unit"] == u["id"] and b.get("active"):
            b.update(active=False, endedAt=stamp(at), endedBy=row["id"])
    if carrier:
        carrier.update(planet=None, combatTransit=row["id"], task="combat:" + row["id"])
    _event(state, "departed", at, u["side"], unit=u["id"], ref=row["id"], planet=row["origin"])


def _arrive(state, row, at):
    u = unit(state, row["unit"])
    try:
        _, _, carrier = _retreat_requirements(state, row, at, transit=True)
    except ValueError as exc:
        row.update(status="interrupted", blockedReason=str(exc))
        u["status"] = "transit"
        return True
    p = world(state, row["destination"])
    stage = row["plan"].get("destinationStage")
    if stage is None:
        stage = 0 if u["kind"] == "fleet" else next((i for i, obj in enumerate(p["stages"]) if i > 0 and obj["owner"] in (u["side"], "neutral")), None)
    if type(stage) is not int or not 0 <= stage < len(p["stages"]):
        row.update(status="interrupted", blockedReason="Нет допустимого наземного места сбора.")
        return True
    row.update(status="arrived", arrivedAt=stamp(at), reserved=False, blockedReason=None)
    u.update(planet=row["destination"], stage=stage, domain="space" if u["kind"] == "fleet" else "ground",
             status="arrived", objective=None, available=True, at=stamp(at), action="hold", task="Прибыл после отхода")
    for key in ("readyAt", "departedAt", "transport", "inBattle", "activeAction"):
        u.pop(key, None)
    if carrier:
        carrier.update(planet=row["destination"], task=None)
        carrier.pop("combatTransit", None)
    _event(state, "arrived", at, u["side"], unit=u["id"], ref=row["id"], planet=row["destination"])
    return True


def _attempt(state, row, at):
    u = unit(state, row["unit"])
    info = integrity.describe(state, u["id"], at)
    if info.get("health") is not None and info["health"] <= EPS:
        if row["status"] != "destroyed":
            _release_carrier(state, row)
            row.update(status="destroyed", blockedReason="Небоеспособен до успешного выхода.")
            u.update(status="destroyed", available=False)
            return True
        return False
    if row["status"] == "transit":
        return _arrive(state, row, at) if moment(row["arrivalAt"]) <= at else False
    if row["status"] not in ("ordered", "blocked", "loading"):
        return False
    try:
        hours, loading, carrier = _retreat_requirements(state, row, at)
    except ValueError as exc:
        previous = (row["status"], row.get("blockedReason"))
        row.update(status="blocked", blockedReason=str(exc))
        u["action"] = "retreat"
        return previous != (row["status"], row["blockedReason"])
    if carrier and not row.get("reserved"):
        row.update(carrier=carrier["id"], reserved=True)
        carrier["task"] = "combat:" + row["id"]
    if not row.get("loadingStartedAt"):
        row.update(loadingStartedAt=stamp(at), loadingUntil=stamp(at + timedelta(hours=loading)))
    if at < moment(row["loadingUntil"]):
        was = row["status"]
        row.update(status="loading", blockedReason=None)
        return was != "loading"
    _depart(state, row, at, hours, carrier)
    return True


def _check_events(state, at):
    changed_any = False
    for row in state["combat"]["retreats"].values():
        u = unit(state, row["unit"])
        if row["status"] in RETREAT_ACTIVE and u.get("status") in ("closed", "split"):
            family = state["formations"]["families"][state["formations"]["units"][u["id"]]["family"]]
            successors = family["children"] if family["split"] else [family["id"]]
            for uid in successors:
                if uid != row["unit"] and row.get("plan") and uid not in state["combat"]["retreatPlans"]:
                    state["combat"]["retreatPlans"][uid] = deepcopy(row["plan"])
            _release_carrier(state, row)
            row.update(status="superseded", supersededAt=stamp(at), successors=successors)
            changed_any = True
    for uid, u in list(state.get("council", {}).get("units", {}).items()):
        if u.get("status") in ("closed", "split", "unplaced", "destroyed"):
            continue
        if uid == "rep_army4" and u.get("aggregate"):
            # The two original battalions are the operational command units.
            continue
        try:
            info = integrity.describe(state, uid, at)
        except ValueError:
            continue
        if info.get("health") is None:
            continue
        if info["health"] <= EPS:
            if u.get("status") != "destroyed":
                u.update(status="destroyed", available=False)
                u.pop("inBattle", None)
                changed_any = True
        elif u["kind"] == "army" and (info["health"] <= .5 * info["maxHealth"] + EPS or info.get("retreatLocked")):
            completed = _completed_retreat(state, uid)
            if u.get("planet") and not _active_retreat(state, uid) and not (info.get("retreatLocked") and completed):
                _new_retreat(state, uid, at, True)
                changed_any = True
    # A fleet's departure can release a blocked army at this same instant.
    for _ in range(3):
        pass_changed = False
        rows = list(state["combat"]["retreats"].values())
        rows.sort(key=lambda r: (unit(state, r["unit"])["kind"] != "fleet", r["at"], r["id"]))
        for row in rows:
            if row["status"] in RETREAT_ACTIVE and _attempt(state, row, at):
                pass_changed = True
        changed_any |= pass_changed
        if not pass_changed:
            break
    return changed_any


def _physical_deadlines(state, cursor):
    dates = []
    for row in state["combat"]["retreats"].values():
        key = "arrivalAt" if row["status"] == "transit" else "loadingUntil" if row["status"] == "loading" else None
        if key and row.get(key) and moment(row[key]) > cursor:
            dates.append(moment(row[key]))
    for row in state.get("formations", {}).get("reservations", {}).values():
        if row.get("expiresAt") and moment(row["expiresAt"]) > cursor and row.get("status") in ("active", "finishing"):
            dates.append(moment(row["expiresAt"]))
    for row in state.get("features", {}).get("tasks", []):
        if row.get("expiresAt") and moment(row["expiresAt"]) > cursor:
            dates.append(moment(row["expiresAt"]))
    return dates


def settle(state, at=None):
    at = moment(at)
    data = ensure(state)
    if data["cursor"] is None:
        data["cursor"] = stamp(at)
    cursor = moment(data["cursor"])
    if at < cursor:
        return state
    if _check_events(state, cursor):
        data["rates"] = None
    while cursor < at:
        rates = data["rates"] or _snapshot_rates(state, cursor)
        dates = _physical_deadlines(state, cursor)
        rate_end = _rate_deadline(state, rates, cursor)
        if rate_end and rate_end > cursor:
            dates.append(rate_end)
        event_at = min(dates) if dates else None
        end = min(at, event_at) if event_at else at
        _advance(state, rates, cursor, end)
        cursor = end
        data["cursor"] = stamp(cursor)
        physical_change = _check_events(state, cursor)
        if physical_change or event_at and end == event_at:
            data["rates"] = None
        if end == at:
            break
    if _check_events(state, at):
        data["rates"] = None
    if data["rates"] is None:
        _snapshot_rates(state, at)
    data["physicalSignature"] = _signature(state, at)
    return state


def next_deadline(state, at=None):
    data = state.get("combat")
    if not data or not data.get("cursor"):
        return None
    cursor = moment(data["cursor"])
    rates = data.get("rates") or _snapshot_rates(state, cursor)
    dates = _physical_deadlines(state, cursor)
    deadline = _rate_deadline(state, rates, cursor)
    if deadline and deadline > cursor:
        dates.append(deadline)
    return min(dates) if dates else None


def _conditions(raw):
    raw = raw or {}
    require(isinstance(raw, dict) and set(raw) <= CONDITIONS and all(type(v) is bool for v in raw.values()),
            "Условия профиля должны быть подтверждёнными логическими признаками.")
    return deepcopy(raw)


def _validate_parts(state, battle, raw, at):
    require(isinstance(raw, list), "Перечислите реальные соединения.")
    result, components, ids = [], set(), set()
    for row in raw:
        require(isinstance(row, dict), "Неверная карточка участника.")
        uid = row.get("unit")
        u = unit(state, uid)
        require(uid not in ids, "Одна часть участвует в контакте только один раз.")
        ids.add(uid)
        require(u["kind"] == ("fleet" if battle["domain"] == "space" else "army"), "Тип соединения не подходит пространству боя.")
        require(_present(state, battle, uid), "Соединение должно реально находиться у выбранного объекта и быть готовым и снабжаемым.")
        require(not u.get("aggregate"), "Общий родитель не является дополнительным участником; выберите реальные батальоны.")
        f = state["formations"]["units"].get(uid, {})
        family = state["formations"]["families"].get(f.get("family"), {})
        require(not f.get("closed") and not (family.get("split") and family.get("id") == uid), "Разделённый родитель или закрытая часть не участвуют повторно.")
        require(row.get("task") in ("attack", "defend"), "Назначьте наступательную или оборонительную задачу.")
        info = integrity.describe(state, uid, at)
        require(not (info.get("retreatLocked") and row["task"] == "attack"), "Действующий отход блокирует новое наступление.")
        require(info.get("health") is None or info["health"] > EPS, "Небоеспособное соединение не может участвовать.")
        physical = _physical_ids(state, uid)
        require(not components.intersection(physical), "Одни физические подразделения нельзя посчитать дважды.")
        components.update(physical)
        for other in state["combat"]["battles"].values():
            if other["id"] == battle["id"] or other.get("status") != "active":
                continue
            require(not any(p["unit"] == uid or physical.intersection(_physical_ids(state, p["unit"])) for p in other["participants"]),
                    "Соединение уже выделено другому одновременному бою.")
        linked = _linked(state, battle["ref"]) if battle.get("ref") else {}
        aliases = {battle["id"], battle.get("ref"), *linked.get("actions", [])}
        require(not u.get("inBattle") or u["inBattle"] in aliases, "Соединение уже участвует в другом боевом эпизоде.")
        result.append({"unit": uid, "side": u["side"], "task": row["task"], "conditions": _conditions(row.get("conditions"))})
    return result


def _validate_supports(state, battle, raw, at):
    require(isinstance(raw, list), "Перечислите средства поддержки.")
    require(not raw or battle["domain"] == "ground", "Десантная поддержка назначается одному наземному бою.")
    result, used = [], set()
    for row in raw:
        require(isinstance(row, dict), "Неверная поддержка.")
        u = unit(state, row.get("unit"))
        require(u["id"] not in used, "Флот нельзя выделить дважды.")
        used.add(u["id"])
        info = integrity.describe(state, u["id"], at)
        require(u["kind"] == "fleet" and info.get("profile") == "landing_fleet", "Нужен существующий десантный флот.")
        fraction = number(row.get("fraction"), "Доля поддержки", maximum=.2, minimum=EPS)
        physical = sorted(_physical_ids(state, u["id"]))
        require(physical, "Реальные ID кораблей поддержки ещё не подтверждены.")
        if "physicalIds" in row:
            require(isinstance(row["physicalIds"], list) and set(row["physicalIds"]) == set(physical),
                    "Поддержка использует реальные ID своего флота без новых копий кораблей.")
        require(not physical_in_use(state, physical, battle["id"]), "Эти корабли уже поддерживают другой бой.")
        purchased = {pid for order in state.get("commerce", {}).get("orders", [])
                     if order.get("category") == "support" and order.get("status") not in ("lost", "withdrawn", "completed", "cancelled")
                     for part in order.get("components", []) for pid in part.get("physicalIds", [])}
        require(not purchased.intersection(physical), "Те же корабли уже учтены как купленная поддержка.")
        support = {"unit": u["id"], "side": u["side"], "fraction": fraction, "physicalIds": physical,
                   "conditions": _conditions(row.get("conditions"))}
        require(_support_available(state, battle, support, at), "Нет фактического орбитального доступа, взаимодействия или флот занят космическим боем.")
        result.append(support)
    return result


def _garrison_allocations(state, battle, raw):
    require(isinstance(raw, list) and len(raw) <= 1, "Один планетарный пакет распределяется по объектам.")
    desired = []
    for row in raw:
        require(isinstance(row, dict) and row.get("planet") == battle["planet"], "Гарнизон должен защищать собственный объект.")
        require(battle["domain"] == "ground", "Наземный пакет нельзя автоматически включить в космический бой.")
        g = state["combat"]["garrisons"][row["planet"]]
        require(g["controlled"] and g["complete"], "Нужны подтверждённые силы собственного гарнизона; смена владельца их не создаёт.")
        share = number(row.get("fraction"), "Доля гарнизона", maximum=1, minimum=EPS)
        maximum = g["maxHealth"] * share
        old = g["allocations"].get(battle["id"])
        available = g["freeMaxHealth"] + (old["maxHealth"] if old else 0)
        require(maximum <= available + EPS, "Единый гарнизон уже распределён: сумма долей не может превышать 100%.")
        desired.append({"planet": row["planet"], "fraction": share})
    return desired


def _release_allocations(state, battle):
    for row in battle.get("garrisons", []):
        g = state["combat"]["garrisons"][row["planet"]]
        old = g["allocations"].pop(battle["id"], None)
        if old:
            g["freeHealth"] += old["health"]
            g["freeMaxHealth"] += old["maxHealth"]
    _sync_garrisons(state)


def _assign_allocations(state, battle):
    for row in battle["garrisons"]:
        g = state["combat"]["garrisons"][row["planet"]]
        maximum = g["maxHealth"] * row["fraction"]
        health = g["freeHealth"] * maximum / g["freeMaxHealth"]
        g["freeHealth"] = max(0., g["freeHealth"] - health)
        g["freeMaxHealth"] = max(0., g["freeMaxHealth"] - maximum)
        g["allocations"][battle["id"]] = {"stage": battle["stage"], "maxHealth": maximum, "health": health}
    _sync_garrisons(state)


def _replace_allocations(state, old, new):
    """Keep injured slices intact when only a task or participant changes."""
    wanted = {r["planet"]: r for r in new["garrisons"]}
    for row in old["garrisons"]:
        if row["planet"] not in wanted:
            _release_allocations(state, {"id": old["id"], "garrisons": [row]})
    for row in new["garrisons"]:
        g = state["combat"]["garrisons"][row["planet"]]
        current = g["allocations"].get(new["id"])
        if current is None:
            _assign_allocations(state, {"id": new["id"], "stage": new["stage"], "garrisons": [row]})
            continue
        desired = g["maxHealth"] * row["fraction"]
        delta = desired - current["maxHealth"]
        if delta > EPS:
            moved_h = g["freeHealth"] * delta / g["freeMaxHealth"]
            current["health"] += moved_h
            g["freeHealth"] -= moved_h
            g["freeMaxHealth"] -= delta
        elif delta < -EPS:
            moved_h = current["health"] * (-delta) / current["maxHealth"]
            current["health"] -= moved_h
            g["freeHealth"] += moved_h
            g["freeMaxHealth"] -= delta
        current["maxHealth"] = desired
    _sync_garrisons(state)


def _linked(state, ref):
    for rows in (state.get("operations", []), state.get("council", {}).get("actions", []),
                 state.get("frontline", {}).get("threats", [])):
        for row in rows:
            if row.get("id") == ref:
                return row
    raise ValueError("Связанный боевой эпизод не найден.")


def _configure_battle(state, action, at, existing=None):
    p = world(state, action.get("planet", existing["planet"] if existing else None))
    stage = action.get("stage", existing["stage"] if existing else None)
    domain = action.get("domain", existing["domain"] if existing else None)
    require(type(stage) is int and 0 <= stage < len(p["stages"]), "Выберите реальный объект планеты.")
    require(domain in ("ground", "space") and (stage == 0) == (domain == "space"), "Проверьте пространство и реальный объект боя.")
    mode = action.get("mode", existing["mode"] if existing else None)
    require(mode in ("auto", "manual"), "Ведущий явно задаёт автоматический или ручной режим.")
    if existing:
        require(existing["status"] == "active" and existing["mode"] == mode, "Режим разрешённого эпизода неизменен: завершите его и создайте следующий.")
        require((p["id"], stage, domain) == (existing["planet"], existing["stage"], existing["domain"]), "Смена объекта требует нового фактического боя.")
    battle = deepcopy(existing) if existing else {"id": token_hex(8), "planet": p["id"], "stage": stage, "domain": domain,
        "mode": mode, "status": "active", "startedAt": stamp(at), "resolvedUntil": stamp(at),
        "phaseEnd": stamp(at + PHASE), "garrisons": [], "participants": [], "supports": [], "ref": action.get("ref")}
    battle["reason"] = text(action.get("reason"))
    battle["description"] = action.get("description", existing.get("description", "Боевой контакт") if existing else "Боевой контакт")
    require(isinstance(battle["description"], str) and len(battle["description"]) <= 1500, "Проверьте опубликованное описание.")
    battle["participants"] = _validate_parts(state, battle, action.get("participants", battle["participants"]), at)
    battle["garrisons"] = _garrison_allocations(state, battle, action.get("garrisons", battle["garrisons"]))
    battle["supports"] = _validate_supports(state, battle, action.get("supports", battle["supports"]), at)
    _validate_installations(state,battle,action,at)
    battle["landingCorridor"]=action.get("landingCorridor",battle.get("landingCorridor"))
    if domain=="ground":
        import military
        for participant in battle["participants"]:
            if participant["task"]=="attack" and participant["conditions"].get("firstLanding"):
                military.require_landing(state,p["id"],participant["side"],battle.get("landingCorridor"),at)
    sides = {p["side"] for p in battle["participants"]} | {state["combat"]["garrisons"][g["planet"]]["side"] for g in battle["garrisons"]}
    sides.update(state["installations"]["objects"][i]["side"] for i in battle.get("installations",[]) if state["installations"]["objects"][i].get("type")!="shield")
    require(len(sides) == 2, "Нужны две фактически противостоящие стороны с доступными целями.")
    require(all(s["side"] in sides for s in battle["supports"]), "Поддержка должна принадлежать участвующей стороне.")
    linked = _linked(state, battle["ref"]) if battle.get("ref") else None
    if linked:
        require(linked.get("planet") == p["id"] and linked.get("status") not in ("done", "resolved", "completed", "cancelled"), "Связанный эпизод завершён или находится в другой точке.")
        require(linked.get("stage") is None or linked.get("stage") == stage, "Связанный эпизод относится к другому фактическому объекту.")
        require(not linked.get("combatId") or linked["combatId"] == battle["id"], "Эпизод уже разрешается другим боем.")
    if existing:
        _replace_allocations(state, existing, battle)
        for part in existing["participants"]:
            u = unit(state, part["unit"])
            if u.get("inBattle") == existing["id"]:
                u.pop("inBattle", None)
                u["status"] = "ready"
    else:
        _assign_allocations(state, battle)
    state["combat"]["battles"][battle["id"]] = battle
    for part in battle["participants"]:
        unit(state, part["unit"]).update(inBattle=battle["id"], status="battle", action=part["task"], task=battle["description"])
    if linked:
        linked["combatId"] = battle["id"]
    _event(state, "battle_configured", at, ref=battle["id"], planet=battle["planet"], reason=battle["reason"])
    return battle


def _plan(state, action, uid, at, staff):
    previous = state["combat"]["retreatPlans"].get(uid, {})
    route = action.get("route", previous.get("route"))
    require(isinstance(route, list) and len(route) >= 2 and all(isinstance(p, str) for p in route)
            and len(route) == len(set(route)), "Укажите конкретный маршрут и место сбора.")
    for pid in route:
        world(state, pid)
    u = unit(state, uid)
    require(route[0] == u.get("planet"), "Маршрут начинается в фактической позиции соединения.")
    plan = {"route": deepcopy(route), "transport": action.get("transport", previous.get("transport")), "at": stamp(at)}
    if "loadingHours" in action:
        require(staff, "Фактическое время погрузки подтверждает ведущий.")
        plan["loadingHours"] = number(action["loadingHours"], "Время погрузки", maximum=8760)
    elif "loadingHours" in previous:
        plan["loadingHours"] = previous["loadingHours"]
    if "destinationStage" in action:
        stage = action["destinationStage"]
        require(type(stage) is int and 0 <= stage < len(world(state, route[-1])["stages"]), "Проверьте объект сбора.")
        plan["destinationStage"] = stage
    state["combat"]["retreatPlans"][uid] = plan
    active = _active_retreat(state, uid)
    if active:
        require(active["status"] not in ("transit", "interrupted"), "Маршрут выполняющегося перелёта изменяется отдельным фактическим событием.")
        if active.get("plan") != plan:
            _release_carrier(state, active)
            active.update(plan=deepcopy(plan))
            active.pop("loadingStartedAt", None)
            active.pop("loadingUntil", None)
    return plan


def _manual(state, action, at):
    battle = state["combat"]["battles"].get(action.get("id"))
    require(battle and battle["status"] == "active" and battle["mode"] == "manual", "Ручной результат требует заранее выбранного ручного режима; поверх автоматического урона он не добавляется.")
    start, end = moment(action.get("fromAt")), moment(action.get("toAt"))
    require(start == moment(battle["resolvedUntil"]) and start < end <= at, "Интервал уже разрешён, перекрывается с прежним результатом или ещё не завершён.")
    reason = text(action.get("reason"))
    raw = action.get("losses", [])
    require(isinstance(raw, list), "Перечислите фактические потери.")
    members = {p["unit"] for p in battle["participants"]}
    seen, losses = set(), []
    for row in raw:
        require(isinstance(row, dict) and row.get("unit") in members and row["unit"] not in seen, "Результат относится к уникальным реальным участникам этого боя.")
        seen.add(row["unit"])
        damage = number(row.get("damage"), "Реальная потеря прочности")
        info = integrity.describe(state, row["unit"], at)
        require(info.get("health") is not None and damage <= info["health"] + EPS, "Потери не могут превышать сохранившуюся прочность.")
        losses.append({"unit": row["unit"], "side": unit(state, row["unit"])["side"], "damage": damage})
    results = action.get("results", [])
    require(isinstance(results, list), "Проверьте согласованные результаты состава и прочности.")
    corrected = deepcopy(state) if results else None
    for result in results:
        require(isinstance(result, dict) and result.get("unit") in members and result["unit"] not in seen,
                "Одно соединение получает один согласованный результат, без дополнительного пула потерь.")
        require(set(result) <= {"unit", "power", "maxPower", "roster", "health", "healthComponents"}
                and ("health" in result or "healthComponents" in result), "Укажите согласованные реальные P/H и исходные компоненты.")
        seen.add(result["unit"])
        before = integrity.describe(corrected, result["unit"], at)
        formations.apply(corrected, {**deepcopy(result), "type": "formation_configure", "reason": reason}, "owner", "combat-result", {}, at)
        after = integrity.describe(corrected, result["unit"], at)
        losses.append({"unit": result["unit"], "side": unit(state, result["unit"])["side"],
                       "damage": before["health"] - after["health"], "coordinatedResult": deepcopy(result)})
    gd_raw = number(action.get("garrisonDamage", 0), "Распределённый урон гарнизону до локального щита")
    gd_shield = _shield_fraction(state,battle,_garrison_target_key(battle),at) if gd_raw else 0
    gd = gd_raw*(1-gd_shield)
    installation_losses=action.get("installationLosses",[])
    require(isinstance(installation_losses,list),"Проверьте отдельные потери сооружений.")
    seen_installations=set()
    for row in installation_losses:
        require(isinstance(row,dict) and row.get("id") in battle.get("installations",[]) and row["id"] not in seen_installations,
                "Укажите один результат для каждого реального сооружения этого боя.")
        seen_installations.add(row["id"])
        obj=state["installations"]["objects"][row["id"]]
        gross=number(row.get("damage"),"Урон сооружению")
        require(gross<=obj["health"]+EPS,"Урон превышает сохранившуюся прочность сооружения.")
        shield=_shield_fraction(state,battle,"installation:"+row["id"],at)
        losses.append({"installation":row["id"],"side":obj["side"],"damage":gross*(1-shield),"shieldAbsorbed":gross*shield})
    if gd:
        require(battle["garrisons"], "Гарнизон не выделен этому контакту.")
        allocation = state["combat"]["garrisons"][battle["planet"]]["allocations"][battle["id"]]
        require(gd <= allocation["health"] + EPS, "Потери превышают выделенную прочность гарнизона.")
    if corrected is not None:
        state["formations"] = corrected["formations"]
        state["council"] = corrected["council"]
    for loss in losses:
        if "coordinatedResult" not in loss:
            if loss.get("installation"):_damage_target(state,loss,loss["damage"],at)
            else:integrity.damage(state, loss["unit"], loss["damage"], at)
    if gd:
        g = state["combat"]["garrisons"][battle["planet"]]
        _damage_target(state, {"planet": battle["planet"], "battle": battle["id"]}, gd, at)
        losses.append({"planet": battle["planet"], "side": g["side"], "damage": gd,
                       "beforeShield":gd_raw,"shieldAbsorbed":gd_raw*gd_shield})
    state["combat"]["ledger"].append({"id": token_hex(8), "battle": battle["id"], "mode": "manual",
        "fromAt": stamp(start), "toAt": stamp(end), "appliedAt": stamp(at), "reason": reason,
        "losses": losses, "damage": sum(x["damage"] for x in losses)})
    battle["resolvedUntil"] = stamp(end)
    if "description" in action:
        battle["description"] = text(action["description"], "Опубликованный итог")


def _garrison_result(state, action, at):
    p = world(state, action.get("planet"))
    g = state["combat"]["garrisons"][p["id"]]
    require(not g["allocations"], "Сначала завершите выделенные гарнизонные контакты; боевые потери задаются результатом боя.")
    side = action.get("side", g["side"])
    require(side in SIDES and side == p["owner"], "Развёртывание относится к фактическому владельцу.")
    health = number(action.get("health"), "Прочность гарнизона", maximum=g["maxHealth"])
    reason = text(action.get("reason"))
    deploying = g["side"] != side or g.get("health") is None or health > g["health"] + EPS
    physical = action.get("deployedAssets", [])
    require(isinstance(physical, list) and len(physical) == len(set(physical)), "Проверьте реальные ID развёрнутых сил.")
    if deploying and health > EPS:
        require(physical, "Новый или восстановленный гарнизон требует реально выделенных сил, а не свежей шкалы 100.")
        for ident in physical:
            asset = planet_features.available_asset(state, ident, side, p["id"])
            require(asset.get("kind") in ("garrison", "infantry", "light", "heavy") and not asset.get("combatGarrison"), "Эта физическая единица не может быть повторно выделена гарнизону.")
    if g["side"] != side:
        g["remnants"].append({"side": g["side"], "health": g["health"], "at": stamp(at), "reason": reason,
                              "deployedAssets": deepcopy(g.get("deployedAssets", []))})
    g.update(side=side, health=health, freeHealth=health, freeMaxHealth=g["maxHealth"], complete=True,
             updatedAt=stamp(at), reason=reason, deployedAssets=physical or g.get("deployedAssets", []))
    for ident in physical:
        state["features"]["assets"][ident]["combatGarrison"] = p["id"]
    _event(state, "garrison_result", at, side, planet=p["id"], health=health, reason=reason)


def apply(state, action, role, actor=None, rights=None, at=None):
    at = moment(at)
    data = ensure(state)
    kind = action.get("type")
    require(kind in {"combat_create", "combat_configure", "combat_close", "combat_manual", "combat_position",
                     "combat_blockade", "combat_retreat", "combat_retreat_plan", "combat_resume", "combat_garrison",
                     "combat_transit"}, "Неизвестная команда боя.")
    staff = role in STAFF
    if kind in ("combat_retreat", "combat_resume"):
        _own_commander(state, action.get("unit"), role, actor, rights)
    else:
        require(staff, "Фактическую боевую обстановку и ручные результаты подтверждает ведущий.")
    reason = text(action.get("reason"))
    settle(state, at)
    if kind in ("combat_create", "combat_configure"):
        previous = data["battles"].get(action.get("id")) if kind == "combat_configure" else None
        require(kind != "combat_configure" or previous, "Бой не найден.")
        _configure_battle(state, action, at, previous)
    elif kind == "combat_close":
        battle = data["battles"].get(action.get("id"))
        require(battle and battle["status"] == "active", "Действующий бой не найден.")
        battle.update(status="closed", closedAt=stamp(at), closeReason=reason)
        _release_allocations(state, battle)
        for part in battle["participants"]:
            u = unit(state, part["unit"])
            if u.get("inBattle") == battle["id"]:
                u.pop("inBattle", None)
                if u.get("status") == "battle":
                    u["status"] = "ready"
    elif kind == "combat_manual":
        _manual(state, action, at)
    elif kind == "combat_garrison":
        _garrison_result(state, action, at)
    elif kind == "combat_position":
        u = unit(state, action.get("unit"))
        require(not u.get("inBattle") and not u.get("engineeringLock") and not u.get("militaryTask") and u.get("status") not in ("transit", "closed", "split", "destroyed"), "Нельзя переписать положение занятого или небоеспособного соединения.")
        flags = ("available", "supplied", "mobile", "canDisengage")
        values = {key: action[key] for key in flags if key in action}
        require(all(type(v) is bool for v in values.values()), "Готовность, снабжение, подвижность и разрыв контакта подтверждаются явно.")
        if "transportLoad" in action:
            values["transportLoad"] = number(action["transportLoad"], "Погрузочный объём", minimum=EPS)
        if "planet" in action:
            p = world(state, action["planet"])
            stage, domain = action.get("stage"), action.get("domain")
            require(type(stage) is int and 0 <= stage < len(p["stages"]) and domain in ("ground", "space") and (stage == 0) == (domain == "space"), "Подтвердите реальный объект и пространство.")
            require(domain == ("space" if u["kind"] == "fleet" else "ground"), "Положение не подходит типу соединения.")
            require(u.get("planet") in (None, p["id"]), "Межпланетная переброска требует реального маршрута и времени.")
            values.update(planet=p["id"], stage=stage, domain=domain, status="ready")
        else:
            require("stage" not in action and "domain" not in action and values, "Для изменения объекта укажите систему, либо выберите изменение готовности.")
        if {"planet", "available", "supplied"} & values.keys():
            values["readinessOverride"] = True
        u.update(at=stamp(at), **values)
    elif kind == "combat_blockade":
        u = unit(state, action.get("unit"))
        active = action.get("active")
        require(type(active) is bool and type(action.get("canBlock")) is bool, "Подтвердите действие и способность блокады.")
        pid = action.get("planet")
        world(state, pid)
        require(u["kind"] == "fleet", "Блокаду поддерживает реальный флот.")
        old = data["blockades"].get(u["id"])
        if active:
            require(not old or not old.get("active"), "У этого флота уже зарегистрирована блокада. Сначала подтвердите её снятие.")
            require(_blockade_position(u, pid) and action["canBlock"] is True,
                    "Блокирующий флот должен реально присутствовать на орбите и иметь возможность перекрыть выход.")
            require((integrity.describe(state, u["id"], at).get("health") or 0) > EPS, "Небоеспособный флот не поддерживает блокаду.")
        else:
            require(old and old.get("active") and old.get("planet") == pid, "Для этого флота у выбранного мира нет зарегистрированной блокады.")
        data["blockades"][u["id"]] = {"unit": u["id"], "planet": pid, "side": u["side"], "active": active,
            "canBlock": action["canBlock"], "startedAt": old["startedAt"] if old and old.get("active") else stamp(at),
            "endedAt": None if active else stamp(at), "reason": reason}
        _event(state, "blockade", at, u["side"], unit=u["id"], planet=pid, active=active, reason=reason)
    elif kind in ("combat_retreat", "combat_retreat_plan"):
        uid = action.get("unit")
        u = unit(state, uid)
        require(u.get("planet") and u.get("status") not in ("split", "closed", "destroyed", "unplaced"), "Отход требует реально присутствующего боеспособного соединения.")
        require(not u.get("aggregate"), "Отход задаётся реальной командной единице, не сводному родителю.")
        if "route" in action or kind == "combat_retreat_plan":
            _plan(state, action, uid, at, staff)
        if kind == "combat_retreat":
            _new_retreat(state, uid, at, reason=reason)
    elif kind == "combat_resume":
        uid = action.get("unit")
        u = unit(state, uid)
        info = integrity.describe(state, uid, at)
        last = _completed_retreat(state, uid)
        require(last and not _active_retreat(state, uid) and info["health"] > .5 * info["maxHealth"] and not u.get("inBattle")
                and u.get("available") is True and u.get("supplied") is True,
                "Нужны фактический выход, прибытие и восстановление боеспособности.")
        require(action.get("task") in ("hold", "prepare", "support", "supply", "recover"), "Назначьте новую допустимую задачу после отхода.")
        integrity.set_retreat(state, uid, False)
        last.setdefault("resumedUnits", []).append(uid)
        if last["unit"] == uid:
            last["resumedAt"] = stamp(at)
        u.pop("retreatOrder", None)
        u.update(status="ready", action=action["task"], task=reason)
    elif kind == "combat_transit":
        row = data["retreats"].get(action.get("id"))
        require(row and row["status"] == "interrupted", "Нет прерванного перелёта.")
        require(action.get("result") == "resume", "Подтвердите возобновление реально прерванного маршрута.")
        hours = number(action.get("remainingHours"), "Остаток реального пути", maximum=8760, minimum=EPS)
        _retreat_requirements(state, row, at, transit=True)
        row.update(status="transit", arrivalAt=stamp(at + timedelta(hours=hours)), resumedAt=stamp(at), resumeReason=reason)
        unit(state, row["unit"])["readyAt"] = row["arrivalAt"]
    changed(state, at)
    settle(state, at)


def _unit_view(state, uid, at):
    u, info = unit(state, uid), integrity.describe(state, uid, at)
    active = _active_retreat(state, uid)
    last = next((r for r in reversed(list(state["combat"]["retreats"].values())) if r["unit"] == uid), None)
    status = active["status"] if active else ("destroyed" if info.get("health") == 0 else u.get("status"))
    return {"id": uid, "name": u.get("name", uid), "side": u["side"], "kind": u["kind"],
        "planet": u.get("planet"), "stage": u.get("stage"), "domain": u.get("domain"), "task": u.get("task"),
        "profile": info.get("profile"), "health": info.get("health"), "maxHealth": info.get("maxHealth"),
        "power": sum(c["power"] for c in info.get("components", [])) if info.get("complete") else None,
        "contribution": _contribution(info), "complete": info.get("complete"), "retreatLocked": info.get("retreatLocked"),
        "status": status, "statusLabel": LABELS.get(status, status), "blockedReason": active.get("blockedReason") if active else None,
        "retreat": deepcopy(active or last), "available": u.get("available"), "supplied": u.get("supplied"),
        "transportLoad": u.get("transportLoad"), "mobile": u.get("mobile"), "canDisengage": u.get("canDisengage")}


def _garrison_view(state, pid, at):
    g = state["combat"]["garrisons"][pid]
    power = garrison_power(state, pid, at)
    return {**deepcopy(g), "power": power,
            "contribution": power * g["health"] / g["maxHealth"] if power is not None and g["health"] is not None and g["controlled"] else None,
            "participatingArmies": [p["unit"] for b in state["combat"]["battles"].values() if b["planet"] == pid and b["domain"] == "ground" and b["status"] == "active"
                                    for p in b["participants"] if p["side"] == g["side"] and _present(state, b, p["unit"])]}


def observation_snapshot(state, planet, at=None):
    at = moment(at)
    ensure(state)
    g = _garrison_view(state, planet, at)
    return {"observedAt": stamp(at), "garrison": {k: g[k] for k in ("planet", "side", "power", "health", "maxHealth", "controlled")},
            "installations":[{k:deepcopy(obj[k]) for k in ("id","kind","type","side","planet","stage","sector","power","health","maxHealth","inBaseG","operational","suppressed","protectedObject") if k in obj}
                for obj in state.get("installations",{}).get("objects",{}).values() if obj.get("planet")==planet],
            "units": [{k: row[k] for k in ("id", "side", "kind", "profile", "power", "health", "maxHealth", "planet", "stage", "domain")}
                      for uid, u in state.get("council", {}).get("units", {}).items() if u.get("planet") == planet and u.get("status") not in ("closed", "split", "unplaced")
                      for row in [_unit_view(state, uid, at)]]}


def project(state, role, actor=None, rights=None, at=None):
    at = moment(at)
    data = ensure(state)
    p = access.principal(role, actor, rights)
    staff, side = p["admin"], p["side"]
    commander = p["republicCommander"] or p["cisCommander"]
    out = {"staff": staff, "canManage": staff, "canRetreat": staff or commander, "side": side,
           "units": [], "garrisons": [], "battles": [], "retreats": [], "events": []}
    for uid, u in state.get("council", {}).get("units", {}).items():
        if staff or side and u.get("side") == side:
            try:
                row = _unit_view(state, uid, at)
                if staff and u.get("kind") == "fleet":
                    row["canEstablishBlockade"] = bool(_blockade_position(u, u.get("planet")) and (row.get("health") or 0) > EPS
                                                      and not data["blockades"].get(uid, {}).get("active"))
                row["canRetreat"] = bool(access.can_command_unit(state,uid,role,actor,rights) and u.get("planet")
                    and not u.get("aggregate") and row.get("health") is not None and row["health"] > EPS
                    and u.get("status") not in ("closed", "split", "destroyed", "unplaced"))
                out["units"].append(row)
            except ValueError:
                continue
    for pid, g in data["garrisons"].items():
        if staff or side and world(state, pid).get("owner") == side and g["side"] == side:
            row = _garrison_view(state, pid, at)
            if not staff:
                row.pop("remnants", None)
                row.pop("reason", None)
            out["garrisons"].append(row)
    for battle in data["battles"].values():
        if staff:
            out["battles"].append(deepcopy(battle))
        elif side and (any(x["side"] == side for x in battle["participants"]) or any(data["garrisons"][x["planet"]]["side"] == side for x in battle["garrisons"])
                       or any(state.get("installations",{}).get("objects",{}).get(i,{}).get("side")==side for i in battle.get("installations",[]))):
            row = {k: deepcopy(battle.get(k)) for k in ("id", "planet", "stage", "domain", "mode", "status", "description", "startedAt", "closedAt", "resolvedUntil", "sector")}
            row["participants"] = [deepcopy(x) for x in battle["participants"] if x["side"] == side]
            row["supports"] = [deepcopy(x) for x in battle["supports"] if x["side"] == side]
            row["installations"] = [i for i in battle.get("installations",[]) if state.get("installations",{}).get("objects",{}).get(i,{}).get("side")==side]
            row["ownLosses"] = [{"at": l["toAt"], "mode": l["mode"], **deepcopy(loss)} for l in data["ledger"] if l["battle"] == battle["id"] for loss in l["losses"] if loss["side"] == side]
            out["battles"].append(row)
    out["retreats"] = [deepcopy(x) for x in data["retreats"].values() if staff or side and x["side"] == side]
    out["events"] = [deepcopy(x) for x in data["events"] if staff or side and x.get("side") == side]
    if staff:
        out.update(ledger=deepcopy(data["ledger"]), blockades=list(deepcopy(data["blockades"]).values()),
                   retreatPlans=deepcopy(data["retreatPlans"]), cursor=data["cursor"], rates=deepcopy(data["rates"]))
    return out
