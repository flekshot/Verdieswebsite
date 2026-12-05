"""LEAD-019 purchases, separate forces, periodic benefits and neutral agreements."""
from copy import deepcopy
from secrets import token_hex

GM = {"owner", "admin", "gm", "lead"}
SIDES = ("republic", "cis")
PRICES = {"recon": 5, "sabotage": 7, "armor": 5, "air": 5, "orbital": 5}
GROUP_COSTS = {"republic": [10, 17, 25], "cis": [23, 35, 50]}
COMPOSITIONS = {
    1: {"infantry": 2, "lightArmor": 1},
    2: {"infantry": 4, "armor": 2, "artillery": 1, "air": 1},
    3: {"infantry": 6, "armor": 3, "artillery": 2, "air": 1, "reserve": 1},
}
BONUSES = {
    "kamino": ("Камино", 3, "free_group", "republic", "Бесплатный запуск отдельной группы I"),
    "rishi": ("Риши", 2, "automatic_sabotage", "republic", "Автоматическая диверсия против КНС на один ход"),
    "rothana": ("Ротана", 3, "equipment_discount", None, "Скидка 2 ОР на бронетехнику или авиацию"),
    "ukio": ("Укио", 2, "income", None, "+1 ОР"),
    "molavar": ("Молавар", 3, "group_discount", None, "Скидка 3 ОР на отдельную группу"),
    "rodia": ("Родия", 3, "free_recon", None, "Бесплатная разведка"),
    "christophsis": ("Кристофсис", 1, "heavy", "cis", "Тяжёлое подкрепление, состав задаёт ведущий"),
    "ryloth": ("Рилот", 3, "resistance", "cis", "Отключение поддержки оккупанта на одну битву"),
    "hypori": ("Хайпори", 2, "hypori_discount", "cis", "Скидка 5 ОР на отдельную группу I"),
}
NEUTRALS = {
    "mandalore": ("Мандалор", 3, "temporary_defense"),
    "toydaria": ("Тойдария", 2, "income"),
    "nal-hutta": ("Нал Хатта", 3, "free_sabotage"),
    "ord-mantell": ("Орд-Мантелл", 3, "temporary_armor"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(value, low, high, label):
    require(type(value) is int and low <= value <= high, "Проверьте поле «" + label + "».")
    return value


def text(value, label, maximum=1000):
    require(isinstance(value, str) and 0 < len(value.strip()) <= maximum, "Проверьте поле «" + label + "».")
    return value.strip()


def choose(value, choices, label):
    require(isinstance(value, str) and value in choices, label)
    return value


def turn(state):
    return state["turn"]["number"]


def timestamp(at):
    return at.isoformat() if hasattr(at, "isoformat") else at


def ensure(state):
    model = state.setdefault("strategy", {})
    for key in ("groups", "purchases", "agreements", "grants", "temporary", "disruptions", "events"):
        model.setdefault(key, [])
    model.setdefault("config", {})
    return model


def find(rows, ident, label="Запись"):
    found = next((row for row in rows if row["id"] == ident), None)
    require(found is not None, label + " не найдена.")
    return found


def planet(state, ident):
    return find(state["planets"], ident, "Планета")


def event(state, side, pid, message, at, ref=None):
    ensure(state)["events"].append(dict(id=token_hex(8), at=timestamp(at), scope=side,
                                         planet=pid, text=message, ref=ref))


def ledger(state, side, amount, message, ident):
    from engine import movement
    movement(state, side, amount, message, ident, private=True)
    if amount:
        state["ledger"][-1]["scope"] = side


def source_available(state, code):
    import planet_features as pf, orders
    if code not in pf.SPECS:return False
    return pf.access(state,code,pf.beneficiary(state,code,orders.clock()),orders.clock())


def current_agreement(state, pid, at=None):
    import planet_features as pf, orders
    return pf.agreement(state,pid,at or orders.clock())


def valid_grant(state, grant):
    import planet_features as pf, orders
    at=orders.clock()
    return bool(not grant.get('used') and grant.get('expiresAt') and at<pf.instant(grant['expiresAt']) and pf.access(state,grant['source'],grant['side'],at))


def bonus_grant(state, source, side, category, tier=None):
    grants = ensure(state)["grants"]
    possible = [g for g in grants if (g["source"] == source or g.get("agreement") == source)
                and g["side"] == side and valid_grant(state, g)]
    require(possible, "Этот бонус сейчас недоступен или уже использован.")
    grant = possible[-1]
    kind = grant["kind"]
    good = ((kind in ("free_group", "hypori_discount") and category == "group" and tier == 1)
            or kind == "group_discount" and category == "group"
            or kind == "equipment_discount" and category in ("armor", "air")
            or kind == "free_recon" and category == "recon"
            or kind == "free_sabotage" and category == "sabotage")
    require(good, "Бонус не подходит этой покупке.")
    return grant


def quote(state, side, category, base, source=None, tier=None):
    import planet_features as pf, orders
    sku='group_'+str(tier) if category=='group' else 'support_'+category if category in ('armor','air','orbital') else category
    offers=pf.offers(state,side,{'sku':sku,'basePrice':base},orders.clock())
    if source:offers=[o for o in offers if o['source']==source or o['id']==source]
    if source:require(offers,'Этот бонус сейчас недоступен или не подходит покупке.')
    best=max(offers,key=lambda x:x['amount'],default=None)
    return (max(0,base-best['amount']),best['id']) if best else (base,None)


def use_grant(state, token, reference):
    if token:
        import planet_features as pf, orders
        pf.consume_offer(state,token,reference,orders.clock())


def quote_operation(state, op):
    return quote(state, "republic", op["kind"], state["tariffs"].get(op["kind"], 0), op.get("strategyBonus"))


def consume_operation(state, op, token):
    use_grant(state, token, op["id"])
    if token:
        op["strategyGrant"] = token


def configure(state, action, at):
    import planet_features as pf
    cfg={k:action[k] for k in ('heavyAsset','heavyCount','targetSupport') if k in action}
    pf.apply(state,{'type':'feature_configure','planet':action.get('planet'),'config':cfg,'reason':action.get('reason')},'owner',None,{},at)


def automatic_bonus(state, grant, config, at):
    code = grant["source"]
    if grant["kind"] == "income":
        ledger(state, grant["side"], 1, "Периодический доход Укио", grant["id"])
        grant["used"] = "credited"
    elif grant["kind"] == "heavy":
        state["inventory"]["cis"][config["heavyAsset"]]["ready"] += config["heavyCount"]
        grant["used"] = "credited"
    elif grant["kind"] == "automatic_sabotage":
        p = planet(state, config["targetPlanet"])
        obj = p["stages"][config["targetStage"]]
        if p["owner"] != "cis" or obj["owner"] != "cis" or not obj["working"] or obj.get("destroyed"):
            return False
        obj["working"] = False
        obj["strategyDisabled"] = grant["id"]
        ensure(state)["disruptions"].append(dict(id=grant["id"], source=code, planet=p["id"], stage=config["targetStage"],
            owner="cis", turn=turn(state), end=turn(state)+1, status="active", side="republic"))
        grant["used"] = "sabotage"
        event(state, "republic", p["id"], "Разведсеть Риши отключила объект «" + obj["name"] + "» на один ход.", at, grant["id"])
        from frontline import record, fresh
        record(state.setdefault("frontline", fresh()), "bonus:" + grant["id"], at, p["id"], "bonus", "Диверсия разведсети Риши")
    elif grant["kind"] == "resistance":
        dep = next((d for d in state.get("frontline", {}).get("deployments", []) if d["id"] == config["targetSupport"]), None)
        if not dep or dep["count"] <= 0 or dep["side"] != "cis" or dep["planet"] != "ryloth" or dep.get("suppressedBy"):
            return False
        dep["suppressedBy"] = grant["id"]
        ensure(state)["disruptions"].append(dict(id=grant["id"], source=code, planet="ryloth", deployment=dep["id"],
            turn=turn(state), end=None, status="active", side="republic"))
        grant["used"] = "sabotage"
        event(state, "republic", "ryloth", "Сопротивление отключило поддержку оккупанта на одну битву.", at, grant["id"])
    return True


def process_bonuses(state, at):
    import planet_features as pf
    pf.periodic(state,at)


def process_agreements(state, at):
    import planet_features as pf
    pf.periodic(state,at)


def expire(state, at):
    import planet_features as pf
    model=ensure(state)
    for agreement in model['agreements']:
        if agreement.get('status')!='ended' and agreement.get('expiresAt') and pf.instant(at)>=pf.instant(agreement['expiresAt']):
            agreement['status']='expired'
    for row in model['temporary']:
        if row.get('expiresAt') and pf.instant(at)>=pf.instant(row['expiresAt']) and row.get('status') in ('available','assigned'):
            row['status']='finishing_battle' if row.get('inBattle') else 'withdrawing'
    for row in model['disruptions']:
        if row.get('endAt') and row.get('status')=='active' and pf.instant(at)>=pf.instant(row['endAt']):row['status']='expired'


def open_turn(state, at):
    expire(state, at)
    from engine import recompute
    recompute(state)
    process_bonuses(state, at)


def launch(state, action, at):
    from engine import linked
    side = choose(action.get("side"), SIDES, "Укажите сторону.")
    tier = integer(action.get("tier"), 1, 3, "Уровень группы")
    p = planet(state, action.get("planet"))
    stage = integer(action.get("stage"), 0, len(p["stages"])-1, "Целевой рубеж")
    require(p["stages"][stage]["owner"] in (*SIDES,"neutral") and p["stages"][stage]["owner"] != side, "Выберите объект противника.")
    require(linked(state, p, side), "Цель недоступна по маршрутам снабжения своей стороны.")
    require(stage == 0 or p["stages"][stage-1]["owner"] == side or p["owner"] == side,
            "Сначала обеспечьте доступ к предшествующему рубежу.")
    model = ensure(state)
    require(side != "cis" or not any(g["side"] == "cis" and g["turn"] == turn(state) for g in model["groups"]),
            "В этом стратегическом ходе КНС уже запустила отдельную покупаемую группу.")
    title = text(action.get("title"), "Задача группы", 240)
    cost, token = quote(state, side, "group", GROUP_COSTS[side][tier-1], action.get("bonus"), tier)
    ident = token_hex(8)
    ledger(state, side, -cost, "Отдельная группа " + str(tier) + " · " + title, ident)
    use_grant(state, token, ident)
    units = deepcopy(COMPOSITIONS[tier])
    model["groups"].append(dict(id=ident, side=side, tier=tier, planet=p["id"], stage=stage, title=title, turn=turn(state),
        status="active", cost=cost, bonus=action.get("bonus"), composition=units, remaining=deepcopy(units),
        at=timestamp(at), outcome=None, report=None, releases=[], effects=[]))
    event(state, side, p["id"], "Отправлена отдельная наступательная группа «" + title + "»", at, ident)


def group_effects(state, group, effects):
    p = planet(state, group["planet"])
    obj = p["stages"][group["stage"]]
    require(isinstance(effects, list) and len(effects) <= 5, "Проверьте фактические последствия.")
    seen = set()
    result = []
    for effect in sorted(effects, key=lambda x:isinstance(x, dict) and x.get("kind") == "capture"):
        require(isinstance(effect, dict), "Проверьте запись последствия.")
        kind = choose(effect.get("kind"), ("capture", "disable", "destroy", "defense", "blockade"), "Неизвестное последствие.")
        require(kind not in seen and not (kind in ("disable", "destroy") and seen & {"disable", "destroy"}), "Последствие указано повторно.")
        seen.add(kind)
        require(obj["owner"] != group["side"], "Состояние цели изменилось. Фиксируйте только реальные новые последствия.")
        if kind == "capture":
            require(group["stage"] == 0 or p["stages"][group["stage"]-1]["owner"] == group["side"] or p["owner"] == group["side"],
                    "Доступ к рубежу утрачен.")
            obj["owner"] = group["side"]
            if group["stage"] == 0:
                p["blocked"] = False
            if group["stage"] == 1:
                p["corridor"] = group["side"]
            if group["side"] == "cis" and group["stage"] <= 1:
                p["handedOver"] = False
            result.append("Захвачен объект «" + obj["name"] + "»")
        elif kind in ("disable", "destroy"):
            require(not obj.get("destroyed") and (obj["working"] or kind == "destroy"), "Объект уже выведен из строя.")
            obj["working"] = False
            obj.pop("strategyDisabled", None)
            if kind == "destroy":
                obj["destroyed"] = True
            result.append(("Уничтожен" if kind == "destroy" else "Остановлен") + " объект «" + obj["name"] + "»")
        elif kind == "defense":
            amount = integer(effect.get("count"), 1, p["defense"], "Фактическая потеря базовой обороны")
            p["defense"] -= amount
            result.append("Потеря базовой обороны — " + str(amount))
        else:
            require(group["stage"] == 0 and not p["blocked"], "Блокаду можно подтвердить по бою за открытую орбиту.")
            p["blocked"] = True
            result.append("Установлена блокада")
    if (p["owner"] != group["side"]
            and any(effect.get("kind") == "capture" for effect in effects)
            and all(stage["owner"] == group["side"] for stage in p["stages"])):
        p.update(owner=group["side"], defense=1, restored=False, blocked=False, corridor=None, handedOver=False)
        from engine import entry
        entry(state, "world", "Подтверждён полный контроль над планетой «" + p["name"] + "»", ref=group["id"])
        state["history"][-1]["planetIds"] = [p["id"]]
    return result


def resolve_group(state, action, at):
    model = ensure(state)
    group = find(model["groups"], action.get("id"), "Группа")
    require(group["status"] == "active", "Исход этой группы уже подтверждён.")
    result = choose(action.get("outcome"), ("success", "partial", "failure", "withdrawn"), "Выберите исход.")
    remaining = action.get("remaining")
    require(isinstance(remaining, dict) and set(remaining) == set(group["composition"]), "Укажите остаток каждой части группы.")
    remaining = {key:integer(remaining[key], 0, maximum, "Остаток " + key) for key, maximum in group["composition"].items()}
    effects = action.get("effects", [])
    require(result in ("success", "partial") or not effects, "Этот исход не даёт захвата и поражения противника.")
    group.update(report=text(action.get("report"), "Фактический результат"), remaining=remaining,
                 outcome=result, status="resolved", resolvedAt=timestamp(at), effects=group_effects(state, group, effects))
    import autonomy
    autonomy.resolve_initial(state,group,at)
    from defense import observe
    if result != "withdrawn":
        observe(state, group["planet"], group["side"], "Боевой контакт отдельной группы", at, "group:" + group["id"])
    from frontline import fresh, record
    record(state.setdefault("frontline", fresh()), "group:" + group["id"], at, group["planet"], "group", group["report"])
    event(state, group["side"], group["planet"], "Завершена отдельная операция. " + group["report"], at, group["id"])


def buy(state, action, at):
    from engine import linked
    side = choose(action.get("side"), SIDES, "Укажите сторону.")
    item = choose(action.get("item"), PRICES, "Выберите действующую стратегическую покупку.")
    p = planet(state, action.get("planet"))
    require(p["owner"] != side or item in ("armor","air","orbital"), "Разведка и диверсия требуют подходящей чужой цели.")
    if item in ("armor", "air", "orbital"):
        require(p["owner"] == side and p.get("supplied") and not p["blocked"], "Для доставки нужна своя снабжаемая планета.")
    stage = None
    if item == "sabotage":
        stage = integer(action.get("stage"), 0, len(p["stages"])-1, "Объект диверсии")
        require(p["stages"][stage]["owner"] != side and p["stages"][stage]["working"], "Укажите работающий объект противника.")
        require(linked(state, p, side), "Диверсионная цель недостижима по доступным маршрутам.")
    cost, token = quote(state, side, item, state.get("tariffs", {}).get(item, PRICES[item]), action.get("bonus"))
    ident = token_hex(8)
    ledger(state, side, -cost, "Стратегическая покупка · " + item, ident)
    use_grant(state, token, ident)
    row = dict(id=ident, side=side, item=item, planet=p["id"], stage=stage, turn=turn(state),
               cost=cost, bonus=action.get("bonus"), status="pending" if item == "sabotage" else "done", at=timestamp(at))
    if item == "recon":
        from defense import observe
        row["snapshot"] = observe(state, p["id"], side, "Разведка", at, ident)["id"]
    elif item in ("armor", "air", "orbital"):
        state["inventory"][side][item]["ready"] += 1
    ensure(state)["purchases"].append(row)
    event(state, side, p["id"], "Учтена стратегическая покупка «" + item + "»", at, ident)


def sabotage_result(state, action, at):
    row = find(ensure(state)["purchases"], action.get("id"), "Диверсия")
    require(row["item"] == "sabotage" and row["status"] == "pending", "Этот результат уже учтён.")
    require(type(action.get("success")) is bool, "Укажите результат диверсии.")
    message = text(action.get("report"), "Фактический результат")
    if action["success"]:
        obj = planet(state, row["planet"])["stages"][row["stage"]]
        require(obj["owner"] != row["side"] and obj["working"] and not obj.get("destroyed"), "Цель больше недоступна для диверсии.")
        obj["working"] = False
        obj.pop("strategyDisabled", None)
    row.update(status="done", success=action["success"], report=message, resolvedAt=timestamp(at))
    from frontline import fresh, record
    record(state.setdefault("frontline", fresh()), "purchase:" + row["id"], at, row["planet"], "sabotage", message)
    event(state, row["side"], row["planet"], "Подтверждён результат диверсии. " + message, at, row["id"])


def agreement(state, action, at):
    import planet_features as pf
    from datetime import timedelta
    pid=choose(action.get('planet'),NEUTRALS,'Выберите исходно независимый мир.')
    p=planet(state,pid);side=choose(action.get('side'),SIDES,'Выберите сторону.')
    require(p['owner']=='neutral','Соглашение сохраняет независимость и не покупает захваченный мир.')
    old=current_agreement(state,pid,at)
    require(not old or old['side']==side,'У мира уже действует соглашение другой стороны.')
    ident=action.get('_fulfillmentId') or token_hex(8)
    cost=pf.agreement_price(state,side)
    if not action.get('_prepaid'):ledger(state,side,-cost,'Соглашение · '+p['name'],ident)
    start=pf.instant(at);end=(pf.instant(old['expiresAt']) if old else start)+timedelta(hours=72)
    if old:old.update(expiresAt=pf.stamp(end),renewedAt=pf.stamp(at),renewalCost=cost)
    else:ensure(state)['agreements'].append(dict(id=ident,planet=pid,side=side,startAt=pf.stamp(start),expiresAt=pf.stamp(end),cost=cost,status='active',at=pf.stamp(at)))
    pf.sync_transit(state,at)
    from engine import recompute
    recompute(state);pf.periodic(state,at)
    event(state,side,pid,'Соглашение: 72 часа; продление не сбрасывает перезарядку.',at,ident)


def configure_agreement(state, action, at):
    raise ValueError('Срок соглашения — 72 реальных часа; первая выдача проверяется автоматически по общепланетной перезарядке.')


def battle(state, kind, ident):
    if kind == "operation":
        row = find(state["operations"], ident, "Вылет")
        require(row["status"] in ("published", "active") and row["kind"] in ("assault", "space", "defense", "sabotage"), "Выберите предстоящий или активный боевой вылет.")
    elif kind == "threat":
        row = find(state.get("frontline", {}).get("threats", []), ident, "Угроза")
        require(row["status"] != "resolved", "Угроза уже разрешена.")
    else:
        row = find(ensure(state)["groups"], ident, "Группа")
        require(row["status"] == "active", "Операция группы уже завершена.")
    return row


def support(state, action, at):
    row = find(ensure(state)["temporary"], action.get("id"), "Временное усиление")
    require(row["status"] == "available" and turn(state) < row["expiresTurn"], "Усиление уже занято или срок истёк.")
    agreement_row = current_agreement(state, row["source"])
    require(agreement_row and agreement_row["id"] == row["agreement"], "Право на нейтральную поддержку закончилось.")
    kind = choose(action.get("battleType"), ("operation", "threat", "group"), "Выберите вид боевого события.")
    target = battle(state, kind, action.get("battle"))
    from engine import linked
    p = planet(state, target["planet"])
    require(linked(state, p, row["side"]), "Место боя недоступно для доставки усиления.")
    if row["source"] == "mandalore":
        require(p["owner"] == row["side"], "Оборонительное подразделение защищает территорию получателя.")
    row.update(status="assigned", planet=p["id"], battleType=kind, battle=target["id"])
    event(state, row["side"], p["id"], "Временное усиление назначено на боевое событие", at, row["id"])


def support_rows(state, pid):
    rows = []
    for row in state.get("strategy", {}).get("temporary", []):
        if row["status"] == "assigned" and row["planet"] == pid and turn(state) < row["expiresTurn"]:
            rows.append(dict(id=row["id"], planet=pid, scope=row["side"], side=row["side"], domain="ground",
                name="Временное оборонительное подразделение" if row["asset"] == "garrison" else "Временная бронетехника",
                benefit="Поддержка по соглашению с " + NEUTRALS[row["source"]][0], ends="До завершения назначенного боя или срока участия"))
    return rows


def finish_battle(state, kind, ident, pid, at):
    model = ensure(state)
    for row in model["temporary"]:
        if row["status"] == "assigned" and (row["battleType"], row["battle"]) == (kind, ident):
            row["status"] = "used"
            event(state, row["side"], row["planet"], "Завершено участие временного усиления", at, row["id"])
    for row in model["disruptions"]:
        if row["source"] == "ryloth" and row["status"] == "active" and row["planet"] == pid:
            row["status"] = "used"
            row["battle"] = ident
            dep = next((d for d in state.get("frontline", {}).get("deployments", []) if d["id"] == row["deployment"]), None)
            if dep and dep.get("suppressedBy") == row["id"]:
                dep.pop("suppressedBy", None)
            event(state, row["side"], pid, "Завершена битва с диверсией сопротивления", at, row["id"])


def after(before, state, action, at):
    kind = action["type"]
    expire(state, at)
    model = ensure(state)
    for row in model["disruptions"]:
        if row["status"] != "active" or row["source"] != "rishi":
            continue
        obj = planet(state, row["planet"])["stages"][row["stage"]]
        explicit = kind == "set_object" and action.get("planet") == row["planet"] and action.get("stage") == row["stage"]
        if (explicit or obj.get("destroyed") or obj["owner"] != row["owner"]
                or obj["working"] or obj.get("strategyDisabled") != row["id"]):
            if obj.get("strategyDisabled") == row["id"]:
                obj.pop("strategyDisabled", None)
            row["status"] = "superseded"
    if kind == "finish_operation":
        op = find(state["operations"], action["id"])
        if op["kind"] in ("assault", "space", "defense", "sabotage"):
            finish_battle(state, "operation", op["id"], op["planet"], at)
    elif kind == "front_resolve":
        threat = find(state.get("frontline", {}).get("threats", []), action["id"])
        finish_battle(state, "threat", threat["id"], threat["planet"], at)
    elif kind == "strategy_resolve":
        group = find(model["groups"], action["id"])
        finish_battle(state, "group", group["id"], group["planet"], at)


def apply(state, action, role, actor, rights, at):
    require(role in GM, "Экономическое решение подтверждает ведущий.")
    require(state["turn"]["status"] == "open", "Сначала откройте стратегический ход.")
    kind = action["type"]
    if kind == "strategy_config":
        configure(state, action, at)
    elif kind == "strategy_launch":
        launch(state, action, at)
    elif kind == "strategy_resolve":
        resolve_group(state, action, at)
    elif kind == "strategy_buy":
        buy(state, action, at)
    elif kind == "strategy_sabotage_result":
        sabotage_result(state, action, at)
    elif kind == "strategy_agreement":
        agreement(state, action, at)
    elif kind == "strategy_agreement_config":
        configure_agreement(state, action, at)
    elif kind == "strategy_support":
        support(state, action, at)
    elif kind == "strategy_support_end":
        row = find(ensure(state)["temporary"], action.get("id"))
        require(row["status"] in ("assigned", "available"), "Участие уже завершено.")
        row.update(status="used", report=text(action.get("report"), "Подтверждение окончания участия"))
    elif kind == "strategy_publish":
        group = find(ensure(state)["groups"], action.get("id"), "Группа")
        scope = choose(action.get("scope"), ("public", "republic", "cis"), "Выберите аудиторию.")
        row = {k:deepcopy(v) for k,v in group.items() if k != "releases"}
        group["releases"].append(dict(scope=scope, at=timestamp(at), snapshot=row))
        event(state, scope, group["planet"], "Опубликована сводка об отдельной группе «" + group["title"] + "»", at, group["id"])
    else:
        raise ValueError("Неизвестная стратегическая команда.")


def project(state, role, actor, rights, at):
    import planet_features as pf
    model=ensure(deepcopy(state));staff=role in GM
    rights=rights or {};sides=[side for side in SIDES if rights.get(side) or rights.get('repMember' if side=='republic' else 'cisMember')]
    visible=lambda scope:staff or scope=='public' or scope in sides
    features=pf.project(state,role,rights,at)
    bonuses=[]
    for p in features['worlds']:
        if not visible(p['side']):continue
        for f in p['features']:
            bonuses.append(dict(id=p['id']+'/'+f['id'],planet=p['id'],name=p['name']+' · '+f['label'],period=f['hours']/24,
                periodHours=f['hours'],firstTurn=None,nextTurn=None,nextAt=f.get('nextAt'),available=f.get('ready',False) and p.get('accessible',False),
                status='Готово при выполнении условий' if f.get('ready') else 'Перезарядка',side=p['side'],description=p['description'],config=p.get('config',{})))
    return {'staff':staff,'groupCosts':deepcopy(GROUP_COSTS),'compositions':deepcopy(COMPOSITIONS),'prices':dict(PRICES),
        'groups':[deepcopy(g) for g in model['groups'] if visible(g['side'])],
        'purchases':[deepcopy(g) for g in model['purchases'] if visible(g['side'])],
        'agreements':[deepcopy(g) for g in model['agreements'] if visible(g['side'])],
        'temporary':[deepcopy(g) for g in model['temporary'] if visible(g['side'])],
        'disruptions':[deepcopy(g) for g in model['disruptions'] if visible(g.get('side'))],
        'events':[deepcopy(g) for g in model['events'] if visible(g['scope'])],
        'grants':[deepcopy(g) for g in model['grants'] if visible(g['side'])],'bonuses':bonuses}


# Shared authoritative hooks used by the three stores.
def commerce_offers(state,side,item,at):
    import planet_features as pf
    return pf.offers(state,side,item,at)

def consume_commerce_offer(state,offerId,orderId,at):
    import planet_features as pf
    return pf.consume_offer(state,offerId,orderId,at)

def commerce_sabotage_surcharge(state,item,at):
    import planet_features as pf
    return pf.sabotage_surcharge(state,item,at)

def consume_commerce_sabotage_surcharge(state,item,at):
    import planet_features as pf
    return pf.consume_sabotage_surcharge(state,item,item["id"],at)

def validate_commerce_support(state,item,at):
    import planet_features as pf
    return pf.validate_support(state,item,at)


def validate_commerce_route(state,route,side,at=None,allowHostile=False):
    from engine import allowed_transit
    path=route.get('path',[])
    require(isinstance(path,list) and path and path[0]==route.get('source') and path[-1]==route.get('destination'),'Маршрут должен явно соединять источник с назначением.')
    require(len(path)==len(set(path)),'Маршрут не должен содержать циклы.')
    edges={frozenset(e) for e in state['edges']};blocked={frozenset(e) for e in state['blockedEdges']}
    for i,pid in enumerate(path):
        p=planet(state,pid)
        require(not p.get('blocked'),'Маршрут закрыт блокадой.')
        if i<len(path)-1 or not allowHostile:require(allowed_transit(p,side),'Нет реального права прохода через '+p['name'])
        if i:require(frozenset(path[i-1:i+1]) in edges and frozenset(path[i-1:i+1]) not in blocked,'На карте нет открытого участка маршрута.')
