"""Accepted LEAD-037/§36.1–36.2: advisory consumables and all-14 victory.

No ballot spends money or issues a military order. Administrative projections
retain the evidence; ordinary projections contain only permitted faction data.
"""
from copy import deepcopy
from datetime import datetime, timezone
from secrets import token_hex
import access

CONSUMABLES = {'ammo','energy','droid_repair','engineering','relay','evacuation'}
RESULTS = {'republic':'Полная победа Республики — все 14 планет',
           'cis':'Полная победа КНС — все 14 планет'}

def clock(at=None):
    if at is None:
        import orders
        at=orders.clock()
    return access.stamp(at)

def require(condition,message):
    if not condition:raise ValueError(message)

def ensure(state):
    g=state.setdefault('governance',{})
    g.setdefault('schema',1);g.setdefault('polls',[]);g.setdefault('audit',[])
    v=state.setdefault('victory',{})
    v.setdefault('events',[]);v.setdefault('extension',False)
    return g

def full_control(state,side):
    planets=state.get('planets',[])
    return len(planets)==14 and len({p['id'] for p in planets})==14 and all(
        p.get('owner')==side and p.get('stages') and all(o.get('owner')==side for o in p['stages'])
        for p in planets)

def control_signature(state):
    return [(p.get('id'),p.get('owner'),tuple(o.get('owner') for o in p.get('stages',[]))) for p in state.get('planets',[])]

def record_control(state,event_id,at=None):
    """Record an actual confirmed event, never a polling or refresh timestamp."""
    ensure(state);v=state['victory'];at=clock(at)
    require(isinstance(event_id,str) and event_id.strip(),'Нужен ID подтверждённого события контроля.')
    if any(e['id']==event_id for e in v['events']):return False
    side=next((x for x in RESULTS if full_control(state,x)),None)
    stamp=at.isoformat();event={'id':event_id,'at':stamp,'side':side,'control':control_signature(state)}
    v['events'].append(event);v['lastEvent']=event_id
    opposing={e['side'] for e in v['events'] if e['at']==stamp and e.get('side')}
    if len(opposing)>1:
        v.update(extension=True,extensionAt=stamp,extensionEvents=[e['id'] for e in v['events'] if e['at']==stamp],candidate=None)
    elif v.get('extension') and at>clock(v['extensionAt']) and side:
        v.update(extension=False,resolvedBy=event_id,resolvedAt=stamp)
    evaluate(state,at)
    return True

def evaluate(state,at=None):
    ensure(state);v=state['victory']
    totals={side:sum(p.get('owner')==side and bool(p.get('stages')) and
        all(o.get('owner')==side for o in p['stages']) for p in state.get('planets',[])) for side in RESULTS}
    v['controlled']=totals;v['required']=14
    candidate=next((side for side in RESULTS if full_control(state,side)),None)
    v['candidate']=None if v.get('extension') else candidate
    state['endings']=[RESULTS[candidate]] if candidate and not v.get('extension') else []
    state['regionalConditions']={'kind':'operational_milestones','originalWorlds':{
        side:sum(p.get('originalOwner') in RESULTS and p.get('owner')==side and all(o.get('owner')==side for o in p.get('stages',[]))
                 for p in state.get('planets',[])) for side in RESULTS},'notFinalVictory':True}
    return v

def _apply(state,a,role,actor,rights,at):
    g=ensure(state);p=access.principal(role,actor,rights);kind=a.get('type')
    if kind=='campaign_confirm_control':
        require(p['admin'],'Фактическое событие контроля подтверждает администратор.')
        require(isinstance(a.get('reason'),str) and a['reason'].strip(),'Укажите подтверждённое основание.')
        record_control(state,a.get('eventId'),at);return
    if kind=='advisory_vote':
        require(p['gameRole']=='KT','Совещательный голос доступен участнику KT.')
    else:require(p['admin'] or p['cisCommander'],'Выбор, бюджет, получателя и исполнение определяет KC.')
    if kind=='advisory_open':
        options=a.get('options')
        require(isinstance(options,list) and 2<=len(options)<=6 and len(set(options))==len(options)
                and set(options)<=CONSUMABLES,'Выберите от двух до шести разных расходников общего магазина за 2–3 ОР.')
        end=clock(a.get('endsAt'))
        require(end and end>at,'KC должен указать будущий срок завершения опроса.')
        import commerce
        budget=next((x for x in commerce.ensure(state)['budgets'] if x.get('id')==a.get('budget')),None)
        require(budget and budget.get('status')=='active' and clock(budget['startsAt'])<=at<clock(budget['endsAt'])
                and 'consumable' in budget.get('categories',[]),'KC должен указать действующий утверждённый бюджет расходников.')
        recipient=a.get('recipient')
        require(recipient in budget.get('recipients',[]),'KC должен заранее указать разрешённого получателя.')
        actual=commerce.ensure(state)['assets'].get(recipient)
        if actual:require(actual.get('side')=='cis' and actual.get('alive'),'Нужен существующий получатель КНС.')
        else:require(commerce._recipient(state,recipient,'cis').get('kind')=='group','Нужна реальная отдельная группа.')
        maximum=a.get('maxPrice',max(commerce.CATALOG[sku]['prices']['flat'] for sku in options))
        require(type(maximum) in (int,float) and maximum>=max(commerce.CATALOG[sku]['prices']['flat'] for sku in options)
                and budget.get('remaining',0)>=maximum,'Бюджет и предельная цена должны покрывать предложенные варианты.')
        title=a.get('title','Выбор расходника')
        require(isinstance(title,str) and 0<len(title.strip())<=200,'Укажите название опроса.')
        ident=a.get('id') or token_hex(8)
        require(not any(x['id']==ident for x in g['polls']),'Опрос с таким ID уже существует.')
        g['polls'].append({'id':ident,'title':title.strip(),'side':'cis','options':list(options),'ballots':{},
            'createdBy':actor,'recipient':recipient,'budget':budget['id'],'maxPrice':maximum,'operation':a.get('operation'),'startsAt':at.isoformat(),'endsAt':end.isoformat(),'status':'open','advisory':True})
    else:
        poll=next((x for x in g['polls'] if x['id']==a.get('id')),None)
        require(poll is not None,'Опрос не найден.')
        if kind=='advisory_vote':
            require(poll['status']=='open' and at<clock(poll['endsAt']),'Опрос уже завершён.')
            require(a.get('sku') in poll['options'],'Вариант не предложен KC.')
            poll['ballots'][actor]=a['sku']
        elif kind=='advisory_close':
            require(at>=clock(poll['endsAt']),'Срок совещательного голосования ещё не истёк.')
            if poll['status']=='open':poll.update(status='closed',closedAt=at.isoformat())
        elif kind=='advisory_execute':
            if poll.get('order'):return
            require(at>=clock(poll['endsAt']),'Сначала должно завершиться совещательное голосование.')
            require(a.get('sku') in poll['options'],'KC выбирает один из предложенных расходников.')
            require(a.get('maxPrice') is not None,'Подтвердите текущую максимальную цену и бюджет.')
            require(a.get('recipient',poll['recipient'])==poll['recipient'] and a.get('budget',poll['budget'])==poll['budget'],'Нельзя менять предложенного получателя или бюджет после голосования.')
            require(a['maxPrice']<=poll['maxPrice'],'Цена превышает опубликованный предел.')
            import commerce
            before=len(commerce.ensure(state)['orders'])
            commerce._common_order(state,{**a,'recipient':poll['recipient'],'budget':poll['budget'],'type':'commerce_order','side':'cis'},role,actor,rights,at)
            order=commerce.ensure(state)['orders'][before]
            poll.update(status='executed',decision=a['sku'],decidedBy=actor,decidedAt=at.isoformat(),order=order['id'])
        else:raise ValueError('Неизвестное действие совещательного голосования.')
        ident=poll['id']
    g['audit'].append({'id':token_hex(8),'at':at.isoformat(),'actor':actor,'action':kind,'ref':ident})

def apply(state,action,role,actor=None,rights=None,at=None):
    draft=deepcopy(state);_apply(draft,action,role,actor,rights or {},clock(at));state.clear();state.update(draft)
    return True

def project(state,role,actor=None,rights=None,at=None):
    at=clock(at);p=access.principal(role,actor,rights);g=ensure(deepcopy(state));polls=[]
    manager=p['admin'] or p['cisCommander']
    if p['admin'] or p['side']=='cis':
        for raw in g['polls']:
            row=deepcopy(raw)
            ended=at>=clock(raw['endsAt'])
            if ended and row['status']=='open':
                row['status']='closed'
            row.update(ownVote=raw['ballots'].get(actor),canVote=p['gameRole']=='KT' and raw['status']=='open' and not ended,
                       canManage=manager,canExecute=bool(manager and ended and not raw.get('order')),
                       counts={k:sum(v==k for v in raw['ballots'].values()) for k in raw['options']})
            if not p['admin']:row.pop('ballots',None);row.pop('createdBy',None)
            polls.append(row)
    victory=state.get('victory',{})
    return {'polls':polls,'canOpen':manager,'rule':'LEAD-037 / §36.1–36.2',
            'victory':deepcopy(victory) if p['admin'] else {'required':14,'extension':bool(victory.get('extension'))}}
