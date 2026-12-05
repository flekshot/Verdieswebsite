/* LEAD-036/037: only the server's authorized physical resource projection. */
(() => {
  'use strict';
  let host, pending = null;
  const rows = value => Array.isArray(value) ? value : Object.values(value || {});
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state = () => host?.session().state || {};
  const supply = () => state().logistics || {};
  const industry = () => state().industry || {};
  const commerce = () => state().commerce || {};
  const live = () => !window.RIM_OFFLINE;
  const staff = () => Boolean(industry().staff || supply().staff);
  const shops = () => rows(commerce().shops).filter(x => x.canPropose && x.id !== 'cis_common');
  const shop = side => shops().find(x => x.side === side);
  const manage = side => live() && Boolean(shop(side));
  function shipName(row){
    const id=typeof row==='string'?row:row?.id;
    const match=/^supply:(republic|cis):(ordinary|dedicated)(?::(\d+))?/.exec(id||'');
    const side=match?.[1]||row?.side,kind=match?.[2]||row?.kind;
    return row?.title||row?.name||({dedicated:'Адресный снабженец',ordinary:'Обычный снабженец'}[kind]||'Снабженец')+
      (match?.[3]?' №'+match[3]:'')+(side?' · '+sideName(side):'');
  }
  const positionName=(id, fallback)=>{
    if(!id)return 'Не подтверждён';
    const part=String(id).match(/:(?:ground|orbit|dock):(\d+)$/);
    return fallback+(part?' №'+part[1]:'');
  };
  const registry=id=>staff()&&id?'<details><summary>Номер в реестре</summary>'+note(id)+'</details>':'';
  const title = row => row?.title || row?.name || (row?.id?.startsWith('supply:')?shipName(row):row?.id) || '—';
  const hubName = row => row?'Ремонтный хаб · '+name(row.planet):'Не подтверждён';
  const world = id => rows(state().planets).find(x => x.id === id);
  const name = id => world(id)?.name || 'Мир не указан';
  const sideName = side => ({republic:'Республика',cis:'КНС',neutral:'Независимый мир'}[side] || side || '—');
  const n = value => value == null || !Number.isFinite(Number(value)) ? '—' : Number(value).toLocaleString('ru-RU',{maximumFractionDigits:2});
  const mskTime=new Intl.DateTimeFormat('ru-RU',{timeZone:'Europe/Moscow',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'});
  const voyageTime=t=>Number.isFinite(Date.parse(t))?mskTime.format(new Date(t))+' МСК':null;
  const date = value => voyageTime(value) || '—';
  const listIds = value => [...new Set(String(value || '').split(/[,;\s]+/).filter(Boolean))];
  const statusNames = {ready:'Готов',working:'Работает',queued:'В очереди',paused:'Пауза',completed:'Завершён',cancelled:'Закрыт',
    lost:'Утрачен',destroyed:'Уничтожен',damaged:'Повреждён',absent:'Не построен',building:'Строится',repairing:'Ремонтируется',
    scheduled:'Запланирован',loading:'Погрузка',outbound:'В пути к получателю',unloading:'Разгрузка',returning:'Возвращается',waiting:'Ожидает условий',hub_unloading:'Разгрузка в исходном порту',repair:'В ремонте',
    forming:'Формируется',preparing:'Подготавливается',charging:'Заряжается',transit:'Перебрасывается',unfinished:'Не завершён',
    open:'Голосование открыто',closed:'Голосование завершено',executed:'Покупка подтверждена'};
  const consumables = {ammo:'Боекомплект',energy:'Энергоячейки / горючее',droid_repair:'Полевой ремонт дроидов',
    engineering:'Инженерный комплект',relay:'Полевой ретранслятор',evacuation:'Эвакуационное оснащение'};
  const badge = value => '<span class="tag">' + esc(statusNames[value] || value || '—') + '</span>';
  const note = value => '<p class="line-hint">' + esc(value) + '</p>';
  const facts = pairs => '<dl class="resource-facts">' + pairs.map(([key,value]) => '<div><dt>' + esc(key) + '</dt><dd>' + esc(value) + '</dd></div>').join('') + '</dl>';
  const button = (label, action, attrs = {}) => !live() ? '' : '<button type="button" class="btn-lite" data-resources="' + esc(action) + '" ' + Object.entries(attrs).map(([k,v]) => 'data-' + k + '="' + esc(v) + '"').join(' ') + '>' + esc(label) + '</button>';
  const input = (key,label,value='',type='text',extra='') => '<label class="field"><span>' + esc(label) + '</span><input name="' + esc(key) + '" type="' + type + '" value="' + esc(value) + '" ' + extra + '></label>';
  const area = (key,label,value='',extra='') => '<label class="field"><span>' + esc(label) + '</span><textarea name="' + esc(key) + '" ' + extra + '>' + esc(value) + '</textarea></label>';
  const optionList = (options,value='') => options.map(([id,text,disabled]) => '<option value="' + esc(id) + '"' + (String(id) === String(value) ? ' selected' : '') + (disabled?' disabled':'')+'>' + esc(text) + '</option>').join('');
  const select = (key,label,options,value='',extra='') => '<label class="field"><span>' + esc(label) + '</span><select name="' + esc(key) + '" ' + extra + '>' + optionList(options,value) + '</select></label>';
  const check = (key,label,checked=false,value='1') => '<label class="check"><input type="checkbox" name="' + esc(key) + '" value="' + esc(value) + '"' + (checked ? ' checked' : '') + '> ' + esc(label) + '</label>';
  const panel = (heading,body) => '<section class="panel resource-panel"><h2>' + esc(heading) + '</h2>' + body + '</section>';
  const grid = body => '<div class="resource-grid">' + body + '</div>';
  const empty = text => '<div class="resource-empty">' + esc(text) + '</div>';
  const required = (value,label) => {const result=String(value || '').trim();if (!result) throw new Error('Заполните поле «'+label+'».');return result;};
  const num = (value,label) => {if (value==='' || !Number.isFinite(Number(value)) || Number(value)<0) throw new Error(label+': нужно неотрицательное число.');return Number(value);};
  const known = (values,id,label) => {const result=rows(values).find(x=>x.id===id);if(!result)throw new Error('Выберите существующую запись: '+label+'.');return result;};
  const catalog = () => Object.entries({...supply().catalog,...industry().catalog,...(state().reserve?.catalog || {})}).map(([id,row])=>({id,...row}));
  const isSku = id => /^(economy_|supply_(transport|replace|repair|relocate)$|engineer_regiment$|backup_power$|repair_hub$|repair_dock$|reserve_)/.test(id || '');
  const sidesFor = id => shops().filter(store => catalog().some(x=>x.id===id && (x.prices?.[store.side]!=null || x.prices?.formula)));
  const worldsFor = side => rows(state().planets).filter(x=>x.owner===side).map(x=>[x.id,title(x)]);
  function purchasePlanet(side,key,label,preferred,reasonFor=()=>null) {
    const own=worldsFor(side);
    const options=own.map(([id,text])=>{
      const reason=reasonFor(id);
      return [id,reason?text+' · '+reason:text,Boolean(reason)];
    });
    const eligible=options.filter(([, ,blocked])=>!blocked);
    const selected=eligible.some(([id])=>id===preferred)?preferred:!preferred&&eligible.length===1?eligible[0][0]:'';
    const p=world(preferred);
    const explanation=p&&!selected?note(p.name+' · '+(p.owner!==side?'для этой покупки нужен мир под контролем вашей стороны':reasonFor(p.id))+'.'):'';
    return {id:selected,html:select(key,label,[['','Выберите планету'],...options],selected,'required')+explanation};
  }
  const choose = (options,value) => options.some(x=>x[0]===value) ? value : options[0]?.[0] || '';
  const transferShips = (side,planet) => rows(supply().ships).filter(x=>x.side===side && x.health>0 && x.status==='ready' && !x.voyage && !x.cargo && x.location && x.location!==supply().hubs?.[side]?.planet && (!planet || x.location===planet));
  const consumers = (side,planet) => {
    const records=[...rows(industry().consumers),...rows(state().installations?.objects),...rows(state().installations?.sites),...rows(state().installations?.docks),
      ...rows(state().planets).map(x=>({id:'income:'+x.id,planet:x.id,side:x.owner,title:'Доходный узел · '+title(x)}))];
    return records.filter((x,i,all)=>x.side===side && x.planet===planet && all.findIndex(y=>y.id===x.id)===i).map(x=>[x.id,title(x)]);
  };

  function stockCard(pid,q) {
    const econ=rows(industry().economies).find(x=>x.planet===pid),free=Number(q.free)||0;
    const tone=!q.known?'unknown':free<=0?'empty':free<20?'low':'ready';
    const facility=supply().facilities?.[pid],power=rows(industry().consumers).find(x=>x.id==='cargo:'+pid);
    let actions=staff()?button('Подтвердить остаток','stock',{planet:pid}):'';
    return '<article class="resource-card resource-stock '+tone+'"><div class="resource-heading"><h3>'+esc(name(pid))+'</h3>'+badge(q.known?'Подтверждённый запас':'Нужны фактические данные')+'</div><div class="resource-q">'+esc(n(q.free))+' <span>ЕС · свободный Q</span></div><div class="resource-meter" role="img" aria-label="Свободный запас '+esc(n(q.free))+' из '+esc(n(q.capacity))+'"><span style="width:'+Math.max(0,Math.min(100,free/Math.max(1,Number(q.capacity)||100)*100))+'%"></span></div>'+facts([
      ['Физически на складе',n(q.physical)+' / '+n(q.capacity)+' ЕС'],['Зарезервировано на работы',n(q.reservedTotal)+' ЕС'],['Ожидается в реальных рейсах',n(q.incomingTotal)+' ЕС'],
      ['Скорость наземной работы',econ?'×'+n(econ.workMultiplier):'По подтверждённому Q'],['Свободная вместимость',n(q.availableCapacity)+' ЕС'],['Порт',facility?.known?(facility.port?'Работает':'Не работает'):'Не подтверждён'],['Питание порта',power?.powerAvailable?'Есть':power?'Нет':'Не подтверждено']])+((q.quarantinedCapacity || 0)>0?note('Бывшие запасы под проверкой: '+n(q.quarantinedCapacity)+' ЕС.'): '')+(actions?'<div class="btn-row">'+actions+'</div>':'')+'</article>';
  }
  function economyCard(econ) {
    const side=world(econ.planet)?.owner,modules=rows(econ.modules),level=Number(econ.level)||0;
    let actions='';
    if(manage(side)) {
      const damaged=modules.find(x=>['damaged','destroyed'].includes(x.damageClass));
      if(damaged)actions+=button(damaged.damageClass==='destroyed'?'Смета восстановления':'Смета ремонта','buy',{sku:damaged.damageClass==='destroyed'?'economy_rebuild':'economy_repair',side,planet:econ.planet,module:damaged.id});
      else if(level<2)actions+=button('План проекта E'+(level+1),'buy',{sku:'economy_e'+(level+1),side,planet:econ.planet});
    }
    return '<article class="resource-card"><div class="resource-heading"><h3>'+esc(name(econ.planet))+'</h3><span class="resource-level">E'+level+'</span></div>'+facts([
      ['Фактический доход',n(econ.currentIncome)+' ОР / сутки'],['Действующая добавка E',n(econ.addition)+' ОР'],['Прирост текущей выплаты',n(econ.currentMarginalIncome)+' ОР'],['Следующий предельный прирост',n(econ.nextMarginalIncome)+' ОР при текущей стабильности']])+modules.map(module=>'<div class="resource-module"><strong>E'+esc(module.level)+' · '+esc(module.title)+'</strong>'+badge(module.damageClass==='intact'?module.status:module.damageClass)+note('Готовность '+n((module.workProgress||0)*100)+'%')+(staff() && module.status!=='absent'?button('Фактический ущерб','module-damage',{id:module.id}):'')+'</div>').join('')+(actions?'<div class="btn-row">'+actions+'</div>':'')+'</article>';
  }
  function jobName(job) {
    return job.spec?.title || rows(commerce().orders).find(row=>row.id===job.id)?.title ||
      catalog().find(row=>row.id===(job.sku||job.kind))?.title || 'Работа по обеспечению';
  }
  function jobCard(job) {
    const spec=job.spec || {},done=Number(job.workSeconds)||0,total=Number(job.requiredSeconds)||0;
    const entries=[['Планета',name(job.planet || spec.planet)],['Базовая работа',n(done/3600)+' / '+n(total/3600)+' ч'],['Текущая скорость','×'+n(job.workRate)],['Реально отработано',n(job.actualWorkSeconds/3600)+' ч'],['Израсходовано',n(job.materialsConsumed)+' ЕС'],['Остаток резерва',n(job.reservedMaterial)+' ЕС']];
    if(job.price!=null)entries.push(['Оплаченная смета',n(job.price)+' ОР']);
    if(job.conditionalCompletionAt)entries.push(['Условная готовность',date(job.conditionalCompletionAt)]);
    if(job.completedAt)entries.push(['Фактическое завершение',date(job.completedAt)]);
    return '<article class="resource-card"><div class="resource-heading"><h3>'+esc(jobName(job))+'</h3>'+badge(job.status)+'</div><progress max="100" value="'+(total?Math.min(100,done/total*100):0)+'" aria-label="Зачтённые рабочие часы"></progress>'+facts(entries)+(job.pauseReason?'<p class="resource-pause">'+esc(job.pauseReason)+'</p>':'')+(job.estimateCondition?note(job.estimateCondition):'')+'</article>';
  }
  function shipCard(ship) {
    let actions='';
    if(manage(ship.side) && supply().hubs?.[ship.side]?.purchase && transferShips(ship.side).some(x=>x.id===ship.id))actions+=button('Перенос на действующий хаб','hub-transfer',{side:ship.side,ship:ship.id});
    if(manage(ship.side) && ship.kind==='dedicated' && ship.status==='ready')actions+=button('Постоянный адрес','target',{id:ship.id});
    if(manage(ship.side) && ship.health>0 && ship.health<ship.maxHealth)actions+=button('Смета ремонта','buy',{sku:'supply_repair',side:ship.side,ship:ship.id});
    if(manage(ship.side) && ship.health===0 && ship.kind==='ordinary')actions+=button('Смета замены','buy',{sku:'supply_replace',side:ship.side,ship:ship.id});
    if(staff() && ship.health>0)actions+=button('Подтвердить ущерб','ship-damage',{id:ship.id});
    return '<article class="resource-card"><div class="resource-heading"><h3>'+esc(shipName(ship))+'</h3>'+badge(ship.status)+'</div>'+registry(ship.id)+facts([
      ['Сторона',sideName(ship.side)],['Прочность борта',n(ship.health)+' / '+n(ship.maxHealth)],[ship.inTransit?'Последний подтверждённый узел':'Фактическое положение',name(ship.location)],['Груз на борту',n(ship.cargo)+' / '+n(ship.capacity)+' ЕС'],['Назначенный адрес',ship.target?name(ship.target):ship.kind==='dedicated'?'Не назначен':'По плану волны']])+(actions?'<div class="btn-row">'+actions+'</div>':'')+'</article>';
  }
  const endedVoyage=v=>['completed','cancelled','lost'].includes(v.status);
  function voyageCard(v) {
    const route=Array.isArray(v.route)?v.route:[];
    const source=name(v.source||route[0]), target=name(v.target||route.at(-1));
    const oneWay=v.purpose==='hub_relocation';
    const vessel=shipName(supply().ships?.[v.ship]||rows(supply().ships).find(x=>x.id===v.ship)||v.ship);
    const load=[['Запланировано',v.amount],['Погружено',v.loaded],['Доставлено',v.delivered]];
    if(v.returned>0)load.push(['Возвращено на склад',v.returned]);
    const cargo=load.map(([label,amount])=>[label,amount==null?'Нет данных':n(amount)+' ЕС']);
    const timeline=(items)=>items.map(([label,t])=>[label,voyageTime(t)]).filter(([,t])=>t);
    const actual=timeline([['Погрузка',v.actualLoadAt],['Отправление',v.actualDepartAt],['Прибытие к получателю',v.actualArrivalAt],
      ['Разгрузка у получателя',v.unloadedAt],[oneWay?'Перенос завершён':'Возврат борта',oneWay?v.completedAt:v.actualReturnAt],
      ['Отмена',v.cancelledAt],['Потеря борта',v.lostAt]]);
    const planned=timeline([['Отправление',v.departAt],['Окончание разгрузки',v.expectedAt],['Возврат борта',oneWay?null:v.returnAt]]);
    const nextLabel={scheduled:'Погрузка по плану',loading:'Отправление по плану',outbound:'Следующий узел по плану',
      unloading:'Окончание разгрузки по плану',returning:'Следующий узел на обратном пути',hub_unloading:'Разгрузка в исходном порту по плану'}[v.status];
    const next=nextLabel&&voyageTime(v.nextAt);
    const warning=v.pauseReason||v.waitReason||v.undeliveredReason||v.reason;
    const kind=oneWay?'Перенос на новый хаб':vessel;
    return '<article class="resource-voyage"><header><div><h3>'+esc(kind)+'</h3>'+(oneWay?note(vessel):'')+'</div>'+
      '<span class="voyage-status" data-status="'+esc(v.status)+'">'+esc(v.status==='cancelled'?'Отменён':statusNames[v.status]||'Состояние не подтверждено')+'</span></header>'+
      '<dl class="voyage-ports"><div><dt>Откуда</dt><dd>'+esc(source)+'</dd></div><div><dt>Куда</dt><dd>'+esc(target)+'</dd></div></dl>'+
      '<div class="voyage-cargo">'+facts(cargo)+'</div>'+(next?note(nextLabel+' · '+next):'')+(warning?'<p class="resource-pause">'+esc(warning)+'</p>':'')+
      '<details class="voyage-detail"><summary>Маршрут и сроки</summary>'+
      (route.length?note(route.map(name).join(' → ')):note('Промежуточные узлы не указаны.'))+
      (actual.length?'<h4>Подтверждённые события</h4>'+facts(actual):note('Подтверждённых событий рейса пока нет.'))+
      (planned.length?'<h4>Первоначальный план</h4>'+facts(planned):'')+'</details></article>';
  }
  function voyages() {
    const records=rows(supply().voyages);
    const active=records.filter(v=>!endedVoyage(v)).sort((a,b)=>
      String(a.nextAt||a.loadAt||'').localeCompare(String(b.nextAt||b.loadAt||'')));
    const archive=records.filter(endedVoyage).sort((a,b)=>
      String(b.completedAt||b.cancelledAt||b.lostAt||b.loadAt||'').localeCompare(String(a.completedAt||a.cancelledAt||a.lostAt||a.loadAt||'')));
    let body=active.length?'<div class="voyage-list">'+active.map(voyageCard).join('')+'</div>':empty('Запланированных и действующих рейсов пока нет. После назначения рейса здесь появятся его борт, маршрут и груз.');
    if(archive.length)body+='<details class="voyage-archive"><summary>Архив рейсов · '+archive.length+'</summary><div class="voyage-list">'+archive.map(voyageCard).join('')+'</div></details>';
    return body;
  }
  function supportCards(pid) {
    const selected=x=>!pid || x.planet===pid;
    const engineers=rows(industry().engineers).filter(selected).map(row=>'<article class="resource-card"><div class="resource-heading"><h3>Инженерный полк</h3>'+badge(row.status)+'</div>'+registry(row.id)+facts([['Положение',name(row.planet)],['Назначенная работа',row.assignedJob?jobName(rows(industry().jobs).find(x=>x.id===row.assignedJob)||{}):'Не назначена'],['Доступность',row.available && row.operational?'Доступен':'Не готов']])+(manage(row.side) && row.status==='ready'?'<div class="btn-row">'+button('Назначить наземную работу','engineer',{id:row.id})+button('Реальная переброска','engineer-move',{id:row.id})+'</div>':'')+(staff() && row.status==='transit'?button('Подтвердить прибытие','engineer-arrive',{id:row.id}):'')+'</article>');
    const blocks=rows(industry().powerBlocks).filter(selected).map(row=>'<article class="resource-card"><div class="resource-heading"><h3>Резервный энергоблок</h3>'+badge(row.status)+'</div>'+registry(row.id)+facts([['Место',name(row.planet)],['Один потребитель',row.consumer?(consumers(row.side,row.planet).find(([id])=>id===row.consumer)?.[1]||'Назначен, название не раскрыто'):'Не назначен'],['Остаток автономии',n(row.chargeSeconds/3600)+' ч'],['Полная зарядка',row.fullyCharged?'Завершена':'Не завершена']])+(manage(row.side)?'<div class="btn-row">'+button('Назначить потребителя','power',{id:row.id})+(row.status==='ready' && !row.fullyCharged?button('Перезарядить: 10 ЕС / 12 ч','recharge',{id:row.id}):'')+'</div>':'')+'</article>');
    const hubs=rows(industry().hubs).filter(selected).map(row=>{const dock=rows(state().installations?.docks).find(x=>x.id===row.dock),ground=row.operational===true&&row.groundPositions?.length;
      const reasons=!row.dock?['Док не построен']:!row.passportConfirmed?['Паспорт дока не подтверждён']:!dock?['Условия приёма в этом обзоре не раскрыты']:[
        ...(!dock.safeApproach?['Подход не подтверждён']:[]),...(!dock.classes?.length?['Классы кораблей не подтверждены']:[]),
        ...(!(dock.working&&dock.accessible&&dock.controlled&&dock.supplied)?['Док не готов: проверьте доступ, контроль, снабжение и состояние']:[])];
      return '<article class="resource-card"><div class="resource-heading"><h3>Ремонтный хаб · '+esc(name(row.planet))+'</h3><span class="tag">'+(ground?'Наземный ремонт готов':'Наземный ремонт не готов')+'</span>' +'</div>'+registry(row.id)+facts([['Наземные позиции',(row.groundPositions||[]).map((id,i)=>positionName(id,'Ремонтная позиция')+(String(id).match(/:ground:\d+$/)?'':' №'+(i+1))).join(', ')||'Не подтверждены'],['Приём кораблей',reasons.length?reasons.join(' · '):'Паспорт и подход подтверждены; доступность проверяется для выбранного корабля'],['Подтверждённые доковые позиции',dock?.positions?.map((id,i)=>positionName(id,'Позиция')+(String(id).match(/:dock:\d+$/)?'':' №'+(i+1))).join(', ')||'Не раскрыты'],['Допустимые классы кораблей',dock?.classes?.length?dock.classes.join(', '):'Не подтверждены или не раскрыты']])+(staff()?button('Паспорт доков','hub',{id:row.id}):'')+(manage(row.side) && row.operational?button('Подготовить дополнительный док','buy',{sku:'repair_dock',side:row.side,planet:row.planet,hub:row.id}):'')+'</article>';});
    return [...engineers,...blocks,...hubs].join('');
  }
  function advisoryRecipients(budget) {
    const allowed = new Set(budget?.recipients || []);
    const groups = rows(commerce().recipients).filter(unit => unit.kind === 'group');
    const assets = rows(commerce().assets).filter(asset => asset.alive);
    return [...groups,...assets].filter(record => record.side === 'cis' && allowed.has(record.id)).map(record => [record.id,title(record)]);
  }
  function advisoryTemplates(sku) {
    const matches=rows(commerce().templates).filter(template => template.approved && template.sku === sku).map(template => [template.id,title(template)]);
    return matches.length ? matches : [['','Для этого расходника ещё нет утверждённого шаблона']];
  }
  function advisoryAssets(sku,recipient) {
    const available = rows(commerce().assets).filter(asset => asset.side === 'cis' && asset.alive && (asset.id === recipient || asset.recipient === recipient));
    if(sku === 'droid_repair'){
      const damaged=available.filter(asset => asset.kind === 'droid' && asset.damaged).map(asset => [asset.id,title(asset)]);
      return damaged.length ? damaged : [['','У получателя нет зарегистрированного повреждённого дроида']];
    }
    return [['','Не требуется'],...(sku === 'energy' ? available.map(asset => [asset.id,title(asset)]) : [])];
  }
  function pollCard(poll) {
    return '<article class="resource-card"><div class="resource-heading"><h3>'+esc(poll.title)+'</h3>'+badge(poll.status)+'</div>'+note('Совещательный выбор до '+date(poll.endsAt))+facts([['Получатель',poll.recipient||'Определяет KC'],['Предельный бюджет',poll.maxPrice!=null?n(poll.maxPrice)+' ОР':'Подтверждает KC при исполнении']])+'<div class="resource-votes">'+(poll.options||[]).map(sku=>'<div><span>'+esc(consumables[sku] || sku)+'</span><strong>'+esc(poll.counts?.[sku]||0)+'</strong>'+(poll.canVote?button(poll.ownVote===sku?'Ваш голос':'Голосовать','vote',{id:poll.id,sku}):'')+'</div>').join('')+'</div>'+note(poll.order?'Исполнен один заказ: '+poll.order:'Голос не списывает ОР. Итоговое решение и исполнение остаются за KC.')+(poll.canExecute?button('Подтвердить решение KC','execute',{id:poll.id}):'')+'</article>';
  }
  function catalogPanel() {
    if(!shops().length)return '';
    const body=shops().map(store=>'<h3>'+esc(sideName(store.side))+'</h3>'+grid(catalog().filter(row=>row.prices?.[store.side]!=null || row.prices?.formula).map(row=>'<article class="resource-card resource-catalog"><h4>'+esc(row.title)+'</h4><strong>'+esc(row.prices?.[store.side]!=null?n(row.prices[store.side])+' ОР':'По конкретному модулю / ведомости')+'</strong>'+note(row.hours!=null?n(row.hours)+' базовых часов':'Срок по подтверждённому повреждению')+button('Подготовить план','buy',{sku:row.id,side:store.side})+'</article>').join(''))).join('');
    return panel('Обеспечивающие и экономические закупки',note('Оплата проходит общий командирский план. Материалы, реальные исполнители и доставка определяют начало работ.')+body);
  }
  function reservePanel() {
    const data=state().reserve;if(!data||(!staff()&&state().access?.side!=='cis'))return '';
    const units=rows(data.families || data.armies || (data.family?{family:data.family}:{}));
    return panel('Резервная армия КНС',(units.length?grid(units.map(row=>'<article class="resource-card"><h3>'+esc(title(row))+'</h3>'+badge(row.status)+facts([['P / Pmax',n(row.power ?? row.currentPower ?? rows(state().formations?.units).find(x=>x.id===row.id)?.currentPower)+' / '+n(row.maxPower)],['H / Hmax',n(row.health)+' / '+n(row.maxHealth)],['Положение',name(row.planet || row.location)],['Семья',row.id]])+(row.pauseReason?note(row.pauseReason):'')+(manage('cis') && row.health>0 && row.health<row.maxHealth && !row.split?button('Смета пересборки','buy',{sku:'reserve_restore',side:'cis',planet:row.planet,family:row.id}):'')+'</article>').join('')):note('Активная или заказанная резервная семья не указана в разрешённом снимке.'))+(data.nextOrderAt?note('Следующий новый заказ не раньше '+date(data.nextOrderAt)): '')+(data.canConfirm?button('Проверить или обновить паспорт завода','reserve-factory'):'')+rows(data.factories).map(row=>'<article class="resource-card"><h3>'+esc(name(row.planet)+' · '+(world(row.planet)?.stages?.[row.stage]?.name||'Завод'))+'</h3>'+
       note(row.readyForProduction?'Производственная площадка готова':row.readinessReason||'Готовность производства не подтверждена')+
       (data.canConfirm?button('Открыть паспорт','reserve-factory',{factory:row.id}):'')+'</article>').join(''));
  }
  function render() {
    const q=Object.entries(supply().stocks || {}),economies=rows(industry().economies),jobs=rows(industry().jobs);
    let body='<div class="btn-row"><a class="btn accent" href="#resources" data-start-jump="supply-voyages">К рейсам</a><a class="btn-lite" href="#resources" data-start-jump="support-positions">К ремонтным узлам</a></div>'+panel('Снабжение и рабочие запасы',note('Свободный запас — то, что осталось после обязательного обеспечения и резервов. Поставка попадает на склад после разгрузки.')+(window.RIM_OFFLINE?note('Снимок для чтения. Запись и закупки доступны на работающем сайте после входа.'): '')+(q.length?grid(q.map(([pid,row])=>stockCard(pid,row)).join('')):empty('Точные запасы этой стороны пока недоступны.')));
    const hubs=rows(supply().hubs);
    if(hubs.length)body+=panel('Центральные штабы',grid(hubs.map(row=>'<article class="resource-card"><h3>'+esc(sideName(row.side))+' · '+esc(name(row.planet))+'</h3>'+facts([['Центральный остаток',n(row.stock?.free)+' ЕС'],['Вместимость',n(row.stock?.capacity)+' ЕС'],['Функция',row.active?'Действует':'Приостановлена']])+(staff()?button('Подтвердить штаб','supply-hub',{side:row.side}):'')+'</article>').join('')));
    const depots=rows(supply().depots).filter(row=>row.id!==supply().hubs?.[row.side]?.depot);
    if(depots.length)body+=panel('Остатки прежних центральных складов',grid(depots.map(row=>'<article class="resource-card resource-depot"><h3>'+esc(name(row.planet))+'</h3>'+registry(row.id)+facts([['Сторона',sideName(row.side)],['Свободный фактический остаток',n(row.free)+' ЕС'],['Вместимость',n(row.capacity)+' ЕС']])+(manage(row.side) && supply().hubs?.[row.side]?.purchase && transferShips(row.side,row.planet).length?button('Перевезти на действующий хаб','hub-transfer',{side:row.side,planet:row.planet}):'')+'</article>').join(''))+note('Остатки и корпуса сохраняют фактическое положение. После оплаченного переноса хаба они перемещаются отдельными реальными рейсами.'));
    body+='<details class="voyage-journal" id="supply-voyages"><summary>Рейсы и борта снабжения</summary>'+panel('Рейсы и разгрузки',voyages())+panel('Борта снабжения',rows(supply().ships).length?grid(rows(supply().ships).map(shipCard).join('')):empty('Борта не подтверждены.'))+'</details>';
    body+=panel('Экономическое развитие',economies.length?grid(economies.map(economyCard).join('')):empty('Экономические модули ещё не подтверждены.'));
    body+=panel('Фактические рабочие очереди',jobs.length?grid(jobs.map(jobCard).join('')):empty('Действующих оплаченных работ нет.'));
    const support=supportCards();body+='<div id="support-positions">'+panel('Инженеры, питание и ремонтные позиции',(support?grid(support):empty('Обеспечивающее оборудование не зарегистрировано.'))+(staff()?button('Паспорт потребителя питания','consumer'):'')+note('Один блок питает один действующий потребитель. На непрерывный отказ сети доступно не более 24 часов; смена блока не открывает новый цикл.'))+'</div>';
    body+=reservePanel()+catalogPanel();
    const governance=state().governance || {};
    if(rows(governance.polls).length || governance.canOpen)body+='<div id="start-field-vote">'+panel('Совещательный выбор расходника КНС',(governance.canOpen?button('Предложить расходники участникам','poll-open'):'')+grid(rows(governance.polls).map(pollCard).join('')) )+'</div>';
    return '<div class="resources-screen">'+body+'</div>';
  }
  function planet(pid) {
    const q=supply().stocks?.[pid],econ=rows(industry().economies).find(x=>x.planet===pid),jobs=rows(industry().jobs).filter(x=>(x.planet || x.spec?.planet)===pid);
    if(!q && !econ && !jobs.length)return '';
    return '<section class="resource-planet"><h3>Запас, экономика и действующие работы</h3>'+grid((q?stockCard(pid,q):'')+(econ?economyCard(econ):'')+jobs.map(jobCard).join('')+supportCards(pid))+'</section>';
  }
  function purchaseCadenceBlock() {
    return state().ended||state().campaignInfo?.archived||state().cadence?.status==='closed'
      ?'Кампания завершена или находится в архиве. Покупки закрыты.':'';
  }

  function form(heading,kind,id,body,attrs={},submit='Подтвердить',blocked=false) {
    pending=null;
    host.modal(heading,'<form class="fields resource-form" data-resources-form="'+esc(kind)+'" data-id="'+esc(id||'')+'" data-version="'+esc(host.session().version)+'" data-access="'+esc(host.accessKey?.()||'')+'" '+Object.entries(attrs).map(([k,v])=>'data-'+k+'="'+esc(v)+'"').join(' ')+'>'+body+'<div class="errorbox" role="alert"></div><button type="submit" class="btn primary"'+(blocked?' disabled':'')+'>'+esc(submit)+'</button></form>','Снабжение и экономика');
  }
  const eProject=sku=>sku==='economy_e1'||sku==='economy_e2';
  function showPurchase(sku,side,values={}) {
    if(!isSku(sku) || !manage(side))return false;
    const info=catalog().find(x=>x.id===sku) || rows(shop(side)?.catalog).find(x=>x.id===sku);if(!info)return false;
    let body=''; const missing=[];
    const base=info.prices?.[side];
    body+=note(base!=null?'Базовая цена: '+n(base)+' ОР. Проверка сметы ничего не списывает.':'Цена зависит от выбранного объекта. Смета покажет точную сумму до сохранения.');
    if(sku.startsWith('supply_')) {
      const hub=supply().hubs?.[side];
      if(['supply_transport','supply_relocate'].includes(sku)){
        const restriction=pid=>{
          if(pid===hub?.planet)return 'действующий центральный хаб';
          if(sku==='supply_transport'&&world(pid)?.control==='contested')return 'для адресного транспорта нужен полный контроль';
          if(sku==='supply_transport'&&rows(supply().ships).some(s=>s.side===side&&s.kind==='dedicated'&&s.health>0&&s.target===pid))return 'адресный борт уже назначен';
          return null;
        };
        const target=purchasePlanet(side,'target','Планета назначения',values.target??values.planet??host.selectedPlanet?.(),
          restriction);
        body+=target.html+note('Для назначения выберите свой мир вне действующего хаба.');
        if(!worldsFor(side).some(([pid])=>!restriction(pid)))missing.push('Нет подходящего мира назначения. У каждого недоступного мира указана причина.');
      }
      if(sku==='supply_transport')body+=facts([['Отправитель: центральный хаб',name(hub?.planet)]])+note('Обслуживание: 1 ОР авансом за каждые активные 24 часа, отдельно от цены покупки.')+check('maintenanceAccepted','Подтверждаю обязательную предоплату за обслуживание',Boolean(values.maintenanceAccepted));
      if(sku==='supply_replace')body+=note('Система выберет утраченный обычный снабженец со свободным штатным местом.');
      if(sku==='supply_repair'){
        const damaged=rows(supply().ships).filter(x=>x.side===side&&x.health>0&&x.health<x.maxHealth&&!x.voyage);
        const location=rows(supply().ships).find(x=>x.id===values.ship)?.location;
        const target=purchasePlanet(side,'planet','Планета ремонта',values.planet??location??host.selectedPlanet?.(),
          pid=>damaged.some(ship=>ship.location===pid)?null:'нет повреждённого снабженца вне рейса');
        body+=target.html+note('Система подберёт собственный повреждённый борт и подходящий свободный док.');
        if(!worldsFor(side).some(([pid])=>damaged.some(x=>x.location===pid)))missing.push('Нет подтверждённых повреждённых снабженцев вне рейса на своей планете. Ремонт появится после прибытия и подтверждения повреждения.');
      }
    } else {
      const target=purchasePlanet(side,'planet','Планета',values.planet??host.selectedPlanet?.());
      const pid=target.id;
      const project=eProject(sku),economic=rows(industry().economies).find(r=>r.planet===pid);
      if(!pid)missing.push(worldsFor(side).length?'Выберите свою планету для проверки условий.':'Нет доступной своей планеты для этой закупки.');
      if(sku==='economy_e2'){
        body+=note('E2 требует завершённый исправный E1 на той же планете.');
        const e1=rows(economic?.modules).find(x=>Number(x.level)===1);
        if(e1&&(e1.status!=='ready'||e1.damageClass!=='intact'||e1.operational!==true))missing.push('Сначала постройте или восстановите E1 на выбранной планете.');
      }
      const targetModule=project&&rows(economic?.modules).find(x=>Number(x.level)===Number(sku.at(-1)));
      if(targetModule&&targetModule.status!=='absent')missing.push('Этот модуль уже учтён. Для повреждённого модуля используйте ремонт или восстановление.');
      body+=target.html;
      if(pid) body+=note('Наземная площадка утверждается автоматически. Сайт проверит доступ, питание, бригаду и доставку.');
      if(['economy_repair','economy_rebuild'].includes(sku)){
        const modules=rows(economic?.modules).filter(x=>x.damageClass===(sku==='economy_repair'?'damaged':'destroyed'));
        if(modules.length)body+=select('moduleId','Какой модуль восстановить',modules.map(x=>[x.id,'E'+x.level+' · '+x.title]),values.moduleId||values.module,'required');
        else missing.push(sku==='economy_repair'?'На выбранной планете нет подтверждённых повреждённых экономических модулей.':'На выбранной планете нет подтверждённых уничтоженных экономических модулей.');
      }
      if(sku==='backup_power'){
        const targets=consumers(side,pid);
        if(targets.length)body+=select('consumer','Куда подавать резервное питание',targets,values.consumer,'required');
        else{
          missing.push('Нет подтверждённого потребителя на выбранной планете.');
          if(staff())body+=button('Открыть паспорт потребителя','consumer',{side,planet:pid});
        }
        body+=note('Первая подготовка включает зарядку: 10 ЕС и 24 часа действующего основного питания.');
      }
      if(sku==='repair_hub')body+=note('Строительство: 24 базовых часа на поверхности, 48 рабочих часов на орбите.');
      if(sku==='repair_dock'){
        const hubs=rows(industry().hubs).filter(x=>x.side===side&&x.planet===pid&&x.operational===true);
        const hubId=choose(hubs.map(x=>[x.id,hubName(x)]),values.hub),hub=hubs.find(x=>x.id===hubId);
        if(hub){
          body+=select('hub','Работающий ремонтный хаб',hubs.map(x=>[x.id,hubName(x)]),hubId,'required');
          body+=note('После завершения новый док появляется в ремонтных позициях хаба. Не более трёх орбитальных позиций на хаб.');
          if(!hub.passportConfirmed){
            body+=note('Орбитальная сборка ждёт подтверждённый паспорт дока: зону, классы судов, безопасный подход и питание.');
            if(staff())body+=button('Открыть паспорт дока','hub',{id:hub.id});
          }
          const dock=rows(state().installations?.docks).find(d=>d.id===hub.dock);
          if((dock?.positions||[]).length>=3)missing.push('В этом хабе уже три орбитальные доковые позиции.');
        }else missing.push('На выбранной планете нет собственного действующего ремонтного хаба. Сначала подготовьте покупку ремонтного хаба.');
      }
      if(sku==='repair_dock'&&!rows(industry().hubs).some(x=>x.side===side&&x.planet===pid&&x.operational===true))body+=button('Открыть покупку ремонтного хаба','buy',{sku:'repair_hub',side,planet:pid});
      if(pid&&/^(economy_|repair_hub$|repair_dock$|engineer_regiment$|backup_power$)/.test(sku)
        &&Array.isArray(commerce().routes)&&!rows(commerce().routes).some(r=>r.side===side&&r.destination===pid&&r.available&&r.transport)){
        body+=note('Не виден подтверждённый маршрут материалов к выбранной планете. Для сметы ведущий подтверждает рабочий путь и транспорт.');
        if(staff())body+='<button type="button" class="btn-lite" data-commerce="config" data-id="route">Открыть учёт маршрутов</button>';
      }
      if(pid&&sku==='reserve_army'){
        const factories=rows(state().reserve?.factories).filter(x=>x.side===side&&x.planet===pid);
        const factoryName=x=>world(pid)?.stages?.[x.stage]?.name||x.title||'Завод';
        const options=factories.map(x=>[x.id,factoryName(x)+(x.readyForProduction===false?' · '+(x.readinessReason||'не готов к производству'):''),x.readyForProduction===false]);
        const available=options.filter(([, ,blocked])=>!blocked);
        body+=select('factory','Завод',[['','Выберите завод'],...options],available.some(([id])=>id===values.factory)?values.factory:available.length===1?available[0][0]:'','required');
        if(!available.length)missing.push('На выбранной планете нет подтверждённого готового завода для производства резервной армии.');
      }
      if(pid&&sku==='reserve_restore'){
        const hubRows=rows(industry().hubs).filter(x=>x.side===side && x.planet===pid && x.operational),hubId=choose(hubRows.map(x=>[x.id,title(x)]),values.hub),hubRow=hubRows.find(x=>x.id===hubId);
        const families=rows(state().reserve?.families).filter(x=>x.planet===pid&&x.health>0&&!x.split);
        const positions=hubRow?.groundPositions||[];
        if(!families.length)missing.push('На планете нет уцелевшей неразделённой резервной армии для восстановления.');
        if(!positions.length)missing.push('На планете нет действующего ремонтного хаба с подтверждённой наземной позицией.');
        body+=select('family','Какую резервную армию восстановить',families.map(x=>[x.id,title(x)]),values.family,'required')+select('hub','Наземный ремонтный хаб',hubRows.map(x=>[x.id,hubName(x)]),hubId,'required')+select('groundPosition','Место ремонта',positions.map((x,i)=>[x,'Наземная позиция №'+(i+1)]),values.groundPosition,'required');
      }
    }
    const blocker=purchaseCadenceBlock();
    if(blocker)body+=note(blocker);
    else if(state().cadence&&state().cadence.status!=='active')body+=note('До старта можно проверить смету и сохранить черновик. Голосование откроется после активации кампании.');
    body+=missing.map(note).join('');
    form(info.title,'purchase',sku,body,{side},'Проверить цену и состав',Boolean(blocker||missing.length));return true;
  }
  function purchaseAction(formElement,values) {
    const sku=formElement.dataset.id,side=formElement.dataset.side; if(!manage(side))throw new Error('Право командирской покупки изменилось.');
    const item={sku,side,shop:shop(side).id};
    for(const key of ['planet','moduleId','consumer','hub','target','factory','groundPosition','family'])if(values[key])item[key]=values[key];
    if(values.route){const route=known(commerce().routes,values.route,'маршрут');item.route=route.id;item.source=route.source;}
    if(sku==='supply_transport'){
      if(values.maintenanceAccepted!=='1')throw new Error('Подтвердите 1 ОР авансом за каждые активные 24 часа.');
      item.maintenanceAccepted=true;
    }
    return {type:'commerce_plan',side,items:[item]};
  }
  async function preview(action) {
    const token=host.accessKey?.(),version=host.session().version,old=new Set(rows(commerce().plans).map(x=>x.id));pending=null;
    const response=await host.fetch('/api/preview',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':host.session().csrf||''},body:JSON.stringify({action,version})});
    if(token!==host.accessKey?.() || version!==host.session().version || !manage(action.side))throw new Error('Доступ или состояние изменились. Проверьте план заново.');
    const plan=rows(response.state?.commerce?.plans).find(x=>!old.has(x.id));if(!plan)throw new Error('Сервер не вернул проверенную смету.');
    pending={action,token,version};host.modal('Проверенная смета',grid((plan.items||[]).map(row=>'<article class="resource-card"><h3>'+esc(row.title)+'</h3>'+facts([['Полная цена',n(row.price)+' ОР'],['Базовые часы',n(row.durationHours)],...(row.sku==='supply_transport'?[['Отправитель: центральный хаб',name(row.jobSpec?.planet||row.planet)],['Планета назначения',name(row.jobSpec?.target)],['Обслуживание','1 ОР авансом за каждые активные 24 часа, отдельно от покупки']]:[['Мир',name(row.planet)]])])+'</article>').join(''))+note('Всего '+n(plan.total)+' ОР. План поступит на установленное командирское голосование.')+'<div class="errorbox" role="alert"></div>'+button('Сохранить план для голосования','commit'),'Проверка сервера');
  }
  function actionForm(action,data) {
    let body='',record;
    if(['stock','facility'].includes(action)) {
      record=supply().stocks?.[data.planet] || {};body=note(name(data.planet));
      if(action==='stock')body+=input('free','Подтверждённый свободный остаток, ЕС',record.free??'','number','required min="0" max="100" step="any"');
      else {const flags=supply().facilities?.[data.planet]||{};for(const [key,label] of [['port','Порт'],['warehouse','Склад'],['powered','Необходимое питание'],['orbit','Безопасная орбита'],['controlled','Собственный контроль']])body+=check(key,label,flags[key]===true);}
    } else if(action==='supply-hub') {record=supply().hubs?.[data.side]||{};body=select('planet','Существующий центральный штаб',worldsFor(data.side),record.planet,'required')+input('free','Фактический центральный остаток',record.stock?.free??'','number','required min="0" max="200" step="any"');}
    else if(action==='hub-transfer') {
      if(!manage(data.side))return;
      record=supply().hubs?.[data.side];if(!record?.purchase)return;
      const candidates=transferShips(data.side,data.planet).sort((a,b)=>a.id.localeCompare(b.id));
      const first=candidates.find(x=>x.id===data.ship)||candidates[0];
      if(!first){host.modal('Перенос запасов',note('Нет подтверждённого свободного борта.'),'Снабжение');return;}
      const origin=rows(supply().depots).find(x=>x.side===data.side&&x.planet===first.location&&x.known);
      const amount=Math.max(0,Math.min(origin?.free??0,first.capacity,record.stock?.availableCapacity??0));
      body=note('Перенос · '+name(first.location)+' → '+name(record.planet))+note('Запланировано '+n(amount)+' ЕС. Система выбрала свободный транспорт; груз поступит на склад после разгрузки.')
        +'<input type="hidden" name="ship" value="'+esc(first.id)+'"><input type="hidden" name="amount" value="'+esc(amount)+'">';
    }
    else if(action==='hub') {record=known(industry().hubs,data.id,'хаб');const passport=record.passport || rows(state().installations?.docks).find(x=>x.id===record.dock)||{};body=area('classes','Подтверждённые допустимые классы кораблей',(passport.classes||[]).join(', '),'required')+input('zone','Фактическая зона доков',passport.zone||'','text','required')+check('safeApproach','Подход реально безопасен',passport.safeApproach===true);}
    else if(action==='consumer')body=input('id','ID действительного потребителя','','text','required')+select('planet','Планета',rows(state().planets).map(x=>[x.id,title(x)]),'','required')+select('side','Сторона',[['republic','Республика'],['cis','КНС']])+check('mainPowered','Основная сеть действует')+check('functional','Потребитель исправен и не подавлен')+check('running','Потребитель реально используется');
    else if(action==='engineer') {record=known(industry().engineers,data.id,'полк');body=select('job','Одна наземная работа',[['','Снять назначение'],...rows(industry().jobs).filter(x=>x.side===record.side && (x.planet||x.spec?.planet)===record.planet && x.allowEngineer && !['completed','cancelled','lost'].includes(x.status)).map(x=>[x.id,x.spec?.title||x.id])],record.assignedJob);}
    else if(action==='engineer-move') {record=known(industry().engineers,data.id,'полк');body=select('route','Фактический транспортный маршрут',rows(commerce().routes).filter(x=>x.side===record.side && x.source===record.planet && x.available).map(x=>[x.id,title(x)+' → '+name(x.destination)]),'','required');}
    else if(action==='power') {record=known(industry().powerBlocks,data.id,'блок');body=select('consumer','Один потребитель',[['','Отключить блок'],...consumers(record.side,record.planet)],record.consumer);}
    else if(action==='target') {record=known(supply().ships,data.id,'снабженец');body=select('planet','Один постоянный адрес',worldsFor(record.side).filter(x=>x[0]!==supply().hubs?.[record.side]?.planet),record.target,'required');}
    else if(action==='ship-damage')body=input('eventId','Уникальный ID подтверждённого повреждения','','text','required')+input('amount','Фактический урон H','','number','required min="0.01" max="20" step="any"');
    else if(action==='module-damage')body=select('damageClass','Подтверждённый класс повреждения',[['damaged','Повреждён, сохранился'],['destroyed','Уничтожен']]);
    else if(action==='reserve-factory'){
      const factories=rows(state().reserve?.factories);
      const planetOptions=worldsFor('cis'), found=factories.find(x=>x.id===data.factory), pid=found?.planet||data.planet||'';
      const stageChoices=[['','Выберите заводской объект'],...(world(pid)?.stages||[]).map((x,i)=>[i,x.name])];
      const parts=rows(state().installations?.objects).filter(x=>x.side==='cis'&&x.planet===pid&&x.stage!=null&&String(x.stage)===String(data.stage))
        .flatMap(x=>(x.physicalIds||[]).map(id=>[id,title(x)+' · '+id]));
      body=select('factory','Паспорт завода',[['','Первое подтверждение завода'],...factories.map(x=>[x.id,name(x.planet)+' · '+(world(x.planet)?.stages?.[x.stage]?.name||x.id)])],found?.id);
      if(found)body+=note(found.readyForProduction?'Производственная площадка готова. Ниже меняйте только сведения, которые изменились.':found.readinessReason||'Готовность производства не подтверждена.')+facts([['Планета',name(pid)],['Объект',world(pid)?.stages?.[found.stage]?.name],['Подтверждённое оборудование',(found.physicalIds||[]).join(', ')]])+'<input type="hidden" name="id" value="'+esc(found.id)+'"><input type="hidden" name="planet" value="'+esc(pid)+'"><input type="hidden" name="stage" value="'+esc(found.stage)+'">';
      else{
        body+=select('planet','Собственная планета КНС',[['','Выберите планету'],...planetOptions],pid,'required')+select('stage','Заводской объект на планете',stageChoices,data.stage,'required')+
          input('id','Обозначение нового паспорта',data.id||'','text','required')+note('Обозначение завода и недостающие номера оборудования возьмите из фактической ведомости своего игрового мира, а не из названия карточки.')+
          (parts.length?note('Учтённое оборудование этого объекта:')+parts.map(([id,label])=>check('equipment',label,false,id)).join(''):'')+
          area('physicalIds','Неучтённые номера оборудования',data.physicalIds||'',parts.length?'':'required');
      }
      body+=input('sector','Фактический сектор',found?.sector||data.sector||'','text','required')+input('position','Фактическая позиция',found?.position||data.position||'','text','required')+
        ['controlled','accessible','powered','operational'].map((key,i)=>check(key,['Завод под контролем','Есть местный доступ','Питание действует','Производство работоспособно'][i],found?.[key]===true||(!found&&data[key]==='1'))).join('');
    }
    else if(action==='poll-open') {
      const now=Date.parse(commerce().now)||Date.now();
      const budgets=rows(commerce().budgets).filter(budget => budget.status==='active' && budget.remaining>=2 &&
        Date.parse(budget.startsAt)<=now && now<Date.parse(budget.endsAt) && budget.categories?.includes('consumable') && advisoryRecipients(budget).length);
      if(!budgets.length){host.modal('Предложить расходники',note('Для голосования нужен действующий бюджет на расходники с остатком от 2 ОР. Укажите в бюджете существующую отдельную группу или уцелевший объект КНС.'),'Снабжение КНС');return;}
      body=input('title','Предложение KC','','text','required maxlength="200"')
        +select('budget','Действующий утверждённый бюджет',budgets.map(budget=>[budget.id,n(budget.remaining)+' ОР · до '+date(budget.endsAt)]),'','required')
        +select('recipient','Получатель по выбранному бюджету',advisoryRecipients(budgets[0]),'','required')
        +input('maxPrice','Предельная цена, ОР','','number','required min="2" max="3" step="1"')
        +input('endsAt','Окончание, Москва','','datetime-local','required')+note('Выберите от двух до шести расходников.')
        +Object.entries(consumables).map(([sku,label])=>check('options',label,false,sku)).join('');
    } else if(action==='execute') {
      record=known(state().governance?.polls,data.id,'опрос');
      const sku=record.options[0];
      const recipient=rows(commerce().assets).find(x=>x.id===record.recipient)||rows(commerce().recipients).find(x=>x.id===record.recipient);
      const destination=recipient?.location||recipient?.planet;
      const routes=rows(commerce().routes).filter(x=>x.side==='cis'&&x.available&&x.transport&&x.destination===destination);
      const operations=window.RimCommerce.operationChoices('cis');
      const budget=rows(commerce().budgets).find(b=>b.id===record.budget);
      body=facts([['Утверждённый получатель',recipient?title(recipient):'Нет подтверждённых сведений'],['Бюджет',budget?n(budget.remaining)+' ОР осталось':'Нет действующего бюджета']])
        +select('sku','Решение KC',record.options.map(id=>[id,consumables[id]||id]),sku,'required')
        +select('template','Утверждённый шаблон расходника',advisoryTemplates(sku),'','required')
        +select('operation','Назначенная операция',operations.length?operations:[['','Нет действующей операции КНС']],'','required')
        +select('route','Реальная доставка',routes.length?routes.map(x=>[x.id,name(x.source)+' → '+name(x.destination)+' · '+title(x)]):
          [['',destination?'Нет подтверждённого маршрута до получателя':'Позиция получателя не подтверждена']],'','required')
        +select('asset','Машина, которой предназначен расходник',advisoryAssets(sku,record.recipient),'',sku==='droid_repair'?'required':'')
        +input('maxPrice','Предельная цена, ОР',record.maxPrice,'number','required min="2" max="'+Number(record.maxPrice)+'" step="1"');
    }
    else return;
    if(!['stock','engineer','power','target','poll-open','execute','engineer-move','hub-transfer'].includes(action))body+=area('reason','Подтверждённое фактическое основание','','required maxlength="1000"');
    const headings={'reserve-factory':'Готовность дроидного завода',stock:'Свободный остаток',facility:'Условия снабжения','supply-hub':'Центральный штаб снабжения','ship-damage':'Ущерб борту','module-damage':'Ущерб экономическому модулю','hub-transfer':'Перенос на действующий хаб',hub:'Паспорт дока',consumer:'Потребитель питания',target:'Постоянный адрес снабженца'};
    form(headings[action]||'Подтверждение обеспечения',action,data.id||data.planet||data.side,body,{planet:data.planet||'',side:data.side||''},action==='hub-transfer'?'Создать реальный рейс':'Подтвердить');
  }
  function command(kind,data,formElement,values) {
    const id=formElement.dataset.id;
    if(['stock','facility'].includes(kind)) {
      const record={planet:formElement.dataset.planet};
      if(kind==='stock')record.free=num(values.free,'Свободные ЕС');else {
        for(const key of ['port','warehouse','powered','orbit','controlled'])record[key]=values[key]==='1';
        const prior=supply().facilities?.[record.planet]||{};
        for(const key of ['portStage','energyStage','warehouseStage','powerConsumer'])if(prior[key]!=null)record[key]=prior[key];
      }
      return {type:'logistics_configure',kind,record,reason:kind==='stock'?'Ручное подтверждение остатка':required(values.reason,'Основание')};
    }
    if(kind==='supply-hub')return {type:'logistics_configure',kind:'hub',record:{side:formElement.dataset.side,planet:values.planet,free:num(values.free,'Центральный остаток')},reason:required(values.reason,'Основание')};
    if(kind==='hub-transfer') {
      const ship=known(supply().ships,required(values.ship,'Реальный борт'),'борт');
      if(!manage(ship.side))throw new Error('Для переноса требуется право командира этой стороны.');
      return {type:'logistics_hub_transfer',ship:ship.id,amount:num(values.amount,'Перемещаемые ЕС')};
    }
    if(kind==='hub')return {type:'industry_configure',kind:'hub',record:{id,passport:{classes:listIds(values.classes),zone:required(values.zone,'Зона'),safeApproach:values.safeApproach==='1'}},reason:required(values.reason,'Основание')};
    if(kind==='consumer')return {type:'industry_configure',kind:'consumer',record:{id:required(values.id,'Потребитель'),planet:values.planet,side:values.side,mainPowered:values.mainPowered==='1',functional:values.functional==='1',running:values.running==='1'},reason:required(values.reason,'Основание')};
    if(kind==='reserve-factory')return {type:'reserve_configure_factory',record:{id:required(values.id,'Завод'),planet:values.planet,side:'cis',stage:num(values.stage,'Индекс объекта'),sector:required(values.sector,'Сектор'),position:required(values.position,'Позиция'),physicalIds:values.factory?known(state().reserve?.factories,values.factory,'завод').physicalIds:listIds([...data.getAll('equipment'),values.physicalIds||''].join(',')),controlled:values.controlled==='1',accessible:values.accessible==='1',powered:values.powered==='1',operational:values.operational==='1'},reason:required(values.reason,'Основание')};
    if(kind==='engineer')return {type:'industry_assign_engineer',engineer:id,job:values.job||null};
    if(kind==='engineer-move'){const route=known(commerce().routes,values.route,'маршрут');return {type:'industry_move_engineer',engineer:id,route:route.id,destination:route.destination};}
    if(kind==='power')return {type:'industry_assign_power',block:id,consumer:values.consumer||null};
    if(kind==='target')return {type:'logistics_target',ship:id,planet:values.planet};
    if(kind==='ship-damage')return {type:'logistics_damage',ship:id,eventId:required(values.eventId,'ID повреждения'),amount:num(values.amount,'Урон'),reason:required(values.reason,'Основание')};
    if(kind==='module-damage')return {type:'industry_damage',id,damageClass:values.damageClass,reason:required(values.reason,'Основание')};
    if(kind==='poll-open')return {type:'advisory_open',title:required(values.title,'Название'),recipient:required(values.recipient,'Получатель'),budget:required(values.budget,'Утверждённый бюджет'),maxPrice:num(values.maxPrice,'Бюджет'),options:data.getAll('options'),endsAt:new Date(required(values.endsAt,'Срок')+':00+03:00').toISOString()};
    if(kind==='execute'){const route=known(commerce().routes,values.route,'Маршрут'),poll=known(state().governance?.polls,id,'опрос');return {type:'advisory_execute',id,sku:values.sku,template:required(values.template,'Утверждённый шаблон'),recipient:poll.recipient,budget:poll.budget,operation:values.operation,route:route.id,source:route.source,asset:values.asset||undefined,maxPrice:num(values.maxPrice,'Цена')};}
    throw new Error('Неизвестная форма обеспечения.');
  }
  async function perform(element) {
    if(!live() || !host)return;
    const data=element.dataset,action=data.resources;
    if(action==='buy'){showPurchase(data.sku,data.side,data);return;}
    if(action==='prepare-cadence'){
      if(state().cadence?.canManage&&state().cadence?.needsT0)window.RimCampaign?.calendar?.();
      return;
    }
    if(action==='vote'){const poll=known(state().governance?.polls,data.id,'опрос');if(poll.canVote)await host.submit({type:'advisory_vote',id:data.id,sku:data.sku});return;}
    if(action==='recharge'){await host.submit({type:'industry_recharge',block:data.id});return;}
    if(action==='engineer-arrive'){if(staff())await host.submit({type:'industry_arrive_engineer',engineer:data.id});return;}
    if(action==='commit'){
      if(!pending || pending.token!==host.accessKey?.() || pending.version!==host.session().version || !manage(pending.action.side))throw new Error('Проверьте смету заново: доступ или состояние изменились.');
      const current=pending;if(await host.submit(current.action))pending=null;return;
    }
    if(['stock','facility','supply-hub','consumer','hub','ship-damage','module-damage','reserve-factory'].includes(action) && !staff())return;
    actionForm(action,data);
  }
  function handle(target) {
    const element=target?.closest?.('[data-resources]');if(!element || !host)return false;
    if(element._resourcesBusy)return true;element._resourcesBusy=true;
    perform(element).catch(error=>{const box=document.querySelector?.('.resource-form .errorbox') || document.querySelector?.('.modal .errorbox');if(box)box.textContent=error.message;else host.notify?.(error.message);}).finally(()=>{element._resourcesBusy=false;});return true;
  }
  document.addEventListener('click',event=>handle(event.target));
  document.addEventListener('change',event=>{
    if(!host || !live())return;
    const poll=event.target.closest?.('[data-resources-form]');
    if(poll?.dataset.resourcesForm==='reserve-factory'&&['factory','planet','stage'].includes(event.target.name)){
      const v=Object.fromEntries(new FormData(poll));
      if(event.target.name==='factory')actionForm('reserve-factory',{factory:v.factory});
      else {if(event.target.name==='planet')v.stage='';actionForm('reserve-factory',v);}
      document.querySelector('[data-resources-form="reserve-factory"]')?.elements[event.target.name]?.focus?.();
      return;
    }
    if(poll?.dataset.resourcesForm==='poll-open' && event.target.name==='budget'){
      const budget=rows(commerce().budgets).find(b=>b.id===event.target.value);
      poll.elements.recipient.innerHTML=optionList(advisoryRecipients(budget));
      return;
    }
    if(poll?.dataset.resourcesForm==='execute' && event.target.name==='sku'){
      const record=known(state().governance?.polls,poll.dataset.id,'опрос');
      const sku=event.target.value;
      poll.elements.template.innerHTML=optionList(advisoryTemplates(sku));
      poll.elements.asset.innerHTML=optionList(advisoryAssets(sku,record.recipient));
      poll.elements.asset.required=sku==='droid_repair';
      return;
    }
    const formElement=event.target.closest?.('[data-resources-form="purchase"]');if(!formElement || !host || !live())return;
    if(!['planet','dock','hub'].includes(event.target.name))return;
    const values=Object.fromEntries(new FormData(formElement));showPurchase(formElement.dataset.id,formElement.dataset.side,values);
    document.querySelector('[data-resources-form="purchase"]')?.elements.namedItem(event.target.name)?.focus({preventScroll:true});
  });
  document.addEventListener('submit',async event=>{
    const formElement=event.target;if(!formElement.matches?.('[data-resources-form]'))return;event.preventDefault();if(!live() || !host)return;
    const data=new FormData(formElement),values=Object.fromEntries(data),error=formElement.querySelector('.errorbox'),submit=formElement.querySelector('button[type="submit"]');
    const wasDisabled=submit.disabled;
    try {
      if(!host.accessKey?.() || host.accessKey()!==formElement.dataset.access || host.session().version!==Number(formElement.dataset.version))throw new Error('Доступ или состояние изменились. Откройте форму заново.');
      if(formElement.dataset.resourcesForm==='purchase'){
        const blocker=purchaseCadenceBlock();
        if(blocker){error.textContent=blocker;return;}
      }
      submit.disabled=true;
      if(formElement.dataset.resourcesForm==='purchase')await preview(purchaseAction(formElement,values));
      else await host.submit(command(formElement.dataset.resourcesForm,data,formElement,values));
    } catch(problem){error.textContent=problem.message;} finally{submit.disabled=wasDisabled;}
  });
  window.RimResources={init(context){host=context;},connect(context){host=context;},render,planet,showPurchase,isSku,handle,clear(){pending=null;}};
})();
