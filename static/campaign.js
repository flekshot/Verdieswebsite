/* Shared campaign calendar and physical formation families. All changes are server commands. */
(() => {
  'use strict';
  let shell;
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const s=()=>shell.session().state;
  const sideName=x=>({republic:'Республика',cis:'КНС'}[x]||x||'—');
  const val=x=>x==null?'Не задано':String(x);
  const date=x=>x&&Number.isFinite(Date.parse(x))?new Intl.DateTimeFormat('ru-RU',{timeZone:'Europe/Moscow',dateStyle:'short',timeStyle:'short'}).format(new Date(x))+' МСК':'Не назначено';
  const utc=x=>x?new Date(x+(x.length===16?':00':'')+'+03:00').toISOString():null;
  const local=x=>x?new Date(Date.parse(x)+3*3600000).toISOString().slice(0,16):'';
  const note=x=>'<p class="line-hint">'+esc(x)+'</p>';
  const world=id=>s().planets?.find(p=>p.id===id)?.name||id||'Позиция не задана';
  const unit=id=>s().formations?.units?.find(u=>u.id===id);
  const btn=(text,action,id='')=>window.RIM_OFFLINE?'':'<button type="button" class="btn-lite" data-campaign="'+esc(action)+'" data-id="'+esc(id)+'">'+esc(text)+'</button>';
  const input=(name,label,type='text',value='',extra='')=>'<label class="field"><span>'+esc(label)+'</span><input name="'+esc(name)+'" type="'+type+'" value="'+esc(value)+'" '+extra+'></label>';
  const area=(name,label,value='',extra='required maxlength="1000"')=>'<label class="field"><span>'+esc(label)+'</span><textarea name="'+esc(name)+'" '+extra+'>'+esc(value)+'</textarea></label>';
  const select=(name,label,rows,value='')=>'<label class="field"><span>'+esc(label)+'</span><select name="'+esc(name)+'">'+rows.map(([id,text])=>'<option value="'+esc(id)+'"'+(String(id)===String(value)?' selected':'')+'>'+esc(text)+'</option>').join('')+'</select></label>';
  const check=(name,label)=>'<label class="check"><input type="checkbox" name="'+esc(name)+'"> '+esc(label)+'</label>';
  const panel=(name,body)=>'<section class="panel campaign-panel"><h2>'+esc(name)+'</h2>'+body+'</section>';
  const kv=rows=>'<dl class="campaign-kv">'+rows.map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(val(v))+'</dd></div>').join('')+'</dl>';
  const rows=value=>Array.isArray(value)?value:Object.values(value||{});
  const optionHtml=(options,value='')=>options.map(([id,text])=>'<option value="'+esc(id)+'"'+(String(id)===String(value)?' selected':'')+'>'+esc(text)+'</option>').join('');
  const profileOptions=u=>Object.entries(window.RimCombat?.profileNames||{}).filter(([id])=>(u.kind==='fleet'?['heavy_fleet','landing_fleet','defense_fleet']:['infantry','armor','artillery','assault']).includes(id));
  function number(value,label,positive=false){
    const parsed=Number(value);
    if(value==null||String(value).trim()===''||!Number.isFinite(parsed)||parsed<0||parsed>1e9||(positive&&parsed===0))throw new Error(label+': укажите '+(positive?'положительное':'неотрицательное')+' конечное число.');
    return parsed;
  }
  function optionalNumber(value,label,positive=false){return value==null||String(value).trim()===''?undefined:number(value,label,positive);}
  function componentDetails(u){
    const parts=rows(u.healthComponents);if(!parts.length)return '';
    return '<details class="gap-top"><summary>Учётные компоненты · '+parts.length+'</summary>'+parts.map((c,i)=>'<div><strong>'+esc(window.RimCombat?.componentName(c,i)||'Компонент №'+(i+1))+'</strong>'+kv([['Мощь P',c.power],['Прочность H',c.health],['Исходный Hmax',c.maxHealth],['Участие',c.available===false?'Вне текущего участия':c.available===true?'Доступен':'Проверяется по составу']])+'</div>').join('')+'</details>';
  }
  function show(title,kind,id,body,label='Подтвердить',disabled=false){
    shell.modal(title,'<form class="fields" data-campaign-form="'+esc(kind)+'" data-id="'+esc(id)+'" data-version="'+esc(shell.session().version)+'" data-access="'+esc(shell.accessKey?.()||'')+'">'+body+'<div id="form-error" class="errorbox" role="alert"></div><button class="btn primary" type="submit"'+(disabled?' disabled':'')+'>'+esc(label)+'</button></form>','Учёт кампании');
  }
  function timeline(state){
    const c=state.cadence;if(!c)return '';
    const kinds=[['cis','Действия КНС','12 часов'],['republic','Действия Республики','24 часа'],['economy','Общая экономика','24 часа'],['sortie','Плановый вылет 5-й','48 часов']];
    const cards=kinds.map(([key,title,period])=>{const x=c.slots?.[key]||{};return '<article class="cadence-card"><span>'+esc(title)+'</span><strong>'+esc(period)+'</strong>'+note(x.index==null?'Ожидает T0':'Интервал №'+(x.index+1))+note(x.start?date(x.start)+' — '+date(x.end):'Первый интервал · '+date(c.anchor))+'</article>'}).join('');
    return panel('Календарь кампании','<div class="campaign-heading"><div><span class="tag v-purple">'+esc({unconfigured:'T0 не назначено',scheduled:'Ожидает запуска',active:'Кампания идёт'}[c.status]||c.status)+'</span>'+note('Общая начальная отметка · '+date(c.anchor))+'</div>'+(c.canManage?'<div class="btn-row">'+(c.needsT0?btn('Назначить T0','cadence'):btn('Обработать наступившие границы','tick'))+'</div>':'')+'</div><div class="cadence-grid">'+cards+'</div>'+note('Доход поступает раз за общие сутки. В автоматическом бою потери считает сервер по реальному времени; ручной результат подтверждает ведущий.'));
  }
  function formationActions(u, canManage){
    if(!u)return '';
    const controls=[];
    if(u.canRequestSplit)controls.push(btn('Запросить разделение 50 / 50','split',u.id));
    if(u.canRequestMerge)controls.push(btn('Запросить объединение','merge',u.id));
    if(canManage){
      if(u.id!=='rep_army4')controls.push(btn('Учёт состава, мощности и прочности','configure',u.id));
      controls.push(btn('Записать потерю мощности','loss',u.id));
      if(u.id!=='rep_army4')controls.push(btn('Подтвердить восстановление','recover',u.id));
    }
    return controls.join('');
  }
  function formationRequests(state){
    const f=state.formations;
    if(!f?.requests?.length)return '';
    const requests=f.requests.slice().reverse().map(r=>'<article class="campaign-request"><div><strong>'+esc(r.type==='split'?'Разделение 50 / 50':'Объединение')+' · '+esc(unit(r.unit)?.name||'Соединение')+'</strong>'+note(({pending:'Ожидает проверки',executed:'Исполнено',rejected:'Отклонено'}[r.status]||r.status)+' · '+date(r.createdAt))+'<p>'+esc(r.reason)+'</p></div>'+(f.canManage&&!state.ended&&!state.campaignInfo?.archived&&r.status==='pending'?'<div class="btn-row">'+btn('Проверить и исполнить','confirm',r.id)+btn('Отклонить с причиной','reject',r.id)+'</div>':'')+'</article>').join('');
    return panel('Разделение и объединение',requests);
  }
  function inventoryOptions(state,side){
    return Object.entries(state.assetNames||{}).filter(([id])=>side!=='republic'||id!=='droids'||Object.values(state.inventory?.republic?.droids||{}).some(v=>Number(v)>0));
  }
  function rotationHelp(state,canPlan){
    const groups=rows(state.groups);if(!groups.length)return '';
    const raw=state.rotation?.index,at=Number.isInteger(raw)&&raw>=0&&raw<groups.length?raw:0;
    const order=groups.slice(at).concat(groups.slice(0,at));
    return '<div class="gap-top">'+note('Штатный вылет использует следующую группу по утверждённой очереди. Смена участников для отдельной задачи не переставляет очередь.')+'<details><summary>Посмотреть всю очередь групп</summary><ol>'+order.map(g=>'<li>'+esc(g.name)+(g.members?.length?' · '+esc(g.members.join(', ')):'')+'</li>').join('')+'</ol></details>'+(canPlan&&!window.RIM_OFFLINE?'<div class="btn-row"><button type="button" class="btn-lite" data-act="create-emergency">Внеочередной вылет</button></div>':'')+'</div>';
  }
  document.addEventListener('change',e=>{
    const source=e.target,row=source.closest?.('[data-loss-row]'),reserve=source.closest?.('#form-reserve');
    const side=source.matches?.('[data-loss="side"]')?source.value:reserve&&source.name==='side'?source.value:null;
    const target=side&&(row?.querySelector('[data-loss="item"]')||reserve?.querySelector('[name="item"]'));
    if(target){const opts=inventoryOptions(s(),side);target.innerHTML=optionHtml(opts,opts.some(([id])=>id===target.value)?target.value:opts[0]?.[0]);}
  });
  const manualFeatures=new Set(['hospital','repair','stabilize','watch','ice','orbital_deny','support_discount','aura','fuel','supply','surveillance','withdraw','resistance','evacuation','reinforcement','armor','fast_departure']);
  function featureTasks(state,pid){
    const m=state.features||{};
    return (m.tasks||[]).filter(t=>!pid||t.planet===pid).map(t=>{
      const feature=m.worlds?.find(w=>w.id===t.planet)?.features?.find(f=>f.id===t.effect);
      let actions='';if(m.canManage){if(t.status==='prepared'&&t.route)actions+=btn('Подтвердить отправку','feature-task-depart',t.id);if(['transit','waiting'].includes(t.status))actions+=btn('Подтвердить прибытие','feature-task-arrive',t.id);if(['reinforcement','armor'].includes(t.effect)){if(t.status==='arrived'&&!t.operation)actions+=btn('Подтвердить участие в бою','feature-task-battle_start',t.id);if(['arrived','withdrawing'].includes(t.status))actions+=btn('Начать фактический вывод','feature-task-finish',t.id);if(t.status==='returning')actions+=btn('Подтвердить прибытие после вывода','feature-task-finish',t.id);}else if(t.status==='active'&&!['hospital','repair','stabilize','withdraw','surveillance'].includes(t.effect))actions+=btn('Фактическое завершение','feature-task-finish',t.id);if(['prepared','transit','waiting','arrived','active','paused','withdrawing','returning','finishing_battle'].includes(t.status))actions+=btn('Зафиксировать утрату','feature-task-loss',t.id);}
      return '<article class="campaign-request"><div><strong>'+esc(feature?.label||t.effect)+' · '+esc(world(t.planet))+'</strong>'+note(t.status+' · '+date(t.at))+(t.recipient?note('Для '+(unit(t.recipient)?.name||'назначенного соединения')):'')+(t.arrivalAt?note('Расчётное прибытие · '+date(t.arrivalAt)):'')+(t.returnAt?note('Прибытие после вывода · '+date(t.returnAt)):'')+(t.expiresAt?note('Действует до · '+date(t.expiresAt)):'')+(t.reason?'<p>'+esc(t.reason)+'</p>':'')+'</div><div class="btn-row">'+actions+'</div></article>';
    }).join('');
  }
  function planetFeatures(state,pid){
    const m=state.features,w=m?.worlds?.find(x=>x.id===pid);if(!w)return '';
    const list=w.features.map(f=>'<article class="campaign-feature"><strong>'+esc(f.label)+'</strong>'+note(f.hours?'Период · '+f.hours+' часов':'По условиям возможности')+note(f.ready===true?'Перезарядка завершена':f.ready===false?'Следующая возможность · '+date(f.nextAt):'Текущий срок не раскрыт')+(m.canManage&&manualFeatures.has(f.id)?btn('Применить','feature-use',pid+'/'+f.id):manualFeatures.has(f.id)?'':note('Учитывается по условиям кампании или соответствующей покупке.'))+'</article>').join('');
    const p=state.planets.find(x=>x.id===pid);
    let controls=m.canManage?btn('Добавить подразделение или технику','feature-asset',pid):'';
    if(m.canManage&&p?.owner==='neutral'&&pid!=='toydaria')controls+=btn('Договориться о проходе','feature-transit',pid);
    if(m.canManage&&w.originalNeutral&&p?.owner!=='neutral')controls+=btn('Возврат независимости','feature-independence',pid);
    if(m.canManage&&w.occupationUnpaid)controls+=btn('Оплатить задолженность','feature-upkeep',pid);
    return '<section class="world-brief strategy-mini"><h4>Особенности мира</h4>'+(w.accessible!=null?note(w.accessible?'Условия доступа выполнены':'Условия доступа сейчас не выполнены'):'')+(w.occupationUnpaid?'<p class="campaign-block">Политические расходы не оплачены; доступность эффектов проверяется с этим ограничением.</p>':'')+list+(controls?'<div class="btn-row">'+controls+'</div>':'')+featureTasks(state,pid)+'</section>';
  }
  function features(state){
    const m=state.features;if(!m)return '';
    const occupation=m.occupation;
    let body=occupation?kv([['Силовых владений Республики из исходных нейтралов',occupation.count],['Политические расходы за сутки, ОР',occupation.upkeep]])+Object.entries(occupation.agreementPrices||{}).map(([side,price])=>note('Новое соглашение · '+sideName(side)+' · '+price+' ОР / 72 часа')).join(''):'';
    if(m.canManage)body+='<div class="btn-row">'+btn('Очередь выплат','feature-priority')+'</div>';
    body+=featureTasks(state);
    if(m.events?.length)body+='<details><summary>История особенностей</summary>'+m.events.slice().reverse().map(x=>note(date(x.at)+' · '+x.text)).join('')+'</details>';
    return panel('Особенности и дипломатический учёт',body||note('Разрешённых записей пока нет.'));
  }
  function featureForm(action,id){
    const m=s().features;if(!m?.canManage)return;
    const worlds=(s().planets||[]).map(p=>[p.id,p.name]),units=(s().formations?.units||[]).map(x=>[x.id,x.name]);
    const assets=(m.assets||[]).map(x=>[x.id,(x.name||({infantry:'Пехота',garrison:'Гарнизон',light:'Лёгкая техника',heavy:'Тяжёлая техника',air:'Авиация',transport:'Транспорт',supply:'Снабжение'}[x.kind])||'Подразделение')+' · '+world(x.planet)]);
    const [pid,effect]=id.split('/'),p=s().planets.find(x=>x.id===pid),w=m.worlds?.find(x=>x.id===pid);
    const operations=[...new Map([...(s().operations||[]),...(s().frontline?.threats||[]),...(s().strategy?.groups||[]),...(s().council?.actions||[]).filter(x=>x.action==='attack'),...rows(s().combat?.battles).filter(x=>x.status==='active')].filter(x=>!['done','resolved','cancelled','completed','closed'].includes(x.status)).map(x=>[x.id,x])).values()].map(x=>[x.id,x.description||x.title||x.task||x.id]);
    if(action==='feature-priority'){
      const eligible=(m.worlds||[]).filter(x=>x.originalNeutral&&s().planets.find(p=>p.id===x.id)?.owner==='republic').map(x=>[x.id,x.name]);
      const current=m.occupation?.priority||[],choices=[['','Без приоритета'],...eligible];
      const first=select('priority1','Платить сначала',choices,current[0]);
      const rest=eligible.slice(1).map((_,i)=>select('priority'+(i+2),'Затем',choices,current[i+1])).join('');
      show('Очередь выплат','feature-priority','',eligible.length?first+rest:note('Сейчас у Республики нет бывших нейтральных миров.'),'Сохранить',!eligible.length);return;
    }
    if(action==='feature-transit'){show('Право прохода · '+world(pid),'feature-transit',pid,select('side','Сторона',[['republic','Республика']])+select('enabled','Разрешение',[['true','Проход разрешён'],['false','Разрешение отозвано']]));return;}
    if(action==='feature-independence'){show('Возврат независимости · '+world(pid),'feature-independence',pid,check('administrationWithdrawn','Оккупационная администрация фактически выведена'),'Подтвердить');return;}
    if(action==='feature-upkeep'){show('Задолженность · '+world(pid),'feature-upkeep',pid,note('Сервер проверит задолженность и фактическую казну Республики.'),'Оплатить задолженность');return;}
    if(action==='feature-asset'){
      const types=[['infantry','Пехота'],['garrison','Гарнизон'],['light','Лёгкая техника'],['heavy','Тяжёлая техника'],['air','Авиация'],['transport','Транспорт'],['supply','Снабжение']];
      show('Добавить силы · '+world(pid),'feature-asset',pid,input('name','Название','text','','required maxlength="100"')+select('side','Сторона',[['republic','Республика'],['cis','КНС']],w?.side||'republic')+select('kind','Что прибыло',types)+select('stage','Где находится',[['','На планете'],...(p?.stages||[]).map((x,i)=>[i,x.name])])+select('condition','Состояние',[['ready','В строю'],['damaged','Повреждено'],['wounded','Есть раненые']]),'Добавить');return;
    }
    if(action.startsWith('feature-task-')){
      const t=m.tasks.find(x=>x.id===id);if(!t)return;let body='';if(action==='feature-task-finish'&&['reinforcement','armor'].includes(t.effect)){body=t.status==='returning'?note('Путь вывода · '+t.returnRoute.map(world).join(' → '))+note('Не ранее · '+date(t.returnAt)):select('destination','Куда вывести',worlds)+select('transport','Свободный транспорт в месте вывода',(m.assets||[]).filter(x=>x.kind==='transport'&&!x.task&&x.surviving!==false&&!x.lost).map(x=>[x.id,x.id+' · '+world(x.planet)]),t.transport);}if(action==='feature-task-battle_start')body=select('operation','Фактически начавшийся местный бой',operations);show('Фактический этап · '+t.effect,action,id,body);return;
    }
    if(action==='feature-use'){
      const f=w?.features.find(x=>x.id===effect);if(!f||!manualFeatures.has(effect))return;
      let body=w.side?'<input type="hidden" name="side" value="'+esc(w.side)+'">':select('side','Кто применяет',[['republic','Республика'],['cis','КНС']]);
      if(['hospital','repair','fuel','withdraw','evacuation','reinforcement','armor'].includes(effect))body+=select('asset','Подразделение или техника',assets);
      if(['hospital','repair'].includes(effect))body+=select('repairPoint','Подтверждённая ремонтная позиция',[['','Позиция из паспорта единицы'],...rows(s().commerce?.repairPoints).filter(x=>x.planet===pid).map(x=>[x.id,(x.title||x.id)+' · '+x.domain])]);
      if(effect==='supply')body+=select('batch','Реально доставленная партия на Тойдарии',rows(s().logistics?.batches).filter(x=>x.planet==='toydaria'&&x.verified&&x.deliveredAt&&Number(x.remaining)>=20).map(x=>[x.id,x.id+' · '+x.remaining+' ЕС']))+note('Резерв использует 20 ЕС подтверждённой партии. Он покрывает четыре базовых расхода по 5 ЕС после разрыва основной линии.');
      if(effect==='resistance')body+=select('asset','Поддержка оккупанта',(s().frontline?.deployments||[]).filter(x=>x.planet===pid).map(x=>[x.id,(s().assetNames?.[x.asset]||x.asset)+' × '+x.count]));
      if(['fuel','reinforcement','armor','fast_departure'].includes(effect))body+=select('recipient','Для какого соединения',[...units,...(s().strategy?.groups||[]).map(x=>[x.id,x.title])]);
      if(['watch','supply','surveillance'].includes(effect))body+=select('target','Соседняя система',worlds.filter(([x])=>(s().edges||[]).some(e=>e.includes(pid)&&e.includes(x)&&x!==pid)));
      if(['ice','orbital_deny','support_discount','resistance'].includes(effect))body+=select('operation','Боевой эпизод',operations);
      if(effect==='watch')body+=select('domain','Обнаруженный тип',[['ground','Наземные силы'],['fleet','Флот']])+check('observed','Вход противника фактически обнаружен');
      if(effect==='aura')body+='<fieldset><legend>Один или два соседних мира</legend>'+worlds.map(([key,name])=>'<label class="check"><input type="checkbox" name="targets" value="'+esc(key)+'"> '+esc(name)+'</label>').join('')+'</fieldset>';
      if(effect==='surveillance')body+=select('snapshot','Собственный исходный разведснимок',(s().defense?.observations||[]).map(x=>[x.id,world(x.planet)+' · '+date(x.observedAt||x.at)]));
      if(effect==='withdraw')body+=select('stage','Другой местный объект',(p.stages||[]).map((x,i)=>[i,x.name]))+check('pathOpen','Фактический путь до объекта открыт');
      if(['evacuation','reinforcement','armor','fast_departure'].includes(effect))body+=select('destination','Куда отправить',worlds);
      if(['evacuation','reinforcement','armor'].includes(effect))body+=select('transport','Реальный транспорт',(m.assets||[]).filter(x=>x.kind==='transport').map(x=>[x.id,x.id+' · '+world(x.planet)]));
      show(f.label,'feature-use',id,body,'Зафиксировать применение');
    }
  }
  function rosterRow(item={}){
    return '<div class="pair campaign-roster-row" data-roster-row>'+input('rosterId','ID физической единицы','text',item.id||'','maxlength="120"')+input('rosterPower','Учтённая мощь','number',item.power??'','min="0" step="any"')+'</div>';
  }
  function componentRow(item={}){
    return '<fieldset class="campaign-roster-row" data-health-component-row><legend>'+esc(window.RimCombat?.componentName(item,0)||'Часть соединения')+'</legend><div class="pair">'+input('componentId','Обозначение части в составе','text',item.id||'','maxlength="300"')+input('componentPower','Фактическая мощь P','number',item.power??'','min="0" step="any"')+'</div><div class="pair">'+input('componentHealth','Сохранившаяся прочность H','number',item.health??'','min="0" step="any"')+input('componentMaxHealth','Исходная доля Hmax','number',item.maxHealth??'','min="0" step="any"')+'</div>'+input('componentPhysicalIds','ID состава и пакетов через запятую; пустое поле сохраняет прежнюю связь','text',(item.physicalIds||[]).join(', '))+btn('Убрать строку','component-remove')+'</fieldset>';
  }
  function recoveryChoices(u){
    const empty={assets:[],services:[]};
    if(u.split||['battle','combat','transit','destroyed','closed','unplaced'].includes(u.status)||!u.planet||!u.supplied||!Number.isFinite(u.health)||!Number.isFinite(u.maxHealth)||u.health<=0||u.health>=u.maxHealth)return empty;
    const pool=new Map();
    for(const a of [...rows(s().features?.assets),...rows(s().commerce?.assets)])if(a.id)pool.set(a.id,{...pool.get(a.id),...a});
    const assets=[...pool.values()].filter(a=>a.recipient===u.id&&a.side===u.side&&(a.alive??a.surviving)===true&&!a.lost&&!a.inBattle&&(a.location??a.planet)===u.planet&&Number.isFinite(a.recoverableHealth)&&a.recoverableHealth>0);
    const used=new Set(rows(s().formations?.healthRecoveries).map(x=>x.service));
    const stamp=Date.parse(s().cadence?.now),now=Number.isFinite(stamp)?stamp:Date.now();
    const finished=value=>Number.isFinite(Date.parse(value))&&Date.parse(value)<=now;
    const services=[...new Map([
      ...rows(s().features?.tasks).filter(t=>t.status==='done'&&['hospital','repair'].includes(t.effect)&&finished(t.finishedAt)),
      ...rows(s().commerce?.orders).filter(o=>o.status==='completed'&&o.category==='repair'&&finished(o.completedAt))
    ].filter(x=>x.id&&!used.has(x.id)&&assets.some(a=>a.id===x.asset)&&(!x.side||x.side===u.side)&&(!x.recipient||x.recipient===u.id)).map(x=>[x.id,x])).values()];
    return {assets:assets.filter(a=>services.some(x=>x.asset===a.id)),services};
  }
  function recoveryOptions(choices,asset){
    return choices.services.filter(x=>x.asset===asset).map(x=>[x.id,(x.title||x.effect||x.spec?.title||'Ремонт')+' · '+x.id]);
  }
  function configureAction(form,d,id){
    const u=unit(id);if(!u)throw new Error('Карточка соединения изменилась. Откройте её заново.');
    const action={type:'formation_configure',unit:id,reason:'Ведущий обновил карточку состава и прочности.'};
    const power=optionalNumber(d.power,'Текущая мощь'),maximum=optionalNumber(d.maxPower,'Максимальная мощь');
    const roster=Array.from(form.querySelectorAll('[data-roster-row]')).map(row=>({id:row.querySelector('[name="rosterId"]').value.trim(),raw:row.querySelector('[name="rosterPower"]').value})).filter(row=>row.id||row.raw!=='').map(row=>{
      if(!row.id)throw new Error('Укажите ID каждой фактической единицы состава.');
      return {id:row.id,power:number(row.raw,'Мощь физической единицы')};
    });
    const changedRoster=JSON.stringify(roster)!==JSON.stringify((u.roster||[]).map(row=>({id:row.id,power:row.power})));
    if((power!==undefined&&power!==u.currentPower)||changedRoster||d.confirmComposition==='on'){
      if(power===undefined)throw new Error('Для изменения состава подтвердите его текущую мощь P. Для одной прочности оставьте состав прежним.');
      if(maximum===undefined&&u.maxPower==null)throw new Error('Изменение состава требует подтверждённой максимальной мощи.');
      action.power=power;action.roster=roster;
    }
    if(maximum!==undefined&&maximum!==u.maxPower)action.maxPower=maximum;
    if(d.editHealthComponents==='on'){
      const components=Array.from(form.querySelectorAll('[data-health-component-row]')).map(row=>{
        const value=name=>row.querySelector('[name="'+name+'"]').value.trim();
        const id=value('componentId'),p=value('componentPower'),h=value('componentHealth'),m=value('componentMaxHealth'),physical=value('componentPhysicalIds');
        if(!id&&!p&&!h&&!m&&!physical)return null;
        if(!id)throw new Error('Укажите устойчивый ID каждого компонента прочности.');
        const component={id,power:number(p,'P компонента'),health:number(h,'H компонента'),maxHealth:number(m,'Hmax компонента',true)};
        if(component.health>component.maxHealth)throw new Error('Прочность компонента не может превышать его исходный Hmax.');
        if(physical){component.physicalIds=physical.split(',').map(x=>x.trim()).filter(Boolean);if(!component.physicalIds.length)throw new Error('Укажите реальные ID состава через запятую.');}
        return component;
      }).filter(Boolean);
      if(!components.length)throw new Error('Добавьте реальные компоненты прочности.');
      action.healthComponents=components;
    }else{
      const health=optionalNumber(d.health,'Прочность H'),maximumHealth=optionalNumber(d.maxHealth,'Hmax',true);
      if(health!==undefined&&health!==u.health)action.health=health;
      if(maximumHealth!==undefined&&maximumHealth!==u.maxHealth)action.maxHealth=maximumHealth;
    }
    if(d.profile&&d.profile!==u.profile){
      if(!profileOptions(u).some(([profile])=>profile===d.profile))throw new Error('Профиль должен соответствовать типу соединения.');
      action.profile=d.profile;
    }
    return action;
  }
  function edit(action,id){
    if(action.startsWith('feature-')){featureForm(action,id);return;}
    const f=s().formations||{},u=unit(id);
    if(action==='cadence'){
      if(!s().cadence?.canManage||!s().cadence.needsT0)return;
      show('Начальная отметка кампании','cadence','',input('anchor','Дата и время T0, Москва','datetime-local','','required')+note('От этой отметки отсчитываются общие интервалы 12, 24 и 48 часов. Первая обычная выплата — через 24 часа.'),'Назначить начало');return;
    }
    if(action==='split'||action==='merge'){
      if(!u||!(action==='split'?u.canRequestSplit:u.canRequestMerge))return;
      const numeric=n=>typeof n==='number'&&Number.isFinite(n);
      const split=action==='split', unknown=split&&(!numeric(u.currentPower)||!numeric(u.maxPower));
      const pairs=[['Текущая мощь',u.currentPower],['Предел семьи',u.maxPower]];
      if(split&&!unknown)pairs.push(['Мощь первой части',window.RimAudit.number(u.currentPower/2)],['Мощь второй части',window.RimAudit.number(u.currentPower/2)]);
      const why=unknown?'Не хватает подтверждённой текущей мощности или предела семьи. Эти данные уточняются в карточке соединения, в форме «Учёт мощности».':
        split?'Усиление семьи блокируется до фактического объединения.':'Части должны находиться в одном допустимом месте; потери и исходные сроки усилений сохраняются.';
      show(split?'Разделение соединения':'Объединение частей',action,id,kv(pairs)+note(why)+(unknown&&f.canManage?btn('Открыть учёт мощности','configure',id):''),'Отправить приказ на проверку',unknown);return;
    }
    if(!f.canManage)return;
    if(action==='configure'&&u){
      const roster=u.roster||[];
      const components=rows(u.healthComponents),ids=[...roster,...rows(u.components)].map(x=>x.id).filter(Boolean);
      show('Мощность и прочность · '+u.name,'configure',id,note('Заполните только подтверждённые изменения. Пустые поля сохраняют прежние сведения; прочность можно обновить отдельно.')+input('power','Текущая мощь','number',u.currentPower??'','min="0" step="any"')+input('maxPower','Максимальная мощь соединения','number',u.maxPower??'','min="0" step="any"')+'<div data-health-summary>'+input('health','Подтверждённая прочность H','number',u.health??'','min="0" step="any"')+input('maxHealth','Неизменяемый максимум прочности Hmax','number',u.maxHealth??'','min="0" step="any"'+(u.maxHealth!=null?' readonly':''))+'</div>'+select('profile','Специализация',[['','Не назначена'],...profileOptions(u)],u.profile||'')+note('Известные повреждения сохраняются. Повышение H оформляется отдельным подтверждением реально завершённого ремонта или реабилитации.')+'<fieldset><legend>Состав соединения</legend><div data-roster>'+(roster.length?roster:[{}]).map(rosterRow).join('')+'</div>'+btn('Добавить единицу','roster-add')+check('confirmComposition','Повторно подтвердить указанную мощь и фактический состав')+'</fieldset><details class="gap-top"><summary>Прочность каждого компонента · '+components.length+'</summary>'+check('editHealthComponents','Уточнить реальные показатели отдельных компонентов')+note('При уточнении компонентов общая H складывается из их остатков. Сохраните устойчивые ID, исходные доли Hmax и физические связи. Разный урон частей не усредняется.')+(ids.length?note('Известные ID состава и действующих пакетов: '+ids.join(', ')):'')+'<div data-health-components>'+(components.length?components:[{}]).map(componentRow).join('')+'</div>'+btn('Добавить компонент','component-add')+'</details>');return;
    }
    if(action==='recover'&&u){
      const choices=recoveryChoices(u),selected=choices.assets[0]?.id;
      if(!selected){show('Фактическое восстановление · '+u.name,'recover',id,note('Нет доступной завершённой услуги для уцелевшей цели этого соединения. Нужны подтверждённая утрата H, восстановимая доля цели, завершённый ремонт или госпиталь, совместное место и снабжение. Бой, переброска и разделение не допускают восстановления.'),'Подтвердить',true);return;}
      show('Фактическое восстановление · '+u.name,'recover',id,select('asset','Реальная уцелевшая единица',choices.assets.map(a=>[a.id,a.id+' · восстанавливаемо '+val(a.recoverableHealth)]),selected)+select('service','Завершённая услуга выбранной единицы',recoveryOptions(choices,selected))+input('health','Подтверждённая восстановимая прочность','number','','required min="0" step="any"')+note('Каждая завершённая услуга учитывается один раз. Восстановление не снимает активный приказ отхода.'));return;
    }
    if(action==='loss'&&u){show('Потеря мощности · '+u.name,'loss',id,input('power','Фактическая потеря мощности','number','','required min="0" step="any"')+area('reason','Что потеряло соединение'));return;}
    const request=(f.requests||[]).find(r=>r.id===id);if(!request||request.status!=='pending')return;
    if(action==='reject'){show('Отклонить приказ','reject',id,area('reason','Причина отклонения'),'Отклонить');return;}
    if(action==='confirm'){
      const original=unit(request.unit),family=(f.families||[]).find(x=>x.id===request.family);
      let body=note((request.type==='split'?'Разделение':'Объединение')+' · '+(original?.name||request.unit));
      if(request.type==='split'){
        const unique=new Map();
        for(const row of [...(family?.roster||[]),...(original?.roster||[]),...(original?.components||[])])if(row.id)unique.set(row.id,row);
        for(const child of f.units||[])if(child.family===request.family)for(const row of [...(child.roster||[]),...(child.components||[])])if(row.id)unique.set(row.id,row);
        if(!unique.size){shell.modal('Разделение пока не готово',note('Сначала внесите реальные единицы и их мощь в учёт соединения. Пустое или вымышленное распределение не подтверждается.'));return;}
        body+=note('Распределите каждую физическую единицу один раз. Сервер проверит ровно 50% текущей мощности в каждой части.');
        body+=Array.from(unique,([key,row])=>'<label class="field"><span>'+esc(key)+' · '+esc(val(row.power??row.powerDelta))+'</span><select data-allocation="'+esc(key)+'"><option value="">Не назначена</option><option value="0">Первая часть</option><option value="1">Вторая часть</option></select></label>').join('');
      }else body+=note('Сервер проверит место сбора, завершение несовместимых действий, реальную сумму мощности и все резервы относительно максимальной мощи.');
      show('Фактическое исполнение приказа','confirm',id,body,'Исполнить');
    }
  }
  document.addEventListener('click',e=>{
    const b=e.target.closest?.('[data-campaign]');if(!b||window.RIM_OFFLINE)return;
    const {campaign:a,id}=b.dataset;
    if(a==='roster-add'){document.querySelector('[data-roster]')?.insertAdjacentHTML('beforeend',rosterRow());return;}
    if(a==='component-add'||a==='component-remove'){
      const form=b.closest('[data-campaign-form]');if(!form)return;
      if(a==='component-add')form.querySelector('[data-health-components]')?.insertAdjacentHTML('beforeend',componentRow());
      else b.closest('[data-health-component-row]')?.remove();
      const enabled=form.querySelector('[name="editHealthComponents"]');if(enabled)enabled.checked=true;
      form.querySelectorAll('[data-health-summary] input').forEach(input=>{input.disabled=true});return;
    }
    if(a==='tick'){if(s().cadence?.canManage)shell.submit({type:'cadence_tick'});return;}
    edit(a,id);
  });
  document.addEventListener('change',e=>{
    const form=e.target.closest?.('[data-campaign-form]');if(!form)return;
    if(e.target.name==='editHealthComponents')form.querySelectorAll('[data-health-summary] input').forEach(input=>{input.disabled=e.target.checked});
    if(form.dataset.campaignForm==='recover'&&e.target.name==='asset'){
      const u=unit(form.dataset.id);if(!u)return;
      const options=recoveryOptions(recoveryChoices(u),e.target.value),select=form.querySelector('[name="service"]');
      if(select)select.innerHTML=optionHtml(options);
      const submit=form.querySelector('button[type="submit"]');if(submit)submit.disabled=!options.length;
    }
  });
  document.addEventListener('submit',async e=>{
    const form=e.target;if(!form.matches?.('[data-campaign-form]'))return;e.preventDefault();if(window.RIM_OFFLINE)return;
    const token=shell.accessKey?.(),version=Number(form.dataset.version);if(!token)return;
    const error=form.querySelector('#form-error'),button=form.querySelector('button[type="submit"]');
    const d=Object.fromEntries(new FormData(form)),kind=form.dataset.campaignForm,id=form.dataset.id;
    let action;
    try{
      if(version!==shell.session().version||(form.dataset.access!==undefined&&form.dataset.access!==token))throw new Error('Доступ или состояние изменились. Откройте приказ заново.');
      if(kind==='cadence')action={type:'cadence_configure',anchor:utc(d.anchor),reason:'Начало кампании назначено ведущим'};
      if(kind.startsWith('feature-')){
        const [planet,effect]=id.split('/');
        if(kind==='feature-priority'){
          const planets=Object.keys(d).filter(k=>k.startsWith('priority')).map(k=>d[k]).filter(Boolean);
          if(new Set(planets).size!==planets.length)throw new Error('Каждую планету можно выбрать только один раз.');
          action={type:'feature_priority',planets};
        }
        if(kind==='feature-transit')action={type:'feature_transit',planet,side:d.side,enabled:d.enabled==='true',reason:'Решение ведущего о праве прохода'};
        if(kind==='feature-independence')action={type:'feature_independence',planet,administrationWithdrawn:d.administrationWithdrawn==='on',reason:'Ведущий подтвердил вывод администрации'};
        if(kind==='feature-upkeep')action={type:'feature_upkeep',planet};
        if(kind==='feature-asset'){
          const asset={name:d.name,side:d.side,kind:d.kind,planet,surviving:true,wounded:d.condition==='wounded',damaged:d.condition==='damaged',garrison:d.kind==='garrison'};
          if(d.stage!=='')asset.stage=Number(d.stage);
          action={type:'feature_asset',asset,reason:'Ведущий добавил силы на планету'};
        }
        if(kind.startsWith('feature-task-')){action={type:'feature_task',id,next:kind.slice(13),reason:'Ведущий подтвердил этап'};if(d.destination){const t=s().features?.tasks?.find(x=>x.id===id);const asset=s().features?.assets?.find(x=>x.id===t?.asset);action.destination=d.destination;}if(d.transport)action.transport=d.transport;if(d.operation)action.operation=d.operation;}
        if(kind==='feature-use'){action={type:'feature_use',planet,effect,reason:'Применено в штабе'};for(const key of ['side','asset','recipient','target','operation','domain','snapshot','transport','batch','repairPoint'])if(d[key])action[key]=d[key];if(d.stage!==undefined)action.stage=Number(d.stage);if(d.destination)action.destination=d.destination;if(d.observed!==undefined)action.observed=d.observed==='on';if(d.pathOpen!==undefined)action.pathOpen=d.pathOpen==='on';if(effect==='aura')action.targets=new FormData(form).getAll('targets');}
      }
      if(kind==='split'||kind==='merge')action={type:'formation_'+kind+'_request',unit:id,reason:kind==='split'?'Запрошено разделение соединения.':'Запрошено объединение частей.'};
      if(kind==='configure')action=configureAction(form,d,id);
      if(kind==='recover'){
        const u=unit(id),choices=u?recoveryChoices(u):{assets:[],services:[]};
        const asset=choices.assets.find(x=>x.id===d.asset),service=choices.services.find(x=>x.id===d.service&&x.asset===d.asset);
        if(!asset||!service)throw new Error('Выберите реальную уцелевшую цель и её ещё не учтённую завершённую услугу.');
        const health=number(d.health,'Восстанавливаемая прочность',true);
        if(health>asset.recoverableHealth)throw new Error('Прирост превышает подтверждённую восстановимую долю этой цели.');
        action={type:'formation_recover',unit:id,asset:d.asset,service:d.service,health,reason:'Ведущий учёл завершённое восстановление.'};
      }
      if(kind==='loss')action={type:'formation_loss',unit:id,power:Number(d.power),reason:d.reason};
      if(kind==='reject')action={type:'formation_reject',id,reason:d.reason};
      if(kind==='confirm'){
        action={type:'formation_confirm',id,reason:'Ведущий подтвердил исполнение'};const selects=Array.from(form.querySelectorAll('[data-allocation]'));
        if(selects.length){if(selects.some(x=>x.value===''))throw new Error('Назначьте каждую реальную единицу одной из двух частей.');action.allocations=[[],[]];for(const x of selects)action.allocations[Number(x.value)].push(x.dataset.allocation);}
      }
      if(!action)return;button.disabled=true;await shell.submit(action);
    }catch(ex){if(token===shell.accessKey?.())error.textContent=ex.message||'Не удалось выполнить действие.'}finally{button.disabled=false;}
  });
  window.RimCampaign={connect(api){shell=api},timeline,formationActions,formationRequests,rotationHelp,inventoryOptions,features,planetFeatures,calendar(){edit('cadence','')},clear(){},date,local};
})();
