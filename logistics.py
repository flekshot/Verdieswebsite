"""LEAD-036 physical supply, persistent voyages, and paid logistics orders.

Only commerce moves money. Stocks never arise from a route flag, a visit, a
capture, or migration. ``settle`` advances physical events only; the engine calls
``process_supply_tick`` after closing the previous work segments and before
reserving the next shifts. §§36.3–36.5 are not additional purchase permissions.
"""
from collections import deque
from copy import deepcopy
from datetime import timedelta
from math import ceil, isfinite
from secrets import SystemRandom, token_hex

import access

RULE = 'LEAD-036'
TARIFF = 'v3.0-2026-12-02'
SIDES = ('republic', 'cis')
HUBS = {'republic': 'abafar', 'cis': 'geonosis'}
EDGE_HOURS = .75
LOAD_HOURS = UNLOAD_HOURS = 2
FINISHED = {'completed', 'cancelled', 'lost'}
CATEGORIES = {'supply_logistics'}
CATALOG_DEFS = {
    'supply_transport': dict(title='Собственный транспорт снабжения', category='supply_logistics',
        prices={'republic': 24, 'cis': 32}, hours=48, durationType='service',
        effect='Дополнительный адресный борт: 20 ЕС/12 ч, 1 ОР заранее за активные 24 ч; максимум 2 на сторону и 1 на цель.'),
    'supply_replace': dict(title='Замена утраченного обычного снабженца', category='supply_logistics',
        prices={'republic': 12, 'cis': 16}, hours=48, durationType='service',
        effect='Одна оплаченная замена уничтоженного борта в одном из трёх штатных мест.'),
    'supply_repair': dict(title='Ремонт уцелевшего снабженца', category='supply_logistics',
        prices={'republic': 6, 'cis': 8}, hours=24, durationType='service',
        effect='Один живой повреждённый борт в одном реальном доке, восстановление до Hmax 20.'),
    'supply_relocate': dict(title='Перенос центрального штаба снабжения', category='supply_logistics',
        prices={'republic': 12, 'cis': 18}, hours=48, durationType='service',
        effect='Один центральный источник; свои готовые порт, энергия и склад. Остатки и суда перемещаются фактически.'),
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def clock(at=None):
    from commerce import clock as current
    return current(at)


def _number(value, label='количество', positive=False):
    check(type(value) in (int, float) and isfinite(value) and (value > 0 if positive else value >= 0),
          'Нужно действительное '+label+'.')
    return float(value)


def _text(value, label='подтверждение'):
    check(isinstance(value, str) and 0 < len(value.strip()) <= 1000, 'Нужно фактическое поле: '+label+'.')
    return value.strip()


def _world(state, planet):
    found = next((p for p in state.get('planets', []) if p.get('id') == planet), None)
    check(found is not None, 'Неизвестная планета.')
    return found


def _stock_record(owner, amount=0, known=False, capacity=100):
    return dict(owner=owner, free=float(amount), reserved={}, incoming={}, capacity=capacity,
                known=known, needsConfirmation=not known, quarantined=[])


def ensure(state, fresh=False, at=None):
    """The first call chooses fresh grant or conservative migration, permanently."""
    created = 'logistics' not in state
    data = state.setdefault('logistics', {})
    initial = created and fresh
    data.setdefault('schema', 1)
    data.setdefault('rule', RULE)
    data.setdefault('freshSeeded', initial)
    data.setdefault('anchor', state.get('cadence', {}).get('anchor'))
    for key in ('stocks', 'facilities', 'hubs', 'depots', 'ships', 'claims', 'waves', 'voyages',
                'ticks', 'norms', 'jobs', 'serviceDays', 'damageEvents', 'batches', 'toydariaReserves'):
        data.setdefault(key, {})
    data.setdefault('audit', [])
    for p in state.get('planets', []):
        pid, side = p['id'], p.get('owner')
        amount = (60 if side in {'republic', 'neutral'} else 40) if initial else 0
        data['stocks'].setdefault(pid, _stock_record(side, amount, initial))
        data['facilities'].setdefault(pid, dict(planet=pid, port=initial, powered=initial,
            warehouse=initial, orbit=initial, controlled=initial, known=initial, needsConfirmation=not initial))
    ids = {p['id'] for p in state.get('planets', [])}
    for side, pid in HUBS.items():
        depot_id = 'central:'+side+':'+pid
        data['hubs'].setdefault(side, dict(id='hub:'+side, side=side, planet=pid, depot=depot_id,
            active=initial and pid in ids, known=initial and pid in ids, needsConfirmation=not initial))
        depot = data['depots'].setdefault(depot_id, dict(_stock_record(side, 100 if initial and pid in ids else 0,
            initial and pid in ids, 200), id=depot_id, planet=pid, side=side))
        if initial and pid in ids:
            for slot in range(1, 4):
                ident = 'supply:'+side+':ordinary:'+str(slot)
                data['ships'][ident] = dict(id=ident, side=side, kind='ordinary', slot=slot,
                    power=0, maxHealth=20, health=20, capacity=40, cargo=0, location=pid,
                    status='ready', readyAt=data.get('anchor'), voyage=None, source='fresh_start',
                    ordinarySlot=slot, className='supply')
        if side not in data['norms']:
            count = sum(p.get('owner') == side and p['id'] != data['hubs'][side]['planet'] for p in state.get('planets', []))
            data['norms'][side] = dict(worlds=count, amount=max(8, ceil(8*count/3)), recalculatedAt=data.get('anchor'))
    return data


def _audit(state, at, action, ref, **fields):
    ensure(state)['audit'].append(dict(id=token_hex(8), at=clock(at).isoformat(), action=action, ref=ref, **fields))


def _reconcile_stock(state, pid, at=None):
    data = ensure(state)
    q = data['stocks'][pid]
    actual = _world(state, pid).get('owner')
    if q.get('owner') == actual:
        return q
    prior = q.get('owner')
    if q.get('free', 0) or q.get('reserved'):
        q.setdefault('quarantined', []).append(dict(owner=prior, free=q.get('free', 0),
            reserved=deepcopy(q.get('reserved', {})), at=clock(at).isoformat(),
            reason='Смена владельца; фактическая судьба прежних материалов не подтверждена.', occupiesCapacity=True))
    for claim in list(q.get('reserved', {})):
        if claim in data['claims']:
            data['claims'][claim].update(status='quarantined', quarantinedAt=clock(at).isoformat())
    q.update(owner=actual, free=0.0, reserved={}, incoming={}, known=True, needsConfirmation=False)
    _audit(state, at, 'capture_stock', pid, previousOwner=prior, owner=actual)
    return q


def stock(state, planet):
    _world(state, planet)
    return _reconcile_stock(state, planet)


def central_stock(state, side):
    data = ensure(state)
    check(side in SIDES, 'Неизвестная сторона.')
    return data['depots'][data['hubs'][side]['depot']]


def physical_stock(q):
    return q.get('free', 0)+sum(q.get('reserved', {}).values())


def available_capacity(q, exclude=None):
    occupied = physical_stock(q)+sum(v for k, v in q.get('incoming', {}).items() if k != exclude)
    occupied += sum(r.get('free', 0)+sum(r.get('reserved', {}).values())
                    for r in q.get('quarantined', []) if r.get('occupiesCapacity', True))
    return max(0.0, q.get('capacity', 100)-occupied)


def reserve_material(state, planet, claim, amount, at=None):
    amount = _number(amount, 'количество материала', True)
    _text(claim, 'ID материального резерва')
    data = ensure(state)
    q = _reconcile_stock(state, planet, at)
    old = data['claims'].get(claim)
    if old:
        check(old['planet'] == planet and old['amount'] == amount and old['owner'] == q['owner'],
              'ID резерва уже относится к другой фактической заявке.')
        return old
    check(q.get('known') is True and q.get('free', 0) >= amount, 'Недостаточно подтверждённых свободных ЕС.')
    q['free'] -= amount
    q['reserved'][claim] = amount
    row = dict(id=claim, planet=planet, owner=q['owner'], amount=amount, consumed=0.0,
               remaining=amount, status='reserved', createdAt=clock(at).isoformat())
    data['claims'][claim] = row
    return row


def consume_material(state, claim, amount, at=None):
    amount = _number(amount, 'фактический расход')
    data = ensure(state)
    row = data['claims'].get(claim)
    check(row is not None, 'Материал не был зарезервирован.')
    q = _reconcile_stock(state, row['planet'], at)
    check(row.get('status') == 'reserved' and q.get('owner') == row['owner'], 'Материальный резерв недоступен.')
    remaining = q['reserved'].get(claim, 0)
    check(amount <= remaining+1e-10, 'Расход превышает фактический остаток резерва.')
    amount = min(amount, remaining)
    left = max(0.0, remaining-amount)
    q['reserved'][claim] = left
    row.update(consumed=row['consumed']+amount, remaining=left, lastConsumedAt=clock(at).isoformat())
    return amount


def release_material(state, claim, at=None):
    data = ensure(state)
    row = data['claims'].get(claim)
    if row is None:
        return 0
    q = _reconcile_stock(state, row['planet'], at)
    if row.get('status') != 'reserved' or row['owner'] != q.get('owner'):
        return 0
    amount = q['reserved'].pop(claim, 0)
    q['free'] += amount
    row.update(remaining=0.0, status='released', released=amount, releasedAt=clock(at).isoformat())
    return amount


def work_multiplier(state, planet):
    q = stock(state, planet)
    value = q['free'] if q.get('known') else 0
    return 0 if value <= 0 else .75 if value < 20 else 1.0 if value < 50 else 1.15 if value < 80 else 1.3


def defense_multiplier(state, planet):
    q = stock(state, planet)
    value = q['free'] if q.get('known') else 0
    return .8 if value <= 0 else 1.0 if value < 50 else 1.05 if value < 80 else 1.1


def _blocked(state, pid, side, at=None):
    if _world(state, pid).get('blocked'):
        return True
    import combat
    if combat.active_blockades(state, pid, side, clock(at)):
        return True
    return any(b.get('status') == 'active' and b.get('planet') == pid and b.get('domain') in {'space', 'orbit'}
               for b in state.get('combat', {}).get('battles', {}).values())


def _full_control(p, side):
    return p.get('owner') == side and all(o.get('owner') == side for o in p.get('stages', []))


def _permit(state, pid, side, at):
    p = _world(state, pid)
    if _full_control(p, side):
        return True
    if p.get('owner') != 'neutral':
        return False
    for a in state.get('strategy', {}).get('agreements', []):
        if a.get('planet') == pid and a.get('side') == side and a.get('status') not in {'ended', 'cancelled'}:
            start, end = access.stamp(a.get('startAt')), access.stamp(a.get('expiresAt'))
            if start and end and start <= at < end:
                return True
    permit = state.get('features', {}).get('permits', {}).get(pid, {}).get(side, {})
    start, end = access.stamp(permit.get('startsAt')), access.stamp(permit.get('expiresAt'))
    return bool(permit.get('enabled') is True and (not start or start <= at) and (not end or at < end))


def _powered(state, pid, facility, at):
    p = _world(state, pid)
    if facility.get('powered') is True and p.get('powered', True) is not False and p.get('energy', True) is not False:
        return True
    try:
        import industry
        return bool(industry.power_available(state, facility.get('powerConsumer', 'cargo:'+pid), at))
    except (ImportError, AttributeError, ValueError, KeyError):
        return False


def _facility(state, pid, side, at, orbit=True, allow_neutral=False):
    p = _world(state, pid)
    f = ensure(state)['facilities'].get(pid, {})
    held = _full_control(p, side) or allow_neutral and _permit(state, pid, side, at)
    if not held or not all(f.get(k) is True for k in ('known', 'controlled', 'port', 'warehouse')):
        return False
    if p.get('portWorking', True) is False or p.get('warehouseWorking', True) is False or not _powered(state, pid, f, at):
        return False
    for field in ('portStage', 'energyStage', 'warehouseStage'):
        stage = f.get(field)
        if type(stage) is int:
            stages = p.get('stages', [])
            if not 0 <= stage < len(stages) or stages[stage].get('working') is not True or stages[stage].get('destroyed'):
                return False
    return not orbit or f.get('orbit') is True and not _blocked(state, pid, side, at)


def _toydaria_cis_transit(state, pid, side, at):
    # Not a diplomatic permit: this corridor cannot authorize landing, reserve
    # service, an attack, or a change of political control.
    if pid != 'toydaria' or side != 'cis':
        return False
    p = _world(state, pid)
    if not _full_control(p, 'neutral'):
        return False
    stages = p.get('stages', [])
    if stages and (stages[0].get('working') is not True or stages[0].get('destroyed')):
        return False
    permit = state.get('features', {}).get('permits', {}).get(pid, {}).get(side, {})
    start, end = access.stamp(permit.get('startsAt')), access.stamp(permit.get('expiresAt'))
    return not (permit.get('enabled') is False and (not start or start <= at) and (not end or at < end))


def _passage(state, pid, side, at, *, transit=False):
    f = ensure(state)['facilities'].get(pid, {})
    if transit and side == 'cis' and _world(state, pid).get('owner') == 'neutral':
        allowed = _toydaria_cis_transit(state, pid, side, at)
    else:
        allowed = _permit(state, pid, side, at)
    return allowed and f.get('known') is True and f.get('orbit') is True and not _blocked(state, pid, side, at)


def _route_access(state, route, side, at):
    return all(_passage(state, pid, side, at, transit=0 < index < len(route)-1)
               for index, pid in enumerate(route))


def find_route(state, origin, destination, side, at=None):
    at = clock(at)
    if not _passage(state, origin, side, at) or not _passage(state, destination, side, at):
        return None
    if origin == destination:
        return [origin]
    edges = [tuple(e) for e in state.get('edges', [])]
    blocked = {frozenset(e) for e in state.get('blockedEdges', [])}
    graph = {}
    for a, b in edges:
        if frozenset((a, b)) not in blocked:
            graph.setdefault(a, []).append(b)
            graph.setdefault(b, []).append(a)
    queue, seen = deque([[origin]]), {origin}
    while queue:
        path = queue.popleft()
        for pid in sorted(graph.get(path[-1], [])):
            if pid in seen or not _passage(state, pid, side, at, transit=pid != destination):
                continue
            new = path+[pid]
            if pid == destination:
                return new
            seen.add(pid)
            queue.append(new)
    return None


def _edge_open(state, origin, target, side, at, *, transit=False):
    edge = frozenset((origin, target))
    return edge in {frozenset(e) for e in state.get('edges', [])} and edge not in {
        frozenset(e) for e in state.get('blockedEdges', [])} and _passage(state, target, side, at, transit=transit)


def _leg_open(state, route, origin, target, side, at):
    # If the CIS convoy is already in the corridor, do not let departure
    # bypass a newly closed Toydaria node merely because the next node is open.
    if side == 'cis' and 0 < origin < len(route)-1 and route[origin] == 'toydaria':
        if not _passage(state, route[origin], side, at, transit=True):
            return False
    return _edge_open(state, route[origin], route[target], side, at, transit=0 < target < len(route)-1)


def _route_edges_open(state, route, side, at):
    return all(_leg_open(state, route, index, index+1, side, at) for index in range(len(route)-1))


def _hub_ready(state, side, at, external=True):
    hub = ensure(state)['hubs'][side]
    return hub.get('active') is True and hub.get('known') is True and _facility(state, hub['planet'], side, at, orbit=external)


def _anchor(state):
    data = ensure(state)
    value = access.stamp(state.get('cadence', {}).get('anchor')) or access.stamp(data.get('anchor'))
    check(value is not None, 'Сначала подтвердите T0 кампании.')
    data['anchor'] = value.isoformat()
    return value


def _tick(state, at, period=12):
    start = _anchor(state)
    seconds = (at-start).total_seconds()
    check(seconds > 0 and abs(seconds/(period*3600)-round(seconds/(period*3600))) < 1e-9,
          'Нужна точная общая '+str(period)+'-часовая отметка после T0.')
    return round(seconds/(period*3600))


def _ship_available(state, ship, hub, load_at):
    if ship.get('health', 0) <= 0 or ship.get('status') in {'destroyed', 'repair'} or ship.get('job'):
        return False
    if ship.get('readyAt') and clock(ship['readyAt']) > load_at:
        return False
    current = ensure(state)['voyages'].get(ship.get('voyage'))
    if current and current.get('status') not in FINISHED:
        if current.get('status') == 'waiting' or clock(current['returnAt']) > load_at or current['source'] != hub:
            return False
    elif ship.get('location') != hub or ship.get('cargo', 0) > 0:
        return False
    for v in ensure(state)['voyages'].values():
        if v['ship'] == ship['id'] and v.get('status') not in FINISHED and clock(v['loadAt']) <= load_at < clock(v['returnAt']):
            return False
    return True


def _schedule_voyage(state, wave, ship, target, route, amount, at):
    data = ensure(state)
    tick = clock(wave['at'])
    edges = len(route)-1
    load_at = tick-timedelta(hours=LOAD_HOURS+UNLOAD_HOURS+EDGE_HOURS*edges)
    return_at = tick+timedelta(hours=EDGE_HOURS*edges)
    if load_at < at or 4+2*EDGE_HOURS*edges > 12 or not _ship_available(state, ship, route[0], load_at):
        return None
    ident = wave['id']+':'+ship['id']
    v = dict(id=ident, wave=wave['id'], ship=ship['id'], side=ship['side'], source=route[0], target=target,
        sourceDepot=data['hubs'][ship['side']]['depot'], route=list(route), amount=amount,
        loaded=0, delivered=0, returned=0, loadAt=load_at.isoformat(),
        departAt=(load_at+timedelta(hours=2)).isoformat(), arrivalAt=(tick-timedelta(hours=2)).isoformat(),
        expectedAt=tick.isoformat(), returnAt=return_at.isoformat(), nextAt=load_at.isoformat(),
        status='scheduled', phase='scheduled', position=0, purpose='supply', kind=ship['kind'])
    data['voyages'][ident] = v
    stock(state, target)['incoming'][ident] = amount
    wave['voyages'].append(ident)
    return v


def plan_wave(state, side, tick, at=None):
    """Server-only scheduling. Its random result is persisted even if no ship can sail."""
    at, tick = clock(at), clock(tick)
    number = _tick(state, tick)
    check(side in SIDES and tick > at, 'Волна планируется только заранее для действительной стороны.')
    data = ensure(state)
    ident = 'wave:'+side+':'+str(number)
    if ident in data['waves']:
        _extend_dedicated_wave(state, data['waves'][ident], at)
        return data['waves'][ident]
    wave = dict(id=ident, side=side, at=tick.isoformat(), plannedAt=at.isoformat(), recipients=[], voyages=[],
                dedicatedRecipients=[], status='planned')
    data['waves'][ident] = wave
    if not _hub_ready(state, side, at):
        wave['reason'] = 'Центральный хаб или безопасный внешний подход недоступен.'
        return wave
    hub = data['hubs'][side]['planet']
    candidates = []
    routes = {}
    for p in state.get('planets', []):
        pid = p['id']
        if pid == hub or not _facility(state, pid, side, at) or available_capacity(stock(state, pid)) <= 0:
            continue
        route = find_route(state, hub, pid, side, at)
        if not route or 4+2*EDGE_HOURS*(len(route)-1) > 12:
            continue
        load_at = tick-timedelta(hours=4+EDGE_HOURS*(len(route)-1))
        if load_at < at:
            continue
        routes[pid] = route
        candidates.append(pid)
    ordinary = [s for s in data['ships'].values() if s['side'] == side and s['kind'] == 'ordinary' and s.get('health', 0) > 0]
    chosen = SystemRandom().sample(sorted(candidates), min(3, len(ordinary), len(candidates)))
    for pid in chosen:
        route = routes[pid]
        load_at = tick-timedelta(hours=4+EDGE_HOURS*(len(route)-1))
        ship = next((s for s in sorted(ordinary, key=lambda x:x['id']) if _ship_available(state, s, hub, load_at)), None)
        if ship is None:
            continue
        amount = min(data['norms'][side]['amount'], ship['capacity'], available_capacity(stock(state, pid)))
        if _schedule_voyage(state, wave, ship, pid, route, amount, at):
            wave['recipients'].append(pid)
            ordinary.remove(ship)
    for ship in sorted(data['ships'].values(), key=lambda x:x['id']):
        if ship['side'] != side or ship['kind'] != 'dedicated' or ship.get('health', 0) <= 0:
            continue
        pid = ship.get('target')
        route = routes.get(pid)
        if not route:
            continue
        amount = min(20, available_capacity(stock(state, pid)))
        if amount > 0 and _schedule_voyage(state, wave, ship, pid, route, amount, at):
            wave['dedicatedRecipients'].append(pid)
    return wave


def plan_due_waves(state, at=None):
    at = clock(at)
    anchor = _anchor(state)
    if at < anchor:
        return []
    index = int((at-anchor).total_seconds()//(12*3600))+1
    tick = anchor+timedelta(hours=12*index)
    return [plan_wave(state, side, tick, at) for side in SIDES]


def _clear_incoming(state, voyage):
    ensure(state)['stocks'].get(voyage['target'], {}).get('incoming', {}).pop(voyage['id'], None)
    ensure(state)['depots'].get(voyage.get('sourceDepot'), {}).get('incoming', {}).pop(voyage['id'], None)
    ensure(state)['depots'].get(voyage.get('targetDepot'), {}).get('incoming', {}).pop(voyage['id'], None)


def _cancel_voyage(state, voyage, at, reason):
    _clear_incoming(state, voyage)
    voyage.update(status='cancelled', phase='cancelled', nextAt=None, cancelledAt=at.isoformat(), reason=reason)
    ship = ensure(state)['ships'][voyage['ship']]
    if ship.get('voyage') == voyage['id']:
        ship.update(voyage=None, status='ready' if ship.get('cargo', 0) <= 0 else 'waiting')


def _wait(voyage, ship, phase, at, reason):
    voyage.update(status='waiting', waitPhase=phase, nextAt=None, waitingAt=at.isoformat(), pauseReason=reason)
    ship.update(status='waiting', inTransit=False, pauseReason=reason)


def _service_day(state, ship, at):
    """The approved transport contract pays through the one commerce ledger."""
    data = ensure(state)
    current = data['serviceDays'].get(ship.get('serviceDay'))
    if current and clock(current['startsAt']) <= at < clock(current['endsAt']):
        return current
    check(ship.get('maintenanceAccepted') is True and ship.get('purchase'),
          'Не утверждена суточная смета адресного транспорта.')
    import commerce
    check(commerce.available(state, ship['side'], at) >= 1, 'Нет свободного 1 ОР для нового активного дня.')
    ident = 'supply-service:'+ship['id']+':'+at.isoformat()
    if ident in data['serviceDays']:
        ship['serviceDay'] = ident
        return data['serviceDays'][ident]
    row = dict(id=ident, sku='supply_service', title='Активные 24 ч адресного снабжения',
        category='supply_logistics', side=ship['side'], price=1, basePrice=1, status='created',
        recipient=ship['id'], planet=ship['target'], purchase=ship['purchase'], contract=ship['id'],
        startsAt=at.isoformat(), endsAt=(at+timedelta(hours=24)).isoformat(), author='system',
        approvedByPurchase=ship['purchase'], durationType='service', durationHours=24,
        rule=RULE, tariffVersion=TARIFF, components=[], composition={}, slots=0)
    # With status=created this cannot borrow another order's financial reserve.
    commerce._pay(state, row, at)
    row.update(status='completed', completedAt=at.isoformat())
    commerce.ensure(state)['orders'].append(row)
    data['serviceDays'][ident] = row
    ship['serviceDay'] = ident
    return row


def _begin_return(state, voyage, ship, at):
    _clear_incoming(state, voyage)
    voyage.update(phase='returning', status='returning', nextAt=(at+timedelta(hours=EDGE_HOURS)).isoformat(),
                  returnStartedAt=at.isoformat(), position=len(voyage['route'])-1)
    voyage['returnAt'] = (at+timedelta(hours=EDGE_HOURS*(len(voyage['route'])-1))).isoformat()
    ship.update(status='returning', inTransit=True)


def _finish_voyage(state, voyage, ship, at):
    _clear_incoming(state, voyage)
    voyage.update(status='completed', phase='completed', nextAt=None, completedAt=at.isoformat(),
                  actualReturnAt=at.isoformat())
    ship.update(status='ready', voyage=None, readyAt=at.isoformat(), inTransit=False)
    ship.pop('pauseReason', None)


def _advance_voyage(state, voyage, at):
    data = ensure(state)
    ship = data['ships'][voyage['ship']]
    phase = voyage['phase']
    side = voyage['side']
    if ship.get('health', 0) <= 0:
        _clear_incoming(state, voyage)
        voyage.update(status='lost', phase='lost', nextAt=None, lostAt=at.isoformat())
        return
    if voyage.get('purpose') == 'hub_relocation' and phase in {'scheduled', 'unloading'}:
        _advance_transfer(state, voyage, ship, at)
        return
    if phase == 'scheduled':
        if ship.get('status') != 'ready' or ship.get('location') != voyage['source'] or ship.get('cargo', 0) > 0:
            _cancel_voyage(state, voyage, at, 'Борт фактически не вернулся к загрузке; эта волна пропущена.')
            return
        if not _hub_ready(state, side, at) or data['hubs'][side]['depot'] != voyage['sourceDepot']:
            _cancel_voyage(state, voyage, at, 'Хаб или его внешняя функция недоступны.')
            return
        if not _facility(state, voyage['target'], side, at) or not _route_access(state, voyage['route'], side, at):
            _cancel_voyage(state, voyage, at, 'Цель или фактический путь недоступны к началу рейса.')
            return
        if not _route_edges_open(state, voyage['route'], side, at):
            _cancel_voyage(state, voyage, at, 'Запланированное ребро закрыто к загрузке.')
            return
        q = _reconcile_stock(state, voyage['target'], at)
        requested = min(voyage['amount'], available_capacity(q, voyage['id']), ship['capacity'])
        depot = data['depots'][voyage['sourceDepot']]
        if requested <= 0:
            _cancel_voyage(state, voyage, at, 'Склад цели уже заполнен.')
            return
        if ship['kind'] == 'dedicated':
            # The physical contract enters the central warehouse once per actual
            # allocation; loading can free the very space used by that intake.
            intake = min(20.0, available_capacity(depot)+min(requested, depot['free']))
            amount = min(requested, depot['free']+intake)
            if amount <= 0:
                _cancel_voyage(state, voyage, at, 'Нет места для физического контрактного груза.')
                return
            try:
                day = _service_day(state, ship, at)
            except ValueError as exc:
                _cancel_voyage(state, voyage, at, str(exc))
                return
            depot['free'] = depot['free']+intake-amount
            voyage.update(serviceDay=day['id'], contractInput=intake)
        else:
            amount = min(requested, depot['free'])
            if amount <= 0:
                _cancel_voyage(state, voyage, at, 'Центральный физический запас исчерпан.')
                return
            depot['free'] -= amount
        ship.update(cargo=amount, cargoOwner=side, voyage=voyage['id'], status='loading', inTransit=False)
        q['incoming'][voyage['id']] = amount
        voyage.update(loaded=amount, phase='loading', status='loading', nextAt=(at+timedelta(hours=2)).isoformat(),
                      actualLoadAt=at.isoformat())
    elif phase == 'loading':
        if not _facility(state, voyage['source'], side, at) or not _route_access(state, voyage['route'], side, at):
            _wait(voyage, ship, 'depart', at, 'После загрузки маршрут закрыт; груз остаётся на борту.')
            return
        voyage.update(phase='outbound', status='outbound', position=0,
                      actualDepartAt=at.isoformat(), nextAt=(at+timedelta(hours=EDGE_HOURS)).isoformat())
        ship.update(status='outbound', inTransit=True)
    elif phase == 'outbound':
        index = voyage['position']
        target = voyage['route'][index+1]
        if not _leg_open(state, voyage['route'], index, index+1, side, at):
            _wait(voyage, ship, 'outbound', at, 'Следующий участок закрыт; борт ждёт в последнем безопасном узле.')
            return
        voyage['position'] = index+1
        ship['location'] = target
        if index+1 == len(voyage['route'])-1:
            voyage.update(phase='unloading', status='unloading', actualArrivalAt=at.isoformat(),
                          nextAt=(at+timedelta(hours=2)).isoformat())
            ship.update(status='unloading', inTransit=False)
        else:
            voyage['nextAt'] = (at+timedelta(hours=EDGE_HOURS)).isoformat()
    elif phase == 'unloading':
        route_legal = _route_access(state, voyage['route'], side, at) and _route_edges_open(state, voyage['route'], side, at)
        if not _facility(state, voyage['target'], side, at) or not route_legal:
            # Already carried cargo is never converted to an enemy or captive stock.
            if len(voyage['route']) > 1 and _leg_open(state, voyage['route'], len(voyage['route'])-1, len(voyage['route'])-2, side, at) and not _blocked(state, voyage['target'], side, at):
                voyage['undeliveredReason'] = 'Нет законной безопасной разгрузки; груз возвращается.'
                _begin_return(state, voyage, ship, at)
            else:
                _wait(voyage, ship, 'unloading', at, 'Законность или безопасность фактической разгрузки не подтверждена.')
            return
        q = _reconcile_stock(state, voyage['target'], at)
        accepted = min(ship['cargo'], available_capacity(q, voyage['id']))
        q['free'] += accepted
        ship['cargo'] -= accepted
        voyage.update(delivered=voyage['delivered']+accepted, unloadedAt=at.isoformat())
        _begin_return(state, voyage, ship, at)
    elif phase == 'returning':
        index = voyage['position']
        target = voyage['route'][index-1]
        if not _leg_open(state, voyage['route'], index, index-1, side, at):
            _wait(voyage, ship, 'returning', at, 'Обратный участок закрыт; мгновенного возврата нет.')
            return
        voyage['position'] = index-1
        ship['location'] = target
        if index-1 == 0:
            ship['inTransit'] = False
            if ship['cargo'] > 0:
                voyage.update(phase='hub_unloading', status='hub_unloading',
                              nextAt=(at+timedelta(hours=2)).isoformat())
                ship['status'] = 'unloading'
            else:
                _finish_voyage(state, voyage, ship, at)
        else:
            voyage['nextAt'] = (at+timedelta(hours=EDGE_HOURS)).isoformat()
    elif phase == 'hub_unloading':
        depot = data['depots'][voyage['sourceDepot']]
        if not _facility(state, voyage['source'], side, at):
            _wait(voyage, ship, 'hub_unloading', at, 'Порт возврата недоступен; груз остаётся на борту.')
            return
        accepted = min(ship['cargo'], available_capacity(depot, voyage['id']))
        depot['free'] += accepted
        ship['cargo'] -= accepted
        voyage['returned'] += accepted
        if ship['cargo'] > 0:
            _wait(voyage, ship, 'hub_unloading', at, 'Центральный склад заполнен; остаток продолжает занимать трюм.')
        else:
            _finish_voyage(state, voyage, ship, at)


def _resume_waiting(state, voyage, at):
    """A newly reopened route resumes from now, never from a missed old ETA."""
    data = ensure(state)
    ship = data['ships'][voyage['ship']]
    phase, side = voyage.get('waitPhase'), voyage['side']
    if ship.get('health', 0) <= 0:
        return
    delay = 0
    if phase == 'depart':
        if not _facility(state, voyage['source'], side, at) or not _route_access(state, voyage['route'], side, at):
            return
        phase, delay = 'loading', 0
    elif phase == 'outbound':
        index = voyage['position']
        if not _leg_open(state, voyage['route'], index, index+1, side, at):
            return
        delay = EDGE_HOURS
    elif phase == 'returning':
        index = voyage['position']
        if not _leg_open(state, voyage['route'], index, index-1, side, at):
            return
        delay = EDGE_HOURS
    elif phase == 'unloading':
        if not _facility(state, voyage['target'], side, at):
            return
        delay = 2
    elif phase == 'hub_unloading':
        if not _facility(state, voyage['source'], side, at) or available_capacity(data['depots'][voyage['sourceDepot']]) <= 0:
            return
        delay = 2
    else:
        return
    voyage.update(phase=phase, status=phase, nextAt=(at+timedelta(hours=delay)).isoformat(), resumedAt=at.isoformat())
    voyage.pop('pauseReason', None)
    ship.update(status=phase, inTransit=phase in {'outbound', 'returning'})
    ship.pop('pauseReason', None)


def _ground_battle(state, pid):
    return any(b.get('status') == 'active' and b.get('planet') == pid and b.get('domain', 'ground') == 'ground'
               for b in state.get('combat', {}).get('battles', {}).values()) or any(
        o.get('planet') == pid and o.get('status') in {'battle', 'combat'} and o.get('kind') != 'space'
        for o in state.get('operations', []))


def _neutral_peace(state, p, at):
    if p.get('owner') != 'neutral' or _ground_battle(state, p['id']) or _blocked(state, p['id'], 'neutral', at):
        return False
    f = ensure(state)['facilities'].get(p['id'], {})
    return all(f.get(k) is True for k in ('known', 'port', 'warehouse', 'powered', 'controlled', 'orbit')) and all(
        o.get('owner') == 'neutral' and o.get('working') is True and not o.get('destroyed') for o in p.get('stages', []))


def process_supply_tick(state, at=None):
    """Apply one 12-hour upkeep boundary, without creating or advancing voyages."""
    at = clock(at)
    number = _tick(state, at)
    data = ensure(state)
    key = 'supply-tick:'+str(number)
    if key in data['ticks']:
        return data['ticks'][key]
    event = dict(id=key, at=at.isoformat(), worlds={}, central={})
    if number % 2 == 0:
        for side in SIDES:
            count = sum(p.get('owner') == side and p['id'] != data['hubs'][side]['planet'] for p in state['planets'])
            data['norms'][side] = dict(worlds=count, amount=max(8, ceil(8*count/3)), recalculatedAt=at.isoformat())
    for side in SIDES:
        hub, depot = data['hubs'][side], central_stock(state, side)
        intake, local = 0, 0
        if _hub_ready(state, side, at):
            intake = min(3*data['norms'][side]['amount']+8, available_capacity(depot))
            depot['free'] += intake
        if _hub_ready(state, side, at, external=False):
            q = _reconcile_stock(state, hub['planet'], at)
            local = min(8, depot['free'], available_capacity(q))
            depot['free'] -= local
            q['free'] += local
        event['central'][side] = dict(external=intake, local=local)
    for p in state['planets']:
        pid = p['id']
        q = _reconcile_stock(state, pid, at)
        if not q.get('known'):
            event['worlds'][pid] = dict(known=False, spent=0, needsConfirmation=True)
            continue
        base = 0 if _neutral_peace(state, p, at) else 5
        reserve_cover = _toydaria_cover(state, pid, at) if base and p.get('owner') in SIDES else 0
        battle = 5 if _ground_battle(state, pid) else 0
        needed = max(0, base-reserve_cover)+battle
        spent = min(q['free'], needed)
        q['free'] -= spent
        event['worlds'][pid] = dict(known=True, base=base, battle=battle, reserveCover=reserve_cover,
            spent=spent, shortage=max(0, needed-spent), free=q['free'])
    data['ticks'][key] = event
    return event


def settle(state, at=None):
    at = clock(at)
    data = ensure(state)
    for pid in data['stocks']:
        _reconcile_stock(state, pid, at)
    for v in list(data['voyages'].values()):
        if v.get('status') == 'waiting':
            _resume_waiting(state, v, at)
    while True:
        due = [(clock(v['nextAt']), v['id']) for v in data['voyages'].values()
               if v.get('nextAt') and v.get('status') not in FINISHED and clock(v['nextAt']) <= at]
        if not due:
            break
        when, ident = min(due)
        _advance_voyage(state, data['voyages'][ident], when)
    for job in data['jobs'].values():
        if job.get('status') in FINISHED or job.get('materialEngine'):
            continue
        prior = clock(job['lastWorkAt'])
        reason = work_condition(state, job, at)
        if reason:
            job.update(status='paused', pauseReason=reason, lastWorkAt=at.isoformat())
        elif job.get('status') == 'paused':
            job.update(status='working', lastWorkAt=at.isoformat())
            job.pop('pauseReason', None)
        elif at > prior:
            remaining = job['requiredSeconds']-job['workSeconds']
            elapsed = min(remaining, (at-prior).total_seconds())
            job['workSeconds'] += elapsed
            job['lastWorkAt'] = (prior+timedelta(seconds=elapsed)).isoformat()
        order = _order(state, job['id'])
        if order:
            order.update(status=job['status'], workSeconds=job['workSeconds'], lastWorkAt=job['lastWorkAt'])
            if reason:
                order['pauseReason'] = reason
            elif job['workSeconds'] >= job['requiredSeconds']:
                _finish_job(state, job, order, clock(job['lastWorkAt']), 'Фактическая подготовка завершена.')
    return state


def next_deadline(state, at=None):
    at = clock(at)
    data = ensure(state)
    times = [clock(v['nextAt']) for v in data['voyages'].values() if v.get('nextAt') and v.get('status') not in FINISHED]
    for job in data['jobs'].values():
        if job.get('status') == 'working' and not job.get('materialEngine') and not work_condition(state, job, at):
            left = job['requiredSeconds']-job['workSeconds']
            if left > 0:
                times.append(clock(job['lastWorkAt'])+timedelta(seconds=left))
    return min((t for t in times if t > at), default=None)


def _order(state, ident):
    return next((o for o in state.get('commerce', {}).get('orders', []) if o.get('id') == ident), None)


def _pending_specs(state, except_order=None):
    for order in state.get('commerce', {}).get('orders', []):
        if order.get('id') == except_order or order.get('status') in FINISHED | {'withdrawn', 'expired'}:
            continue
        spec = order.get('jobSpec', {})
        if spec.get('kind') in CATALOG_DEFS:
            yield spec


def _manage(role, actor, rights, side):
    p = access.principal(role, actor, rights)
    check(p['admin'] or p['side'] == side and (p['republicCommander'] or p['cisCommander']),
          'Распоряжение снабжением доступно командованию своей стороны.')
    return p


def _dock_condition(state, spec, side, at, job_id=None):
    data = ensure(state)
    ship = data['ships'].get(spec.get('ship'))
    dock = state.get('installations', {}).get('docks', {}).get(spec.get('dock'), {})
    if not ship or ship.get('side') != side or ship.get('health', 0) <= 0:
        return 'Нужен собственный уцелевший снабженец; уничтоженное не ремонтируется.'
    if dock.get('side') != side or not all(dock.get(k) is True for k in (
            'working', 'accessible', 'controlled', 'supplied', 'safeApproach', 'passportConfirmed')):
        return 'Нужен подтверждённый паспорт действительного безопасного своего дока.'
    dock_power = dock.get('mainPowered', dock.get('powered')) is True
    if not dock_power:
        import industry
        dock_power = industry.power_available(state, dock.get('id', spec.get('dock')), at)
    if not dock_power:
        return 'Нет действующего питания именно этой реальной ремонтной позиции.'
    if not dock.get('zone') or spec.get('position') not in dock.get('positions', []):
        return 'Не подтверждена реальная ремонтная позиция и зона подхода.'
    if ship.get('className', 'supply') not in dock.get('classes', []):
        return 'Паспорт дока не разрешает класс этого снабженца.'
    if ship.get('location') != dock.get('planet') or ship.get('voyage') or ship.get('cargo', 0) > 0:
        return 'Борт ещё не прибыл в док или сохраняет фактическую перевозку.'
    if not _facility(state, dock['planet'], side, at):
        return 'Ремонтный порт, энергия или безопасный орбитальный доступ утрачены.'
    if ship.get('job') not in (None, job_id):
        return 'Этот физический борт уже занят другой работой.'
    queue = 'dock:'+str(spec.get('dock'))+':'+str(spec.get('position'))
    for module in ('logistics', 'industry', 'installations'):
        for job in state.get(module, {}).get('jobs', {}).values():
            if job.get('id') == job_id or job.get('status') in FINISHED | {'stopped'}:
                continue
            other = job.get('spec', {})
            occupied = job.get('queue') == queue or (other.get('dock') == spec.get('dock') and
                (spec.get('position') in other.get('positions', []) or other.get('position') == spec.get('position')))
            if occupied:
                return 'Реальная ремонтная позиция уже занята.'
    return None


def quote_order(state, item, side, role, actor, rights, at=None):
    at = clock(at)
    check(side in SIDES, 'Нужна действительная сторона закупки.')
    _manage(role, actor, rights, side)
    data = ensure(state)
    sku = item.get('sku')
    check(sku in CATALOG_DEFS, 'Неизвестная снабженческая покупка.')
    template = CATALOG_DEFS[sku]
    hub = data['hubs'][side]
    old_spec = item.get('jobSpec', {})
    spec = dict(kind=sku, side=side, price=template['prices'][side], hours=template['hours'],
                tariffVersion=TARIFF, rule=RULE)
    pending = list(_pending_specs(state, item.get('orderId', item.get('id'))))
    if sku == 'supply_transport':
        target = item.get('target', old_spec.get('target', item.get('planet')))
        check(_full_control(_world(state, target), side) and target != hub['planet'], 'Нужна одна своя планета вне центрального хаба.')
        check(item.get('maintenanceAccepted', old_spec.get('maintenanceAccepted')) is True,
              'Смета должна включать 1 ОР заранее за активные 24 часа.')
        own = [s for s in data['ships'].values() if s['side'] == side and s['kind'] == 'dedicated' and s.get('health', 0) > 0]
        waiting = [s for s in pending if s.get('side') == side and s.get('kind') == 'supply_transport']
        check(len(own)+len(waiting) < 2, 'Максимум два действующих или заказанных адресных борта на сторону.')
        check(not any(s.get('target') == target for s in own+waiting), 'На одну планету допускается один адресный борт.')
        ident = item.get('shipId', old_spec.get('shipId')) or 'supply:'+side+':dedicated:'+target
        check(ident not in data['ships'], 'ID уже принадлежит реальному кораблю; для нового корпуса нужен другой ID.')
        check(_hub_ready(state, side, at), 'Подготовка требует действующего своего хаба.')
        spec.update(planet=hub['planet'], target=target, shipId=ident, maintenanceAccepted=True, hubDepot=hub['depot'])
    elif sku == 'supply_replace':
        old_id = item.get('ship', old_spec.get('replaces'))
        old = data['ships'].get(old_id, {})
        check(old.get('side') == side and old.get('kind') == 'ordinary' and old.get('health') == 0,
              'Замена доступна только фактически утраченному обычному снабженцу.')
        slot = old.get('slot')
        check(slot in (1, 2, 3) and not any(s.get('side') == side and s.get('kind') == 'ordinary' and
            s.get('slot') == slot and s.get('health', 0) > 0 for s in data['ships'].values()),
              'Это штатное место уже занято живым бортом.')
        check(not any(s.get('kind') == sku and s.get('side') == side and s.get('slot') == slot for s in pending),
              'Замена этого штатного места уже заказана.')
        ident = item.get('newShipId', old_spec.get('shipId')) or old_id+':replacement'
        check(ident not in data['ships'], 'Новый физический корпус требует отдельного ID.')
        check(_hub_ready(state, side, at), 'Замена требует действующего своего хаба.')
        spec.update(planet=hub['planet'], shipId=ident, replaces=old_id, slot=slot, hubDepot=hub['depot'])
    elif sku == 'supply_repair':
        ship_id = item.get('ship', old_spec.get('ship'))
        ship = data['ships'].get(ship_id, {})
        check(0 < ship.get('health', 0) < ship.get('maxHealth', 0), 'Нужен уцелевший повреждённый корпус.')
        spec.update(ship=ship_id, dock=item.get('dock', old_spec.get('dock')), position=item.get('position', old_spec.get('position')))
        why = _dock_condition(state, spec, side, at, item.get('orderId', item.get('id')))
        check(not why, why)
        dock = state['installations']['docks'][spec['dock']]
        spec.update(planet=dock['planet'], deltaHealth=20-ship['health'], maxHealth=20)
    else:
        target = item.get('target', old_spec.get('planet', item.get('planet')))
        check(target != hub['planet'], 'Новый штаб должен иметь другое фактическое место.')
        check(_facility(state, target, side, at), 'Перенос требует своих готовых порта, энергии, склада и безопасного подхода.')
        check(not any(s.get('kind') == sku and s.get('side') == side for s in pending), 'Другой перенос уже заказан.')
        depot_id = item.get('depotId', old_spec.get('depotId')) or 'central:'+side+':'+target
        spec.update(planet=target, oldDepot=hub['depot'], oldPlanet=hub['planet'], depotId=depot_id)
    return dict(jobSpec=spec, price=spec['price'], basePrice=spec['price'], durationHours=spec['hours'],
        planet=spec['planet'], recipient=spec.get('shipId', spec.get('ship', spec['planet'])),
        components=[], slots=0, composition={}, powerDelta=0, tariffVersion=TARIFF, rule=RULE)


def prepare_order(state, order, action, at=None):
    at = clock(at)
    check(order.get('paidAt') and _order(state, order.get('id')) is not None, 'Сначала реально оплатите общий заказ.')
    reason = _text(action.get('reason'), 'подтверждение фактического заказа или ремонта')
    if order.get('deliveryManifest'):
        return order['deliveryManifest']
    spec = order.get('jobSpec', {})
    check(spec.get('kind') in CATALOG_DEFS and spec.get('tariffVersion'), 'Нужна утверждённая снабженческая смета.')
    order['deliveryManifest'] = dict(kind='external_preparation' if spec['kind'] != 'supply_repair' else 'physical_dock_service',
        planet=spec['planet'], confirmedAt=at.isoformat(), confirmation=reason,
        noInstantHull=True, equipment=[], sourceOrder=order['id'])
    return order['deliveryManifest']


def work_condition(state, job, at=None):
    at = clock(at)
    spec, side = job['spec'], job['side']
    if spec['kind'] == 'supply_repair':
        return _dock_condition(state, spec, side, at, job['id'])
    if not _facility(state, spec['planet'], side, at):
        return 'Площадка подготовки потеряла собственный контроль, порт, энергию или безопасный подход.'
    if spec['kind'] in {'supply_transport', 'supply_replace'}:
        hub = ensure(state)['hubs'][side]
        if hub.get('active') is not True or hub.get('depot') != spec.get('hubDepot'):
            return 'Исходный центральный хаб подготовки больше не действует.'
    return None


def start_order(state, order, at=None):
    at = clock(at)
    data = ensure(state)
    if order.get('id') in data['jobs']:
        return data['jobs'][order['id']]
    check(order.get('paidAt') and order.get('arrivedAt') and order.get('deliveryManifest') and
          _order(state, order.get('id')) is not None, 'Работа требует оплаченного подтверждённого заказа на реальном месте.')
    spec = deepcopy(order.get('jobSpec', {}))
    check(spec.get('kind') in CATALOG_DEFS and spec.get('tariffVersion'), 'Неизвестная оплаченная смета.')
    job = dict(id=order['id'], purchase=order['id'], side=order['side'], kind=spec['kind'], spec=spec,
        planet=spec['planet'], status='working', startedAt=at.isoformat(), lastWorkAt=at.isoformat(),
        workSeconds=0, requiredSeconds=spec['hours']*3600, price=order['price'], paidAt=order['paidAt'],
        rule=RULE, tariffVersion=spec['tariffVersion'])
    why = work_condition(state, job, at)
    check(not why, why)
    if spec['kind'] == 'supply_repair':
        job.update(materialEngine=True, accelerated=False, materialsPerShift=3,
                   queue='dock:'+spec['dock']+':'+spec['position'])
        import industry
        check(callable(getattr(industry, 'register_work', None)), 'Материальная очередь ремонта ещё не подключена.')
        industry.register_work(state, job, queue=job['queue'], kind='supply_repair', accelerated=False, at=at)
        data['ships'][spec['ship']].update(job=job['id'], status='repair')
    data['jobs'][job['id']] = job
    order.update(status='working', workStartedAt=at.isoformat(), lastWorkAt=at.isoformat(), workSeconds=0)
    _audit(state, at, 'start_paid_job', job['id'], side=job['side'])
    return job


def _finish_job(state, job, order, at, reason):
    if job.get('status') == 'completed':
        return
    data, spec = ensure(state), job['spec']
    side = job['side']
    if spec['kind'] in {'supply_transport', 'supply_replace'}:
        ident = spec['shipId']
        check(ident not in data['ships'], 'Физический ID нового корпуса уже существует.')
        ship = dict(id=ident, side=side, kind='dedicated' if spec['kind'] == 'supply_transport' else 'ordinary',
            power=0, health=20, maxHealth=20, capacity=40, cargo=0, location=spec['planet'],
            status='ready', readyAt=at.isoformat(), voyage=None, purchase=job['id'], className='supply')
        if ship['kind'] == 'dedicated':
            ship.update(target=spec['target'], maintenanceAccepted=True, serviceDay=None)
        else:
            check(not any(s.get('side') == side and s.get('kind') == 'ordinary' and s.get('slot') == spec['slot'] and
                s.get('health', 0) > 0 for s in data['ships'].values()), 'Штатное место уже занято; второй борт не создаётся.')
            ship.update(slot=spec['slot'], ordinarySlot=spec['slot'], replaces=spec['replaces'])
            data['ships'][spec['replaces']]['replacedBy'] = ident
        data['ships'][ident] = ship
    elif spec['kind'] == 'supply_repair':
        ship = data['ships'][spec['ship']]
        check(0 < ship['health'] <= 20, 'Утраченное нельзя возвращать ремонтом.')
        ship.update(health=min(20, ship['health']+spec['deltaHealth']), status='ready', readyAt=at.isoformat())
        ship.pop('job', None)
    else:
        old = data['hubs'][side]
        old_history = deepcopy(old)
        data.setdefault('hubHistory', []).append(dict(old_history, stoppedAt=at.isoformat(), replacement=spec['planet']))
        depot_id = spec['depotId']
        data['depots'].setdefault(depot_id, dict(_stock_record(side, 0, True, 200), id=depot_id,
            planet=spec['planet'], side=side, createdBy=job['id']))
        old.update(planet=spec['planet'], depot=depot_id, active=True, known=True,
                   needsConfirmation=False, relocatedAt=at.isoformat(), purchase=job['id'])
        # Old depots and every surviving hull retain their real locations/content.
    job.update(status='completed', completedAt=at.isoformat(), result=reason)
    order.update(status='completed', completedAt=at.isoformat(), reason=reason)
    _audit(state, at, 'complete_paid_job', job['id'], side=side)


def complete_order(state, order, at=None, reason=None):
    at = clock(at)
    settle(state, at)
    job = ensure(state)['jobs'].get(order.get('id'))
    check(job is not None, 'Нет фактической снабженческой работы.')
    if job.get('status') == 'completed':
        return
    why = work_condition(state, job, at)
    check(not why, why)
    check(job['workSeconds']+1e-8 >= job['requiredSeconds'], 'Не выполнены требуемые фактические часы работы.')
    _finish_job(state, job, order, at, reason or 'Фактические рабочие часы выполнены.')


def resume_order(state, order, at=None):
    at = clock(at)
    job = ensure(state)['jobs'].get(order.get('id'))
    check(job is not None and job.get('status') == 'paused', 'Нет приостановленной работы.')
    why = work_condition(state, job, at)
    check(not why, why)
    job.update(status='working', lastWorkAt=at.isoformat())
    job.pop('pauseReason', None)
    order.update(status='working', lastWorkAt=at.isoformat())
    order.pop('pauseReason', None)
    if job.get('materialEngine'):
        import industry
        industry.open_work(state, at)
    return job


def cancel_order(state, order, at=None, reason=None):
    at = clock(at)
    reason = _text(reason, 'подтверждение закрытия работы')
    job = ensure(state)['jobs'].get(order.get('id'))
    if job is None:
        return False
    if job.get('status') == 'cancelled':
        return True
    check(job.get('status') not in FINISHED, 'Завершённую работу нельзя отменить задним числом.')
    if job.get('materialEngine'):
        import industry
        industry.close_work(state, at)
    else:
        settle(state, at)
    check(job.get('status') not in FINISHED, 'Работа уже фактически завершилась.')
    if job.get('materialEngine'):
        industry._release_shift(state, job, at)
    for claim, record in ensure(state)['claims'].items():
        if record.get('job') == job['id'] or claim.startswith(job['id']+':'):
            release_material(state, claim, at)
    job.update(status='cancelled', cancelledAt=at.isoformat(), result=reason)
    ship = ensure(state)['ships'].get(job['spec'].get('ship'), {})
    if ship.get('job') == job['id']:
        ship.pop('job', None)
        ship.update(status='ready', readyAt=at.isoformat())
    order.update(status='cancelled', cancelledAt=at.isoformat(), reason=reason, refund=0)
    return True


def register_toydaria_reserve(state, side, target, batch_id, at=None, broken_at=None):
    """Assign a verified already-landed 20-ES batch; never mint a transit service."""
    at = clock(at)
    data = ensure(state)
    batch = data['batches'].get(batch_id)
    old = data['toydariaReserves'].get(batch_id)
    if old:
        check(old['side'] == side and old['target'] == target and (broken_at is None or
              old.get('activatedAt') == clock(broken_at).isoformat()), 'Эта партия уже закреплена; срок не перезапускается.')
        return old
    check(batch and batch.get('verified') is True and batch.get('side') == side and batch.get('planet') == 'toydaria',
          'Нужна подтверждённая фактическая партия покупателя, уже доставленная на Тойдарию.')
    arrived = access.stamp(batch.get('deliveredAt'))
    check(arrived and arrived <= at and batch.get('remaining', 0) >= 20 and batch.get('physicalIds') and batch.get('transport'),
          'Нужны реальные 20 ЕС, борт, идентификаторы партии и подтверждённое прибытие.')
    route = batch.get('route', [])
    check(isinstance(route, list) and len(route) >= 2 and route[-1] == 'toydaria' and
          len(route) == len(set(route)) and all(frozenset((a,b)) in {frozenset(e) for e in state.get('edges', [])}
          for a,b in zip(route, route[1:])), 'Не подтверждён действительный маршрут фактической партии.')
    check(_full_control(_world(state, target), side) and frozenset(('toydaria', target)) in {
          frozenset(e) for e in state.get('edges', [])}, 'Резерв предназначен одному собственному соседнему миру.')
    check(_facility(state, 'toydaria', side, at, allow_neutral=True), 'Нет действующего права и условий на Тойдарии.')
    check(not any(r['side'] == side and r['target'] == target and r.get('remaining', 0) > 0 and
          (not r.get('expiresAt') or at <= clock(r['expiresAt'])) for r in data['toydariaReserves'].values()),
          'У цели уже есть закреплённый действующий резерв.')
    if broken_at is not None:
        broke = clock(broken_at)
        check(arrived <= broke <= at, 'Разрыв линии не может предшествовать фактической доставке этой партии.')
        check(find_route(state, data['hubs'][side]['planet'], target, side, broke) is None or
              _world(state, target).get('supplied') is False, 'Основная линия фактически ещё не прервана.')
    row = dict(id=batch_id, batch=batch_id, side=side, target=target, amount=20, remaining=20,
        assignedAt=at.isoformat(), activatedAt=None, expiresAt=None, portions=[], source=RULE)
    batch['remaining'] -= 20
    batch.update(status='reserved', assignedTo=target)
    data['toydariaReserves'][batch_id] = row
    if broken_at is not None:
        mark_toydaria_break(state, batch_id, broken_at)
    return row


def mark_toydaria_break(state, reserve_id, at=None):
    at = clock(at)
    data = ensure(state)
    row = data['toydariaReserves'].get(reserve_id)
    check(row is not None, 'Не закреплена фактически доставленная партия Тойдарии.')
    if row.get('activatedAt'):
        return row
    check(at >= clock(row['assignedAt']), 'Разрыв должен следовать за закреплением фактического резерва.')
    side = row['side']
    check(find_route(state, data['hubs'][side]['planet'], row['target'], side, at) is None or
          _world(state, row['target']).get('supplied') is False, 'Нет фактического разрыва основной линии.')
    row.update(activatedAt=at.isoformat(), expiresAt=(at+timedelta(hours=48)).isoformat())
    return row


def _toydaria_cover(state, pid, at):
    data = ensure(state)
    side = _world(state, pid).get('owner')
    for row in data['toydariaReserves'].values():
        if row['target'] != pid or row['side'] != side or row.get('remaining', 0) < 5 or len(row['portions']) >= 4:
            continue
        start, end = access.stamp(row.get('activatedAt')), access.stamp(row.get('expiresAt'))
        if not start or not end or not start < at <= end:
            continue
        if find_route(state, data['hubs'][side]['planet'], pid, side, at) is not None and _world(state, pid).get('supplied') is not False:
            continue
        if not _facility(state, 'toydaria', side, at, allow_neutral=True) or not _facility(state, pid, side, at):
            continue
        if not _edge_open(state, 'toydaria', pid, side, at):
            continue
        if any(p['at'] == at.isoformat() for p in row['portions']):
            return 5
        row['remaining'] -= 5
        row['portions'].append(dict(at=at.isoformat(), amount=5, purpose='base_upkeep_only'))
        return 5
    return 0


def _configure(state, action, actor, at):
    data = ensure(state)
    reason = _text(action.get('reason'), 'подтверждение фактического состояния')
    kind = action.get('kind')
    record = deepcopy(action.get('record', {}))
    check(isinstance(record, dict), 'Нужна фактическая запись.')
    if kind == 'facility':
        pid = record.get('planet')
        _world(state, pid)
        for field in ('port', 'powered', 'warehouse', 'orbit', 'controlled'):
            check(type(record.get(field)) is bool, 'Подтвердите поле '+field+'.')
        record.update(known=True, needsConfirmation=False, confirmedAt=at.isoformat(), confirmedBy=actor)
        data['facilities'][pid] = record
        ref = pid
    elif kind == 'stock':
        pid = record.get('planet')
        q = _reconcile_stock(state, pid, at)
        amount = _number(record.get('free'), 'подтверждённый свободный остаток')
        check(amount <= q['capacity']-sum(q['reserved'].values())-sum(q['incoming'].values()),
              'Физический остаток вместе с резервами и ожидаемым грузом превышает склад.')
        previous = q['free']
        q.update(free=amount, known=True, needsConfirmation=False, confirmedBy=actor, confirmedAt=at.isoformat())
        record.update(previous=previous, owner=q['owner'])
        ref = pid
    elif kind == 'hub':
        side, pid = record.get('side'), record.get('planet')
        check(side in SIDES and _facility(state, pid, side, at), 'Нужен собственный действующий подтверждённый хаб.')
        hub = data['hubs'][side]
        check(not hub.get('known') or hub['planet'] == pid, 'Перенос известного хаба требует оплаченного заказа.')
        amount = _number(record.get('free'), 'фактический центральный остаток')
        check(amount <= 200, 'Вместимость центрального склада 200 ЕС.')
        depot_id = 'central:'+side+':'+pid
        data['depots'].setdefault(depot_id, dict(_stock_record(side, 0, True, 200), id=depot_id, planet=pid, side=side))
        depot = data['depots'][depot_id]
        check(amount+sum(depot['reserved'].values())+sum(depot['incoming'].values()) <= 200, 'Центральный склад переполнен.')
        depot.update(free=amount, known=True, needsConfirmation=False)
        hub.update(planet=pid, depot=depot_id, active=True, known=True, needsConfirmation=False)
        ref = side
    elif kind == 'ship':
        ident = _text(record.get('id'), 'реальный ID снабженца')
        check(ident not in data['ships'], 'Существующий корпус нельзя перезаписать или воскресить.')
        check(data.get('freshSeeded') is False and record.get('provenance') == 'confirmed_legacy',
              'Новый корпус получают через оплаченный заказ; здесь подтверждается только прежний сыгранный факт.')
        side = record.get('side')
        check(side in SIDES and record.get('kind') in {'ordinary', 'dedicated'}, 'Укажите сторону и вид реального борта.')
        _world(state, record.get('location'))
        health = _number(record.get('health'), 'фактический H')
        check(health <= 20, 'H снабженца не превышает 20.')
        cargo = _number(record.get('cargo'), 'фактический груз')
        check(cargo <= 40, 'Вместимость трюма 40 ЕС.')
        if record['kind'] == 'ordinary':
            check(record.get('slot') in (1, 2, 3) and not any(s['side'] == side and s['kind'] == 'ordinary' and
                s.get('slot') == record['slot'] and s.get('health', 0) > 0 for s in data['ships'].values()), 'Штатное место уже занято.')
        else:
            check(record.get('purchaseEvidence'), 'Для прежнего адресного борта нужна подтверждённая история оплаты.')
            check(sum(s['side'] == side and s['kind'] == 'dedicated' and s.get('health', 0) > 0 for s in data['ships'].values()) < 2,
                  'На стороне уже два живых адресных борта.')
        record.update(health=health, maxHealth=20, power=0, cargo=cargo, capacity=40,
            status='destroyed' if health == 0 else 'waiting' if cargo else 'ready', readyAt=at.isoformat(),
            voyage=None, className='supply', confirmedBy=actor, confirmedAt=at.isoformat())
        data['ships'][ident] = record
        ref = ident
    elif kind == 'batch':
        ident = _text(record.get('id'), 'ID фактической партии')
        check(ident not in data['batches'], 'Партия уже учтена; повторное подтверждение не создаёт материал.')
        check(record.get('side') in SIDES and record.get('planet') == 'toydaria', 'Подтверждается фактическая партия покупателя на Тойдарии.')
        arrived = access.stamp(record.get('deliveredAt'))
        amount = _number(record.get('amount'), 'реальный объём доставленной партии', True)
        ids = record.get('physicalIds')
        check(isinstance(ids, list) and ids and len(ids) == len(set(ids)) and all(isinstance(i, str) and i for i in ids), 'Нужны разные реальные ID партии.')
        check(not any(set(ids) & set(b.get('physicalIds', [])) for b in data['batches'].values()), 'Эти физические материалы уже учтены.')
        check(arrived is not None and arrived <= at and record.get('transport') and record.get('route') and record['route'][-1] == 'toydaria',
              'Нужны уже совершённая доставка, реальный борт и маршрут.')
        _text(record.get('evidence'), 'накладная фактического подвоза из партии покупателя')
        record.update(remaining=amount, verified=True, confirmedBy=actor, confirmedAt=at.isoformat())
        data['batches'][ident] = record
        ref = ident
    else:
        raise ValueError('Неизвестный вид подтверждаемого снабженческого факта.')
    _audit(state, at, 'confirm_'+kind, ref, actor=actor, reason=reason, record=record)


def _damage(state, action, at):
    data = ensure(state)
    ship = data['ships'].get(action.get('ship'))
    check(ship is not None, 'Нет реального снабженца.')
    ident = _text(action.get('eventId'), 'единственный ID фактического повреждения')
    amount = _number(action.get('amount'), 'фактический урон', True)
    if ident in data['damageEvents']:
        old = data['damageEvents'][ident]
        check(old['ship'] == ship['id'] and old['amount'] == amount, 'ID урона уже имеет другой фактический смысл.')
        return old
    reason = _text(action.get('reason'), 'подтверждённый боевой результат')
    dealt = min(ship['health'], amount)
    ship['health'] -= dealt
    event = dict(id=ident, ship=ship['id'], amount=amount, dealt=dealt, at=at.isoformat(), reason=reason)
    data['damageEvents'][ident] = event
    if ship['health'] <= 0:
        event['lostCargo'] = ship.get('cargo', 0)
        ship.update(status='destroyed', cargo=0, destroyedAt=at.isoformat(), inTransit=False)
        for v in data['voyages'].values():
            if v['ship'] == ship['id'] and v.get('status') not in FINISHED:
                _clear_incoming(state, v)
                v.update(status='lost', phase='lost', nextAt=None, lostAt=at.isoformat())
        ship['voyage'] = None
        if ship.get('job'):
            job = data['jobs'].get(ship['job'])
            if job:
                if job.get('materialEngine'):
                    import industry
                    industry._release_shift(state, job, at)
                job.update(status='lost', stoppedAt=at.isoformat())
                order = _order(state, job['id'])
                if order:
                    order.update(status='lost', stoppedAt=at.isoformat())
    return event


def apply(state, action, role, actor=None, rights=None, at=None):
    at = clock(at)
    data = ensure(state)
    verb = action.get('type')
    principal = access.principal(role, actor, rights)
    if verb == 'logistics_hub_transfer':
        ship = data['ships'].get(action.get('ship'))
        check(ship is not None, 'Неизвестный физический борт.')
        _manage(role, actor, rights, ship['side'])
        transfer_to_hub(state, ship['id'], action.get('amount', 0), at, ident=action.get('voyageId'))
        return state
    if verb == 'logistics_target':
        ship = data['ships'].get(action.get('ship'))
        check(ship is not None and ship.get('kind') == 'dedicated' and ship.get('health', 0) > 0, 'Нужен живой адресный борт.')
        _manage(role, actor, rights, ship['side'])
        hub = data['hubs'][ship['side']]
        check(ship.get('status') == 'ready' and ship.get('location') == hub['planet'] and not ship.get('voyage') and ship.get('cargo', 0) == 0,
              'Менять адрес можно только после фактического возврата на действующий хаб.')
        day = int((at-_anchor(state)).total_seconds()//86400)
        check(day >= 0 and ship.get('lastTargetDay') != day, 'Адрес меняется не чаще одного раза за общие 24 часа.')
        target = action.get('planet', action.get('target'))
        check(_full_control(_world(state, target), ship['side']) and target != hub['planet'], 'Нужен один собственный мир вне хаба.')
        check(not any(s['id'] != ship['id'] and s['side'] == ship['side'] and s['kind'] == 'dedicated' and
            s.get('health', 0) > 0 and s.get('target') == target for s in data['ships'].values()), 'У цели уже есть адресный транспорт.')
        check(not any(s.get('kind') == 'supply_transport' and s.get('side') == ship['side'] and s.get('target') == target
                      for s in _pending_specs(state)), 'На цель уже заказан адресный транспорт.')
        for v in data['voyages'].values():
            if v['ship'] == ship['id'] and v.get('status') == 'scheduled':
                _cancel_voyage(state, v, at, 'Новое законное назначение после возврата; старая волна не переназначается.')
        ship.update(target=target, lastTargetDay=day, targetChangedAt=at.isoformat())
        _audit(state, at, 'target', ship['id'], side=ship['side'], target=target, actor=actor)
        return state
    check(principal['admin'], 'Физические подтверждения и планирование доступны только служебному полномочию A.')
    if verb == 'logistics_configure':
        _configure(state, action, actor, at)
    elif verb == 'logistics_damage':
        _damage(state, action, at)
    elif verb == 'logistics_plan_wave':
        plan_wave(state, action.get('side'), action.get('tick'), at)
    elif verb == 'logistics_toydaria_reserve':
        register_toydaria_reserve(state, action.get('side'), action.get('planet', action.get('target')),
            action.get('batch'), at, action.get('brokenAt'))
    elif verb == 'logistics_toydaria_break':
        mark_toydaria_break(state, action.get('reserve'), at)
    elif verb == 'logistics_retreat_damage':
        check(action.get('inBattle') is True, 'Само ожидание вне боя не наносит урон отхода.')
        _damage(state, dict(action, amount=2), at)
    else:
        raise ValueError('Неизвестное снабженческое действие; бесплатного приказа строительства нет.')
    return state


def _stock_view(q):
    result = {k:deepcopy(q.get(k)) for k in ('owner', 'free', 'reserved', 'incoming', 'capacity', 'known', 'needsConfirmation')}
    result.update(physical=physical_stock(q), reservedTotal=sum(q.get('reserved', {}).values()),
        incomingTotal=sum(q.get('incoming', {}).values()), availableCapacity=available_capacity(q),
        quarantinedCapacity=sum(r.get('free', 0)+sum(r.get('reserved', {}).values()) for r in q.get('quarantined', []) if r.get('occupiesCapacity', True)))
    return result


def observation_snapshot(state, planet, at=None):
    """A dated local payload; defense chooses and freezes observed categories."""
    at = clock(at)
    data = ensure(state)
    q = data['stocks'].get(planet, _stock_record(None))
    stocks = {k:deepcopy(_stock_view(q).get(k)) for k in ('owner', 'free', 'capacity', 'known', 'needsConfirmation',
        'physical', 'reservedTotal', 'incomingTotal', 'availableCapacity', 'quarantinedCapacity')}
    ships = [{k:deepcopy(s.get(k)) for k in ('id', 'side', 'kind', 'location', 'health', 'maxHealth', 'power',
        'capacity', 'cargo', 'status', 'voyage')} for s in data['ships'].values() if s.get('location') == planet and not s.get('inTransit')]
    seen = {s['id'] for s in ships}
    voyages = [{k:deepcopy(v.get(k)) for k in ('id', 'ship', 'status', 'phase', 'source', 'target', 'expectedAt',
        'returnAt', 'nextAt', 'loaded', 'delivered')} for v in data['voyages'].values()
        if v['ship'] in seen and v.get('status') not in FINISHED | {'scheduled'}]
    facility = {k:deepcopy(data['facilities'].get(planet, {}).get(k)) for k in ('known', 'port', 'powered', 'warehouse', 'orbit', 'controlled')}
    return dict(observedAt=at.isoformat(), planet=planet, stock=stocks, facilities=facility, ships=ships, voyages=voyages)


def project(state, role, actor=None, rights=None, at=None):
    at = clock(at)
    data = ensure(state)
    p = access.principal(role, actor, rights)
    sides = set(SIDES) if p['admin'] else {p['side']} if p['member'] else set()
    manage = p['admin'] or p['republicCommander'] or p['cisCommander']
    result = dict(staff=p['admin'], canManage=bool(manage), rule=RULE,
        stocks={pid:_stock_view(q) for pid,q in data['stocks'].items() if p['admin'] or _world(state, pid).get('owner') in sides},
        facilities={pid:deepcopy(f) for pid,f in data['facilities'].items() if p['admin'] or _world(state, pid).get('owner') in sides},
        hubs={side:dict(deepcopy(h), stock=_stock_view(data['depots'][h['depot']])) for side,h in data['hubs'].items() if side in sides},
        norms={side:deepcopy(n) for side,n in data['norms'].items() if side in sides},
        ships={i:deepcopy(s) for i,s in data['ships'].items() if s.get('side') in sides},
        voyages={i:deepcopy(v) for i,v in data['voyages'].items() if v.get('side') in sides},
        waves={i:deepcopy(w) for i,w in data['waves'].items() if w.get('side') in sides},
        toydariaReserves={i:deepcopy(r) for i,r in data['toydariaReserves'].items() if r.get('side') in sides})
    if manage:
        result['depots'] = {i:deepcopy(d) for i,d in data['depots'].items()
            if p['admin'] or d.get('side') in sides and _full_control(_world(state, d.get('planet')), d.get('side'))}
        result['catalog'] = {sku:{'id':sku, **deepcopy(row), 'prices':{s:v for s,v in row['prices'].items() if s in sides}} for sku,row in CATALOG_DEFS.items()}
        result['jobs'] = {i:deepcopy(j) for i,j in data['jobs'].items() if j.get('side') in sides}
        result['serviceDays'] = {i:deepcopy(d) for i,d in data['serviceDays'].items() if d.get('side') in sides}
    else:
        keys = ('id', 'side', 'kind', 'planet', 'status', 'startedAt', 'lastWorkAt', 'workSeconds', 'requiredSeconds', 'pauseReason', 'completedAt')
        result['jobs'] = {i:{k:deepcopy(j.get(k)) for k in keys} for i,j in data['jobs'].items() if j.get('side') in sides}
        result['serviceDays'] = {i:{k:deepcopy(d.get(k)) for k in ('id', 'contract', 'startsAt', 'endsAt', 'planet')} for i,d in data['serviceDays'].items() if d.get('side') in sides}
    if p['admin']:
        result.update(audit=deepcopy(data['audit']), depots=deepcopy(data['depots']), batches=deepcopy(data['batches']))
    return result


def _extend_dedicated_wave(state, wave, at):
    """Newly ready fixed-address hulls may join; ordinary addresses never reroll."""
    data = ensure(state)
    side = wave['side']
    if not _hub_ready(state, side, at):
        return
    hub = data['hubs'][side]['planet']
    for ship in sorted(data['ships'].values(), key=lambda s:s['id']):
        if ship.get('kind') != 'dedicated' or ship['side'] != side or ship.get('health', 0) <= 0:
            continue
        if any(data['voyages'][v]['ship'] == ship['id'] for v in wave['voyages']):
            continue
        pid = ship.get('target')
        if not pid or not _facility(state, pid, side, at):
            continue
        route = find_route(state, hub, pid, side, at)
        if not route:
            continue
        amount = min(20, available_capacity(stock(state, pid)))
        if amount > 0 and _schedule_voyage(state, wave, ship, pid, route, amount, at):
            wave['dedicatedRecipients'].append(pid)


def transfer_to_hub(state, ship_id, amount=0, at=None, ident=None):
    """One physical one-way movement under an already paid hub relocation."""
    at = clock(at)
    amount = _number(amount, 'перемещаемый груз')
    data = ensure(state)
    ship = data['ships'].get(ship_id)
    check(ship is not None and ship.get('health', 0) > 0, 'Нужен существующий уцелевший борт.')
    side = ship['side']
    hub = data['hubs'][side]
    purchase = _order(state, hub.get('purchase'))
    check(purchase and purchase.get('status') == 'completed' and purchase.get('jobSpec', {}).get('kind') == 'supply_relocate',
          'Перемещение остатков требует реально оплаченного и введённого переноса штаба.')
    ident = ident or 'rebase:'+purchase['id']+':'+ship_id+':'+at.isoformat()
    old = data['voyages'].get(ident)
    if old:
        check(old.get('purpose') == 'hub_relocation' and old['ship'] == ship_id and old['amount'] == amount,
              'ID рейса уже обозначает другое перемещение.')
        return old
    check(ship.get('status') == 'ready' and not ship.get('voyage') and ship.get('cargo', 0) == 0,
          'Борт должен завершить фактический рейс перед переносом.')
    origin, target = ship.get('location'), hub['planet']
    check(origin != target and _facility(state, origin, side, at) and _hub_ready(state, side, at),
          'Нужны разные собственные работающие порты старого и нового места.')
    route = find_route(state, origin, target, side, at)
    check(route is not None and len(route) > 1, 'Нет законного реального маршрута переноса.')
    source = next((d for d in data['depots'].values() if d['side'] == side and d['planet'] == origin), None)
    target_depot = data['depots'][hub['depot']]
    check(amount <= ship['capacity'] and amount <= (source['free'] if source else 0), 'Нет заявленного реального груза в старом складе или трюме.')
    check(amount <= available_capacity(target_depot), 'В новом складе нет места с учётом всех уже назначенных грузов.')
    for v in data['voyages'].values():
        if v['ship'] == ship_id and v.get('status') == 'scheduled':
            _cancel_voyage(state, v, at, 'Борт занят фактическим переносом после оплаченной смены хаба.')
    eta = at+timedelta(hours=4+EDGE_HOURS*(len(route)-1))
    v = dict(id=ident, ship=ship_id, side=side, wave=None, source=origin, target=target, route=route,
        sourceDepot=source['id'] if source else None, targetDepot=hub['depot'], purchase=purchase['id'],
        amount=amount, loaded=0, delivered=0, returned=0, loadAt=at.isoformat(),
        departAt=(at+timedelta(hours=2)).isoformat(), arrivalAt=(eta-timedelta(hours=2)).isoformat(),
        expectedAt=eta.isoformat(), returnAt=eta.isoformat(), nextAt=at.isoformat(),
        status='scheduled', phase='scheduled', position=0, purpose='hub_relocation', kind=ship['kind'])
    data['voyages'][ident] = v
    target_depot['incoming'][ident] = amount
    return v


def _advance_transfer(state, voyage, ship, at):
    data, side = ensure(state), ship['side']
    route_legal = _route_access(state, voyage['route'], side, at) and _route_edges_open(state, voyage['route'], side, at)
    if voyage['phase'] == 'scheduled':
        depot = data['depots'].get(voyage['sourceDepot'])
        if ship.get('status') != 'ready' or ship.get('voyage') or ship.get('cargo', 0) or ship.get('location') != voyage['source']:
            _cancel_voyage(state, voyage, at, 'Борт уже занят в реальном месте.')
            return
        if not route_legal or not _facility(state, voyage['source'], side, at) or not _facility(state, voyage['target'], side, at):
            _cancel_voyage(state, voyage, at, 'Маршрут оплаченного переноса фактически недоступен.')
            return
        if voyage['amount'] > (depot['free'] if depot else 0):
            _cancel_voyage(state, voyage, at, 'В старом складе больше нет указанного физического остатка.')
            return
        if depot:
            depot['free'] -= voyage['amount']
        ship.update(cargo=voyage['amount'], cargoOwner=side, voyage=voyage['id'], status='loading', inTransit=False)
        voyage.update(loaded=voyage['amount'], phase='loading', status='loading', actualLoadAt=at.isoformat(),
                      nextAt=(at+timedelta(hours=2)).isoformat())
    else:
        depot = data['depots'][voyage['targetDepot']]
        if not route_legal or not _facility(state, voyage['target'], side, at):
            _wait(voyage, ship, 'unloading', at, 'Законность разгрузки переноса утрачена; груз сохраняется на борту.')
            return
        accepted = min(ship['cargo'], available_capacity(depot, voyage['id']))
        depot['free'] += accepted
        ship['cargo'] -= accepted
        voyage['delivered'] += accepted
        depot['incoming'][voyage['id']] = ship['cargo']
        if ship['cargo'] > 0:
            _wait(voyage, ship, 'unloading', at, 'Новый склад заполнен; остаток продолжает занимать трюм.')
        else:
            voyage['unloadedAt'] = at.isoformat()
            _finish_voyage(state, voyage, ship, at)
