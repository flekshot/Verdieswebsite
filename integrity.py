"""LEAD-028/029 durability of actual formation components.

P remains formation accounting. H is never inferred from P, purchases or a new
rules version. Summary H/Hmax is for display; combat uses the component list.
Only a deliberately fresh scenario receives the published initial health scale.
"""
from copy import deepcopy
from decimal import Decimal

import cadence
import formations


PROFILES = {
    "rep_army4": "infantry", "rep_battalion_a": "infantry", "rep_battalion_b": "infantry",
    "rep_army5": "assault", "rep_fleet5": "landing_fleet", "cis_army1": "armor",
    "cis_army2": "artillery", "cis_fleet1": "heavy_fleet", "cis_fleet2": "defense_fleet",
}
ARMY_PROFILES = {"reserve_infantry","infantry", "armor", "artillery", "assault"}
FLEET_PROFILES = {"heavy_fleet", "landing_fleet", "defense_fleet"}
UNKNOWN = "Прочность прежней кампании не подтверждена; требуется проверка фактических потерь."


def _n(value, label="Прочность"):
    return formations.amount(value, label)


def _out(value):
    return formations.numeric(value) if value is not None else None


def _sum(rows, key):
    if not rows or any(row.get(key) is None for row in rows):
        return None
    return sum((_n(row[key]) for row in rows), Decimal(0))


def _summary(unit):
    unit["health"] = _out(_sum(unit.get("healthComponents", []), "health"))
    unit["maxHealth"] = _out(_sum(unit.get("healthComponents", []), "maxHealth"))


def ensure(state, fresh=False):
    """Add schema while retaining every known loss and every unknown legacy H."""
    data = formations.ensure(state)
    physical = state.get("council", {}).get("units", {})
    for uid, unit in data["units"].items():
        family = data["families"][unit["family"]]
        old = physical.get(uid, {})
        unit.setdefault("profile", old.get("profile", PROFILES.get(uid, PROFILES.get(family["id"]))))
        unit.setdefault("retreatLocked", bool(old.get("retreatLocked")))
        if uid == "rep_army4":
            # The fourth army is permanently an aggregate of its two battalions.
            unit.setdefault("healthComponents", [])
            continue
        if "healthComponents" not in unit:
            health = unit.get("health", old.get("health"))
            maximum = unit.get("maxHealth", old.get("maxHealth"))
            if fresh and uid in PROFILES and health is None and maximum is None:
                health = maximum = 50 if uid in formations.BATTALIONS else 100
            unit["healthComponents"] = [{"id": uid + ":integrity", "power": unit.get("basePower"),
                "health": health, "maxHealth": maximum,
                "physicalIds": [row["id"] for row in unit.get("roster", [])]}]
        _summary(unit)
    data["integritySchema"] = 1
    return data


def _get(state, uid):
    ensure(state)
    return formations._get(state, uid)


def _aggregate(unit, family):
    return unit["id"] == family["id"] and (family["split"] or family["id"] == "rep_army4")


def _sources(data, unit):
    """Physical roster IDs and unique active package IDs, never reservations twice."""
    sources = {row["id"]: _n(row["power"], "Мощность") for row in unit.get("roster", [])}
    for row in data["reservations"].values():
        if row["recipient"] == unit["id"] and row["status"] in formations.LIVE:
            sources[row["id"]] = _n(row["powerDelta"], "Мощность")
    return sources


def _snapshot(sources):
    return {key: _out(value) for key, value in sources.items()}


def _resolved(data, unit, family):
    """Resolve component P from its actual physical sources, retaining its H."""
    rows = deepcopy(unit.get("healthComponents", []))
    actual = formations._power(data, unit, family)
    sources = _sources(data, unit)
    if len(rows) == 1:
        rows[0]["power"] = _out(actual)
        rows[0]["physicalIds"] = list(sources)
        return rows, True, sources
    assigned = [key for row in rows for key in row.get("physicalIds", []) if key in sources]
    mapped = len(assigned) == len(set(assigned)) and set(assigned) == set(sources)
    if mapped:
        for row in rows:
            row["power"] = _out(sum((sources.get(key, Decimal(0)) for key in row.get("physicalIds", [])), Decimal(0)))
    elif unit.get("integrityPowerSnapshot") != _snapshot(sources):
        # A new addition to an unevenly damaged formation needs an actual
        # component assignment. Assigning it to a healthy component would invent S.
        return rows, False, sources
    return rows, mapped, sources


def describe(state, unit_id, at=None):
    if at is not None:
        formations.expire(state, formations.at_time(at))
    data, unit, family = _get(state, unit_id)
    if _aggregate(unit, family):
        parts = [describe(state, uid, at) for uid in formations._members(family)]
        components = [deepcopy(row) for part in parts for row in part["components"]]
        known = all(part["complete"] for part in parts)
        locked = bool(unit.get("retreatLocked") or any(part["retreatLocked"] for part in parts))
        review = next((part.get("review") for part in parts if part.get("review")), None)
    else:
        rows, mapped, sources = _resolved(data, unit, family)
        components = [{key: deepcopy(row.get(key)) for key in ("id", "power", "health", "maxHealth")} for row in rows]
        for component in components:
            component["available"] = component["power"] is None or _n(component["power"], "Мощность") > 0
        known = bool(unit.get("rosterVerified"))
        actual = formations._power(data, unit, family)
        known = known and actual is not None and _sum(components, "power") == actual
        if len(rows) > 1 and not mapped:
            known = known and unit.get("integrityPowerSnapshot") == _snapshot(sources)
        locked = bool(unit.get("retreatLocked"))
        review = None if known else "Требуются фактический состав и распределение P по компонентам; новые значения не выдумываются."
    health, maximum = _sum(components, "health"), _sum(components, "maxHealth")
    valid_health = health is not None and maximum is not None and all(
        row.get("maxHealth") is not None and _n(row["maxHealth"]) > 0 and row.get("health") is not None
        and _n(row["health"]) <= _n(row["maxHealth"]) for row in components)
    complete = bool(known and valid_health and family.get("maxPower") is not None
                    and unit.get("profile") in ARMY_PROFILES | FLEET_PROFILES)
    if not valid_health:
        review = UNKNOWN
    elif family.get("maxPower") is None:
        review = "Pmax ещё не подтверждён по игровому составу."
    elif unit.get("profile") not in ARMY_PROFILES | FLEET_PROFILES:
        review = "Профиль существующего соединения ещё не подтверждён."
    return {"health": _out(health), "maxHealth": _out(maximum), "profile": unit.get("profile"),
            "components": components, "complete": complete, "retreatLocked": locked,
            "review": review if not complete else None}


def _pool(rows, value):
    """Allocate one loss pool by Hmax, redistributing only capped remainders."""
    wanted = _n(value, "Потеря прочности")
    values = [_n(row["health"]) for row in rows]
    maxima = [_n(row["maxHealth"], "Hmax") for row in rows]
    left = min(wanted, sum(values, Decimal(0)))
    initial = left
    while left > 0:
        active = [index for index, value in enumerate(values) if value > 0 and maxima[index] > 0]
        if not active:
            break
        total = sum((maxima[index] for index in active), Decimal(0))
        allocated = Decimal(0)
        for index in active[:-1]:
            share = left * maxima[index] / total
            taken = min(values[index], share)
            values[index] -= taken
            allocated += taken
        last = active[-1]
        share = left * maxima[last] / total
        # Preserve the last Decimal remainder when no earlier target capped.
        if all(values[index] > 0 for index in active[:-1]):
            share = left - allocated
        taken = min(values[last], share)
        values[last] -= taken
        allocated += taken
        if allocated == 0:
            break
        left -= allocated
    for row, value in zip(rows, values):
        row["health"] = _out(value)
    return initial - left


def damage(state, unit_id, amount, at=None):
    _, unit, family = _get(state, unit_id)
    formations.require(not _aggregate(unit, family), "Потери относятся к действующей части, а не к сводной карточке родителя.")
    info = describe(state, unit_id, at)
    rows = unit["healthComponents"]
    formations.require(_sum(rows, "health") is not None and _sum(rows, "maxHealth") is not None,
                       "Сначала подтвердите фактическую прочность и Hmax; прежние потери неизвестны.")
    available = {row["id"] for row in info["components"] if row["available"]}
    actual = _pool([row for row in rows if row["id"] in available], amount)
    _summary(unit)
    return _out(actual)


def set_retreat(state, unit_id, locked=True):
    _, unit, _ = _get(state, unit_id)
    formations.require(type(locked) is bool, "Укажите состояние фактического приказа отхода.")
    unit["retreatLocked"] = locked
    return locked


def _in_battle(state, unit_id):
    physical = state.get("council", {}).get("units", {}).get(unit_id, {})
    return bool(physical.get("inBattle") or physical.get("status") in ("battle", "combat"))


def configure(state, unit_id, action, at=None):
    """Validate administrator input; known loss cannot be healed by configuration."""
    import reserve as reserve_army
    reserve_army.guard_configure(state,unit_id,action)
    data, unit, family = _get(state, unit_id)
    profile = action.get("profile", unit.get("profile"))
    if "profile" in action:
        allowed = FLEET_PROFILES if family["kind"] == "fleet" else ARMY_PROFILES
        formations.require(profile in allowed, "Профиль не соответствует типу существующего соединения.")
        related = formations._members(family) if unit_id == family["id"] else [unit_id]
        formations.require(profile == unit.get("profile") or not any(_in_battle(state, uid) for uid in related),
                           "Нельзя менять профиль соединения во время боя.")
    fields = {"health", "maxHealth", "healthComponents"}.intersection(action)
    formations.require(not fields or unit_id != "rep_army4", "Прочность 4-й армии складывается из двух реальных батальонов.")
    if unit_id == "rep_army4":
        unit["profile"] = profile
        if "profile" in action:
            for uid in formations.BATTALIONS:
                data["units"][uid]["profile"] = profile
        return
    rows = deepcopy(unit["healthComponents"])
    previous_health, previous_max = _sum(rows, "health"), _sum(rows, "maxHealth")
    maximum = _n(action["maxHealth"], "Hmax") if "maxHealth" in action else previous_max
    if maximum is not None:
        formations.require(maximum > 0, "Hmax должен быть положительным и соответствовать реальному масштабу.")
    formations.require(previous_max is None or maximum == previous_max, "Исходный Hmax фиксирован: менять максимум после потерь нельзя.")
    sources = _sources(data, unit)
    actual = formations._power(data, unit, family)
    if "healthComponents" in action:
        supplied = action["healthComponents"]
        formations.require(isinstance(supplied, list) and 0 < len(supplied) <= 2000, "Нужны реальные компоненты прочности.")
        replacement = []
        prior_components = {row["id"]: row for row in rows}
        known_ids = set(sources) | {uid for row in rows for uid in row.get("physicalIds", [])}
        for raw in supplied:
            formations.require(isinstance(raw, dict) and isinstance(raw.get("id"), str) and 0 < len(raw["id"]) <= 300,
                               "Компоненту прочности нужен устойчивый ID.")
            health, limit, power = _n(raw.get("health")), _n(raw.get("maxHealth"), "Hmax"), _n(raw.get("power"), "Мощность")
            formations.require(limit > 0 and health <= limit, "Прочность компонента должна находиться от 0 до исходного Hmax.")
            previous_ids = prior_components.get(raw["id"], {}).get("physicalIds")
            ids = raw.get("physicalIds", previous_ids if previous_ids is not None else
                          [raw["id"]] if raw["id"] in sources else list(sources) if len(supplied) == 1 else [])
            formations.require(isinstance(ids, list) and all(isinstance(uid, str) and uid in known_ids for uid in ids)
                               and len(ids) == len(set(ids)), "Свяжите компонент с реальными ID состава или действующего пакета.")
            replacement.append({"id": raw["id"], "power": _out(power), "health": _out(health), "maxHealth": _out(limit), "physicalIds": list(ids)})
        formations.require(len({row["id"] for row in replacement}) == len(replacement), "ID компонентов прочности не повторяются.")
        linked = [uid for row in replacement for uid in row["physicalIds"]]
        formations.require(len(linked) == len(set(linked)), "Одна физическая единица не принадлежит двум компонентам прочности.")
        if set(linked).intersection(sources) == set(sources):
            formations.require(all(_n(row["power"]) == sum((sources.get(uid, Decimal(0)) for uid in row["physicalIds"]), Decimal(0))
                                   for row in replacement), "Мощность компонента должна совпадать с его реальным связанным составом.")
        new_health, new_max = _sum(replacement, "health"), _sum(replacement, "maxHealth")
        formations.require(actual is not None and _sum(replacement, "power") == actual,
                           "Сумма P компонентов должна совпадать с фактическим составом, включая усиления ровно один раз.")
        formations.require(maximum is None or new_max == maximum, "Сумма исходных долей Hmax должна сохраняться.")
        formations.require("health" not in action or new_health == _n(action["health"]), "Сводная прочность должна равняться сумме компонентов.")
        formations.require(previous_health is None or new_health <= previous_health, "Восстановление прочности требует завершённого ремонта/реабилитации реальных уцелевших целей.")
        if previous_health is not None and previous_max is not None:
            if len(rows) == 1:
                formations.require(all(_n(row["health"]) * previous_max <= previous_health * _n(row["maxHealth"]) for row in replacement),
                                   "Новый компонент не может лечить известные потери переписыванием прочности.")
            else:
                prior = {row["id"]: row for row in rows}
                formations.require(set(prior) == {row["id"] for row in replacement}, "Сохраняйте компоненты прочности; реальные перемещения оформляются разделением/объединением.")
                prior_owners = {uid: row["id"] for row in rows for uid in row.get("physicalIds", [])}
                formations.require(all(uid not in prior_owners or prior_owners[uid] == row["id"]
                                       for row in replacement for uid in row["physicalIds"]),
                                   "Физический состав переносится со своей прочностью: нельзя менять компоненты местами через конфигурацию.")
                formations.require(all(_n(row["maxHealth"]) == _n(prior[row["id"]]["maxHealth"])
                                       and _n(row["health"]) <= _n(prior[row["id"]]["health"]) for row in replacement),
                                   "Нельзя восстановить компонент или уменьшить его Hmax через конфигурацию.")
        rows = replacement
        unit["integrityPowerSnapshot"] = _snapshot(sources)
    else:
        if previous_max is None and maximum is not None:
            formations.require(len(rows) == 1, "Подтвердите исходные Hmax каждого сохранившегося компонента отдельно.")
            rows[0]["maxHealth"] = _out(maximum)
        if "health" in action:
            health = _n(action["health"])
            formations.require(maximum is not None and health <= maximum, "Укажите положительный исходный Hmax и прочность не выше него.")
            formations.require(previous_health is None or health <= previous_health,
                               "Восстановление прочности требует завершённого ремонта/реабилитации реальных уцелевших целей.")
            if previous_health is None:
                formations.require(len(rows) == 1, "Подтвердите неизвестную прочность каждого фактического компонента отдельно.")
                rows[0]["health"] = _out(health)
            else:
                _pool(rows, previous_health - health)
        if len(rows) == 1:
            rows[0].update(power=_out(actual), physicalIds=list(sources))
            unit["integrityPowerSnapshot"] = _snapshot(sources)
    unit.update(healthComponents=rows, profile=profile)
    _summary(unit)


def plan_split(state, family_id, allocations, children):
    """Move actual component fractions with their physical roster allocations."""
    data, _, family = _get(state, family_id)
    result = {uid: {"healthComponents": [], "retreatLocked": False, "profile": None} for uid in children}
    for member in formations._members(family):
        unit = data["units"][member]
        rows, mapped, sources = _resolved(data, unit, family)
        formations.require(mapped, "Для разделения нужно фактическое распределение P/H/Hmax по физическим компонентам.")
        total = sum(sources.values(), Decimal(0))
        for index, child in enumerate(children):
            allocated = set(allocations[index])
            member_power = sum((value for uid, value in sources.items() if uid in allocated), Decimal(0))
            if member_power > 0:
                result[child]["retreatLocked"] |= bool(unit.get("retreatLocked"))
                result[child]["profile"] = unit.get("profile")
            for component in rows:
                ids = [uid for uid in component.get("physicalIds", []) if uid in allocated]
                selected = sum((sources.get(uid, Decimal(0)) for uid in ids), Decimal(0))
                power = _n(component["power"]) if component.get("power") is not None else Decimal(0)
                ratio = selected / power if power > 0 else member_power / total if total > 0 else Decimal(0)
                if ratio == 0:
                    continue
                moved = deepcopy(component)
                moved.update(id=component["id"] if ratio == 1 else component["id"] + ":" + child,
                             power=_out(selected), physicalIds=ids)
                for key in ("health", "maxHealth"):
                    moved[key] = _out(_n(component[key]) * ratio) if component.get(key) is not None else None
                result[child]["healthComponents"].append(moved)
    contributions = []
    for child in children:
        rows = result[child]["healthComponents"]
        formations.require(rows, "Каждая часть должна сохранить реальный учёт прочности.")
        if any(row.get("health") is None or row.get("maxHealth") is None for row in rows):
            contributions.append(None)
        else:
            contributions.append(sum((_n(row["power"]) * _n(row["health"]) / _n(row["maxHealth"]) for row in rows), Decimal(0)))
    if all(value is not None for value in contributions):
        formations.require(abs(contributions[0] - contributions[1]) <= Decimal("0.000000001"),
                           "Равные части требуют реальной перегруппировки P и боевого вклада; усреднять повреждения нельзя.")
    return result


def apply_split(state, planned):
    data = ensure(state)
    for uid, value in planned.items():
        unit = data["units"][uid]
        unit.update(deepcopy(value))
        unit["integrityPowerSnapshot"] = _snapshot(_sources(data, unit))
        _summary(unit)


def merge(state, family_id):
    """Preserve all original component ratios, before temporary children close."""
    data, root, family = _get(state, family_id)
    children = list(family["children"])
    formations.require(all(_sum(data["units"][uid]["healthComponents"], "health") != 0 for uid in children),
                       "Небоеспособная часть с нулевой прочностью не снимает запрет усиления фиктивным объединением.")
    if family_id == "rep_army4":
        return
    components = []
    for uid in children:
        unit = data["units"][uid]
        rows, _, _ = _resolved(data, unit, family)
        components.extend(rows)
    formations.require(len({row["id"] for row in components}) == len(components), "Компонент прочности не может присутствовать в обеих частях.")
    root["healthComponents"] = components
    root["retreatLocked"] = bool(root.get("retreatLocked") or any(data["units"][uid].get("retreatLocked") for uid in children))
    root["integrityPowerSnapshot"] = _snapshot({key: value for uid in children for key, value in _sources(data, data["units"][uid]).items()})
    _summary(root)


def recover(state, unit_id, action, at=None):
    """Credit a bounded, completed real repair once; it is not a generic heal."""
    import reserve as reserve_army
    reserve_army.guard_repair(state,unit_id)
    data, unit, family = _get(state, unit_id)
    formations.require(not family["split"], "Сначала фактически объедините разделённое соединение; восстановление прочности запрещено.")
    formations.require(not _aggregate(unit, family), "Восстанавливайте реальную батальонную карточку, не сводку армии.")
    service_id, asset_id = action.get("service"), action.get("asset")
    delta = _n(action.get("health"), "Восстанавливаемая прочность")
    formations.require(delta > 0, "Нужно положительное подтверждённое восстановление прочности.")
    previous = next((row for row in data.setdefault("healthRecoveries", []) if row["service"] == service_id), None)
    if previous:
        formations.require(previous["unit"] == unit_id and previous["asset"] == asset_id and _n(previous["health"]) == delta,
                           "Эта услуга уже восстанавливала другую фактическую долю прочности.")
        return 0
    physical = state.get("council", {}).get("units", {}).get(unit_id, {})
    formations.require(not _in_battle(state, unit_id) and physical.get("planet") and physical.get("supplied")
                       and physical.get("status") not in ("transit", "destroyed", "closed", "unplaced"),
                       "Восстановление требует фактического доступного места, снабжения и отсутствия боя/переброски.")
    assets = [state.get(section, {}).get("assets", {}).get(asset_id) for section in ("commerce", "features")]
    asset = next((row for row in assets if row), None)
    formations.require(asset and asset.get("side") == family["side"] and asset.get("recipient") == unit_id
                       and asset.get("alive", asset.get("surviving", False)) and not asset.get("lost") and not asset.get("inBattle"),
                       "Нужна реальная уцелевшая ремонтопригодная цель этого соединения.")
    location = asset.get("location", asset.get("planet"))
    formations.require(location == physical.get("planet"), "Восстанавливаемая цель должна фактически находиться с получателем.")
    order = next((row for row in state.get("commerce", {}).get("orders", []) if row.get("id") == service_id
                  and row.get("asset") == asset_id and row.get("category") == "repair"
                  and row.get("status") == "completed" and row.get("completedAt")), None)
    task = next((row for row in state.get("features", {}).get("tasks", []) if row.get("id") == service_id
                 and row.get("asset") == asset_id and row.get("effect") in ("hospital", "repair")
                 and row.get("status") == "done" and row.get("finishedAt")), None)
    completed = order.get("completedAt") if order else task.get("finishedAt") if task else None
    formations.require(completed and formations.at_time(completed) <= formations.at_time(at),
                       "Нужна фактически завершённая услуга ремонта/реабилитации указанной уцелевшей цели.")
    recoverable = _n(asset.get("recoverableHealth"), "Подтверждённая восстановимая прочность")
    formations.require(delta <= recoverable, "Запрошенная прочность превышает подтверждённую восстановимую долю этой цели.")
    rows = unit["healthComponents"]
    component_id = asset.get("healthComponent")
    matches = [row for row in rows if row["id"] == component_id or asset_id in row.get("physicalIds", [])]
    if len(rows) == 1 and component_id is None:
        matches = rows
    formations.require(len(matches) == 1, "Укажите фактический компонент прочности восстанавливаемой цели.")
    component = matches[0]
    formations.require(component.get("health") is not None and component.get("maxHealth") is not None
                       and 0 < _n(component["health"]) and _n(component["health"]) + delta <= _n(component["maxHealth"]),
                       "Ремонт возвращает только утраченную прочность уцелевшего компонента; уничтоженный требует законной замены.")
    component["health"] = _out(_n(component["health"]) + delta)
    for row in assets:
        if row:
            row["recoverableHealth"] = _out(recoverable - delta)
    data["healthRecoveries"].append({"service": service_id, "asset": asset_id, "unit": unit_id,
                                   "health": _out(delta), "at": cadence.stamp(formations.at_time(at))})
    _summary(unit)
    return _out(delta)
