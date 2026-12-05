/* Battle and withdrawal views use only the server's permitted projection. */
(() => {
  'use strict';
  let shell;
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const rows=v=>Array.isArray(v)?v:Object.values(v||{});
  const state=()=>shell.session().state;
  const model=()=>state().combat||{};
  const fmt=v=>v==null?'Не подтверждено':new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(v);
  const date=v=>v?window.RimCampaign.date(v):'Не назначено';
  const localExact=v=>v?new Date(Date.parse(v)+3*3600000).toISOString().slice(0,23):'';
  const planet=id=>state().planets?.find(p=>p.id===id)?.name||id||'Не задана';
  const force=id=>state().formations?.units?.find(u=>u.id===id);
  const units=()=>rows(model().units);
  const canIssue=u=>Boolean(u&&(model().canManage||model().side===u.side)&&(u.canCommand??force(u.id)?.canCommand??u.canRetreat??model().canManage));
  const canRetreat=u=>Boolean(u&&u.canRetreat===true&&canIssue(u));
  const installationObjects=()=>rows(state().installations?.objects);
  const structures=()=>installationObjects().filter(o=>o.kind==='structure');
  const structureName=(id,objects=installationObjects())=>objects.find(o=>o.id===id)?.title||id||'Сооружение';
  const structuresAt=pid=>structures().filter(o=>o.planet===pid&&!o.inBaseG);
  const garrisonObjects=(pid,stage,sector)=>{const g=rows(model().garrisons).find(g=>g.planet===pid);return g?installationObjects().filter(o=>(o.kind==='infrastructure'||o.kind==='structure'&&o.inBaseG)&&o.planet===pid&&o.stage===Number(stage)&&o.side===g.side&&(!o.sector||!sector||o.sector===sector)):[];};
  const retreatPhases=new Set(['ordered','blocked','retreat_blocked','loading','transit','interrupted']);
  const activeRetreat=u=>rows(model().retreats).find(r=>r.unit===u&&retreatPhases.has(r.status));
  const unitName=id=>force(id)?.name||units().find(u=>u.id===id)?.name||id;
  const note=v=>'<p class="line-hint">'+esc(v)+'</p>';
  const button=(label,action,id='')=>window.RIM_OFFLINE?'':'<button type="button" class="btn-lite" data-combat="'+esc(action)+'" data-id="'+esc(id)+'">'+esc(label)+'</button>';
  const input=(name,label,type='text',value='',extra='')=>'<label class="field"><span>'+esc(label)+'</span><input name="'+esc(name)+'" type="'+type+'" value="'+esc(value)+'" '+extra+'></label>';
  const select=(name,label,options,value='')=>'<label class="field"><span>'+esc(label)+'</span><select name="'+esc(name)+'">'+options.map(([id,text])=>'<option value="'+esc(id)+'"'+(String(value)===String(id)?' selected':'')+'>'+esc(text)+'</option>').join('')+'</select></label>';
  const check=(name,label,checked=false)=>'<label class="check"><input type="checkbox" name="'+esc(name)+'"'+(checked?' checked':'')+'> '+esc(label)+'</label>';
  const choice=(name,value,label,checked=false)=>'<label class="check"><input type="checkbox" name="'+esc(name)+'" value="'+esc(value)+'"'+(checked?' checked':'')+'> '+esc(label)+'</label>';
  const reason=()=>'<label class="field"><span>Фактическое основание</span><textarea name="reason" required maxlength="2000"></textarea></label>';
  const profileNames={infantry:'Пехотная армия',armor:'Танковая армия',artillery:'Артиллерийская армия',assault:'Штурмовая армия',heavy_fleet:'Тяжёлый ударный флот',landing_fleet:'Десантный флот',defense_fleet:'Оборонительный флот'};
  const statusNames={active:'В бою',battle:'В бою',combat:'В бою',retreating:'Отступает',ordered:'Приказ отхода',interrupted:'Выход прерван',blocked:'Отход заблокирован',retreat_blocked:'Отход заблокирован',loading:'Эвакуируется',evacuating:'Эвакуируется',transit:'В пути',arrived:'Прибыл',ready:'На позиции',incapacitated:'Небоеспособен',destroyed:'Небоеспособен',unplaced:'Позиция не задана',closed:'Контакт завершён',disengaged:'Вышел из контакта',completed:'Завершено',pending:'Ожидает исполнения',superseded:'Перенесён на действующие части'};
  const structureTypes={position:'Укреплённая позиция',artillery:'Артиллерийская батарея',antiAir:'ПВО',antiLanding:'ПДО',shield:'Локальный щит'};
  const sideNames={republic:'Республика',cis:'КНС',neutral:'Независимые силы'};
  const targetKinds=[['ground','Наземные цели'],['armor','Бронетехника'],['air','Воздушные цели'],['aircraft','Авиация'],['transport','Транспорт'],['landing_transport','Десантный транспорт'],['capital_ship','Крупные корабли']];
  const sourceKinds=[['external_artillery','Внешний артиллерийский огонь'],['external_air','Внешний авиационный удар'],['internal','Огонь внутри защиты'],['other','Другой источник']];
  function health(row){
    const h=row.health,m=row.maxHealth,hasH=Number.isFinite(h)&&h>=0,hasMax=Number.isFinite(m)&&m>0;
    const valid=hasH&&hasMax&&h<=m;
    const label=(hasH?fmt(h):'не подтверждена')+' / '+(hasMax?fmt(m):'не подтверждён');
    const message=hasH&&hasMax&&h>m?'Текущая прочность выше максимальной. Нужна проверка записи ведущим.':!valid?'Нет подтверждённых данных о текущей или максимальной прочности.':'';
    return '<div class="integrity-meter"><div><span>Прочность (ХП)</span><strong>'+esc(label)+'</strong></div>'+(valid?'<progress max="'+esc(m)+'" value="'+esc(h)+'" class="'+(h<=m*.5?'integrity-low':'')+'" aria-label="Прочность '+esc(fmt(h)+' из '+fmt(m))+'"></progress>':note(message))+'</div>';
  }
  function powerStats(row){
    const val=v=>Number.isFinite(v)?fmt(v):'Нет подтверждённых данных';
    const current=row.currentPower??row.power;
    const title=row.parentId?'Лимит всей семьи':'Максимальная мощь';
    return '<dl class="campaign-kv"><div><dt>Текущая мощь</dt><dd>'+esc(val(current))+'</dd></div><div><dt>'+title+'</dt><dd>'+esc(val(row.maxPower))+'</dd></div></dl>';
  }
  const componentName=(row,i)=>row.title||row.name||(/:integrity$/.test(row.id||'')?'Основной состав':'Компонент №'+(i+1));
  const truth={available:'Готовность',supplied:'Снабжение',mobile:'Возможность движения',canDisengage:'Возможность разрыва контакта'};
  function positionAction(u,d){
    const action={unit:u.id},domain=u.kind==='fleet'?'space':'ground';
    if(d.planet){
      if(u.planet&&d.planet!==u.planet)throw new Error('Для другой системы нужна переброска.');
      if(d.stage==null||d.stage===''||!stageOptions(d.planet,domain).some(([i])=>i===Number(d.stage)))throw new Error('Выберите подтверждённый объект системы.');
      Object.assign(action,{planet:d.planet,stage:Number(d.stage),domain});
    }
    for(const k of Object.keys(truth)){const checked=d[k]==='on';if(checked!==Boolean(u[k]))action[k]=checked;}
    if(d.transportLoad!=null&&d.transportLoad!==''){const load=Number(d.transportLoad);if(load!==u.transportLoad){if(!Number.isFinite(load)||load<=0)throw new Error('Укажите положительный погрузочный объём.');action.transportLoad=load;}}
    return action;
  }
  function positionSummary(u,action){
    const value=(k,v)=>v===true?'подтверждена':v===false?'не подтверждена':'нет сведений';
    const facts=Object.keys(truth).filter(k=>Object.hasOwn(action,k)).map(k=>truth[k]+': '+value(k,u[k])+' → '+value(k,action[k]));
    if(Object.hasOwn(action,'transportLoad'))facts.push('Погрузочный объём: '+fmt(u.transportLoad)+' → '+fmt(action.transportLoad));
    if(action.planet)facts.push('Позиция: '+planet(action.planet)+' · '+stageOptions(action.planet,action.domain).find(([i])=>i===action.stage)?.[1]);
    else facts.push('Позиция не изменится.');
    return facts.join(' · ');
  }
  function positionDraft(form,u){
    const name=key=>form.elements.namedItem(key);
    const pid=name('planet').value,st=name('stage'), domain=u.kind==='fleet'?'space':'ground';
    const wrap=form.querySelector('[data-position-stage]');
    wrap.hidden=!pid;st.disabled=!pid;
    if(st.dataset.planet!==pid){
      const chosen=pid===u.planet&&Number.isInteger(u.stage)?String(u.stage):'';
      st.innerHTML=[['','Выберите подтверждённый объект'],...stageOptions(pid,domain)].map(([id,t])=>'<option value="'+esc(id)+'"'+(String(id)===chosen?' selected':'')+'>'+esc(t)+'</option>').join('');
      st.dataset.planet=pid;
    }
    const preview=form.querySelector('[data-position-preview]'), submit=form.querySelector('[type=submit]');
    try {const action=positionAction(u,Object.fromEntries(new FormData(form)));preview.textContent=positionSummary(u,action);submit.disabled=Object.keys(action).length===1;}
    catch(ex){preview.textContent=ex.message;submit.disabled=true;}
  }
  function retreatOrigin(u){
    return u?.planet&&!['unplaced','transit','closed','split','destroyed','interrupted'].includes(u.status)&&state().planets?.some(p=>p.id===u.planet)?u.planet:'';
  }
  function retreatChoices(u,path){
    const current=path.at(-1), neighbor=new Set();
    if(!current)return [];
    const site=state().planets?.find(p=>p.id===current);
    const knownBlock=pid=>rows(model().blockades).some(b=>b.active===true&&b.canBlock===true&&b.planet===pid&&b.side!==u.side);
    if(path.length===1&&u.kind!=='fleet'&&(site?.blocked||knownBlock(current)))return [];
    const closed=new Set((state().blockedEdges||[]).map(([a,b])=>[a,b].sort().join('|')));
    for(const e of state().edges||[]){const [a,b]=Array.isArray(e)?e:[e.from??e.a,e.to??e.b];
      const next=a===current?b:b===current?a:null;
      if(next&&!e.blocked&&!path.includes(next)&&!closed.has([a,b].sort().join('|')))neighbor.add(next);
    }
    return rows(state().planets).filter(p=>{
      if(!neighbor.has(p.id)||p.blocked||knownBlock(p.id))return false;
      const orbit=p.stages?.[0]?.owner;
      if(p.owner==='neutral')return (p.transitSides||[]).includes(u.side)&&['neutral',u.side].includes(orbit);
      return p.corridor===u.side||p.owner===u.side&&(orbit==null||orbit===u.side);
    }).map(p=>[p.id,p.name]);
  }
  function validateRetreat(u,path){
    const origin=retreatOrigin(u);
    if(!origin||path[0]!==origin)throw new Error('Маршрут должен начинаться в подтверждённой позиции соединения.');
    if(path.length<2)throw new Error('Выберите соседнюю систему для отхода.');
    if(path.some((id,i)=>i>0&&!retreatChoices(u,path.slice(0,i)).some(([key])=>key===id)))throw new Error('Участок закрыт или недоступен. Выберите другой маршрут.');
    const dest=rows(state().planets).find(p=>p.id===path.at(-1));
    if(dest.owner!==u.side&&dest.owner!=='neutral')throw new Error('Продолжите до своей системы или доступного независимого места сбора.');
    return path;
  }
  const routeLegKey=(a,b)=>[a,b].sort().join('|');
  function routeLeg(a,b){
    return (state().edges||[]).some(e=>{const [x,y]=Array.isArray(e)?e:[e.from??e.a,e.to??e.b];return routeLegKey(a,b)===routeLegKey(x,y);});
  }
  function retreatBlockMessage(reason,combat=model()){
    return typeof reason==='string'&&reason&&(combat.canManage||reason.startsWith('Не подтверждено время перелёта:'))?reason:'Проверьте возможность выхода и маршрут.';
  }
  function formationRetreat(state,formation){
    const c=state.combat;
    if(!c||!formation.side||!c.canManage&&c.side!==formation.side)return null;
    const u=rows(c.units).find(x=>x.id===formation.id&&x.side===formation.side);
    if(!u)return null;
    const active=retreatPhases.has(u.retreat?.status)&&u.retreat.status===u.status?u.retreat:
      rows(c.retreats).find(r=>r.unit===u.id&&r.side===u.side&&retreatPhases.has(r.status)&&r.status===u.status);
    if(!active)return null;
    const blocked=['blocked','retreat_blocked','interrupted'].includes(active.status);
    return {record:active,reason:blocked?retreatBlockMessage(u.blockedReason||active.blockedReason,c):''};
  }
  function retreatStatus(r){
    if(!r)return 'Сервер не подтвердил состояние приказа.';
    if(r.status==='blocked'||r.status==='interrupted')return (statusNames[r.status]||'Отход задержан')+': '+retreatBlockMessage(r.blockedReason);
    if(r.status==='transit')return 'Соединение в пути.'+(r.arrivalAt?' Расчётное прибытие: '+date(r.arrivalAt)+'.':'');
    if(r.status==='loading')return 'Погрузка начата. Перелёт начнётся только после её завершения и повторной проверки.';
    if(r.status==='arrived')return 'Прибытие подтверждено.';
    if(r.status==='destroyed')return r.blockedReason||'Соединение утратило боеспособность при выходе.';
    return (statusNames[r.status]||'Приказ записан')+'. Отправление ещё не подтверждено.';
  }
  const retreatRecord=(state,id)=>rows(state?.combat?.retreats).findLast(r=>r.unit===id);
  function retreatTiming(path){
    if(!model().canManage||path.length<2)return '';
    const data=state().features?.routes||{};
    return '<ul class="line-hint" aria-label="Подтверждённое время перелёта по участкам">'+path.slice(1).map((b,i)=>{
      const a=path[i],key=routeLegKey(a,b),hours=data[key]?.hours,known=Number.isFinite(hours)&&hours>0;
      return '<li>'+esc(planet(a)+' → '+planet(b))+': '+(known?esc(fmt(hours))+' ч':'время участка перелёта не подтверждено. '+button('Указать время участка','route-time',key))+'</li>';
    }).join('')+'</ul>';
  }
  function retreatDraft(form){
    form.dataset.retreatBlocked='';
    const status=form.querySelector('[data-retreat-feedback]');if(status)status.textContent='';
    const submit=form.querySelector('[type=submit]');
    if(submit)submit.textContent=form.dataset.combatForm==='retreat'?'Проверить и отдать приказ':'Подтвердить';
  }
  async function checkRetreat(action){
    const session=shell.session();
    const d=await shell.fetch('/api/preview',{method:'POST',
      headers:{'Content-Type':'application/json','X-CSRF-Token':session.csrf||''},
      body:JSON.stringify({action,version:session.version})});
    return retreatRecord(d.state,action.unit);
  }

  function retreatFields(u,path){
    const options=retreatChoices(u,path);
    let status='Выберите соседнюю доступную систему.';
    if(path.length>1){try{validateRetreat(u,path);status='Маршрут выбран. Перед отправкой сервер проверит путь, блокаду, транспорт и погрузку.';}catch(ex){status=ex.message;}}
    else if(!options.length)status='С этой позиции нет доступных соседних систем по сведениям штаба.';
    return note('Начало маршрута: '+planet(path[0]))+
      (path.length>1?note('Выбранный путь: '+path.map(planet).join(' → '))+retreatTiming(path):'')+
      '<input type="hidden" name="route" value="'+esc(path.join(','))+'">'+(options.length?select('routeHop',path.length>1?'Добавить промежуточный участок':'Следующая система',[['','Выберите соседнюю систему'],...options]):'')+
      (path.length>1?button('Убрать последнюю систему','retreat-remove'):'')+'<p class="line-hint" aria-live="polite">'+esc(status)+'</p>';
  }
  function retreatUpdate(form,u,path){
    const host=form.querySelector('[data-retreat-route]');
    host.innerHTML=retreatFields(u,path);
    retreatDraft(form);
    let allowed=false;
    try{validateRetreat(u,path);allowed=true;}catch{}
    form.querySelector('[type=submit]').disabled=!allowed;
  }

  function components(row){
    const list=rows(row.healthComponents);if(!list.length)return '';
    return '<div class="table-scroll"><table><thead><tr><th scope="col">Часть</th><th scope="col">Мощность</th><th scope="col">Прочность</th></tr></thead><tbody>'+list.map((x,i)=>'<tr><td>'+esc(componentName(x,i))+'</td><td>'+esc(fmt(x.power))+'</td><td>'+esc(fmt(x.health)+' / '+fmt(x.maxHealth))+'</td></tr>').join('')+'</tbody></table></div>';
  }
  function structureCard(o,objects=structures(),observed=false){
    const shield=o.type==='shield';
    const capacity=shield&&Number.isFinite(o.health)&&Number.isFinite(o.maxHealth)&&o.maxHealth>0?Math.min(25,Math.max(0,25*o.health/o.maxHealth)):null;
    return '<article class="combat-garrison" data-combat-installation="'+esc(o.id)+'"'+(observed?' data-observed-installation':'')+'><div class="campaign-heading"><h3>'+esc(o.title||structureTypes[o.type]||o.id)+'</h3><span class="tag">'+esc(structureTypes[o.type]||'Сооружение')+'</span></div>'+note(o.id+' · '+(sideNames[o.side]||o.side||'Сторона неизвестна'))+health(o)+note('Сектор: '+(o.sector||'Не подтверждён'))+(shield?note('Защищаемый объект: '+structureName(o.protectedObject,objects))+note('Сила P: 0. Щит применяется к внешнему артиллерийскому и авиационному урону по указанному объекту.')+(capacity==null?'':note('При подтверждённой работоспособности доля поглощения такого урона: до '+fmt(capacity)+'%.')):note('Сила установки P: '+fmt(o.power)))+(o.inBaseG?note('Входит в местный пакет G. Отдельно к силе гарнизона не прибавляется.'):note('Отдельное сооружение; состав местного G сохраняется.'))+(o.suppressed?'<p class="combat-warning">Установка подавлена.</p>':'')+(o.status?note('Состояние: '+(statusNames[o.status]||o.status)):'')+'</article>';
  }
  function lossLabel(l){
    const label=l.unit?unitName(l.unit):l.installation?structureName(l.installation):planet(l.planet);
    return label+': '+fmt(l.damage)+(Number.isFinite(l.beforeShield)?' · До щита: '+fmt(l.beforeShield):'')+(Number.isFinite(l.shieldAbsorbed)&&l.shieldAbsorbed>0?' · Поглощено щитом: '+fmt(l.shieldAbsorbed):'');
  }
  function calculation(b){
    if(!model().canManage)return '';
    const rate=rows(model().rates?.battles).find(x=>x.battle===b.id),strengths=rate?.strengths||b.assessment?.strengths;
    const logs=rows(model().ledger).filter(x=>x.battle===b.id);
    const targets=rows(rate?.targets);
    return '<details class="combat-history" data-combat-calculation="'+esc(b.id)+'"><summary>Расчёт и полный журнал потерь</summary>'+(strengths?note('Сила сторон в расчётном промежутке: '+Object.entries(strengths).map(([side,value])=>(sideNames[side]||side)+' · S '+fmt(value)).join(' / ')):note(b.mode==='manual'?'Потери этого контакта подтверждены по фактическому игровому результату.':'Расчёт силы для текущего промежутка ещё не сформирован.'))+(rate?note('Суммарная потеря слабой стороны за час контакта до защиты: '+fmt(rate.hourlyLoss)):'')+(targets.length?'<div class="table-scroll"><table><thead><tr><th>Цель</th><th>Потеря H / час до щита</th><th>Доля поглощения</th><th>Потеря H / час после щита</th></tr></thead><tbody>'+targets.map(t=>'<tr><td>'+esc(t.installation?structureName(t.installation):t.unit?unitName(t.unit):planet(t.planet))+'</td><td>'+esc(fmt(t.rawHourlyLoss))+'</td><td>'+esc(fmt((t.shieldFraction||0)*100))+'%</td><td>'+esc(fmt(t.hourlyLoss))+'</td></tr>').join('')+'</tbody></table></div>':'')+(logs.length?'<div class="table-scroll"><table><thead><tr><th>Промежуток</th><th>Общая потеря H</th><th>Распределение</th></tr></thead><tbody>'+logs.map(x=>'<tr><td>'+esc(date(x.fromAt)+' — '+date(x.toAt))+'</td><td>'+esc(fmt(x.damage))+'</td><td>'+esc(rows(x.losses).map(lossLabel).join('; '))+'</td></tr>').join('')+'</tbody></table></div>':note('В этом контакте потери ещё не применялись.'))+'</details>';
  }
  function manualResult(uid){
    const u=force(uid)||{},parts=rows(u.healthComponents);
    return '<fieldset data-manual-unit="'+esc(uid)+'"><legend>'+esc(unitName(uid))+'</legend>'+select('resultMode:'+uid,'Способ фиксации',[['loss','Только фактическая потеря прочности'],['confirmed','Согласованный остаток состава и прочности']],'loss').replace('<select ','<select data-result-mode ')+input('damage:'+uid,'Потеря прочности','number',0,'min="0" step="any" data-combat-loss="'+esc(uid)+'"')+'<div data-confirmed-result hidden>'+input('resultHealth:'+uid,'Подтверждённый остаток прочности H','number',u.health??'','min="0" step="any" data-result-health')+input('resultPower:'+uid,'Подтверждённый остаток мощности P','number',u.currentPower??'','min="0" step="any" data-result-power')+note('Если меняется P, подтвердите остатки того же физического состава. Учитываемые отдельно усиления не дублируются в базовом составе.')+(u.roster||[]).map((r,i)=>input('roster:'+uid+':'+i,'Остаток P · '+r.id,'number',r.power,'min="0" step="any" data-roster-power="'+i+'"')).join('')+(parts.length>1?note('Для неоднородного соединения сохраняются отдельные прочности частей. Общий H будет суммой этих строк.')+parts.map((x,i)=>'<fieldset><legend>'+esc(x.id)+'</legend>'+input('partPower:'+uid+':'+i,'Остаток P части','number',x.power,'min="0" step="any" data-component-power="'+i+'"')+input('partHealth:'+uid+':'+i,'Остаток H части','number',x.health,'min="0" step="any" data-component-health="'+i+'"')+'</fieldset>').join(''):'')+'</div></fieldset>';
  }
  function guides(s){
    const list=rows(s.guides),a=s.access||{};
    const side=a.side||s.combat?.side;
    const intro=side==='republic'?(a.republicCommander?'Как командир Республики, начни с «Военного совета»: там голосования и доступные задачи. В «Операциях» смотри вылеты 5-й армии. Автономным соединениям вручную приказы не выдаются.':'Ты видишь обстановку Республики. Карта, брифинги и опубликованные решения доступны для чтения; командирские действия требуют отдельного допуска.'):side==='cis'?(a.cisCommander?'В «Военном совете» командиры КНС выбирают действия своих соединений. По мелким закупкам у бойцов есть отдельное голосование.':'Смотри разрешённые сводки КНС. Голос по мелкой закупке доступен только тогда, когда командир открыл голосование.'):s.combat?.staff?'Как ведущий, выбирай нужную сторону и проверяй её допуски. Боевые результаты и готовность записываются только по подтверждённым данным.':'В справочнике описано, что видно без игрового допуска и как начать.';
    return '<section class="panel combat-guide"><h2>Руководство вашей стороны</h2>'+note(intro)+'<a class="combat-guide-link" href="#reference">Открыть справочник на сайте</a>'+(list.length?'<details><summary>Дополнительные документы</summary>'+note('Документ может требовать отдельного доступа. Для начала игры достаточно справочника на сайте.')+list.map(g=>'<a class="combat-guide-link" href="'+esc(g.url)+'" target="_blank" rel="noopener noreferrer">'+esc(g.title)+'</a>').join('')+'</details>':'')+'</section>';
  }
  function formationActions(u){
    if(!u||window.RIM_OFFLINE)return {orders:'',staff:''};
    const retreat=activeRetreat(u.id);
    const onPosition=Boolean(retreatOrigin(u));
    const orders=[
      canRetreat(u)&&onPosition?button(retreat?'Уточнить маршрут отхода':'Приказать отход','retreat',u.id):'',
      canIssue(u)&&u.retreatLocked&&!retreat&&onPosition?button('Вернуть в строй','resume',u.id):''
    ].join('');
    const staff=model().canManage?[
      !['transit','interrupted','closed','split','destroyed','battle','combat','active'].includes(u.status)
        ?button('Положение и готовность','position',u.id):'',
      onPosition?button('Подготовить путь отхода','retreat-plan',u.id):'',
      retreat?.status==='interrupted'?button('Продолжить фактический переход','transit',retreat.id):''
    ].join(''):'';
    return {orders,staff};
  }
  function garrisonCard(g){
    return '<article class="combat-garrison" data-garrison="'+esc(g.planet)+'"><div class="campaign-heading"><h3>'+esc(planet(g.planet))+'</h3><span class="tag">G · '+esc(fmt(g.power))+'</span></div>'+health(g)+note('Один местный гарнизонный пакет. Распределение между объектами сохраняет общий остаток.')+(g.contribution!=null?note('Фактический вклад гарнизона: '+fmt(g.contribution)):'')+(g.review?'<p class="combat-warning">'+esc(g.review)+'</p>':'')+(model().canManage?button('Фактический гарнизон','garrison',g.planet):'')+'</article>';
  }
  function battleCard(b){
    const participants=rows(b.participants);
    const counts=participants.map(p=>unitName(p.unit||p.id)).filter(Boolean);
    const losses=rows(b.ownLosses);
    const objects=structures().filter(o=>(b.installations||[]).includes(o.id));
    return '<article class="combat-battle" data-combat-battle="'+esc(b.id)+'"><div class="campaign-heading"><div><h3>'+esc(planet(b.planet))+' · '+esc(b.domain==='space'?'Космос':'Наземный бой')+'</h3>'+note(b.description||b.id)+'</div><span class="tag">'+esc(statusNames[b.status]||b.status||'Боевой контакт')+'</span></div>'+note('Режим: '+(b.mode==='auto'?'расчёт по времени контакта':'результат игрового события'))+(b.sector?note('Сектор контакта: '+b.sector):'')+(counts.length?note('Разрешённые участники: '+counts.join(', ')):'')+(objects.length?'<details class="combat-history"><summary>Отдельные сооружения этого контакта · '+objects.length+'</summary><div class="combat-grid">'+objects.map(o=>structureCard(o)).join('')+'</div></details>':'')+(b.resolvedUntil?note('Обработано до: '+date(b.resolvedUntil)):'')+(b.incomplete||b.blockReason?'<p class="combat-warning">'+esc(b.incomplete||b.blockReason)+'</p>':'')+calculation(b)+(losses.length?'<ul class="combat-events">'+losses.map(x=>'<li>'+esc(x.installation?structureName(x.installation):x.unit?unitName(x.unit):planet(x.planet))+' · потеря прочности '+esc(fmt(x.damage))+(Number.isFinite(x.shieldAbsorbed)&&x.shieldAbsorbed>0?' · Поглощено щитом: '+esc(fmt(x.shieldAbsorbed)):'')+'</li>').join('')+'</ul>':'')+(model().canManage&&b.status!=='closed'?'<div class="btn-row">'+button('Участники и условия','configure',b.id)+(b.mode==='manual'?button('Результат события','manual',b.id):'')+button('Завершить контакт','close',b.id)+'</div>':'')+'</article>';
  }
  function view(s){
    const c=s.combat;
    if(!c)return '<section class="panel combat-panel"><h2>Бои и гарнизоны</h2>'+note('Сведения пока не опубликованы.')+'</section>';
    const b=rows(c.battles),g=rows(c.garrisons),r=rows(c.retreats),objects=structures();
    const controls=c.canManage&&!s.ended&&!s.campaignInfo?.archived
      ?'<div class="btn-row">'+button('Зарегистрировать бой','create')+button('Орбитальная блокада','blockade')+'</div>':'';
    const header='<div class="combat-intro"><h2>Боевые контакты</h2>'+controls+'</div>';
    const battles=b.length?'<div class="combat-list">'+b.map(battleCard).join('')+'</div>':note('Подтверждённых контактов нет.');
    const retreats=r.length?'<details class="combat-history"><summary>Приказы отхода · '+r.length+'</summary>'+r.map(x=>
      '<article><strong>'+esc(unitName(x.unit))+'</strong>'+note(statusNames[x.status]||'Состояние не подтверждено')+
      (x.blockedReason?note(retreatBlockMessage(x.blockedReason)):x.reason?note(x.reason):'')+
      (x.arrivalAt?note('Расчётное прибытие · '+date(x.arrivalAt)):'')+
      (c.canManage&&!s.ended&&!s.campaignInfo?.archived&&x.status==='interrupted'?button('Продолжить фактический переход','transit',x.id):'')+'</article>').join('')+'</details>':'';
    const garrisons=g.length?'<div class="combat-grid">'+g.map(garrisonCard).join('')+'</div>':note('Сведения о местных гарнизонах не раскрыты.');
    const defenses=objects.length?'<h3 class="combat-subtitle">Сооружения и локальные щиты</h3><div class="combat-grid">'+objects.map(o=>structureCard(o)).join('')+'</div>':'';
    return '<section class="panel combat-panel">'+header+battles+retreats+'<h3 class="combat-subtitle">Местные гарнизоны</h3>'+garrisons+defenses+'</section>';
  }
  function planetDetails(pid){
    const g=rows(model().garrisons).find(x=>x.planet===pid),objects=structures().filter(o=>o.planet===pid);
    const installations=objects.length?'<div class="dossier-block combat-planet"><h3>Сооружения у объектов</h3><div class="combat-grid">'+objects.map(o=>structureCard(o)).join('')+'</div></div>':'';
    if(!g){
      const o=(state().defense?.observations||[]).filter(x=>x.planet===pid&&x.combat).sort((a,b)=>Date.parse(a.observedAt)-Date.parse(b.observedAt)).at(-1);
      if(!o)return installations;
      const observed=rows(o.combat.installations);
      return '<details class="combat-history"><summary>Наблюдавшиеся боевые силы · '+esc(o.stale?'исторический снимок устарел':'снимок разведки')+'</summary>'+note('Наблюдение: '+date(o.observedAt))+(o.combat.garrison?'<h3>Гарнизон на момент наблюдения</h3>'+health(o.combat.garrison)+note('Сила пакета G: '+fmt(o.combat.garrison.power)):'')+rows(o.combat.units).map(x=>'<article><strong>'+esc(x.id)+'</strong>'+health(x)+note((profileNames[x.profile]||x.profile||'Профиль неизвестен')+' · P: '+fmt(x.power))+'</article>').join('')+(observed.length?'<h3>Сооружения на момент наблюдения</h3><div class="combat-grid">'+observed.map(x=>structureCard(x,observed,true)).join('')+'</div>':'')+note('Это сохранённое наблюдение. Последующие изменения противника в него не подставляются.')+'</details>'+installations;
    }
    const present=units().filter(u=>u.planet===pid&&u.domain!=='space'&&!['transit','closed','destroyed','incapacitated'].includes(u.status));
    return '<div class="dossier-block combat-planet"><h3>Гарнизон и участвующие силы</h3>'+health(g)+note('Местный пакет G: '+fmt(g.power))+(g.contribution!=null?note('Вклад гарнизона: '+fmt(g.contribution)):'')+(present.length?note('Присутствуют: '+present.map(x=>unitName(x.id)).join(', ')):note('Прибытие дополнительной армии не подтверждено.'))+note('В конкретный бой входят только силы у нужного объекта. Гарнизон не восстанавливается при смене стадии.')+'</div>'+installations;
  }
  function show(title,kind,id,body,disabled=false){
    shell.modal(title,'<form class="fields" data-combat-form="'+esc(kind)+'" data-id="'+esc(id)+'" data-version="'+esc(shell.session().version)+'" data-access="'+esc(shell.accessKey?.()??'')+'">'+body+reason()+'<div id="form-error" class="errorbox" role="alert"></div><button type="submit" class="btn primary"'+(disabled?' disabled':'')+'>'+(kind==='retreat'?'Проверить и отдать приказ':kind==='route-time'?'Сохранить время участка':'Подтвердить')+'</button></form>','Учёт боевых действий');
  }
  const worlds=()=>rows(state().planets).map(p=>[p.id,p.name]);
  const allForces=()=>rows(state().formations?.units).filter(u=>u.id!=='rep_army4'&&u.status!=='closed'&&u.status!=='split').map(u=>[u.id,u.name]);
  function blockadeFleets(active){
    if(active)return units().filter(u=>u.canEstablishBlockade===true);
    return rows(model().blockades).filter(b=>b.active).map(b=>({id:b.unit,planet:b.planet,name:unitName(b.unit)}));
  }
  function updateBlockade(form){
    const active=form.elements.blockadeMode.value==='establish';
    const fleets=blockadeFleets(active),options=fleets.map(u=>[u.id,u.name+' · '+planet(u.planet)]);
    const fields=form.querySelector('[data-blockade-fleets]');
    fields.innerHTML=options.length?select('unit',active?'Флот и подтверждённая орбита':'Флот и блокируемый мир',options)
      +(active?'<label class="check"><input type="checkbox" name="canBlock" required> Подтверждаю, что флот способен перекрывать выход</label>':'')
      :note(active?'Нет доступного флота на подтверждённой орбите. Проверьте позицию, боеспособность и назначенные задачи флота.':'Зарегистрированных действующих блокад нет.');
    form.querySelector('[type="submit"]').disabled=!options.length;
  }
  const transports=()=>[['','Не выбран'],...rows(state().features?.assets).filter(a=>a.kind==='transport'&&!a.lost&&a.surviving!==false).map(a=>[a.id,a.id+' · '+planet(a.planet)+' · вместимость '+fmt(a.capacity)])];
  function stageOptions(pid,domain){return (state().planets?.find(p=>p.id===pid)?.stages||[]).map((x,i)=>[i,x.name||'Объект '+(i+1)]).filter(([i])=>!domain||(i===0)===(domain==='space'));}
  function participantRow(p={}){
    const c=p.conditions||{};
    return '<fieldset data-combat-participant><legend>Участвующее соединение</legend>'+select('participantUnit','Реальная часть',allForces(),p.unit)+select('participantTask','Задача',[['attack','Наступление'],['defend','Оборона']],p.task||'attack')+'<details><summary>Подтверждённые условия профильного бонуса</summary>'+check('openTerrain','Открытая местность',c.openTerrain)+check('vehicleRoute','Путь пригоден для техники',c.vehicleRoute)+check('fortified','Штурмуется укреплённый объект',c.fortified)+check('firePositions','Огневые позиции готовы',c.firePositions)+check('spotting','Корректировка действует',c.spotting)+check('firstLanding','Первая боевая фаза высадки',c.firstLanding)+check('delivered','Силы фактически доставлены',c.delivered)+check('defenseTask','Назначена оборонительная задача',c.defenseTask)+check('heldOrbit','Удерживаемая орбита',c.heldOrbit)+check('station','Оборона станции',c.station)+check('ownConvoy','Прикрытие своего конвоя',c.ownConvoy)+'</details>'+button('Удалить участника','remove-participant')+'</fieldset>';
  }
  function supportRow(p={}){return '<fieldset data-combat-support><legend>Выделенная поддержка с орбиты</legend>'+select('supportUnit','Десантный флот',allForces().filter(([id])=>force(id)?.profile==='landing_fleet'),p.unit)+input('supportFraction','Доля доступной силы, от 0 до 0,2','number',p.fraction??.2,'min="0" max="0.2" step="0.01" required')+input('supportPhysicalIds','ID реально выделенных кораблей или отрядов через запятую','text',(p.physicalIds||[]).join(', '),'required')+check('orbitAccess','Подтверждён орбитальный доступ',p.conditions?.orbitAccess)+check('coordination','Подтверждено взаимодействие с землёй',p.conditions?.coordination)+button('Удалить поддержку','remove-support')+'</fieldset>';}
  function damageObjectOptions(pid,stage,pool,sector){
    return (pool==='garrison'?garrisonObjects(pid,stage,sector):structuresAt(pid)).map(o=>[o.id,structureName(o.id)+' · '+(o.sector||'Весь объект')]);
  }
  function damageSourceRow(pid,stage,p={},sector=''){
    const pool=p.pool||(!structuresAt(pid).length?'garrison':'installation');
    return '<fieldset class="combat-history" data-combat-damage-source><legend>Подтверждённый источник урона</legend>'+select('damagePool','К каким силам относится урон',[['installation','Отдельная установка'],['garrison','Выделенный гарнизон G у защищаемого объекта']],pool)+select('damageObject','Реальный защищаемый объект',damageObjectOptions(pid,stage,pool,sector),p.object)+select('damageKind','Происхождение урона',sourceKinds,p.kind||'external_artillery')+input('damageFraction','Доля общего урона этих сил, от 0 до 1','number',p.fraction??0,'min="0" max="1" step="any" required')+check('damageExternal','Огонь пришёл извне защищаемого объекта',p.external??true)+button('Удалить источник','remove-damage-source')+'</fieldset>';
  }
  function structureFields(pid,current={}){
    const objects=structuresAt(pid),selected=current.installations||[];
    const stage=current.stage??stageOptions(pid,current.domain||'ground')[0]?.[0];
    const corridors=rows(state().military?.corridors).filter(r=>r.planet===pid).map(r=>[r.id,(r.title||r.id)+(r.sector?' · '+r.sector:'')]);
    const sources=Object.entries(current.damageSources||{}).flatMap(([key,records])=>records.map(p=>({...p,pool:key.startsWith('garrison:')?'garrison':'installation'})));
    return input('sector','Реальный сектор контакта','text',current.sector||'','maxlength="200"')+select('landingCorridor','Подтверждённый коридор высадки',[['','Не выбран'],...corridors],current.landingCorridor||'')+'<fieldset class="combat-history"><legend>Отдельные сооружения в этом секторе</legend>'+(objects.length?objects.map(o=>choice('installations',o.id,structureName(o.id)+' · '+(structureTypes[o.type]||o.type)+' · '+(o.sector||'Сектор не задан'),selected.includes(o.id))).join(''):note('Отдельные сооружения этого мира не зарегистрированы.'))+note('Выбираются реальные установки указанного сектора. Силы, уже включённые в G, учитываются в строке гарнизона.')+'</fieldset><details class="combat-history"><summary>Фактические виды целей и происхождение урона</summary>'+Object.entries(sideNames).map(([side,label])=>'<fieldset><legend>'+esc(label)+'</legend>'+targetKinds.map(([kind,title])=>choice('targets:'+side,kind,title,(current.targetKinds?.[side]||[]).includes(kind))).join('')+'</fieldset>').join('')+note('Доли источников относятся к общему урону одной цели и в сумме не превышают 1. Для G доли всех защищаемых объектов суммируются в одном гарнизонном пакете. Щит применяется сервером только к подтверждённому внешнему артиллерийскому или авиационному урону.')+'<div data-combat-damage-sources>'+sources.map(p=>damageSourceRow(pid,stage,p,current.sector)).join('')+'</div>'+button('Добавить источник урона','add-damage-source')+'</details>';
  }
  function formBattleContext(form){
    const b=rows(model().battles).find(x=>x.id===form.dataset.id)||{};
    return {planet:form.querySelector('[name="planet"]')?.value||b.planet,stage:form.querySelector('[name="stage"]')?.value??b.stage,sector:form.querySelector('[name="sector"]')?.value||''};
  }
  function refreshDamageObjects(form,source){
    const context=formBattleContext(form),sources=source?[source]:form.querySelectorAll('[data-combat-damage-source]');
    for(const row of sources){const target=row.querySelector('[name="damageObject"]'),selected=target.value,pool=row.querySelector('[name="damagePool"]').value;target.innerHTML=damageObjectOptions(context.planet,context.stage,pool,context.sector).map(([value,label])=>'<option value="'+esc(value)+'"'+(value===selected?' selected':'')+'>'+esc(label)+'</option>').join('');}
  }
  function manualStructure(id){
    const o=structures().find(x=>x.id===id);if(!o)return '';
    return '<fieldset class="combat-history"><legend>'+esc(structureName(id))+' · '+esc(structureTypes[o.type]||'Сооружение')+'</legend>'+health(o)+input('installationDamage:'+id,'Фактический урон до применения подтверждённого щита','number',0,'min="0" max="'+esc(o.health)+'" step="any" data-installation-loss="'+esc(id)+'"')+note('Записывается отдельно от потерь армий и местного G. Поглощение учитывается по источникам урона, заданным в условиях этого боя.')+'</fieldset>';
  }
  function edit(kind,id){
    if(window.RIM_OFFLINE||!model())return;
    const c=model(),u=units().find(x=>x.id===id)||force(id),b=rows(c.battles).find(x=>x.id===id),admin=c.canManage;
    if(kind==='remove-participant'||kind==='remove-support')return;
    if(kind==='route-time'){
      const [a,b]=String(id||'').split('|');
      if(!admin||!a||!b||!routeLeg(a,b))return;
      show('Подтвердить время участка · '+planet(a)+' → '+planet(b),kind,id,
           note('Укажите подтверждённое игровое время этого участка. Длительность доставки снабжения не подставляется. Уже записанный заблокированный приказ может начать исполняться сразу после сохранения, если других препятствий нет.')+
           input('hours','Время участка, часы','number',state().features?.routes?.[id]?.hours??'','min="0.000001" max="8760" step="any" required'));return;
    }
    if(kind==='retreat'||kind==='retreat-plan'){
      if(!u||(kind==='retreat'?!canRetreat(u):!admin))return;
      const origin=retreatOrigin(u);
      if(!origin){shell.modal('Отход недоступен',note('Позиция не подтверждена или соединение уже в пути. Сначала проверьте фактическое положение.'));return;}
      const plan=c.retreatPlans?.[id]||activeRetreat(id)?.plan||{},path=[origin];
      if(plan.route?.[0]===origin)for(const step of plan.route.slice(1)){if(!retreatChoices(u,path).some(([key])=>key===step))break;path.push(step);}
      let allowed=false;try{validateRetreat(u,path);allowed=true;}catch{}
      show(kind==='retreat'?'Приказ на отход · '+unitName(id):'Подготовка маршрута · '+unitName(id),kind,id,
           '<div data-retreat-route>'+retreatFields(u,path)+'</div>'+(u.kind==='fleet'?note('Флот уходит своим ходом: отдельный транспорт не нужен.'):
             select('transport','Действительный транспорт',transports(),plan.transport)+(admin?input('loadingHours','Фактическое время погрузки, часы','number',plan.loadingHours??'','min="0" step="any"'):''))+
           '<p class="combat-warning" data-retreat-feedback aria-live="polite"></p>',!allowed);return;
    }
    if(kind==='resume'&&u&&canIssue(u)){show('Вернуться к задачам · '+unitName(id),kind,id,note('Доступно после фактического прибытия и восстановления боеспособности. Новый приказ не лечит соединение.'));return;}
    if(!admin)return;
    if(kind==='transit'){const r=rows(c.retreats).find(x=>x.id===id);if(!r||r.status!=='interrupted')return;show('Продолжение прерванного перехода',kind,id,note('Нужны восстановленный путь и фактически сохранившийся транспорт. Остаток пути отсчитывается заново с момента подтверждения.')+input('remainingHours','Подтверждённое оставшееся время пути, часы','number','','min="0.001" step="any" required'));return;}
    if(kind==='position'&&u){
      const choices=u.planet?worlds().filter(([key])=>key===u.planet):worlds();
      show('Положение и готовность · '+unitName(id),kind,id,
        note('Текущая позиция: '+(u.planet?planet(u.planet):'не подтверждена')+'. Можно уточнить готовность без изменения позиции.')+
        select('planet','Фактическая система',[['','Не менять позицию'],...choices])+
        '<div data-position-stage hidden>'+select('stage','Подтверждённый объект',[['','Выберите подтверждённый объект']]).replace('<select ','<select disabled ')+'</div>'+
        check('mobile','Соединение способно двигаться',u.mobile===true)+check('canDisengage','Имеется возможность разорвать контакт',u.canDisengage===true)+
        check('available','Подтверждена боевая готовность',u.available)+check('supplied','Подтверждено снабжение',u.supplied)+
        input('transportLoad','Требуемая вместимость для состава','number',u.transportLoad??'','min="0.001" step="any"')+
        '<p class="line-hint" data-position-preview aria-live="polite">Пока ничего не изменено. Позиция не изменится.</p>',true);return;
    }
    if(kind==='blockade'){
      const mode=!blockadeFleets(true).length&&blockadeFleets(false).length?'release':'establish';
      show('Фактическая орбитальная блокада',kind,'',select('blockadeMode','Действие',[['establish','Установить блокаду'],['release','Снять блокаду']],mode)+'<div data-blockade-fleets aria-live="polite"></div>',true);
      updateBlockade(document.querySelector('[data-combat-form="blockade"]'));return;
    }
    if(kind==='garrison'){const g=rows(c.garrisons).find(x=>x.planet===id);show('Гарнизон · '+planet(id),kind,id,health(g||{})+input('health','Подтверждённая сохранившаяся прочность','number',g?.health??'','required min="0" max="100" step="any"')+select('side','Сторона реального гарнизона',[['republic','Республика'],['cis','КНС'],['neutral','Независимый мир']],g?.side)+input('deployedAssets','При усилении или смене стороны: ID фактически выделенных местных сил','text')+note('Повышение уровня обороны и захват сами по себе не создают свежие войска.'));return;}
    if(kind==='create'||kind==='configure'){
      if(kind==='configure'&&(!b||b.status==='closed'))return;
      const current=b||{},pid=current.planet||worlds()[0]?.[0];
      const refs=[['','Самостоятельно подтверждённый контакт'],...rows(state().council?.pendingBattles).map(x=>[x.id,x.task||x.id]),...rows(state().operations).filter(x=>x.status==='active').map(x=>[x.id,x.title||x.id])];
      show(kind==='create'?'Зарегистрировать реальный боевой контакт':'Изменить состав с текущего момента',kind,id,(kind==='create'?select('planet','Мир',worlds(),pid)+select('stage','Объект',stageOptions(pid,current.domain||'ground'),current.stage)+select('domain','Пространство боя',[['ground','Земля'],['space','Космос']],current.domain||'ground')+select('mode','Способ определения потерь',[['manual','По фактическому игровому результату'],['auto','По формуле и времени контакта']],current.mode||'manual')+select('ref','Связанный фактический эпизод',refs,current.ref):note(planet(current.planet)+' · '+(current.domain==='space'?'Космос':'Земля')))+input('description','Опубликованное описание контакта','text',current.description||'','maxlength="1500"')+'<div data-combat-participants>'+((current.participants||[]).length?current.participants:[{},{}]).map(participantRow).join('')+'</div>'+button('Добавить участника','add-participant')+input('garrisonFraction','Доля единого гарнизона в этом бою, от 0 до 1','number',current.garrisons?.[0]?.fraction??0,'min="0" max="1" step="any"')+'<div data-combat-supports>'+(current.supports||[]).map(supportRow).join('')+'</div>'+button('Добавить десантную поддержку','add-support')+'<div data-combat-structure-fields>'+structureFields(pid,current)+'</div>'+note('Один и тот же состав не может полностью участвовать в двух боях. Смена участников начинает новый расчётный промежуток.'));return;
    }
    if(kind==='manual'&&b&&b.mode==='manual'&&b.status!=='closed'){
      const targets=(b.participants||[]).map(p=>p.unit);show('Фактический результат · '+planet(b.planet),kind,id,input('fromAt','Начало подтверждаемого промежутка, Москва','datetime-local',localExact(b.resolvedUntil||b.startedAt),'required readonly step="any"')+input('toAt','Конец подтверждаемого промежутка, Москва','datetime-local',localExact(new Date().toISOString()),'required step="any"')+targets.map(manualResult).join('')+(b.installations||[]).map(manualStructure).join('')+input('garrisonDamage','Урон участвующему гарнизону до подтверждённого щита','number',0,'min="0" step="any"')+input('description','Опубликованное описание результата','text','','maxlength="1500"')+note('Результат применяется только к ещё не разрешённому промежутку ручного боя. Повторный урон за то же время запрещён.'));return;
    }
    if(kind==='close'&&b)show('Завершение боевого контакта',kind,id,note('Фиксируется прекращение контакта. Контроль всей планеты и её объектов отдельно подтверждается по фактическому исходу.'));
  }
  document.addEventListener('click',e=>{
    const b=e.target.closest('[data-combat]');if(!b||!shell||window.RIM_OFFLINE)return;
    const k=b.dataset.combat,form=b.closest('[data-combat-form]');
    if(k==='retreat-remove'&&form){const id=form.dataset.id,u=units().find(x=>x.id===id)||force(id);
      const path=form.elements.namedItem('route').value.split(',');if(path.length>1)path.pop();retreatUpdate(form,u,path);return;}
    if(k==='add-participant'&&form){form.querySelector('[data-combat-participants]').insertAdjacentHTML('beforeend',participantRow());return;}
    if(k==='add-support'&&form){form.querySelector('[data-combat-supports]').insertAdjacentHTML('beforeend',supportRow());return;}
    if(k==='add-damage-source'&&form&&model().canManage){const c=formBattleContext(form);form.querySelector('[data-combat-damage-sources]').insertAdjacentHTML('beforeend',damageSourceRow(c.planet,c.stage,{},c.sector));return;}
    if(k==='remove-participant'){b.closest('[data-combat-participant]')?.remove();return;}
    if(k==='remove-support'){b.closest('[data-combat-support]')?.remove();return;}
    if(k==='remove-damage-source'){b.closest('[data-combat-damage-source]')?.remove();return;}
    edit(k,b.dataset.id);
  });
  document.addEventListener('change',e=>{
    const resultRow=e.target.closest('[data-manual-unit]');if(resultRow&&e.target.matches('[data-result-mode]')){const confirmed=e.target.value==='confirmed';resultRow.querySelector('[data-confirmed-result]').hidden=!confirmed;resultRow.querySelector('[data-combat-loss]').closest('label').hidden=confirmed;return;}
    const form=e.target.closest('[data-combat-form]');if(!form)return;
    if(e.target.name==='blockadeMode'){updateBlockade(form);return;}
    if(form.dataset.combatForm==='position'){const id=form.dataset.id,u=units().find(x=>x.id===id)||force(id);if(u)positionDraft(form,u);return;}
    if(e.target.name==='routeHop'){const id=form.dataset.id,u=units().find(x=>x.id===id)||force(id),path=form.elements.namedItem('route').value.split(',');
      if(e.target.value&&retreatChoices(u,path).some(([key])=>key===e.target.value))path.push(e.target.value);
      retreatUpdate(form,u,path);return;}
    if(form.dataset.combatForm==='retreat'&&['transport','loadingHours','reason'].includes(e.target.name)){retreatDraft(form);return;}
    if(e.target.name==='damagePool'){refreshDamageObjects(form,e.target.closest('[data-combat-damage-source]'));return;}
    if(!['planet','domain','stage','sector'].includes(e.target.name))return;
    const target=form.querySelector('select[name="stage"]');if(target&&['planet','domain'].includes(e.target.name))target.innerHTML=stageOptions(form.querySelector('[name="planet"]')?.value,form.querySelector('[name="domain"]')?.value).map(([v,t])=>'<option value="'+v+'">'+esc(t)+'</option>').join('');
    if(e.target.name==='planet'){const fields=form.querySelector('[data-combat-structure-fields]');if(fields)fields.innerHTML=structureFields(e.target.value,{stage:Number(target?.value),domain:form.querySelector('[name="domain"]')?.value});}
    refreshDamageObjects(form);
  });
  document.addEventListener('submit',async e=>{
    const form=e.target.closest('[data-combat-form]');if(!form||!shell)return;e.preventDefault();if(window.RIM_OFFLINE)return;
    const submit=form.querySelector('[type="submit"]'),error=form.querySelector('.errorbox'),key=shell.accessKey?.();error.textContent='';
    try{
      if(form.dataset.access!==String(shell.accessKey?.()??'')||Number(form.dataset.version)!==Number(shell.session().version))throw new Error('Состояние или доступ изменились. Откройте форму заново.');
      const data=new FormData(form),d=Object.fromEntries(data),kind=form.dataset.combatForm,id=form.dataset.id;
      const u=units().find(x=>x.id===id)||force(id),battle=rows(model().battles).find(x=>x.id===id);
      if(!['create','configure','manual','close','retreat','retreat-plan','resume','position','blockade','garrison','transit','route-time'].includes(kind))throw new Error('Неизвестное боевое действие.');
      if(kind==='retreat'?!canRetreat(u):kind==='resume'?!canIssue(u):!model().canManage)throw new Error('У вас нет права на это действие с выбранным соединением или боем.');
      if(['configure','manual','close'].includes(kind)&&(!battle||battle.status==='closed'))throw new Error('Действующий боевой контакт не найден.');
      if(kind==='manual'&&battle.mode!=='manual')throw new Error('Этот контакт разрешается по времени. Ручной результат недоступен.');
      const split=v=>String(v||'').split(',').map(x=>x.trim()).filter(Boolean);
      const at=v=>new Date(v+(v.length===16?':00':'')+'+03:00').toISOString();
      const number=(v,label,min=0,max=Infinity)=>{const n=Number(v);if(!Number.isFinite(n)||n<min||n>max)throw new Error(label+': укажите конечное число от '+min+(Number.isFinite(max)?' до '+max:'')+'.');return n;};
      let action={type:'combat_'+kind.replace(/-/g,'_'),reason:d.reason};
      if(kind==='route-time'){
        const [a,b]=String(id).split('|');
        if(!a||!b||!routeLeg(a,b))throw new Error('Этот участок не входит в карту.');
        action={type:'feature_route',a,b,hours:number(d.hours,'Продолжительность участка',0.000001,8760),reason:d.reason};
      }
      if(['retreat','retreat-plan'].includes(kind)){action.unit=id;action.route=validateRetreat(u,split(d.route));if(d.transport)action.transport=d.transport;if(d.loadingHours!==undefined&&d.loadingHours!=='')action.loadingHours=Number(d.loadingHours);}
      if(kind==='resume')Object.assign(action,{unit:id,task:'hold'});
      if(kind==='transit')Object.assign(action,{id,result:'resume',remainingHours:Number(d.remainingHours)});
      if(kind==='position'){const change=positionAction(u,d);if(Object.keys(change).length===1)throw new Error('Сначала измените готовность или подтвердите позицию.');Object.assign(action,change);}
      if(kind==='blockade'){
        const active=d.blockadeMode==='establish',fleet=blockadeFleets(active).find(x=>x.id===d.unit);
        if(!fleet)throw new Error('Выберите флот с подходящей орбитой или зарегистрированной блокадой.');
        Object.assign(action,{unit:fleet.id,planet:fleet.planet,active,canBlock:active&&d.canBlock==='on'});
      }
      if(kind==='garrison')Object.assign(action,{planet:id,health:Number(d.health),side:d.side,deployedAssets:split(d.deployedAssets)});
      if(['create','configure'].includes(kind)){
        action.description=d.description;
        action.participants=Array.from(form.querySelectorAll('[data-combat-participant]')).map(row=>{const f=Object.fromEntries(Array.from(row.querySelectorAll('input,select')).map(x=>[x.name,x.type==='checkbox'?x.checked:x.value]));const conditions={};for(const flag of ['openTerrain','vehicleRoute','fortified','firePositions','spotting','firstLanding','delivered','defenseTask','heldOrbit','station','ownConvoy'])conditions[flag]=Boolean(row.querySelector('[name="'+flag+'"]')?.checked);return {unit:f.participantUnit,task:f.participantTask,conditions};});
        action.supports=Array.from(form.querySelectorAll('[data-combat-support]')).map(row=>({unit:row.querySelector('[name="supportUnit"]').value,fraction:Number(row.querySelector('[name="supportFraction"]').value),physicalIds:split(row.querySelector('[name="supportPhysicalIds"]').value),conditions:{orbitAccess:row.querySelector('[name="orbitAccess"]').checked,coordination:row.querySelector('[name="coordination"]').checked}}));
        const pid=kind==='create'?d.planet:battle?.planet,stage=kind==='create'?Number(d.stage):battle?.stage;
        const fraction=number(d.garrisonFraction,'Доля гарнизона',0,1);
        action.garrisons=fraction>0?[{planet:pid,fraction}]:[];
        action.installations=data.getAll('installations');
        if(new Set(action.installations).size!==action.installations.length)throw new Error('Одна установка учитывается в бою один раз.');
        const sector=String(d.sector||'').trim();
        if(action.installations.length&&!sector)throw new Error('Укажите реальный сектор для участвующих сооружений.');
        if(sector)action.sector=sector;
        for(const ident of action.installations){
          const obj=structuresAt(pid).find(x=>x.id===ident);
          if(!obj||obj.sector!==sector)throw new Error('Выберите отдельное сооружение указанного мира и сектора, не включённое в G.');
          if(rows(model().battles).some(x=>x.id!==id&&x.status==='active'&&(x.installations||[]).includes(ident)))throw new Error('Установка уже участвует в другом действующем бою.');
        }
        action.targetKinds={};
        for(const side of Object.keys(sideNames)){
          const kinds=data.getAll('targets:'+side);
          if(kinds.some(v=>!targetKinds.some(([k])=>k===v)))throw new Error('Выберите подтверждённые виды целей.');
          if(kinds.length)action.targetKinds[side]=[...new Set(kinds)];
        }
        action.damageSources={};
        for(const row of form.querySelectorAll('[data-combat-damage-source]')){
          const object=row.querySelector('[name="damageObject"]').value,source=row.querySelector('[name="damageKind"]').value;
          const targetPool=row.querySelector('[name="damagePool"]')?.value||'installation';
          if(!sourceKinds.some(([kind])=>kind===source)||!['garrison','installation'].includes(targetPool))throw new Error('Выберите реальное происхождение и получателя урона.');
          if(targetPool==='garrison'){
            const target=garrisonObjects(pid,stage,sector).find(o=>o.id===object);
            if(!action.garrisons.length||!target||target.sector&&target.sector!==sector)throw new Error('Защита G требует выделенного гарнизона и его объекта на этой стадии, стороне и в секторе.');
          }else if(!action.installations.includes(object))throw new Error('Источник урона должен относиться к выбранной реальной установке.');
          const fraction=number(row.querySelector('[name="damageFraction"]').value,'Доля источника урона',0,1),external=row.querySelector('[name="damageExternal"]').checked;
          const pool=action.damageSources[targetPool==='garrison'?'garrison:'+pid:'installation:'+object]??=[];
          pool.push({object,kind:source,fraction,external});
          if(pool.reduce((sum,r)=>sum+r.fraction,0)>1+1e-9)throw new Error('Суммарные доли урона одной установки или пакета G не могут превышать 1.');
        }
        if(d.landingCorridor){if(!rows(state().military?.corridors).some(r=>r.id===d.landingCorridor&&r.planet===pid))throw new Error('Выберите подтверждённый коридор этого мира.');action.landingCorridor=d.landingCorridor;}
        if(kind==='create'){Object.assign(action,{planet:d.planet,stage:Number(d.stage),domain:d.domain,mode:d.mode});if(d.ref)action.ref=d.ref;}else action.id=id;
      }
      if(kind==='manual'){
        const losses=[],results=[];
        for(const row of form.querySelectorAll('[data-manual-unit]')){
          const uid=row.dataset.manualUnit,source=force(uid)||{};
          if(row.querySelector('[data-result-mode]').value==='loss'){losses.push({unit:uid,damage:Number(row.querySelector('[data-combat-loss]').value)});continue;}
          const result={unit:uid,health:Number(row.querySelector('[data-result-health]').value)};
          const power=row.querySelector('[data-result-power]');
          if(power&&power.value!==''){
            result.power=Number(power.value);
            result.roster=(source.roster||[]).map((x,i)=>({...x,power:Number(row.querySelector('[data-roster-power="'+i+'"]').value)}));
          }
          if((source.healthComponents||[]).length>1){
            result.healthComponents=source.healthComponents.map((x,i)=>({...x,health:Number(row.querySelector('[data-component-health="'+i+'"]').value),power:Number(row.querySelector('[data-component-power="'+i+'"]').value)}));
            result.health=result.healthComponents.reduce((sum,x)=>sum+x.health,0);
          }
          results.push(result);
        }
        const installationLosses=[],seen=new Set();
        for(const row of form.querySelectorAll('[data-installation-loss]')){
          const ident=row.dataset.installationLoss,obj=structures().find(o=>o.id===ident);
          if(!obj||!(battle.installations||[]).includes(ident)||seen.has(ident))throw new Error('Проверьте уникальные сооружения этого боя.');
          seen.add(ident);
          installationLosses.push({id:ident,damage:number(row.value,'Потеря прочности сооружения',0,obj.health)});
        }
        Object.assign(action,{id,fromAt:battle.resolvedUntil||battle.startedAt,toAt:at(d.toAt),losses,results,installationLosses,garrisonDamage:number(d.garrisonDamage,'Потеря прочности гарнизона')});
      }
      if(kind==='manual'&&d.description?.trim())action.description=d.description.trim();
      if(kind==='close')action.id=id;
      const validateNumbers=value=>{if(typeof value==='number'&&!Number.isFinite(value))throw new Error('В числовых полях нужны конечные значения.');if(value&&typeof value==='object')Object.values(value).forEach(validateNumbers);};
      validateNumbers(action);
      submit.disabled=true;
      if(kind==='retreat'){
        const fingerprint=JSON.stringify(action), preview=await checkRetreat(action);
        if(!form.isConnected||key!==shell.accessKey?.()||Number(form.dataset.version)!==Number(shell.session().version))return;
        if(!preview)throw new Error('Сервер не подтвердил состояние приказа. Повторите проверку.');
        const message=retreatStatus(preview),blocked=['blocked','interrupted','destroyed'].includes(preview.status);
        if(blocked&&form.dataset.retreatBlocked!==fingerprint+message){
          form.dataset.retreatBlocked=fingerprint+message;
          form.querySelector('[data-retreat-feedback]').textContent=message+' Приказ ещё не сохранён.';
          submit.textContent=preview.status==='destroyed'?'Подтвердить приказ с потерей боеспособности':'Сохранить заблокированный приказ';return;
        }
        if(await shell.submit(action,'Приказ отхода записан.')){
          const status=retreatRecord(shell.session().state,id);
          shell.modal('Фактическое состояние отхода · '+unitName(id),note(retreatStatus(status)),'Учёт боевых действий');
        }
      }else await shell.submit(action,kind==='route-time'?'Время участка перелёта подтверждено.':undefined);
    }catch(ex){if(key===shell.accessKey?.())error.textContent=ex.message||'Не удалось применить действие.'}finally{if(form.dataset.combatForm==='position'){const id=form.dataset.id,u=units().find(x=>x.id===id)||force(id);if(u&&form.isConnected)positionDraft(form,u);}else submit.disabled=false;}
  });
  window.RimCombat={connect(api){shell=api},view,guides,planetDetails,health,profileNames,componentName,powerStats,components,positionAction,positionSummary,validateRetreat,retreatStatus,retreatTiming,formationRetreat,formationActions,clear(){}};
})();
