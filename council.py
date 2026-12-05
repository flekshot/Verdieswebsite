"""Daily Republic councils, optional CIS consultations, force orders and disclosed intelligence."""
from copy import deepcopy
from datetime import timedelta
from secrets import token_hex

from orders import clock, instant, stamp
import cadence
import formations
import integrity
import access

UNITS = {
    'rep_army4': ('4-я секториальная армия', 'republic', 'army'),
    'rep_battalion_a': ('Батальон А · 4-я армия', 'republic', 'army'),
    'rep_battalion_b': ('Батальон Б · 4-я армия', 'republic', 'army'),
    'rep_army5': ('5-я секториальная армия', 'republic', 'army'),
    'rep_fleet5': ('5-й флот', 'republic', 'fleet'),
    'cis_army1': ('Армия дроидов №1', 'cis', 'army'),
    'cis_army2': ('Армия дроидов №2', 'cis', 'army'),
    'cis_fleet1': ('Флот КНС №1', 'cis', 'fleet'),
    'cis_fleet2': ('Флот КНС №2', 'cis', 'fleet'),
}
GM = {'gm','owner','admin','lead'}
ACTIONS = {'hold','move','prepare','attack','support','supply','recover'}
SCOPES = {'public','republic','cis','staff'}
REPORT_KINDS = {'summary','intercept','decode','logistics','threat','industry','update'}
CERTAINTY = {'confirmed','probable','unverified'}
REPORT_STATUS = {'current','outdated','refuted'}
RECON_FOCUS = {'control':'Принадлежность системы','defense':'Оценка защищённости'}
ATTACK_COSTS = {'republic': {'army': 5, 'fleet': 7}, 'cis': {'army': 3, 'fleet': 4}}
COMMAND_ACTIONS = {'council_order', 'council_clear_order', 'council_recall'}
PROPOSAL_UNIT = 'rep_army4'
HOLD_TASK = 'Удерживать позицию'
STARTING_BASES = {'cis':'geonosis','republic':'orto-plutonia'}
UNSUPPLIED_ORDERS = {'hold','recover','supply'}
ARRIVAL_UNAVAILABLE = 'Соединение потеряло возможность завершить переброску.'
ARRIVAL_DISCREET = 'Маршрут или допуск к прибытию больше не подтверждён.'
AUTHORITY_REVIEW = 'LEAD-030: прежнее ручное назначение автономной семье требует проверки системы/A.'


def check(value, message):
    if not value:
        raise ValueError(message)


def string(value, label, maximum=800, optional=False):
    check(isinstance(value,str) and len(value.strip()) <= maximum and (optional or value.strip()),
          f'{label}: укажите текст до {maximum} символов.')
    return value.strip()


def key():
    return token_hex(8)


def initial():
    return {'councilAnchor': None, 'cisAnchor': None, 'polls': [], 'reports': [], 'actions': [], 'log': [],
            'standingOrders': {}, 'autonomousHistory': [], 'proposals': [],
            'units': {uid: {'id':uid,'name':name,'side':side,'kind':kind,'planet':None,'objective':None,
                            'task':'','at':None,'available':False,'supplied':False,'status':'unplaced',
                            'action':None, 'lastSlot':None}
                      for uid,(name,side,kind) in UNITS.items()}}


def ensure(state):
    c = state.setdefault('council', initial())
    c.setdefault('councilAnchor',None)
    c.setdefault('cisAnchor',None)
    for field in ('polls','reports','actions','log','autonomousHistory','proposals'):
        c.setdefault(field, [])
    c.setdefault('standingOrders', {})
    formations.ensure(state)
    review_legacy_authority(state, c)
    return c


def review_legacy_authority(state, c=None):
    """Keep old outcomes and money intact; suspend only unreviewed manual intent."""
    c = c if c is not None else state.get('council', {})
    for poll in c.get('polls', []):
        uid = poll.get('unit')
        if not uid:
            uid = next((u['id'] for u in c.get('units', {}).values() if u.get('assignment') == poll.get('id')), None)
        if access.is_autonomous_unit(state, uid):
            poll.setdefault('retired', True)
            assigned=any(u.get('assignment')==poll.get('id') and u.get('status')=='assigned' for u in c.get('units',{}).values())
            if not poll.get('decision') or assigned:
                poll.setdefault('needsAuthorityReview', True)
                poll.setdefault('authorityReviewReason', AUTHORITY_REVIEW)
    for order in c.get('standingOrders', {}).values():
        if order.get('status') == 'active' and access.is_autonomous_unit(state, order.get('unit')) and order.get('authority') != 'service':
            order.setdefault('needsAuthorityReview', True)
            order.setdefault('authorityReviewReason', AUTHORITY_REVIEW)
    for action in c.get('actions', []):
        if action.get('status') in {'pending', 'assigned', 'confirmed'} and not action.get('autonomous') and access.is_autonomous_unit(state, action.get('unit')):
            action.setdefault('needsAuthorityReview', True)
            action.setdefault('authorityReviewReason', AUTHORITY_REVIEW)


def cycle_slot(state, c, when, side):
    hours = 24 if side == 'republic' else 12
    if cadence.active(state):
        return cadence.slot(state, when, hours)
    return slot_info(c['councilAnchor'] if side == 'republic' else c['cisAnchor'], when, hours)


def granted(rights):
    if isinstance(rights,dict):
        return {side for side in ('cis','republic') if rights.get(side) is True}
    return set(rights or ()) & {'cis','republic'}


def slot_info(anchor, when, hours):
    if not anchor:
        return {'index':None,'start':None,'end':None}
    t=instant(anchor)
    step=timedelta(hours=hours)
    if when<t:
        return {'index':None,'start':None,'end':stamp(t)}
    i=(when-t)//step
    return {'index':i,'start':stamp(t+i*step),'end':stamp(t+(i+1)*step)}


def record(c, when, scope, planet, text, category, ref=None):
    c['log'].append({'id':key(),'at':stamp(when),'scope':scope,'planet':planet,'text':text,'kind':category,'ref':ref})


def _starting_readiness(state, c, unit, at, *, initialize=False):
    # Apply only starting facts, never infer the state of a moved or purchased unit.
    uid, side = unit.get('id'), unit.get('side')
    base = STARTING_BASES.get(side)
    if (state.get('ended') or state.get('archived') or uid not in UNITS or not base
            or unit.get('readinessOverride') or unit.get('status') not in ('ready','unplaced')
            or any(unit.get(k) for k in ('inBattle','militaryTask','engineeringLock','retreatLocked','activeAction','origin','objective'))):
        return
    if integrity.describe(state,uid,at).get('retreatLocked'):
        return
    facts = [row for row in c.get('log',[]) if row.get('ref') == uid]
    if any(row.get('kind') == 'force' for row in facts):
        return  # Keep older manually confirmed flags, even without the new marker.
    pristine = (initialize and unit.get('status') == 'unplaced' and not unit.get('planet')
        and not unit.get('at') and not unit.get('available') and not unit.get('supplied')
        and not unit.get('task') and not unit.get('action') and uid not in c['standingOrders']
        and not any(row.get('unit') == uid and (row.get('status') != 'waiting' or row.get('planet'))
                    for row in c.get('actions',[])))
    placed = unit.get('status') == 'ready' and unit.get('planet') == base and unit.get('at')
    continued = placed and unit.get('startingReadinessAt') == unit.get('at')
    migrated = (placed and not unit.get('available') and not unit.get('supplied')
        and any(row.get('kind') == 'start-position' and row.get('at') == unit['at']
                and row.get('scope') == side and row.get('planet') == base for row in facts))
    if not (pristine or migrated or continued):
        return
    planet = next((p for p in state['planets'] if p['id'] == base),None)
    if continued:
        # Keep a confirmed actual location; only update derived facts while it
        # is still that starting disposition, never after movement or combat.
        if not planet or planet.get('owner') != side or planet.get('garrison') is not True:
            unit.update(available=False,supplied=False)
            return
    elif (not planet or planet.get('owner') != side or planet.get('originalOwner') != side
          or planet.get('garrison') is not True):
        return
    if not continued and formations.recipient_info(state,uid).get('currentPower') == 0:
        return
    import logistics
    supplied = planet.get('supplied') is True and not logistics._blocked(state,base,side,at)
    if continued:
        unit['supplied'] = supplied
    else:
        verified_at = unit.get('at') or stamp(at)
        unit.update(planet=base,status='ready',at=verified_at,available=True,
                    supplied=supplied,startingReadinessAt=verified_at)


def prepare_starting_forces(state, at, *, initialize=False):
    roster = ensure(state)
    for unit in roster["units"].values():
        _starting_readiness(state, roster, unit, at, initialize=initialize)
    return roster


def get(rows, uid, label):
    found=next((r for r in rows if r['id']==uid),None)
    check(found is not None, label+' не найдено.')
    return found


def world(state, pid):
    return get(state['planets'],pid,'Местоположение')


def route_open(state, origin, target):
    if origin==target:
        return True
    return any(origin in edge and target in edge and edge not in state['blockedEdges']
               for edge in state['edges'])


def _poll_unit_checks(unit):
    reasons=[]
    status=unit['status']
    if not unit['planet'] or status=='unplaced':
        reasons.append('фактическая позиция не подтверждена')
    if status=='transit':
        reasons.append('соединение в пути')
    if status in ('battle','combat') or unit.get('inBattle'):
        reasons.append('соединение в бою')
    if status in ('split','closed','destroyed','repair'):
        reasons.append({'split':'соединение разделено','closed':'соединение объединено',
                        'destroyed':'соединение утрачено','repair':'соединение на ремонте'}[status])
    if unit.get('engineeringLock'):
        reasons.append('выполняются инженерные работы')
    if unit.get('militaryTask'):
        reasons.append('выполняется военная задача')
    if not unit['available']:
        reasons.append('соединение отмечено как недоступное')
    return reasons


def _poll_choice_checks(state, unit, choice):
    origin,target=unit['planet'],choice['planet']
    if choice['action']=='hold':
        return ['удерживать можно только свою фактическую позицию'] if origin and origin!=target else []
    reasons=[]
    if not unit['supplied']:
        reasons.append('снабжение соединения не подтверждено')
    if not origin:
        return reasons
    if origin!=target:
        src=next((p for p in state['planets'] if p['id']==origin),None)
        dst=next((p for p in state['planets'] if p['id']==target),None)
        if not src or not dst:
            return reasons+['исходная или целевая система отсутствует']
        if src.get('blocked'):
            reasons.append('исходная система под блокадой')
        if dst.get('blocked') and not (unit['kind']=='fleet' and choice['action'] in ('attack','prepare')):
            reasons.append('целевая система под блокадой')
    if not route_open(state,origin,target):
        reasons.append('нет открытого прямого маршрута между системами')
    if unit['kind']=='army' and origin!=target:
        if choice['action']=='attack' and unit['side']=='cis':
            reasons.append('атака армии КНС из другой системы недоступна')
        elif not _confirmed_route(state,unit,target):
            reasons.append('не подтверждён транспорт наземного соединения')
    return reasons


def eligible(state, unit, choice, when=None):
    """Every ballot path uses the same physical facts without writing them."""
    when = when or clock()
    c = state.get('council', {})
    if unit.get('id') == 'rep_army4' and cadence.active(state):
        return any(eligible(state, child, choice, when) for ident, child in c.get('units',{}).items() if ident in formations.BATTALIONS)
    if 'standingOrders' in c:
        unit = dict(unit)
        _starting_readiness(state,c,unit,when)
    return not _poll_unit_checks(unit) and not _poll_choice_checks(state,unit,choice)


def option(state, raw):
    check(isinstance(raw,dict),'Проверьте вариант.')
    pid=world(state,raw.get('planet'))['id']
    action=raw.get('action')
    check(isinstance(action,str) and action in ACTIONS,'Выберите характер задачи.')
    return {'id':key(),'planet':pid,'action':action,
            'task':string(raw.get('task'),'Задача',220)}


def recurring(state,c,when):
    day=cycle_slot(state,c,when,'republic')
    if day['index'] is None:
        return []
    result=[]
    for uid, u in c['units'].items():
        if u.get('side') != 'republic' or access.is_autonomous_unit(state, uid):
            continue
        latest=next((p for p in reversed(c['polls']) if p['unit']==uid),None)
        if not latest or latest['slot']==day['index'] or not latest.get('repeat'):
            continue
        options=[deepcopy(x) for x in latest['options'] if eligible(state,u,x,when)]
        if options:
            result.append({'id':f"daily-{uid}-{day['index']}",'unit':uid,'side':'republic','slot':day['index'],
                           'start':day['start'],'end':day['end'],'options':options,'ballots':{},
                           'closedAt':day['start'] if len(options)==1 else None,'decision':None,'repeat':True})
    return result


def submit_proposal(c, action, when, actor):
    """Keep proposals separate from ballots, standing orders and cycle execution."""
    unit=c['units'].get(PROPOSAL_UNIT)
    check(action.get('unit')==PROPOSAL_UNIT and unit and unit.get('side')=='republic',
          'Предложение можно подать только для 4-й секториальной армии Республики.')
    text=string(action.get('text'),'Предложение',2000)
    if 'title' in action:
        title=string(action['title'],'Тема',160)
    else:
        first_line=next(line.strip() for line in text.splitlines() if line.strip())
        title=first_line if len(first_line)<=160 else first_line[:159].rstrip()+'…'
    c['proposals'].append({'id':key(),'unit':PROPOSAL_UNIT,'side':'republic',
                           'title':title,'text':text,
                           'author':actor,'at':stamp(when),'status':'pending'})


def publish_poll(state,c,a,when):
    uid=a.get('unit')
    check(isinstance(uid,str) and uid in c['units'],'Выберите соединение.')
    unit=c['units'][uid]; side=unit['side']
    check(not access.is_autonomous_unit(state, uid), 'Военные бюллетени для автономной семьи 4-й и 5-го флота отменены LEAD-030.')
    raw=a.get('options')
    check(isinstance(raw,list) and 1<=len(raw)<=8,'Нужны 1–8 достижимых направлений.')
    options=[option(state,x) for x in raw]
    check(len({(x['planet'],x['task'].casefold()) for x in options})==len(options),'Варианты совпадают.')
    if side=='cis':
        factual=dict(unit)
        _starting_readiness(state,c,factual,when)
        for number, choice in enumerate(options,1):
            reasons=_poll_unit_checks(factual)+_poll_choice_checks(state,factual,choice)
            check(not reasons, f"{unit['name']}. Вариант {number} ({world(state,choice['planet'])['name']}): "
                  + '; '.join(reasons) + '.')
    else:
        check(all(eligible(state,unit,x,when) for x in options),'Проверьте доступность соединения, маршрут, снабжение и транспорт.')
    if side=='republic':
        day=cycle_slot(state,c,when,'republic')
        check(day['index'] is not None,'Сначала задайте время первой суточной сессии и дождитесь её начала.')
        check(not any(p['unit']==uid and p['slot']==day['index'] for p in c['polls']),'Вопрос этого соединения уже создан в текущей суточной сессии.')
        close=day['end']
        slot=day['index']
    else:
        check(not any(p['unit']==uid and not p.get('closedAt') and instant(p['end'])>when for p in c['polls']),'Консультация по соединению уже открыта.')
        close=stamp(instant(a.get('end')))
        check(instant(close)>when,'Время закрытия должно быть в будущем.')
        slot=None
    p={'id':key(),'unit':uid,'side':side,'slot':slot,'start':stamp(when),'end':close,'options':options,'ballots':{},
       'closedAt':stamp(when) if len(options)==1 else None,'decision':None}
    p['repeat']=side=='republic' and a.get('repeat') is True
    c['polls'].append(p)
    record(c,when,side,None,'Опубликованы направления: '+unit['name'],'poll',p['id'])


def _may_vote(side, actor, principal):
    return bool(isinstance(actor,str) and actor.startswith('discord:') and principal['side']==side
                and (principal['republicCommander'] or principal['cisCommander']))


def poll_command(state,c,a,when,actor,rights):
    kind=a['type']
    virtual=next((p for p in recurring(state,c,when) if p['id']==a.get('poll')),None)
    if virtual:
        c['polls'].append(virtual)
    p=get(c['polls'],a.get('poll'),'Голосование')
    closed=bool(p['closedAt']) or when>=instant(p['end'])
    unit=c['units'][p['unit']]
    if kind in {'council_vote', 'council_decide'}:
        check(not access.is_autonomous_unit(state, p['unit']) and not p.get('retired'),
              'Старый бюллетень не даёт права управлять автономной семьёй.')
    if kind=='council_vote':
        member=access.principal('player',actor,rights)
        check(_may_vote(p['side'],actor,member), 'Войдите через Discord с действующими правами командира этой стороны.')
        check(not closed,'Голосование уже закрыто.')
        opt=get(p['options'],a.get('option'),'Направление')
        check(eligible(state,unit,opt,when),'Направление утратило доступность.')
        p['ballots'][actor]=opt['id']
    elif kind=='council_close':
        check(not p['closedAt'],'Результат уже зафиксирован.')
        p['closedAt']=stamp(min(when,instant(p['end'])))
    elif kind=='council_defer':
        check(closed and not p['decision'],'Закройте голосование. Итог фиксируется один раз.')
        reason=string(a.get('reason'),'Основание переноса решения')
        p['closedAt']=p['closedAt'] or p['end']
        p['decision']={'option':None,'reason':reason,'at':stamp(when)}
        record(c,when,p['side'],None,unit['name']+' · назначение отложено: '+reason,'decision',p['id'])
    elif kind=='council_decide':
        check(closed and not p['decision'],'Закройте голосование. Решение фиксируется один раз.')
        op=get(p['options'],a.get('option'),'Направление')
        check(eligible(state,unit,op,when),'К моменту решения направление недоступно.')
        newer=any(other['unit']==p['unit'] and other['start']>p['start'] and (other.get('decision') or {}).get('option') for other in c['polls'])
        check(not newer,'Позднейшее назначение соединения уже утверждено. Запишите основание отмены этого направления.')
        reason=string(a.get('reason'),'Основание решения')
        aggregate=bool(unit.get('aggregate') and cadence.active(state))
        check(aggregate or unit['status']=='ready','Сначала завершите ранее назначенную задачу соединения.')
        p['closedAt']=p['closedAt'] or p['end']
        p['decision']={'option':op['id'],'reason':reason,'at':stamp(when)}
        # A CIS ballot is advisory until an authorized actual cycle action is entered.
        if unit['side']=='republic' and not aggregate:
            unit.update(status='assigned',objective=op['planet'],assignment=p['id'])
        record(c,when,p['side'],op['planet'],unit['name']+' · утверждено направление: '+op['task'],'decision',p['id'])
    else:
        raise ValueError('Неизвестное действие голосования.')


def force_command(state,c,a,when):
    uid=a.get('unit')
    check(isinstance(uid,str) and uid in c['units'],'Выберите соединение.')
    u=c['units'][uid];kind=a['type'];side=u['side']
    reason=string(a.get('reason'),'Основание')
    if kind == 'council_dispatch':
        check(not access.is_autonomous_unit(state, uid), 'Старое решение не возвращает ручную отправку автономной семьи.')
    if kind=='council_arrive':
        active_movement=next((x for x in c['actions'] if x.get('id')==u.get('activeAction')),None)
        check(not (active_movement or {}).get('mapTransfer'),
              'Прибытие переброски с карты подтверждает календарь после проверки маршрута.')
        active_retreat=any(r.get('unit')==uid and r.get('status') in ('ordered','blocked','loading','transit','interrupted')
                           for r in state.get('combat',{}).get('retreats',{}).values())
        check(u.get('action')!='retreat' and not active_retreat and not integrity.describe(state,uid,when).get('retreatLocked'),
              'Прибытие при отходе ведёт боевой модуль: требуется фактический транспорт, доступный маршрут и исполненный перелёт.')
    if cadence.active(state):
        check(kind not in ('council_dispatch','council_cycle'),
              'Общий календарь исполняет автономные действия. Задайте постоянный приказ; ручное действие не создаёт дополнительный цикл.')
        check(uid not in ('rep_army4','rep_army5') and u.get('status') not in ('split','closed'),
              'Родитель не действует дополнительным соединением. Назначьте задачи реальным батальонам или половинам.')
    if kind=='council_force':
        if u['status']=='unplaced':
            u['planet']=world(state,a.get('planet'))['id'];u['status']='ready'
        elif a.get('planet') is not None:
            check(a['planet']==u['planet'],'Для смены системы оформите переброску.')
        check(type(a.get('available')) is bool and type(a.get('supplied')) is bool,'Укажите доступность и снабжение.')
        if a['available'] and uid in state.get('formations',{}).get('units',{}):
            check(formations.recipient_info(state,uid)['currentPower'] != 0, 'Уничтоженное соединение не восстанавливается флагом готовности.')
        u.update(available=a['available'],supplied=a['supplied'],at=stamp(when),readinessOverride=True)
    elif kind=='council_recall':
        check(u['status']=='assigned','Можно отозвать назначение до отправки.')
        u.update(status='ready',objective=None,assignment=None,at=stamp(when))
    elif kind=='council_arrive':
        check(u['status']=='transit','Нет незавершённой переброски.')
        if cadence.active(state):
            check(u.get('readyAt') and when >= instant(u['readyAt']), 'Подтверждённое время фактического прибытия ещё не наступило.')
        check(u['available'] and u['supplied'] and route_open(state,u['origin'],u['objective']),'Прибытие требует доступного снабжаемого соединения и открытого маршрута.')
        check(not world(state,u['objective']).get('blocked') or u['kind']=='fleet' and u['action'] in ('attack','prepare'),
              'Блокада препятствует прибытию в систему.')
        u.update(planet=u['objective'],status='ready',objective=None,assignment=None,at=stamp(when))
        u.pop('transport',None)
        u.pop('departedAt',None)
    else:
        check(not u.get('engineeringLock') and not u.get('militaryTask'), 'Реальные силы заняты ремонтом или военной задачей.')
        if side=='republic':
            check(kind=='council_dispatch' and u['status']=='assigned','Сначала утвердите направление голосования.')
            p=get(c['polls'],u.get('assignment'),'Решение')
            op=get(p['options'],p['decision']['option'],'Направление')
            slot=p['slot']
        else:
            check(kind=='council_cycle' and u['status']=='ready','Соединение ещё не готово к этому циклу.')
            slot=cycle_slot(state,c,when,'cis')['index']
            check(slot is not None and a.get('slot')==slot and type(a.get('slot')) is int,'Обновите текущий 12-часовой цикл.')
            check(u['lastSlot']!=slot,'Соединение уже получило действие в этом цикле.')
            op={'planet':world(state,a.get('planet'))['id'],'action':a.get('action'),'task':string(a.get('task'),'Задача',220),
                'stage':a.get('stage'),'landingCorridor':a.get('landingCorridor')}
            check(isinstance(op['action'],str) and op['action'] in ACTIONS,'Укажите действие.')
        check(eligible(state,u,op,when),'Допуск изменился: проверьте положение, снабжение, транспорт и маршрут.')
        if op['action']=='attack' and u['kind']=='army' and op.get('stage')==1:
            import military
            military.require_landing(state,op['planet'],side,op.get('landingCorridor'),when)
        origin=u['planet'];target=op['planet'];action=op['action']
        transport=None
        if origin!=target and u['kind']=='army':
            route=_confirmed_route(state,u,target)
            check(route,'Для этой переброски пока нет доступного подтверждённого маршрута.')
            transport=route['transport']
            check(not any(v.get('status')=='transit' and v.get('transport') and v['transport'].casefold()==transport.casefold() for v in c['units'].values()),'Этот транспорт уже занят.')
        if origin!=target and (action=='move' or side=='republic' or u['kind']=='army'):
            u.update(status='transit',origin=origin,planet=None,objective=target,transport=transport,departedAt=stamp(when))
        else:
            u.update(status='ready',objective=target,assignment=None)
        u.update(action=action,task=op['task'],at=stamp(when),lastSlot=slot)
        rec={'id':key(),'unit':uid,'side':side,'origin':origin,'planet':target,'action':action,'task':op['task'],
             'slot':slot,'at':stamp(when),'status':'confirmed','available':u['available'],'supplied':u['supplied']}
        c['actions'].append(rec)
        record(c,when,side,target,u['name']+' · '+op['task']+' — '+reason,'force',rec['id'])
        return
    record(c,when,side,u['planet'] or u.get('objective'),u['name']+' · '+reason,'force',uid)


def intelligence(state,c,a,when,*,automatic=False):
    ref=a.get('report')
    old=get(c['reports'],ref,'Донесение') if ref else None
    scope=a.get('scope');certainty=a.get('certainty');status=a.get('status','current');kind=a.get('reportKind')
    check(all(isinstance(x,str) for x in (scope,certainty,status,kind)) and scope in SCOPES and (certainty in CERTAINTY or automatic and certainty in ('pending','partial')) and status in REPORT_STATUS and kind in REPORT_KINDS,'Проверьте параметры разведдонесения.')
    pid=world(state,a.get('planet'))['id'] if a.get('planet') else None
    unit=a.get('unit') or None
    check(unit is None or isinstance(unit,str) and unit in c['units'] and pid,'Для сведений о соединении выберите систему.')
    stage=a.get('stage')
    if stage is not None:
        check(pid and type(stage) is int and 0<=stage<len(world(state,pid)['stages']),'Выберите объект планеты.')
    observed=instant(a['observedAt']) if a.get('observedAt') else when
    check(observed<=when,'Событие не может быть из будущего.')
    released={'id':key(),'at':stamp(when),'observedAt':stamp(observed),'scope':scope,'certainty':certainty,
              'status':status,'type':kind,'planet':pid,'unit':unit,'stage':stage}
    for field,label,limit in [('source','Источник',200),('text','Установленные сведения',1000),('unknown','Что неизвестно',600),('impact','Значение',600)]:
        released[field]=string(a.get(field,''),label,limit,field in ('unknown','impact'))
    if old is None:
        old={'id':key(),'releases':[],'privateNote':''};c['reports'].append(old)
    if 'privateNote' in a:
        old['privateNote']=string(a['privateNote'],'Заметка ведущего',1500,True)
    old['releases'].append(released)
    record(c,when,scope,pid,released['text'],'intel',old['id'])


def recon_principal(role,actor,rights):
    p=access.principal(role,actor,rights)
    if isinstance(actor,str) and actor.startswith('discord:') and (p['republicCommander'] or p['cisCommander']):
        return p['side']
    return None


def reconnaissance(state,c,action,when,role,actor,rights):
    side=recon_principal(role,actor,rights)
    check(side,'Отправить разведку может командир своей стороны.')
    focus=action.get('focus')
    check(isinstance(focus,str) and (focus=='briefing' or focus in RECON_FOCUS),'Выберите тип разведсводки.')
    p=world(state,action.get('planet'));pid=p['id']
    import defense
    own=p.get('owner')==side
    observed=None
    if not own:
        rows=[row for row in state.get('defenseIntel',{}).get('observations',[])
              if row.get('planet')==pid and any(pub.get('scope') in ('public',side)
                 and access.stamp(pub.get('at')) and access.stamp(pub['at'])<=when
                 for pub in row.get('publications',[]))]
        candidates=[(access.stamp(row.get('observedAt') or row.get('at')),row) for row in rows]
        candidates=[pair for pair in candidates if pair[0] and pair[0]<=when
                    and not defense.observation_time(pair[1],when)['stale']]
        observed=max(candidates,key=lambda pair:pair[0]) if candidates else None
    focuses=('control','defense') if focus=='briefing' else (focus,)
    facts=[]
    missing=[]
    for field in focuses:
        label=RECON_FOCUS[field]
        if field=='control':
            owner=p.get('owner') if own else (observed[1].get('controlSnapshot') or {}).get('owner') if observed else None
            value={'republic':'Республика','cis':'КНС','neutral':'нейтральная система','contested':'оспаривается'}.get(owner)
        else:
            strength=defense.total(p) if own else observed[1].get('total') if observed else None
            value=str(strength) if type(strength) in (int,float) else None
        if value is not None:
            facts.append(f"{label}: {value}")
        else:
            missing.append(label.lower())
    unknown='Пока не подтверждены сведения по теме: '+', '.join(missing)+'.' if missing else ''
    intelligence(state,c,{'scope':side,'certainty':('partial' if missing else 'confirmed') if facts else 'pending',
        'reportKind':'summary','planet':pid,'observedAt':stamp(observed[0]) if observed and facts else None,
        'source':'Автоматическая разведсводка: '+('свои данные' if own else 'доступная разведка'),
        'text':'; '.join(facts)+'.' if facts else 'Для вашей стороны пока нет актуальных подтверждённых сведений.',
        'unknown':unknown},when,automatic=True)


def _confirmed_route(state,unit,target):
    from autonomy import _route as campaign_route
    return campaign_route(state,unit,target)


def _hours(value, label):
    check(type(value) in (int,float) and 0 < value <= 8760, label + ': требуется подтверждённая положительная длительность в часах.')
    return value


def _transit_node(state, planet, side, at):
    from engine import allowed_transit
    if side == 'cis':
        import logistics
        if logistics._blocked(state,planet['id'],side,at):
            return False
        if planet.get('owner') == 'neutral':
            return logistics._toydaria_cis_transit(state,planet['id'],side,at)
    return allowed_transit(planet,side)


def _route(state, unit, order, at=None):
    path = order.get('route')
    check(isinstance(path,list) and 2 <= len(path) <= 30 and path[0] == unit.get('planet') and path[-1] == order['planet'],
          'Укажите фактический маршрут от текущего положения до цели.')
    check(all(isinstance(pid,str) for pid in path) and len(path) == len(set(path)), 'Маршрут должен состоять из разных известных узлов.')
    from engine import allowed_transit
    at = at or clock()
    for index, pid in enumerate(path):
        p = world(state,pid)
        if index:
            previous=path[index-1]
            check(route_open(state,previous,pid) and [pid,previous] not in state['blockedEdges'],
                  'Маршрут перекрыт или содержит недоступное ребро.')
        if index not in (0,len(path)-1):
            check(_transit_node(state,p,unit['side'],at), 'Промежуточный узел не разрешает проход этой стороне или закрыт блокадой.')
    target=world(state,path[-1])
    if unit['side']=='cis':
        import logistics
        source=world(state,path[0])
        check(not logistics._blocked(state,source['id'],unit['side'],at), 'Отправление блокировано.')
        if order.get('action')=='move':
            check(not logistics._blocked(state,target['id'],unit['side'],at), 'Блокада не позволяет прибыть на назначенную систему.')
            if target.get('owner')=='neutral':
                check(allowed_transit(target,unit['side']), 'Проход через нейтральную орбиту не даёт разрешения на прибытие.')
        if order.get('mapTransfer'):
            check(source.get('owner')==unit['side'] and target.get('owner')==unit['side']
                  and allowed_transit(source,unit['side']) and allowed_transit(target,unit['side']),
                  'Нужны свои контролируемые системы отправления и прибытия.')
            row=state.get('commerce',{}).get('routes',{}).get(order.get('mapRoute'),{})
            check(row.get('available') is True and row.get('side')==unit['side'] and row.get('source')==source['id']
                  and row.get('destination')==target['id'] and row.get('path')==path and row.get('transport')==order.get('transport')
                  and row.get('durationHours')==order.get('travelHours'), 'Подтверждённый маршрут изменился или больше не доступен.')
    check(not target.get('blocked') or unit['kind']=='fleet', 'Блокада не позволяет доставить наземные силы.')
    if unit['kind']=='army':
        check(order.get('transport'), 'Для межпланетной переброски нужен реально подтверждённый транспорт.')
        check(allowed_transit(target,unit['side']), 'Наземная часть может прибыть только на доступный ей плацдарм или собственную территорию.')
    _hours(order.get('travelHours'),'Время маршрута')


def _map_route_choices(state, unit, at):
    import logistics
    from engine import allowed_transit
    origin = unit.get('planet')
    side = unit.get('side')
    if (side != 'cis' or unit.get('kind') not in ('army','fleet') or not origin
            or unit.get('status') != 'ready' or not unit.get('available') or not unit.get('supplied')
            or any(unit.get(k) for k in ('aggregate','inBattle','militaryTask','engineeringLock'))
            or integrity.describe(state,unit['id'],at).get('retreatLocked')):
        return []
    planets = {p['id']:p for p in state['planets']}
    if (origin not in planets or planets[origin].get('owner')!=side
            or not allowed_transit(planets[origin],side) or logistics._blocked(state,origin,side,at)):
        return []
    choices = {}
    busy = {(u.get('transport') or '').casefold() for u in state.get('council',{}).get('units',{}).values()
            if u.get('status')=='transit'}
    for rid,row in sorted(state.get('commerce',{}).get('routes',{}).items()):
        pid = row.get('destination')
        if (row.get('side')!=side or row.get('source')!=origin or row.get('available') is not True
                or pid==origin or pid in choices or pid not in planets
                or planets[pid].get('owner')!=side or not allowed_transit(planets[pid],side)
                or not isinstance(row.get('transport'),str) or not row['transport'].strip()
                or row['transport'].casefold() in busy):
            continue
        order = {'planet':pid,'action':'move','mapTransfer':True,'mapRoute':rid,
                 'route':deepcopy(row.get('path')),'travelHours':row.get('durationHours'),'transport':row.get('transport')}
        try:
            _route(state,unit,order,at)
        except ValueError:
            continue
        route = order['route']
        choices[pid] = {'planet':pid,'name':planets[pid]['name'],'route':route,
                        'names':[planets[p]['name'] for p in route],'order':order}
    return sorted(choices.values(),key=lambda row:row['name'])


def _map_transfer(state, c, action, when, role, actor, rights):
    check(role in GM and actor, 'Переброска с карты доступна только вошедшему ведущему.')
    check(cadence.active(state),'Сначала подтвердите T0 кампании; переброску исполняет ближайший цикл КНС.')
    uid = action.get('unit')
    check(isinstance(uid,str) and uid in c['units'],'Выберите существующее соединение КНС.')
    unit = c['units'][uid]
    _starting_readiness(state,c,unit,when)
    choice = next((option for option in _map_route_choices(state,unit,when)
                   if option['planet']==action.get('planet')),None)
    check(choice,'Нет доступной подтверждённой переброски. Проверьте готовность соединения, снабжение и открытый маршрут.')
    standing_command(state,c,dict(type='council_order',unit=uid,planet=choice['planet'],action='move',
                     task='Переброска в систему '+choice['name'],reason='Назначено ведущим с карты.'),
                     when,role,actor,rights,confirmed_route=choice['order'])


def _attack_ready(state, unit, order, at=None):
    p = world(state,order['planet'])
    stage = order.get('stage')
    check(type(stage) is int and 0 <= stage < len(p['stages']), 'Для наступления выберите конкретный объект.')
    check(unit.get('planet') == p['id'] and unit.get('status') not in ('transit','split','closed','destroyed'),
          'Атакующее соединение должно фактически находиться у цели.')
    check(p['stages'][stage]['owner'] != unit['side'], 'Этот объект уже контролирует своя сторона.')
    check(('fleet' if stage == 0 else 'army') == unit['kind'], 'Тип сил не соответствует орбитальному или наземному рубежу.')
    if stage == 1:
        import military
        military.require_landing(state,p['id'],unit['side'],order.get('landingCorridor'),at)
    if unit['side'] == 'republic' and unit['kind'] == 'army' and not unit.get('purchasedGroup'):
        check(stage >= 2 and p.get('handedOver') and all(x['owner']=='republic' for x in p['stages'][:stage]),
              '4-я армия развивает уже открытый и переданный плацдарм; новое вторжение открывает плановый вылет 5-й.')
    elif stage:
        check(p['owner'] == unit['side'] or all(x['owner']==unit['side'] for x in p['stages'][:stage]), 'Сначала обеспечьте доступ к предшествующим рубежам.')
    _hours(order.get('reactionHours'),'Срок реакции')


def _move_task(state, target, task):
    if (task is None or isinstance(task, str) and task.strip() in ('', HOLD_TASK)) and target:
        planet = next((p for p in state['planets'] if p['id'] == target), None)
        if planet:
            return 'Переброска в систему ' + planet['name']
    return task


def _project_order(state, row):
    view = deepcopy(row)
    if view and view.get('action') == 'move':
        view['task'] = _move_task(state, view.get('planet'), view.get('task'))
    return view


def standing_command(state, c, action, when, role='admin', actor=None, rights=None, *, confirmed_route=None):
    uid = action.get('unit')
    check(isinstance(uid,str) and uid in c['units'], 'Соединение не найдено.')
    unit = c['units'][uid]
    check(access.can_command_unit(state, uid, role, actor, rights), 'Нет права вручную назначать приказ этому соединению.')
    check(not unit.get('engineeringLock') and not unit.get('militaryTask'), 'Реальные силы заняты ремонтом или военной задачей.')
    check(not integrity.describe(state,uid,when).get('retreatLocked'),
          'Сначала исполните сохраняющийся приказ отхода и восстановите боеспособность.')
    check(uid not in ('rep_army4','rep_army5') and unit.get('status') not in ('split','closed'),
          'Приказ задаётся реальной действующей части, а не дополнительному родителю.')
    reason = string(action.get('reason') or '', 'Основание', optional=True)
    if action['type']=='council_clear_order':
        old = c['standingOrders'].get(uid)
        check(old is not None, 'Действующий приказ не найден.')
        old.update(status='cancelled',closedAt=stamp(when),reason=reason)
        record(c,when,unit['side'],unit.get('planet'),'Отменён следующий самостоятельный приказ'+(': '+reason if reason else ''),'standing',old['id'])
        return
    _starting_readiness(state,c,unit,when)
    check(unit.get('status') not in ('transit','destroyed','battle','combat','repair') and not unit.get('inBattle'),
          'Соединение занято, в пути или небоеспособно. Новый приказ сейчас недоступен.')
    check(unit.get('planet'),'Положение соединения пока неизвестно. Ведущий может указать подтверждённую позицию.')
    check(unit.get('available'),'Соединение сейчас недоступно. Проверьте его готовность.')
    target = world(state,action.get('planet'))['id']
    kind = action.get('action')
    check(isinstance(kind,str) and kind in ACTIONS,'Выберите допустимую самостоятельную задачу.')
    if kind not in UNSUPPLIED_ORDERS:
        check(unit.get('supplied'),'Для нового наступления или переброски требуется доступное снабжение.')
    stage=action.get('stage') if kind=='attack' else None
    facts=state.get('autonomy',{}).get('facts',{}).get(uid,{})
    task = _move_task(state, target, action.get('task')) if kind == 'move' else action.get('task')
    order = {'id':key(),'unit':uid,'side':unit['side'],'planet':target,'action':kind,
             'task':string(task,'Действующая задача',500),'reason':reason,'status':'active',
             'at':stamp(when),'stage':stage,'route':None,'transport':None,'travelHours':None,
             'reactionHours':facts.get('reactionHours',unit.get('reactionHours')) if kind=='attack' else None,
             'landingCorridor':(string(action.get('landingCorridor') or '', 'Коридор высадки',200,True) or facts.get('landingCorridor')) if stage==1 else None,
             'author':actor,'authority':'service' if role in access.ADMIN_ROLES else access.principal(role,actor,rights)['gameRole'],
             'authorityVersion':'LEAD-030'}
    if target != unit['planet']:
        check(kind in ('move','prepare','support','supply','recover'), 'Перед атакой нужно реально прибыть к цели.')
        route=confirmed_route or _confirmed_route(state,unit,target)
        check(route,'Для этой переброски пока нет доступного подтверждённого маршрута.')
        order.update(route)
        _route(state,unit,order,when)
    if kind=='attack':
        check(order['reactionHours'],'Срок реакции этого соединения ещё не настроен в кампании.')
        _attack_ready(state,unit,order,when)
        unit['reactionHours']=order['reactionHours']
    old=c['standingOrders'].get(uid)
    if old:
        c['autonomousHistory'].append({'kind':'order_replaced','at':stamp(when),'order':deepcopy(old)})
    c['standingOrders'][uid]=order
    record(c,when,unit['side'],target,'Подтверждён постоянный приказ: '+unit['name']+' · '+order['task'],'standing',order['id'])


def _fallback(state,c,unit,at=None):
    if unit.get("commandMode")=="PURCHASED_AUTONOMOUS_GROUP":
        import autonomy
        return autonomy.choose(state,unit,at or clock())
    pid=unit.get('planet')
    if not pid:
        return None
    # Only a disclosed threat or actual contact is used to choose a reaction.
    threats=[t for t in state.get('frontline',{}).get('threats',[]) if t['planet']==pid and t.get('status')!='resolved'
             and (unit['side'] in t.get('disclosed',{}) or 'public' in t.get('disclosed',{}))]
    if threats:
        return {'planet':pid,'action':'hold','task':'Отразить непосредственную подтверждённую угрозу своему объекту'}
    if not unit.get('supplied'):
        return {'planet':pid,'action':'supply','task':'Восстановить нарушенное снабжение по фактически доступным средствам'}
    p=world(state,pid)
    if unit['side']=='republic' and unit['kind']=='army' and p.get('handedOver'):
        stage=next((i for i,obj in enumerate(p['stages']) if obj['owner']!='republic'),None)
        if stage is not None and stage>=2 and unit.get('reactionHours'):
            return {'planet':pid,'stage':stage,'action':'attack','task':'Продолжить доступное наземное наступление',
                    'reactionHours':unit['reactionHours']}
    return {'planet':pid,'action':'hold','task':unit.get('task') or 'Удерживать фактическую позицию и сохранять готовность'}


def _autonomous_units(state,side):
    c=ensure(state)
    return [u for u in c['units'].values() if u['side']==side and u['id'] not in ('rep_army4','rep_army5')
            and not u.get('aggregate') and not u.get('sortieArmy') and u.get('status') not in ('split','closed')]


def autonomous(state, side, index, at):
    """One opportunity per actual unit and side window, never an automatic win."""
    c=ensure(state)
    check(side in ('republic','cis') and type(index) is int,'Некорректный самостоятельный цикл.')
    if not cadence.active(state) or state.get('ended'):
        return False
    at=instant(at) if isinstance(at,str) else at
    changed=False
    for unit in _autonomous_units(state,side):
        if unit.get('lastSlot') is not None and unit['lastSlot'] >= index:
            continue
        # Only recheck the derived facts of already recorded dispositions,
        # without commissioning or moving untouched units with the timer.
        if unit.get('startingReadinessAt'):
            _starting_readiness(state,c,unit,at)
        changed=True
        rec={'id':key(),'unit':unit['id'],'side':side,'origin':unit.get('planet'),'planet':unit.get('planet'),
             'action':'wait','task':'','slot':index,'at':stamp(at),'status':'waiting','available':unit.get('available'),
             'supplied':unit.get('supplied'),'autonomous':True,'cost':0}
        unit['lastSlot']=index
        if integrity.describe(state,unit['id'],at).get('retreatLocked'):
            rec.update(action='withdraw',task='Сохраняется приказ отхода; старое наступление не возобновляется',status='waiting')
        elif unit.get('engineeringLock') or unit.get('militaryTask'):
            rec.update(action='wait',task='Реальные силы заняты ремонтом или другой военной задачей',status='waiting')
        elif not unit.get('available') or unit.get('status') in ('unplaced','destroyed'):
            rec['task']='Нет подтверждённых готовых сил или начальной позиции; таймер их не создаёт.'
        elif unit.get('status')=='transit':
            rec.update(action='continue',task='Продолжение ранее оплаченной и подтверждённой переброски',continued=unit.get('activeAction'))
        elif unit.get('inBattle'):
            rec.update(action='continue',task='Продолжение уже начатого боя; ожидается его фактический исход',continued=unit.get('inBattle'))
        else:
            order=c['standingOrders'].get(unit['id'])
            if order and order.get('status') == 'active' and order.get('needsAuthorityReview'):
                rec.update(action='hold',task=AUTHORITY_REVIEW,status='waiting',needsAuthorityReview=True,order=order.get('id'))
                unit['blockReason']=AUTHORITY_REVIEW
                c['actions'].append(rec)
                c['autonomousHistory'].append({'kind':'authority_review','at':stamp(at),'side':side,'slot':index,
                                               'unit':unit['id'],'action':rec['id'],'status':rec['status']})
                continue
            if order and order.get('status')=='active' and order['action']=='attack':
                p=world(state,order['planet'])
                if type(order.get('stage')) is int and p['stages'][order['stage']]['owner']==side:
                    order.update(status='completed',closedAt=stamp(at))
            order=order if order and order.get('status')=='active' else _fallback(state,c,unit,at)
            if not order:
                rec['task']='Фактическое положение ещё не задано.'
            else:
                try:
                    check(unit.get('planet'),'Подтвердите местоположение соединения.')
                    action=order['action'];target=order['planet']
                    if action not in ('hold','supply','recover'):
                        check(unit.get('supplied'),'Снабжение не позволяет начать новую задачу.')
                    if target != unit['planet']:
                        _route(state,unit,order,at)
                        transport=order.get('transport')
                        check(not transport or not any(v.get('status')=='transit' and (v.get('transport') or '').casefold()==transport.casefold() for v in c['units'].values()),'Подтверждённый транспорт занят другой частью.')
                        movement_task = _move_task(state, target, order['task']) if action == 'move' else order['task']
                        rec.update(action='move',planet=target,task=movement_task,status='confirmed',route=deepcopy(order['route']),
                                   readyAt=stamp(at+timedelta(hours=order['travelHours'])),order=order.get('id'),
                                   movementAction=order['action'],mapTransfer=bool(order.get('mapTransfer')),mapRoute=order.get('mapRoute'))
                        unit.update(origin=unit['planet'],planet=None,objective=target,status='transit',route=deepcopy(order['route']),travelHours=order['travelHours'],
                                    departedAt=rec['at'],readyAt=rec['readyAt'],transport=transport,activeAction=rec['id'],action='move',task=movement_task)
                        unit.pop('systemReturnedAt',None)
                        unit['deploymentCount']=unit.get('deploymentCount',0)+1
                        if order.get('systemReturn'):rec['systemReturn']=True
                    elif action=='attack':
                        _attack_ready(state,unit,order,at)
                        import reserve as reserve_army
                        included=unit['kind']=='army' and reserve_army.first_operation_included(state,unit['id'],rec['id'])
                        cost=0 if included else ATTACK_COSTS[side][unit['kind']]
                        from commerce import available
                        check(available(state,side,at)>=cost,'Общий остаток казны с учётом резервов не позволяет начать новую операцию.')
                        from engine import movement
                        movement(state,side,-cost,'Начало самостоятельного наступления: '+unit['name'],rec['id'],private=True,at=at)
                        state['ledger'][-1]['scope']=side
                        if included:reserve_army.consume_first_operation(state,unit['id'],rec['id'],at)
                        rec.update(action='attack',planet=target,stage=order['stage'],task=order['task'],status='confirmed',cost=cost,
                                   deadline=stamp(at+timedelta(hours=order['reactionHours'])),needsResolution=False,order=order.get('id'),
                                   priceVersion='LEAD-034/v2.8',paidAt=stamp(at))
                        unit.update(inBattle=rec['id'],activeAction=rec['id'],action='attack',objective=target,task=order['task'])
                    else:
                        rec.update(action=action,planet=target,task=order['task'],status='confirmed',order=order.get('id'))
                        unit.update(action=action,task=order['task'],objective=target)
                    unit.pop('blockReason',None)
                except ValueError as exc:
                    rec['task']=str(exc)
                    unit['blockReason']=str(exc)
        c['actions'].append(rec)
        c['autonomousHistory'].append({'kind':'cycle','at':stamp(at),'side':side,'slot':index,'unit':unit['id'],'action':rec['id'],'status':rec['status']})
    return changed


def settle_time(state, at):
    c=ensure(state)
    changed=False
    for unit in c['units'].values():
        if unit.get('action')=='retreat':
            continue  # Combat owns loading, occupied capacity, interception and arrival.
        if unit.get('status')!='transit' or not unit.get('readyAt') or at<instant(unit['readyAt']):
            continue
        active=next((row for row in c['actions'] if row.get('id')==unit.get('activeAction')),None)
        if active and active.get('needsAuthorityReview'):
            if unit.get('arrivalBlocked') != AUTHORITY_REVIEW:
                unit['arrivalBlocked']=AUTHORITY_REVIEW;changed=True
            continue
        original=unit.get('origin')
        probe=deepcopy(unit);probe['planet']=original
        order={'planet':unit.get('objective'),'route':unit.get('route'),'travelHours':unit.get('travelHours'),'transport':unit.get('transport'),
               'action':(active or {}).get('movementAction'),'mapTransfer':(active or {}).get('mapTransfer'),
               'mapRoute':(active or {}).get('mapRoute')}
        try:
            _route(state,probe,order,at)
            check(unit.get('available'),ARRIVAL_UNAVAILABLE)
        except ValueError as exc:
            if unit.get('arrivalBlocked')!=str(exc):
                unit['arrivalBlocked']=str(exc);changed=True
            continue
        # An unchanged confirmed route finishes at its actual deadline even
        # when settlement is late. A previously blocked arrival is never
        # backdated through the blockage.
        arrived=at if unit.get('arrivalBlocked') else instant(unit['readyAt'])
        unit.update(planet=unit['objective'],objective=None,status='ready',at=stamp(arrived))
        unit.pop('arrivalBlocked',None)
        action=next((row for row in c['actions'] if row['id']==unit.get('activeAction')),None)
        if action:
            action.update(status='completed',arrivedAt=stamp(arrived))
            if action.get('systemReturn'):unit['systemReturnedAt']=stamp(arrived)
        standing=c['standingOrders'].get(unit['id'])
        if standing and standing.get('planet')==unit['planet'] and standing['action']=='move':
            standing.update(status='completed',closedAt=stamp(arrived))
        unit.pop('readyAt',None);unit.pop('departedAt',None);unit.pop('activeAction',None);unit.pop('transport',None)
        record(c,arrived,unit['side'],unit['planet'],'Подтверждённое прибытие: '+unit['name'],'arrival',action['id'] if action else unit['id'])
        changed=True
    for action in c['actions']:
        if action.get('autonomous') and action['action']=='attack' and action['status']=='confirmed' and not action.get('needsResolution') and at>=instant(action['deadline']):
            action['needsResolution']=True
            changed=True
    return changed


def next_deadline(state, at=None):
    c=state.get('council',{})
    dates=[instant(u['readyAt']) for u in c.get('units',{}).values() if u.get('status')=='transit' and u.get('action')!='retreat' and u.get('readyAt') and not u.get('arrivalBlocked')]
    dates += [instant(a['deadline']) for a in c.get('actions',[]) if a.get('autonomous') and a.get('action')=='attack' and a.get('status')=='confirmed' and not a.get('needsResolution')]
    return min(dates,default=None)


def _apply(state, action, role, actor, rights, now=None):
    kind=action['type'];when=now or clock()
    check(not state.get('ended'),'Кампания завершена.')
    service_role='admin' if role in GM else role
    rights=access.scoped_rights(service_role,actor,rights)
    if kind=='council_recon':
        reconnaissance(state,ensure(state),action,when,service_role,actor,rights)
        return
    if kind not in COMMAND_ACTIONS | {'council_vote','council_proposal'}:
        check(role in GM,'Действие доступно ведущему.')
    elif role not in GM:
        access.command_guard(state,action,role,actor,rights,when)
    c=ensure(state)
    if kind in ('council_order','council_clear_order','council_resolve'):
        if kind=='council_resolve':
            check(role in GM,'Фактические исходы подтверждает администратор.')
            from frontline import resolve_autonomous
            resolve_autonomous(state,action,when)
        else:
            standing_command(state,c,action,when,service_role,actor,rights)
        return
    if kind=='council_map_transfer':
        _map_transfer(state,c,action,when,service_role,actor,rights)
        return
    if kind=='council_clock':
        check(not cadence.active(state),'После настройки T0 все циклы используют общее начало кампании.')
        side=action.get('side')
        check(side in ('republic','cis'),'Выберите расписание.')
        field='councilAnchor' if side=='republic' else 'cisAnchor'
        val=stamp(instant(action.get('anchor')))
        if val!=c[field]:
            used=any(p['side']==side for p in c['polls']) if side=='republic' else any(a['side']==side for a in c['actions'])
            check(not used,'Начало расписания уже связано с записями.')
            c[field]=val
    elif kind=='council_proposal':
        check(access.can_submit_council_proposal(service_role,actor,rights),
              'Предложение для 4-й армии подаёт командир Республики или ведущий.')
        submit_proposal(c,action,when,actor)
    elif kind=='council_poll':
        publish_poll(state,c,action,when)
    elif kind in ('council_vote','council_close','council_decide','council_defer'):
        poll_command(state,c,action,when,actor,rights)
    elif kind in ('council_force','council_arrive','council_dispatch','council_cycle','council_recall'):
        force_command(state,c,action,when)
    elif kind=='council_intel':
        intelligence(state,c,action,when)
    else:
        raise ValueError('Неизвестная команда совета.')


def apply(state, action, role, actor, rights, now=None):
    draft=deepcopy(state)
    _apply(draft,action,role,actor,rights,now)
    state.clear()
    state.update(draft)


def _project_flight(state, unit, movement):
    """Report the current trip, independently of readiness edits or later cycle ticks."""
    if unit.get('action') == 'retreat':
        retreat = state.get('combat', {}).get('retreats', {}).get(unit.get('retreatOrder'), {})
        if retreat.get('unit') != unit['id'] or retreat.get('status') not in ('transit', 'interrupted'):
            return
        if retreat.get('departedAt'):
            unit['departedAt'] = retreat['departedAt']
        if retreat.get('arrivalAt'):
            unit['readyAt'] = retreat['arrivalAt']
        if retreat['status'] == 'interrupted':
            unit['arrivalBlocked'] = retreat.get('blockedReason') or ARRIVAL_DISCREET
        return
    if (movement and movement.get('action') == 'move' and movement.get('origin') == unit.get('origin')
            and movement.get('planet') == unit.get('objective') and movement.get('at')):
        unit['departedAt'] = movement['at']
        if not unit.get('readyAt') and movement.get('readyAt'):
            unit['readyAt'] = movement['readyAt']
        return
    if unit.get('departedAt'):
        return
    # Some older physical-unit records retained only their booked duration and ETA.
    hours = unit.get('travelHours')
    if unit.get('action') == 'move' and type(hours) in (int, float) and 0 < hours <= 8760 and unit.get('readyAt'):
        try:
            unit['departedAt'] = stamp(instant(unit['readyAt']) - timedelta(hours=hours))
        except (ValueError, OverflowError):
            pass


def project(state, role, actor=None, rights=None, now=None):
    state=deepcopy(state)
    when=now or clock();c=prepare_starting_forces(state,when)
    staff=role in GM
    service_role='admin' if staff else role
    rights=access.scoped_rights(service_role,actor,rights)
    principal=access.principal(service_role,actor,rights)
    allowed=granted(rights)
    members={principal['side']} if principal['member'] else set()
    audiences=SCOPES if staff else {'public',*members}
    result={'rights':sorted(allowed),'staff':staff,'daily':cycle_slot(state,c,when,'republic'),
            'cisCycle':cycle_slot(state,c,when,'cis') if staff or 'cis' in members else None,
            'units':{},'polls':[],'reports':[],'log':[deepcopy(x) for x in c['log'] if x['scope'] in audiences]}
    can_propose=access.can_submit_council_proposal(service_role,actor,rights)
    result['canSubmitProposal']=not state.get('ended') and can_propose
    result['canRecon']=not state.get('ended') and bool(recon_principal(service_role,actor,rights))
    if result['canSubmitProposal']:
        result['proposalUnit']=PROPOSAL_UNIT
    if can_propose:
        result['proposals']=[deepcopy(row) for row in c['proposals'] if row.get('side')=='republic']
    result['standingOrders']=[_project_order(state,row) for row in c['standingOrders'].values() if staff or row['side'] in members]
    cycle_actions={(row.get('side'), row.get('unit'), row['id']): row for row in c['actions'] if row.get('autonomous')}
    result['autonomousHistory']=[]
    for row in c['autonomousHistory']:
        side=row.get('side') or row.get('order',{}).get('side')
        if not (staff or side in members):
            continue
        entry=deepcopy(row)
        if row.get('kind') in ('cycle','authority_review'):
            execution=cycle_actions.get((side,row.get('unit'),row.get('action')))
            if execution:
                entry['cycleResult']={k:deepcopy(execution[k]) for k in ('action','status','task','planet') if k in execution}
        result['autonomousHistory'].append(entry)
    result['pendingBattles']=[deepcopy(row) for row in c['actions'] if row.get('autonomous') and row['action']=='attack' and row['status']=='confirmed' and (staff or row['side'] in members)]
    for report in c['reports']:
        releases=[deepcopy(r) for r in report['releases'] if r['scope'] in audiences]
        if releases:
            row={'id':report['id'],'releases':releases}
            if staff:
                row['privateNote']=report['privateNote']
            result['reports'].append(row)
    visible_sightings={}
    for report in result['reports']:
        r=report['releases'][-1]
        if r['unit']:
            prev=visible_sightings.get(r['unit'])
            if not prev or (r['observedAt'],r['at'])>=(prev['observedAt'],prev['at']):
                visible_sightings[r['unit']]=r
    for uid,u in c['units'].items():
        if staff or u['side'] in members:
            unit_view=deepcopy(u)
            unit_view.pop('startingReadinessAt',None)
            unit_view.pop('readinessOverride',None)
            result['units'][uid]=unit_view
            unit_view['canCommand']=access.can_command_unit(state,uid,service_role,actor,rights)
            unit_view['autonomous']=access.is_autonomous_unit(state,uid)
            unit_view['order']=_project_order(state,c['standingOrders'].get(uid))
            if staff and u['side']=='cis' and not unit_view['autonomous']:
                unit_view['consultationChecks']=_poll_unit_checks(u)
            if u.get('action') == 'move':
                unit_view['task']=_move_task(state,u.get('objective') if u.get('status')=='transit' else u.get('planet'),u.get('task'))
            if u.get('status') != 'transit':
                unit_view.pop('arrivalBlocked', None)
                unit_view.pop('departedAt', None)
            else:
                _project_flight(state, unit_view, cycle_actions.get((u['side'], uid, u.get('activeAction'))))
            if not staff and unit_view.get('arrivalBlocked') and unit_view['arrivalBlocked'] != ARRIVAL_UNAVAILABLE:
                # The ship knows that arrival failed, not which concealed
                # interdiction, neutral passage, or foreign fact caused it.
                unit_view['arrivalBlocked']=ARRIVAL_DISCREET
        else:
            r=visible_sightings.get(uid)
            result['units'][uid]={'id':uid,'name':u['name'],'side':u['side'],'kind':u['kind'],'sighting':True,
                 'planet':r['planet'] if r and r['status']=='current' else None,'at':r['at'] if r else None,
                 'observedAt':r['observedAt'] if r else None,'certainty':r['certainty'] if r else None,
                 'status':r['status'] if r else 'unknown'}
    if staff and actor:
        result['transferOptions']=[]
        if cadence.active(state) and not state.get('ended'):
            for uid,u in c['units'].items():
                destinations = _map_route_choices(state,u,when)
                if destinations:
                    result['transferOptions'].append({'unit':uid,'name':u['name'],'kind':u['kind'],'origin':u['planet'],
                        'originName':world(state,u['planet'])['name'],'destinations':[{k:v for k,v in option.items() if k!='order'}
                            for option in destinations]})
    for p in c['polls']+recurring(state,c,when):
        closed=bool(p['closedAt']) or when>=instant(p['end'])
        full=staff or p['side'] in allowed
        if not full and not (p['side']=='republic' and 'republic' in members and closed and p['decision']):
            continue
        row={k:deepcopy(p[k]) for k in ('id','unit','side','slot','start','end','decision')}
        retired=access.is_autonomous_unit(state,p['unit']) or p.get('retired')
        row['closed']=closed or retired
        row['retired']=bool(retired)
        row['needsAuthorityReview']=bool(p.get('needsAuthorityReview'))
        row['canVote']=bool(not retired and not p.get('needsAuthorityReview') and not closed and _may_vote(p['side'],actor,principal))
        if not full:
            selected=p['decision']['option']
            options=[{k:op[k] for k in ('id','planet','task','action')} for op in p['options'] if op['id']==selected]
            row.update(options=options,decision={'option':selected,'at':p['decision']['at']})
        else:
            row['options']=[dict(deepcopy(op),eligible=eligible(state,c['units'][p['unit']],op,when)) for op in p['options']]
            row['mine']=p['ballots'].get(actor)
            row['counts']={op['id']:list(p['ballots'].values()).count(op['id']) for op in p['options']} if closed or staff else {}
        result['polls'].append(row)
    if staff:
        result.update(councilAnchor=c['councilAnchor'],cisAnchor=c['cisAnchor'],actions=deepcopy(c['actions']))
    return result


def attack_records(state):
    return [deepcopy(a) for a in state.get('council',{}).get('actions',[])
            if a['side']=='cis' and a['action']=='attack' and a['status']=='confirmed']
