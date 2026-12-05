"""One explicit campaign epoch; idempotent time windows, without invented outcomes.

The engine applies each due event in the same database transaction as ``commit``.
This module never pays resources, resolves battles, or advances the player queue.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone


PERIODS = {"supply":12,"cis": 12, "republic": 24, "economy": 24, "sortie": 48}
PRIORITY = {"activate": 0,"supply":0.5, "economy": 1, "cis": 2, "republic": 3}


def instant(value):
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Укажите дату, время и часовой пояс начала кампании.") from None
    if dt.tzinfo is None:
        raise ValueError("Для начала кампании требуется часовой пояс, например +03:00.")
    return dt.astimezone(timezone.utc)


def stamp(value):
    return instant(value).isoformat()


def ensure(state):
    return state.setdefault("cadence", {"schema": 1, "anchor": None, "activationAt": None,
        "activatedAt": None, "startupEligible": False, "startupGranted": False,
        "baseDay": None, "baseTurn": None, "processed": {}, "sorties": [], "history": []})


def active(state):
    """True once T0 is configured, including the waiting period before that epoch."""
    return bool(state.get("cadence", {}).get("anchor"))


def slot(state, at, hours):
    at = instant(at)
    anchor = state.get("cadence", {}).get("anchor")
    if not anchor:
        return {"index": None, "start": None, "end": None}
    start = instant(anchor)
    if at < start:
        return {"index": None, "start": None, "end": stamp(start)}
    step = timedelta(hours=hours)
    if step <= timedelta(0):
        raise ValueError("Продолжительность интервала должна быть положительной.")
    index = (at - start) // step
    return {"index": index, "start": stamp(start + index * step), "end": stamp(start + (index + 1) * step)}


def configure(state, action, at):
    at = instant(at)
    anchor = instant(action.get("anchor"))
    reason = action.get("reason")
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
        raise ValueError("Укажите основание настройки общего начала кампании.")
    old = state.get("cadence", {})
    if old.get("anchor") == stamp(anchor):
        return
    if old.get("activatedAt") or old.get("sorties"):
        raise ValueError("Общее начало уже связано с историей. Переносите отдельные вылеты без сброса времени.")
    turn = state.get("turn", {})
    played = bool(state.get("ledger") or any(o.get("status") in ("active", "done") for o in state.get("operations", []))
                  or turn.get("number", 1) > 1 or turn.get("status") in ("open", "closed"))
    # A migration adopts the current interval. Earlier elapsed days are not paid
    # and skipped opportunities do not become accumulated retrospective attacks.
    effective = max(anchor, at)
    day = (effective - anchor) // timedelta(hours=24)
    cis = (effective - anchor) // timedelta(hours=12)
    data = ensure(state)
    data.update(anchor=stamp(anchor), activationAt=stamp(effective), activatedAt=None,
                startupEligible=not played,
                startupGranted=bool(state.get("startupGrant", {}).get("credited")),
                baseDay=day, baseTurn=turn.get("number", 1) + int(turn.get("status") == "closed"),
                processed={"supply":cis,"economy": day, "cis": cis - 1, "republic": day - 1})
    migration={"at": stamp(at), "anchor": stamp(anchor), "reason": reason.strip(),
               "adoptedDay": day, "adoptedTurn": data["baseTurn"], "legacy": played}
    previous=deepcopy(state.get("flightCalendar", {"anchor":None,"exceptions":[]}))
    compatible=[];archived=[]
    for change in previous.get("exceptions",[]):
        try:
            original=instant(change.get("at"))
            valid=original>=anchor and (original-anchor)%timedelta(hours=48)==timedelta(0)
        except ValueError:
            valid=False
        (compatible if valid else archived).append(deepcopy(change))
    state["flightCalendar"]={**previous,"anchor":stamp(anchor),"exceptions":compatible}
    if previous.get("anchor")!=stamp(anchor) or archived:
        migration["previousFlightCalendar"]=previous
    if archived:
        migration["archivedFlightChanges"]=archived
        migration["calendarNote"]="Старые переносы вне сетки нового T0 сохранены в архиве. Их фактические даты не перенесены автоматически; будущие изменения подтвердите для исходных слотов общего календаря."
    unresolved=[]
    for operation in state.get("operations",[]):
        if operation.get("emergency") or operation.get("status") not in ("active","done"):
            continue
        try:
            started=instant(operation.get("started") or operation.get("startedAt"))
        except ValueError:
            unresolved.append(operation.get("id"));continue
        if not anchor<=started<=at:
            continue
        try:
            claimed=sortie_slot(state,started)
        except ValueError:
            # A real historical departure remains a fact even if its old
            # calendar was cancelled or differs from the newly adopted epoch.
            index=(started-anchor)//timedelta(hours=48)
            original=stamp(anchor+timedelta(hours=48*index))
            claimed={"index":index,"originalAt":original,"scheduledAt":original}
        data["sorties"].append({**claimed,"operation":operation["id"],"startedAt":stamp(started),"legacy":True})
    if unresolved:
        migration["untimedLegacyOperations"]=unresolved
        migration["legacyTimingNote"]="У старых результатов нет надёжного времени старта. Их исходы сохранены; реальные даты не выдуманы и требуют проверки администратора."
    data["history"].append(migration)


def day_start(state, turnNo):
    data = state.get("cadence", {})
    base = data.get("baseTurn")
    if not data.get("anchor") or base is None or turnNo < base:
        return None
    return instant(data["anchor"]) + timedelta(days=data["baseDay"] + turnNo - base)


def events(state, at):
    """Return pending events in deterministic order; the caller owns settlement."""
    if not active(state) or state.get("ended"):
        return []
    at = instant(at)
    data = state["cadence"]
    anchor, activation = instant(data["anchor"]), instant(data["activationAt"])
    if at < activation:
        return []
    rows = []
    if not data.get("activatedAt"):
        rows.append({"kind": "activate", "index": data["baseDay"], "at": stamp(activation)})
    for kind in ("supply", "economy", "cis", "republic"):
        step = timedelta(hours=PERIODS[kind])
        current = (at - anchor) // step
        for index in range(data["processed"].get(kind, 0) + 1, current + 1):
            effective = max(anchor + index * step, activation)
            rows.append({"kind": kind, "index": index, "at": stamp(effective)})
    return sorted(rows, key=lambda row: (row["at"], PRIORITY[row["kind"]]))


def commit(state, event):
    data = ensure(state)
    kind, index = event["kind"], event["index"]
    if kind == "activate":
        if not data.get("activatedAt"):
            data["activatedAt"] = event["at"]
        return
    if kind not in ("supply", "economy", "cis", "republic") or type(index) is not int:
        raise ValueError("Неизвестный календарный интервал.")
    data["processed"][kind] = max(index, data["processed"].get(kind, -1))


def next_deadline(state, at=None):
    if not active(state) or state.get("ended"):
        return None
    data = state["cadence"]
    if not data.get("activatedAt"):
        return instant(data["activationAt"])
    anchor = instant(data["anchor"])
    return min(anchor + timedelta(hours=PERIODS[kind] * (data["processed"][kind] + 1))
               for kind in ("supply", "economy", "cis", "republic"))


def sortie_slot(state, at):
    """Keep the identity of an explicitly cancelled or moved original slot."""
    at = instant(at)
    current = slot(state, at, 48)
    if current["index"] is None:
        raise ValueError("Дождитесь настроенного начала кампании T0.")
    anchor = instant(state["cadence"]["anchor"])
    changes = {instant(row["at"]): row for row in state.get("flightCalendar", {}).get("exceptions", [])}
    index = current["index"]
    original = anchor + timedelta(hours=48 * index)
    candidates = []
    # The current regular window remains consumed/cancelled even if a different
    # old window still has an unplayed departure. Missed slots do not accumulate.
    change = changes.get(original)
    effective = instant(change["replacement"]) if change and change.get("replacement") else original if not change else None
    if effective and effective <= at < original + timedelta(hours=48):
        candidates.append((effective, index, original))
    for scheduled, change in changes.items():
        if not change.get("replacement"):
            continue
        replacement = instant(change["replacement"])
        if replacement <= at < replacement + timedelta(hours=48) and replacement > original:
            candidates.append((replacement, (scheduled - anchor) // timedelta(hours=48), scheduled))
    if not candidates:
        raise ValueError("В этом окне плановый вылет отменён или его перенесённое время ещё не наступило.")
    effective, index, original = max(candidates)
    return {"index": index, "originalAt": stamp(original), "scheduledAt": stamp(effective)}


def claim_sortie(state, operation, at):
    if not active(state):
        return None
    if operation.get("emergency"):
        if slot(state, at, 48)["index"] is None:
            raise ValueError("Кампания ещё не началась.")
        return {"emergency": True}
    data = ensure(state)
    prior = next((row for row in data["sorties"] if row["operation"] == operation["id"]), None)
    if prior:
        return deepcopy(prior)
    current = sortie_slot(state, at)
    if any(row["index"] == current["index"] for row in data["sorties"]):
        raise ValueError("Плановый 48-часовой слот уже использован. Следующий вылет — в следующем окне.")
    row = {**current, "operation": operation["id"], "startedAt": stamp(at)}
    data["sorties"].append(row)
    operation["cadenceSlot"] = current["index"]
    operation["scheduledAt"] = current["scheduledAt"]
    return deepcopy(row)


def project(state, role, at):
    at = instant(at)
    data = state.get("cadence", {})
    anchor = data.get("anchor")
    status = ("closed" if state.get("ended") else "unconfigured" if not anchor else
              "scheduled" if at < instant(anchor) or not data.get("activatedAt") else "active")
    deadline = next_deadline(state, at)
    out = {"status": status, "anchor": anchor, "now": stamp(at), "needsT0": not bool(anchor),
           "canManage": role in ("owner", "admin"),
           "slots": {key: slot(state, at, hours) for key, hours in PERIODS.items()},
           "nextAt": stamp(deadline) if deadline else None,
           "consumedSorties": deepcopy(data.get("sorties", []))}
    if role in ("owner", "admin"):
        out.update(baseDay=data.get("baseDay"), baseTurn=data.get("baseTurn"),
                   startupEligible=data.get("startupEligible", False),
                   startupGranted=data.get("startupGranted", False), history=deepcopy(data.get("history", [])))
    return out
