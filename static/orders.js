/* Republic High Command. Dates in form controls and briefings use Moscow time. */
(() => {
  "use strict";
  let shell;
  const statuses = {
    draft: "Черновик", active: "Активен", completed: "Выполнен",
    failed: "Провален", cancelled: "Отменён"
  };
  const kinds = {
    stage_control: "Объект под контролем Республики", planet_control: "Планета под контролем Республики",
    supplied: "Снабжение действует", industry_stopped: "Производство КНС остановлено",
    stability: "Стабильность достигла порога", agreement: "Соглашение заключено и действует",
    operation: "Подтверждена цель конкретного вылета", mission: "Выполнен вылет заданного типа"
  };
  const missionKinds = {
    rescue:'Спасение', diplomacy:'Дипломатия', trade:'Торговля', space:'Космическая операция',
    assault:'Штурм', defense:'Оборона', recon:'Разведка', sabotage:'Диверсия', repair:'Восстановление', fortify:'Укрепление', infantry:'Пехота', armor:'Бронетехника', air:'Авиация', orbital:'Орбитальная поддержка', other:'Особая задача'
  };
  const modes = {achieve:"Достичь цели", deadline:"Удержать к сроку", continuous:"Удерживать весь срок"};
  const esc = v => shell.esc(v);
  const flag = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 21V4m0 1c5-4 10 4 15 0v9c-5 4-10-4-15 0"/></svg>';
  const actionButton = (label,action,id="",cls="btn-lite") => '<button type="button" class="'+cls+'" data-order-action="'+action+'" data-order-id="'+esc(id)+'">'+esc(label)+'</button>';
  const option = (value,label,selected) => '<option value="'+esc(value)+'"'+(String(value)===String(selected)?' selected':'')+'>'+esc(label)+'</option>';
  const select = (label,name,options,current) => '<label class="field"><span>'+esc(label)+'</span><select name="'+name+'">'+options.map(([v,l])=>option(v,l,current)).join('')+'</select></label>';
  const input = (label,name,value="",attrs='required') => '<label class="field"><span>'+esc(label)+'</span><input name="'+name+'" value="'+esc(value)+'" '+attrs+'></label>';
  const area = (label,name,value,attrs='required maxlength="1800"') => '<label class="field"><span>'+esc(label)+'</span><textarea name="'+name+'" '+attrs+'>'+esc(value)+'</textarea></label>';
  const state = () => shell.state();
  const orders = () => state().majorOrders || [];
  const canEdit = () => shell.write() && !state().campaignInfo?.archived && !state().ended;
  const stamp = v => {
    const dt = new Date(v);
    if (!v || !Number.isFinite(dt.getTime())) return '—';
    return new Intl.DateTimeFormat('ru-RU',{timeZone:'Europe/Moscow',day:'2-digit',month:'long',year:'numeric',hour:'2-digit',minute:'2-digit'}).format(dt)+' МСК';
  };
  function mskValue(v) {
    if (!v) return '';
    const dt = new Date(v);
    if (!Number.isFinite(dt.getTime())) return '';
    return new Date(dt.getTime()+3*3600000).toISOString().slice(0,16);
  }
  const utcValue = v => v ? new Date(v+'+03:00').toISOString() : null;
  const statusTag = s => '<span class="tag '+({active:'v-blue',completed:'v-green',failed:'v-red',draft:'v-amber'}[s]||'')+'">'+esc(statuses[s]||s)+'</span>';
  const timerText = v => {
    const mins = Math.max(0,Math.ceil((Date.parse(v)-Date.now())/60000));
    if (!Number.isFinite(mins)) return '—';
    if (mins===0) return 'Срок истёк';
    const days=Math.floor(mins/1440),hours=Math.floor((mins%1440)/60);
    return (days?days+' д. ':'')+(hours||days?hours+' ч. ':'')+mins%60+' мин.';
  };
  function goalsSummary(o) {
    const required=o.goals.filter(g=>g.required);
    return required.filter(g=>g.met).length+' из '+required.length+' обязательных целей';
  }
  function metrics(o) {
    return '<div class="order-metrics"><div><small>До конца</small><strong data-order-clock="'+esc(o.deadline)+'">'+esc(timerText(o.deadline))+'</strong></div><div><small>Плановых вылетов осталось</small><strong>'+esc(o.remainingFlights??'Расписание уточняется')+'</strong></div><div><small>Прогресс</small><strong>'+esc(goalsSummary(o))+'</strong></div></div>';
  }
  function worldLink(id) {return '<button type="button" class="order-world" data-act="dossier" data-id="'+esc(id)+'">'+esc(shell.pname(id))+'</button>'}
  function goalRows(o) {
    return '<ul class="order-goals">'+o.goals.map(g=>{
      const p=state().planets.find(p=>p.id===g.planet);
      const where=g.kind==='stage_control' && p?.stages[g.stage] ? ' · '+esc(p.stages[g.stage].name) : '';
      const threshold=g.kind==='stability'?' ≥ '+esc(g.threshold):'';
      let op='';
      if(g.kind==='operation')op=' · '+esc(state().operations.find(op=>op.id===g.operation)?.title||g.operation);
      if(g.kind==='mission')op=' · '+esc(missionKinds[g.missionKind]||g.missionKind)+(g.group?' · '+esc(shell.gname(g.group)):'');
      let stateLabel='';
      if(o.status==='draft'&&g.currentlyMet)stateLabel=g.mode==='achieve'?'Уже выполнено':'Сейчас соблюдается; нужно удерживать до срока';
      if(o.status!=='draft'){
        stateLabel=g.met?'Выполнено':'Не выполнено';
        if(o.status==='active'&&g.mode!=='achieve'){
          stateLabel=g.met?'Условие соблюдается':g.mode==='continuous'?'Удержание прервано':'Условие не соблюдено';
        }
      }
      return '<li><div class="order-goal-copy"><b>'+esc(g.label)+'</b><small>'+esc(g.required?'Обязательная':'Дополнительная')+' · '+esc(modes[g.mode]||g.mode)+'</small><small>'+worldLink(g.planet)+where+' · '+esc(kinds[g.kind]||g.kind)+threshold+op+'</small></div>'+(stateLabel?'<span class="tag '+(g.met||g.currentlyMet?'v-green':'')+'">'+stateLabel+'</span>':'')+'</li>';
    }).join('')+'</ul>';
  }
  function resultReason(o){
    if(o.status==='completed'&&o.closedAt===o.publishedAt)return 'Все обязательные условия уже выполнены в момент публикации.';
    return o.history?.at(-1)?.text||'Результат сохранён в архиве приказов.';
  }
  function panel(s,writable) {
    const items=s.majorOrders||[],active=items.find(o=>o.status==='active');
    const hasHistory=items.some(o=>!['draft','active'].includes(o.status));
    const draftCount=items.filter(o=>o.status==='draft').length;
    const controls=(writable&&!s.ended?actionButton(draftCount?'Черновики · '+draftCount:'Подготовить приказ','desk'):'')+(hasHistory?actionButton('Архив приказов','archive'):'');
    let summary;
    if(active){
      const targets=[...new Set(active.goals.map(g=>g.planet))].map(worldLink).join(' · ');
      const goals=active.goals.filter(g=>g.required);
      const next=goals.find(g=>!g.met)||goals[0];
      summary='<div class="order-focus"><div class="order-headline">'+statusTag(active.status)+'<h3>'+esc(active.title)+'</h3></div><p>'+esc(active.briefing)+'</p>'+metrics(active)+
        '<div class="order-targets"><small>Целевые системы</small><div>'+targets+'</div></div>'+
        (next?'<div class="order-targets"><small>Обязательная цель</small><div>'+esc(next.label)+'</div></div>':'')+
        '<div class="order-bottom"><span>'+esc(stamp(active.deadline))+' · окончание</span>'+actionButton('Цели и условия','view',active.id,'btn accent')+'</div></div>';
    }else{
      const recent=items.filter(o=>o.publishedAt&&!['draft','active'].includes(o.status)).sort((a,b)=>Date.parse(b.publishedAt)-Date.parse(a.publishedAt))[0];
      summary=recent?'<div class="order-focus"><div class="order-headline">'+statusTag(recent.status)+'<h3>'+esc(recent.title)+'</h3></div><p>'+esc(resultReason(recent))+'</p>'+actionButton('Посмотреть итог','view',recent.id,'btn accent')+'</div>':'<p class="order-empty">Штаб ещё не опубликовал первый главный приказ.</p>';
    }
    return '<section class="panel order-panel"><div class="order-head"><div class="bar-title">'+flag+'<h2>Главный приказ Республики</h2></div><div class="btn-row">'+controls+'</div></div>'+summary+'</section>';
  }
  function dialog(title,body,tag="Главное командование") {
    shell.modal(title,'<div class="order-dialog stack">'+body+'</div>',tag);
  }
  function listing(items,empty) {
    return items.length?'<div class="order-list">'+items.slice().reverse().map(o=>'<button type="button" data-order-action="view" data-order-id="'+esc(o.id)+'"><span><b>'+esc(o.title)+'</b><small>'+esc(o.id)+' · '+esc(stamp(o.publishedAt||o.createdAt))+'</small></span>'+statusTag(o.status)+'</button>').join('')+'</div>':'<p class="line-hint">'+esc(empty)+'</p>';
  }
  function viewOrder(id) {
    const o=orders().find(o=>o.id===id);
    if (!o) return;
    let html='<div class="cluster">'+statusTag(o.status)+'<small class="muted">'+esc(o.id)+'</small></div><p class="bodycopy order-prose">'+esc(o.briefing)+'</p>';
    if(o.status==='active')html+=metrics(o);
    if(o.publishedAt)html+='<p class="line-hint">Опубликован '+esc(stamp(o.publishedAt))+'</p>';
    html+='<p class="line-hint">Срок исполнения · '+esc(stamp(o.deadline))+'</p><section><h3>Цели приказа</h3>'+goalRows(o)+'</section>';
    if(o.formations)html+='<section><h3>Армии и формирования</h3><p class="bodycopy order-prose">'+esc(o.formations)+'</p></section>';
    html+='<section><h3>Награды и последствия</h3><p class="bodycopy order-prose">'+esc(o.consequences)+'</p>';
    if(o.bonus?.successOR)html+='<p class="line-hint">Единовременный бонус Республики при успехе · +'+esc(o.bonus.successOR)+' ОР</p>';
    if(o.bonus?.failureCisOR)html+='<p class="line-hint">Единовременный бонус КНС при провале · +'+esc(o.bonus.failureCisOR)+' ОР</p>';
    html+='</section>';
    if(o.history?.length)html+='<details class="order-details"><summary>История изменений · '+o.history.length+'</summary><ol>'+o.history.map(e=>'<li><small>'+esc(stamp(e.at))+'</small><p>'+esc(e.text)+'</p></li>').join('')+'</ol></details>';
    let controls='';
    if(canEdit()){
      if(o.status==='draft')controls+=actionButton('Проверить и опубликовать','publish',id,'btn primary')+actionButton('Редактировать','edit',id);
      if(o.status==='active')controls+=actionButton('Перенести срок','extend',id,'btn accent');
      if(['draft','active'].includes(o.status))controls+=actionButton('Отменить приказ','cancel',id);
    }
    dialog(o.title,html+(controls?'<div class="btn-row">'+controls+'</div>':''));
    document.querySelector('.order-dialog').dataset.openOrder=o.id;
  }
  function desk() {
    if(!canEdit()) return;
    const active=orders().find(o=>o.status==='active'),calendar=state().flightCalendar||{};
    const html='<div class="btn-row">'+actionButton('Новый черновик','create','','btn primary')+(state().orderSuggestion?actionButton('Из предложения штаба','suggest'):'')+'</div><section><h3>Черновики</h3>'+listing(orders().filter(o=>o.status==='draft'),'Подготовленных черновиков нет.')+'</section>'+
      (active?'<section><h3>Действующий приказ</h3>'+listing([active],'')+'</section>':'')+
      '<section class="order-detail-card"><h3>Календарь вылетов</h3><p class="bodycopy">'+(calendar.anchor?'Первый плановый вылет · '+esc(stamp(calendar.anchor)):'Дата первого вылета ещё не установлена.')+'</p><p class="line-hint">Один плановый вылет каждые 48 часов.</p><div class="btn-row">'+actionButton(state().cadence?'Изменить отдельный вылет':'Настроить календарь','calendar')+'</div></section>';
    dialog('Приказы Республики',html);
  }
  const form=(type,id,body,submit)=>'<form class="fields" data-order-form="'+type+'" data-order-id="'+esc(id||'')+'" data-order-version="'+esc(shell.session().version)+'">'+body+'<p class="errorbox" role="alert"></p><div class="btn-row"><button type="submit" class="btn primary">'+esc(submit)+'</button><button type="button" class="btn-lite" data-act="dismiss">Закрыть</button></div></form>';
  function goalParam(kind,planet,g={}) {
    const p=state().planets.find(p=>p.id===planet);
    if(kind==='stage_control')return select('Объект','goalStage',(p?.stages||[]).map((s,i)=>[i,s.name]),g.stage);
    if(kind==='stability')return input('Минимальная стабильность, 0–4','goalThreshold',g.threshold??3,'type="number" min="0" max="4" required');
    if(kind==='mission')return '<div class="pair">'+select('Тип вылета','missionKind',Object.entries(missionKinds),g.missionKind)+select('Формирование','missionGroup',[['','Любое'],...state().groups.map(gr=>[gr.id,gr.name])],g.group)+'</div>';
    if(kind==='operation'){
      const ops=state().operations.filter(o=>o.planet===planet&&(['published','active'].includes(o.status)||o.id===g.operation));
      return select('Подтверждаемый вылет','goalOperation',[['','Выберите вылет'],...ops.map(o=>[o.id,o.title])],g.operation)+'<p class="line-hint">Доступны опубликованные и текущие вылеты этой планеты.</p>';
    }
    return '';
  }
  function goalEditor(g={}) {
    const planet=g.planet||state().planets[0].id,kind=g.kind||'stage_control';
    return '<fieldset class="order-goal-editor"><legend>Цель приказа</legend>'+input('Формулировка цели','goalLabel',g.label,'required maxlength="220"')+
      '<div class="pair">'+select('Условие','goalKind',Object.entries(kinds),kind)+select('Планета','goalPlanet',state().planets.map(p=>[p.id,p.name]),planet)+'</div><div data-order-param>'+goalParam(kind,planet,g)+'</div>'+
      '<div class="pair">'+select('Проверка','goalMode',Object.entries(modes),g.mode||'achieve')+select('Значимость','goalRequired',[['yes','Обязательная'],['no','Дополнительная']],g.required===false?'no':'yes')+'</div>'+actionButton('Убрать цель','remove-goal')+'</fieldset>';
  }
  function editDraft(id,suggest=false) {
    const o=orders().find(o=>o.id===id)||(suggest?state().orderSuggestion:null)||{};
    const initialDate=o.deadline?mskValue(o.deadline):'';
    const body=input('Название','title',o.title,'required maxlength="160"')+area('Брифинг','briefing',o.briefing,'required maxlength="3000"')+
      input('Срок исполнения, МСК','deadline',initialDate,'type="datetime-local" required')+
      '<div class="order-presets"><span>От текущего времени</span>'+[4,6,10,14].map(days=>actionButton(days+' дн.','days',days)).join('')+'</div>'+
      area('Задействованные армии и формирования','formations',o.formations,'required maxlength="400"')+
      '<div class="stack" data-order-goals>'+(o.goals?.length?o.goals:[{}]).map(goalEditor).join('')+'</div>'+actionButton('Добавить цель','add-goal')+
      area('Награды при успехе и последствия провала','consequences',o.consequences,'required maxlength="1200"')+
      '<details class="order-details"><summary>Дополнительный разовый бонус в ОР</summary><div class="pair">'+
      input('Республике при успехе','successOR',o.bonus?.successOR||0,'type="number" min="0" max="100" required')+
      input('КНС при провале','failureCisOR',o.bonus?.failureCisOR||0,'type="number" min="0" max="100" required')+'</div></details>';
    dialog(id?'Редактировать черновик':'Новый главный приказ',form('draft',id,body,'Сохранить черновик'));
  }
  function decision(action,id) {
    const o=orders().find(o=>o.id===id);
    if(!o)return;
    const title={publish:'Публикация приказа',extend:'Перенос срока',cancel:'Отмена приказа'}[action];
    let body='<b>'+esc(o.title)+'</b>';
    if(action==='publish'){
      body+='<p class="bodycopy">До '+esc(stamp(o.deadline))+'</p>'+goalRows(o)+'<p class="bodycopy order-prose">'+esc(o.consequences)+'</p>';
      if(o.bonus?.successOR||o.bonus?.failureCisOR)body+='<p class="line-hint">Дополнительные начисления · Республике при успехе +'+esc(o.bonus.successOR)+' ОР; КНС при провале +'+esc(o.bonus.failureCisOR)+' ОР.</p>';
      const f=o.feasibility;
      if(f){
        body+='<section class="order-detail-card"><h3>Проверка по текущему фронту</h3><p class="bodycopy">Доступно вылетов: '+esc(f.flights??'расписание не задано')+'. Казна Республики: '+esc(f.treasuryOR)+' ОР. Очередное формирование: '+esc(shell.gname(f.nextGroup))+'.</p>';
        for(const t of f.targets||[])body+='<p class="line-hint"><b>'+esc(shell.pname(t.planet))+'</b> · оборона '+esc(t.defense)+'/4 · '+(t.routeAvailable?'маршрут доступен':'доступный маршрут не подтверждён')+(t.prerequisites?.length?' · предшествующие этапы: '+t.prerequisites.map(esc).join(', '):'')+'</p>';
        body+='</section>';
      }
      body+=area('Как проверены снабжение, ресурсы, этапы захвата, календарь и очередь формирований?','review','','required maxlength="1000"');
    }else{
      if(action==='extend')body+=input('Новый срок, МСК','deadline',mskValue(o.deadline),'type="datetime-local" required');
      body+=area('Основание для записи в истории','reason','','required maxlength="600"');
    }
    dialog(title,form(action,id,body,action==='publish'?'Опубликовать приказ':action==='extend'?'Сохранить новый срок':'Подтвердить отмену'));
  }
  function calendar(){
    const c=state().flightCalendar||{};
    let html=state().cadence?'<p class="line-hint">Все циклы используют общее T0 · '+esc(stamp(state().cadence.anchor))+'. Начало задаётся в календаре кампании на главной странице.</p>':form('calendar','',input('Первый плановый вылет, МСК','anchor',mskValue(c.anchor),'type="datetime-local" required'),'Сохранить расписание');
    if(c.anchor){
      if(c.exceptions?.length)html+='<section><h3>Изменения вылетов</h3><ul class="order-exceptions">'+c.exceptions.map(x=>'<li>'+esc(stamp(x.at))+' → '+(x.replacement?esc(stamp(x.replacement)):'отменён')+'<p>'+esc(x.reason)+'</p></li>').join('')+'</ul></section>';
      html+='<section><h3>Перенести или отменить один вылет</h3>'+form('flight','',input('Исходное время по расписанию, МСК','at','','type="datetime-local" required')+input('Новое время, МСК (пусто для отмены)','replacement','','type="datetime-local"')+area('Причина','reason','','required maxlength="600"'),'Записать изменение')+'</section>';
    }
    dialog('Календарь вылетов',html);
  }
  function readGoals(f) {
    return [...f.querySelectorAll('.order-goal-editor')].map(row=>{
      const val=name=>row.querySelector('[name="'+name+'"]').value;
      const g={label:val('goalLabel'),planet:val('goalPlanet'),kind:val('goalKind'),mode:val('goalMode'),required:val('goalRequired')==='yes'};
      if(g.kind==='stage_control')g.stage=Number(val('goalStage'));
      if(g.kind==='stability')g.threshold=Number(val('goalThreshold'));
      if(g.kind==='operation')g.operation=val('goalOperation');
      if(g.kind==='mission'){g.missionKind=val('missionKind');if(val('missionGroup'))g.group=val('missionGroup')}
      return g;
    });
  }
  async function submit(e) {
    const f=e.target;
    if(!f.matches('form[data-order-form]'))return;
    e.preventDefault();
    const err=f.querySelector('.errorbox');
    err.textContent='';
    if(!canEdit())return;
    if(String(shell.session().version)!==f.dataset.orderVersion){err.textContent='Данные кампании изменились. Откройте форму ещё раз и сверьте текущее состояние.';return}
    const d=new FormData(f),kind=f.dataset.orderForm,a={type:'order_'+kind};
    if(f.dataset.orderId)a.id=f.dataset.orderId;
    try{
      if(kind==='draft'){
        Object.assign(a,{title:d.get('title'),briefing:d.get('briefing'),formations:d.get('formations'),consequences:d.get('consequences'),deadline:utcValue(d.get('deadline')),goals:readGoals(f),bonus:{successOR:Number(d.get('successOR')),failureCisOR:Number(d.get('failureCisOR'))}});
        if(!a.goals.some(g=>g.required))throw Error('Добавьте хотя бы одну обязательную цель.');
      }
      if(kind==='publish')a.review=d.get('review');
      if(kind==='extend')a.deadline=utcValue(d.get('deadline'));
      if(['extend','cancel','flight'].includes(kind))a.reason=d.get('reason');
      if(kind==='calendar')a.anchor=utcValue(d.get('anchor'));
      if(kind==='flight')Object.assign(a,{type:'order_flight_change',at:utcValue(d.get('at')),replacement:utcValue(d.get('replacement'))});
      /* The shared action handler reuses its request id on network retries. */
      const submitButton=f.querySelector('[type="submit"]');submitButton.disabled=true;
      try{
        // Calendar has two forms in one dialog. Route server errors to this one.
        for(const box of document.querySelectorAll('.order-dialog .errorbox'))box.removeAttribute('id');
        err.id='form-error';
        const ok=await shell.mutate(a,{draft:'Черновик сохранён.',publish:'Главный приказ опубликован.',extend:'Срок приказа обновлён.',cancel:'Приказ отменён.',flight:'Изменение вылета сохранено.',calendar:'Расписание вылетов сохранено.'}[kind]);
        if(ok&&['calendar','flight'].includes(kind))calendar();
        if(ok&&kind==='draft')desk();
        if(ok&&kind==='publish'){
          const updated=orders().find(o=>o.id===a.id);
          if(updated?.status==='completed'){
            dialog('Главный приказ выполнен',statusTag(updated.status)+'<b>'+esc(updated.title)+'</b><p>'+esc(resultReason(updated))+'</p>'+actionButton('Открыть архив приказов','archive'));
          }
        }
      }finally{submitButton.disabled=false}
    }catch(error){err.textContent=error.message}
  }
  document.addEventListener('click',e=>{
    const btn=e.target.closest?.('[data-order-action]');
    if(!btn||!shell)return;
    const action=btn.dataset.orderAction,id=btn.dataset.orderId||'';
    if(action==='view'){viewOrder(id);return}
    if(action==='archive'){dialog('Архив главных приказов',listing(orders().filter(o=>!['draft','active'].includes(o.status)),'Завершённых приказов пока нет.'));return}
    if(!canEdit())return;
    if(action==='desk')desk();
    if(action==='calendar')calendar();
    if(action==='create'||action==='edit'||action==='suggest')editDraft(id,action==='suggest');
    if(['publish','extend','cancel'].includes(action))decision(action,id);
    if(action==='days')btn.form.elements.deadline.value=mskValue(Date.now()+Number(id)*86400000);
    if(action==='add-goal')btn.form.querySelector('[data-order-goals]').insertAdjacentHTML('beforeend',goalEditor());
    if(action==='remove-goal')btn.closest('fieldset').remove();
  });
  document.addEventListener('change',e=>{
    const el=e.target,row=el.closest?.('.order-goal-editor');
    if(row&&['goalKind','goalPlanet'].includes(el.name))row.querySelector('[data-order-param]').innerHTML=goalParam(row.querySelector('[name=goalKind]').value,row.querySelector('[name=goalPlanet]').value);
  });
  document.addEventListener('submit',submit);
  let nextCheck=Infinity, lastCheck=0;
  function timeline(s) {
    const active=s.majorOrders?.find(o=>o.status==='active');
    if(!active){nextCheck=Infinity;return}
    const now=Date.now(),deadline=Date.parse(active.deadline),calendar=s.flightCalendar||{},period=48*3600000;
    const anchor=Date.parse(calendar.anchor),exceptions=calendar.exceptions||[];
    let regular=Infinity;
    if(Number.isFinite(anchor)){
      regular=anchor+Math.max(0,Math.ceil((now-anchor)/period))*period;
      const original=new Set(exceptions.map(e=>Date.parse(e.at)));
      while(original.has(regular))regular+=period;
    }
    const replacements=exceptions.map(e=>Date.parse(e.replacement)).filter(t=>t>=now);
    nextCheck=Math.min(deadline,regular,...replacements);
  }
  function rendered(s) {
    timeline(s);
    const old=document.querySelector('dialog[open] [data-open-order]');
    if(old&&s.majorOrders?.some(o=>o.id===old.dataset.openOrder)){
      const detailsOpen=old.querySelector('.order-details')?.open;
      const scroll=old.closest('dialog').scrollTop;
      viewOrder(old.dataset.openOrder);
      const next=document.querySelector('dialog[open] [data-open-order]');
      if(detailsOpen&&next.querySelector('.order-details'))next.querySelector('.order-details').open=true;
      next.closest('dialog').scrollTop=scroll;
    }
  }
  setInterval(()=>{
    if(document.hidden)return;
    for(const el of document.querySelectorAll('[data-order-clock]'))el.textContent=timerText(el.dataset.orderClock);
    if(!window.RIM_OFFLINE && Date.now()>=nextCheck && Date.now()-lastCheck>=15000){
      lastCheck=Date.now();
      window.OuterShell.refresh().catch(()=>{});
    }
  },15000);
  function stagesOptions(stages,chosen,opt){
    const labels=(stages||[]).map((o,i)=>[i,(i+1)+". "+o.name]);
    if(Number.isInteger(chosen)&&!labels.some(([id])=>id===chosen))labels.push([chosen,"Этап "+(chosen+1)+" из черновика"]);
    return opt([["","Вспомогательная миссия"],...labels],chosen??"");
  }
function operationFields(f,change,ui){
 const {getPlanet,combatKinds,opt}=ui,{state,write}=shell;
 const fields=f.elements,kind=fields.kind.value,group=fields.group.value;
 const world=getPlanet(fields.planet.value);
 const combat=combatKinds.has(kind)||(group==="g3"&&kind==="other");
 const choices=(world?.stages||[]).map((obj,i)=>[i,(i+1)+". "+obj.name]).filter(([i])=>write()||kind==="defense"||i<2);
 const previous=change==="planet"?"":fields.stage.value;
 if(combat&&previous!==""&&f.elements.id&&fields.planet.value===f.dataset.savedPlanet&&previous===f.dataset.savedStage
    &&!choices.some(([id])=>String(id)===previous))choices.push([Number(previous),"Этап "+(Number(previous)+1)+" из черновика"]);
 const stageChoices=[["","Вспомогательная миссия"],...(combat?choices:[])];
 fields.stage.innerHTML=opt(stageChoices,stageChoices.some(([id])=>String(id)===previous)?previous:"");
 fields.stage.disabled=stageChoices.length===1;
 const chosen=fields.stage.value;
 const requiredArmy=chosen!==""&&kind!=="defense"?(Number(chosen)<2?"5":"4"):"";
 for(const o of fields.army.options)o.disabled=Boolean(requiredArmy&&o.value!==requiredArmy);
 if(requiredArmy)fields.army.value=requiredArmy;
 f.querySelector("[data-stage-hint]").textContent=!world?"Сначала выберите систему.":!combat?"Чтобы выбрать обязательный этап, укажите боевой тип вылета.":requiredArmy?"За этот этап отвечает "+requiredArmy+"-я армия.":"Вспомогательная миссия не меняет контроль над обязательным объектом.";
 const corridor=fields.landingCorridor, selectedCorridor=change==="planet"?"":corridor.value;
 const isLanding=chosen==="1"&&(kind==="assault"||kind==="space");
 const routes=[["","Основной коридор"],...(state().military?.corridors||[]).filter(r=>r.side==="republic"&&r.planet===world?.id&&r.accessible).map(r=>[r.id,r.sector])];
 if(isLanding&&selectedCorridor&&f.elements.id&&fields.planet.value===f.dataset.savedPlanet&&selectedCorridor===f.dataset.savedCorridor
    &&!routes.some(([id])=>id===selectedCorridor))routes.push([selectedCorridor,"Коридор из черновика (доступность перепроверяется)"]);
 corridor.innerHTML=opt(routes,routes.some(([id])=>id===selectedCorridor)?selectedCorridor:"");
 corridor.disabled=!isLanding;
 corridor.closest(".field").classList.toggle("operation-corridor-hidden",!isLanding);
}
function operationSteps(f, rotation, esc){
 const panels=Array.from(f.querySelectorAll("[data-operation-step]"));
 const back=f.querySelector("[data-operation-back]"), next=f.querySelector("[data-operation-next]");
 const save=f.querySelector('[type="submit"]');
 let current=0;
 function review(){
  const fields=f.elements, label=el=>el.selectedOptions?.[0]?.textContent||"";
  const rows=[
   ["Мир",label(fields.planet)],["Тип вылета",label(fields.kind)],
   ["Формирование",rotation?.name||label(fields.group)],["Командование",label(fields.army)],
   ["Участники",rotation?.members?.join(", ")||new FormData(f).getAll("members").join(", ")],
   ["Главная цель",fields.primaryGoal.value.trim()||(fields.stage.value?label(fields.stage):fields.title.value.trim())],
   ["Дополнительная цель",fields.extraGoal.value.trim()],["Коридор высадки",!fields.landingCorridor.disabled&&fields.landingCorridor.value?label(fields.landingCorridor):""],
   ["Брифинг",fields.briefing.value.trim()],["Внеочередной вылет",fields.emergency?.checked?fields.reason.value.trim():""]
  ];
  f.querySelector("[data-operation-review]").innerHTML="<h4>"+esc(fields.title.value)+"</h4><dl>"+
   rows.filter(([,value])=>value).map(([key,value])=>"<div><dt>"+key+"</dt><dd>"+esc(value)+"</dd></div>").join("")+"</dl>";
 }
 function show(index,focus=true){
  current=index;
  panels.forEach((panel,i)=>{panel.hidden=i!==index});
  back.hidden=index===0;
  next.hidden=index===panels.length-1;
  save.hidden=!next.hidden;
  if(!save.hidden)review();
  if(focus)panels[index].querySelector("legend").focus();
 }
 function valid(index){
  const membership=f.querySelector('[name="members"]');
  if(membership)membership.setCustomValidity(f.querySelector('[name="members"]:checked')?"":"Выберите хотя бы одно формирование.");
  const invalid=Array.from(panels[index].querySelectorAll("input, select, textarea")).find(el=>!el.checkValidity());
  if(!invalid)return true;
  if(current!==index)show(index);
  invalid.reportValidity();
  return false;
 }
 const advance=()=>{if(current<panels.length-1&&valid(current))show(current+1)};
 next.addEventListener("click",advance);
 back.addEventListener("click",()=>show(current-1));
 f.noValidate=true;
 f.addEventListener("submit",e=>{
  const final=current===panels.length-1;
  if(final&&valid(0)&&valid(1))return;
  e.preventDefault();
  e.stopPropagation();
  if(!final)advance();
 });
 show(0,false);
}

function operationForm(x,edit,ui){
 const {currentGroup,getPlanet,planets,selected,opt,select,button,data,form,field,input,area,membersBlock,kinds,findForm}=ui;
 const {state,write,esc,pname,modal}=shell;
 if(edit&&!(x.canEditDraft&&x.status==="draft"))return;
 const rotation=x.rotation?currentGroup():null;
 if(x.rotation&&!rotation)return;
 const p=rotation?"":x.planet||selected||"", g=rotation?.id||x.group||currentGroup()?.id;
 const worlds=[["","Выберите систему"],...planets().map(world=>[world.id,world.name])];
 const planetControl='<select name="planet" id="f-planet" required>'+opt(worlds,p)+'</select>';
 const groupControl=rotation
  ?'<div class="field"><span>Группа по очереди</span><strong>'+esc(rotation.name)+'</strong><input type="hidden" name="group" value="'+esc(g)+'"></div>'
  :field("Формирование","group",select("group",(state().groups||[]).map(group=>[group.id,group.name]),g));
 const memberControl=rotation?'<p class="line-hint">'+esc((rotation.members||[]).join(" · "))+'</p>':membersBlock(g,x.members);
 const corridors=(state().military?.corridors||[]).filter(row=>row.side==="republic"&&row.accessible).map(row=>[row.id,pname(row.planet)+" · "+row.sector]);
 if(edit&&x.landingCorridor&&!corridors.some(([id])=>id===x.landingCorridor))corridors.push([x.landingCorridor,"Коридор из черновика"]);
 const first=field("Система","planet",planetControl)+
  field("Тип вылета","kind",select("kind",Object.entries(kinds),x.kind||(getPlanet(p)?.isNeutral?"diplomacy":"rescue")))+
  field("Обязательный этап","stage",'<select name="stage" id="f-stage">'+stagesOptions(getPlanet(p)?.stages,x.stage,opt)+'</select>')+
  '<p class="line-hint" data-stage-hint></p>'+
  field("Коридор высадки","landingCorridor",select("landingCorridor",[["","Основной коридор"],...corridors],x.landingCorridor||""));
 const timetable=rotation?'<input type="hidden" name="fixedRotation" value="1">':
  '<label class="check"><input type="checkbox" name="emergency" id="f-emergency"'+(x.emergency?' checked':'')+'> Внеочередной вылет</label>'+
  '<div id="emergency-reason"'+(x.emergency?'':' hidden')+'>'+field("Причина внеочередного вылета","reason",input("reason",x.reason||"",x.emergency?"required maxlength=500":"maxlength=500"))+'</div>';
 const second=field("Название операции","title",input("title",x.title||"","required maxlength=180"))+
  '<div class="pair">'+groupControl+field("Командование","army",select("army",write()?[["4","4-я армия"],["5","5-я армия"]]:[["5","5-я армия"]],write()?(x.army||"4"):"5"))+'</div>'+
  '<div class="field"><span>Участвующие формирования</span><div id="members-choices">'+memberControl+'</div></div>'+timetable+
  field("Главная цель","primaryGoal",input("primaryGoal",x.primaryGoal||"",'maxlength=300 placeholder="По умолчанию — этап или название операции"'))+
  field("Дополнительная цель","extraGoal",input("extraGoal",x.extraGoal||"","maxlength=450"))+
  field("Брифинг для участников","briefing",area("briefing",x.briefing??x.outcome??"","maxlength=4000"));
 const step=(n,title,body)=>'<fieldset data-operation-step'+(n>1?' hidden':'')+'><legend tabindex="-1">'+n+' из 3 · '+title+'</legend>'+body+'</fieldset>';
 const html=step(1,"Мир и задача",first)+step(2,"Группа и брифинг",second)+
  step(3,"Проверка черновика",'<div data-operation-review></div><p class="line-hint">После сохранения черновик появится в операциях. Публикация брифинга — отдельное действие.</p>');
 const meta=edit?'<input type="hidden" name="id" value="'+esc(x.id)+'"><input type="hidden" name="draftVersion" value="'+esc(shell.session().version)+'">':'';
 const controls='<button class="btn-lite" type="button" data-operation-back>Назад</button><button class="btn primary" type="button" data-operation-next>Далее</button>';
 const cancel=edit?button("К карточке","op","","btn-lite",data("id",x.id)):button("Отмена","dismiss","","btn-lite");
 modal(edit?"Редактировать черновик":"Новая операция",form(meta+html,edit?"Сохранить изменения":"Сохранить черновик","ops","create",controls+cancel),"Планирование");
 const f=findForm();
 if(edit)Object.assign(f.dataset,{savedPlanet:x.planet,savedStage:String(x.stage??""),savedCorridor:x.landingCorridor||""});
 operationFields(f,"init",ui);
 operationSteps(f,rotation,esc);
}
function journalOperation(h,state,staff,{button,data}){
 const ref=h.operationId||(staff&&["draft","briefing","operation","result","world"].includes(h.kind)?h.ref:null);
 return ref&&state.operations?.some(o=>o.id===ref)?button("Открыть операцию","op","ops","btn-lite",data("id",ref)):"";
}

  window.OuterOrders={panel,rendered,operationForm,operationFields,journalOperation,connect:api=>{shell=api}};
})();
