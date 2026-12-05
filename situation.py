"""Player-facing territorial intelligence, separate from economic ownership.

A report can mark the limits of confirmed control, but it cannot award a
territory to a faction. Captures still pass through the campaign engine.
"""

SIDES = ("republic", "cis")
REPORT_STATES = {
    "auto": "По подтверждённому учёту", "contested": "Оспариваемая территория",
    "unheld": "Не удерживается", "unknown": "Нет подтверждённых данных",
}
LABELS = {**REPORT_STATES, "republic": "Удерживается Республикой", "cis": "Под контролем КНС", "neutral":"Нейтральная независимая планета"}
TYPES = {
    "kamino": ("Орбита", "Посадочная площадка", "Учебная база", "Лаборатории"),
    "rishi": ("Орбита", "Станция наблюдения", "Транспортный узел"),
    "rothana": ("Верфи", "Посадочная площадка", "Цеха", "Промышленный комплекс"),
    "ukio": ("Орбита и перевозки", "Логистический комплекс", "Поселение"),
    "molavar": ("Орбитальная станция", "Космопорт", "Навигационный комплекс"),
    "rodia": ("Рубеж высадки", "Космопорт", "Правительственный комплекс"),
    "christophsis": ("Орбитальный рубеж", "Плацдарм", "Щитовой комплекс", "Штаб"),
    "ryloth": ("Орбитальный рубеж", "Артиллерийская позиция", "Транспортные пути", "Город"),
    "hypori": ("Орбита", "Плацдарм", "Завод", "Командный комплекс"),
    "geonosis": ("Орбитальный рубеж", "Зона высадки", "Оборонительный комплекс", "Завод", "Центр управления"),
}


def object_control(planet, index):
    obj = planet["stages"][index]
    reported = obj.get("reportedControl")
    return reported or (obj["owner"] if obj.get("owner") in SIDES else "unknown")


def planet_control(planet):
    if planet.get("isNeutral"):
        return "neutral"
    if planet.get("reportedControl"):
        return planet["reportedControl"]
    owner = planet.get("owner")
    controls = {object_control(planet, i) for i in range(len(planet["stages"]))}
    if "contested" in controls or all(side in controls for side in SIDES):
        return "contested"
    if controls and controls <= {"unheld", "unknown"}:
        return "unheld" if controls == {"unheld"} else "unknown"
    if owner not in SIDES:
        return "unknown"
    if any(side in controls and side != owner for side in SIDES):
        return "contested"
    return owner


def set_situation(state, action, add_entry):
    from engine import find, number, require, word

    p = find(state["planets"], action.get("planet"), "Планета")
    code = action.get("control")
    require(isinstance(code, str) and code in REPORT_STATES, "Укажите допустимый статус донесения")
    reason = word(action.get("reason"), limit=700)
    require(reason, "Запишите подтверждённую публичную сводку")
    index = action.get("stage")
    target = p if index is None else p["stages"][number(index, 0, len(p["stages"]) - 1, "Объект")]
    if code == "auto":
        target.pop("reportedControl", None)
    else:
        target["reportedControl"] = code
    status = planet_control(p) if index is None else object_control(p, index)
    subject = p["name"] if index is None else p["name"] + " · " + target["name"]
    add_entry(state, "situation", subject + " · " + LABELS[status] + " — " + reason, ref=p["id"])
    target["lastReport"] = {"text": reason, "time": state["history"][-1]["time"]}


def reconcile(before, after, action):
    """New territorial confirmations supersede old reports for that territory."""
    old_by_id = {p["id"]: p for p in before["planets"]}
    resolved = None
    if action["type"] == "finish_operation":
        op = next((o for o in after["operations"] if o["id"] == action["id"]), None)
        if op and op.get("achieved") and op.get("stage") is not None:
            resolved = (op["planet"], op["stage"])
    for p in after["planets"]:
        old = old_by_id.get(p["id"],p)
        if old.get("owner") != p.get("owner"):
            p.pop("reportedControl", None)
            p.pop("lastReport", None)
        for i, (prev, obj) in enumerate(zip(old["stages"], p["stages"])):
            explicitly_set = (action["type"] == "set_object" and action.get("owner") in SIDES
                              and action["planet"] == p["id"] and action.get("stage") == i)
            if prev.get("owner") != obj.get("owner") or resolved == (p["id"], i) or explicitly_set:
                obj.pop("reportedControl", None)
                obj.pop("lastReport", None)
    # Keep public chronology indexed by planet, with no new public entries for
    # private drafts or undisclosed enemy initiatives.
    if action["type"] == "set_route":
        relevant = [action["a"], action["b"]]
    else:
        op = next((o for o in after["operations"] if o["id"] == action.get("id")), None)
        init = next((o for o in after["initiative"] if o["id"] == action.get("id")), None)
        pid = action.get("planet") or (op or init or {}).get("planet")
        relevant = [pid] if pid in old_by_id else []
    if relevant:
        for entry in after["history"][len(before["history"]):]:
            if not entry.get("private"):
                entry["planetIds"] = relevant


def project(out):
    """Only decorate an already role-filtered response, never persisted state."""
    for planet in out["planets"]:
        planet["control"] = planet_control(planet)
        planet["controlLabel"] = LABELS[planet["control"]]
        types = TYPES.get(planet["id"], ())
        for i, obj in enumerate(planet["stages"]):
            obj["control"] = object_control(planet, i)
            obj["controlLabel"] = LABELS[obj["control"]]
            obj["typeLabel"] = types[i] if i < len(types) else "Стратегический объект"
