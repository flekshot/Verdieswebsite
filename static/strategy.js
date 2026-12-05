/* Purchases, separate offensives, diplomatic agreements and observation-bound defense. */
(() => {
  'use strict';
  let shell;
  const esc=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
  const sides={republic:'Республика',cis:'КНС'};
  const equipment={infantry:'Пехотные подразделения',lightArmor:'Лёгкая бронемашина',armor:'Бронетанковые подразделения',artillery:'Артиллерийские подразделения',air:'Авиационная поддержка',reserve:'Резерв'};
  const goods={recon:'Разведка планеты',sabotage:'Диверсия',armor:'Бронетехника',air:'Авиационная поддержка',orbital:'Орбитальная поддержка'};
  const results={success:'Успех',partial:'Частичный успех',failure:'Поражение',withdrawn:'Отход'};
  const statuses={active:'Действует',available:'Готово к назначению',assigned:'Назначено на бой',used:'Участие завершено',expired:'Срок истёк',superseded:'Эффект заменён подтверждённым изменением',pending:'Ожидает результата',done:'Учтено',resolved:'Завершено'};
  const benefitNames={free_group:'Бесплатная группа I',hypori_discount:'Скидка 5 ОР на группу I',group_discount:'Скидка 3 ОР на группу',equipment_discount:'Скидка 2 ОР',free_recon:'Бесплатная разведка',free_sabotage:'Бесплатная диверсия'};
  const tier=n=>['','I','II','III'][n]||n;
  const state=()=>shell.session().state;
  const model=()=>state().strategy||{};
  const staff=()=>Boolean(model().staff)&&!window.RIM_OFFLINE;
  const fullPreview=()=>Boolean(window.RIM_OFFLINE&&window.RIM_PREVIEW_ADMIN&&model().staff);
  const world=(s,pid)=>s.planets.find(p=>p.id===pid);
  const planetName=(s,pid)=>world(s,pid)?.name||pid||'—';
  const btn=(label,action,id='',pid='')=>'<button type="button" class="btn-lite" data-strategy-action="'+esc(action)+'" data-id="'+esc(id)+'" data-planet="'+esc(pid)+'">'+esc(label)+'</button>';
  const note=text=>'<p class="line-hint">'+esc(text)+'</p>';
  const box=(title,body)=>'<section class="panel strategy-panel"><h2>'+esc(title)+'</h2>'+body+'</section>';
  const mini=(title,body)=>'<section class="world-brief strategy-mini"><h4>'+esc(title)+'</h4>'+body+'</section>';
  const row=body=>'<article class="strategy-row">'+body+'</article>';
  const field=(name,label,body)=>'<label class="field"><span>'+esc(label)+'</span>'+body+'</label>';
  const input=(name,label,type='text',attrs='',value='')=>field(name,label,'<input name="'+esc(name)+'" type="'+type+'" value="'+esc(value)+'" '+attrs+'>');
  const select=(name,label,values,selected='')=>field(name,label,'<select name="'+esc(name)+'">'+values.map(([id,text])=>'<option value="'+esc(id)+'"'+(String(id)===String(selected)?' selected':'')+'>'+esc(text)+'</option>').join('')+'</select>');
  const area=(name,label,value='')=>field(name,label,'<textarea name="'+esc(name)+'" required maxlength="1000">'+esc(value)+'</textarea>');
  const sideSelect=(selected='republic')=>select('side','Сторона',Object.entries(sides),selected);
  const compositionText=composition=>Object.entries(composition||{}).map(([k,n])=>(equipment[k]||k)+' × '+n).join(' · ');
  const people=composition=>esc(compositionText(composition));
  const controlList=controls=>'<div class="btn-row">'+controls.filter(Boolean).join('')+'</div>';
  const date=x=>window.RimCampaign.date(x);
  const dated=o=>o?.observedAt?'Наблюдение · '+date(o.observedAt):'Время наблюдения не подтверждено';
  const age=o=>o?.ageHours==null?'Возраст неизвестен':'Возраст · '+window.RimAudit.number(Math.round(o.ageHours*10)/10)+' ч';
  const storeLink=()=>state().commerce?.shops?.length?'<a class="btn-lite" href="#commerce">Открыть магазины</a>':'';
  const shield='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 4 6v5c0 5 4 8 8 10 4-2 8-5 8-10V6Z" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>';
  function defense(p){
    const k=p.defenseKnowledge;
    if(p.defense==null)return '<div class="defense-reading"><b>'+(fullPreview()?'Оборона не задана в данных кампании':'Оборона неизвестна')+'</b>'+note(fullPreview()?'В полном предпросмотре показаны все сохранённые значения.':k?.stale?'Снимок устарел · '+dated(k)+' · '+age(k)+'.':'Требуется разведка или подтверждённый боевой контакт.')+'</div>';
    const total=p.defenseTotal??p.defense,extra=k?.extra||0;
    return '<div class="defense-reading"><span class="ordinary-shields" aria-label="'+esc(window.RimAudit.quantity(total,['щит','щита','щитов']))+'">'+shield.repeat(Math.min(5,total))+'<b>'+esc(total)+'</b></span>'+note('Базовый уровень '+tier(p.defense)+(extra?' + '+window.RimAudit.quantity(extra,['дополнительный щит','дополнительных щита','дополнительных щитов']):'')+(k?.legacy?' · сохранённый результат прежней редакции':''))+(k?.own?note('Актуальные сведения своей стороны'):k?.source==='Учёт ведущего'?note('Актуальный учёт ведущего'):note(dated(k)+' · '+age(k)+(k?.expiresAt?' · до '+date(k.expiresAt):'')))+'</div>';
  }
  function groupBadge(g){
    return '<span class="offensive-badge '+(g.side==='cis'?'cis':'republic')+'" aria-label="'+esc(sides[g.side])+' · группа '+tier(g.tier)+'">'+'⚔\uFE0E'.repeat(g.tier)+'</span>';
  }
  function groupCard(s,g){
    return row('<div class="strategy-title">'+groupBadge(g)+'<div><b>'+esc(g.title)+'</b>'+note(sides[g.side]+' · уровень '+tier(g.tier)+' · '+planetName(s,g.planet))+'</div></div>'+
      note(g.status==='resolved'?'Завершена · '+(results[g.outcome]||g.outcome):'Операция в работе')+note('Запуск · ход '+g.turn+' · '+g.cost+' ОР')+
      '<p class="strategy-composition">'+people(g.composition)+'</p>'+
      (g.composition?.reserve?note('Численность резерва задаётся при подготовке операции.'):'' )+
      (g.status==='resolved'?note(g.report||'')+note('Остатки · '+compositionText(g.remaining)):'')+
      controlList([btn('Карточка группы','group',g.id),btn('Открыть систему','world','',g.planet)]));
  }
  function armies(s){
    const d=s.strategy;if(!d)return '';
    return box('Отдельные наступательные группы',note('Одна цена оплачивает запуск и состав группы. Уцелевшие силы учитываются по её результату.')+storeLink()+
      (d.groups.length?d.groups.slice().reverse().map(g=>groupCard(s,g)).join(''):note('Доступных вам отдельных операций пока нет.')));
  }
  function bonusRow(s,b){
    return row('<b>'+esc(b.name||planetName(s,b.planet))+'</b>'+note(b.description||'')+note(b.status||'')+note(b.periodHours?'Период · '+window.RimAudit.quantity(b.periodHours,['час','часа','часов']):'По условиям возможности')+note(b.available?'Доступность подтверждена':b.nextAt?'Следующая возможность · '+date(b.nextAt):'Начало или условия не подтверждены'));
  }
  function agreementCard(s,a){
    return row('<b>'+esc(planetName(s,a.planet))+' · '+esc(sides[a.side])+'</b>'+note((a.status==='active'?'Действует':'Завершено')+' · '+date(a.startAt||a.startedAt)+' — '+date(a.expiresAt)+' · '+a.cost+' ОР')+note('Доступ к особенностям проверяется по фактическим условиям и сроку соглашения.'));
  }
  function temporaryRow(s,t){
    const active=['available','assigned'].includes(t.status),battle=[...(s.operations||[]),...(s.frontline?.threats||[]),...(s.strategy.groups||[])].find(b=>b.id===t.battle);
    return row('<b>'+esc(planetName(s,t.source))+' · '+esc(sides[t.side])+'</b>'+note((s.assetNames[t.asset]||t.asset)+' × '+t.count)+
      note(statuses[t.status]||t.status)+(t.planet?note('Место участия · '+planetName(s,t.planet)):'')+(t.battle?note('Боёвое событие · '+(battle?.title||'Назначенный бой')):'')+
      note(t.expiresAt?'Срок участия · до '+date(t.expiresAt):'Срок участия не подтверждён')+(t.report?note(t.report):'')+
      (staff()&&active?controlList([t.status==='available'?btn('Назначить на бой','support',t.id):'',t.source==='ord-mantell'?btn('Завершить участие','support-end',t.id):'']):''));
  }
  function economy(s){
    const d=s.strategy;if(!d)return '';
    let html=box('Закупки и доставка',note('Новые покупки оформляются в магазине стороны. Конкретный план, решение командиров, резервирование, оплата и доставка учитываются отдельно.')+storeLink());
    if(d.purchases?.length)html+=box('Подтверждённые услуги',d.purchases.slice().reverse().map(p=>row('<b>'+esc(goods[p.item]||p.item)+' · '+esc(sides[p.side])+'</b>'+note(planetName(s,p.planet)+' · '+p.cost+' ОР')+note(statuses[p.status]||p.status)+(p.report?note(p.report):'')+(staff()&&p.item==='sabotage'&&p.status==='pending'?btn('Подтвердить результат диверсии','sabotage',p.id):''))).join(''));
    html+=box('Соглашения с независимыми мирами',note('Срок соглашения — 72 часа. Цена новой сделки учитывает политические расходы и проверяется магазином.')+((d.agreements||[]).length?d.agreements.slice().reverse().map(a=>agreementCard(s,a)).join(''):note('Разрешённых действующих соглашений пока нет.')));
    if(d.temporary?.length)html+=box('Временная поддержка',d.temporary.map(t=>temporaryRow(s,t)).join(''));
    if(d.disruptions?.length)html+=box('Диверсии и ограничения',d.disruptions.slice().reverse().map(x=>row('<b>'+esc(planetName(s,x.planet))+'</b>'+note(x.description||x.source||'Подтверждённое ограничение')+note(statuses[x.status]||x.status)+note(x.expiresAt?'Действует до '+date(x.expiresAt):'Срок определяется подтверждённым событием'))).join(''));
    if(d.events?.length)html+=box('Журнал стратегических решений',d.events.slice().reverse().map(x=>row(note(x.text)+(x.planet?note(planetName(s,x.planet)):'')+note(date(x.at)))).join(''));
    return html;
  }
  function planet(s,pid){
    const p=world(s,pid);if(!p)return '';let out=mini('Оборона',defense(p)+(staff()?controlList([btn('Записать боевой контакт','observe','',pid)]):''));
    const snapshots=(s.defense?.observations||[]).filter(o=>o.planet===pid);
    if(snapshots.length)out+=mini('Снимки обороны',snapshots.slice().reverse().map(o=>row('<b>'+esc(dated(o))+' · '+esc(window.RimAudit.quantity(o.total,['щит','щита','щитов']))+'</b>'+note(o.source)+note((o.stale?'Устарело · ':'')+age(o))+(o.expiresAt?note('Срок актуальности · до '+date(o.expiresAt)):'')+(staff()?btn('Опубликовать этот снимок','publish',o.id,pid):''))).join(''));
    const d=s.strategy;if(!d)return out;
    const agreements=(d.agreements||[]).filter(a=>a.planet===pid);
    if(agreements.length)out+=mini('Дипломатические соглашения',agreements.slice().reverse().map(a=>agreementCard(s,a)).join(''));
    const groups=(d.groups||[]).filter(g=>g.planet===pid);if(groups.length)out+=mini('Отдельные операции',groups.map(g=>groupCard(s,g)).join(''));
    return out;
  }
  function intel(s){
    const seen=s.defense?.observations||[];
    return box('Наблюдения за обороной',seen.length?seen.slice().reverse().map(o=>row('<b>'+esc(planetName(s,o.planet))+' · '+esc(window.RimAudit.quantity(o.total,['щит','щита','щитов']))+'</b>'+note(dated(o)+' · '+age(o)+' · '+(o.stale?'устарело':'действует'))+note(o.source)+btn('Открыть досье','world','',o.planet))).join(''):note(s.access?.admin||fullPreview()?'Исторические наблюдения ещё не записаны. Текущая оборона всех миров доступна в карточках.':'Снимок появится после разведки или подтверждённого боевого контакта.'));
  }
  function brief(s,pid){
    const p=world(s,pid),d=s.strategy;if(!d||!p)return '';
    const a=(d.agreements||[]).find(a=>a.planet===pid&&a.status==='active');
    return (a?note('Соглашение · '+sides[a.side]+' · до '+date(a.expiresAt)):'')+(d.groups||[]).filter(g=>g.planet===pid&&g.status==='active').map(g=>'<div class="strategy-title">'+groupBadge(g)+'<div>'+btn(g.title,'group',g.id)+note('Отдельная операция · '+(p.stages?.[g.stage]?.name||p.name))+'</div></div>').join('');
  }
  function showForm(kind,title,body,id='',pid='',submit='Подтвердить'){
    shell.modal(title,'<form class="fields" data-strategy-form="'+esc(kind)+'" data-id="'+esc(id)+'" data-planet="'+esc(pid)+'" data-version="'+esc(shell.session().version)+'">'+body+'<div class="errorbox" id="form-error" role="alert"></div><button type="submit" class="btn primary">'+esc(submit)+'</button></form>','Стратегический штаб');
  }
  const planetOptions=(predicate=()=>true)=>state().planets.filter(predicate).map(p=>[p.id,p.name]);
  const stages=(pid,name='stage',predicate=()=>true,selected='')=>select(name,'Объект цели',(world(state(),pid)?.stages||[]).map((o,i)=>[i,o]).filter(([i,o])=>predicate(o,i)).map(([i,o])=>[i,o.name]),selected);
  function eligibleGrants(item,side,level=1){
    const n=state().turn.number;
    return (model().grants||[]).filter(g=>g.side===side&&!g.used&&g.turn<=n&&g.end>=n&&
      (g.agreement?(model().agreements||[]).some(a=>a.id===g.agreement&&a.status==='active'):(model().bonuses||[]).some(b=>b.id===g.source&&b.available))&&
      ((g.kind==='free_group'||g.kind==='hypori_discount')&&item==='group'&&level===1||g.kind==='group_discount'&&item==='group'||g.kind==='equipment_discount'&&['armor','air'].includes(item)||g.kind==='free_recon'&&item==='recon'||g.kind==='free_sabotage'&&item==='sabotage'));
  }
  function discounts(item,side,level=1){
    const rows=new Map();for(const g of eligibleGrants(item,side,level))rows.set(g.agreement||g.source,planetName(state(),g.source)+' · '+benefitNames[g.kind]);
    return [['','Без бонуса'],...rows];
  }
  function quote(item,side,base,token,level=1){
    const g=eligibleGrants(item,side,level).find(g=>(g.agreement||g.source)===token);
    const reduction=g?({free_group:base,hypori_discount:5,group_discount:3,equipment_discount:2,free_recon:base,free_sabotage:base}[g.kind]||0):0;
    return Math.max(0,base-reduction);
  }
  function launchForm(){
    showForm('strategy_launch','Запуск отдельной группы',sideSelect()+select('tier','Уровень',[[1,'I'],[2,'II'],[3,'III']],1)+'<div data-strategy-planets></div><div data-strategy-stages></div>'+input('title','Название операции','text','required maxlength="180"')+'<div data-strategy-bonus></div><div data-strategy-price></div>'+note('КНС может запускать одну такую группу за стратегический ход. Перед запуском проверяются маршруты и доступ к выбранному объекту.'));
    updatePurchaseForm(document.querySelector('[data-strategy-form="strategy_launch"]'),'side');
  }
  function updateLaunch(){
    const f=document.querySelector('[data-strategy-form="strategy_launch"]');if(!f)return;
    const level=Number(f.elements.tier.value),side=f.elements.side.value;
    const base=model().groupCosts[side][level-1],cost=quote('group',side,base,f.elements.bonus.value,level);
    f.querySelector('[data-strategy-price]').innerHTML=note('Полная цена · '+base+' ОР · к оплате '+cost+' ОР · в казне '+state().treasury[side]+' ОР')+'<p class="strategy-composition">'+people(model().compositions[level])+'</p>'+(level===3?note('Резерв — одна составная часть группы. Численность резерва задаётся отдельно.'):'' );
  }
  function buyForm(){
    showForm('strategy_buy','Стратегическая покупка',sideSelect()+select('item','Покупка',Object.entries(goods),'recon')+'<div data-strategy-planets></div><div data-strategy-stages hidden></div><div data-strategy-bonus></div><div data-strategy-price></div>'+note('Расход и использование бонуса фиксируются одной записью.'));
    updatePurchaseForm(document.querySelector('[data-strategy-form="strategy_buy"]'),'item');
  }
  function updatePurchaseForm(f,changed){
    if(!f)return;
    const item=f.elements.item?.value||'group',side=f.elements.side.value,level=Number(f.elements.tier?.value||1);
    if(changed==='side'||changed==='item'){
      const current=f.elements.planet?.value;
      const candidates=planetOptions(p=>!p.isNeutral&&(item==='recon'||['armor','air','orbital'].includes(item)?item==='recon'||p.owner===side&&p.supplied&&!p.blocked:p.stages.some(o=>o.owner!==side&&(item!=='sabotage'||o.working&&!o.destroyed))));
      f.querySelector('[data-strategy-planets]').innerHTML=select('planet',item==='group'?'Цель':'Целевая система',candidates,candidates.some(([id])=>id===current)?current:candidates[0]?.[0]);
    }
    if(['side','item','planet'].includes(changed)){
      const p=world(state(),f.elements.planet.value);
      f.querySelector('[data-strategy-stages]').innerHTML=stages(p?.id,'stage',(o,i)=>o.owner!==side&&(item==='sabotage'?o.working&&!o.destroyed:i===0||p.owner===side||p.stages[i-1].owner===side));
      f.querySelector('[data-strategy-stages]').hidden=!['sabotage','group'].includes(item);
    }
    if(['side','item','tier'].includes(changed)){
      const current=f.elements.bonus?.value;
      f.querySelector('[data-strategy-bonus]').innerHTML=select('bonus','Планетарная возможность',discounts(item,side,level),current);
    }
    if(item==='group')updateLaunch();
    else {
      const base=model().prices[item],cost=quote(item,side,base,f.elements.bonus.value);
      f.querySelector('[data-strategy-price]').innerHTML=note('Тариф · '+base+' ОР · к оплате '+cost+' ОР · в казне '+state().treasury[side]+' ОР')+(['armor','air','orbital'].includes(item)?note('После оплаты одна единица поступает в готовый резерв. Прибытие на позицию оформляется в разделе развёрнутых усилений.'):'' );
    }
    const possible=Boolean(f.elements.planet.value)&&(!['group','sabotage'].includes(item)||f.elements.stage.value!=='');
    f.querySelector('[type=submit]').disabled=!possible;
    if(!possible)f.querySelector('[data-strategy-price]').innerHTML+=note('Нет подходящей цели. Для этой покупки нужны заданные маршруты и стратегические объекты.');
  }
  function configForm(pid){
    const b=model().bonuses.find(b=>b.planet===pid);if(!b)return;const c=b.config||{};
    const earliest=Math.max(state().turn.number,...(model().grants||[]).filter(g=>g.source===pid).map(g=>g.turn+b.period));
    let h=input('firstTurn','Первый ход срабатывания','number','min="'+earliest+'" required',c.firstTurn>=earliest?c.firstTurn:'')+note('Ближайший допустимый первый ход · '+earliest)+area('reason','Основание настройки');
    if(pid==='rishi'){
      const enemies=planetOptions(p=>p.owner==='cis'),p=c.targetPlanet||enemies[0]?.[0];
      h+=select('targetPlanet','Цель автоматической диверсии',enemies,p)+'<div data-strategy-target>'+stages(p,'targetStage',o=>o.owner==='cis',c.targetStage??'')+'</div>'+note('Объект отключается на один стратегический ход. Цель должна принадлежать КНС.');
    }
    if(pid==='ryloth'){
      const deps=state().frontline?.deployments||[];
      h+=select('targetSupport','Поддержка оккупанта на Рилоте',deps.filter(d=>d.planet==='ryloth'&&d.side==='cis'&&d.count>0&&['ground','orbit'].includes(d.domain)&&d.asset!=='orbital').map(d=>[d.id,(state().assetNames[d.asset]||d.asset)+' · '+d.count]),c.targetSupport||'')+note('Ограничение действует на одну битву. Если список пуст, сначала подтвердите прибытие поддержки на Рилот.');
    }
    if(pid==='christophsis')h+=select('heavyAsset','Вид тяжёлого подкрепления',[['','Выберите подтверждённый состав'],...['heavy','armor','artillery','at-te'].map(k=>[k,state().assetNames[k]||k])],c.heavyAsset||'')+input('heavyCount','Подтверждённое количество','number','min="1" max="10000" required',c.heavyCount??'')+note('Количество и состав закрепляются решением ведущего.');
    showForm('strategy_config','Настройка · '+planetName(state(),pid),h,'',pid,'Сохранить настройки');
    const f=document.querySelector('[data-strategy-form="strategy_config"]');
    if(f.elements.heavyAsset)f.elements.heavyAsset.required=true;
    if(f.elements.targetSupport){f.elements.targetSupport.required=true;f.querySelector('[type=submit]').disabled=!f.elements.targetSupport.value;}
  }
  function agreementForm(pid='',id=''){
    const a=id?model().agreements.find(a=>a.id===id):null;
    const neutral=pid||a?.planet||state().planets.find(p=>p.isNeutral)?.id;
    const body=(a?'':select('planet','Независимый мир',planetOptions(p=>p.isNeutral),neutral)+sideSelect())+
      input('firstBenefitTurn','Первый ход предоставления бонуса','number','min="'+state().turn.number+'" max="'+(a?.end??state().turn.number+2)+'"'+(a?' required':''),a?.firstBenefitTurn??'')+note(a?'Первое предоставление должно состояться в пределах срока соглашения.':'Оставьте срок пустым, если он ещё не согласован. Оплата соглашения сама по себе поддержку не выдаёт.')+
      '<div data-strategy-support-turns'+(neutral==='ord-mantell'?'':' hidden')+'>'+input('supportTurns','Длительность участия бронетехники, ходов','number','min="1" max="1000"',a?.supportTurns??'')+'</div>';
    showForm(a?'strategy_agreement_config':'strategy_agreement',a?'Сроки соглашения':'Соглашение · 5 ОР на 3 хода',body,id,neutral,a?'Сохранить сроки':'Оплатить соглашение');
  }
  function resolveForm(id){
    const g=model().groups.find(g=>g.id===id);if(!g)return;
    let h=select('outcome','Исход',Object.entries(results),'success')+area('report','Фактический результат')+'<fieldset class="strategy-remnants"><legend>Силы, оставшиеся после операции</legend>'+Object.entries(g.composition).map(([k,n])=>input('remaining_'+k,equipment[k]||k,'number','min="0" max="'+n+'" required',n)).join('')+'</fieldset>';
    h+='<fieldset data-strategy-effects><legend>Подтверждённые последствия</legend>'+Object.entries({capture:'Захвачен выбранный объект',disable:'Остановлен выбранный объект',destroy:'Уничтожен выбранный объект',...(g.stage===0?{blockade:'Установлена орбитальная блокада'}:{})}).map(([key,label])=>'<label class="check"><input type="checkbox" name="effect" value="'+key+'">'+label+'</label>').join('')+input('defenseLoss','Потеря базовых щитов','number','min="0" max="'+(world(state(),g.planet)?.defense??0)+'"',0)+'</fieldset>';
    showForm('strategy_resolve','Итог · '+g.title,h,id,g.planet,'Записать результат');
  }
  function groupView(id){
    const g=model().groups.find(g=>g.id===id);if(!g)return;
    const body=groupCard(state(),g)+(g.report?'<p>'+esc(g.report)+'</p>':'')+(g.effects?.length?'<ul>'+g.effects.map(x=>'<li>'+esc(typeof x==='string'?x:x.kind)+'</li>').join('')+'</ul>':'')+
      (staff()?controlList([g.status==='active'?btn('Подтвердить исход','resolve',id):'',btn('Опубликовать сведения','group-publish',id)]):'');
    shell.modal(g.title,body,'Отдельная наступательная группа');
  }
  function supportForm(id){
    const t=model().temporary.find(t=>t.id===id);if(!t)return;
    const ops=state().operations.filter(o=>['published','active'].includes(o.status)&&['assault','space','defense','sabotage'].includes(o.kind)).map(o=>['operation|'+o.id,o.title+' · '+planetName(state(),o.planet)]);
    const threats=(state().frontline?.threats||[]).filter(t=>t.status!=='resolved').map(t=>['threat|'+t.id,t.title]);
    const groups=model().groups.filter(g=>g.status==='active'&&g.side===t.side).map(g=>['group|'+g.id,g.title]);
    const choices=[...ops,...threats,...groups];
    if(!choices.length){shell.modal('Назначение временной поддержки',note('Пока нет предстоящего боевого события. Сначала опубликуйте вылет, подтвердите угрозу или запустите отдельную группу.'),'Стратегический штаб');return}
    showForm('strategy_support','Назначение временной поддержки',select('battle','Предстоящая операция',choices)+note('Маршрут доставки и условия поддержки проверяются при назначении.'),id);
  }
  document.addEventListener('click',e=>{
    const b=e.target.closest?.('[data-strategy-action]');if(!b)return;
    const {strategyAction:action,id,planet:pid}=b.dataset;
    if(action==='world'){shell.dismiss();shell.dossier(pid);return}
    if(action==='group'){groupView(id);return}
    if(['launch','buy','upgrade','agreement','agreement-config','config'].includes(action)){shell.dismiss();location.hash='#commerce';shell.render();return}
    if(!staff())return;
    if(action==='launch')launchForm();
    if(action==='buy')buyForm();
    if(action==='config')configForm(pid);
    if(action==='agreement')agreementForm(pid);
    if(action==='agreement-config')agreementForm(pid,id);
    if(action==='resolve')resolveForm(id);
    if(action==='support')supportForm(id);
    if(action==='support-end')showForm('strategy_support_end','Завершение временного участия',area('report','Подтверждение завершения'),id);
    if(action==='sabotage')showForm('strategy_sabotage_result','Результат диверсии',select('success','Результат',[['true','Объект выведен из строя'],['false','Цель не достигнута']])+area('report','Подтверждённый результат'),id);
    if(action==='group-publish'||action==='publish')showForm(action==='publish'?'defense_publish':'strategy_publish','Доступ к сведениям',select('scope','Аудитория',[['republic','Республика'],['cis','КНС'],['public','Все участники']]),id,pid,'Опубликовать');
    if(action==='observe')showForm('defense_observe','Подтверждённый боевой контакт',select('scope','Кто получил сведения',[['republic','Республика'],['cis','КНС'],['staff','Только ведущие']])+input('source','Источник и фактическое наблюдение','text','required maxlength="500"')+'<label class="check"><input type="checkbox" name="includeCombat"> Фактически наблюдались прочность, профиль и состав боевых сил</label>','',pid,'Записать наблюдение');
    if(action==='upgrade'){
      const p=world(state(),pid),next=p.defense+1,cost=state().defense?.upgradeCosts?.[p.owner]?.[p.defense];
      if(cost==null){shell.modal('Оборона '+p.name,note('Доступные базовые ступени уже достигнуты.'),'Щиты');return}
      showForm('defense_upgrade','Усиление '+p.name,'<input type="hidden" name="side" value="'+esc(p.owner)+'">'+note('Следующая базовая ступень · '+tier(next))+note('Стоимость · '+cost+' ОР'),'',pid,'Оплатить усиление');
    }
  });
  document.addEventListener('change',e=>{
    const f=e.target.closest?.('form[data-strategy-form]');if(!f)return;
    const kind=f.dataset.strategyForm,n=e.target.name;
    if(['strategy_launch','strategy_buy'].includes(kind)){
      updatePurchaseForm(f,n);
    }
    if(n==='targetPlanet')f.querySelector('[data-strategy-target]').innerHTML=stages(e.target.value,'targetStage',o=>o.owner==='cis');
    if(kind==='strategy_agreement'&&n==='planet')f.querySelector('[data-strategy-support-turns]').hidden=e.target.value!=='ord-mantell';
    if(kind==='strategy_resolve'&&n==='outcome')f.querySelector('[data-strategy-effects]').disabled=!['success','partial'].includes(e.target.value);
    if(kind==='strategy_resolve'&&n==='effect'&&e.target.checked&&['disable','destroy'].includes(e.target.value))f.querySelector('[name="effect"][value="'+(e.target.value==='disable'?'destroy':'disable')+'"]').checked=false;
  });
  document.addEventListener('submit',async e=>{
    const f=e.target;if(!f.matches?.('form[data-strategy-form]'))return;e.preventDefault();
    if(!staff())return;
    const error=f.querySelector('.errorbox');
    if(String(shell.session().version)!==f.dataset.version){error.textContent='Данные изменились. Откройте форму ещё раз.';return}
    const d=new FormData(f),a={type:f.dataset.strategyForm};
    if(f.dataset.id)a.id=f.dataset.id;
    if(f.dataset.planet)a.planet=f.dataset.planet;
    for(const name of ['side','planet','title','item','reason','report','scope','source','targetPlanet','targetSupport','heavyAsset','outcome'])if(d.has(name)&&d.get(name)!=='')a[name]=d.get(name);
    for(const name of ['tier','stage','targetStage','firstTurn','heavyCount','firstBenefitTurn','supportTurns'])if(d.has(name)&&d.get(name)!=='')a[name]=Number(d.get(name));
    if(d.get('bonus'))a.bonus=d.get('bonus');
    if(a.type==='strategy_buy'&&a.item!=='sabotage')delete a.stage;
    if(['strategy_agreement','strategy_agreement_config'].includes(a.type)&&a.planet!=='ord-mantell')delete a.supportTurns;
    if(a.type==='defense_observe')a.includeCombat=d.get('includeCombat')==='on';
    if(a.type==='strategy_sabotage_result')a.success=d.get('success')==='true';
    if(a.type==='strategy_resolve'){
      a.remaining={};for(const [k,v] of d)if(k.startsWith('remaining_'))a.remaining[k.slice(10)]=Number(v);
      a.effects=['success','partial'].includes(a.outcome)?d.getAll('effect').map(kind=>({kind})):[];
      if(['success','partial'].includes(a.outcome)&&Number(d.get('defenseLoss'))>0)a.effects.push({kind:'defense',count:Number(d.get('defenseLoss'))});
    }
    if(a.type==='strategy_support'){
      const [battleType,battle]=String(d.get('battle')||'').split('|');a.battleType=battleType;a.battle=battle;
    }
    const submit=f.querySelector('[type=submit]');submit.disabled=true;
    try{await shell.submit(a)}catch(err){error.textContent=err.message}finally{submit.disabled=false}
  });
  window.RimStrategy={connect(api){shell=api},economy,armies,planet,defense,intel,brief};
})();
