"""LEAD-023/025 procurement: three stores, voted plans and one treasury.

All mutations are applied to a copy and committed together by ``apply``. The
outer store must additionally use its existing version check/write transaction.
Unit characteristics, travel times and assignments are approved records; this
module deliberately does not invent them from the strategic damage benchmarks.
"""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from math import isfinite
from secrets import token_hex

import access

from commerce_catalog import CATALOG, CATALOG_VERSION, SHOPS, _PACKS, _sku, industry, installations, logistics, reserve_army


def _physical_module(order):
    category=order.get('category')
    for module in (installations,logistics,industry,reserve_army):
        if category in module.CATEGORIES:return module
    return None


def _local_ground(order,component=None):
    spec=order.get('jobSpec',{});component=component or order
    return bool(spec.get('kind') not in {'overhaul','supply_repair','dock','repair_dock','engineer','ship','relocate'}
                and (order.get('category') in installations.CATEGORIES | industry.CATEGORIES | reserve_army.CATEGORIES
                     or order.get('category')=='repair' and spec.get('kind')=='tech_repair')
                and component.get('source')==component.get('destination') and component.get('source'))


REINFORCEMENTS = {"temporary","permanent","complex"}
COMMON = {"repair_light","repair_heavy","transport","route_recon","stabilization","supply",
          "ammo","energy","droid_repair","engineering","relay","evacuation"}
FIELD_CONSUMABLES = {"ammo","energy","droid_repair","engineering","relay","evacuation"}
COMMON_PACKAGES = {"temp_infantry", "perm_infantry", "temp_armor", "perm_armor"}
TERMINAL = {"completed","lost","withdrawn","cancelled"}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def clock(at=None):
    if at is None:
        from orders import clock as current
        at=current()
    value=access.stamp(at)
    check(value is not None, "Нужна действительная дата и время.")
    return value


def _text(value, label, maximum=1000):
    check(isinstance(value,str) and 0<len(value.strip())<=maximum, "Проверьте поле «"+label+"».")
    return value.strip()


def _number(value,label,minimum=0):
    check(type(value) in (int,float) and isfinite(value) and value>=minimum, "Нужно проверяемое значение «"+label+"».")
    return value


def _integer(value,label,minimum=0):
    check(type(value) is int and value>=minimum,"Нужно целое значение «"+label+"».")
    return value


def ensure(state):
    c=state.setdefault("commerce",{})
    for key in ("plans","polls","orders","budgets","fulfillments","audit"):
        c.setdefault(key,[])
    for key in ("templates","routes","assignments","assets","repairPoints","discounts","discountReservations","stabilizationAttempts","supplyBreaks"):
        c.setdefault(key,{})
    c.setdefault("schema",1)
    return c


def _v30_repair(state, order):
    return state.get('rulesSchema')=='3.0' and order.get('category')=='repair'


def repair_queue(state, ident):
    """One named physical position is shared by every service using it."""
    point=ensure(state)['repairPoints'].get(ident)
    if not point or not point.get('planet') or not point.get('position'):return None
    if point.get('dock'):return 'dock:'+point['dock']+':'+point['position']
    if point.get('hub'):return 'repair:'+point['hub']+':'+point['position']
    if point.get('domain') not in {'ground','orbital'}:return None
    return ('ground:' if point['domain']=='ground' else 'orbital-repair:')+point['planet']+':'+point['position']


def repair_point_condition(state, ident, side, planet, kind, at=None, *, neutral_agreement=False):
    at=clock(at);point=ensure(state)['repairPoints'].get(ident)
    if not point:return 'Паспорт реальной ремонтной позиции требует подтверждения A.'
    if not planet or point.get('planet')!=planet or point.get('side')!=side:
        return 'Место и сторона реальной ремонтной позиции не подтверждены.'
    world=next((p for p in state.get('planets',[]) if p.get('id')==planet),None)
    if not world or not (world.get('owner')==side or neutral_agreement and world.get('owner')=='neutral'):
        return 'Нет военного контроля или действующего права на эту ремонтную площадку.'
    if not point.get('position') or not point.get('physicalIds'):
        return 'Нужны реальная позиция, оборудование и исполнители ремонта.'
    if not all(point.get(key) is True for key in ('controlled','accessible','functional')):
        return 'Ремонтная позиция недоступна, неисправна или не контролируется своей стороной.'
    if kind not in point.get('suitableKinds',[]):return 'Паспорт позиции не допускает этот фактический тип объекта.'
    expected='orbital' if kind=='ship_system' else 'ground'
    if point.get('domain')!=expected:return 'Не подтверждена нужная наземная или орбитальная зона ремонта.'
    if not industry.power_available(state,dict(point,mainPowered=point.get('powered') is True,
            functional=point.get('functional') is True,running=True),at):
        return 'Нет действующего питания реальной ремонтной позиции.'
    if point.get('hub'):
        hub=state.get('industry',{}).get('hubs',{}).get(point['hub'],{})
        if hub.get('side')!=side or hub.get('planet')!=planet or not hub.get('operational') or point['position'] not in hub.get('groundPositions',[]):
            return 'Реальная наземная позиция ремонтного хаба недоступна.'
    if expected=='ground':
        if installations._battle(state,planet,point.get('sector')):return 'Наземный бой мешает безопасной работе ремонтной позиции.'
    else:
        dock=state.get('installations',{}).get('docks',{}).get(point.get('dock'),{})
        if dock.get('side')!=side or dock.get('planet')!=planet or point['position'] not in dock.get('positions',[]):
            return 'Для корабельной подсистемы нужен подтверждённый действительный док.'
        if not all(dock.get(key) is True for key in ('working','accessible','controlled','safeApproach')) or not dock.get('zone') or not dock.get('classes'):
            return 'Не подтверждены работоспособность, классы, зона и безопасный подход реального дока.'
        if not industry.power_available(state,dock['id'],at):return 'Нет питания реального орбитального дока.'
        if installations._blocked(state,planet,side,at):return 'Орбитальная блокада препятствует корабельному ремонту.'
    return None


def _repair_ship(state, asset):
    return next((ship for ship in state.get('installations',{}).get('ships',{}).values()
        if ship.get('id')==asset.get('ship') or any(fid==asset.get('id') or fault.get('asset')==asset.get('id')
            for fid,fault in ship.get('faults',{}).items())),None)


def work_condition(state, order, at=None):
    """Conditions only; industry is the sole clock and material ledger."""
    if not _v30_repair(state,order):return 'Материальный адаптер предназначен обычному ремонту v3.0.'
    if not order.get('paidAt') or not order.get('arrivedAt'):return 'Нужны реальная оплата и доставка ремонта.'
    asset=ensure(state)['assets'].get(order.get('asset'),{})
    if asset.get('side')!=order.get('side') or asset.get('alive') is not True or asset.get('damaged') is not True:
        return 'Собственный уцелевший повреждённый объект не подтверждён.'
    spec=order.get('spec',order.get('jobSpec',{}));planet=spec.get('planet')
    if not asset.get('location') or asset.get('location')!=planet:return 'Фактическое место ремонтируемого объекта не подтверждено.'
    if asset.get('repairPoint')!=order.get('repairPoint') or asset.get('repairAvailable') is not True:
        return 'Объект не находится у своей действующей ремонтной позиции.'
    if asset.get('inBattle') or asset.get('featureTask') or _feature_repair_busy(state,asset):
        return 'Объект участвует в бою или уже занят другой фактической ремонтной задачей.'
    reason=repair_point_condition(state,order.get('repairPoint'),order['side'],planet,asset.get('kind'),at)
    if reason:return reason
    point=ensure(state)['repairPoints'][order['repairPoint']]
    if spec.get('position')!=point.get('position') or spec.get('domain')!=point.get('domain'):
        return 'Фактическая позиция отличается от сохранённой оплаченной сметы.'
    if asset.get('recipient') and _position(state,asset['recipient']) not in (None,planet):
        return 'Соединение находится в другом месте; фактическое размещение ремонта изменилось.'
    if order.get('sku')=='repair_ship':
        ship=_repair_ship(state,asset)
        dock=state.get('installations',{}).get('docks',{}).get(point.get('dock'),{})
        if not ship or ship.get('alive') is not True or ship.get('location')!=planet:
            return 'Не подтверждены реальный уцелевший корабль и его положение у дока.'
        if ship.get('class') not in dock.get('classes',[]):return 'Фактический класс корабля не допускается паспортом дока.'
    try:installations.guard_asset_repair(state,asset,order.get('id'))
    except ValueError as exc:return str(exc)
    return None


def _register_repair(state, order, at):
    if not _v30_repair(state,order) or order.get('status') in TERMINAL or order.get('materialEngine'):return
    if not order.get('paidAt') or not (order.get('arrivedAt') or order.get('workStartedAt')):return
    asset=ensure(state)['assets'].get(order.get('asset'),{})
    point=ensure(state)['repairPoints'].get(order.get('repairPoint') or asset.get('repairPoint'),{})
    spec=deepcopy(order.get('jobSpec') or {})
    planet=spec.get('planet') or asset.get('location')
    order.setdefault('workStartedAt',order.get('arrivedAt',at.isoformat()))
    order.setdefault('workSeconds',0);order.setdefault('requiredSeconds',86400)
    order.setdefault('repairPoint',asset.get('repairPoint'))
    if not planet or not point or not repair_queue(state,order.get('repairPoint')):
        order.update(status='paused',workRate=0,lastWorkAt=at.isoformat(),materialRegistrationPending=True,
            pauseReason='Сохранённая работа ждёт подтверждения фактического места и паспорта ремонтной позиции.')
        return
    spec.update(kind='ship_repair' if order['sku']=='repair_ship' else 'tech_repair',planet=planet,
        repairPoint=order['repairPoint'],position=spec.get('position',point.get('position')),
        domain=spec.get('domain',point.get('domain')),physicalExecutors=list(point.get('physicalIds',[])),hours=24)
    order['spec']=spec;order.setdefault('jobSpec',deepcopy(spec));order['planet']=planet
    order.pop('materialRegistrationPending',None)
    industry.register_work(state,order,queue=repair_queue(state,order['repairPoint']),kind=spec['kind'],
        accelerated=order['sku']!='repair_ship',engineer=False,materials=3,at=at,source='commerce')


def material_terminal(state, order, at=None):
    if not _v30_repair(state,order) or order.get('status') in TERMINAL:return False
    asset=ensure(state)['assets'].get(order.get('asset'),{})
    ship=_repair_ship(state,asset) if order.get('sku')=='repair_ship' else None
    if asset.get('alive') is not False and not (ship and ship.get('alive') is False):return False
    at=clock(at);_withdraw(state,order,at,lost=True)
    order.update(status='lost',workRate=0,lostAt=at.isoformat(),refund=0,
        failureReason='Фактический объект уничтожен; работа прекращена без возврата оплаты.')
    return True


def complete_material_work(state, order, at=None):
    at=clock(at)
    if order.get('status')=='completed':return order
    if material_terminal(state,order,at):return order
    reason=work_condition(state,order,at)
    check(not reason,reason or 'Условия ремонта не выполнены.')
    check(order.get('workSeconds',0)>=order.get('requiredSeconds',86400)-1e-6,'Не выполнены 24 базовых часа ремонта.')
    check(not state.get('_deferWorkCompletionAt') or clock(state['_deferWorkCompletionAt'])!=at,
          'Сначала учитывается подтверждённое изменение состояния объекта.')
    import formations
    for component in order.get('components',[]):
        if component.get('powerDelta',0)>0 and not formations.arrive(state,component['id'],at):
            order.update(status='paused',workRate=0,pendingCompletionAt=at.isoformat(),
                pauseReason='Завершённый ремонт ожидает фактического объединения получателя.')
            return order
    industry._release_shift(state,order,at)
    asset=ensure(state)['assets'][order['asset']]
    asset.update(damaged=False,repairedAt=at.isoformat(),repairedBy=order['id'])
    if asset['id'] in state.get('features',{}).get('assets',{}):
        state['features']['assets'][asset['id']].update(damaged=False,repairedAt=at.isoformat())
    if order['sku']=='repair_ship':installations.complete_asset_repair(state,order['asset'],order['id'],at)
    order.update(status='completed',workRate=0,completedAt=at.isoformat(),reason='Фактический материальный ремонт завершён.')
    for component in order.get('components',[]):component.update(status='completed',completedAt=at.isoformat())
    order.pop('pauseReason',None);order.pop('pendingCompletionAt',None)
    _fulfill(state,order,at,{'physicalApplied':True});acknowledge(state,order['id'])
    _audit(ensure(state),at,'system','material_repair_complete',order['id'],order['reason'])
    return order


def _find(rows,ident,label="Запись"):
    row=next((x for x in rows if x.get("id")==ident),None)
    check(row is not None,label+" не найдена или недоступна.")
    return row


def _day(state,at,*,planning=False):
    calendar = state.get("cadence") or {}
    anchor = access.stamp(calendar.get("anchor"))
    if not calendar.get("activatedAt") or anchor is None or at < anchor:
        if planning:
            return None
        raise ValueError("Дождитесь фактического старта кампании. До старта можно сохранить закупочный план.")
    return int((at-anchor).total_seconds()//86400)


def _in_order_day(order, day):
    # Unscheduled old orders are not reservations for a new preliminary quote.
    return order.get("day") == day and (day is not None or order.get("_draftEstimate") is True)


def _side(role,actor,rights,wanted=None):
    p=access.principal(role,actor,rights)
    if p["admin"]:
        check(wanted in access.SIDES,"Укажите сторону закупки.")
        return wanted
    check(p["member"],"Нужен подтверждённый допуск выбранной стороны.")
    check(wanted in (None,p["side"]),"Закупка другой стороны недоступна.")
    return p["side"]


def _commander(role,actor,rights,side):
    p=access.principal(role,actor,rights)
    return p["republicCommander"] if side=="republic" else p["cisCommander"]


def _admin(role):
    check(role in access.ADMIN_ROLES,"Подтверждение и учёт доступны только администратору кампании.")


def _shop_for(sku,side,scale):
    if side=="republic":
        return None if sku["category"] in {"consumable","reserve"} else "republic_commander"
    if sku["id"] in {"temp_fourth","perm_fourth"}:
        return None
    return "cis_common" if sku["id"] in COMMON and (sku["id"]!="supply" or scale=="B") else "cis_commander"


def _shops_for(sku,side,scale):
    default=_shop_for(sku,side,scale)
    shops={default} if default else set()
    if side=="cis" and sku["id"] in COMMON_PACKAGES and scale=="B":shops.add("cis_common")
    return shops


def _audit(c,at,actor,verb,ident,reason=None):
    c["audit"].append(dict(id=token_hex(8),at=at.isoformat(),actor=actor,action=verb,ref=ident,reason=reason))


def balances(state,side,at=None):
    at=clock(at);c=ensure(state)
    reserved=sum(o.get("price",0) for o in c["orders"] if o.get("side")==side and o.get("status")=="reserved" and not o.get("paidAt"))
    budgets=sum(b.get("remaining",0) for b in c["budgets"] if b.get("side")==side and b.get("status")=="active"
                and access.stamp(b.get("endsAt")) and at<clock(b["endsAt"]))
    total=state.get("treasury",{}).get(side,0)
    return dict(total=total,reservedOrders=reserved,reservedBudget=budgets,available=total-reserved-budgets)


def available(state,side,at=None):
    return balances(state,side,at)["available"]


def _world(state,ident):
    return _find(state.get("planets",[]),ident,"Мир")


def _latest_shop_intel(state,side,at):
    """Only snapshots released to this side or public in the current intel window."""
    latest={}
    for record in state.get("defenseIntel",{}).get("observations",[]):
        when=access.stamp(record.get("observedAt",record.get("at")))
        if not when or not when<=at<when+timedelta(hours=72):
            continue
        if not any(pub.get("scope") in {side,"public"} and access.stamp(pub.get("at")) and
                   when<=access.stamp(pub["at"])<=at for pub in record.get("publications",[])):
            continue
        previous=latest.get(record.get("planet"))
        if not previous or when>=previous[0]:latest[record.get("planet")]=(when,record)
    return latest


def _observed_stages(record):
    from situation import LABELS
    details = record.get("map", {}).get("objects", [])
    fields = record.get("controlSnapshot", {}).get("stages")
    if fields is not None:
        return [{**entry, "name": label.get("name")} for entry, label in zip(fields, details)]
    # Older reports published these exact territorial and condition labels.
    # Only explicit observations count. Unknown/contested stages stay unknown.
    owners = {LABELS[side]: side for side in (*access.SIDES, "neutral")}
    return [{"name": row.get("name"), "owner": owners.get(row.get("control")),
             "working": row.get("condition") == "Работает", "destroyed": row.get("condition") == "Уничтожен"}
            for row in details]


def _group_target_choices(state, side, at, visible_all=False):
    latest={} if visible_all else _latest_shop_intel(state,side,at)
    output=[]
    for world in state.get("planets",[]):
        pid=world["id"]
        if visible_all or world.get("owner")==side:
            stages=world.get("stages",[])
        else:
            record=latest.get(pid,(None,{}))[1]
            stages=_observed_stages(record)
        legal=[dict(index=i,name=x["name"]) for i,x in enumerate(stages)
               if x.get("name") and x.get("owner") in {"neutral",*access.SIDES} and x["owner"]!=side
               and (i==0 or stages[i-1].get("owner")==side)]
        if legal:
            output.append(dict(planet=pid,name=world["name"],stages=legal))
    return output


AGREEMENT_UNAVAILABLE="Соглашение сейчас недоступно для выбранной планеты. Уточните её статус у ведущего."


def _opposing_agreement(state, planet, side, at):
    return any(a.get("planet")==planet and a.get("side")!=side and a.get("expiresAt")
               and at<clock(a["expiresAt"]) for a in state.get("strategy",{}).get("agreements",[]))


def _agreement_target_choices(state,side,at,visible_all=False):
    latest={} if visible_all else _latest_shop_intel(state,side,at)
    choices=[]
    for world in state.get("planets",[]):
        if not (world.get("originalNeutral") or world.get("isNeutral") or world.get("originalOwner")=="neutral"):
            continue
        pid=world["id"]
        if visible_all:
            if world.get("owner")!="neutral" or _opposing_agreement(state,pid,side,at):continue
        else:
            # Original neutral identity is public. Do not remove a candidate
            # because of hidden occupation or the opposing side's agreement.
            if world.get("owner")==side:continue
            record=latest.get(pid,(None,{}))[1]
            known=record.get("controlSnapshot",{}).get("owner",record.get("owner"))
            if known in access.SIDES:continue
        choices.append(dict(planet=pid,name=world["name"]))
    return choices


_SABOTAGE_TARGET_ERROR="Выберите доступную подтверждённую вражескую цель."

def _hostile_stage_choices(state, side, at, visible_all=False):
    """Use published intelligence for faction views; no current hidden data is exposed."""
    enemy="cis" if side=="republic" else "republic"
    worlds=state.get("planets",[])
    if visible_all:
        source=[(p,p.get("stages",[])) for p in worlds if p.get("owner")==enemy]
    else:
        latest=_latest_shop_intel(state,side,at)
        source=[]
        for world in worlds:
            # Newly acquired friendly worlds are known to their new owner; do
            # not offer them from a still-current older enemy sighting.
            if world.get("owner")==side:continue
            record=latest.get(world["id"],(None,{}))[1]
            control=record.get("controlSnapshot",{})
            if control.get("owner",record.get("owner"))!=enemy:continue
            source.append((world,_observed_stages(record)))
    choices=[]
    for world,stages in source:
        legal=[dict(index=i,name=x["name"]) for i,x in enumerate(stages)
               if x.get("owner")==enemy and x.get("working") is True and not x.get("destroyed") and x.get("name")]
        if legal:choices.append(dict(planet=world["id"],name=world["name"],stages=legal))
    return choices

def _sabotage_target(state,row,side,at,visible_all=False):
    planet=row.get("planet") or row.get("target"); stage=row.get("stage")
    check(isinstance(planet,str) and row.get("target") in (None,"",planet)
          and row.get("recipient") in (None,"",planet) and type(stage) is int and stage>=0,_SABOTAGE_TARGET_ERROR)
    visible=next((x for x in _hostile_stage_choices(state,side,at,visible_all) if x["planet"]==planet),None)
    observed=next((x for x in visible["stages"] if x["index"]==stage),None) if visible else None
    check(observed is not None,_SABOTAGE_TARGET_ERROR)
    world=_world(state,planet); stages=world.get("stages",[])
    enemy="cis" if side=="republic" else "republic"
    check(world.get("owner")==enemy and stage<len(stages),_SABOTAGE_TARGET_ERROR)
    actual=stages[stage]
    check(actual.get("name")==observed["name"] and actual.get("owner")==enemy
          and actual.get("working") is True and not actual.get("destroyed"),_SABOTAGE_TARGET_ERROR)
    return planet

def _operation(state,ident,side,at=None):
    battle=state.get("combat",{}).get("battles",{}).get(ident)
    if battle is not None:
        check(battle.get("status")=="active","Фактический боевой контакт уже завершён.")
        participants=[part for part in battle.get("participants",[]) if _combat_recipient(state,battle,part.get("unit"),side,at)]
        garrisons=state.get("combat",{}).get("garrisons",{})
        own_garrison=any(garrisons.get(row.get("planet"),{}).get("side")==side
            and garrisons[row["planet"]].get("controlled")
            and garrisons[row["planet"]].get("allocations",{}).get(ident,{}).get("health",0)>0
            for row in battle.get("garrisons",[]))
        check(participants or own_garrison,"В боевом контакте нет реально участвующих собственных сил.")
        return {**battle,"side":side,"title":battle.get("description") or "Боевой контакт","battleSource":"combat"}
    rows=list(state.get("operations",[]))+list(state.get("strategy",{}).get("groups",[]))
    row=_find(rows,ident,"Назначенная операция")
    check(row.get("side","republic")==side and row.get("status") not in {"draft","cancelled","done","completed","resolved","lost"},"Нет действующей собственной операции.")
    return row


def _combat_recipient(state,battle,recipient,side,at=None):
    unit=state.get("council",{}).get("units",{}).get(recipient,{})
    if unit.get("side")!=side:return False
    import combat
    import integrity
    if any(p.get("unit")==recipient for p in battle.get("participants",[])) and combat._present(state,battle,recipient):
        health=integrity.describe(state,recipient).get("health")
        return health is not None and health>0
    support=next((p for p in battle.get("supports",[]) if p.get("unit")==recipient),None)
    return bool(support and combat._support_available(state,battle,support,clock(at)))


def _ground_battle(state,pid):
    import planet_features
    return bool(planet_features.ground_battle(state,pid))


def _recipient(state,ident,side):
    import formations
    try:
        info=formations.recipient_info(state,ident)
    except (ValueError,KeyError):
        group=next((g for g in state.get("strategy",{}).get("groups",[]) if g.get("id")==ident and g.get("side")==side),None)
        check(group is not None,"Нужен существующий получатель своей стороны.")
        if hasattr(formations,"register_recipient"):
            formations.register_recipient(state,ident,side=side,kind="group")
        info=formations.recipient_info(state,ident)
    check(info.get("side")==side,"Нужен существующий получатель своей стороны.")
    return info


def _assigned(state,actor,side,recipient,operation,at):
    return any(a.get("actor")==actor and a.get("side")==side and recipient in a.get("recipients",[])
               and operation in a.get("operations",[]) and clock(a["startsAt"])<=at<clock(a["endsAt"])
               for a in ensure(state)["assignments"].values())


def _route(state,ident,side,source=None,destination=None,local_ground=False):
    row=ensure(state)["routes"].get(ident)
    check(row is not None and row.get("side")==side and row.get("available") is True,"Нет подтверждённого доступного маршрута.")
    check(row.get("transport"),"Для маршрута нужен существующий подходящий транспорт.")
    _number(row.get("durationHours"),"время маршрута")
    if source:check(row.get("source")==source,"Источник не совпадает с утверждённым маршрутом.")
    if destination:check(row.get("destination")==destination,"Маршрут не доставляет груз в фактическую позицию получателя.")
    for pid in row.get("path",[]):
        world=_world(state,pid)
        check(not world.get("blocked") or local_ground and row.get("source")==row.get("destination"),"Маршрут недоступен из-за блокады.")
    return row


def _automatic_route(state,side,destination,at,*,hostile=False,local_ground=False,source=None):
    """Choose a confirmed route only, keeping duration and transport authoritative."""
    import strategy
    candidates=sorted((r for r in ensure(state)["routes"].values()
        if r.get("side")==side and r.get("available") is True and r.get("destination")==destination
        and (source is None or r.get("source")==source)),
        key=lambda r:(r.get("source")!=r.get("destination"),
            r["durationHours"] if type(r.get("durationHours")) in (int,float) and isfinite(r["durationHours"]) else float("inf"),r["id"]))
    for record in candidates:
        try:
            local=local_ground and record.get("source")==destination
            route=_route(state,record["id"],side,source,destination,local_ground=local)
            if not local:strategy.validate_commerce_route(state,route,side,at,allowHostile=hostile)
        except ValueError:
            continue
        return route
    raise ValueError("Для выбранной цели нет подтверждённого доступного маршрута. Покупка не списана.")

def _automatic_crew(state,side,planet,kind,source=None):
    data=installations.ensure(state)
    occupied={x.get("crew") for x in data["objects"].values() if not x.get("removed")}
    occupied.update(x.get("crew") for x in installations._claims(state))
    for ident,row in sorted(data["crews"].items()):
        if kind=="operators" and ident in occupied:continue
        try:
            installations._crew_ready(state,ident,side,planet,kind,source)
        except ValueError:
            continue
        return ident
    raise ValueError("Нет подтверждённых доступных исполнителей на выбранной планете.")

def _automatic_ground_site(state,item,side,at,kind=None):
    planet=item.get("planet")
    check(_world(state,planet).get("owner")==side,"Строительство доступно только на планете своей стороны.")
    data=installations.ensure(state)
    occupied={x.get("site") for x in data["objects"].values() if not x.get("removed")}
    claimed={x.get("site") for x in installations._claims(state,item.get("orderId"))}
    last_reason=None
    for site in installations.site_choices(state,planet,kind):
        if site.get("side")!=side:continue
        ident=site["id"]
        if kind in installations.TEMPLATES:
            if kind not in site.get("suitable",[]):continue
            if ident in occupied or ident in claimed:
                last_reason="Подходящие площадки уже заняты объектом или заказом."
                continue
        if not site.get("position") or not site.get("sector") or not site.get("powerSource"):continue
        last_reason=industry._ground_reason(state,planet,side,ident,at=at)
        if not last_reason:return ident
    raise ValueError((last_reason or "Для этой работы нет подходящей площадки.")+" Покупка не списана.")

def _auto_physical_fields(state,item,side,at):
    item={**item}; ident=item["sku"]; category=CATALOG[ident]["category"]
    if category in installations.CATEGORIES-{"overhaul"} or category in industry.CATEGORIES:
        existing=installations.ensure(state)["objects"].get(item.get("objectId"))
        if existing and category in {"installation_repair","infrastructure"}:
            item.setdefault("planet",existing.get("planet"));item.setdefault("site",existing.get("site"))
        kind=ident[len("structure_"):] if category=="construction" else None
        plot=kind or {"economy":"economic","engineering_support":"support","repair_infrastructure":"repair_hub"}.get(category)
        if not item.get("site"):item["site"]=_automatic_ground_site(state,item,side,at,plot)
        site=installations.site_record(state,item["site"]) or {}
        item.setdefault("planet",site.get("planet"))
        if kind and not item.get("objectId"):
            ids=set(installations.ensure(state)["objects"])
            ids.update(x.get("objectId") for x in installations._claims(state,item.get("orderId")))
            prefix="structure:"+item["site"]+":"
            number=1
            while prefix+str(number) in ids:number+=1
            item["objectId"]=prefix+str(number)
        if not item.get("builders"):item["builders"]=_automatic_crew(state,side,item["planet"],"builders")
        if not item.get("route"):
            route=_automatic_route(state,side,item["planet"],at,local_ground=ident!="repair_dock")
            item.update(route=route["id"],source=route["source"])
        if category in {"construction","installation_repair"}:
            typ=kind or (existing or {}).get("type")
            if not item.get("crew"):
                item["crew"]=(existing or {}).get("crew") or _automatic_crew(state,side,item["planet"],"operators",item.get("source"))
            if "targetKinds" not in item:
                template=installations.TEMPLATES.get(typ,{})
                item["targetKinds"]=(existing or {}).get("targetKinds") or site.get("targetKinds") or sorted(template.get("targetKinds",[]))
    elif ident=="fleet_overhaul":
        fleet=item.get("recipient")
        dock=installations.ensure(state)["docks"].get(item.get("dock"),{})
        if not item.get("position"):
            claimed=set(x for spec in installations._claims(state) if spec.get("dock")==dock.get("id") for x in spec.get("positions",[]))
            item["position"]=next((x for x in dock.get("positions",[]) if x not in claimed),None)
        if "manifest" not in item:
            details=[]
            for ship_id,ship in sorted(installations.ensure(state)["ships"].items()):
                if ship.get("side")!=side or ship.get("fleet")!=fleet or ship.get("alive") is not True or ship.get("location")!=dock.get("planet"):continue
                if "logistics" in state and ship.get("class") not in dock.get("classes",[]):continue
                row=dict(ship=ship_id,hull=[],systems=[])
                for fault_id,fault in sorted(ship.get("faults",{}).items()):
                    if fault.get("damaged") is not True or installations._fault_busy(state,fault_id,fault.get("asset"),item.get("orderId")):continue
                    asset=ensure(state)["assets"].get(fault.get("asset",fault_id))
                    if asset and (asset.get("alive") is not True or asset.get("damaged") is not True):continue
                    if fault.get("kind") in {"hull","system"}:row["hull" if fault["kind"]=="hull" else "systems"].append(fault_id)
                if row["hull"] or row["systems"]:details.append(row)
            item["manifest"]=details
        if not item.get("route") and dock.get("planet"):
            route=_automatic_route(state,side,dock["planet"],at)
            item.update(route=route["id"],source=route["source"])
    elif ident in {"supply_replace","supply_repair"} and not item.get("ship") and not item.get("jobSpec"):
        supply=logistics.ensure(state)
        ships=[(i,x) for i,x in sorted(supply["ships"].items()) if x.get("side")==side]
        if ident=="supply_replace":
            occupied={x.get("slot") for _,x in ships if x.get("kind")=="ordinary" and x.get("health",0)>0}
            occupied.update(x.get("slot") for x in logistics._pending_specs(state,None)
                if x.get("kind")==ident and x.get("side")==side)
            ship=next((i for i,x in ships if x.get("kind")=="ordinary" and x.get("health")==0
                       and x.get("slot") in (1,2,3) and x.get("slot") not in occupied),None)
            check(ship,"Нет утраченного обычного снабженца со свободным штатным местом.")
            item["ship"]=ship
        else:
            candidates=[]
            for ship,row in ships:
                if not 0<row.get("health",0)<row.get("maxHealth",0):continue
                if item.get("planet") and row.get("location")!=item["planet"]:continue
                for did,dock in sorted(installations.ensure(state)["docks"].items()):
                    if item.get("dock") and item["dock"]!=did:continue
                    for position in dock.get("positions",[]):
                        spec=dict(ship=ship,dock=did,position=position)
                        if not logistics._dock_condition(state,spec,side,at):
                            candidates.append(spec)
            check(candidates,"Нет повреждённого снабженца у доступного подтверждённого дока.")
            item.update(candidates[0])
    elif category in reserve_army.CATEGORIES and not item.get("route") and item.get("planet"):
        route=_automatic_route(state,side,item["planet"],at,local_ground=True)
        item.update(route=route["id"],source=route["source"])
    return item

def _position(state,ident):
    unit=state.get("council",{}).get("units",{}).get(ident)
    if unit:return unit.get("planet")
    group=next((g for g in state.get("strategy",{}).get("groups",[]) if g.get("id")==ident),None)
    if group:return group.get("planet")
    f=state.get("formations",{}).get("units",{}).get(ident) or state.get("formations",{}).get("recipients",{}).get(ident)
    if f:return f.get("planet")
    asset=state.get("commerce",{}).get("assets",{}).get(ident)
    if asset:return asset.get("location")
    return None


def _composition(sku,scale):
    multiplier=2 if scale=="A" and sku["category"] in {"temporary","permanent"} else 1
    return {k:n*multiplier for k,n in sku["composition"].items()}


def _template(state,ident,sku,scale):
    template=ensure(state)["templates"].get(ident)
    check(template is not None and template.get("approved") is True,"Сначала утвердите конкретный игровой шаблон.")
    check(template.get("sku")==sku["id"] and template.get("scale") in (None,scale),"Шаблон не соответствует выбранному пакету и масштабу.")
    expected=_composition(sku,scale)
    if expected:check(template.get("composition")==expected,"Состав шаблона должен точно соответствовать каталогу.")
    powers=template.get("unitPowers",{})
    if powers and expected:
        delta=sum(_number(powers.get(k),"мощность "+k)*n for k,n in expected.items())
    else:
        delta=_number(template.get("powerDelta"),"вклад усиления в мощь")
    check(delta>0 or sku["category"]=="consumable","Боевой вклад усиления должен быть подтверждён положительным числом.")
    return template,delta


def _components(state,item,sku,info,template,delta):
    recipient=item["recipient"];composition=_composition(sku,item.get("scale"))
    battalions=info.get("battalions",[])
    if item.get("scale")=="A" and battalions:
        check(len(battalions)==2,"У 4-й армии должны быть ровно два реальных батальона.")
        if sku["id"].endswith("air_cover"):
            powers=template.get("unitPowers",{})
            aa=_number(powers.get("antiAir"),"мощность подразделения ПВО")
            air=_number(powers.get("air"),"мощность единого авиаподразделения")
            return [dict(recipient=b,composition={"antiAir":1},powerDelta=aa,slots=2) for b in battalions]+[
                dict(recipient=recipient,composition={"air":1},powerDelta=air,slots=0,shared=True)]
        check(all(n%2==0 for n in composition.values()),"Состав нельзя распределить по батальонам без копирования.")
        return [dict(recipient=b,composition={k:n//2 for k,n in composition.items()},powerDelta=delta/2,slots=sku["slots"]) for b in battalions]
    return [dict(recipient=recipient,composition=composition,powerDelta=delta,slots=sku["slots"])]


def _discounts(state,side,item,at):
    import strategy
    offers=[]
    if hasattr(strategy,"commerce_offers"):
        offers=list(strategy.commerce_offers(state,side,item,at))
    for offer in ensure(state)["discounts"].values():
        if offer.get("side")==side and item["sku"] in offer.get("skus",[]) and not offer.get("usedBy") \
                and clock(offer["startsAt"])<=at<clock(offer["endsAt"]):
            # Approved fallback records still cannot transfer a planet's discount
            # onto an unrelated type of purchase.
            source=offer.get("source")
            allowed=(source=="molavar" and item["sku"].startswith("group_")) or \
                (source=="hypori" and side=="cis" and item["sku"]=="group_1") or \
                (source=="abafar" and item["sku"]=="transport" and item.get("source")=="abafar") or \
                (source=="geonosis" and item["sku"].startswith("support_")) or \
                (source=="rodia" and item["sku"]=="recon") or \
                (source=="nal-hutta" and item["sku"]=="sabotage") or \
                (source=="ord-mantell" and item["sku"] in {"repair_light","repair_heavy"})
            world=next((p for p in state.get("planets",[]) if p.get("id")==source),None)
            if allowed and world and world.get("owner")==side and world.get("supplied") and world.get("productionActive",True):
                offers.append(offer)
    reserved=ensure(state)["discountReservations"]
    valid=[o for o in offers if isinstance(o,dict) and o.get("id") and type(o.get("amount")) in (int,float) and o["amount"]>=0
           and reserved.get(o["id"]) in (None,item.get("orderId"))]
    return sorted(valid,key=lambda o:(-o["amount"],str(o["id"])))


from commerce_quote import _quote


def quote(state,item,role,actor,rights,at=None,shop=None):
    # Quoting must not register recipients, consume discounts or mutate a view.
    return _quote(deepcopy(state),item,role,actor,rights,clock(at),shop)


def _reserve_order(state,order,at):
    import formations
    discount=order.get("discount")
    if discount:
        holds=ensure(state)["discountReservations"]
        check(holds.get(discount["id"]) in (None,order["id"]),"Скидка уже зарезервирована другим заказом.")
        holds[discount["id"]]=order["id"]
    for index,component in enumerate(order.get("components",[])):
        component["id"]=order["id"]+":"+str(index+1)
        component["status"]="reserved"
        if component.get("powerDelta",0)>0 or component.get("slots",0)>0:
            formations.reserve(state,component["recipient"],component["powerDelta"],component["slots"],component["id"],at=at)


def _consume_discount(state,order,at):
    discount=order.get("discount")
    if not discount:return
    local=ensure(state)["discounts"].get(discount["id"])
    if local:
        check(not local.get("usedBy") or local["usedBy"]==order["id"],"Скидка уже использована другой покупкой.")
        local.update(usedBy=order["id"],usedAt=at.isoformat())
    else:
        import strategy
        consume=getattr(strategy,"consume_commerce_offer",None)
        check(consume is not None,"Планетарная скидка пока не подключена к учёту.")
        consume(state,discount["id"],order["id"],at)


def _ledger(state,order,at):
    state.setdefault("ledger",[]).append(dict(id=token_hex(8),at=at.isoformat(),side=order["side"],scope=order["side"],
        amount=-order["price"],reason="Закупка: "+order.get("title",order["sku"]),text="Закупка: "+order.get("title",order["sku"]),
        ref=order["id"],private=True,published=True,publishedAt=at.isoformat(),author=order.get("author"),balance=state["treasury"][order["side"]]))


def _payment_quote(state,order,at):
    """Recheck a reserved order without counting its own reservations twice."""
    trial=deepcopy(state);tc=ensure(trial)
    tc["orders"]=[o for o in tc["orders"] if o["id"]!=order["id"]]
    for component in order.get("components",[]):
        trial.get("formations",{}).get("reservations",{}).pop(component.get("id"),None)
    old_discount=order.get("discount")
    if old_discount:tc["discountReservations"].pop(old_discount["id"],None)
    fresh=_quote(trial,order,"owner",order.get("author"),{},at,skip_limits=True)
    check(fresh["price"]<=order.get("approvedPrice",order["price"]),"Цена выросла после согласования; нужен пересмотр и новое голосование.")
    for field in ("sku","side","scale","recipient","template","composition","powerDelta","slots","operation","planet","stage","source","route","routes","transport","jobSpec","tariffVersion"):
        if field=="recipient" and order["sku"] in {"sabotage","recon"} and order.get(field) is None:continue
        check(fresh.get(field)==order.get(field),"Утверждённое назначение или состав больше не доступны; нужен пересмотр.")
    old_parts=[{k:v for k,v in x.items() if k not in {"id","status","physicalIds"}} for x in order.get("components",[])]
    if order["sku"] in {"sabotage","recon"} and order.get("recipient") is None:
        for part in old_parts:
            if part.get("recipient") is None:part["recipient"]=fresh["recipient"]
    check(fresh["components"]==old_parts,"Условия доставки или вклад частей изменились; нужен пересмотр.")
    return fresh


def _pay(state,order,at,budget=None):
    if order.get("paidAt"):return
    check(order.get("status") in {"reserved","quoted","created"},"Заказ нельзя оплатить в этом состоянии.")
    price=order["price"];side=order["side"]
    if budget:
        check(budget.get("status")=="active" and clock(budget["startsAt"])<=at<clock(budget["endsAt"]),"Бюджет бойцов ещё не действует или уже истёк.")
        check(order["category"] in budget.get("categories",[]),"Категория не разрешена этим бюджетом.")
        check(order.get("recipient") in budget.get("recipients",[]),"Получатель не разрешён бюджетом.")
        package_key=None
        if order["sku"] in COMMON_PACKAGES:
            matching=[line for line in budget.get("packageLimits",[]) if line["sku"]==order["sku"]
                and line["recipient"]==order.get("recipient") and line["type"]==order["durationType"] and price<=line["maxPrice"]]
            check(matching,"Командирский бюджет заранее должен разрешить точные SKU, получателя, тип и максимальную цену пакета.")
            line=matching[0];package_key=order["sku"]+"/"+order["recipient"]+"/"+order["durationType"]
            used=budget.setdefault("packageSpent",{}).get(package_key,0)
            check(used<line["quantity"],"Утверждённое количество пакетов для этого получателя уже исчерпано.")
        check(price<=budget["remaining"],"Недостаточно неиспользованного бюджета.")
        actor=order["author"];spent=budget.setdefault("spentByActor",{}).get(actor,0)
        limit=budget.get("perActorLimit")
        check(limit is None or spent+price<=limit,"Превышен утверждённый лимит участника.")
        received=budget.setdefault("spentByRecipient",{}).get(order.get("recipient"),0)
        limit=budget.get("perRecipientLimit")
        check(limit is None or received+price<=limit,"Превышен утверждённый лимит получателя.")
        # Spending releases exactly the same part of the one budget reservation.
        check(state["treasury"][side]>=price and available(state,side,at)+budget["remaining"]>=price,"Средства бюджета уже недоступны.")
    else:
        own_reserve=price if order.get("status")=="reserved" else 0
        check(available(state,side,at)+own_reserve>=price,"Недостаточно свободных ОР после всех резервов.")
    _consume_discount(state,order,at)
    if order.get("surcharge") and price>0:
        import strategy
        consume=getattr(strategy,"consume_commerce_sabotage_surcharge",None)
        if consume:consume(state,order,at)
    state["treasury"][side]-=price
    if budget:
        budget["remaining"]-=price
        budget["spentByActor"][order["author"]]=spent+price
        budget["spentByRecipient"][order.get("recipient")]=received+price
        order["budget"]=budget["id"]
        if package_key:budget["packageSpent"][package_key]=used+1
    order.update(status="paid",paidAt=at.isoformat())
    if order["category"]=="stabilization":
        ensure(state)["stabilizationAttempts"][order["planet"]]=at.isoformat()
        state.setdefault("features",{}).setdefault("cooldowns",{})[order["planet"]+"/civil"]={"lastAt":at.isoformat(),"nextAt":(at+timedelta(hours=72)).isoformat(),"ref":order["id"]}
    _ledger(state,order,at)


def _budget_spec(spec,at):
    if spec is None:return None
    check(isinstance(spec,dict),"Нужен конкретный бюджет бойцов.")
    amount=_integer(spec.get("amount"),"бюджет",1)
    start,end=clock(spec.get("startsAt")),clock(spec.get("endsAt"))
    check(start<end and end>at,"Укажите начало и конец действия бюджета.")
    categories=spec.get("categories");recipients=spec.get("recipients")
    allowed={CATALOG[k]["category"] for k in COMMON|COMMON_PACKAGES}
    check(isinstance(categories,list) and categories and all(x in allowed for x in categories),"Укажите разрешённые категории общего магазина.")
    check(isinstance(recipients,list) and recipients and all(isinstance(x,str) and x for x in recipients),"Укажите ответственных получателей бюджета.")
    result=dict(amount=amount,startsAt=start.isoformat(),endsAt=end.isoformat(),categories=sorted(set(categories)),recipients=sorted(set(recipients)))
    for key in ("perActorLimit","perRecipientLimit"):
        if spec.get(key) is not None:result[key]=_integer(spec[key],"лимит",1)
    package_limits=spec.get("packageLimits",[])
    check(isinstance(package_limits,list),"Нужен список точных разрешений Б-пакетов.")
    if set(categories).intersection(REINFORCEMENTS):
        check(package_limits,"Для усилений заранее задайте SKU, получателя, максимальную цену, тип и количество.")
    seen=set();result["packageLimits"]=[]
    for line in package_limits:
        check(isinstance(line,dict) and line.get("sku") in COMMON_PACKAGES and line.get("recipient") in recipients,
              "Разрешение пакета должно содержать один из четырёх общих Б-вариантов и утверждённого получателя.")
        sku=CATALOG[line["sku"]]
        check(line.get("type")==sku["durationType"] and sku["category"] in categories,"Тип пакета должен совпадать с конкретным SKU.")
        key=(line["sku"],line["recipient"],line["type"]);check(key not in seen,"Не дублируйте одно разрешение пакета в бюджете.");seen.add(key)
        result["packageLimits"].append(dict(sku=line["sku"],recipient=line["recipient"],type=line["type"],
            maxPrice=_number(line.get("maxPrice"),"максимальная цена пакета"),quantity=_integer(line.get("quantity"),"количество пакетов",1)))
    return result


def _feature_repair_busy(state,asset):
    return any(t.get("status") in {"active","paused"} and t.get("effect") in {"repair","hospital"}
               and (t.get("asset")==asset.get("id") or t.get("repairPoint",t.get("planet"))==asset.get("repairPoint")
                    or t.get("planet")==asset.get("location"))
               for t in state.get("features",{}).get("tasks",[]))


def _valid_service(state,order):
    if order["category"]=="repair":
        if _v30_repair(state,order):return work_condition(state,order) is None
        asset=ensure(state)["assets"].get(order.get("asset"),{})
        return (asset.get("side")==order["side"] and asset.get("alive") is True and asset.get("damaged") is True
                and not asset.get("inBattle") and not asset.get("featureTask") and not _feature_repair_busy(state,asset)
                and asset.get("repairPoint")==order.get("repairPoint") and asset.get("repairAvailable") is True and asset.get("supplied") is True)
    if order["category"]=="stabilization":
        world=_world(state,order["planet"])
        return world.get("owner")==order["side"] and world.get("supplied") and not world.get("blocked") and not _ground_battle(state,order["planet"])
    return True


def _finish_support(state,order,at,components=None):
    import formations
    for component in order.get("components",[]) if components is None else components:
        if component.get("powerDelta",0)>0 or component.get("slots",0)>0:
            formations.release(state,component["id"],at=at)
        if component.get("battle") and not component["battle"].get("endedAt"):
            component["battle"]["endedAt"]=at.isoformat()
        component.update(status="completed",completedAt=at.isoformat())
    if components is None or all(c.get("status") in {"completed","lost","withdrawn"} for c in order.get("components",[])):
        order.update(status="completed",completedAt=at.isoformat(),reason="Однократная поддержка назначенной операции завершена.")


def settle(state,at=None):
    at=clock(at);c=ensure(state)
    for order in c['orders']:
        if _v30_repair(state,order):
            _register_repair(state,order,at)
            material_terminal(state,order,at)
    for budget in c["budgets"]:
        if budget.get("status")=="active" and at>=clock(budget["endsAt"]):
            budget.update(status="expired",released=budget.get("remaining",0),expiredAt=clock(budget["endsAt"]).isoformat())
    for order in c["orders"]:
        if order.get("status") in TERMINAL:continue
        closed_support=[]
        for component in order.get("components",[]):
            binding=component.get("battle") or {}
            contact=state.get("combat",{}).get("battles",{}).get(binding.get("operation"))
            if contact and contact.get("status")=="closed" and not binding.get("endedAt"):
                binding["endedAt"]=contact.get("closedAt") or at.isoformat()
                if order.get("category")=="support":closed_support.append(component)
        if closed_support:
            ended=max(clock(part["battle"]["endedAt"]) for part in closed_support)
            _finish_support(state,order,ended,closed_support)
            if order.get("status") in TERMINAL:continue
        if order.get("category")=="support" and order.get("paidAt"):
            try:_operation(state,order.get("operation"),order["side"],at)
            except ValueError:
                _finish_support(state,order,at)
                continue
        if order.get("category") in {"repair","stabilization"} and order.get("workStartedAt") and not _v30_repair(state,order):
            if order["category"]=="repair" and c["assets"].get(order.get("asset"),{}).get("alive") is False:
                _withdraw(state,order,at,lost=True)
                order["failureReason"]="Объект уничтожен: ремонт прекращён без возврата оплаты."
                continue
            previous=clock(order.get("lastWorkAt",order["workStartedAt"]))
            if at>previous:
                if _valid_service(state,order) and order.get("status") in {"active","working"}:
                    order["workSeconds"]=order.get("workSeconds",0)+(at-previous).total_seconds()
                else:
                    if order["category"]=="stabilization":order.update(status="failed",failureReason="Условия стабилизации сорваны; оплата не возвращается.")
                    else:order["status"]="paused"
                order["lastWorkAt"]=at.isoformat()
        for component in order.get("components",[]):
            end=access.stamp(component.get("expiresAt"))
            if end and at>=end and component.get("status") in {"active","finishing_battle"}:
                battle=component.get("battle")
                reservation=state.get("formations",{}).get("reservations",{}).get(component.get("id"),{})
                in_battle=(battle and not battle.get("endedAt") and clock(battle["startedAt"])<end) or reservation.get("status")=="finishing"
                component["status"]="finishing_battle" if in_battle else "expired"
                component["expiredAt"]=end.isoformat()
        components=order.get("components",[])
        if components and all(x.get("status") in {"expired","withdrawn","lost"} for x in components):
            order["status"]="expired" if any(x["status"]=="expired" for x in components) else "withdrawn"
        end=access.stamp(order.get("expiresAt"))
        if end and at>=end and order.get("status") in {"active","deployed"}:
            order.update(status="expired",expiredAt=end.isoformat())
        if order.get("sku")=="relay" and order.get("usedAt") and order.get("status")=="deployed":
            try:_operation(state,order.get("operation"),order["side"],at)
            except ValueError:order.update(status="completed",completedAt=at.isoformat())
    if not state.get("_timelineBatch"):installations.settle(state,at)
    return state


expire=settle


def next_deadline(state,at=None):
    at=clock(at);c=ensure(state);times=[]
    for b in c["budgets"]:
        if b.get("status")=="active":times.append(clock(b["endsAt"]))
    for order in c["orders"]:
        if order.get("status") in TERMINAL:continue
        for row in [order]+order.get("components",[]):
            if row.get("expiresAt"):times.append(clock(row["expiresAt"]))
    engineering=installations.next_deadline(state,at)
    if engineering:times.append(engineering)
    return min((t for t in times if t>at),default=None)


def _current_recipient(state,component):
    reservation=state.get("formations",{}).get("reservations",{}).get(component.get("id"),{})
    return reservation.get("recipient") or component.get("recipient")


def _arrive(state,order,at,component_id=None):
    import formations
    check(order.get("paidAt"),"Доставка не заменяет оплату.")
    components=order.get("components",[])
    selected=[x for x in components if component_id is None or x["id"]==component_id]
    check(selected or not components,"Часть доставки не найдена.")
    for component in selected:
        if component.get("arrivedAt"):continue
        departed=access.stamp(component.get("departedAt",order.get("departedAt")))
        check(departed is not None,"Сначала подтвердите реальную отправку.")
        check(at>=departed+timedelta(hours=component.get("durationHours",0)),"Время реального маршрута ещё не прошло.")
        route=_route(state,component.get("route"),order["side"],component.get("source"),component.get("destination"),local_ground=_local_ground(order,component))
        import strategy
        if hasattr(strategy,"validate_commerce_route") and not _local_ground(order,component):
            strategy.validate_commerce_route(state,route,order["side"],at,allowHostile=order["category"] in {"group","recon","sabotage","route_recon"})
        recipient=_current_recipient(state,component)
        current=_position(state,recipient)
        asset=ensure(state)["assets"].get(recipient) if order.get("category")=="consumable" else None
        if asset:
            check(asset.get("side")==order["side"] and asset.get("alive") and current,
                  "Получатель расходника должен быть исправно учтён на своей стороне и иметь подтверждённую позицию.")
        check(current is None or current==route["destination"],"Получатель уже находится в другом месте; уточните реальную доставку.")
        if order.get("category") not in {"repair","overhaul"} and (component.get("powerDelta",0)>0 or component.get("slots",0)>0):
            if not formations.arrive(state,component["id"],at=at):
                component.update(status="waiting",waitingAt=at.isoformat())
                continue
        component.update(status="active",arrivedAt=at.isoformat())
        if order.get("durationType")=="temporary":
            component["expiresAt"]=(at+timedelta(hours=48)).isoformat()
            reserve=state.get("formations",{}).get("reservations",{}).get(component["id"])
            if reserve is not None:reserve.update(startsAt=at.isoformat(),expiresAt=component["expiresAt"])
    arrived=[x for x in components if x.get("arrivedAt")]
    if not components:
        order.update(status="active",arrivedAt=at.isoformat())
    elif len(arrived)==len(components):
        order.update(status="active",arrivedAt=max(x["arrivedAt"] for x in arrived))
    elif arrived:order["status"]="partially_delivered"
    else:order["status"]="waiting"
    if order.get("arrivedAt") and order.get("category") in {"repair","stabilization"} and not order.get("workStartedAt"):
        if _v30_repair(state,order):
            order.update(status='queued',workStartedAt=at.isoformat())
            order.setdefault('workSeconds',0)
            _register_repair(state,order,at)
            if not state.get('_timelineBatch'):industry.open_work(state,at)
        else:
            check(_valid_service(state,order),"Условия выполнения услуги не подтверждены.")
            order.update(status="working",workStartedAt=at.isoformat(),lastWorkAt=at.isoformat(),workSeconds=0)
    if order.get("arrivedAt") and _physical_module(order):
        _physical_module(order).start_order(state,order,at)


def _fulfill(state,order,at,result=None):
    c=ensure(state)
    if any(f["id"]==order["id"] for f in c["fulfillments"]):return
    if order["sku"]=="sabotage":_sabotage_target(state,order,order["side"],at,visible_all=True)
    c["fulfillments"].append(dict(id=order["id"],kind=order["sku"],side=order["side"],recipient=order.get("recipient"),
        paid=order["price"],at=at.isoformat(),spec=deepcopy(order),result=deepcopy(result or {}),consumed=False))


def pending_fulfillments(state):
    return [f for f in ensure(state)["fulfillments"] if not f.get("consumed")]


def acknowledge(state,ident):
    _find(ensure(state)["fulfillments"],ident,"Результат закупки")["consumed"]=True


def _withdraw(state,order,at,component_id=None,lost=False):
    import formations
    if order.get('materialEngine'):
        industry._release_shift(state,order,at)
        order.update(workRate=0,lastWorkAt=at.isoformat())
    selected=[x for x in order.get("components",[]) if component_id is None or x["id"]==component_id]
    for component in selected:
        if component.get("status") in {"withdrawn","lost"}:continue
        if component.get("powerDelta",0)>0 or component.get("slots",0)>0:
            formations.release(state,component["id"],at=at)
        component.update(status="lost" if lost else "withdrawn",removedAt=at.isoformat())
    if all(x.get("status") in {"lost","withdrawn"} for x in order.get("components",[])):
        order.update(status="lost" if lost else "withdrawn",completedAt=at.isoformat())


def _config(state,a,at,actor):
    c=ensure(state);kind=a.get("kind")
    maps={"template":"templates","route":"routes","assignment":"assignments","asset":"assets","repair_point":"repairPoints","discount":"discounts"}
    check(kind in maps,"Неизвестный тип административной настройки.")
    row=deepcopy(a.get("record"));check(isinstance(row,dict),"Нужна запись настройки.")
    ident=_text(row.get("id"),"ID",100);row["id"]=ident
    if kind=="template":
        check(row.get("sku") in CATALOG and row.get("approved") is True,"Укажите утверждённый шаблон известного товара.")
        comp=row.get("composition",{})
        check(isinstance(comp,dict) and all(isinstance(k,str) and type(v) is int and v>=0 for k,v in comp.items()),"Проверьте конкретный состав шаблона.")
        if row.get("unitPowers"):
            check(isinstance(row["unitPowers"],dict),"Проверьте мощности единиц.")
            for value in row["unitPowers"].values():_number(value,"мощность единицы")
        else:_number(row.get("powerDelta"),"вклад шаблона в мощь")
    elif kind=="route":
        check(row.get("side") in access.SIDES,"Укажите сторону маршрута.")
        source,dest=row.get("source"),row.get("destination")
        _world(state,source);_world(state,dest)
        path=row.get("path")
        check(isinstance(path,list) and path and path[0]==source and path[-1]==dest,"Путь должен связывать заданные источник и назначение.")
        edges={frozenset(e) for e in state.get("edges",[]) if isinstance(e,(list,tuple)) and len(e)==2}
        for pid in path:_world(state,pid)
        for left,right in zip(path,path[1:]):check(left==right or frozenset((left,right)) in edges,"В схеме кампании нет такого ребра маршрута.")
        _number(row.get("durationHours"),"реальное время маршрута")
        _text(row.get("transport"),"имеющийся транспорт",150)
        check(type(row.get("available")) is bool,"Укажите фактическую доступность маршрута.")
    elif kind=="assignment":
        _text(row.get("actor"),"участник",150)
        check(row.get("side") in access.SIDES,"Укажите сторону назначения.")
        check(isinstance(row.get("recipients"),list) and row["recipients"] and isinstance(row.get("operations"),list) and row["operations"],"Нужны конкретные получатели и операции.")
        for op in row["operations"]:_operation(state,op,row["side"],at)
        check(clock(row.get("startsAt"))<clock(row.get("endsAt")),"Проверьте срок назначения.")
    elif kind=='repair_point':
        check(state.get('rulesSchema')=='3.0','Паспорт материальной ремонтной позиции относится к v3.0.')
        check(row.get('side') in access.SIDES,'Укажите собственную сторону позиции.')
        _world(state,row.get('planet'))
        check(row.get('domain') in {'ground','orbital'},'Подтвердите наземную или орбитальную зону.')
        _text(row.get('position'),'реальная ремонтная позиция',200)
        ids=row.get('physicalIds')
        check(isinstance(ids,list) and ids and len(ids)==len(set(ids)) and all(isinstance(i,str) and i.strip() for i in ids),
              'Нужны разные ID существующего оборудования и исполнителей позиции.')
        kinds=row.get('suitableKinds')
        check(isinstance(kinds,list) and kinds and set(kinds)<={'light','heavy','air','ship_system','infantry'},
              'Подтвердите реальные допустимые типы ремонта или госпиталя.')
        for key in ('controlled','accessible','powered','functional'):
            check(type(row.get(key)) is bool,'Подтвердите фактическое состояние '+key+'.')
        _text(a.get('reason'),'фактическое основание паспорта')
        for other in c['repairPoints'].values():
            if other.get('id')!=ident:
                check((other.get('planet'),other.get('domain'),other.get('position'))!=(row['planet'],row['domain'],row['position']),
                      'У одной реальной ремонтной позиции должен оставаться один постоянный ID.')
        previous=c['repairPoints'].get(ident)
        if previous and (any(o.get('repairPoint')==ident and o.get('status') not in TERMINAL|{'quoted'} for o in c['orders'])
                or any(t.get('repairPoint')==ident and t.get('status') not in {'done','completed','cancelled','lost'} for t in state.get('features',{}).get('tasks',[]))):
            check(all(row.get(k)==previous.get(k) for k in ('side','planet','domain','position','physicalIds','hub','dock')),
                  'Занятую реальную позицию нельзя переносить или подменять через паспорт.')
    elif kind=="asset":
        check(row.get("side") in access.SIDES,"Укажите сторону объекта.")
        check(row.get("kind") in {"light","heavy","air","ship_system","droid","transport"},"Укажите реальный тип объекта.")
        check(type(row.get("alive")) is bool,"Укажите состояние объекта.")
        if row.get("repairPower") is not None:_number(row["repairPower"],"восстанавливаемый прирост")
        previous=c["assets"].get(ident,{})
        busy=previous.get("featureTask") or any(o.get("asset")==ident and o.get("category")=="repair"
                and o.get("status") not in TERMINAL|{"quoted"} for o in c["orders"])
        if busy:
            fillable={'location','repairPoint'} if state.get('rulesSchema')=='3.0' else set()
            check(all(row.get(k,previous.get(k))==previous.get(k) or k in fillable and not previous.get(k)
                      for k in ("side","kind","recipient","location","repairPoint","featureTask","task")),
                  "Занятую единицу нельзя переносить или освобождать изменением карточки; завершите фактическую задачу.")
            for key in ("recipient","location","repairPoint","featureTask","task"):
                if key in previous and previous[key] is not None:row[key]=previous[key]
    else:
        check(row.get("side") in access.SIDES and row.get("source") in {"molavar","hypori","abafar","geonosis","rodia","nal-hutta","ord-mantell"},"Нужен действующий источник скидки.")
        check(isinstance(row.get("skus"),list) and row["skus"] and all(k in CATALOG for k in row["skus"]),"Укажите конкретные подходящие товары.")
        _number(row.get("amount"),"скидка")
        check(clock(row.get("startsAt"))<clock(row.get("endsAt")),"Проверьте срок скидки.")
        previous=c[maps[kind]].get(ident)
        check(not previous or not previous.get("usedBy"),"Использованную скидку нельзя включить повторно.")
    previous=c[maps[kind]].get(ident,{})
    row.update(revision=previous.get("revision",0)+1,updatedAt=at.isoformat(),updatedBy=actor)
    c[maps[kind]][ident]=row
    _audit(c,at,actor,"configure_"+kind,ident,a.get("reason"))


def _purchase_id(spec,side,plan_id,index):
    spec={**spec,"side":side}; sku=spec.get("sku")
    prefix=f"{side}:{plan_id}:{index+1}"
    if isinstance(sku,str) and CATALOG.get(sku,{}).get("category")=="construction":
        spec.setdefault("objectId","installation:"+prefix)
    fields={"repair_hub":("hubId","repair-hub"),"repair_dock":("dockPosition","dock-position"),
            "engineer_regiment":("engineerId","engineer"),"backup_power":("blockId","backup-power"),
            "supply_transport":("shipId","supply-ship"),"supply_replace":("newShipId","supply-ship")}
    if isinstance(sku,str) and sku in fields:
        field,key=fields[sku];spec.setdefault(field,key+":"+prefix)
    return spec

def _plan_quotes(state,items,side,role,actor,rights,at,plan_id):
    check(isinstance(items,list) and len(items)<=30,"Нужен список конкретных позиций, не более 30.")
    trial=deepcopy(state);quotes=[]
    for index,spec in enumerate(items):
        check(isinstance(spec,dict),"Проверьте строку закупки.")
        q=_quote(trial,_purchase_id(spec,side,plan_id,index),role,actor,rights,at,planning=True)
        # Commander plans may fund a CIS common budget, but may not silently buy
        # a fighter-only item through the commander interface.
        check(q["shop"]==side+"_commander","Общие покупки КНС выполняются из отдельного утверждённого бюджета.")
        quotes.append(deepcopy(q))
        fake={**deepcopy(q),"id":"quote-"+str(index),"status":"reserved","day":_day(trial,at,planning=True),"_draftEstimate":True}
        ensure(trial)["orders"].append(fake)
        _reserve_order(trial,fake,at)
        if q.get("discount"):
            # Simulated consumption catches competing claims on the same offer.
            _consume_discount(trial,fake,at)
    return quotes


def _new_plan(state,a,role,actor,rights,at):
    c=ensure(state);side=_side(role,actor,rights,a.get("side"))
    check(role in access.ADMIN_ROLES or _commander(role,actor,rights,side),"Предложение закупок доступно командиру своей стороны.")
    proposed=a.get("items",[])
    check(isinstance(proposed,list) and len(proposed)<=3,"В командирском плане должно быть не более 3 позиций. Уберите лишнюю покупку.")
    old=None
    if a.get("id"):
        old=_find(c["plans"],a["id"],"План")
        check(old.get("status")=="draft" and old["side"]==side and (old["author"]==actor or role in access.ADMIN_ROLES),"Опубликованный или чужой план нельзя подменить.")
    plan_id=old["id"] if old else token_hex(8)
    items=_plan_quotes(state,a.get("items",[]),side,role,actor,rights,at,plan_id)
    budget=_budget_spec(a.get("budget"),at)
    check(side=="cis" or budget is None,"У Республики нет общего магазина и бюджета бойцов.")
    check(items or budget,"Для отказа от покупки используйте всегда доступный вариант «Сохранить ОР».")
    total=sum(x["price"] for x in items)+(budget["amount"] if budget else 0)
    check(total<=available(state,side,at),"План превышает текущие свободные ОР; будущий доход не поступил.")
    label=items[0]["title"]+(f" + ещё {len(items)-1}" if len(items)>1 else "") if items else "Бюджет бойцов КНС"
    if len(items)==1:
        item=items[0]
        spec=item.get("jobSpec") or {}
        if item.get("sku")=="supply_transport" and spec.get("planet") and spec.get("target"):
            label+=" · "+_world(state,spec["planet"])["name"]+" → "+_world(state,spec["target"])["name"]
        elif item.get("planet"):
            label+=" · "+_world(state,item["planet"])["name"]
    plan=dict(id=plan_id,version=old.get("version",0)+1 if old else 1,side=side,catalogVersion=CATALOG_VERSION,
              title=label[:180],status="draft",items=items,total=total,budget=budget,
              author=actor,authorRole=role,createdAt=at.isoformat(),day=_day(state,at,planning=True))
    if old:old.clear();old.update(plan)
    else:c["plans"].append(plan)
    _audit(c,at,actor,"plan",plan["id"])
    if "pollEndsAt" in a:
        check(old is None, "Быстрое голосование открывается по новому закупочному плану.")
        check(access.stamp(a["pollEndsAt"]) is not None, "Укажите дату и время закрытия голосования.")
        _new_poll(state, {"side": side, "plans": [plan_id], "endsAt": a["pollEndsAt"]}, actor, at)
        plan["payOnConfirmation"] = True


def _new_poll(state,a,actor,at):
    c=ensure(state);side=a.get("side");check(side in access.SIDES,"Укажите сторону голосования.")
    ids=a.get("plans");check(isinstance(ids,list) and ids and len(ids)==len(set(ids)),"Укажите разные конкретные планы.")
    end=clock(a.get("endsAt"));check(end>at,"Голосование должно завершаться в будущем.")
    day=_day(state,at)
    check(not any(p["side"]==side and p.get("status")=="voting" for p in c["polls"]),"У стороны уже открыт закупочный бюллетень.")
    if a.get("repeatOf"):
        previous=_find(c["polls"],a["repeatOf"],"Предыдущее голосование")
        check(previous["side"]==side and previous["status"]=="tie" and set(ids)==set(previous["leaders"])-{"save"},"Повторное голосование проводится только между лидерами ничьей.")
    plans=[_find(c["plans"],i,"План") for i in ids if i!="save"]
    check(all(p["side"]==side and p["status"] in {"draft","not_accepted","tie"} for p in plans),"План уже принят, исполняется или относится к другой стороне.")
    poll=dict(id=token_hex(8),side=side,day=day,plans=[p["id"] for p in plans]+["save"],versions={p["id"]:p["version"] for p in plans},
              startsAt=at.isoformat(),endsAt=end.isoformat(),status="voting",ballots={},repeatOf=a.get("repeatOf"))
    for plan in plans:plan.update(status="voting",poll=poll["id"])
    c["polls"].append(poll);_audit(c,at,actor,"poll",poll["id"])


def _close_poll(state,poll,rights,actor,at):
    if poll["status"]!="voting":return
    check(at>=clock(poll["endsAt"]),"Окно голосования ещё не закрыто.")
    voters=rights.get("voters",{}) if isinstance(rights,dict) else {}
    check(isinstance(voters,dict),"Нет доверенной проверки прав голосовавших.")
    counts={i:0 for i in poll["plans"]};valid=[];invalid=[]
    for name,choice in poll["ballots"].items():
        live=voters.get(name)
        if live and _commander(live.get("role","player"),name,live.get("rights",{}),poll["side"]):
            counts[choice]+=1;valid.append(name)
        else:invalid.append(name)
    highest=max(counts.values(),default=0)
    leaders=[i for i,n in counts.items() if n==highest] if highest else []
    winner=leaders[0] if len(leaders)==1 else None
    poll.update(status="accepted" if winner and winner!="save" else "saved" if winner=="save" else "tie" if leaders else "no_votes",
                counts=counts,leaders=leaders,winner=winner,validVoters=valid,invalidVoters=invalid,closedAt=at.isoformat())
    for pid in poll["plans"]:
        if pid=="save":continue
        plan=_find(ensure(state)["plans"],pid,"План")
        check(plan.get("version",1)==poll.get("versions",{}).get(pid,plan.get("version",1)),"Версия плана изменена после голосования.")
        plan["status"]="accepted" if pid==winner else "tie" if pid in leaders else "not_accepted"
    _audit(ensure(state),at,actor,"close_poll",poll["id"])


def _confirm_plan(state,plan,actor,at):
    if plan["status"]=="confirmed":return
    check(plan["status"]=="accepted","Можно подтвердить только победивший план.")
    # Validate/reserve every item on one copy; a failure commits only the explicit
    # review status, never a partial debit, budget or reservation.
    trial=deepcopy(state);tc=ensure(trial);created=[]
    try:
        for frozen in plan["items"]:
            q=_quote(trial,frozen,"owner",actor,{},at)
            check(q["price"]<=frozen["price"],"Цена выше утверждённого предела; нужно новое голосование.")
            previous=deepcopy(frozen)
            if q["sku"] in {"sabotage","recon"} and previous.get("recipient") is None:
                previous["recipient"]=q["recipient"]
                for part in previous.get("components",[]):
                    if part.get("recipient") is None:part["recipient"]=q["recipient"]
            for field in ("sku","side","scale","recipient","template","composition","powerDelta","slots","components","operation","planet","stage","source","route","routes","transport","jobSpec","tariffVersion"):
                check(q.get(field)==previous.get(field),"Состав, получатель, мощность или доставка изменились; нужно новое голосование.")
            order={**q,"id":token_hex(8),"plan":plan["id"],"status":"reserved","createdAt":at.isoformat(),"day":_day(trial,at),"author":plan["author"],"authorRole":plan.get("authorRole"),"approvedPrice":frozen["price"]}
            tc["orders"].append(order);_reserve_order(trial,order,at);created.append(order["id"])
        if plan.get("budget"):
            b=_budget_spec(plan["budget"],at)
            tc["budgets"].append({**b,"id":token_hex(8),"side":"cis","plan":plan["id"],"remaining":b["amount"],"status":"active","approvedAt":at.isoformat()})
        check(available(trial,plan["side"],at)>=0,"Недостаточно свободных ОР с учётом всех резервов.")
        if plan.get("payOnConfirmation"):
            for order_id in created:
                _order_action(trial, {"type": "commerce_pay", "id": order_id}, "admin", actor, {}, at)
    except ValueError as exc:
        plan.update(status="needs_review",reason=str(exc),checkedAt=at.isoformat())
        _audit(ensure(state),at,actor,"needs_review",plan["id"],str(exc))
        return
    tp=_find(tc["plans"],plan["id"])
    tp.update(status="confirmed",orders=created,confirmedAt=at.isoformat(),confirmedBy=actor)
    _audit(tc,at,actor,"confirm",plan["id"])
    state.clear();state.update(trial)


def _common_order(state,a,role,actor,rights,at):
    p=access.principal(role,actor,rights)
    check(p["admin"] or p["cisCommander"],"KT может только голосовать о расходниках; заказ, бюджет и получателя определяет KC.")
    q=_quote(state,a,role,actor,rights,at,shop="cis_common")
    c=ensure(state);order={**q,"id":token_hex(8),"status":"quoted","createdAt":at.isoformat(),"author":actor,"day":_day(state,at)}
    # A missing ceiling is a reviewable request, not permission to spend. The
    # normal UI previews this same command and resubmits its approved maxPrice.
    if a.get("maxPrice") is not None:
        ceiling=_number(a["maxPrice"],"подтверждённая максимальная цена")
        check(q["price"]<=ceiling,"Итоговая цена выросла; проверьте новую цену перед оплатой.")
        budget=_find(c["budgets"],a.get("budget"),"Утверждённый бюджет бойцов")
        _reserve_order(state,order,at)
        _pay(state,order,at,budget)
    elif a.get("budget"):
        # A selected budget must be valid in the displayed quote too. This
        # discarded transaction tests the exact payment path without spending,
        # consuming a discount, or reserving any real physical component.
        trial=deepcopy(state);preview=deepcopy(order)
        budget=_find(ensure(trial)["budgets"],a["budget"],"Утверждённый бюджет бойцов")
        _reserve_order(trial,preview,at);_pay(trial,preview,at,budget)
    c["orders"].append(order)
    _audit(c,at,actor,"common_order",order["id"])


from commerce_fulfillment import _order_action


def apply(state,action,role,actor=None,rights=None,at=None):
    if not isinstance(action,dict) or not str(action.get("type","")).startswith("commerce_"):
        return False
    at=clock(at);rights=rights or {};work=deepcopy(state);kind=action['type']
    defer_local=work.get('rulesSchema')=='3.0' and not work.get('_deferWorkCompletionAt') and (
        kind=='commerce_config' and action.get('kind') in {'asset','repair_point'} or kind=='commerce_loss')
    if defer_local:work['_deferWorkCompletionAt']=at.isoformat()
    settle(work,at);c=ensure(work)
    if kind=="commerce_plan":_new_plan(work,action,role,actor,rights,at)
    elif kind=="commerce_order":_common_order(work,action,role,actor,rights,at)
    elif kind=="commerce_vote":
        poll=_find(c["polls"],action.get("id"),"Бюллетень")
        check(_commander(role,actor,rights,poll["side"]),"Голос доступен только допущенному командиру этой стороны.")
        check(poll["status"]=="voting" and at<clock(poll["endsAt"]),"Голосование уже закрыто.")
        check(action.get("plan") in poll["plans"],"Такого варианта нет в опубликованном бюллетене.")
        poll["ballots"][actor]=action["plan"]
        _audit(c,at,actor,"vote",poll["id"])
    elif kind=="commerce_authority_review":
        _admin(role)
        order=_find(c["orders"],action.get("id"),"Заказ")
        _text(action.get("reason"),"служебная проверка автономного заказа")
        order.update(serviceAuthority="admin",authorityReviewedAt=at.isoformat(),authorityReviewedBy=actor)
        _audit(c,at,actor,"authority_review",order["id"],action["reason"])
    elif kind in {"commerce_config","commerce_poll","commerce_close","commerce_confirm"}:
        _admin(role)
        if kind=="commerce_config":_config(work,action,at,actor)
        elif kind=="commerce_poll":_new_poll(work,action,actor,at)
        elif kind=="commerce_close":_close_poll(work,_find(c["polls"],action.get("id"),"Бюллетень"),rights,actor,at)
        else:_confirm_plan(work,_find(c["plans"],action.get("id"),"План"),actor,at)
    else:_order_action(work,action,role,actor,rights,at)
    if defer_local:
        work.pop('_deferWorkCompletionAt',None)
        industry.close_work(work,at)
        if not work.get('_timelineBatch'):industry.open_work(work,at)
    state.clear();state.update(work)
    return True


def _actions(order,p,actor,state,at):
    status=order.get("status");actions=[]
    if p["admin"]:
        if status=="reserved":actions.append("pay")
        if status=="paid":actions.extend(["prepare","cancel"])
        if status=="reserved":actions.append("cancel")
        if status in {"prepared","partially_delivered"}:actions.append("dispatch")
        if status in {"in_transit","waiting","partially_delivered","prepared"}:actions.append("arrive")
        if status in {"active","working","prepared","waiting"} and order.get("category") not in REINFORCEMENTS|{"support","supply","consumable"}:
            actions.append("complete")
        if status=="paused":actions.append("resume")
        if order.get("arrivedAt") and status not in TERMINAL:
            actions.extend(["cancel"] if _physical_module(order) or order.get('materialEngine') else ["loss","withdraw"])
        if order.get("category") in REINFORCEMENTS|{"support"} and status in {"active","partially_delivered","expired"}:
            actions.extend(["battle_start","battle_end","transfer"])
        if any(c.get("status")=="transferring" for c in order.get("components",[])):actions.append("transfer_arrive")
        if order.get("sku")=="supply" and order.get("arrivedAt"):
            actions.append("supply_restore" if order.get("reserveStartedAt") else "supply_start")
    if order.get("category")=="consumable" and status=="active" and not order.get("usedAt") and \
            (p["admin"] or p["cisCommander"] and p["side"]==order["side"]):
        actions.append("use")
    return list(dict.fromkeys(actions))


def _ground_readiness(state,sides,at):
    # Reuse the quote's checks, but run them independently on an isolated view.
    def assess(fn,*args,**kwargs):
        try:return fn(*args,**kwargs),None
        except ValueError as exc:return None,str(exc)
    result={}
    for world in state.get("planets",[]):
        pid=world["id"];side=world.get("owner")
        if side not in sides:continue
        route,delivery=assess(_automatic_route,state,side,pid,at,local_ground=True)
        _,builders=assess(_automatic_crew,state,side,pid,"builders")
        _,operators=assess(_automatic_crew,state,side,pid,"operators",(route or {}).get("source"))
        plots={}
        for kind in installations.TEMPLATES:
            ident,reason=assess(_automatic_ground_site,state,dict(planet=pid),side,at,kind)
            record=installations.site_record(state,ident) or {}
            plots[kind]=dict(status="ready" if ident else "blocked",position=record.get("position"),
                powerSource=record.get("powerSource"),reason=reason)
        result[pid]=dict(side=side,sites=plots,builders=builders,operators=operators,delivery=delivery,
            route={k:route[k] for k in ("source","destination","durationHours") if k in route} if route else None)
    return result


def project(state,role,actor=None,rights=None,at=None):
    # Settlement of a read projection is isolated; the store persists time changes
    # through the ordinary transactional settlement path.
    state=deepcopy(state);at=clock(at);settle(state,at);c=ensure(state);p=access.principal(role,actor,rights)
    shops=[]
    for shop in SHOPS:
        if not access.can_view(shop["module"],role,actor,rights):continue
        items=[]
        for sku in CATALOG.values():
            if not p["admin"] and p["gameRole"]=="KT" and sku["id"] not in FIELD_CONSUMABLES:continue
            scales=sku["scales"] or [None]
            allowed=[s for s in scales if shop["id"] in _shops_for(sku,shop["side"],s)]
            if not allowed:continue
            row=deepcopy(sku);row["scales"]=[s for s in allowed if s]
            if row["composition"] and row["scales"]:
                row["compositionByScale"] = {scale: _composition(sku, scale) for scale in row["scales"]}
            if shop["id"]=="cis_common" and sku["id"] in COMMON_PACKAGES:
                row["prices"]={"B":sku["prices"]["B"]};row["effect"]="Один утверждённый Б-пакет назначенной существующей отдельной группе КНС."
            items.append(row)
        shops.append({**shop,"catalog":items,"canPropose":shop["id"]!="cis_common" and (p["admin"] or _commander(role,actor,rights,shop["side"])),
                      "canPurchase":shop["id"]=="cis_common" and (p["admin"] or p["cisCommander"])})
    sides=set(access.SIDES) if p["admin"] else {p["side"]} if p["member"] else set()
    commander=p["republicCommander"] or p["cisCommander"]
    plans=[];polls=[]
    for plan in c["plans"]:
        if plan["side"] in sides and (p["admin"] or commander):
            plans.append({**deepcopy(plan),"canConfirm":p["admin"] and plan["status"]=="accepted","canPublish":p["admin"] and plan["status"]=="draft"})
    for poll in c["polls"]:
        if poll["side"] not in sides or not (p["admin"] or commander):continue
        row=deepcopy(poll)
        if not p["admin"]:
            for key in ("ballots","validVoters","invalidVoters"):row.pop(key,None)
        row["ownVote"]=poll["ballots"].get(actor)
        row["canVote"]=_commander(role,actor,rights,poll["side"]) and poll["status"]=="voting" and at<clock(poll["endsAt"])
        polls.append(row)
    orders=[]
    for order in c["orders"]:
        if order["side"] not in sides:continue
        if not p["admin"] and p["gameRole"]=="KT" and order.get("sku") not in FIELD_CONSUMABLES:continue
        if not (p["admin"] or commander) and order.get("shop")!="cis_common":
            continue
        own_request=order.get("author")==actor
        assigned=_assigned(state,actor,order["side"],order.get("recipient"),order.get("operation"),at) if actor else False
        if not (p["admin"] or commander or own_request or assigned or order.get("paidAt") and order.get("shop")!="cis_common"):continue
        row=deepcopy(order)
        for component in row.get("components",[]):
            recipient=_current_recipient(state,component)
            if recipient!=component.get("recipient"):
                component.setdefault("orderedRecipient",component.get("recipient"));component["recipient"]=recipient
        if not p["admin"] and not commander:
            for key in ("plan","author","preparation","result","reason"):row.pop(key,None)
        row["actions"]=_actions(order,p,actor,state,at);row["canUse"]="use" in row["actions"]
        orders.append(row)
    budgets=[]
    if "cis" in sides:
        for budget in c["budgets"]:
            if p['gameRole']=='KT':continue
            row=deepcopy(budget)
            if not p["admin"] and not commander:
                row["spentByActor"]={actor:row.get("spentByActor",{}).get(actor,0)} if actor else {}
                row.pop("spentByRecipient",None)
            budgets.append(row)
    import formations
    data=formations.ensure(state);recipients=[]
    def address_options(ident):
        writable=access.can_procure_unit(state,ident,role,actor,rights)
        repairable=access.can_command_unit(state,ident,role,actor,rights)
        return {"canProcure":writable,"canRepair":repairable,
                **({"directProcurementReason":"Автономное соединение: адресную закупку оформляет ведущий."}
                   if not writable and access.is_autonomous_unit(state,ident) else {})}
    for ident,unit in data.get("units",{}).items():
        try:info=formations.recipient_info(state,ident)
        except ValueError:continue
        if info["side"] in sides:
            visible_name=unit.get("name")
            if not visible_name or visible_name==ident:
                visible_name=state.get("council",{}).get("units",{}).get(ident,{}).get("name") or ident
            recipients.append({**info,"name":visible_name,**address_options(ident)})
    for group in state.get("strategy",{}).get("groups",[]):
        if group.get("side") in sides and not any(r["id"]==group["id"] for r in recipients):
            recipients.append(dict(id=group["id"],name=group.get("title",group["id"]),kind="group",side=group["side"],planet=group.get("planet"),**address_options(group["id"])))
    for world in state.get("planets",[]):
        if world.get("owner") in sides:
            recipients.append(dict(id=world["id"],name=world.get("name",world["id"]),kind="planet",side=world["owner"],planet=world["id"]))
    assignments=[deepcopy(a) for a in c["assignments"].values() if p["admin"] or a.get("actor")==actor and a.get("side") in sides]
    assigned_ids={i for a in assignments for i in a.get("recipients",[])}
    visible_skus={item["id"] for shop in shops for item in shop["catalog"]}
    templates=[deepcopy(t) for t in c["templates"].values() if p["admin"] or t.get("sku") in visible_skus
        and t.get("side") in (None,p["side"]) and (commander or t.get("sku") not in COMMON_PACKAGES or t.get("scale")=="B")]
    result=dict(staff=p["admin"],side=p["side"],shops=shops,catalogVersion=CATALOG_VERSION,treasury={s:balances(state,s,at) for s in sorted(sides)},
                plans=plans,polls=polls,orders=orders,budgets=budgets,templates=templates,recipients=recipients,
                sabotageTargets={s:_hostile_stage_choices(state,s,at,p["admin"]) for s in sorted(sides) if p["admin"] or commander},
                groupTargets={s:_group_target_choices(state,s,at,p["admin"]) for s in sorted(sides) if p["admin"] or commander},
                agreementTargets={s:_agreement_target_choices(state,s,at,p["admin"]) for s in sorted(sides) if p["admin"] or commander},
                routes=[deepcopy(r) for r in c["routes"].values() if r.get("side") in sides],assignments=assignments,
                assets=[deepcopy(a) for a in c["assets"].values() if a.get("side") in sides and (p["admin"] or commander or a.get("recipient") in assigned_ids)],
                repairPoints=[deepcopy(point) for point in c['repairPoints'].values() if point.get('side') in sides and (p['admin'] or commander)],
                discounts=[deepcopy(d) for d in c["discounts"].values() if d.get("side") in sides and (p["admin"] or commander)],now=at.isoformat())
    if any(shop["canPropose"] for shop in shops):
        result["groundReadiness"]=_ground_readiness(state,{shop["side"] for shop in shops if shop["canPropose"]},at)
    if p["admin"]:result.update(audit=deepcopy(c["audit"]),fulfillments=deepcopy(c["fulfillments"]))
    return result
