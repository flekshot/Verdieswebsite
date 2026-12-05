"""Physical formation families, shared enhancement capacity and exact split/merge.

Cycle calibration is intentionally absent from individual power. Both current
power and Pmax require actual approved records. Paid reservations and delivered
components share one ID, so delivery cannot count an enhancement twice.
"""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from secrets import token_hex

import cadence
import access


BATTALIONS = ("rep_battalion_a", "rep_battalion_b")
ROOTS = {
    "rep_army4": ("4-я секториальная армия", "republic", "army"),
    "rep_army5": ("5-я секториальная армия", "republic", "army"),
    "rep_fleet5": ("5-й флот", "republic", "fleet"),
    "cis_army1": ("Армия дроидов №1", "cis", "army"),
    "cis_army2": ("Армия дроидов №2", "cis", "army"),
    "cis_fleet1": ("Флот КНС №1", "cis", "fleet"),
    "cis_fleet2": ("Флот КНС №2", "cis", "fleet"),
}
PENDING = {"reserved", "waiting"}
LIVE = {"active", "finishing"}
BUSY = {"transit", "battle", "combat", "destroyed", "closed", "unplaced"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def at_time(at=None):
    return cadence.instant(at or datetime.now(timezone.utc))


def amount(value, label="Мощность"):
    require(not isinstance(value, bool) and isinstance(value, (int, float, Decimal)), label + ": требуется проверяемое число.")
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(label + ": неверное число.") from None
    require(result.is_finite() and 0 <= result <= 1000000000, label + ": число должно быть неотрицательным и конечным.")
    return result


def numeric(value):
    return int(value) if value == value.to_integral_value() else float(value)


def _physical(uid, name, side, kind):
    return {"id": uid, "name": name, "side": side, "kind": kind, "planet": None, "objective": None,
            "task": "", "at": None, "available": False, "supplied": False, "status": "unplaced",
            "action": None, "lastSlot": None}


def ensure(state):
    data = state.setdefault("formations", {"schema": 1, "families": {}, "units": {}, "reservations": {}, "requests": [], "log": []})
    physical = state.setdefault("council", {}).setdefault("units", {})
    for uid, (name, side, kind) in ROOTS.items():
        family = data["families"].setdefault(uid, {"id": uid, "name": name, "side": side, "kind": kind,
            "maxPower": None, "split": False, "children": list(BATTALIONS) if uid == "rep_army4" else [], "generation": 0})
        data["units"].setdefault(uid, {"id": uid, "family": uid, "basePower": None, "roster": [], "rosterVerified": False, "closed": False})
        physical.setdefault(uid, _physical(uid, name, side, kind))
        if uid == "rep_army4":
            physical[uid]["aggregate"] = True
            for index, bid in enumerate(BATTALIONS):
                data["units"].setdefault(bid, {"id": bid, "family": uid, "basePower": None, "roster": [], "rosterVerified": False, "closed": False})
                physical.setdefault(bid, _physical(bid, "Батальон " + ("А" if index == 0 else "Б") + " · 4-я армия", side, "army"))
                physical[bid]["parentId"] = uid
        if uid == "rep_army5":
            physical[uid]["sortieArmy"] = True
    origins = data.setdefault("componentOrigins", {})
    for unit in data["units"].values():
        family = unit.get("family")
        for component in [*unit.get("roster", []), *unit.get("healthComponents", [])]:
            if not isinstance(component, dict):
                continue
            for ident in [component.get("id"), *component.get("physicalIds", [])]:
                if isinstance(ident, str) and ident and family:
                    origins.setdefault(ident, family)
    for row in data["reservations"].values():
        former = next((data["units"].get(t.get("from"), {}).get("family") for t in row.get("transfers", [])
                       if data["units"].get(t.get("from"), {}).get("family")), None)
        row.setdefault("originFamily", former or row.get("family"))
        for ident in [row.get("id"), *row.get("physicalIds", [])]:
            if isinstance(ident, str) and ident and row.get("originFamily"):
                origins.setdefault(ident, row["originFamily"])
    for request in data.get("requests", []):
        if request.get("status") == "pending" and request.get("authority") != "service" and access.is_autonomous_unit(state, request.get("unit", request.get("family"))):
            request.setdefault("needsAuthorityReview", True)
            request.setdefault("authorityReviewReason", "LEAD-030: прежний ручной приказ автономной семье перепроверяет система/A.")
    return data


def register_recipient(state, ident, side, kind="group", name=None):
    """Register an already existing separate group, without creating any forces."""
    data = ensure(state)
    require(isinstance(ident, str) and ident and side in ("republic", "cis"), "Проверьте существующего получателя.")
    require(kind in ("group", "army", "fleet"), "Неизвестный тип получателя.")
    if ident not in data["units"]:
        require(any(row.get("id") == ident and row.get("side") == side for row in state.get("strategy", {}).get("groups", [])),
                "Получатель должен быть реально существующей отдельной группой.")
        data["families"][ident] = {"id": ident, "name": name or ident, "side": side, "kind": kind,
            "maxPower": None, "split": False, "children": [], "generation": 0}
        data["units"][ident] = {"id": ident, "family": ident, "basePower": None, "roster": [], "rosterVerified": False, "closed": False}
    return recipient_info(state, ident)


def _get(state, ident):
    data = ensure(state)
    require(isinstance(ident, str) and ident in data["units"], "Получатель усиления не найден.")
    unit = data["units"][ident]
    require(not unit.get("closed"), "Эта временная часть уже объединена; используйте действующее соединение.")
    return data, unit, data["families"][unit["family"]]


def _members(family):
    return family["children"] if family["split"] or family["id"] == "rep_army4" else [family["id"]]


def _base(data, family):
    values = [data["units"][ident].get("basePower") for ident in _members(family)]
    return None if any(value is None for value in values) else sum((amount(value) for value in values), Decimal(0))


def _family_power(data, family):
    base = _base(data, family)
    if base is None:
        return None
    return base + sum((amount(row["powerDelta"]) for row in data["reservations"].values()
                       if row["family"] == family["id"] and row["status"] in LIVE), Decimal(0))


def _power(data, unit, family):
    if unit["id"] == family["id"]:
        return _family_power(data, family)
    base = unit.get("basePower")
    if base is None:
        return None
    return amount(base) + sum((amount(row["powerDelta"]) for row in data["reservations"].values()
                              if row["recipient"] == unit["id"] and row["status"] in LIVE), Decimal(0))


def _pool(unit, family):
    if family["id"] == "rep_army4":
        return unit["id"] if unit["id"] in BATTALIONS else None
    return family["id"]


def _slot_counts(data, pool, omit=None):
    rows = [row for row in data["reservations"].values() if row.get("slotPool") == pool and row["id"] != omit and row["status"] != "released"]
    return (sum(row["slots"] for row in rows if row["status"] not in PENDING),
            sum(row["slots"] for row in rows if row["status"] in PENDING))


def recipient_info(state, ident):
    data, unit, family = _get(state, ident)
    pool = _pool(unit, family)
    used, reserved = _slot_counts(data, pool) if pool else (0, 0)
    power = _power(data, unit, family)
    physical = state.get("council", {}).get("units", {}).get(ident, {})
    return {"id": ident, "side": family["side"], "kind": "battalion" if ident in BATTALIONS else family["kind"], "family": family["id"],
            "battalions": list(BATTALIONS) if family["id"] == "rep_army4" else [],
            "slotPool": pool, "currentPower": numeric(power) if power is not None else None,
            "maxPower": family["maxPower"], "split": family["split"],
            "slotsCapacity": 2 if pool else 0, "slotsUsed": used, "slotsReserved": reserved,
            **{key: deepcopy(physical.get(key)) for key in ("planet", "objective", "status", "available", "supplied")}}


def _peak(data, family, at, extra=None, omit=None):
    base = _base(data, family)
    require(base is not None, "Фактическая мощность соединения ещё не подтверждена.")
    intervals = []
    for row in [*data["reservations"].values(), *([extra] if extra else [])]:
        if row.get("family") != family["id"] or row["id"] == omit or row["status"] not in LIVE | PENDING:
            continue
        start = at_time(row.get("arrivedAt") or row.get("startsAt") or at)
        end = at_time(row["expiresAt"]) if row.get("expiresAt") and row["status"] != "finishing" else None
        intervals.append((max(at, start), end, amount(row["powerDelta"])))
    points = {at, *(start for start, _, _ in intervals), *(end for _, end, _ in intervals if end and end >= at)}
    return max(base + sum((power for start, end, power in intervals if start <= point and (end is None or point < end)), Decimal(0)) for point in points)


def guard(state, recipient, powerDelta, slots=1, reservationId=None, at=None):
    import reserve as reserve_army
    reserve_army.guard_enhancement(state,recipient,powerDelta,slots)
    data, unit, family = _get(state, recipient)
    power = amount(powerDelta, "Прирост мощности")
    require(type(slots) is int and 0 <= slots <= 2, "Нужно от нуля до двух прежних слотов получателя.")
    require(not family["split"] or (power == 0 and slots == 0), "Соединение разделено: усиление родителя и обеих частей запрещено до объединения.")
    if power == 0 and slots == 0:
        return recipient_info(state, recipient)
    require(family["maxPower"] is not None, "Pmax ещё не задан по утверждённым характеристикам; увеличение мощности недоступно.")
    pool = _pool(unit, family)
    require(pool is not None or slots == 0, "У 4-й армии нет дополнительных армейских слотов: распределите пакет по двум батальонам.")
    used, reserved = _slot_counts(data, pool, reservationId) if pool else (0, 0)
    require(used + reserved + slots <= 2, f"Недостаточно слотов: занято и зарезервировано {used + reserved}, требуется ещё {slots}, максимум 2.")
    candidate = {"id": "__candidate__", "family": family["id"], "powerDelta": numeric(power), "status": "reserved"}
    peak = _peak(data, family, at_time(at), candidate, reservationId)
    maximum = amount(family["maxPower"], "Pmax")
    require(peak <= maximum, f"Превышение общего Pmax: прогноз {numeric(peak)}, максимум {numeric(maximum)}, превышение {numeric(peak - maximum)}.")
    return recipient_info(state, recipient)


def reserve(state, recipient, powerDelta, slots, reservationId, at=None, *, startsAt=None, expiresAt=None, physicalIds=None):
    data = ensure(state)
    require(isinstance(reservationId, str) and 0 < len(reservationId) <= 200, "Укажите уникальный ID резерва.")
    old = data["reservations"].get(reservationId)
    if old:
        require(old["recipient"] == recipient and amount(old["powerDelta"]) == amount(powerDelta) and old["slots"] == slots,
                "ID резерва уже связан с другим составом.")
        return deepcopy(old)
    guard(state, recipient, powerDelta, slots, at=at)
    _, unit, family = _get(state, recipient)
    physicalIds = list(physicalIds or [])
    require(all(isinstance(value, str) and value for value in physicalIds) and len(physicalIds) == len(set(physicalIds)), "Физические единицы в составе не должны повторяться.")
    start = cadence.stamp(startsAt) if startsAt else None
    end = cadence.stamp(expiresAt) if expiresAt else None
    require(not start or not end or at_time(start) < at_time(end), "Срок усиления должен заканчиваться после начала.")
    row = {"id": reservationId, "recipient": recipient, "family": family["id"], "powerDelta": numeric(amount(powerDelta)),
           "slots": slots, "slotPool": _pool(unit, family), "status": "reserved", "reservedAt": cadence.stamp(at_time(at)),
           "startsAt": start, "arrivedAt": None, "expiresAt": end, "physicalIds": physicalIds, "originFamily": family["id"]}
    data["reservations"][reservationId] = row
    for ident in [reservationId, *physicalIds]:
        data["componentOrigins"].setdefault(ident, family["id"])
    return deepcopy(row)


def arrive(state, reservationId, at=None):
    data = ensure(state)
    row = data["reservations"].get(reservationId)
    require(row is not None, "Оплаченный резерв мощности не найден.")
    if row["status"] in LIVE:
        return True
    require(row["status"] in PENDING, "Этот резерв уже выведен или завершён.")
    family = data["families"][row["family"]]
    if family["split"] and (row["powerDelta"] or row["slots"]):
        row["status"] = "waiting"
        row["blockedReason"] = "Ожидает фактического объединения получателя; состав не зачислен."
        return False
    guard(state, row["recipient"], row["powerDelta"], row["slots"], reservationId, at)
    when = at_time(at)
    if row.get("startsAt"):
        require(when >= at_time(row["startsAt"]), "Подтверждённое время прибытия ещё не наступило.")
    require(not row.get("expiresAt") or when < at_time(row["expiresAt"]), "Исходный срок усиления уже истёк; его нельзя начать заново.")
    row.update(status="active", arrivedAt=cadence.stamp(when))
    row.pop("blockedReason", None)
    return True


def release(state, reservationId, at=None):
    row = ensure(state)["reservations"].get(reservationId)
    require(row is not None, "Резерв мощности не найден.")
    if row["status"] != "released":
        row.update(status="released", releasedAt=cadence.stamp(at_time(at)))
    return deepcopy(row)


def loss(state, reservationId, powerLoss, physicalIds=None, at=None):
    row = ensure(state)["reservations"].get(reservationId)
    require(row is not None and row["status"] != "released", "Действующий состав пакета не найден.")
    delta = amount(powerLoss, "Потеря мощности пакета")
    require(0 < delta <= amount(row["powerDelta"]), "Нельзя потерять больше сохранившейся мощности пакета.")
    removed = list(physicalIds or [])
    require(len(removed) == len(set(removed)) and all(ident in row.get("physicalIds", []) for ident in removed), "Укажите только реальные единицы этого пакета.")
    row.setdefault("originalPowerDelta", row["powerDelta"])
    row["powerDelta"] = numeric(amount(row["powerDelta"]) - delta)
    row.setdefault("losses", []).append({"at": cadence.stamp(at_time(at)), "power": numeric(delta), "physicalIds": removed})
    row["physicalIds"] = [ident for ident in row.get("physicalIds", []) if ident not in removed]
    if row["powerDelta"] == 0:
        release(state, reservationId, at)
    return deepcopy(row)


def assign_physical(state, reservationId, ids):
    data = ensure(state)
    row = data["reservations"].get(reservationId)
    require(row is not None and row["status"] in PENDING, "Состав задаётся до фактического зачисления пакета.")
    require(isinstance(ids, list) and all(isinstance(ident, str) and ident for ident in ids) and len(ids) == len(set(ids)), "Нужны уникальные физические ID.")
    other = {ident for item in data["reservations"].values() if item["id"] != reservationId and item["status"] != "released" and item["slots"] > 0
             for ident in item.get("physicalIds", [])}
    require(row["slots"] == 0 or not other.intersection(ids), "Эта физическая единица уже выделена другому пакету.")
    row["physicalIds"] = list(ids)
    for ident in ids:
        data["componentOrigins"].setdefault(ident, row.get("originFamily",row["family"]))
    return deepcopy(row)


def transfer(state, reservationId, newRecipient, at=None):
    data = ensure(state)
    row = data["reservations"].get(reservationId)
    require(row is not None and row["status"] in LIVE, "Передать можно сохранившийся действующий пакет.")
    import reserve as reserve_army
    reserve_army.guard_transfer(state,row['recipient'],newRecipient)
    if row["recipient"] == newRecipient:
        return deepcopy(row)
    _, unit, family = _get(state, newRecipient)
    previous = data["families"][row["family"]]
    require(previous["side"] == family["side"], "Передача состава разрешена только собственной стороне.")
    require(not previous["split"], "Для передачи приданного состава сначала объедините разделённую семью.")
    require(not row.get("expiresAt") or at_time(at) < at_time(row["expiresAt"]), "Истёкшее усиление нельзя передать для новой задачи.")
    guard(state, newRecipient, row["powerDelta"], row["slots"], reservationId, at)
    row.setdefault("transfers", []).append({"at": cadence.stamp(at_time(at)), "from": row["recipient"], "to": newRecipient})
    row.update(recipient=newRecipient, family=family["id"], slotPool=_pool(unit, family))
    return deepcopy(row)


def expire(state, at):
    data = ensure(state)
    when = at_time(at)
    changed = False
    physical = state.get("council", {}).get("units", {})
    for row in data["reservations"].values():
        if row["status"] not in LIVE or not row.get("expiresAt") or when < at_time(row["expiresAt"]):
            continue
        unit = physical.get(row["recipient"], {})
        finishing = unit.get("inBattle") or unit.get("status") in ("battle", "combat")
        status = "finishing" if finishing else "expired"
        if row["status"] != status:
            row["status"] = status
            row["expiredAt"] = row["expiresAt"]
            changed = True
    return changed


def next_deadline(state, at=None):
    rows = state.get("formations", {}).get("reservations", {}).values()
    return min((at_time(row["expiresAt"]) for row in rows if row["status"] == "active" and row.get("expiresAt")), default=None)


def _commander(side, rights):
    return bool((rights or {}).get("republic" if side == "republic" else "cisCommander"))


def _reason(action):
    value = action.get("reason")
    require(isinstance(value, str) and 0 < len(value.strip()) <= 1500, "Укажите основание и подтверждённые обстоятельства.")
    return value.strip()


def _log(data, at, family, text, ref=None):
    data["log"].append({"id": token_hex(8), "at": cadence.stamp(at), "side": family["side"], "family": family["id"], "text": text, "ref": ref})


def _roster(raw):
    require(isinstance(raw, list) and len(raw) <= 2000, "Укажите реальный состав с уникальными ID и мощностью.")
    result = []
    for row in raw:
        require(isinstance(row, dict) and isinstance(row.get("id"), str) and 0 < len(row["id"]) <= 200, "Физической единице нужен уникальный ID.")
        result.append({"id": row["id"], "power": numeric(amount(row.get("power")))})
    require(len({row["id"] for row in result}) == len(result), "Нельзя копировать одну физическую единицу.")
    return result


def _configure(state, action, at):
    import reserve as reserve_army
    reserve_army.guard_configure(state,action.get("unit"),action)
    import integrity
    integrity.ensure(state)
    data, unit, family = _get(state, action.get("unit"))
    require(not family["split"], "Сначала объедините разделённое соединение; родитель не обходит запрет усиления.")
    require(unit["id"] != "rep_army4" or "power" not in action, "Мощь 4-й армии складывается из её двух батальонов. Задайте их реальные составы отдельно.")
    maximum_value = action.get("maxPower", family.get("maxPower"))
    maximum = amount(maximum_value, "Pmax") if maximum_value is not None else None
    require(maximum is not None or not ({"power", "maxPower"} & set(action)),
            "Pmax ещё не задан по утверждённым характеристикам; изменение состава требует проверки максимума.")
    if maximum is not None:
        family["maxPower"] = numeric(maximum)
    if "power" in action:
        current = amount(action["power"])
        additions = sum((amount(row["powerDelta"]) for row in data["reservations"].values() if row["recipient"] == unit["id"] and row["status"] in LIVE), Decimal(0))
        require(current >= additions, "Текущая мощь не может быть меньше уже отдельно учтённых действующих усилений.")
        baseline = current - additions
        roster = _roster(action.get("roster", []))
        require(not roster or sum((amount(row["power"]) for row in roster), Decimal(0)) == baseline,
                "Реальный состав должен точно соответствовать базовой мощности без повторного усиления.")
        other = {row["id"] for uid, u in data["units"].items() if uid != unit["id"] and not u.get("closed")
                 for row in u.get("roster", [])}
        require(not other.intersection(row["id"] for row in roster), "Физическая единица уже входит в другое соединение.")
        unit.update(basePower=numeric(baseline), roster=roster, rosterVerified=bool(roster) or baseline == 0)
    if _base(data, family) is not None and maximum is not None:
        require(_peak(data, family, at) <= maximum, "Фактический состав и одобренные резервы превышают общий Pmax.")
    integrity.configure(state, unit["id"], action, at)
    _log(data, at, family, _reason(action), unit["id"])


def _items(data, family):
    items = []
    for ident in _members(family):
        unit = data["units"][ident]
        require(unit.get("rosterVerified"), "Уточните фактическое распределение сохранившихся физических единиц перед разделением.")
        for item in unit["roster"]:
            items.append({**item, "unit": ident, "kind": "base"})
    for row in data["reservations"].values():
        if row["family"] == family["id"] and row["status"] in LIVE:
            items.append({"id": row["id"], "power": row["powerDelta"], "unit": row["recipient"], "kind": "enhancement", "physicalIds": row.get("physicalIds", [])})
    require(len({item["id"] for item in items}) == len(items), "У состава и усилений должны быть уникальные ID.")
    return items


def _split(state, request, action, at):
    import integrity
    data, root, family = _get(state, request["family"])
    require(not family["split"], "Это соединение уже разделено.")
    require(family["kind"] in ("army", "fleet"), "Отдельная группа не является основной армией или флотом.")
    current = _family_power(data, family)
    require(current is not None and current > 0, "Для разделения нужна подтверждённая сохранившаяся мощь.")
    items = _items(data, family)
    allocation = action.get("allocations")
    require(isinstance(allocation, list) and len(allocation) == 2 and all(isinstance(part, list) and part for part in allocation), "Нужно ровно два реальных состава.")
    flat = [ident for part in allocation for ident in part]
    require(all(isinstance(ident, str) for ident in flat) and len(flat) == len(set(flat)) and set(flat) == {item["id"] for item in items},
            "Распределите каждую физическую единицу и действующее усиление ровно один раз.")
    by_id = {item["id"]: item for item in items}
    for part in allocation:
        require(sum((amount(by_id[ident]["power"]) for ident in part), Decimal(0)) == current / 2,
                "Каждая часть должна получить ровно 50% текущей мощности без округления и копирования сил.")
    assigned = {ident: index for index, part in enumerate(allocation) for ident in part}
    for item in items:
        for physical in item.get("physicalIds", []):
            require(physical not in assigned or assigned[physical] == assigned[item["id"]], "Восстановление и физическая единица должны остаться в одной части.")
    physical = state["council"]["units"]
    existing = _members(family)
    for ident in existing:
        row = physical.get(ident, {})
        require(row.get("planet") and row.get("status") not in BUSY and not row.get("inBattle"), "Разделение требует существующих частей вне несовместимой переброски или боя.")
    if family["id"] == "rep_army4":
        children = list(BATTALIONS)
        changed_owners = any(by_id[ident]["unit"] != children[index] for index, part in enumerate(allocation) for ident in part)
        require(not changed_owners or len({physical[ident]["planet"] for ident in children}) == 1,
                "Для перераспределения состава батальоны должны фактически встретиться.")
        if changed_owners:
            for ident in children:
                physical[ident]["transportLoad"] = None
    else:
        family["generation"] += 1
        children = [family["id"] + ":" + str(family["generation"]) + ":" + str(index + 1) for index in range(2)]
        for index, ident in enumerate(children):
            data["units"][ident] = {"id": ident, "family": family["id"], "basePower": 0, "roster": [], "rosterVerified": True, "closed": False}
            physical[ident] = deepcopy(physical[family["id"]])
            physical[ident].update(id=ident, name=family["name"] + " · часть " + str(index + 1), parentId=family["id"], transportLoad=None)
    health_plan = integrity.plan_split(state, family["id"], allocation, children)
    if family["id"] != "rep_army4":
        root.update(basePower=None, roster=[], rosterVerified=False)
    for ident, part in zip(children, allocation):
        roster = [{"id": key, "power": by_id[key]["power"]} for key in part if by_id[key]["kind"] == "base"]
        data["units"][ident].update(basePower=numeric(sum((amount(row["power"]) for row in roster), Decimal(0))), roster=roster, rosterVerified=True)
        for key in part:
            if by_id[key]["kind"] == "enhancement":
                component=data["reservations"][key]
                component["recipient"] = ident
                component["slotPool"] = _pool(data["units"][ident],family)
    pools=list(BATTALIONS) if family["id"]=="rep_army4" else [family["id"]]
    require(all(sum(_slot_counts(data,pool))<=2 for pool in pools),
            "Фактическое распределение превышает прежние два слота получателя с учётом ожидающих резервов.")
    family.update(split=True, children=children, splitAt=cadence.stamp(at))
    integrity.apply_split(state, health_plan)
    physical[family["id"]].update(status="split", available=False)
    return {"children": list(children), "powerEach": numeric(current / 2)}


def _merge(state, request, action, at):
    import integrity
    data, root, family = _get(state, request["family"])
    require(family["split"] and len(family["children"]) == 2, "Нужны две реальные части одной разделённой семьи.")
    children = family["children"]
    physical = state["council"]["units"]
    rows = [physical.get(ident, {}) for ident in children]
    require(all(row.get("planet") and row.get("status") not in BUSY and not row.get("inBattle") for row in rows),
            "Обе части должны завершить бой и переброску; уничтоженную половину нельзя заменить фиктивной.")
    require(len({row["planet"] for row in rows}) == 1, "Для объединения обе части должны фактически прибыть в одно допустимое место.")
    require(all((_power(data, data["units"][ident], family) or Decimal(0)) > 0 for ident in children), "Уничтоженная часть не считается фактически воссоединившейся.")
    maximum = family.get("maxPower")
    require(maximum is not None, "Pmax ещё не утверждён; проверка объединения не завершена.")
    peak = _peak(data, family, at)
    require(peak <= amount(maximum), f"Объединение превышает Pmax: с резервами {numeric(peak)}, максимум {maximum}.")
    pools = list(BATTALIONS) if family["id"] == "rep_army4" else [family["id"]]
    require(all(sum(_slot_counts(data, pool)) <= 2 for pool in pools), "Занятые и зарезервированные слоты превышают исходную ёмкость.")
    actual = _family_power(data, family)
    ready = all(row.get("available") for row in rows)
    supplied = all(row.get("supplied") for row in rows)
    consumed=max((row['lastSlot'] for row in rows if type(row.get('lastSlot')) is int),default=physical[family['id']].get('lastSlot'))
    integrity.merge(state, family["id"])
    if family["id"] != "rep_army4":
        baseline = sum((amount(data["units"][ident]["basePower"]) for ident in children), Decimal(0))
        roster = [deepcopy(item) for ident in children for item in data["units"][ident]["roster"]]
        verified = all(data["units"][ident].get("rosterVerified") for ident in children)
        root.update(basePower=numeric(baseline), roster=roster, rosterVerified=verified)
        for ident in children:
            data["units"][ident]["closed"] = True
            physical[ident].update(status="closed", available=False)
        for row in data["reservations"].values():
            if row["family"] == family["id"] and row["recipient"] in children:
                row["recipient"] = family["id"]
        family["priorChildren"] = list(children)
        family["children"] = []
        loads = [row.get("transportLoad") for row in rows]
        physical[family["id"]]["transportLoad"] = numeric(sum((amount(value) for value in loads), Decimal(0))) if all(
            isinstance(value, (int, float, Decimal)) and not isinstance(value, bool) and amount(value) > 0 for value in loads) else None
    family.update(split=False, mergedAt=cadence.stamp(at))
    physical[family["id"]].update(status="ready", planet=rows[0]["planet"], available=ready, supplied=supplied,lastSlot=consumed)
    return {"currentPower": numeric(actual), "children": list(children)}


def _apply(state, action, role, actor, rights, at):
    data = ensure(state)
    kind = action.get("type")
    staff = role in ("owner", "admin")
    reason = _reason(action)
    if kind in ("formation_split_request", "formation_merge_request"):
        _, unit, family = _get(state, action.get("unit"))
        require(access.can_command_unit(state, unit["id"], role, actor, rights),
                "Приказ доступен только командованию своей управляемой семьи; автономная семья Республики исключена.")
        require(unit["id"] == family["id"], "Приказ относится к исходному соединению; делить половину повторно нельзя.")
        typ = "split" if kind == "formation_split_request" else "merge"
        require(family["split"] == (typ == "merge"), "Состояние разделения уже изменилось.")
        require(not any(row["family"] == family["id"] and row["status"] == "pending" for row in data["requests"]), "Для этого соединения уже ожидает исполнения приказ.")
        data["requests"].append({"id": token_hex(8), "type": typ, "unit": unit["id"], "family": family["id"], "side": family["side"],
            "status": "pending", "reason": reason, "author": actor, "createdAt": cadence.stamp(at), "resolvedAt": None, "result": None,
            "authority": "service" if staff else access.principal(role, actor, rights)["gameRole"], "authorityVersion": "LEAD-030"})
        return
    require(staff, "Фактический состав и исполнение подтверждает администратор.")
    if kind == "formation_configure":
        _configure(state, action, at)
        return
    if kind == "formation_recover":
        import integrity
        _, unit, family = _get(state, action.get("unit"))
        if integrity.recover(state, unit["id"], action, at):
            _log(data, at, family, reason, action.get("service"))
        return
    if kind == "formation_loss":
        _, unit, family = _get(state, action.get("unit"))
        require(not (unit["id"] == family["id"] and (family["split"] or family["id"] == "rep_army4")), "Потери запишите у фактически участвовавшей части, без повторного родительского списания.")
        loss = amount(action.get("power"), "Подтверждённая потеря мощности")
        require(unit.get("basePower") is not None and 0 < loss <= amount(unit["basePower"]), "Укажите реальную потерю базового состава; потери пакета относятся к его уникальному ID.")
        unit["basePower"] = numeric(amount(unit["basePower"]) - loss)
        unit["rosterVerified"] = False
        if unit["basePower"] == 0 and not any(row["recipient"] == unit["id"] and row["status"] in LIVE and row["powerDelta"] for row in data["reservations"].values()):
            state["council"]["units"][unit["id"]].update(status="destroyed", available=False)
        _log(data, at, family, reason, unit["id"])
        return
    require(kind in ("formation_confirm", "formation_reject"), "Неизвестная команда соединения.")
    request = next((row for row in data["requests"] if row["id"] == action.get("id")), None)
    require(request is not None, "Приказ соединения не найден.")
    if request["status"] == "executed" and kind == "formation_confirm":
        return
    require(request["status"] == "pending", "Приказ уже закрыт.")
    if kind == "formation_reject":
        request.update(status="rejected", resolvedAt=cadence.stamp(at), resolution=reason)
        return
    result = _split(state, request, action, at) if request["type"] == "split" else _merge(state, request, action, at)
    request.update(status="executed", resolvedAt=cadence.stamp(at), result=result, resolution=reason)
    if request.get("needsAuthorityReview"):
        request.update(needsAuthorityReview=False, authorityReviewedAt=cadence.stamp(at), authorityReviewedBy=actor)
    _log(data, at, data["families"][request["family"]], reason, request["id"])


def apply(state, action, role, actor=None, rights=None, at=None):
    # Also atomic for direct module callers. The WSGI store serializes the whole
    # campaign transaction, including concurrent purchases and their receipts.
    draft = deepcopy(state)
    _apply(draft, action, role, actor, rights or {}, at_time(at))
    state.clear()
    state.update(draft)


def project(state, role, actor=None, rights=None, at=None):
    import integrity
    from council import _move_task
    working = deepcopy(state)
    data = ensure(working)
    expire(working, at_time(at))
    rights = access.scoped_rights(role, actor, rights)
    staff = role in ("owner", "admin")
    principal = access.principal(role, actor, rights)
    sides = set(access.SIDES) if staff else {principal["side"]} if principal["member"] else set()
    requests = [deepcopy(row) for row in data["requests"] if staff or row["side"] in sides and _commander(row["side"], rights)]
    out = {"canManage": staff, "canRequest": {side: staff or bool(actor and _commander(side, rights)) for side in ("republic", "cis")},
           "units": [], "families": [], "requests": requests, "log": [deepcopy(row) for row in data["log"] if row["side"] in sides]}
    if staff:
        out["healthRecoveries"] = [{key: deepcopy(row[key]) for key in ("service", "unit", "asset", "health", "at") if key in row}
                                  for row in data.get("healthRecoveries", [])]
    for ident, unit in data["units"].items():
        family = data["families"][unit["family"]]
        if family["side"] not in sides or unit.get("closed"):
            continue
        info = recipient_info(working, ident)
        physical = working.get("council", {}).get("units", {}).get(ident, {})
        pending = any(row["family"] == family["id"] and row["status"] == "pending" for row in data["requests"])
        block = "Разделено: усиление запрещено до объединения" if family["split"] else "Не заданы фактическая мощь или Pmax" if info["currentPower"] is None or info["maxPower"] is None else None
        row = {**info, "name": physical.get("name", family["name"]), "parentId": family["id"] if ident != family["id"] else None,
               "canCommand": access.can_command_unit(working, ident, role, actor, rights),
               "autonomous": access.is_autonomous_unit(working, ident),
               "children": deepcopy(family["children"]) if ident == family["id"] else [], "upgradeBlock": block,
               **{key: deepcopy(physical.get(key)) for key in ("planet", "objective", "status", "available", "supplied", "task", "readyAt", "lastSlot")},
               "canRequestSplit": bool(access.can_command_unit(working, ident, role, actor, rights) and ident == family["id"] and not family["split"] and not pending and family["kind"] in ("army", "fleet")),
               "canRequestMerge": bool(access.can_command_unit(working, ident, role, actor, rights) and ident == family["id"] and family["split"] and not pending)}
        if physical.get("action") == "move":
            target = physical.get("objective") if physical.get("status") == "transit" else physical.get("planet")
            row["task"] = _move_task(working, target, row["task"])
        durability = integrity.describe(working, ident, at)
        row.update(health=durability["health"], maxHealth=durability["maxHealth"], profile=durability["profile"],
                   retreatLocked=durability["retreatLocked"], integrityComplete=durability["complete"],
                   integrityReview=durability.get("review"), healthComponents=durability["components"])
        if staff:
            row["roster"] = deepcopy(unit["roster"])
            row["rosterVerified"] = unit.get("rosterVerified", False)
            row["components"] = [{"id": r["id"], "power": r["powerDelta"], "expiresAt": r.get("expiresAt")}
                                 for r in data["reservations"].values() if r["recipient"] == ident and r["status"] in LIVE]
        out["units"].append(row)
    for family in data["families"].values():
        if family["side"] not in sides:
            continue
        row = deepcopy(family)
        power = _family_power(data, family)
        row["currentPower"] = numeric(power) if power is not None else None
        row["reservedPower"] = numeric(sum((amount(r["powerDelta"]) for r in data["reservations"].values() if r["family"] == family["id"] and r["status"] in PENDING), Decimal(0)))
        row["reservations"] = [deepcopy(r) for r in data["reservations"].values() if r["family"] == family["id"] and r["status"] != "released"]
        if staff:
            row["roster"] = [{**deepcopy(item), "unit": ident} for ident in _members(family) for item in data["units"][ident]["roster"]]
            row["components"] = [{"id": r["id"], "power": r["powerDelta"], "unit": r["recipient"], "expiresAt": r.get("expiresAt")}
                                 for r in data["reservations"].values() if r["family"] == family["id"] and r["status"] in LIVE]
        out["families"].append(row)
    return out
