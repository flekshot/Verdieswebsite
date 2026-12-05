"""LEAD-031–034 physical missions, landing corridors and evacuation manifests.

Administrative records describe actual means, never fabricate a successful
outcome. Paid missions reuse commerce's votes, money and unique order IDs.
"""
from copy import deepcopy
from datetime import timedelta
from math import isfinite
from secrets import token_hex

import access
import combat
import formations
import integrity
import installations

FINISHED={'completed','cancelled','failed'}

def require(ok,message):
    if not ok:raise ValueError(message)

def clock(at=None):
    import orders
    return combat.moment(at or orders.clock())

def number(value,label,positive=False):
    require(type(value) in (int,float) and isfinite(value) and (value>0 if positive else value>=0),'Подтвердите числом: '+label+'.')
    return float(value)

def text(value,label='Основание'):
    require(isinstance(value,str) and 0<len(value.strip())<=1500,'Укажите '+label.lower()+'.')
    return value.strip()

def ensure(state):
    data=state.setdefault('military',{})
    for key in ('capabilities','equipment','evacuationPlans','tasks','cycles','corridors'):data.setdefault(key,{})
    for key in ('events','abandoned'):data.setdefault(key,[])
    return data

def event(state,kind,side,at,**fields):
    ensure(state)['events'].append(dict(id=token_hex(8),kind=kind,side=side,at=clock(at).isoformat(),**deepcopy(fields)))

def _object(state,ident):
    obj=installations.ensure(state)['objects'].get(ident)
    require(obj is not None,'Нужен подтверждённый физический военный объект.')
    return obj

def _physical(state,uid):
    data,unit,family=formations._get(state,uid)
    result={r['id']:{'power':r['power'],'reservation':None} for r in unit.get('roster',[])}
    for row in data['reservations'].values():
        if row.get('recipient')==uid and row.get('status') in formations.LIVE:
            for ident in row.get('physicalIds',[]):result[ident]={'reservation':row['id'],'power':None}
    return result

def _ready(state,spec,at,omit=None):
    u=combat.unit(state,spec['unit']);obj=_object(state,spec['object'])
    cap=ensure(state)['capabilities'].get(spec['capability'])
    require(cap and cap.get('unit')==u['id'] and cap.get('object')==obj['id'] and spec['kind'] in cap.get('actions',[]),'Средства задачи больше не подтверждены.')
    require(u.get('planet')==obj.get('planet')==cap.get('planet'),'Исполнитель не находится у реального объекта.')
    require(u.get('available') is True and u.get('supplied') is True and not u.get('engineeringLock') and
            u.get('status') not in ('transit','destroyed','split','closed','unplaced','repair'),'Нет доступных обеспеченных сил для этой задачи.')
    require(u.get('militaryTask') in (None,omit),'Те же реальные средства уже заняты другой задачей.')
    health=integrity.describe(state,u['id'],at)
    require(health.get('complete') and health.get('health') is not None and health['health']>0,'Нужен подтверждённый боеспособный фактический состав.')
    require(all(cap.get(k) is True for k in ('accessible','supplied','materials','means')),'Не подтверждены доступ, снабжение, материалы или фактические средства.')
    require(obj.get('kind')=='structure' or obj.get('military') is True,'Цель должна быть конкретным военным объектом.')
    require(not obj.get('destroyed') and obj.get('damageClass')!='destroyed','Этот военный объект уже уничтожен.')
    p=combat.world(state,obj['planet']);stage=obj.get('stage')
    if spec['kind']=='scorch':
        require(obj.get('side')==u['side'] and obj.get('controlled') is True,'Выжженная земля возможна только на реально контролируемом своём объекте.')
        require(type(stage) is int and 0<=stage<len(p['stages']) and p['stages'][stage].get('owner')==u['side'],
                'Объект уже утрачен или доступ к нему не подтверждён.')
    else:
        require(u.get('kind')=='fleet' and health.get('profile')=='landing_fleet','Самостоятельный удар доступен только реальному десантному флоту.')
        require(obj.get('side')!=u['side'],'Орбитальный удар назначается по враждебному военному объекту.')
        require(u.get('domain')=='space' and cap.get('orbitAccess') is True and not combat.active_blockades(state,obj['planet'],u['side'],at),
                'Нет подтверждённого орбитального доступа к цели.')
        require(not u.get('inBattle') and not any(b.get('status')=='active' and any(x['unit']==u['id'] for x in b.get('participants',[]))
                for b in state.get('combat',{}).get('battles',{}).values()),'Флот связан собственным космическим боем.')
        require(not any(b.get('status')=='active' and any(x['unit']==u['id'] for x in b.get('supports',[]))
                for b in state.get('combat',{}).get('battles',{}).values()),'Средства флота уже выделены другой одновременной поддержке.')
    return u,obj,cap

def quote_order(state,item,side,role,actor,rights,at=None):
    at=clock(at);kind={'military_scorch':'scorch','military_strike':'strike'}.get(item.get('sku'))
    require(kind,'Неизвестный тип военной инженерной задачи.')
    cap=ensure(state)['capabilities'].get(item.get('capability'))
    require(cap and kind in cap.get('actions',[]),'Нет подтверждённой возможности выполнить эту задачу.')
    uid=cap['unit'];u=combat.unit(state,uid)
    require(u['side']==side and access.can_command_unit(state,uid,role,actor,rights),'Нет командного права на это соединение; автономные силы ведёт система/A.')
    require(not any(o.get('category')=='military' and o.get('status') not in ('completed','cancelled','failed','lost','withdrawn')
        and o.get('jobSpec',{}).get('unit')==uid and o.get('jobSpec',{}).get('object')==cap['object']
        for o in state.get('commerce',{}).get('orders',[])),
        'Для этих сил и объекта уже есть незавершённый оплачиваемый заказ.')
    spec={'kind':kind,'unit':uid,'object':cap['object'],'capability':cap['id'],'workHours':number(cap.get('workHours'),'реальные рабочие часы',True),
          'planet':cap['planet'],'side':side,'rule':'LEAD-034','priceVersion':'v2.8-2026-12-02'}
    _ready(state,spec,at,item.get('orderId'))
    price=4 if kind=='scorch' else 12 if side=='republic' else 9
    return dict(price=price,basePrice=price,jobSpec=spec,capability=cap['id'],recipient=uid,planet=cap['planet'],
                objectId=cap['object'],components=[],powerDelta=0,slots=0,rule='LEAD-034',priceVersion=spec['priceVersion'])

def _claim_cycle(state,task,at):
    if task['kind']!='strike':return
    import council
    u=combat.unit(state,task['unit']);slot=council.cycle_slot(state,council.ensure(state),at,u['side'])
    require(slot['index'] is not None,'Сначала задайте фактическое начало кампании T0.')
    key=u['id']+':'+str(slot['index']);cycles=ensure(state)['cycles']
    require(cycles.get(key) in (None,task['id']),'Этот флот уже выполнил самостоятельный удар в своём текущем цикле.')
    rows=[r for r in state['council'].get('autonomousHistory',[]) if r.get('unit')==u['id'] and r.get('slot')==slot['index']]
    actions={a['id']:a for a in state['council'].get('actions',[])}
    require(not any(actions.get(r.get('action'),{}).get('action',r.get('action')) in ('attack','move','support')
                    and r.get('status') not in ('waiting','cancelled') for r in rows),
            'Текущая возможность флота уже занята другой самостоятельной операцией.')
    cycles[key]=task['id'];u['lastSlot']=slot['index'];task['cycle']=slot

def settle(state,at=None):
    at=clock(at)
    for task in ensure(state)['tasks'].values():
        if task.get('status') not in ('working','paused'):continue
        previous=clock(task.get('lastChecked',task['startedAt']))
        try:_ready(state,task,at,task['id']);reason=None
        except ValueError as exc:reason=str(exc)
        # Account only uninterrupted permitted work. A resumed interval starts now.
        if task['status']=='working' and reason is None:task['progressHours']=min(task['workHours'],task.get('progressHours',0)+max(0,(at-previous).total_seconds()/3600))
        task.update(lastChecked=at.isoformat(),status='paused' if reason else 'working',pauseReason=reason)
        order=next((o for o in state.get('commerce',{}).get('orders',[]) if o['id']==task['id']),None)
        if order:order.update(status=task['status'],progressHours=task['progressHours'],pauseReason=reason)

def next_deadline(state,at=None):
    at=clock(at);dates=[]
    for task in ensure(state)['tasks'].values():
        if task.get('status')=='working' and task.get('progressHours',0)<task['workHours']:
            dates.append(at+timedelta(hours=task['workHours']-task.get('progressHours',0)))
    return min(dates) if dates else None

def _base_garrison_loss(state,obj,action,at,ref):
    """An object already in G changes that pool once, never a second H pool."""
    g=combat.ensure(state)['garrisons'][obj['planet']]
    loss=number(action.get('garrisonDamage'),'подтверждённая доля потери внутри базового G',True)
    require(g.get('side')==obj['side'] and g.get('freeHealth') is not None and loss<=g['freeHealth'],
            'Потеря относится к свободной реально учтённой части G. Уже выделенный бою гарнизон сначала учитывается результатом того боя.')
    g['freeHealth']-=loss
    g['health']=g['freeHealth']+sum(x['health'] for x in g['allocations'].values())
    g.setdefault('objectLosses',[]).append({'ref':ref,'object':obj['id'],'damage':loss,'at':at.isoformat()})
    combat.changed(state,at)
    return loss

def _destroy(state,obj,at,ref,action):
    if obj.get('damageClass')=='destroyed' or obj.get('destroyed'):return
    if obj.get('kind')=='structure':
        if obj.get('inBaseG'):
            _base_garrison_loss(state,obj,action,at,ref);obj['health']=0
        else:installations.damage(state,obj['id'],obj['health'],at,source=ref)
    obj.update(damageClass='destroyed',destroyed=True,operational=False,working=False,classifiedBy='confirmed_result',damageAt=at.isoformat())
    if obj.get('job'):obj['destroyedDuringJob']=obj['job']
    p=combat.world(state,obj['planet']);i=obj.get('stage')
    if obj.get('kind')=='infrastructure' and type(i) is int and 0<=i<len(p['stages']):
        p['stages'][i].update(working=False,destroyed=True,destroyedBy=ref)
    if obj.get('stock'):
        obj.setdefault('lostStock',[]).append({'at':at.isoformat(),'ref':ref,'stock':deepcopy(obj['stock'])});obj['stock']={}
    for assets in (state.get('features',{}).get('assets',{}),state.get('commerce',{}).get('assets',{})):
        for asset in assets.values():
            if asset.get('storedAt')==obj['id'] and asset.get('planet',asset.get('location'))==obj['planet']:
                asset.update(lost=True,surviving=False,alive=False,lossRef=ref)

def _finish(state,task,result,action,at):
    obj=_object(state,task['object'])
    require(result in ('destroyed','damaged','suppressed','failed'),'Подтвердите фактический исход отдельного эпизода.')
    if result=='destroyed':_destroy(state,obj,at,task['id'],action)
    elif result=='damaged':
        if obj.get('kind')=='structure':
            amount=number(action.get('damage'),'потерянная H установки',True)
            require(amount<=obj['health'],'Урон не превышает оставшуюся прочность объекта.')
            if obj.get('inBaseG'):
                _base_garrison_loss(state,obj,action,at,task['id']);obj['health']-=amount
                obj['damageClass']='destroyed' if obj['health']==0 else 'damaged'
                if obj['health']==0:obj.update(destroyed=True,operational=False)
            else:
                fraction=0
                if task['kind']=='strike':
                    fraction=combat._shield_fraction(state,{'planet':obj['planet'],'sector':obj.get('sector')},'installation:'+obj['id'],at,
                        [{'object':obj['id'],'kind':'external_air','external':True,'fraction':1}])
                installations.damage(state,obj['id'],amount*(1-fraction),at,source=task['id'])
                task['damageResult']={'beforeShield':amount,'shieldAbsorbed':amount*fraction,'applied':amount*(1-fraction)}
        else:
            obj.update(damageClass='damaged',operational=False,working=False,classifiedBy='confirmed_result',damageAt=at.isoformat())
            p=combat.world(state,obj['planet']);idx=obj.get('stage')
            if type(idx) is int:p['stages'][idx]['working']=False
    elif result=='suppressed':
        require(obj.get('type')=='antiLanding','Подавление коридора относится к конкретному противодесантному комплексу.')
        obj.update(suppressed=True,suppressedAt=at.isoformat(),suppressionRef=task['id'],suppressionReason=action.get('reason'))
    task.update(status='failed' if result=='failed' else 'completed',result=result,completedAt=at.isoformat(),report=text(action.get('reason')))
    u=combat.unit(state,task['unit'])
    if u.get('militaryTask')==task['id']:u.pop('militaryTask',None)
    event(state,'mission_result',task['side'],at,task=task['id'],object=task['object'],unit=task['unit'],result=result,reason=task['report'])

def commerce_action(state,order,verb,action,at=None):
    if order.get('category')!='military':return False
    at=clock(at);data=ensure(state)
    if verb=='prepare':
        if order.get('preparedAt'):return True
        require(order.get('paidAt') and order.get('status')=='paid','Сначала оплатите утверждённую смету.')
        _ready(state,order['jobSpec'],at,order['id'])
        order.update(status='prepared',preparedAt=at.isoformat(),preparation=text(action.get('reason')))
    elif verb in ('dispatch','arrive'):
        if order['id'] in data['tasks']:return True
        require(order.get('preparedAt'),'Сначала подтвердите реальные подготовленные средства.')
        task={**deepcopy(order['jobSpec']),'id':order['id'],'status':'working','progressHours':0,'startedAt':at.isoformat(),'lastChecked':at.isoformat()}
        u,_,_=_ready(state,task,at,task['id']);_claim_cycle(state,task,at)
        data['tasks'][task['id']]=task;u['militaryTask']=task['id']
        order.update(status='working',arrivedAt=at.isoformat(),startedAt=at.isoformat(),progressHours=0)
        event(state,'mission_started',task['side'],at,task=task['id'],unit=task['unit'],object=task['object'])
    elif verb=='complete':
        if order.get('status')=='completed' or data['tasks'].get(order['id'],{}).get('status') in FINISHED:return True
        task=data['tasks'].get(order['id']);require(task,'Нет реально начатой задачи.')
        settle(state,at);_ready(state,task,at,task['id'])
        require(task.get('progressHours',0)+1e-8>=task['workHours'],'Фактические работы ещё не завершены.')
        result=action.get('result')
        if isinstance(result,dict):action={**action,**result};result=result.get('outcome')
        _finish(state,task,result,action,at)
        order.update(status='completed',completedAt=at.isoformat(),result={'outcome':result,'report':action['reason']})
    elif verb in ('cancel','withdraw'):
        task=data['tasks'].get(order['id'])
        if task:
            if task['status'] in FINISHED:return True
            reason=text(action.get('reason'),'фактическая причина прекращения работ')
            settle(state,at);task.update(status='cancelled',cancelledAt=at.isoformat(),closureReason=reason)
            u=combat.unit(state,task['unit'])
            if u.get('militaryTask')==task['id']:u.pop('militaryTask',None)
            order.update(status='cancelled',cancelledAt=at.isoformat(),cancelReason=reason,refund=0,progressHours=task['progressHours'])
            event(state,'mission_cancelled',task['side'],at,task=task['id'],unit=task['unit'],reason=reason)
            return True
        return False
    elif verb=='resume':settle(state,at)
    else:raise ValueError('Недопустимый этап выполнения этой военной задачи.')
    return True

def landing_blockers(state,planet,side,corridor,at=None):
    result=[]
    for obj in installations.ensure(state)['objects'].values():
        if obj.get('type')!='antiLanding' or obj.get('planet')!=planet or obj.get('side')==side:continue
        if obj.get('inBaseG'):
            g=state.get('combat',{}).get('garrisons',{}).get(planet,{})
            if not all(obj.get(k) is True for k in ('controlled','operational','supplied','powered','crewReady')) or obj.get('suppressed') or g.get('health',0)<=0:continue
        elif not installations.eligible(state,obj,at=at):continue
        if corridor is None or obj.get('sector')==corridor:result.append(obj['id'])
    return result

def require_landing(state,planet,side,corridor=None,at=None):
    sector=None
    if corridor:
        route=ensure(state)['corridors'].get(corridor)
        require(route and route.get('planet')==planet and route.get('side')==side and route.get('accessible') is True,
                'Другой коридор должен быть реально разведан и подтверждён доступным; название пути не создаёт проход.')
        sector=route['sector']
    blockers=landing_blockers(state,planet,side,sector,at)
    require(not blockers,'Основная высадка закрыта действующей ПДО: '+', '.join(blockers)+'. Нужен реально подавленный или иной подтверждённый коридор.')

def _configure(state,action,at):
    kind=action.get('kind');row=deepcopy(action.get('record'))
    require(isinstance(row,dict),'Нужна фактическая запись.');ident=text(row.get('id'),'Уникальный ID')
    data=ensure(state)
    if kind=='corridor':
        combat.world(state,row.get('planet'));text(row.get('sector'),'Реальный коридор')
        require(row.get('side') in access.SIDES and type(row.get('accessible')) is bool,'Подтвердите сторону и доступность разведанного пути.')
        data['corridors'][ident]={**row,'confirmedAt':at.isoformat(),'reason':action['reason']}
        return
    uid=row.get('unit');u=combat.unit(state,uid)
    if kind=='capability':
        require(isinstance(row.get('actions'),list) and row['actions'] and set(row['actions'])<={'scorch','strike'},'Укажите допустимую реальную задачу.')
        _object(state,row.get('object'));number(row.get('workHours'),'реальное рабочее время',True)
        for key in ('accessible','supplied','materials','means','orbitAccess'):require(type(row.get(key)) is bool,'Подтвердите '+key+'.')
        require(row.get('side')==u['side'] and row.get('planet')==u.get('planet'),'Нужно фактическое положение своей стороны.')
        data['capabilities'][ident]={**row,'confirmedAt':at.isoformat(),'reason':action['reason']}
    elif kind=='equipment':
        actual=_physical(state,uid).get(ident);require(actual,'Техника должна уже входить в реальный состав.')
        require(row.get('kind') in ('heavy','armor','artillery','vehicle'),'Оставляется конкретная тяжёлая техника.')
        power=number(row.get('power'),'мощность реальной машины');number(row.get('transportLoad'),'погрузочный объём машины',True)
        if actual['power'] is not None:require(abs(actual['power']-power)<1e-8,'Мощность не соответствует реально учтённой единице.')
        data['equipment'][ident]={**row,'side':u['side'],'planet':u.get('planet'),'reservation':actual['reservation'],'confirmedAt':at.isoformat()}
    elif kind=='evacuation':
        require(u.get('kind')=='army','Облегчённая эвакуация относится к реальной армии.')
        ids=row.get('abandon');require(isinstance(ids,list) and ids and len(ids)==len(set(ids)),'Перечислите конкретную оставляемую технику.')
        actual=_physical(state,uid)
        for item in ids:require(item in actual and data['equipment'].get(item,{}).get('unit')==uid,'Техника не подтверждена в составе этого соединения.')
        personnel=number(row.get('personnelLoad'),'места для личного состава',True)
        load=number(u.get('transportLoad'),'полный фактический погрузочный объём',True)-sum(data['equipment'][i]['transportLoad'] for i in ids)
        require(load>=personnel,'Оставление техники не может убрать места для людей.')
        h=integrity.describe(state,uid,at);loss=number(row.get('healthLoss'),'согласованная потеря H от оставления техники')
        require(h.get('complete') and loss<h['health'],'Нужны согласованные P/H и спасаемые уцелевшие силы.')
        data['evacuationPlans'][ident]={**row,'side':u['side'],'remainingLoad':load,'originalPower':formations.recipient_info(state,uid)['currentPower'],
            'originalHealth':h['health'],'originalIds':sorted(actual),'confirmedAt':at.isoformat(),'reason':action['reason']}
    else:raise ValueError('Неизвестный вид фактической военной записи.')

def _evacuate(state,action,role,actor,rights,at):
    uid=action.get('unit');require(access.can_command_unit(state,uid,role,actor,rights),'Нет командного права на эвакуацию этого соединения.')
    data=ensure(state);plan=data['evacuationPlans'].get(action.get('plan'));u=combat.unit(state,uid)
    require(plan and plan['unit']==uid,'Нужна подтверждённая погрузочная ведомость этого соединения.')
    if plan.get('usedAt'):return
    actual=_physical(state,uid);h=integrity.describe(state,uid,at)
    require(sorted(actual)==plan['originalIds'] and h['health']==plan['originalHealth'] and formations.recipient_info(state,uid)['currentPower']==plan['originalPower'],
            'Состав или потери изменились: подтвердите актуальную погрузочную ведомость.')
    require(not combat.active_blockades(state,u.get('planet'),u['side'],at),'Вражеская блокада закрывает даже облегчённую эвакуацию.')
    trial=deepcopy(state);tu=combat.unit(trial,uid);tu['transportLoad']=plan['remainingLoad']
    pa={**action,'type':'combat_retreat_plan'};combat._plan(trial,pa,uid,at,False)
    fake={'id':'manifest-check','unit':uid,'origin':u['planet'],'plan':trial['combat']['retreatPlans'][uid]}
    combat._retreat_requirements(trial,fake,at)
    # Validate every deduction before altering physical composition.
    dataf,fu,family=formations._get(state,uid);groups={}
    for ident in plan['abandon']:
        eq=data['equipment'][ident];groups.setdefault(eq.get('reservation'),[]).append(eq)
    for rid,items in groups.items():
        if rid:require(sum(x['power'] for x in items)<=dataf['reservations'][rid]['powerDelta'],'Мощность оставляемого пакета превышает реальную.')
    base_ids={r['id'] for r in groups.get(None,[])}
    base_loss=sum(x['power'] for x in groups.get(None,[]))
    fu['basePower']=formations.numeric(formations.amount(fu['basePower'])-formations.amount(base_loss))
    fu['roster']=[x for x in fu['roster'] if x['id'] not in base_ids]
    for rid,items in groups.items():
        if rid:
            remaining=formations.loss(state,rid,sum(x['power'] for x in items),[x['id'] for x in items],at)
            for order in state.get('commerce',{}).get('orders',[]):
                for component in order.get('components',[]):
                    if component.get('id')==rid or component.get('reservation')==rid:
                        component.update(powerDelta=remaining['powerDelta'],physicalIds=deepcopy(remaining['physicalIds']))
                        component.setdefault('losses',[]).append({'at':at.isoformat(),'reason':'heavy_equipment_left','plan':plan['id'],'physicalIds':[x['id'] for x in items]})
    if plan['healthLoss']:integrity.damage(state,uid,plan['healthLoss'],at)
    u['transportLoad']=plan['remainingLoad']
    for ident in plan['abandon']:
        eq=data['equipment'][ident];eq.update(abandonedAt=at.isoformat(),formerUnit=uid,unit=None)
        data['abandoned'].append({**deepcopy(eq),'id':ident,'plan':plan['id'],'status':'left_at_position'})
    plan['usedAt']=at.isoformat()
    combat.apply(state,{**action,'type':'combat_retreat'},role,actor,rights,at)
    event(state,'heavy_equipment_left',u['side'],at,unit=uid,planet=plan.get('planet',fake['origin']),plan=plan['id'],ids=plan['abandon'],power=sum(data['equipment'][i]['power'] for i in plan['abandon']))

def apply(state,action,role,actor=None,rights=None,at=None):
    at=clock(at);kind=action.get('type');reason=text(action.get('reason'))
    if kind=='military_evacuation':_evacuate(state,action,role,actor,rights,at)
    elif kind=='military_configure':
        require(access.principal(role,actor,rights)['admin'],'Фактические средства и погрузочную ведомость подтверждает A.')
        _configure(state,action,at)
    elif kind=='military_suppression':
        require(access.principal(role,actor,rights)['admin'],'Фактический результат подавления подтверждает A.')
        obj=_object(state,action.get('object'));require(obj.get('type')=='antiLanding','Укажите реальную ПДО.')
        enabled=action.get('suppressed');require(type(enabled) is bool,'Подтвердите состояние орудий.')
        ref=text(action.get('operation'),'ID фактического эпизода')
        episodes=[*state.get('operations',[]),*state.get('combat',{}).get('battles',{}).values(),*data_values(state,'tasks')]
        op=next((r for r in episodes if r['id']==ref),None)
        require(op and op.get('planet')==obj['planet'],'Нет конкретного эпизода у этого объекта.')
        require(op.get('status') in ('done','resolved','completed','active') and not op.get('scenarioDraft'),
                'Черновик или запланированная задача не подтверждают фактическое подавление.')
        obj.update(suppressed=enabled,suppressedAt=at.isoformat(),suppressionRef=ref,suppressionReason=reason)
        event(state,'suppression',obj['side'],at,object=obj['id'],suppressed=enabled,operation=ref,reason=reason)
    else:raise ValueError('Неизвестная военная команда.')

def data_values(state,key):return ensure(state)[key].values()

def project(state,role,actor=None,rights=None,at=None):
    p=access.principal(role,actor,rights);data=ensure(state);staff=p['admin'];side=p['side']
    commander=staff or p['republicCommander'] or p['cisCommander']
    visible=lambda row:staff or side and row.get('side')==side
    out={'staff':staff,'canManage':staff,'canCommand':commander,'side':side,'tasks':[],'events':[],'abandoned':[],'evacuationPlans':[],'capabilities':[],'equipment':[],
         'corridors':[deepcopy(r) for r in data['corridors'].values() if visible(r)]}
    for name in ('tasks','events','abandoned'):
        rows=data[name].values() if isinstance(data[name],dict) else data[name]
        for row in rows:
            if visible(row):
                value=deepcopy(row)
                if not commander:
                    for key in ('price','priceVersion','cost','paid','capability','reason'):value.pop(key,None)
                out[name].append(value)
    if commander:
        for name in ('evacuationPlans','capabilities','equipment'):
            out[name]=[deepcopy(r) for r in data[name].values() if visible(r) and (staff or access.can_command_unit(state,r.get('unit'),role,actor,rights))]
    return out
