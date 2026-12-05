"""Republic major orders. The referee publishes objectives against the confirmed campaign state."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from secrets import token_hex
import cadence

CADENCE = timedelta(days=2)
FINAL = {"completed", "failed", "cancelled"}
MODES = ("achieve", "deadline", "continuous")
KINDS = ("stage_control", "planet_control", "supplied", "industry_stopped", "stability", "agreement", "operation", "mission")
MISSION_KINDS = ("rescue", "diplomacy", "defense", "trade", "other", "recon", "sabotage", "assault", "space", "fortify", "infantry", "armor", "air", "orbital", "repair")


def clock():
    return datetime.now(timezone.utc)


def stamp(value):
    return value.astimezone(timezone.utc).isoformat()


def instant(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, AttributeError, OverflowError):
        raise ValueError("Укажите дату со временем и часовым поясом.") from None


def check(ok, message):
    if not ok:
        raise ValueError(message)


def string(value, label, maximum=600):
    check(isinstance(value, str) and 0 < len(value.strip()) <= maximum,
          f"{label}: требуется текст до {maximum} символов.")
    return value.strip()


def calendar(state):
    value=deepcopy(state.get("flightCalendar", {"anchor": None, "exceptions": []}))
    if cadence.active(state):
        value['anchor']=state['cadence']['anchor']
        value['consumed']=deepcopy(state['cadence'].get('sorties',[]))
    return value


def regular_between(anchor, start, end):
    """Count slots anchor + n·48h (n >= 0) in the half-open interval."""
    first = max(0, -((anchor - start) // CADENCE))
    stop = max(0, -((anchor - end) // CADENCE))
    return max(0, stop - first)


def flight_count(cal, start, end):
    if not cal["anchor"]:
        return None
    if start >= end:
        return 0
    anchor = instant(cal["anchor"])
    count = regular_between(anchor, start, end)
    for change in cal["exceptions"]:
        at = instant(change["at"])
        count -= int(start <= at < end)
        if change["replacement"]:
            count += int(start <= instant(change["replacement"]) < end)
    # At the exact departure boundary a started sortie is already consumed.
    # Ordinary past departures are outside this interval and need no deduction.
    used={row['index']:row for row in cal.get('consumed',[]) if instant(row['startedAt'])<=start}
    for row in used.values():
        count-=int(start<=instant(row['scheduledAt'])<end)
    return max(0,count)


def log(order, when, message):
    order["history"].append({"at": stamp(when), "text": message})


def by_id(rows, key, label):
    item = next((row for row in rows if row["id"] == key), None)
    check(item is not None, f"{label}: запись не найдена.")
    return item


def change_schedule(state, action, when):
    cal = state.setdefault("flightCalendar", {"anchor": None, "exceptions": []})
    if cadence.active(state):
        cal['anchor']=state['cadence']['anchor']
    active = next((o for o in state.get("majorOrders", []) if o["status"] == "active"), None)
    if action["type"] == "order_calendar":
        anchor = stamp(instant(action.get("anchor")))
        check(not cadence.active(state) or anchor==state['cadence']['anchor'], 'Плановый вылет использует общее T0. Переносите отдельный исходный слот, не сбрасывая эпоху.')
        if anchor != cal["anchor"]:
            check(active is None, "При активном приказе перенесите отдельный вылет.")
            cal.update(anchor=anchor, exceptions=[])
        return

    check(cal["anchor"], "Сначала подтвердите дату первого вылета.")
    anchor = instant(cal["anchor"])
    at = instant(action.get("at"))
    check(at >= anchor and (at - anchor) % CADENCE == timedelta(0),
          "Выберите исходный плановый вылет двухдневного расписания.")
    if cadence.active(state):
        index=(at-anchor)//CADENCE
        check(not any(row['index']==index for row in state['cadence'].get('sorties',[])), 'Уже начатый исходный вылет нельзя перенести или использовать повторно.')
    existing = next((x for x in cal["exceptions"] if instant(x["at"]) == at), None)
    old_effective = instant(existing["replacement"]) if existing and existing["replacement"] else at
    check(old_effective >= when, "Расписание уже прошедшего вылета закрыто.")
    reason = string(action.get("reason"), "Основание переноса")
    target = instant(action["replacement"]) if action.get("replacement") is not None else None
    if target:
        check(target >= when, "Новая дата должна быть в будущем.")
        # One actual departure at a given instant, even if the original slot is empty.
        used = int(target >= anchor and (target - anchor) % CADENCE == timedelta(0) and target != at)
        for x in cal["exceptions"]:
            if x is existing:
                continue
            used -= int(instant(x["at"]) == target)
            used += int(bool(x["replacement"]) and instant(x["replacement"]) == target)
        check(not used, "На это время уже назначен другой вылет.")
    record = {"at": stamp(at), "replacement": stamp(target) if target else None, "reason": reason}
    if existing:
        existing.update(record)
    else:
        cal["exceptions"].append(record)
    if active:
        new_date = stamp(target) if target else "отменён"
        log(active, when, f"Расписание вылета {stamp(at)}: {new_date}. {reason}")


def goal_spec(state, raw):
    check(isinstance(raw, dict), "Проверьте данные цели.")
    planet = by_id(state["planets"], raw.get("planet"), "Планета цели")
    kind = raw.get("kind")
    check(kind in KINDS, "Неизвестный тип цели.")
    mode = raw.get("mode", "achieve")
    check(mode in MODES and type(raw.get("required", True)) is bool, "Проверьте режим и обязательность цели.")
    goal = {"label": string(raw.get("label"), "Название цели", 220), "kind": kind, "planet": planet["id"],
            "mode": mode, "required": raw.get("required", True), "met": False}
    if kind == "stage_control":
        value = raw.get("stage")
        check(type(value) is int and 0 <= value < len(planet["stages"]), "Выберите объект планеты.")
        goal["stage"] = value
    elif kind == "stability":
        value = raw.get("threshold")
        check(type(value) is int and 0 <= value <= 4, "Порог стабильности должен быть от 0 до 4.")
        goal["threshold"] = value
    elif kind == "operation":
        op = by_id(state["operations"], raw.get("operation"), "Вылет")
        check(op["planet"] == planet["id"] and op["status"] in ("active", "published"),
              "Цель должна ссылаться на опубликованный или текущий вылет этой планеты.")
        goal["operation"] = op["id"]
    elif kind == "mission":
        check(raw.get("missionKind") in MISSION_KINDS, "Выберите тип вылета.")
        goal["missionKind"] = raw["missionKind"]
        if raw.get("group"):
            goal["group"] = by_id(state["groups"], raw["group"], "Группа")["id"]
    return goal


def goal_met(state, goal, when=None):
    from situation import object_control, planet_control
    p = by_id(state["planets"], goal["planet"], "Планета")
    kind = goal["kind"]
    if kind == "stage_control":
        return object_control(p, goal["stage"]) == "republic"
    if kind == "planet_control":
        return planet_control(p) == "republic"
    if kind == "supplied":
        return p["owner"] == "republic" and p["supplied"]
    if kind == "industry_stopped":
        # No CIS production from this specific site. A remote supply cut
        # alone does not prove that a plant has been destroyed.
        return not (p["owner"] == "cis" and p["productionActive"])
    if kind == "stability":
        return p["stability"] >= goal["threshold"]
    if kind == "agreement":
        at=when or clock()
        for agreement in state.get("strategy",{}).get("agreements",[]):
            if agreement.get("planet")!=p["id"] or agreement.get("side")!="republic":continue
            if not agreement.get("startAt") or not agreement.get("expiresAt"):continue
            if agreement.get("status")=="ended" and not agreement.get("endedAt"):continue
            end=instant(agreement["expiresAt"])
            if agreement.get("endedAt"):end=min(end,instant(agreement["endedAt"]))
            if instant(agreement["startAt"])<=at<end:return True
        # Already recorded legacy trade agreements retain their original turn
        # mapping; a newly paid neutral agreement uses actual timestamps above.
        turn=state["turn"]["number"]
        return any(a["planet"]==p["id"] and a.get("start",0)<=turn<=a["end"] for a in state.get("agreements",[]))
    raise ValueError("Неизвестная цель состояния.")


def mission_results(state, order):
    """Use one confirmed sortie once. Specific and compulsory objectives get first choice."""
    prior = set(order["_priorResults"])
    results = [op for op in state["operations"] if op["status"] == "done" and op["id"] not in prior and op["achieved"]]
    candidates = {}
    goals = order["goals"]
    for i, goal in enumerate(goals):
        if goal["kind"] not in ("operation", "mission"):
            continue
        candidates[i] = [op["id"] for op in results if op["planet"] == goal["planet"] and
                         (op["id"] == goal.get("operation") or
                          goal["kind"] == "mission" and op["kind"] == goal["missionKind"] and
                          (not goal.get("group") or op["group"] == goal["group"]))]
    allocated = {}

    def match(i, visited):
        for op_id in candidates[i]:
            if op_id in visited:
                continue
            visited.add(op_id)
            if op_id not in allocated or match(allocated[op_id], visited):
                allocated[op_id] = i
                return True
        return False

    for i in sorted(candidates, key=lambda i: (not goals[i]["required"], len(candidates[i]))):
        match(i, set())
    return set(allocated.values())


def goal_identity(g):
    return (g["planet"], g["kind"], g.get("stage"), g.get("threshold"), g.get("operation"), g.get("missionKind"), g.get("group"), g["mode"])


def draft(state, action, when):
    items = state.setdefault("majorOrders", [])
    raw = action.get("goals")
    check(isinstance(raw, list) and 1 <= len(raw) <= 30, "Приказу нужно от 1 до 30 целей.")
    goals = [goal_spec(state, g) for g in raw]
    check(any(g["required"] for g in goals), "Нужна хотя бы одна обязательная цель.")
    check(len({goal_identity(g) for g in goals}) == len(goals), "Одно условие указано дважды.")
    deadline = instant(action.get("deadline"))
    check(deadline > when, "Срок приказа должен быть в будущем.")
    bonus = action.get("bonus", {})
    check(isinstance(bonus, dict), "Проверьте дополнительные начисления.")
    amounts = {key: bonus.get(key, 0) for key in ("successOR", "failureCisOR")}
    check(all(type(v) is int and 0 <= v <= 100 for v in amounts.values()), "Начисление должно быть целым числом от 0 до 100 ОР.")
    fields = {"title": string(action.get("title"), "Название", 160), "briefing": string(action.get("briefing"), "Брифинг", 3000),
              "consequences": string(action.get("consequences"), "Объявленные последствия", 1200),
              "formations": string(action.get("formations"), "Участники", 400), "goals": goals, "deadline": stamp(deadline),
              "bonus": amounts}
    if action.get("id"):
        order = by_id(items, action["id"], "Приказ")
        check(order["status"] == "draft", "Условия редактируются только в черновике.")
        order.update(fields)
        log(order, when, "Условия черновика обновлены.")
    else:
        order = dict(fields, id=token_hex(7), status="draft", createdAt=stamp(when), publishedAt=None, history=[])
        items.append(order)
        log(order, when, "Создан черновик.")


def command(state, action, when):
    kind = action["type"]
    if kind in ("order_calendar", "order_flight_change"):
        change_schedule(state, action, when)
        return
    if kind == "order_draft":
        draft(state, action, when)
        return
    orders = state.get("majorOrders", [])
    order = by_id(orders, action.get("id"), "Приказ")
    if kind == "order_publish":
        check(order["status"] == "draft" and not any(o["status"] == "active" for o in orders), "Можно опубликовать один главный приказ одновременно.")
        deadline = instant(order["deadline"])
        count = flight_count(calendar(state), when, deadline)
        check(count is not None and count >= 1, "Подтвердите расписание и хотя бы один доступный вылет до срока.")
        check(deadline > when, "Срок черновика истёк.")
        for g in order["goals"]:
            goal_spec(state, g)
        order["_review"] = string(action.get("review"), "Оценка достижимости по календарю, ресурсам и ротации", 1000)
        order.update(status="active", publishedAt=stamp(when), initialFlights=count,
                     _priorResults=[op["id"] for op in state["operations"] if op["status"] == "done"])
        log(order, when, "Ведущий подтвердил достижимость и опубликовал приказ.")
    elif kind == "order_extend":
        check(order["status"] == "active", "Можно продлить только действующий приказ.")
        deadline = instant(action.get("deadline"))
        old = instant(order["deadline"])
        check(deadline > old and flight_count(calendar(state), old, deadline), "Продление должно добавить доступный плановый вылет.")
        reason = string(action.get("reason"), "Причина продления")
        order["deadline"] = stamp(deadline)
        log(order, when, f"Срок перенесён с {stamp(old)} на {stamp(deadline)}. {reason}")
    elif kind == "order_cancel":
        check(order["status"] in ("draft", "active"), "Закрытый приказ нельзя отменить.")
        reason = string(action.get("reason"), "Причина отмены")
        order.update(status="cancelled", closedAt=stamp(when))
        order.pop("_priorResults", None)
        log(order, when, "Приказ отменён. " + reason)
    else:
        raise ValueError("Неизвестное действие с приказом.")


def observe(state, when):
    """Evaluate before and after every gameplay mutation, including lazy clock settlement."""
    for order in state.get("majorOrders", []):
        if order["status"] != "active":
            continue
        deadline = instant(order["deadline"])
        effective = min(when, deadline)
        met_missions = mission_results(state, order)
        for i, g in enumerate(order["goals"]):
            value = i in met_missions if g["kind"] in ("operation", "mission") else goal_met(state, g, effective)
            if g["mode"] == "continuous":
                g["_broken"] = g.get("_broken", False) or not value
                value = not g["_broken"]
            if g["met"] != value:
                g["met"] = value
                log(order, effective, ("Подтверждена цель: " if value else "Утрачен результат: ") + g["label"])
        required = [g for g in order["goals"] if g["required"]]
        success = all(g["met"] for g in required)
        if when < deadline and (not success or any(g["mode"] != "achieve" for g in required)):
            continue
        order.update(status="completed" if success else "failed", closedAt=stamp(effective))
        order.pop("_priorResults", None)
        log(order, effective, "Приказ выполнен." if success else "Срок истёк. Приказ провален.")
        key, side = ("successOR", "republic") if success else ("failureCisOR", "cis")
        amount = order.get("bonus", {}).get(key, 0)
        if amount:
            from engine import movement
            movement(state, side, amount, "Отдельная награда по приказу: " + order["title"], order["id"])
            state["ledger"][-1].update(time=stamp(effective), author="Штаб кампании")


def end_campaign(state, when):
    for order in state.get("majorOrders", []):
        if order["status"] in ("active", "draft"):
            order.update(status="cancelled", closedAt=stamp(when))
            order.pop("_priorResults", None)
            log(order, when, "Приказ отменён при завершении кампании владельцем.")


def suggestion(state):
    from situation import planet_control
    worlds = [p for p in state["planets"] if p["owner"] == "republic" and planet_control(p) == "republic"]
    if not worlds:
        return None
    n = sum(o.get("publishedAt") is not None for o in state.get("majorOrders", []))
    world = worlds[n % len(worlds)]
    group = state["groups"][state["rotation"]["index"]]["name"]
    return {"title": "Удержать систему " + world["name"], "briefing": "Сохранить подтверждённый контроль Республики над системой к окончанию срока.",
            "formations": "4-я армия. Очередная группа: " + group,
            "goals": [{"kind": "planet_control", "planet": world["id"], "label": "Удержать планету к сроку",
                       "mode": "deadline", "required": True}]}


def feasibility(state, goals, flights):
    """Current facts for the referee; future captures, expenses and rotation stay under their control."""
    from engine import neighbors, paths_for
    from situation import object_control
    routes = paths_for(state, "republic")
    targets = []
    for p in state["planets"]:
        related = [g for g in goals if g["planet"] == p["id"] and g["required"]]
        if not related:
            continue
        prerequisite_count = max((g.get("stage", 0) for g in related), default=0)
        previous = [p["stages"][i]["name"] for i in range(prerequisite_count) if object_control(p, i) != "republic"]
        if prerequisite_count >= 2 and not p["handedOver"] and p["owner"] != "republic":
            previous.append("Передача фронта 4-й армии")
        accessible = p["id"] in routes or any(n in routes for n in neighbors(state, p["id"]))
        targets.append({"planet": p["id"], "defense": p["defense"], "routeAvailable": accessible,
                        "prerequisites": previous})
    return {"flights": flights, "treasuryOR": state["treasury"]["republic"],
            "nextGroup": state["groups"][state["rotation"]["index"]]["name"], "targets": targets}


def project(state, out, staff, when):
    out["flightCalendar"] = deepcopy(calendar(state))
    visible = []
    for order in state.get("majorOrders", []):
        if not staff and not order.get("publishedAt"):
            continue
        item = {k: deepcopy(v) for k, v in order.items() if not k.startswith("_")}
        if staff and "_review" in order:
            item["review"] = order["_review"]
        if not staff:
            item["history"] = [h for h in item["history"] if instant(h["at"]) >= instant(order["publishedAt"])
                               and h["text"] not in ("Создан черновик.", "Условия черновика обновлены.")]
        for goal in item["goals"]:
            goal.pop("_broken", None)
        item["remainingFlights"] = (0 if item["status"] in FINAL else flight_count(calendar(state), when, instant(item["deadline"])))
        if staff and item["status"] == "draft":
            item["feasibility"] = feasibility(state, item["goals"], item["remainingFlights"])
            for G in item["goals"]:
                G["currentlyMet"] = False if G["kind"] in ("operation", "mission") else goal_met(state, G, when)
        visible.append(item)
    out["majorOrders"] = visible
    if staff and not any(o["status"] in ("draft", "active") for o in visible) and not state.get("ended"):
        out["orderSuggestion"] = suggestion(state)
