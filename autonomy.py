"""Physical purchased Republic groups follow a knowledge-limited 24-hour policy."""
from copy import deepcopy
from datetime import timedelta
import access

PURCHASED='PURCHASED_AUTONOMOUS_GROUP'
LEGACY='LEGACY_AUTONOMOUS'

def ensure(state):
    for collection in (state.get('council',{}).get('units',{}),state.get('formations',{}).get('families',{})):
        for uid,row in collection.items():
            if uid in access.AUTONOMOUS_ROOTS:row.setdefault('commandMode',LEGACY)
    for group in state.get('strategy',{}).get('groups',[]):
        if group.get('side')!='republic':continue
        group.setdefault('commandMode',PURCHASED)
        family=state.get('formations',{}).get('families',{}).get(group['id'])
        if family:family.setdefault('commandMode',PURCHASED)
        unit=state.get('council',{}).get('units',{}).get(group['id'])
        if unit:unit.setdefault('commandMode',PURCHASED)
    return state.setdefault('autonomy',{'schema':1,'facts':{},'audit':[]})

def register_arrival(state,group,at,fresh=False):
    """The paid initial operation is already in progress, not a second attack."""
    import council,integrity
    ensure(state);c=council.ensure(state);ident=group['id']
    existing=c['units'].get(ident)
    if existing:return existing
    unit={'id':ident,'name':group.get('title',ident),'side':group['side'],'kind':'army',
          'planet':group.get('planet'),'objective':group.get('planet'),'task':'Оплаченная первая операция отдельной группы',
          'at':at.isoformat(),'status':'battle' if group.get('status')=='active' else 'ready',
          'available':True,'supplied':False,'action':'attack','lastSlot':None,'deploymentCount':1,
          'homeBase':group.get('source'),'purchasedGroup':True}
    if group['side']=='republic':unit['commandMode']=PURCHASED
    if group.get('status')=='active':unit['inBattle']='group:'+ident
    c['units'][ident]=unit
    data=integrity.ensure(state)
    if fresh:
        raw=data['units'][ident]
        raw.update(health=100,maxHealth=100,healthComponents=[{'id':ident+':integrity','power':raw.get('basePower'),
                   'health':100,'maxHealth':100,'physicalIds':[x['id'] for x in raw.get('roster',[])]}])
    return unit

def resolve_initial(state,group,at):
    unit=state.get('council',{}).get('units',{}).get(group['id'])
    if not unit:return
    if unit.get('inBattle')=='group:'+group['id']:unit.pop('inBattle',None)
    alive=any(value>0 for value in group.get('remaining',{}).values())
    unit.update(status='ready' if alive else 'destroyed',available=alive,action='hold',objective=None)
    unit['initialOperationResolvedAt']=at.isoformat()

def knowledge(state,planet,side,at):
    p=next((x for x in state.get('planets',[]) if x['id']==planet),{})
    if p.get('owner')==side:return deepcopy(p)
    import defense
    rows=[row for row in state.get('defenseIntel',{}).get('observations',[])
          if row.get('planet')==planet and any(pub.get('scope') in ('public',side) and access.stamp(pub.get('at')) and
             access.stamp(pub['at'])<=at for pub in row.get('publications',[]))
          and not defense.observation_time(row,at)['stale']]
    if not rows:return None
    row=max(rows,key=lambda x:access.stamp(x.get('observedAt') or x['at']))
    return {**deepcopy(row.get('controlSnapshot',{})),'observedAt':row.get('observedAt',row['at'])}

def _known_threats(state,unit,at):
    side=unit['side'];found=[]
    for threat in state.get('frontline',{}).get('threats',[]):
        if threat.get('status')=='resolved':continue
        for scope,pub in threat.get('disclosed',{}).items():
            stamp=access.stamp(pub.get('at'))
            if scope in ('public',side) and stamp and stamp<=at<stamp+timedelta(hours=72):
                found.append(threat);break
    return found

def _route(state,unit,destination):
    for row in sorted(state.get('commerce',{}).get('routes',{}).values(),key=lambda x:x['id']):
        if row.get('side')==unit['side'] and row.get('available') and row.get('source')==unit.get('planet') and \
           row.get('destination')==destination and row.get('transport') and row.get('path') and row.get('durationHours',0)>0:
            return {'route':deepcopy(row['path']),'transport':row['transport'],'travelHours':row['durationHours']}
    return None

def choose(state,unit,at):
    pid=unit.get('planet');side=unit['side']
    hold={'planet':pid,'action':'hold','task':'Удерживать фактическую позицию до законной обеспеченной задачи','priority':'hold'}
    if unit.get('retreatLocked'):
        return {**hold,'task':'Исполнить сохраняющийся обязательный отход','priority':'retreat'}
    threats=_known_threats(state,unit,at)
    if any(t.get('planet')==pid for t in threats):
        return {**hold,'task':'Отразить непосредственную известную угрозу','priority':'known_threat'}
    if not unit.get('supplied'):return {**hold,'task':'Ожидать фактического снабжения','priority':'supply'}
    # Defence of a known friendly threatened world uses a real available carrier.
    for target in sorted({t.get('planet') for t in threats if t.get('planet')!=pid}):
        known=knowledge(state,target,side,at);route=_route(state,unit,target)
        if known and known.get('owner')==side and route:
            return {**route,'planet':target,'action':'move','task':'Помощь своему миру по известной угрозе','priority':'known_threat'}
    known=knowledge(state,pid,side,at)
    facts=state.get('autonomy',{}).get('facts',{}).get(unit['id'],{})
    reaction=facts.get('reactionHours',unit.get('reactionHours'))
    if known and known.get('owner')!='neutral' and reaction:
        stages=known.get('stages',[])
        stage=next((i for i,o in enumerate(stages) if o.get('owner') not in (side,None)),None)
        if stage is not None and stage>0 and all(o.get('owner')==side for o in stages[:stage]):
            return {'planet':pid,'stage':stage,'action':'attack','reactionHours':reaction,
                    'landingCorridor':facts.get('landingCorridor'),'task':'Продолжить законную операцию по известным данным',
                    'priority':'objective','knowledgeAt':known.get('observedAt')}
    base=unit.get('homeBase');route=_route(state,unit,base) if base and base!=pid else None
    base_known=knowledge(state,base,side,at) if base else None
    if route and base_known and base_known.get('owner')==side:
        return {**route,'planet':base,'action':'move','task':'Вернуться на свою доступную базу','priority':'return_base','systemReturn':True}
    return hold

def apply(state,a,role,actor=None,rights=None,at=None):
    if not access.principal(role,actor,rights)['admin']:raise ValueError('Фактические условия самостоятельных сил подтверждает A.')
    if a.get('type')!='autonomy_configure':raise ValueError('Неизвестное действие самостоятельных сил.')
    data=ensure(state);uid=a.get('unit');unit=state.get('council',{}).get('units',{}).get(uid)
    if not unit or unit.get('commandMode')!=PURCHASED:raise ValueError('Нужна реальная купленная самостоятельная группа Республики.')
    hours=a.get('reactionHours')
    if not isinstance(hours,(int,float)) or isinstance(hours,bool) or hours<=0:raise ValueError('Нужен подтверждённый срок реакции.')
    if not a.get('reason'):raise ValueError('Укажите основание фактической настройки.')
    data['facts'][uid]={'reactionHours':hours,'landingCorridor':a.get('landingCorridor'),'reason':a['reason'],'at':at.isoformat()}
    data['audit'].append({'unit':uid,'actor':actor,'at':at.isoformat(),'reason':a['reason']})
