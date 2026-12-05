"""LEAD-036 §34.11: one paid, physically assembled CIS reserve family.

Commerce owns OR and delivery; industry owns work and the material ledger.
This module owns only the reserve's fixed template, family limit and lifecycle.
The formation/integrity registries remain authoritative for real combat losses.
"""
from copy import deepcopy
from datetime import timedelta
from math import isfinite

import access

RULE = "LEAD-036 / §34.11"
TARIFF = "v3.0-2026-12-02"
PROFILE = "reserve_infantry"
CATEGORIES = {"reserve"}
CATALOG_DEFS = {
    "reserve_army": dict(title="Резервная армия КНС", category="reserve", prices={"cis": 6},
        hours=12, durationType="service", effect="Одна резервная семья P12/H20; первая наземная операция включена."),
    "reserve_restore": dict(title="Пересборка уцелевшей резервной армии", category="reserve", prices={"cis": 4},
        hours=24, durationType="service", effect="Живая целая семья на своём наземном ремонтном хабе; прежний ID, максимум P12/H20."),
}
SKUS = CATALOG_DEFS
FINAL = {"destroyed", "closed", "cancelled", "lost"}
ORDER_FINAL = {"cancelled", "lost", "withdrawn", "completed", "expired"}
JOB_FINAL = {"cancelled", "lost", "completed", "closed"}
INCOMPATIBLE = {"transit", "battle", "combat", "destroyed", "closed", "unplaced", "retreat", "encircled"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def clock(at=None):
    if at is None:
        import orders
        at = orders.clock()
    value = access.stamp(at)
    check(value is not None, "Нужно действительное время кампании.")
    return value


def _text(value, label):
    check(isinstance(value, str) and 0 < len(value.strip()) <= 500, "Подтвердите поле «"+label+"».")
    return value.strip()


def _number(value):
    check(type(value) in (int, float) and isfinite(value) and value >= 0, "Нужно конечное неотрицательное число.")
    return float(value)


def _data(state):
    data = state.setdefault("reserve", {})
    data.setdefault("schema", 1)
    data.setdefault("rule", RULE)
    for key in ("families", "factories", "jobs"):
        data.setdefault(key, {})
    data.setdefault("audit", [])
    data.setdefault("lastFinalAt", None)
    return data


def ensure(state, fresh=False, at=None):
    data = _data(state)
    data.setdefault("initializedAt", clock(at).isoformat())
    # No free starting reserve, factory, purchase, healed H or reset cooldown.
    return data


def _audit(state, at, verb, ident, **fields):
    _data(state)["audit"].append(dict(at=clock(at).isoformat(), action=verb, ref=ident, **fields))


def _world(state, planet):
    row = next((p for p in state.get("planets", []) if p.get("id") == planet), None)
    check(row is not None, "Фактическая планета не найдена.")
    return row


def _order(state, ident):
    return next((o for o in state.get("commerce", {}).get("orders", []) if o.get("id") == ident), None)


def family_id(state, unit_id):
    data = state.get("reserve", {})
    family = state.get("formations", {}).get("units", {}).get(unit_id, {}).get("family", unit_id)
    return family if family in data.get("families", {}) else None


def is_reserve(state, unit_id):
    return family_id(state, unit_id) is not None


def _members(state, ident):
    family = state.get("formations", {}).get("families", {}).get(ident)
    if not family:
        return []
    return list(family.get("children", [])) if family.get("split") else [ident]


def _health(state, ident):
    """Unknown integrity is not silently treated as a final loss."""
    members = _members(state, ident)
    if not members:
        return None
    result = 0
    for uid in members:
        unit = state.get("formations", {}).get("units", {}).get(uid, {})
        rows = unit.get("healthComponents", [])
        if not rows or any(row.get("health") is None for row in rows):
            return None
        result += sum(_number(row["health"]) for row in rows)
    return result


def _finalize(state, ident, status, at, reason):
    data = _data(state)
    record = data["families"][ident]
    if record.get("finalAt"):
        return
    when = clock(at)
    record.update(status=status, finalAt=when.isoformat(), finalReason=reason)
    previous = access.stamp(data.get("lastFinalAt"))
    if previous is None or when > previous:
        data["lastFinalAt"] = when.isoformat()
    physical = state.get("council", {}).get("units", {})
    formations = state.get("formations", {})
    for uid in [ident, *_members(state, ident)]:
        if uid in physical:
            physical[uid].update(status="destroyed" if status in {"destroyed", "lost"} else "closed", available=False)
        if status in {"closed", "cancelled"} and uid in formations.get("units", {}):
            formations["units"][uid]["closed"] = True
    _audit(state, when, "finalize", ident, status=status, reason=reason)


def settle(state, at=None):
    """Synchronize actual final losses; never advance work a second time."""
    at = clock(at)
    data = ensure(state, at=at)
    for ident, record in data["families"].items():
        if record.get("finalAt") or record.get("status") in FINAL:
            continue
        health = _health(state, ident)
        if health is not None and health <= 0:
            _finalize(state, ident, "destroyed", at, "Подтверждена окончательная утрата всех реальных частей семьи.")
            for job in data["jobs"].values():
                if job.get("spec", {}).get("family") == ident and job.get("status") not in JOB_FINAL:
                    import industry
                    industry._release_shift(state, job, at)
                    job.update(status="lost", workRate=0, stoppedAt=at.isoformat(), pauseReason="Резервная семья уничтожена.")
                    order = _order(state, job["id"])
                    if order:
                        order.update(status="lost", lostAt=at.isoformat())
    return state


def next_deadline(state, at=None):
    at = clock(at)
    final = access.stamp(state.get("reserve", {}).get("lastFinalAt"))
    end = final + timedelta(hours=24) if final else None
    # All real work deadlines are emitted by industry's one material engine.
    return end if end and end > at else None


def guard_enhancement(state, unit_id, powerDelta=0, slots=0, **kwargs):
    if is_reserve(state, unit_id):
        check(_number(powerDelta) == 0 and slots == 0,
              "Резервная армия не принимает обычные усиления, заводские партии или дополнительные слоты.")


def guard_transfer(state, source, target):
    source_family, target_family = family_id(state, source), family_id(state, target)
    check(not (source_family or target_family) or source_family == target_family,
          "Резерв не передаёт и не принимает P, H, дроидов или технику других семей.")


def guard_repair(state, unit_id, *args, **kwargs):
    check(not is_reserve(state, unit_id),
          "Резервную армию восстанавливает только её оплаченная пересборка целой уцелевшей семьи за 4 ОР / 24 ч.")


def guard_configure(state, unit_id, action):
    ident = family_id(state, unit_id)
    if not ident:
        # A foreign family must not import reserve-origin components by a new label.
        origins = state.get("formations", {}).get("componentOrigins", {})
        for row in action.get("roster", []):
            check(origins.get(row.get("id")) not in state.get("reserve", {}).get("families", {}),
                  "Физический состав резервной семьи не передаётся другому соединению через настройку.")
        return
    record = state["reserve"]["families"][ident]
    check(not record.get("finalAt"), "Окончательно закрытая или уничтоженная резервная семья не восстанавливается настройкой.")
    unit = state.get("formations", {}).get("units", {}).get(unit_id, {})
    if "profile" in action:
        check(action["profile"] == PROFILE, "У резервной лёгкой пехоты нет 15-процентного профильного бонуса или смены типа.")
    if "maxPower" in action:
        check(_number(action["maxPower"]) == 12, "Pmax одной резервной семьи фиксирован: 12.")
    expected_hmax = 20 if unit_id == ident else 10
    if "maxHealth" in action:
        check(_number(action["maxHealth"]) == expected_hmax, "Исходный Hmax резерва — 20, его собственных половин — 10.")
    if "power" in action:
        current = unit.get("basePower")
        check(current is not None and _number(action["power"]) <= _number(current),
              "P резервной семьи увеличивается только завершённой оплаченной пересборкой.")
    if "roster" in action:
        allowed = {r["id"] for r in unit.get("roster", [])}
        check(all(r.get("id") in allowed for r in action["roster"]),
              "Новый состав резерва требует его отдельной пересборки; произвольные доноры запрещены.")


def guard_daily_quota(state, at, omit=None, *, planning=False):
    from commerce import _day, _in_order_day
    day = _day(state, clock(at), planning=planning)
    for order in state.get("commerce", {}).get("orders", []):
        if order.get("id") == omit or order.get("side") != "cis":
            continue
        if order.get("category") != "group" and order.get("sku") not in CATALOG_DEFS:
            continue
        when = access.stamp(order.get("paidAt") or order.get("createdAt"))
        if "day" not in order and when:
            order = {**order, "day": _day(state, when, planning=True)}
        check(not (_in_order_day(order, day) and (order.get("paidAt") or order.get("status") == "reserved")),
              "Одна новая покупная группа КНС за общие 24 часа: выпуск и пересборка резерва используют ту же квоту.")


def _guard_limit(state, at, omit=None):
    data = _data(state)
    check(not any(not row.get("finalAt") and row.get("status") not in FINAL
                  and row.get("originOrder") != omit for row in data["families"].values()),
          "У КНС уже есть одна активная или заказанная резервная семья, включая части и окружённые остатки.")
    check(not any(o.get("sku") == "reserve_army" and o.get("id") != omit
                  and o.get("status") not in ORDER_FINAL | {"quoted", "draft"}
                  for o in state.get("commerce", {}).get("orders", [])),
          "Резервная семья уже заказана или зарезервирована.")
    final = access.stamp(data.get("lastFinalAt"))
    check(final is None or at >= final+timedelta(hours=24),
          "Новый резерв можно заказать через 24 часа после окончательной утраты или законного закрытия семьи.")


def _factory_reason(state, ident, planet, at):
    factory = _data(state)["factories"].get(ident)
    if not factory or factory.get("planet") != planet or factory.get("side") != "cis":
        return "Нужен подтверждённый реальный собственный дроидный завод."
    world = _world(state, planet)
    if world.get("owner") != "cis":
        return "Утрачен фактический контроль планеты завода."
    index = factory.get("stage")
    stages = world.get("stages", [])
    if type(index) is not int or not 0 <= index < len(stages):
        return "Фактический завод не связан с существующим объектом карты."
    node = stages[index]
    if node.get("owner") != "cis" or node.get("working") is not True or node.get("destroyed"):
        return "Собственный завод захвачен, уничтожен или не работает."
    if node.get("powered") is False or factory.get("powered") is not True:
        return "Нет действующего питания реальной производственной позиции."
    if not all(factory.get(k) is True for k in ("controlled", "accessible", "operational")):
        return "Производственная позиция или местный доступ не работают."
    if not factory.get("physicalIds"):
        return "Фактическая производственная линия не подтверждена."
    import installations
    if factory.get("inBattle") or installations._battle(state, planet, factory.get("sector")):
        return "Бой на производственной площадке препятствует сборке."
    return None


def _whole_reason(state, ident, planet=None, allow_repair=False):
    data = _data(state)
    row = data["families"].get(ident)
    family = state.get("formations", {}).get("families", {}).get(ident)
    if not row or row.get("finalAt") or row.get("status") in FINAL or not family:
        return "Нужна реальная уцелевшая резервная семья."
    if family.get("split"):
        return "Резерв разделён: до фактического объединения пересборка и закрытие запрещены."
    health = _health(state, ident)
    if health is None or health <= 0:
        return "Уничтоженное или неподтверждённое соединение не восстанавливается."
    physical = state.get("council", {}).get("units", {}).get(ident, {})
    if physical.get("status") in INCOMPATIBLE or physical.get("inBattle") or physical.get("encircled"):
        return "Семья должна реально выйти из боя/окружения и прибыть на свою базу; маршрут не подменяется кнопкой."
    if not allow_repair and physical.get("status") in {"repair", "repairing"}:
        return "Семья занята действующей пересборкой."
    if planet and physical.get("planet") != planet:
        return "Семья ещё не прибыла в фактическую позицию своего ремонтного хаба."
    return None


def _hub_reason(state, spec, at):
    hub = state.get("industry", {}).get("hubs", {}).get(spec.get("hub"))
    if not hub or hub.get("side") != "cis" or hub.get("planet") != spec.get("planet"):
        return "Нужен собственный реальный наземный ремонтный хаб."
    if hub.get("operational") is not True or hub.get("status") != "ready" or hub.get("accessible") is False:
        return "Наземный ремонтный хаб не работает или недоступен."
    if spec.get("groundPosition") not in hub.get("groundPositions", []):
        return "Нужна существующая наземная ремонтная позиция этого хаба."
    world = _world(state, spec["planet"])
    if world.get("owner") != "cis":
        return "Планета ремонтного хаба больше не принадлежит КНС."
    if hub.get("powered") is False or hub.get("groundPowered") is False:
        return "Нет питания наземной ремонтной позиции."
    for node in world.get("stages", []):
        if node.get("kind") in {"energy", "power"} and (node.get("working") is not True or node.get("destroyed")):
            return "Реальный основной энергетический узел не работает."
    import installations
    if hub.get("inBattle") or installations._battle(state, spec["planet"], hub.get("sector")):
        return "Бой на наземной ремонтной площадке приостанавливает работу."
    return None


def work_condition(state, job, at=None):
    at = clock(at)
    spec = job["spec"]
    family = _data(state)["families"].get(spec.get("family"), {})
    if family.get("finalAt"):
        return "Резервная семья окончательно закрыта или уничтожена."
    if spec["kind"] == "reserve_build":
        return _factory_reason(state, spec["factory"], spec["planet"], at)
    reason = _whole_reason(state, spec["family"], spec["planet"], allow_repair=True)
    return reason or _hub_reason(state, spec, at)


def quote_order(state, item, side, role, actor, rights, at=None, *, planning=False):
    at = clock(at)
    ensure(state, at=at)
    definition = CATALOG_DEFS.get(item.get("sku"))
    check(definition is not None, "Нет такой покупки резервной армии.")
    p = access.principal(role, actor, rights)
    check(side == "cis" and (p["admin"] or p["cisCommander"]),
          "Резервную армию КНС заказывает только KC через свой командирский магазин либо A.")
    old_spec = item.get("jobSpec", {})
    get = lambda key: item.get(key, old_spec.get(key))
    planet = _text(get("planet"), "планета реальной работы")
    check(_world(state, planet).get("owner") == "cis", "Нужна собственная планета КНС.")
    omit = item.get("orderId") or item.get("id")
    guard_daily_quota(state, at, omit, planning=planning)
    spec = dict(kind="reserve_build" if item["sku"] == "reserve_army" else "reserve_restore",
                planet=planet, side="cis", price=definition["prices"]["cis"], hours=definition["hours"],
                rule=RULE, tariffVersion=TARIFF)
    if item["sku"] == "reserve_army":
        _guard_limit(state, at, omit)
        spec["factory"] = _text(get("factory"), "реальный завод")
        reason = _factory_reason(state, spec["factory"], planet, at)
        check(not reason, reason)
        composition = {"light_droid_reserve_family": 1}
        recipient = "new_reserve_army"
    else:
        ident = family_id(state, get("family") or get("recipient") or get("unit"))
        check(ident is not None, "Выберите существующую резервную семью.")
        spec.update(family=ident, hub=_text(get("hub"), "ремонтный хаб"),
                    groundPosition=_text(get("groundPosition"), "наземная ремонтная позиция"))
        reason = _whole_reason(state, ident, planet) or _hub_reason(state, spec, at)
        check(not reason, reason)
        unit = state["formations"]["units"][ident]
        check(_health(state, ident) < 20 or unit.get("basePower", 0) < 12,
              "Целая исправная резервная семья уже имеет свой максимальный состав.")
        check(not any(o.get("sku") == "reserve_restore" and o.get("id") != omit
                      and o.get("jobSpec", {}).get("family") == ident and o.get("status") not in ORDER_FINAL | {"quoted"}
                      for o in state.get("commerce", {}).get("orders", [])), "Эта семья уже заказала свою единственную пересборку.")
        composition = {"reserve_reassembly_material": 1}
        recipient = ident
    import commerce
    route = commerce._route(state, get("route"), "cis", get("source"), planet, local_ground=True)
    if route["source"] != route["destination"]:
        import strategy
        strategy.validate_commerce_route(state, route, "cis", at)
    component = dict(recipient=recipient, powerDelta=0, slots=0, composition=deepcopy(composition),
                     route=route["id"], durationHours=route["durationHours"], source=route["source"],
                     destination=planet, transport=route["transport"])
    return dict(jobSpec=spec, price=spec["price"], basePrice=spec["price"], durationHours=spec["hours"],
                planet=planet, recipient=recipient, components=[component], composition=composition,
                powerDelta=0, slots=0, rule=RULE, tariffVersion=TARIFF, discount=None)


def prepare_order(state, order, action, at=None):
    at = clock(at)
    check(order.get("paidAt"), "Физический материал выделяется после оплаты из общей казны.")
    if order.get("deliveryManifest"):
        return
    note = _text(action.get("reason"), "реальный состав и материалы")
    raw = action.get("physicalIds")
    check(isinstance(raw, dict), "Нужны реальные физические ID каждой части поставки.")
    import installations
    used = installations._physical_ids(state)
    for other in state.get("commerce", {}).get("orders", []):
        if other.get("id") != order["id"]:
            for part in other.get("components", []):
                used.update(part.get("physicalIds", []))
    physical = []
    assignments = []
    for part in order.get("components", []):
        ids = raw.get(part["id"], [])
        minimum = 2 if order["sku"] == "reserve_army" else 1
        check(isinstance(ids, list) and len(ids) >= minimum and all(isinstance(x, str) and x for x in ids)
              and len(ids) == len(set(ids)), "Подтвердите отдельные реальные комплекты материала; для армии — обе доли лёгкой пехоты.")
        check(not set(ids).intersection(used), "Этот физический комплект уже используется другим подразделением или заказом.")
        used.update(ids)
        physical.extend(ids)
        assignments.append((part, ids))
    check(physical, "Нет реальных материалов для резервной семьи.")
    for part, ids in assignments:
        part["physicalIds"] = list(ids)
    order["deliveryManifest"] = dict(physicalIds=physical, materials=note, confirmedAt=at.isoformat())


def start_order(state, order, at=None):
    at = clock(at)
    data = ensure(state, at=at)
    if order["id"] in data["jobs"]:
        return data["jobs"][order["id"]]
    check(order.get("paidAt") and order.get("arrivedAt") and order.get("deliveryManifest") and order.get("jobSpec"),
          "Сборка требует оплаченного заказа, реального материала и завершённой доставки.")
    spec = deepcopy(order["jobSpec"])
    if spec["kind"] == "reserve_build":
        _guard_limit(state, at, order["id"])
        ident = "cis-reserve:" + order["id"]
        check(ident not in data["families"] and ident not in state.get("formations", {}).get("families", {}),
              "ID резервной семьи уже существует; нельзя воскресить старый выпуск.")
        spec["family"] = ident
    else:
        ident = spec["family"]
    job = dict(id=order["id"], purchase=order["id"], side="cis", spec=spec, status="queued",
               startedAt=at.isoformat(), lastWorkAt=at.isoformat(), workSeconds=0,
               requiredSeconds=spec["hours"]*3600, price=order["price"], paidAt=order["paidAt"],
               physicalIds=deepcopy(order["deliveryManifest"]["physicalIds"]), rule=RULE, tariffVersion=TARIFF)
    reason = work_condition(state, job, at)
    check(not reason, reason)
    if spec["kind"] == "reserve_build":
        data["families"][ident] = dict(id=ident, side="cis", status="assembling", originOrder=order["id"],
            createdAt=at.isoformat(), basePlanet=spec["planet"], factory=spec["factory"], firstOperation=None,
            reserveArmy=True, maxPower=12, maxHealth=20, profile=PROFILE, history=[])
        queue = "factory:" + spec["factory"]
    else:
        physical = state["council"]["units"][ident]
        job["previousPhysical"] = {key: deepcopy(physical.get(key)) for key in ("status", "available", "task")}
        physical.update(status="repair", available=False, task="Оплаченная пересборка резервной армии")
        data["families"][ident]["status"] = "repairing"
        queue = "repair:" + spec["hub"] + ":" + spec["groundPosition"]
    data["jobs"][job["id"]] = job
    import industry
    industry.register_work(state, job, queue=queue, kind=spec["kind"], accelerated=True, engineer=False,
                           at=at, source="reserve")
    order.update(status="queued", workStartedAt=at.isoformat(), workSeconds=0)
    _audit(state, at, "start", ident, order=order["id"], kind=spec["kind"])
    industry.open_work(state, at)
    return job


def _materialize(state, job, at):
    import formations
    import integrity
    data = formations.ensure(state)
    spec = job["spec"]
    ident = spec["family"]
    record = _data(state)["families"][ident]
    cohort_ids = record.setdefault("cohortIds", [ident+":light-a", ident+":light-b"])
    existing = data["families"].get(ident)
    check(spec["kind"] == "reserve_restore" or existing is None, "Нельзя создать вторую копию уже существующей армии.")
    if not existing:
        data["families"][ident] = dict(id=ident, name="Резервная армия КНС", side="cis", kind="army",
            maxPower=12, split=False, children=[], generation=0, reserveArmy=True, profile=PROFILE,
            originOrder=record["originOrder"], fixedTemplate="P12/H20")
    roster = [dict(id=cid, power=6) for cid in cohort_ids]
    old = data["units"].get(ident, {})
    health = [dict(id=ident+":health:"+str(i+1), power=6, health=10, maxHealth=10, physicalIds=[cid])
              for i, cid in enumerate(cohort_ids)]
    data["units"][ident] = {**old, "id": ident, "family": ident, "basePower": 12, "roster": roster,
        "rosterVerified": True, "closed": False, "profile": PROFILE, "reserveArmy": True,
        "retreatLocked": False, "healthComponents": health,
        "integrityPowerSnapshot": {cid: 6 for cid in cohort_ids}}
    integrity._summary(data["units"][ident])
    for cid in [*cohort_ids, *job["physicalIds"]]:
        data["componentOrigins"].setdefault(cid, ident)
    physical = state.setdefault("council", {}).setdefault("units", {})
    previous = physical.get(ident, {})
    physical[ident] = {**previous, "id": ident, "name": "Резервная армия КНС", "side": "cis", "kind": "army",
        "planet": spec["planet"], "status": "ready", "available": True, "supplied": True,
        "profile": PROFILE, "reserveArmy": True, "at": at.isoformat(), "objective": None,
        "task": "Готова после реальной сборки" if not existing else "Пересборка завершена на своей базе",
        "action": None, "inBattle": False, "retreatLocked": False}
    physical[ident].setdefault("lastSlot", None)
    record.update(status="active", completedAt=at.isoformat())
    record["history"].append(dict(kind=spec["kind"], order=job["id"], at=at.isoformat(),
                                  materialIds=deepcopy(job["physicalIds"])))


def complete_material_work(state, job, at=None):
    at = clock(at)
    if job.get("status") == "completed":
        return
    check(job.get("status") not in JOB_FINAL, "Закрытая работа не создаёт новую резервную семью.")
    check(job.get("workSeconds", 0) >= job["requiredSeconds"]-1e-6,
          "Требуемые фактические рабочие часы ещё не выполнены.")
    reason = work_condition(state, job, at)
    check(not reason, reason)
    _materialize(state, job, at)
    import industry
    industry._release_shift(state, job, at)
    job.update(status="completed", completedAt=at.isoformat(), workRate=0)
    order = _order(state, job["id"])
    if order:
        order.update(status="completed", completedAt=at.isoformat())
        for component in order.get("components", []):
            component.update(status="completed", completedAt=at.isoformat())
    _audit(state, at, "complete", job["spec"]["family"], order=job["id"])


def complete_order(state, order, at=None, reason=None):
    at = clock(at)
    job = _data(state)["jobs"].get(order["id"])
    check(job is not None, "Нет реальной оплаченной работы резервной армии.")
    if job.get("status") == "completed":
        return
    import industry
    if not state.get("industry", {}).get("processing"):
        industry.close_work(state, at)
    if job.get("status") != "completed":
        complete_material_work(state, job, at)


def resume_order(state, order, at=None):
    at = clock(at)
    job = _data(state)["jobs"].get(order["id"])
    check(job is not None and job.get("status") in {"paused", "queued"}, "Нет приостановленной сборки или пересборки.")
    reason = work_condition(state, job, at)
    check(not reason, reason)
    job.pop("manualPause", None)
    import industry
    industry.open_work(state, at)


def cancel_order(state, order, at=None, reason=None):
    at = clock(at)
    _text(reason, "причина фактического закрытия работ")
    job = _data(state)["jobs"].get(order["id"])
    if not job:
        if order.get("sku") not in CATALOG_DEFS:
            return False
        if order.get("status") == "cancelled":
            return True
        check(order.get("status") not in ORDER_FINAL, "Завершённый или утраченный результат не отменяется задним числом.")
        # A confirmed order already occupies the one family allowance. Closing
        # it while materials are being prepared must not provide a second slot
        # before the same 24-hour cooldown. The manifest remains in the order.
        if order["sku"] == "reserve_army":
            ident = "cis-reserve:" + order["id"]
            _data(state)["families"].setdefault(ident, dict(id=ident, side="cis", status="ordered",
                originOrder=order["id"], createdAt=order.get("createdAt", order.get("paidAt", at.isoformat())),
                basePlanet=order.get("jobSpec", {}).get("planet"), reserveArmy=True,
                maxPower=12, maxHealth=20, profile=PROFILE, firstOperation=None, history=[]))
            _finalize(state, ident, "cancelled", at, reason)
        order.update(status="cancelled", cancelledAt=at.isoformat(), refund=0, reason=reason)
        for component in order.get("components", []):
            component.update(status="cancelled", removedAt=at.isoformat())
        _audit(state, at, "cancel_before_work", order["id"], reason=reason)
        return True
    if job.get("status") == "cancelled":
        return True
    import industry
    industry.close_work(state, at)
    check(job.get("status") not in JOB_FINAL, "Выполненный результат нельзя отменить задним числом.")
    industry._release_shift(state, job, at)
    job.update(status="cancelled", workRate=0, cancelledAt=at.isoformat(), result=reason)
    ident = job["spec"]["family"]
    if job["spec"]["kind"] == "reserve_build":
        _finalize(state, ident, "cancelled", at, reason)
    else:
        record = _data(state)["families"][ident]
        record["status"] = "active"
        physical = state.get("council", {}).get("units", {}).get(ident)
        if physical and physical.get("status") == "repair":
            physical.update(job.get("previousPhysical", {}))
    order.update(status="cancelled", cancelledAt=at.isoformat(), refund=0, reason=reason)
    for part in order.get("components", []):
        part.update(status="cancelled", removedAt=at.isoformat())
    _audit(state, at, "cancel", ident, order=job["id"], reason=reason)
    industry.open_work(state, at)
    return True


def first_operation_included(state, unit_id, operation_id=None):
    ident = family_id(state, unit_id)
    if not ident:
        return False
    row = state["reserve"]["families"][ident]
    return not row.get("finalAt") and (row.get("firstOperation") is None or row.get("firstOperation") == operation_id)


def consume_first_operation(state, unit_id, operation_id, at=None):
    operation_id = _text(operation_id, "ID действительной первой наземной операции")
    if not first_operation_included(state, unit_id, operation_id):
        return False
    ident = family_id(state, unit_id)
    row = state["reserve"]["families"][ident]
    if row.get("firstOperation") is None:
        row.update(firstOperation=operation_id, firstOperationAt=clock(at).isoformat())
        _audit(state, clock(at), "included_ground_operation", ident, operation=operation_id)
    return True


def _configure_factory(state, action, at, actor):
    raw = action.get("record")
    check(isinstance(raw, dict), "Нужен фактический паспорт существующего завода.")
    ident = _text(raw.get("id"), "ID завода")
    note = _text(action.get("reason"), "подтверждение фактов")
    previous = _data(state)["factories"].get(ident, {})
    row = {**deepcopy(previous), **deepcopy(raw)}
    world = _world(state, row.get("planet"))
    check(row.get("side") == "cis", "Этот паспорт относится к реальному заводу КНС.")
    check(type(row.get("stage")) is int and 0 <= row["stage"] < len(world.get("stages", [])),
          "Привяжите завод к фактическому существующему объекту карты.")
    for key in ("sector", "position"):
        _text(row.get(key), key)
    for key in ("controlled", "accessible", "powered", "operational"):
        check(type(row.get(key)) is bool, "Подтвердите фактическое поле "+key+".")
    ids = row.get("physicalIds")
    check(isinstance(ids, list) and ids and all(isinstance(x, str) and x for x in ids) and len(set(ids)) == len(ids),
          "Нужны реальные уникальные ID производственного оборудования.")
    if previous:
        check(all(row.get(k) == previous.get(k) for k in ("planet", "stage", "physicalIds")),
              "Паспорт не переносит завод и не копирует его линию на другой мир.")
    used = {uid for key, other in _data(state)["factories"].items() if key != ident for uid in other.get("physicalIds", [])}
    check(not used.intersection(ids), "Одна реальная линия не получает две производственные позиции.")
    row.update(confirmedAt=at.isoformat(), confirmedBy=actor, reason=note)
    _data(state)["factories"][ident] = row
    _audit(state, at, "configure_factory", ident, actor=actor, reason=note)


def _close_family(state, action, at):
    ident = family_id(state, action.get("family") or action.get("unit"))
    check(ident is not None, "Резервная семья не найдена.")
    row = _data(state)["families"][ident]
    if row.get("status") == "closed":
        return
    reason = _whole_reason(state, ident)
    check(not reason, reason)
    physical = state["council"]["units"][ident]
    planet = physical.get("planet")
    check(_world(state, planet).get("owner") == "cis", "Нужно фактическое возвращение на свою базу.")
    hubs = state.get("industry", {}).get("hubs", {}).values()
    real_base = any(h.get("planet") == planet and h.get("side") == "cis" and h.get("operational") is True for h in hubs)
    real_base |= any(f.get("planet") == planet and not _factory_reason(state, f["id"], planet, at)
                     for f in _data(state)["factories"].values())
    check(real_base, "Возвращение требуется на собственную реальную базу, не произвольную метку планеты.")
    check(not any(j.get("spec", {}).get("family") == ident and j.get("status") not in JOB_FINAL
                  for j in _data(state)["jobs"].values()), "Сначала закройте действующую оплаченную работу семьи.")
    _finalize(state, ident, "closed", at, _text(action.get("reason"), "фактический возврат и закрытие семьи"))


def apply(state, action, role, actor=None, rights=None, at=None):
    if not isinstance(action, dict) or not str(action.get("type", "")).startswith("reserve_"):
        return False
    at = clock(at)
    p = access.principal(role, actor, rights)
    check(p["admin"], "Фактический завод, закрытие и результаты работы подтверждает отдельное полномочие A.")
    work = deepcopy(state)
    ensure(work, at=at)
    import industry
    industry.close_work(work, at)
    settle(work, at)
    verb = action["type"]
    if verb == "reserve_configure_factory":
        _configure_factory(work, action, at, actor)
    elif verb == "reserve_close":
        _close_family(work, action, at)
    elif verb in {"reserve_complete", "reserve_resume", "reserve_cancel"}:
        order = _order(work, action.get("id"))
        check(order is not None and order.get("sku") in CATALOG_DEFS, "Нужен связанный заказ резервной армии.")
        if verb == "reserve_complete":
            complete_order(work, order, at, action.get("reason"))
        elif verb == "reserve_resume":
            resume_order(work, order, at)
        else:
            cancel_order(work, order, at, action.get("reason"))
    else:
        raise ValueError("Неизвестное действие резервной армии.")
    industry.open_work(work, at)
    state.clear()
    state.update(work)
    return True


def project(state, role, actor=None, rights=None, at=None):
    at = clock(at)
    p = access.principal(role, actor, rights)
    allowed = p["admin"] or p["member"] and p["side"] == "cis"
    manage = p["admin"] or p["cisCommander"]
    out = dict(rule=RULE, canManage=bool(manage), canConfirm=p["admin"], families=[], jobs=[], factories=[])
    if not allowed:
        return out
    data = state.get("reserve", {})
    final = access.stamp(data.get("lastFinalAt"))
    out["nextOrderAt"] = (final+timedelta(hours=24)).isoformat() if final else None
    for ident, record in data.get("families", {}).items():
        family = state.get("formations", {}).get("families", {}).get(ident, {})
        physical = state.get("council", {}).get("units", {}).get(ident, {})
        row = {key: deepcopy(record.get(key)) for key in ("id", "side", "status", "createdAt", "completedAt", "finalAt")}
        row.update(planet=physical.get("planet", record.get("basePlanet")), health=_health(state, ident),
                   maxHealth=20, maxPower=12, profile=PROFILE, split=bool(family.get("split")),
                   children=list(family.get("children", [])), firstOperationIncluded=record.get("firstOperation") is None)
        if manage:
            row.update(history=deepcopy(record.get("history", [])), originOrder=record.get("originOrder"))
        out["families"].append(row)
    if manage:
        out["catalog"] = deepcopy(CATALOG_DEFS)
        out["jobs"] = deepcopy(list(data.get("jobs", {}).values()))
        for ident,f in data.get("factories", {}).items():
            try:reason = _factory_reason(state,ident,f.get("planet"),at)
            except ValueError:reason = "В паспорте завода нужно уточнить планету."
            out["factories"].append({**deepcopy(f),"readinessReason":reason,"readyForProduction":reason is None})
    else:
        for job in data.get("jobs", {}).values():
            if job.get("status") == "completed":
                out["jobs"].append({key: deepcopy(job.get(key)) for key in ("id", "status", "completedAt")})
    if p["admin"]:
        out["audit"] = deepcopy(data.get("audit", []))
    return out
