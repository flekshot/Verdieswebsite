"""LEAD-034: separately owned fortifications and paid engineering work.

Money belongs to commerce. This module cannot start a free construction or a
free overhaul: every job is bound to an already paid, actually delivered order.
Standard ground plots are part of the campaign map. Crews, damage and docks
still use confirmed records; site approval does not grant these prerequisites.
"""
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING
from math import ceil, isfinite
from secrets import token_hex

import access

RULE = "LEAD-034"
TARIFF = "v2.8-2026-12-02"
TEMPLATES = {
    "position": dict(title="Укреплённая огневая позиция", prices={"republic": 14, "cis": 21}, hours=24,
                     power=10, maxHealth=10, targetKinds=["ground", "armor"]),
    "artillery": dict(title="Артиллерийская / противотанковая батарея", prices={"republic": 18, "cis": 27}, hours=48,
                      power=20, maxHealth=20, targetKinds=["ground", "armor"]),
    "antiAir": dict(title="Зенитная батарея", prices={"republic": 20, "cis": 30}, hours=48,
                    power=25, maxHealth=15, targetKinds=["air", "transport"]),
    "antiLanding": dict(title="Тяжёлая противодесантная батарея", prices={"republic": 28, "cis": 42}, hours=72,
                        power=30, maxHealth=20, targetKinds=["landing_transport"]),
    "shield": dict(title="Локальный генератор щита", prices={"republic": 24, "cis": 36}, hours=72,
                   power=0, maxHealth=15, targetKinds=["external_artillery", "external_air"]),
}
INFRASTRUCTURE = {
    "warehouse": dict(prices={"republic": 8, "cis": 12}, hours=24),
    "node": dict(prices={"republic": 16, "cis": 24}, hours=48),
    "factory": dict(prices={"republic": 24, "cis": 36}, hours=72),
}
CATEGORIES = {"construction", "installation_repair", "infrastructure", "overhaul"}
FINISHED = {"completed", "cancelled", "lost", "stopped"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def clock(at=None):
    from commerce import clock as current
    return current(at)


def _text(value, label):
    check(isinstance(value, str) and 0 < len(value.strip()) <= 500, "Нужно фактическое поле «"+label+"».")
    return value.strip()


def _num(value, label, positive=False):
    check(type(value) in (int, float) and isfinite(value) and (value > 0 if positive else value >= 0),
          "Нужно подтверждённое число «"+label+"».")
    return value


def _ids(value, label, allow_empty=False):
    check(isinstance(value, list) and (value or allow_empty) and all(isinstance(v, str) and v for v in value)
          and len(value) == len(set(value)), "Нужны разные реальные ID: "+label+".")
    return list(value)


def ensure(state):
    data = state.setdefault("installations", {})
    data.setdefault("schema", 1)
    for key in ("sites", "crews", "objects", "ships", "docks", "jobs"):
        data.setdefault(key, {})
    data.setdefault("audit", [])
    return data


AUTO_SITE_PREFIX = "site:auto:"
SITE_LABELS = {
    "position": "Площадка для укреплённой позиции",
    "artillery": "Площадка для артиллерийской батареи",
    "antiAir": "Площадка для зенитной батареи",
    "antiLanding": "Площадка для противодесантной батареи",
    "shield": "Площадка для генератора щита",
    "economic": "Площадка экономических работ",
    "support": "Инженерная площадка",
    "repair_hub": "Площадка ремонтного хаба",
}
AUTO_SECTOR_PREFIX = "ground:auto:"


def site_record(state, ident):
    if not isinstance(ident, str):
        return None
    if not ident.startswith(AUTO_SITE_PREFIX):
        return ensure(state)["sites"].get(ident)
    parts = ident[len(AUTO_SITE_PREFIX):].rsplit(":", 1)
    if len(parts) != 2 or parts[1] not in SITE_LABELS:
        return None
    planet, kind = parts
    world = next((w for w in state.get("planets", []) if w["id"] == planet), None)
    if world is None:
        return None
    # Stable, derived map plots: no duplicate objects or stale faction grants
    # when reading old saves, capturing a planet, or resetting a campaign.
    controlled = world.get("owner") in access.SIDES
    position = SITE_LABELS[kind]
    return dict(id=ident, planet=planet, side=world.get("owner"), title=position,
                position=position, sector=AUTO_SECTOR_PREFIX+planet, automatic=True,
                suitable=[kind], controlled=controlled,
                accessible=controlled and world.get("groundAccess") is not False,
                powered=world.get("powered") is not False and world.get("energy") is not False,
                powerSource="Планетарная сеть", supplied=world.get("supplied") is True)


def site_choices(state, planet, kind=None):
    rows = (row for row in ensure(state)["sites"].values() if row.get("planet") == planet
            and not row["id"].startswith(AUTO_SITE_PREFIX))
    for row in sorted(rows, key=lambda x: x["id"]):
        yield row
    if kind in SITE_LABELS:
        yield site_record(state, AUTO_SITE_PREFIX+planet+":"+kind)
    elif kind is None:
        for name in SITE_LABELS:
            yield site_record(state, AUTO_SITE_PREFIX+planet+":"+name)


def _find(state, collection, ident):
    row = site_record(state, ident) if collection == "sites" else ensure(state)[collection].get(ident)
    check(row is not None, "Не подтверждена реальная запись: "+collection+" / "+str(ident)+".")
    return row


def _world(state, pid):
    row = next((p for p in state.get("planets", []) if p.get("id") == pid), None)
    check(row is not None, "Реальная планета не найдена.")
    return row


def _audit(state, at, verb, ident, actor=None, reason=None):
    ensure(state)["audit"].append(dict(id=token_hex(8), at=clock(at).isoformat(), action=verb,
                                     ref=ident, actor=actor, reason=reason))


def _blocked(state, pid, side, at=None):
    world = _world(state, pid)
    if world.get("blocked"):
        return True
    import combat
    return bool(combat.active_blockades(state,pid,side,clock(at)))


def _battle(state, pid, sector=None):
    if sector == AUTO_SECTOR_PREFIX+pid:
        sector = None  # Standard plots lack a finer battle sector; fail closed.
    for battle in state.get("combat", {}).get("battles", {}).values():
        if battle.get("status") != "active" or battle.get("planet") != pid:
            continue
        if battle.get("domain", "ground") == "ground" and (sector is None or battle.get("sector") in (None, sector)):
            return True
    for op in state.get("operations", []):
        if op.get("planet") == pid and op.get("status") in {"battle", "combat"}:
            return True
    return False


def _world_ready(state, pid, side, sector=None, at=None, orbital=False):
    world = _world(state, pid)
    if world.get("owner") != side:
        return "Утрачен фактический контроль планеты."
    local_material = "logistics" in state and not orbital
    if not local_material and world.get("supplied") is not True:
        return "Нет действующего снабжения."
    if not local_material and _blocked(state, pid, side, at):
        return "Работы остановлены блокадой."
    if _battle(state, pid, sector):
        return "Наземный бой мешает работам."
    return None


def _physical_ids(state):
    result = set()
    for unit in state.get("formations", {}).get("units", {}).values():
        if not unit.get("closed"):
            result.update(row.get("id") for row in unit.get("roster", []))
    for row in state.get("formations", {}).get("reservations", {}).values():
        if row.get("status") != "released":
            result.update(row.get("physicalIds", []))
    return result


def _crew_ready(state, ident, side, planet, kind, source=None):
    crew = _find(state, "crews", ident)
    check(crew.get("side") == side and crew.get("kind") == kind and crew.get("available") is True,
          "Нужен собственный доступный "+("расчёт установки." if kind == "operators" else "строительный исполнитель."))
    check(crew.get("location") in {planet, source} if source else crew.get("location") == planet,
          "Исполнители или расчёт отсутствуют в указанном месте.")
    check(not set(crew["physicalIds"]).intersection(_physical_ids(state)),
          "Расчёт уже числится полевым подразделением; сначала подтвердите его реальное переназначение.")
    return crew


def _claims(state, omit=None):
    for order in state.get("commerce", {}).get("orders", []):
        if order.get("id") == omit or order.get("category") not in CATEGORIES or order.get("status") in FINISHED | {"quoted", "expired", "withdrawn"}:
            continue
        yield order.get("jobSpec", {})


def _fault_busy(state, fault_id, asset_id=None, omit=None):
    ids = {fault_id, asset_id}-{None}
    if any(order.get("id") != omit and order.get("category") == "repair" and order.get("asset") in ids
           and order.get("status") not in FINISHED | {"quoted", "withdrawn", "expired"}
           for order in state.get("commerce", {}).get("orders", [])):
        return True
    return any(task.get("asset") in ids and task.get("status") in {"active", "paused"}
               for task in state.get("features", {}).get("tasks", []))


def guard_asset_repair(state, asset, omit=None):
    """The ordinary 7/24 subsystem service shares fault identity with overhaul."""
    ident = asset.get("id")
    if "industry" in state:
        import industry
        industry.guard_asset_repair(state, asset, omit)
    for spec in _claims(state, omit):
        check(spec.get("kind") != "overhaul" or spec.get("recipient") != asset.get("recipient"),
              "Флот уже находится в общей капитальной смете; отдельный параллельный ремонт не предусмотрен её графиком.")
        check(not any(fault.get("id") == ident or fault.get("asset") == ident
                      for line in spec.get("manifest", []) for fault in line.get("faults", [])),
              "Эта неисправность уже включена в оплаченную капитальную ведомость; второй ремонт недоступен.")


def complete_asset_repair(state, asset_id, service, at=None):
    at = clock(at)
    for ship in ensure(state)["ships"].values():
        for fault_id, fault in ship.get("faults", {}).items():
            if fault.get("kind") == "system" and (fault_id == asset_id or fault.get("asset") == asset_id) and fault.get("damaged"):
                fault.update(damaged=False, repairedBy=service, repairedAt=at.isoformat())


def _unoccupied(state, spec, omit=None):
    for other in _claims(state, omit):
        if spec.get("kind") == "overhaul":
            check(other.get("recipient") != spec["recipient"], "Флот уже закреплён за непрерывной ремонтной сметой.")
            left = {(x["ship"], f["id"]) for x in spec["manifest"] for f in x["faults"]}
            right = {(x["ship"], f["id"]) for x in other.get("manifest", []) for f in x.get("faults", [])}
            check(not left.intersection(right), "Одна неисправность уже находится в другом заказе.")
            if other.get("dock") == spec.get("dock"):
                check(not set(spec["positions"]).intersection(other.get("positions", [])), "Ремонтная позиция уже занята другой сметой.")
        else:
            fields = (("site", "Площадка"), ("builders", "Бригада"), ("objectId", "Объект"))
            if "logistics" in state:
                # The common ground line serializes builders and different
                # sites. A paid waiting order does not make parallel capacity.
                fields = (("site", "Площадка"), ("objectId", "Объект"))
            for key, label in fields:
                check(not spec.get(key) or spec.get(key) != other.get(key), label+" уже занята несовместимой работой.")
            check(not spec.get("crew") or spec.get("crew") != other.get("crew"), "Один расчёт нельзя назначить двум установкам.")


def _site_spec(state, item, side, kind, target_type, at):
    data = ensure(state)
    site = _find(state, "sites", item.get("site"))
    planet = item.get("planet") or site.get("planet")
    check(site.get("planet") == planet and site.get("side") == side, "Площадка должна находиться на своей фактической планете.")
    reason = _world_ready(state, planet, side, site.get("sector"), at)
    check(not reason, reason)
    if "logistics" in state:
        import industry
        check(all(site.get(k) is True for k in ("controlled", "accessible")) and industry.power_available(state, site["id"], at),
              "Для площадки нужны фактический контроль, доступ и питание.")
    else:
        check(all(site.get(k) is True for k in ("controlled", "accessible", "supplied", "powered")),
              "Для площадки нужны контроль, доступ, снабжение и питание.")
    _text(site.get("position"), "местоположение площадки")
    _text(site.get("sector"), "сектор или коридор")
    _text(site.get("powerSource"), "источник питания")
    _crew_ready(state, item.get("builders"), side, planet, "builders")
    result = dict(kind=kind, objectId=_text(item.get("objectId"), "ID объекта"), site=site["id"],
                  planet=planet, side=side, sector=site["sector"], position=site["position"],
                  powerSource=site["powerSource"], builders=item["builders"], type=target_type,
                  rule=RULE, tariffVersion=TARIFF)
    if site.get("stage") is not None:
        result["stage"] = site["stage"]
    if kind == "construction":
        check(target_type in site.get("suitable", []), "Эта реальная площадка не подходит выбранному типу сооружения.")
        check(result["objectId"] not in data["objects"], "Этот ID уже принадлежит реальному объекту; используйте ремонт или повторную постройку.")
        check(not any(o.get("site") == site["id"] and not o.get("removed") for o in data["objects"].values()),
              "На этой площадке уже находится объект.")
    if target_type in TEMPLATES:
        template = TEMPLATES[target_type]
        target = data["objects"].get(result["objectId"], {})
        crew_id = item.get("crew") or target.get("crew")
        _crew_ready(state, crew_id, side, planet, "operators", item.get("source"))
        check(not any(o.get("crew") == crew_id and o.get("id") != result["objectId"] and not o.get("removed")
                      for o in data["objects"].values()), "Этот расчёт уже обслуживает другую установку.")
        targets = item.get("targetKinds", target.get("targetKinds", site.get("targetKinds")))
        targets = _ids(targets, "доступные цели")
        check(set(targets).issubset(template["targetKinds"]), "Установка не может воздействовать на такой тип цели.")
        result.update(crew=crew_id, targetKinds=targets, power=template["power"], maxHealth=template["maxHealth"],
                      originalTemplate=deepcopy(template))
        if target_type == "shield":
            protected = item.get("protectedObject", target.get("protectedObject"))
            actual = data["objects"].get(protected)
            if actual is None:
                stages = _world(state, planet).get("stages", [])
                actual = next((s for s in stages if s.get("id") == protected), None)
            check(actual is not None and actual.get("planet", planet) == planet and actual.get("side", actual.get("owner")) == side,
                  "Щит требует одного заранее обозначенного собственного реального объекта.")
            check(protected != result["objectId"], "Защищаемый объект должен существовать до покупки генератора.")
            result["protectedObject"] = protected
    return result


def _family_health(state, recipient):
    import formations
    import integrity
    data, unit, family = formations._get(state, recipient)
    check(family.get("kind") == "fleet", "Капитальная смета предназначена существующему флоту.")
    check(not family.get("split"), "SPLIT: прочность и мощность не восстанавливаются до фактического объединения.")
    integrity.ensure(state)
    rows = unit.get("healthComponents", [])
    check(rows and all(type(r.get("health")) in (int, float) and type(r.get("maxHealth")) in (int, float)
                       and r["maxHealth"] > 0 and 0 <= r["health"] <= r["maxHealth"] for r in rows),
          "Нужны известные реальные H и исходные Hmax флотской семьи.")
    maximum = sum(Decimal(str(r["maxHealth"])) for r in rows)
    original = family.get("originalMaxHealth", family.get("maxHealth"))
    if original is not None:
        check(Decimal(str(_num(original, "исходный Hmax", True))) == maximum,
              "Исходный Hmax семьи не совпадает с сохранёнными компонентами; уменьшать его после потерь нельзя.")
    check(maximum > 0, "Нужен исходный положительный Hmax флотской семьи.")
    return data, unit, family, rows, maximum


def _ship_source(state, recipient, ship_id):
    import formations
    data, unit, _ = formations._get(state, recipient)
    candidates = [("roster", row["id"]) for row in unit.get("roster", []) if row["id"] == ship_id]
    candidates += [("reservation", row["id"]) for row in data["reservations"].values()
                   if row.get("recipient") == recipient and row.get("status") in formations.LIVE
                   and ship_id in row.get("physicalIds", [])]
    check(len(candidates) == 1, "Нужен один реальный источник корабля: собственный состав или фактически доставленный пакет.")
    return candidates[0]


def _fleet_spec(state, item, side, role, actor, rights, at):
    recipient = item.get("recipient")
    import formations
    _, unit, family, components, maximum = _family_health(state, recipient)
    check(family.get("side") == side, "Ведомость предназначена своей флотской семье.")
    guard = getattr(access, "can_command_unit", None)
    check(guard is not None and guard(state, recipient, role, actor, rights), "Нет права адресно назначить этому флоту ремонт.")
    physical = state.get("council", {}).get("units", {}).get(recipient, {})
    dock = _find(state, "docks", item.get("dock"))
    check(dock.get("side") == side and physical.get("planet") == dock.get("planet"),
          "Флот должен действительно прибыть к своему подходящему ремонтному узлу.")
    check(physical.get("supplied") is True and not physical.get("inBattle") and
          physical.get("status") not in {"transit", "battle", "combat", "destroyed", "closed", "unplaced", "repair"}
          and not physical.get("engineeringLock"), "Флот в бою, пути или ремонте; новая параллельная работа недоступна.")
    check(not any(b.get("active") and b.get("unit") == recipient for b in state.get("combat", {}).get("blockades", {}).values()),
          "Перед постановкой в ремонт флот должен прекратить фактическую блокаду.")
    check(not any(o.get("category") == "repair" and o.get("recipient") == recipient
                  and o.get("status") not in FINISHED | {"quoted", "expired", "withdrawn"}
                  for o in state.get("commerce", {}).get("orders", [])),
          "Флот уже имеет отдельный незавершённый ремонт; сначала закройте его реальное обязательство.")
    check(not any(b.get("status") == "active" and (any(p.get("unit") == recipient for p in b.get("participants", []))
              or any(p.get("unit") == recipient for p in b.get("supports", []))) for b in state.get("combat", {}).get("battles", {}).values()),
          "Флот ещё участвует в операции или огневой поддержке.")
    reason = _world_ready(state, dock.get("planet"), side, at=at, orbital=True)
    check(not reason, reason)
    check(all(dock.get(k) is True for k in ("working", "accessible", "controlled", "supplied")),
          "Нужен действующий доступный и снабжаемый ремонтный узел.")
    if "logistics" in state:
        import industry
        check(dock.get("passportConfirmed") is True and dock.get("zone") and dock.get("safeApproach") is True and dock.get("classes"),
              "Паспорт дока должен подтверждать реальные классы, зону и безопасный подход.")
        check(industry.power_available(state,dock["id"],at), "Док требует действующего основного или назначенного резервного питания.")
    raw = item.get("manifest")
    check(isinstance(raw, list) and raw, "Нужна ведомость конкретных уцелевших кораблей и неисправностей.")
    manifest = []; used_ships = set(); used_faults = set(); component_gains = {}
    total_h = Decimal(0); total_p = Decimal(0); systems = 0
    for line in raw:
        check(isinstance(line, dict), "Проверьте строку ремонтной ведомости.")
        ship = _find(state, "ships", line.get("ship"))
        check(ship["id"] not in used_ships, "Один корабль указан в ведомости дважды.")
        used_ships.add(ship["id"])
        check(ship.get("fleet") == recipient and ship.get("side") == side and ship.get("alive") is True
              and ship.get("location") == dock["planet"], "Ремонт требует своего реально прибывшего уцелевшего корабля.")
        if "logistics" in state:
            check(ship.get("class") in dock.get("classes",[]), "Подтверждённый класс этого реального корабля не допускается паспортом дока.")
        component = next((r for r in components if r["id"] == ship.get("healthComponent")), None)
        check(component is not None and component["health"] > 0, "Уничтоженный или неизвестный компонент корпуса ремонтом не возвращается.")
        source_kind, source_id = _ship_source(state, recipient, ship["id"])
        check(len(components) == 1 or source_id in component.get("physicalIds", []),
              "Корабль должен входить в фактический состав своего компонента прочности.")
        hull = _ids(line.get("hull", []), "корпусные неисправности", True)
        subsystems = _ids(line.get("systems", []), "подсистемы", True)
        check(hull or subsystems, "У корабля нет выбранных восстановимых неисправностей.")
        faults = []; delta_h = Decimal(0); delta_p = Decimal(0)
        for expected, selected in (("hull", hull), ("system", subsystems)):
            for fault_id in selected:
                check(fault_id not in used_faults, "Одну неисправность нельзя оплатить и восстановить дважды.")
                used_faults.add(fault_id)
                fault = ship.get("faults", {}).get(fault_id)
                check(fault is not None and fault.get("kind") == expected and fault.get("damaged") is True,
                      "Нужна подтверждённая ещё не устранённая неисправность указанного типа.")
                check(not _fault_busy(state, fault_id, fault.get("asset"), item.get("orderId")),
                      "Эта неисправность уже занимает отдельный ремонт; двойная оплата запрещена.")
                linked_asset = state.get("commerce", {}).get("assets", {}).get(fault.get("asset", fault_id))
                if linked_asset is not None:
                    check(linked_asset.get("alive") is True and linked_asset.get("damaged") is True,
                          "Эта фактическая подсистема уже исправлена или уничтожена; ремонт не повторяется.")
                health = Decimal(str(_num(fault.get("health"), "восстановимая H неисправности")))
                power = Decimal(str(_num(fault.get("powerDelta"), "реальная возвращаемая P неисправности")))
                check(health > 0 if expected == "hull" else health == 0,
                      "Корпусная H учитывается в корпусных работах один раз, отдельно от подсистемы.")
                delta_h += health; delta_p += power
                frozen = dict(id=fault_id, kind=expected, health=float(health), powerDelta=float(power))
                if fault.get("asset"): frozen["asset"] = fault["asset"]
                faults.append(frozen)
        check(delta_h <= Decimal(str(_num(ship.get("recoverableHealth"), "восстановимая доля корабля"))),
              "Ведомость превышает подтверждённые восстановимые повреждения корабля.")
        component_gains[component["id"]] = component_gains.get(component["id"], Decimal(0))+delta_h
        check(Decimal(str(component["health"]))+component_gains[component["id"]] <= Decimal(str(component["maxHealth"])),
              "Ведомость превышает утраченные H реального компонента.")
        total_h += delta_h; total_p += delta_p; systems += len(subsystems)
        manifest.append(dict(ship=ship["id"], healthComponent=component["id"], faults=faults,
                             powerSourceKind=source_kind, powerSourceId=source_id,
                             deltaHealth=float(delta_h), powerDelta=float(delta_p), systems=len(subsystems)))
    n = int((total_h/(maximum*Decimal("0.1"))).to_integral_value(rounding=ROUND_CEILING)) if total_h else 0
    if total_p:
        formations.guard(state, recipient, float(total_p), 0, at=at)
    prep = 12 if n else 0
    for line in manifest:
        line["hours"] = float(Decimal(12*n)*Decimal(str(line["deltaHealth"]))/total_h) + 24*line["systems"] if total_h else 24*line["systems"]
    positions = _ids(dock.get("positions"), "доступные ремонтные позиции")
    requested = item.get("schedule")
    schedule = []
    if requested is None:
        position = item.get("position")
        check(position in positions, "Выберите одну реальную свободную ремонтную позицию.")
        cursor = prep
        for line in manifest:
            schedule.append(dict(ship=line["ship"], position=position, startHour=cursor, hours=line["hours"]))
            cursor += line["hours"]
    else:
        check(isinstance(requested, list) and len(requested) == len(manifest), "Расписание должно охватывать каждый реальный корабль один раз.")
        seen = set()
        for raw_slot in requested:
            check(isinstance(raw_slot, dict), "Проверьте строку графика докования.")
            ship_id = raw_slot.get("ship")
            line = next((x for x in manifest if x["ship"] == ship_id), None)
            check(line is not None and ship_id not in seen, "Один корабль не ремонтируется в двух позициях одновременно.")
            seen.add(ship_id)
            position = raw_slot.get("position"); start = _num(raw_slot.get("startHour"), "час начала работы корабля")
            check(position in positions and start >= prep, "Нужна реальная позиция после общей подготовки капитального захода.")
            if raw_slot.get("hours") is not None:
                check(abs(raw_slot["hours"]-line["hours"]) < 1e-8, "Рабочий объём нельзя делить на число доков.")
            for old in schedule:
                check(old["position"] != position or start >= old["startHour"]+old["hours"] or start+line["hours"] <= old["startHour"],
                      "Одна ремонтная позиция не выполняет несовместимые работы одновременно.")
            schedule.append(dict(ship=ship_id, position=position, startHour=start, hours=line["hours"]))
    price = (4+8*n if side == "republic" else 6+12*n)+7*systems if n else 7*systems
    return dict(kind="overhaul", recipient=recipient, side=side, dock=dock["id"], planet=dock["planet"],
                positions=sorted({x["position"] for x in schedule}), manifest=manifest, schedule=schedule,
                preparationHours=prep, n=n, s=systems, deltaHealth=float(total_h), powerDelta=float(total_p),
                originalMaxHealth=float(maximum), hours=max(x["startHour"]+x["hours"] for x in schedule),
                price=price, rule=RULE, tariffVersion=TARIFF)


def quote_order(state, item, side, role, actor, rights, at=None):
    """Return a frozen commerce patch; this never spends or creates a job."""
    at = clock(at); sku = item.get("sku"); data = ensure(state)
    if sku == "fleet_overhaul":
        spec = _fleet_spec(state, item, side, role, actor, rights, at)
    else:
        existing = data["objects"].get(item.get("objectId"))
        if sku.startswith("structure_") and sku[len("structure_"):] in TEMPLATES:
            typ = sku[len("structure_"):]; template = TEMPLATES[typ]
            spec = _site_spec(state, item, side, "construction", typ, at)
            spec.update(price=template["prices"][side], hours=template["hours"])
        else:
            check(existing is not None and existing.get("side") == side and existing.get("controlled") is True,
                  "Ремонт требует конкретного своего контролируемого объекта.")
            check(existing.get("site") == item.get("site"), "Площадка ремонта не совпадает с фактическим объектом.")
            check(not existing.get("inBattle"), "Участвующий в бою объект сейчас не ремонтируется.")
            typ = existing.get("type")
            if sku in {"structure_repair", "structure_rebuild"}:
                check(existing.get("kind") == "structure" and typ in TEMPLATES and existing.get("inBaseG") is False,
                      "Отдельный ремонт не превращает включённое в G вооружение во вторую установку.")
                damaged = sku == "structure_repair"
                check(existing.get("damageClass") == ("damaged" if damaged else "destroyed"),
                      "Класс повреждения должен быть подтверждён A: повреждённое ремонтируется, уничтоженное строится заново.")
                check(0 < existing.get("health", 0) < existing.get("maxHealth", 0) if damaged else existing.get("health") == 0,
                      "Состояние H не соответствует классу ремонта.")
                template = TEMPLATES[typ]
                spec = _site_spec(state, item, side, "repair" if damaged else "rebuild", typ, at)
                spec.update(price=ceil(template["prices"][side]/2) if damaged else template["prices"][side],
                            hours=template["hours"]/2 if damaged else template["hours"],
                            deltaHealth=existing["maxHealth"]-existing["health"], damageClass=existing["damageClass"])
            else:
                check(sku == "infrastructure_restore" and existing.get("kind") == "infrastructure" and typ in INFRASTRUCTURE,
                      "A должен подтвердить класс реального склада, узла или крупного военного завода.")
                check(existing.get("damageClass") in {"damaged", "destroyed"} and existing.get("classifiedBy"),
                      "Перед оплатой A подтверждает фактический класс повреждения инфраструктуры.")
                damaged = existing["damageClass"] == "damaged"; template = INFRASTRUCTURE[typ]
                spec = _site_spec(state, item, side, "infrastructure", typ, at)
                spec.update(price=ceil(template["prices"][side]/2) if damaged else template["prices"][side],
                            hours=template["hours"]/2 if damaged else template["hours"], damageClass=existing["damageClass"])
    _unoccupied(state, spec, item.get("orderId"))
    import commerce
    if "logistics" in state:
        route = commerce._route(state, item.get("route"), side, item.get("source"), spec["planet"],
                                local_ground=spec["kind"]!="overhaul")
    else:
        route = commerce._route(state, item.get("route"), side, item.get("source"), spec["planet"])
    import strategy
    if "logistics" not in state or route["source"] != route["destination"]:
        strategy.validate_commerce_route(state, route, side, at)
    delta = spec.get("powerDelta", 0)
    composition = {"structure_"+spec["type"]: 1} if spec["kind"] in {"construction", "rebuild"} else {}
    component = dict(recipient=spec.get("recipient", spec["objectId"] if "objectId" in spec else None),
                     powerDelta=delta, slots=0, composition=deepcopy(composition), route=route["id"], durationHours=route["durationHours"],
                     source=route["source"], destination=route["destination"], transport=route["transport"])
    return dict(jobSpec=spec, price=spec["price"], basePrice=spec["price"], durationHours=spec["hours"],
                planet=spec["planet"], recipient=spec.get("recipient", spec.get("objectId")), powerDelta=delta,
                components=[component], slots=0, composition=composition, tariffVersion=TARIFF, rule=RULE)


def prepare_order(state, order, action, at=None):
    """Record real allocated equipment, distinct from a financial reservation."""
    at = clock(at)
    check(order.get("paidAt"), "Выделение комплекта требует оплаченной утверждённой сметы.")
    note = _text(action.get("reason"), "подтверждение реального оборудования и материалов")
    if order.get("deliveryManifest"): return
    spec = order["jobSpec"]
    manifest = dict(composition=deepcopy(order.get("composition", {})), materials=note,
                    confirmedAt=at.isoformat(), equipment=[])
    if spec["kind"] in {"construction", "rebuild"}:
        raw = action.get("physicalIds", {})
        check(isinstance(raw, dict), "Нужны реальные ID выделенного комплекта каждой поставки.")
        used = _physical_ids(state)
        for obj in ensure(state)["objects"].values(): used.update(obj.get("equipmentIds", []))
        for other in state.get("commerce", {}).get("orders", []):
            if other.get("id") != order["id"]:
                for part in other.get("components", []): used.update(part.get("physicalIds", []))
        for part in order.get("components", []):
            ids = _ids(raw.get(part["id"]), "фактически выделенный комплект установки")
            check(len(ids) == sum(part.get("composition", {}).values()), "Количество комплектов должно совпадать с одним утверждённым комплектом позиции.")
            check(not set(ids).intersection(used), "Этот реальный комплект уже существует в другом составе, заказе или установке.")
            used.update(ids); part["physicalIds"] = ids; manifest["equipment"].extend(ids)
    order["deliveryManifest"] = manifest


def _conditions(state, job, at=None):
    spec = job["spec"]; side = job["side"]
    reason = _world_ready(state, spec["planet"], side, spec.get("sector"), at, orbital=spec["kind"] == "overhaul")
    if reason: return reason
    if spec["kind"] == "overhaul":
        dock = ensure(state)["docks"].get(spec["dock"], {})
        if not all(dock.get(k) is True for k in ("working", "accessible", "controlled", "supplied")):
            return "Ремонтный узел потерял доступ или снабжение."
        if not set(spec["positions"]).issubset(dock.get("positions", [])):
            return "Реальные ремонтные позиции недоступны."
        if "logistics" in state:
            import industry
            if not industry.power_available(state,dock["id"],at):
                return "Нет действующего питания реального орбитального дока."
            if not dock.get("passportConfirmed") or not dock.get("zone") or not dock.get("safeApproach"):
                return "Не подтверждены реальные зоны, классы или безопасный подход дока."
            if any(ensure(state)["ships"].get(line["ship"],{}).get("class") not in dock.get("classes",[]) for line in spec["manifest"]):
                return "Фактический класс ремонтируемого корабля не допускается доком."
        unit = state.get("council", {}).get("units", {}).get(spec["recipient"], {})
        if unit.get("planet") != spec["planet"] or unit.get("supplied") is not True or unit.get("inBattle"):
            return "Флот утратил фактическое место, снабжение или связан боем."
        if unit.get("engineeringLock") != job["id"]:
            return "Подтверждённая постановка в ремонт отсутствует."
        try: _family_health(state, spec["recipient"])
        except ValueError as exc: return str(exc)
        return None
    site = site_record(state, spec["site"]) or {}
    if "logistics" in state:
        import industry
        if not all(site.get(k) is True for k in ("controlled", "accessible")) or not industry.power_available(state,site.get("id"),at):
            return "Площадка потеряла доступ, контроль или фактическое питание."
    elif not all(site.get(k) is True for k in ("controlled", "accessible", "supplied", "powered")):
        return "Площадка потеряла доступ, контроль, питание или снабжение."
    try:
        _crew_ready(state, spec["builders"], side, spec["planet"], "builders")
        if spec.get("crew"):
            _crew_ready(state, spec["crew"], side, spec["planet"], "operators")
    except ValueError as exc: return str(exc)
    obj = ensure(state)["objects"].get(spec["objectId"], {})
    if obj.get("side") != side or obj.get("controlled") is not True or obj.get("inBattle"):
        return "Объект больше не контролируется или участвует в бою."
    return None


def start_order(state, order, at=None):
    at = clock(at); data = ensure(state); ident = order["id"]
    if ident in data["jobs"]: return data["jobs"][ident]
    check(order.get("paidAt") and order.get("arrivedAt") and order.get("jobSpec"),
          "Инженерная работа требует оплаченного заказа и фактического прибытия материалов.")
    spec = deepcopy(order["jobSpec"])
    check(spec.get("tariffVersion"), "Сохраните утверждённую версию цены заказа.")
    check(order.get("deliveryManifest"), "Сначала подтвердите реальное выделение оборудования и материалов этой поставки.")
    job = dict(id=ident, purchase=ident, side=order["side"], spec=spec, status="working", startedAt=at.isoformat(),
               lastWorkAt=at.isoformat(), workSeconds=0, requiredSeconds=spec["hours"]*3600,
               price=order["price"], paidAt=order["paidAt"], rule=spec["rule"], tariffVersion=spec["tariffVersion"])
    if spec["kind"] == "overhaul":
        _, _, _, _, maximum = _family_health(state, spec["recipient"])
        check(float(maximum) == spec["originalMaxHealth"], "Исходный Hmax изменился после оплаты; нужна проверка A.")
        unit = state["council"]["units"][spec["recipient"]]
        check(not unit.get("engineeringLock") and unit.get("planet") == spec["planet"] and not unit.get("inBattle")
              and unit.get("status") not in {"battle", "combat", "transit", "destroyed"},
              "Флот ещё не прибыл в свободный ремонт или уже выполняет другую задачу.")
        check(not any(b.get("active") and b.get("unit") == spec["recipient"] for b in state.get("combat", {}).get("blockades", {}).values()),
              "Флот на блокаде нельзя одновременно поставить в капитальный ремонт.")
        check(not any(b.get("status") == "active" and any(p.get("unit") == spec["recipient"] for p in b.get("participants", [])+b.get("supports", []))
                      for b in state.get("combat", {}).get("battles", {}).values()), "Флот ещё выполняет боевую операцию или поддержку.")
        job["priorAvailability"] = {key: deepcopy(unit.get(key)) for key in ("available", "status", "task")}
        unit.update(engineeringLock=ident, available=False, status="repair", task="Капитальный ремонт")
    else:
        obj = data["objects"].get(spec["objectId"])
        if spec["kind"] == "construction":
            check(obj is None, "ID постройки уже занят фактическим объектом.")
            obj = {key: deepcopy(spec[key]) for key in ("type", "side", "planet", "site", "sector", "position", "powerSource", "crew", "targetKinds", "power", "maxHealth", "originalTemplate", "protectedObject", "stage") if key in spec}
            obj.update(id=spec["objectId"], kind="structure", health=spec["maxHealth"], inBaseG=False,
                       controlled=True, supplied=True, powered=True, crewReady=True, ammoReady=True, operational=False,
                       status="building", damageClass="intact", purchase=ident, job=ident, rule=RULE, tariffVersion=spec["tariffVersion"])
            obj["equipmentIds"] = list(order["deliveryManifest"]["equipment"])
            data["objects"][obj["id"]] = obj
        else:
            check(obj is not None and obj.get("damageClass") == spec.get("damageClass"),
                  "Фактическое состояние объекта изменилось после утверждения сметы.")
            obj.update(job=ident, operational=False, status="repairing")
            if spec["kind"] == "rebuild":
                obj.update(health=spec["maxHealth"], damageClass="intact", status="building")
                obj.setdefault("lostEquipment", []).extend(obj.get("equipmentIds", []))
                obj["equipmentIds"] = list(order["deliveryManifest"]["equipment"])
        if spec.get("crew"):
            data["crews"][spec["crew"]]["location"] = spec["planet"]
    reason = _conditions(state, job, at)
    check(not reason, reason)
    data["jobs"][ident] = job
    order.update(status="working", workStartedAt=at.isoformat(), lastWorkAt=at.isoformat(), workSeconds=0)
    _audit(state, at, "start", ident)
    if "logistics" in state:
        import industry
        industry._register_installation(state,job,at)
        if not state.get("_timelineBatch"):
            industry.open_work(state,at)
    return job


def _unlock(state, job):
    spec = job["spec"]
    if spec["kind"] != "overhaul": return
    unit = state.get("council", {}).get("units", {}).get(spec["recipient"], {})
    if unit.get("engineeringLock") == job["id"]:
        unit.pop("engineeringLock", None)
        if unit.get("status") == "repair":
            unit.update(deepcopy(job.get("priorAvailability", {})))
        if job.get("status") in {"lost", "cancelled", "stopped"} or unit.get("planet") != spec["planet"] or unit.get("supplied") is not True:
            unit["available"] = False


def _order(state, ident):
    return next((o for o in state.get("commerce", {}).get("orders", []) if o.get("id") == ident), None)


def material_terminal(state, job, at=None):
    """The material engine checks real targets before opening a new segment."""
    data=ensure(state);spec=job["spec"]
    if spec["kind"]=="overhaul":
        lost=[line["ship"] for line in spec["manifest"] if data["ships"].get(line["ship"],{}).get("alive") is not True]
        job["lostShips"]=lost
        if len(lost)==len(spec["manifest"]):return True
        if lost:
            live=[slot["startHour"]+slot["hours"] for slot in spec["schedule"] if slot["ship"] not in lost]
            job.setdefault("originalRequiredSeconds",job["requiredSeconds"])
            job["requiredSeconds"]=max(job.get("workSeconds",0),max(live)*3600)
        return False
    obj=data["objects"].get(spec["objectId"],{})
    return obj.get("health")==0 if obj.get("kind")=="structure" else obj.get("destroyedDuringJob")==job["id"]


def settle(state, at=None):
    at = clock(at); data = ensure(state)
    if "logistics" in state:
        import industry
        return industry.settle(state,at)
    for job in data["jobs"].values():
        if job.get("status") in FINISHED: continue
        spec = job["spec"]; order = _order(state, job["id"])
        if spec["kind"] == "overhaul":
            lost = [line["ship"] for line in spec["manifest"] if data["ships"].get(line["ship"], {}).get("alive") is not True]
            job["lostShips"] = lost
            terminal = len(lost) == len(spec["manifest"])
        else:
            obj = data["objects"].get(spec["objectId"], {})
            terminal = obj.get("health") == 0 if obj.get("kind") == "structure" else obj.get("destroyedDuringJob") == job["id"]
        if terminal:
            job.update(status="lost", stoppedAt=at.isoformat(), pauseReason="Реальная цель уничтожена; работа прекращена без возврата оплаты.")
            if order:
                import commerce
                commerce._withdraw(state, order, at, lost=True)
            _unlock(state, job)
            continue
        previous = clock(job["lastWorkAt"])
        reason = _conditions(state, job, at)
        if at > previous:
            if job["status"] == "working" and not reason:
                job["workSeconds"] = min(job["requiredSeconds"], job["workSeconds"]+(at-previous).total_seconds())
            elif reason:
                job.update(status="paused", pauseReason=reason)
            job["lastWorkAt"] = at.isoformat()
        elif reason and job["status"] == "working":
            job.update(status="paused", pauseReason=reason)
        if order:
            order.update(status=job["status"], workSeconds=job["workSeconds"], lastWorkAt=job["lastWorkAt"])
            if reason: order["pauseReason"] = reason
        if spec["kind"] != "overhaul":
            data["objects"][spec["objectId"]]["workProgress"] = job["workSeconds"]/job["requiredSeconds"]
    return state


def next_deadline(state, at=None):
    at = clock(at); times = []
    if "logistics" in state:
        import industry
        return industry.next_deadline(state,at)
    for job in ensure(state)["jobs"].values():
        if job.get("status") == "working" and not _conditions(state, job, at):
            left = job["requiredSeconds"]-job.get("workSeconds", 0)
            if left > 0: times.append(max(at, clock(job["lastWorkAt"]))+timedelta(seconds=left))
    return min(times, default=None)


def _complete_fleet(state, job, at):
    import formations
    import integrity
    data = ensure(state); spec = job["spec"]
    fdata, unit, _, components, maximum = _family_health(state, spec["recipient"])
    check(float(maximum) == spec["originalMaxHealth"], "Исходная шкала Hmax не может измениться во время ремонта.")
    actual_p = 0; actual_h = 0; repaired = []; power_by_source = {}
    for line in spec["manifest"]:
        ship = data["ships"].get(line["ship"], {})
        if ship.get("alive") is not True: continue
        check(ship.get("location") == spec["planet"] and ship.get("fleet") == spec["recipient"], "Корабль покинул фактическую ремонтную позицию.")
        source_kind, source_id = _ship_source(state, spec["recipient"], line["ship"])
        check((source_kind, source_id) == (line["powerSourceKind"], line["powerSourceId"]),
              "Реальный источник корабля изменился во время ремонта; нельзя создать новую копию состава.")
        component = next((r for r in components if r["id"] == line["healthComponent"]), None)
        check(component is not None and component["health"] > 0, "Уничтоженный корпус не возвращается после ремонта.")
        check(line["deltaHealth"] <= ship.get("recoverableHealth", -1) and component["health"]+line["deltaHealth"] <= component["maxHealth"],
              "Утраченная восстановимая прочность изменилась; нужен подтверждённый разбор ведомости.")
        for fault in line["faults"]:
            actual = ship.get("faults", {}).get(fault["id"], {})
            check(actual.get("damaged") is True and actual.get("health") == fault["health"] and actual.get("powerDelta") == fault["powerDelta"],
                  "Неисправность уже устранена или её фактический объём изменился; повторный ремонт запрещён.")
        component["health"] += line["deltaHealth"]
        ship["recoverableHealth"] -= line["deltaHealth"]
        actual_h += line["deltaHealth"]; actual_p += line["powerDelta"]
        key = (source_kind, source_id)
        power_by_source[key] = power_by_source.get(key, 0)+line["powerDelta"]
        for fault in line["faults"]:
            ship["faults"][fault["id"]].update(damaged=False, repairedBy=job["id"], repairedAt=at.isoformat())
            asset = state.get("commerce", {}).get("assets", {}).get(fault.get("asset", fault["id"]))
            if asset:
                check(asset.get("alive") is True, "Уничтоженная подсистема не возвращается ремонтом флота.")
                asset.update(damaged=False, repairedBy=job["id"], repairedAt=at.isoformat())
            repaired.append(dict(ship=line["ship"], fault=fault["id"]))
    order = _order(state, job["id"])
    for part in order.get("components", []) if order else []:
        if part.get("powerDelta", 0) <= 0: continue
        reservation = fdata["reservations"].get(part["id"])
        check(reservation is not None, "Нет оплаченного резерва действительно восстанавливаемой P.")
        formations.guard(state, spec["recipient"], actual_p, 0, part["id"], at)
        # A repaired ship is the same physical ship. Credit its roster power,
        # then release the promise; do not create an imaginary extra package.
        check(unit.get("basePower") is not None, "Неизвестную исходную P нельзя восстанавливать.")
        roster = {row["id"]: row for row in unit.get("roster", [])}
        for (source_kind, source_id), delta in power_by_source.items():
            if not delta: continue
            if source_kind == "roster":
                check(source_id in roster, "Для возвращаемой P нужен реальный уцелевший корабль в составе.")
                roster[source_id]["power"] += delta
                unit["basePower"] += delta
            else:
                source = fdata["reservations"].get(source_id)
                check(source and source.get("status") in formations.LIVE, "Исходный доставленный пакет больше не находится в составе флота.")
                source["powerDelta"] += delta
                for original in state.get("commerce", {}).get("orders", []):
                    for component in original.get("components", []):
                        if component.get("id") == source_id:
                            component["powerDelta"] += delta
                            component.setdefault("repairs", []).append(dict(service=job["id"], power=delta, at=at.isoformat()))
        formations.release(state, part["id"], at)
        part.update(powerDelta=actual_p, status="completed", completedAt=at.isoformat())
    if actual_p:
        sources = integrity._sources(fdata, unit)
        if len(components) == 1:
            components[0]["physicalIds"] = list(sources)
        for component in components:
            component["power"] = float(sum((sources.get(key, Decimal(0)) for key in component.get("physicalIds", [])), Decimal(0)))
        unit["integrityPowerSnapshot"] = integrity._snapshot(sources)
    integrity._summary(unit)
    fdata.setdefault("healthRecoveries", []).append(dict(service=job["id"], unit=spec["recipient"], health=actual_h,
                                                       assets=[x["ship"] for x in repaired], at=at.isoformat()))
    job.update(restoredHealth=actual_h, restoredPower=actual_p, repairedFaults=repaired)


def complete_order(state, order, at=None, reason=None):
    at = clock(at); settle(state, at); job = _find(state, "jobs", order["id"])
    if job.get("status") == "completed": return
    _text(reason, "подтверждённый результат работ")
    why = _conditions(state, job, at)
    check(job.get("status") == "working" and not why, why or "Работа не находится в действующем состоянии.")
    check(job["workSeconds"] >= job["requiredSeconds"], "Не завершён требуемый объём фактических рабочих часов.")
    spec = job["spec"]
    if spec["kind"] == "overhaul":
        _complete_fleet(state, job, at)
    else:
        obj = _find(state, "objects", spec["objectId"])
        if spec["kind"] == "repair":
            check(0 < obj["health"] <= obj["maxHealth"], "Уничтоженная установка требует полной повторной постройки.")
            obj["health"] = min(obj["maxHealth"], obj["health"]+spec["deltaHealth"])
        obj.update(operational=True, status="ready", completedAt=at.isoformat(), workProgress=1,
                   damageClass="damaged" if obj.get("health", 1) < obj.get("maxHealth", 1) else "intact")
        obj.pop("job", None)
        if obj.get("kind") == "infrastructure":
            obj.update(destroyed=False, working=True)
            stages = _world(state, obj["planet"]).get("stages", [])
            if type(obj.get("stage")) is int and 0 <= obj["stage"] < len(stages):
                stages[obj["stage"]].update(working=True, destroyed=False)
    job.update(status="completed", completedAt=at.isoformat(), result=reason)
    order.update(status="completed", completedAt=at.isoformat(), reason=reason)
    _unlock(state, job)
    _audit(state, at, "complete", job["id"], reason=reason)


def resume_order(state, order, at=None):
    at = clock(at); job = _find(state, "jobs", order["id"])
    if "logistics" in state:
        import industry
        check(job.get("status") in {"paused","queued"}, "Нет приостановленной работы.")
        job.pop("manualPause",None)
        industry.open_work(state,at)
        return
    reason = _conditions(state, job, at)
    check(job.get("status") == "paused" and not reason, reason or "Нет приостановленной работы.")
    job.update(status="working", lastWorkAt=at.isoformat())
    job.pop("pauseReason", None)
    order.update(status="working", lastWorkAt=at.isoformat())
    order.pop("pauseReason", None)


def cancel_order(state, order, at=None, reason=None):
    at = clock(at); _text(reason, "подтверждение фактического закрытия работ")
    job = ensure(state)["jobs"].get(order["id"])
    if job is None: return False
    if job.get("status") == "cancelled": return True
    check(job.get("status") not in FINISHED, "Завершённую или уничтоженную работу нельзя отменить задним числом.")
    settle(state, at)
    if "logistics" in state:
        import industry
        industry._release_shift(state,job,at)
    job.update(status="cancelled", cancelledAt=at.isoformat(), result=reason)
    import formations
    for part in order.get("components", []):
        if part.get("powerDelta", 0) > 0:
            formations.release(state, part["id"], at)
        part.update(status="cancelled", removedAt=at.isoformat())
    spec = job["spec"]
    if spec["kind"] != "overhaul":
        obj = ensure(state)["objects"].get(spec["objectId"])
        if obj:
            obj.update(operational=False, status="unfinished")
            obj.pop("job", None)
    order.update(status="cancelled", cancelledAt=at.isoformat(), reason=reason, refund=0)
    _unlock(state, job)
    _audit(state, at, "cancel", job["id"], reason=reason)
    return True


def eligible(state, obj, battle=None, at=None):
    """Physical eligibility only: combat still records the actual target/share."""
    obj = ensure(state)["objects"].get(obj) if isinstance(obj, str) else obj
    if not obj or obj.get("kind") != "structure" or obj.get("inBaseG") is not False:
        return False
    if obj.get("operational") is not True or obj.get("health", 0) <= 0 or obj.get("suppressed"):
        return False
    if obj.get("ammoReady") is False:
        return False
    keys=("controlled", "supplied", "powered", "crewReady")
    if "logistics" in state:
        import industry
        keys=("controlled","crewReady")
        if not industry.power_available(state,obj.get("id"),at):return False
    if not all(obj.get(k) is True for k in keys):
        return False
    world = _world(state, obj["planet"])
    if world.get("owner") != obj.get("side") or "logistics" not in state and world.get("supplied") is not True:
        return False
    site = site_record(state, obj.get("site")) or {}
    # A backup assigned to this one physical consumer can operate during a
    # site-wide grid failure. It does not have to power every other site load.
    if site and (site.get("controlled") is not True or "logistics" not in state and site.get("powered") is not True):
        return False
    crew = ensure(state)["crews"].get(obj.get("crew"), {})
    if crew and (crew.get("available") is not True or crew.get("location") != obj["planet"]):
        return False
    if battle:
        if battle.get("planet") != obj["planet"] or battle.get("domain") == "space": return False
        if battle.get("sector") is not None and battle.get("sector") != obj.get("sector"): return False
        if battle.get("sector") is None and battle.get("stage") is not None and obj.get("stage") != battle.get("stage"): return False
        if obj.get("battle") not in (None, battle.get("id")): return False
    return True


def damage(state, ident, amount, at=None, source=None):
    at = clock(at); obj = _find(state, "objects", ident)
    amount = _num(amount, "урон объекту")
    check(obj.get("kind") == "structure" and obj.get("inBaseG") is False,
          "Включённое в G повреждение относится к базовому гарнизону один раз.")
    actual = min(_num(obj.get("health"), "собственная H объекта"), amount)
    obj["health"] -= actual
    if actual:
        obj.update(damageClass="destroyed" if obj["health"] == 0 else "damaged", classifiedBy="confirmed_result",
                   damageAt=at.isoformat())
        if obj["health"] == 0: obj.update(operational=False, status="destroyed", destroyed=True)
        obj.setdefault("damageHistory", []).append(dict(at=at.isoformat(), health=actual, source=deepcopy(source)))
    return actual


def _configure(state, action, actor, at):
    _text(action.get("reason"), "подтверждение фактического состояния")
    kind = action.get("kind")
    maps = {"site": "sites", "crew": "crews", "dock": "docks", "ship": "ships", "object": "objects"}
    check(kind in maps, "Неизвестный тип инженерной записи.")
    raw = action.get("record"); check(isinstance(raw, dict), "Нужна конкретная подтверждённая запись.")
    row = deepcopy(raw); ident = _text(row.get("id"), "ID")
    data = ensure(state); previous = data[maps[kind]].get(ident, {})
    row = {**deepcopy(previous), **row, "id": ident}
    check(row.get("side") in access.SIDES, "Укажите действительную сторону записи.")
    if kind in {"site", "dock", "object"}: _world(state, row.get("planet"))
    if kind == "site":
        check(not ident.startswith(AUTO_SITE_PREFIX), "Стандартная площадка утверждается автоматически.")
        _text(row.get("position"), "площадка"); _text(row.get("sector"), "сектор")
        _text(row.get("powerSource"), "питание")
        _ids(row.get("suitable"), "подходящие виды построек")
        for key in ("controlled", "accessible", "supplied", "powered"):
            check(type(row.get(key)) is bool, "Подтвердите поле "+key+".")
    elif kind == "crew":
        check(row.get("kind") in {"builders", "operators"}, "Укажите реальную бригаду или расчёт.")
        _world(state, row.get("location")); _ids(row.get("physicalIds"), "личный состав")
        check(type(row.get("available")) is bool, "Подтвердите доступность людей.")
        for crew in data["crews"].values():
            if crew["id"] != ident:
                check(not set(row["physicalIds"]).intersection(crew.get("physicalIds", [])), "Один человек не может находиться в двух расчётах или бригадах.")
    elif kind == "dock":
        _ids(row.get("positions"), "реальные ремонтные позиции")
        for key in ("working", "accessible", "controlled", "supplied"):
            check(type(row.get(key)) is bool, "Подтвердите поле "+key+".")
        for other in data["docks"].values():
            if other["id"] != ident:
                check(not set(row["positions"]).intersection(other.get("positions", [])), "Одна реальная позиция не входит в два ремонтных узла.")
        if "logistics" in state:
            _ids(row.get("classes"), "подтверждённые допустимые классы кораблей")
            _text(row.get("zone"), "фактическая зона орбитального дока")
            check(type(row.get("safeApproach")) is bool and type(row.get("powered")) is bool,
                  "Подтвердите безопасность подхода и питание дока.")
            if row.get("hub"):
                check(len(row["positions"])<=3,"На ремонтном хабе максимум три реальных дока.")
                if previous:
                    check(set(row["positions"]).issubset(previous.get("positions",[])),
                          "Дополнительная позиция хаба вводится только оплаченной 48-часовой сборкой.")
            row.update(passportConfirmed=True,needsConfirmation=False)
    elif kind == "ship":
        import formations
        _, unit, family = formations._get(state, row.get("fleet"))
        check(family.get("kind") == "fleet" and family.get("side") == row["side"], "Корабль должен относиться своему реальному флоту.")
        physical = {r.get("id") for r in unit.get("roster", [])}
        for reservation in state.get("formations", {}).get("reservations", {}).values():
            if reservation.get("recipient") == row["fleet"] and reservation.get("status") in {"active", "finishing"}:
                physical.update(reservation.get("physicalIds", []))
        check(ident in physical, "Корабль отсутствует в фактическом составе; ремонт не создаёт корабли.")
        _world(state, row.get("location")); _text(row.get("healthComponent"), "компонент H")
        check(type(row.get("alive")) is bool, "Укажите, уцелел ли реальный корабль.")
        check(previous.get("alive") is not False or row["alive"] is False, "Уничтоженный корабль нельзя воскресить изменением карточки.")
        _num(row.get("recoverableHealth"), "восстановимые H корабля")
        faults = row.get("faults")
        check(isinstance(faults, dict), "Нужен реестр конкретных неисправностей.")
        for fid, fault in faults.items():
            _text(fid, "ID неисправности")
            check(isinstance(fault, dict) and fault.get("kind") in {"hull", "system"} and type(fault.get("damaged")) is bool,
                  "Подтвердите тип и состояние неисправности.")
            _num(fault.get("health"), "восстановимые H"); _num(fault.get("powerDelta"), "возвращаемая P")
            check(not (previous.get("faults", {}).get(fid, {}).get("repairedBy") and fault.get("damaged")),
                  "Устранённая неисправность не используется повторно; новый фактический ущерб требует нового ID.")
    else:
        check(row.get("kind") in {"structure", "infrastructure"}, "Подтвердите вид реального военного объекта.")
        check(row.get("damageClass") in {"intact", "damaged", "destroyed"}, "A должен подтвердить фактический класс повреждения.")
        if row["kind"] == "infrastructure":
            check(row.get("type") in INFRASTRUCTURE, "Подтвердите склад, узел или крупный завод.")
            check(row.get("military", True) is True, "Эта смета относится к военной инфраструктуре подтверждённого класса.")
            row["military"] = True
        else:
            if previous:
                for key in ("kind", "type", "planet", "site", "sector", "position", "power", "maxHealth", "inBaseG"):
                    check(row.get(key) == previous.get(key), "Стационарная установка сохраняет тип, реальную позицию, исходный шаблон и связь с базовым G.")
            check(row.get("type") in TEMPLATES and type(row.get("inBaseG")) is bool,
                  "Запишите конкретный тип и принадлежность к базовому G или дополнительной установке.")
            t = TEMPLATES[row["type"]]
            check(row.get("power") == t["power"] and row.get("maxHealth") == t["maxHealth"], "Нужен точный утверждённый шаблон P/Hmax.")
            _num(row.get("health"), "H объекта")
            check(row["health"] <= row["maxHealth"], "H не превышает исходный Hmax.")
            check(not previous or row["health"] <= previous["health"], "Установка восстанавливается оплаченной работой, не изменением карточки.")
            check(row["damageClass"] == ("destroyed" if row["health"] == 0 else "damaged" if row["health"] < row["maxHealth"] else "intact"),
                  "Класс разрушения не соответствует реальной H.")
        if previous.get("damageClass") == "destroyed":
            check(row["damageClass"] == "destroyed", "Уничтоженное нельзя объявить просто повреждённым до полного восстановления.")
        if previous.get("operational") is False and row.get("operational") is True:
            check(False, "Работоспособность возвращается подтверждённой оплаченной работой.")
        row.update(classifiedBy=actor, classifiedAt=at.isoformat())
    # Live jobs freeze identities, targets and capacities; conditions may change.
    for job in data["jobs"].values():
        if job.get("status") in FINISHED: continue
        spec = job["spec"]
        involved = ident in {spec.get("site"), spec.get("crew"), spec.get("builders"), spec.get("dock"), spec.get("objectId")} or any(x["ship"] == ident for x in spec.get("manifest", []))
        if involved and previous:
            for key in ("side", "planet", "site", "fleet", "location", "healthComponent", "physicalIds", "positions", "type", "maxHealth", "power",
                        "sector", "position", "targetKinds", "protectedObject", "inBaseG", "crew"):
                if key in previous:
                    check(row.get(key) == previous[key], "Нельзя перенести или подменить цель/исполнителя действующей оплаченной работы.")
    row.update(updatedAt=at.isoformat(), updatedBy=actor)
    data[maps[kind]][ident] = row
    _audit(state, at, "configure_"+kind, ident, actor, action.get("reason"))


def apply(state, action, role, actor=None, rights=None, at=None):
    if not isinstance(action, dict) or not str(action.get("type", "")).startswith("installations_"): return False
    check(role in access.ADMIN_ROLES, "Подтверждение фактических объектов и работ доступно отдельному служебному полномочию A.")
    at = clock(at); work = deepcopy(state); settle(work, at); kind = action["type"]
    if kind == "installations_configure":
        _configure(work, action, actor, at)
    elif kind in {"installations_complete", "installations_resume", "installations_cancel"}:
        order = _order(work, action.get("id")); check(order is not None, "Нет связанной оплаченной сметы.")
        if kind == "installations_complete": complete_order(work, order, at, action.get("reason"))
        elif kind == "installations_resume": resume_order(work, order, at)
        else: cancel_order(work, order, at, action.get("reason"))
    elif kind == "installations_damage":
        _text(action.get("reason"), "подтверждённый результат эпизода")
        damage(work, action.get("id"), action.get("amount"), at, action.get("source"))
    else:
        raise ValueError("Неизвестное действие инженерного реестра.")
    settle(work, at)
    state.clear(); state.update(work)
    return True


def project(state, role, actor=None, rights=None, at=None):
    state = deepcopy(state); at = clock(at); settle(state, at); data = ensure(state)
    p = access.principal(role, actor, rights); commander = p["republicCommander"] or p["cisCommander"]
    sides = set(access.SIDES) if p["admin"] else {p["side"]} if p["member"] else set()
    public = {"id", "kind", "type", "side", "planet", "site", "sector", "stage", "position", "power", "health", "maxHealth",
              "targetKinds", "powered", "crewReady", "ammoReady", "supplied", "controlled", "operational", "inBaseG", "status",
              "damageClass", "workProgress", "suppressed", "protectedObject"}
    objects = []
    for obj in data["objects"].values():
        if obj.get("side") not in sides: continue
        objects.append(deepcopy(obj) if p["admin"] or commander else {k: deepcopy(v) for k, v in obj.items() if k in public})
    result = dict(staff=p["admin"], objects=objects, jobs=[])
    if p["admin"] or commander:
        result["jobs"] = [deepcopy(j) for j in data["jobs"].values() if j.get("side") in sides]
        result["sites"] = [deepcopy(site) for ident,site in data["sites"].items()
                           if site.get("side") in sides and not ident.startswith(AUTO_SITE_PREFIX)]
        result["sites"] += [site_record(state,AUTO_SITE_PREFIX+world["id"]+":"+kind)
                            for world in state.get("planets", []) if world.get("owner") in sides
                            for kind in SITE_LABELS]
        for key in ("crews", "docks", "ships"):
            result[key] = [deepcopy(row) for row in data[key].values() if row.get("side") in sides]
        result["templates"] = deepcopy(TEMPLATES)
    if p["admin"]: result["audit"] = deepcopy(data["audit"])
    return result
