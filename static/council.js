/* Strategic command desk. The server is authoritative for time, rights and knowledge. */
(() => {
  'use strict';
  const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const sides={republic:'Республика',cis:'КНС'};
  const actions={hold:'Удержание',move:'Переброска',prepare:'Подготовка',attack:'Атака',support:'Поддержка',supply:'Восстановление снабжения',recover:'Восстановление боеготовности'};
  const statuses={unplaced:'Позиция не задана',ready:'На позиции',assigned:'Назначено направление',transit:'В пути',unknown:'Нет подтверждённых сведений',current:'Актуально',outdated:'Устарело',refuted:'Опровергнуто',battle:'Боевой результат ожидается',combat:'В бою',split:'Разделено',closed:'Объединено',destroyed:'Утрачено',confirmed:'Действие подтверждено',resolved:'Исход записан'};
  const kinds={summary:'Сводка',intercept:'Перехват',decode:'Расшифровка',logistics:'Снабжение',threat:'Угроза',industry:'Производство',update:'Уточнение'};
  const confidence={confirmed:'Подтверждено',probable:'Вероятно',unverified:'Сведения не проверены'};
  const intelLabels={pending:'Ожидает подтверждения',partial:'Подтверждена часть сведений',...confidence};
  function intelCertainty(v){
    return v.certainty==='unverified'&&v.source?.startsWith('Автоматическая разведсводка: ')&&v.unknown==='Для вашей стороны нет актуального подтверждения.'?'pending':v.certainty;
  }
  const scopes={public:'Всем игрокам',republic:'Республике',cis:'КНС',staff:'Только ведущим'};
  const auditAction={unit:'Ведущий обновил положение и готовность.',cycle:'Ведущий подтвердил действие на текущий цикл.',arrive:'Ведущий подтвердил прибытие.',dispatch:'Ведущий подтвердил отправку.',recall:'Ведущий отозвал назначение.',decide:'Ведущий утвердил выбранное направление.',defer:'Ведущий отложил назначение направления.'};
  const date=x=>window.RimCampaign.date(x);
  const stamp=s=>s?new Date(s+':00+03:00').toISOString():null;
  const dict=x=>Object.entries(x);
  function optionList(items,sel){return items.map(([k,v])=>'<option value="'+esc(k)+'" '+(String(k)===String(sel)?'selected':'')+'>'+esc(v)+'</option>').join('')}
  function input(title,name,type='text',required=true,extra=''){return '<label class="field"><span>'+esc(title)+'</span><input name="'+name+'" type="'+type+'" '+(required?'required':'')+' '+extra+'></label>'}
  function area(title,name,required=true,maximum=700){return '<label class="field"><span>'+esc(title)+'</span><textarea name="'+name+'" rows="2" maxlength="'+maximum+'" '+(required?'required':'')+'></textarea></label>'}
  function select(title,name,items,sel){return '<label class="field"><span>'+esc(title)+'</span><select name="'+name+'">'+optionList(items,sel)+'</select></label>'}
  function checkbox(title,name,checked=false){return '<label class="check"><input type="checkbox" name="'+name+'" '+(checked?'checked':'')+'> '+esc(title)+'</label>'}
  function button(label,act,id='',aux=''){if(window.RIM_OFFLINE&&!['tab','poll','report'].includes(act))return '';return '<button type="button" class="btn btn-lite" data-council="'+act+'" data-uid="'+esc(id)+'" data-extra="'+esc(aux)+'">'+esc(label)+'</button>'}
  function form(kind,id,c,submit='Сохранить'){return '<form class="fields council-form" data-cform="'+kind+'" data-uid="'+esc(id)+'" data-version="'+esc(host.session().version)+'">'+c+'<div id="form-error" class="errorbox" role="alert"></div><button type="submit" class="btn primary">'+submit+'</button></form>'}
  function block(title,html){return '<section class="council-box"><h2>'+esc(title)+'</h2>'+html+'</section>'}
  const dash=s=>'<p class="line-hint">'+esc(s)+'</p>';
  let host,pageState,tab='polls',next=Infinity,last=0,identity=null;
  const get=()=>host?.session?.().state||pageState;
  const council=()=>get().council;
  const world=(s,pid)=>s.planets.find(p=>p.id===pid)?.name||'Не установлено';
  const worldChoices=s=>s.planets.map(p=>[p.id,p.name]);
  const show=(title,body)=>host.modal(title,'<div class="stack council-modal">'+body+'</div>','Военный совет');
  const listUnits=c=>Object.values(c.units||{});
  const holdTask='Удерживать позицию';
  function moveTask(s,pid){return pid?'Переброска в систему '+world(s,pid):''}
  function activeOrder(c,u){const row=u.order||(c.standingOrders||[]).find(o=>o.unit===u.id&&o.status==='active');return row?.status==='active'?row:null}
  function taskPlaceholder(s,action,planet){
    return action==='move'?moveTask(s,planet):({
      attack:'Например: атаковать выбранный объект',
      prepare:'Что подготовить к следующему циклу?',
      support:'Кого и как поддержать?',
      supply:'Что нужно для восстановления снабжения?',
      recover:'Что восстановить в соединении?'
    })[action]||'';
  }
  function orderLabel(s,order){
    const title=actions[order.action]||order.action;
    if(order.action!=='move')return 'Приказ · '+title+(order.task?' · '+order.task:'');
    const custom=order.task&&order.task.trim()!==holdTask&&order.task!==moveTask(s,order.planet);
    return 'Приказ · '+title+' · '+world(s,order.planet)+(custom?' · '+order.task:'');
  }
  function pollRow(s,p){
    const c=s.council,u=c.units[p.unit]||{name:p.unit},dec=(p.options||[]).find(o=>o.id===p.decision?.option);
    const own=(p.options||[]).find(o=>o.id===p.mine);
    const status=p.retired?'В архиве':dec?'Утверждено · '+dec.task:p.decision?'Назначение отложено':
      p.closed?'Голосование закрыто':own?'Ваш голос · '+own.task:p.canVote?'Ожидает вашего голоса':'Открыто для просмотра';
    return '<article class="council-card council-ballot"><div><small>'+esc(p.side==='cis'?'Консультация КНС':'Направление Республики')+'</small>'+
      '<strong>'+esc(u.name)+'</strong><p>'+esc(status)+'</p><small>Закрытие · '+esc(date(p.end))+'</small></div>'+
      button(!p.closed&&p.canVote?'К вариантам':'Посмотреть','poll',p.id)+'</article>';
  }
  function ballotHint(s,slot,current){
    const c=s.council,access=s.access||{},side=access.side;
    if(access.gameRole==='RT')return 'Вы в режиме бойца Республики. Голосовать по военным направлениям может командир (КМД).';
    if(access.gameRole==='KT')return 'Бойцы КНС голосуют только по мелким закупкам, когда командование выносит вопрос в магазине.';
    if(current.some(p=>!p.closed&&p.canVote))return 'Откройте голосование и выберите доступный вариант.';
    if(c.staff)return slot.index==null
      ? 'Суточная сессия Республики ещё не началась. Проверьте T0 в штабе, затем опубликуйте варианты направлений.'
      : 'Откройте голосование для доступного соединения. Для голоса нужен вход через Discord командиром нужной стороны.';
    if(access.republicCommander)return slot.index==null
      ? 'Голосование по следующему направлению доступно после начала суточной сессии. Если T0 не назначено, уточните время у ведущего.'
      : 'Открытого голосования для Республики пока нет. Ведущий публикует допустимые направления в текущей сессии.';
    if(access.cisCommander)return 'Если нет открытой консультации, следующий приказ своим силам можно задать во вкладке «Соединения».';
    return side?'Нет доступа к голосованию по текущему направлению.':'Войдите через Discord и проверьте, какая роль активна.';
  }
  function pollsView(s){
    const c=s.council,current=(c.polls||[]).filter(p=>!p.retired&&(!p.closed||p.side==='republic'&&p.slot===c.daily?.index||p.side==='cis'&&p.closed&&!p.decision));
    current.sort((a,b)=>Number(Boolean(a.closed))-Number(Boolean(b.closed))||Date.parse(a.end)-Date.parse(b.end));
    const now=current.map(p=>pollRow(s,p));
    const hist=(c.polls||[]).filter(p=>!current.includes(p)).slice().reverse();
    const cis=s.access?.side==='cis'&&!c.staff;
    const slot=(cis?c.cisCycle:c.daily)||{};
    const pollUnits=listUnits(c).filter(u=>!u.autonomous&&!['split','closed'].includes(u.status));
    const advisory=Array.isArray(c.proposals)?block('Предложения для 4-й армии',
      dash('Совещательные записи. Не открывают голосование и не меняют приказы армии.')+
      (c.canSubmitProposal?button('Подать предложение для 4-й армии','new-proposal',c.proposalUnit):'')+
      (c.proposals.length?[...c.proposals].reverse().map(p=>'<article class="council-report"><strong>'+esc(p.title)+'</strong><p>'+esc(p.text)+'</p><small>'+esc(date(p.at))+'</small><span class="tag">Ожидает рассмотрения</span></article>').join(''):dash('Предложений пока нет.'))):'';
    return block('Решения командования',dash(slot.index==null?'Календарь ожидает T0.':(cis?'Цикл КНС':'Сессия Республики')+' №'+(slot.index+1)+' · до '+date(slot.end))+
      (c.staff&&pollUnits.length?'<div class="btn-row">'+button('Открыть голосование по направлениям','new-poll')+'</div>':'')+
      dash(ballotHint(s,slot,current))+(now.length?now.join(''):''))+
      advisory+
      (hist.length?block('Прошедшие голосования',hist.map(p=>pollRow(s,p)).join('')):'');
  }
  const retreatStatuses={ordered:'Приказ отхода получен',blocked:'Отход заблокирован',loading:'Идёт эвакуация',transit:'Отход в пути',interrupted:'Отход прерван'};
  function combatRetreat(s,u){
    if(u.sighting)return null;
    return (s.combat?.retreats||[]).find(r=>r.unit===u.id&&r.side===u.side&&Object.hasOwn(retreatStatuses,r.status))||null;
  }
  function retreatLocked(s,u){
    return combatRetreat(s,u)||(!u.sighting&&(s.combat?.units||[]).some(v=>v.id===u.id&&v.side===u.side&&v.retreatLocked));
  }
  function positionLabel(s,u,retreat){
    const status=retreat?retreatStatuses[retreat.status]:statuses[u.status]||u.status||'Нет сведений';
    const place=u.status==='transit'?world(s,u.origin)+' → '+world(s,u.objective):world(s,u.planet);
    return status+' · '+place;
  }
  function retreatDetails(retreat){
    return retreat?.blockedReason?dash('Причина: '+retreat.blockedReason):'';
  }
  function orderAccess(s,u){
    return u.canCommand&&!u.sighting&&!['rep_army4','rep_army5'].includes(u.id)&&!u.engineeringLock&&!u.militaryTask&&!retreatLocked(s,u);
  }
  function currentOrder(s,u){
    const r=combatRetreat(s,u),order=activeOrder(s.council,u);
    show('Действующий приказ · '+u.name,dash(positionLabel(s,u,r))+retreatDetails(r)+
      (r?.reason?dash('Основание отхода: '+r.reason):'')+
      (order?dash((r?'Постоянный приказ приостановлен на время отхода. ':'')+orderLabel(s,order)):dash('Отдельного постоянного приказа нет.')));
  }
  function forcesView(s){
    const c=s.council;
    return block('Положение соединений',dash('Постоянные приказы исполняются на ближайшем собственном цикле: КНС — 12 часов, Республика — 24 часа. Отсутствие нового голосования не останавливает действующую задачу.')+
      listUnits(c).map(u=>{
        const aggregate=['rep_army4','rep_army5'].includes(u.id),order=activeOrder(c,u);
        const arrivalBlocked=!u.sighting&&u.status==='transit'&&u.arrivalBlocked;
        const task=u.action==='move'&&u.task?.trim()===holdTask?moveTask(s,u.objective||u.planet):u.task;
        const retreat=combatRetreat(s,u);
        let controls='';if(!aggregate){if(c.staff)controls+=button('Скорректировать состояние','unit',u.id);if((c.staff||u.canCommand||retreat)&&!u.sighting)controls+=button('Действующий приказ','current-order',u.id);if(formationOrder(s,u).canSet)controls+=button('Новый приказ','standing',u.id);if(orderAccess(s,u)&&order)controls+=button('Отменить следующий приказ','clear-standing',u.id);}
        return '<article class="council-card"><div><strong>'+esc(u.name)+'</strong><p>'+esc(positionLabel(s,u,retreat))+'</p>'+retreatDetails(retreat)+
        (aggregate?dash(u.id==='rep_army4'?'Общий учёт двух существующих батальонов; отдельного третьего хода нет.':'Плановые вылеты пяти групп учитываются отдельно по 48-часовому календарю.'):'')+
        (u.autonomous?dash(c.staff?'Автономная семья · служебное управление системы/A.':'Автономная семья · наблюдение за фактическими действиями.'):'')+
        (order?.needsAuthorityReview?dash('Прежний ручной приказ ожидает проверки системы/A; старые права его не исполняют.'):'')+
        (!retreat&&task?'<small>'+esc(task)+'</small>':'')+(order?dash((retreat?'Постоянный приказ приостановлен. ':'')+orderLabel(s,order)):'')+
        (retreat?(retreat.arrivalAt?dash('Расчётное прибытие · '+date(retreat.arrivalAt)):''):(arrivalBlocked?dash('Прибытие задерживается. '+arrivalBlocked):u.readyAt?dash('Расчётное прибытие · '+date(u.readyAt)):'')+(u.blockReason?dash(u.blockReason):''))+(u.at?'<small>'+esc(date(u.at))+'</small>':'')+'</div><div class="btn-row">'+controls+'</div></article>';
      }).join(''))+autonomousView(s);
  }
  function historyRows(s,hist){
    const groups=[];
    for(const row of hist.slice().reverse()){
      const r=row.cycleResult, previous=groups.at(-1), last=previous?.last, p=last?.cycleResult;
      const sameWait=row.kind==='cycle'&&last?.kind==='cycle'&&r?.action==='wait'&&r.status==='waiting'&&p?.action==='wait'&&p.status==='waiting'&&r.task&&r.task===p.task&&r.planet===p.planet;
      if(sameWait&&row.unit===last.unit&&row.side===last.side&&Number.isInteger(row.slot)&&last.slot===row.slot+1){previous.last=row;previous.rows.push(row);}
      else groups.push({first:row,last:row,rows:[row]});
    }
    const cycleStatus={waiting:'Ожидание',confirmed:'Начато или подтверждено',completed:'Завершено',resolved:'Исход записан',cancelled:'Отменено'};
    return groups.map(({first:x,last,rows})=>{
      const r=x.cycleResult, unit=s.council.units[x.unit||x.order?.unit]?.name||'Соединение';
      const title=x.kind==='authority_review'?'Приказ ожидает проверки':x.kind==='order_replaced'?'Заменён постоянный приказ':!r?'Итог цикла не сохранился':
        r.action==='wait'?'Новых действий нет':r.action==='continue'?'Продолжение текущего действия':r.action==='withdraw'?'Отход продолжается':
        r.action==='move'&&r.status==='completed'?'Переброска завершена':actions[r.action]||'Действие соединения';
      const summary=Number.isInteger(x.slot)?(last===x?'Цикл '+(x.slot+1):'Циклы '+(last.slot+1)+'–'+(x.slot+1)):'';
      const detail=r?.task||x.text||x.reason||x.task||(x.order?orderLabel(s,x.order):'');
      return '<article class="council-report"><strong>'+esc(unit+' · '+title)+'</strong>'+
        dash([summary,r?.planet?world(s,r.planet):'',r?cycleStatus[r.status]:'',last===x?date(x.at):date(last.at)+' — '+date(x.at)].filter(Boolean).join(' · '))+
        (detail?dash(detail):'')+(s.council.staff?'<details><summary>Подтверждённая запись</summary><pre class="commerce-json">'+esc(JSON.stringify(last===x?x:rows,null,2))+'</pre></details>':'')+'</article>';
    }).join('');
  }
  function autonomousView(s){
    const c=s.council,actionsLog=c.actions||[],pending=c.pendingBattles||actionsLog.filter(x=>x.autonomous&&x.action==='attack'&&x.status==='confirmed');
    const battles=pending.map(a=>'<article class="council-card"><div><strong>'+esc(c.units[a.unit]?.name||a.unit)+' · '+esc(a.task)+'</strong>'+dash(world(s,a.planet)+' · '+(s.planets.find(p=>p.id===a.planet)?.stages?.[a.stage]?.name||'Объект не раскрыт'))+dash('Начало · '+date(a.at)+' · срок реакции · '+date(a.deadline))+dash(a.needsResolution?'Срок истёк; нужен подтверждённый разбор. Таймер не назначает победителя.':'Ожидается реакция или подтверждённый игровой результат.')+'</div>'+(c.staff?button('Записать фактический исход','autonomous-result',a.id):'')+'</article>').join('');
    const past=actionsLog.filter(a=>a.autonomous&&a.status==='resolved').slice().reverse();
    const hist=c.autonomousHistory||[];
    return block('Самостоятельные действия',battles||dash('Нет доступных ожидающих разбора боевых событий.'))+(past.length?block('Фактические результаты',past.map(a=>'<article class="council-report"><strong>'+esc(c.units[a.unit]?.name||a.unit)+' · '+esc(a.task)+'</strong>'+dash(date(a.resolvedAt)+' · '+({success:'Успех',partial:'Частичный успех',failure:'Неудача',withdrawn:'Отход'}[a.result||a.outcome]||a.result||a.outcome||'Результат записан'))+'<p>'+esc(a.summary)+'</p></article>').join('')):'')+(hist.length?block('Хронология действий',historyRows(s,hist)):'');
  }
  function orderReadiness(s,u,action){
    if(u?.status==='transit')return 'Новый приказ доступен после подтверждения прибытия.';
    const pendingBattle=u&&(s.council?.pendingBattles||[]).some(b=>b.unit===u.id&&b.side===u.side);
    if(u?.inBattle||pendingBattle||['battle','combat'].includes(u?.status))return 'Новый приказ доступен после завершения боя.';
    if(u?.engineeringLock||u?.status==='repair')return 'Соединение занято ремонтом.';
    if(u?.militaryTask)return 'Соединение выполняет другую задачу.';
    if(['destroyed','split','closed'].includes(u?.status))return 'Этому соединению сейчас нельзя назначить приказ.';
    if(!u?.planet||u.status==='unplaced')return 'Ведущий должен подтвердить фактическую позицию.';
    if(u.available!==true)return 'Готовность соединения не подтверждена.';
    if(u.supplied!==true&&!['hold','recover','supply'].includes(action))return 'Нет подтверждённого снабжения для этого действия.';
    return '';
  }
  function formationOrder(s,u){
    const c=s.council;
    if(!c||!u||u.sighting)return {order:null,canSet:false,canCancel:false,block:''};
    const order=activeOrder(c,u);
    const canEdit=!window.RIM_OFFLINE&&!s.ended&&!s.campaignInfo?.archived&&orderAccess(s,u);
    const block=canEdit?orderReadiness(s,u,'hold'):'';
    return {order,canSet:canEdit&&!block,canCancel:canEdit&&Boolean(order),block,
      label:order?(actions[order.action]||'Постоянный приказ'):''};
  }
  function standingForm(u){
    const s=get();
    show('Новый приказ · '+u.name,form('standing',u.id,select('Действие','action',[['','Выберите действие'],...dict(actions)],'')+
      select('Целевая система','planet',worldChoices(s),u.planet)+
      input('Задача','task','text',true,'maxlength="500"')+'<p class="line-hint" data-standing-hold hidden></p><p class="line-hint" data-standing-readiness role="status"></p><div data-standing-stage></div><div data-standing-corridor></div>'+
      dash('Приказ исполняется в следующий цикл. Маршрут и время берутся из настроек кампании.'),'Подтвердить приказ'));
    const f=document.querySelector('[data-cform="standing"]');
    f.elements.action.required=true;
    standingStage(f);
  }
  function standingStage(f,stage='',corridor=''){
    const s=get(),u=s.council.units[f.dataset.uid];
    const holding=f.elements.action.value==='hold'&&Boolean(u?.planet);
    const planet=f.elements.planet,task=f.elements.task,notice=f.querySelector('[data-standing-hold]');
    planet.disabled=holding; planet.closest('label').hidden=holding; planet.closest('label').style.display=holding?'none':'';
    task.disabled=holding; task.closest('label').hidden=holding; task.closest('label').style.display=holding?'none':'';
    const moving=f.elements.action.value==='move';
    task.required=!holding&&!moving;
    task.placeholder=taskPlaceholder(s,f.elements.action.value,planet.value);
    notice.hidden=!holding;
    notice.textContent=holding?'Соединение остаётся на позиции: '+world(s,u.planet)+'.':'';
    if(holding)planet.value=u.planet;
    const readiness=f.querySelector('[data-standing-readiness]');
    if(readiness){
      const warning=(!f.elements.action.value?'Сначала выберите действие.':'')||orderReadiness(s,u,f.elements.action.value)||(f.elements.action.value==='attack'&&planet.value!==u?.planet?'Сначала перебросьте соединение в целевую систему. Атака доступна после прибытия.':'');
      const submit=f.querySelector('button[type="submit"]');
      if(submit)submit.disabled=Boolean(warning);
      readiness.textContent=warning||(u?.planet
        ?'Позиция: '+world(s,u.planet)+'. Готовность и снабжение проверяются автоматически.'
        :'');
    }
    const p=s.planets.find(p=>p.id===planet.value);
    const attacking=f.elements.action.value==='attack';
    f.querySelector('[data-standing-stage]').innerHTML=attacking?select('Объект для атаки','stage',[['','Выберите объект'],...(p?.stages||[]).map((x,i)=>[i,x.name])],stage??''):'';
    if(attacking)f.elements.stage.required=true;
    standingCorridor(f,corridor);
  }
  function standingCorridor(f,corridor=''){
    const s=get(),u=s.council.units[f.dataset.uid],pid=f.elements.planet.value;
    const landing=f.elements.action.value==='attack'&&f.elements.stage?.value==='1';
    const open=(s.military?.corridors||[]).filter(r=>r.side===u?.side&&r.planet===pid&&r.accessible).map(r=>[r.id,r.sector]);
    f.querySelector('[data-standing-corridor]').innerHTML=landing?select('Коридор высадки','landingCorridor',[['','Общий подход'],...open],corridor??''):'';
  }
  function autonomousResult(id){
    const s=get(),c=s.council,a=(c.pendingBattles||c.actions||[]).find(x=>x.id===id);if(!a)return;
    const ownUnits=listUnits(c),deps=(s.frontline?.deployments||[]).filter(x=>x.planet===a.planet&&x.count>0);
    const body=dash((c.units[a.unit]?.name||a.unit)+' · '+world(s,a.planet)+' · '+a.task)+select('Фактический результат','outcome',[['success','Успех'],['partial','Частичный успех'],['failure','Неудача'],['withdrawn','Отход']])+area('Что произошло в бою','summary')+'<fieldset><legend>Подтверждённые последствия</legend>'+checkbox('Контроль целевого объекта переходит атакующей стороне','capture')+checkbox('Целевой объект остановлен','disable')+checkbox('Целевой объект уничтожен','destroy')+input('Потерянные обычные щиты (если есть)','defenseLoss','number',false,'min="0" max="3"')+select('Потеря боеготовности соединения','force',[['','Не зафиксирована'],...ownUnits.map(x=>[x.id,x.name])])+select('Соединение с подтверждённой потерей мощности','powerUnit',[['','Не зафиксировано'],...ownUnits.map(x=>[x.id,x.name])])+input('Реальная потеря мощности','powerLoss','number',false,'min="0" step="any"')+select('Потерянное развёрнутое усиление','deployment',[['','Не зафиксировано'],...deps.map(x=>[x.id,(s.assetNames?.[x.asset]||x.asset)+' × '+x.count])])+input('Число потерянных единиц усиления','deploymentLoss','number',false,'min="0" step="1"')+'</fieldset>'+dash('Результат записывается один раз. Подтверждайте только фактически произошедшие изменения.');
    show('Исход самостоятельного боя',form('autonomous-result',id,body,'Зафиксировать результат'));
  }
  function intelView(s){
    const c=s.council,rows=(c.reports||[]).filter(r=>r.releases?.length).slice().sort((a,b)=>b.releases.at(-1).at.localeCompare(a.releases.at(-1).at));
    return block('Лента разведки',(c.canRecon?button('Запросить разведсводку','recon'):'')+(c.staff?button('Записать донесение вручную','intel'):'')+
      (rows.length?rows.map(r=>{const v=r.releases.at(-1);return '<article class="council-card"><div><strong>'+esc(kinds[v.type])+' · '+esc(intelLabels[intelCertainty(v)])+'</strong><p>'+esc(v.text)+'</p><small>'+esc(statuses[v.status])+' · '+esc(date(v.at))+'</small></div>'+button('Донесение','report',r.id)+'</article>'}).join(''):dash('Донесений пока нет.')));
  }
  function view(s){
    pageState=s;const c=s.council,key=host?.accessKey?.();if(key!=null&&key!==identity){identity=key;tab=s.access?.cisCommander&&!s.access?.admin?'units':'polls';}if(!c)return block('Военный совет',dash('Сведения совета недоступны.'));
    const dates=[c.daily?.end,c.cisCycle?.end,...(c.polls||[]).filter(p=>!p.closed).map(p=>p.end)].filter(Boolean).map(Date.parse).filter(v=>v>Date.now());
    next=dates.length?Math.min(...dates):Infinity;
    return '<div class="council-screen"><div class="btn-row council-tabs">'+[['polls',s.access?.side==='cis'&&!s.access?.admin?'Решения совета':'Голосования'],['units','Соединения'],['intel','Разведка']].map(([k,n])=>'<button class="btn '+(tab===k?'accent':'btn-lite')+'" type="button" aria-pressed="'+(tab===k)+'" data-council="tab" data-uid="'+k+'">'+n+'</button>').join('')+'</div><div id="council-body">'+({polls:pollsView,units:forcesView,intel:intelView}[tab])(s)+'</div></div>';
  }
  function planet(s,pid){
    const c=s.council;if(!c)return '';
    const reports=(c.reports||[]).filter(r=>r.releases?.at(-1)?.planet===pid),polls=(c.polls||[]).filter(p=>(p.options||[]).some(o=>o.planet===pid)&&(!p.closed||p.decision));
    const units=listUnits(c).filter(u=>u.planet===pid);
    if(!reports.length&&!polls.length&&!units.length)return '';
    return '<section class="world-brief"><h4>Данные Военного совета</h4>'+units.map(u=>'<p>'+esc(u.name)+(u.sighting?' · '+esc(confidence[u.certainty])+' · '+esc(date(u.at)):'')+'</p>').join('')+reports.map(r=>button(r.releases.at(-1).text,'report',r.id)).join('')+polls.map(p=>button((c.units[p.unit]?.name||p.unit)+' · направления','poll',p.id)).join('')+'</section>';
  }
  function optionFields(s,count){
    return '<fieldset class="council-option"><legend>Направление '+count+'</legend>'+select('Система','planet',worldChoices(s))+select('Действие','action',dict(actions))+input('Задача','task','text',true,'maxlength="220"')+button('Убрать направление','remove')+'</fieldset>';
  }
  function editIntel(id){
    const s=get(),c=s.council;
    show(id?'Уточнение донесения':'Разведдонесение',form('intel',id,select('Кому известно','scope',dict(scopes),'staff')+select('Тип','reportKind',dict(kinds))+select('Статус','status',dict({current:statuses.current,outdated:statuses.outdated,refuted:statuses.refuted}))+select('Достоверность','certainty',dict(confidence),'unverified')+
      select('Система','planet',[['','Не указана'],...worldChoices(s)])+'<div data-council-objects></div>'+select('Наблюдаемое соединение','unit',[['','Не указано'],...listUnits(c).map(u=>[u.id,u.name])])+
      input('Дата события, МСК (по умолчанию сейчас)','observedAt','datetime-local',false)+input('Источник внутри кампании','source')+
      area('Что установлено','text')+area('Что пока неизвестно','unknown',false)+area('Стратегическое значение','impact',false)+area('Закрытая заметка ведущего','privateNote',false,1500),'Записать'));
  }
  function reportView(id){
    const s=get(),r=s.council.reports.find(v=>v.id===id);if(!r)return;
    show('Разведдонесение',r.releases.slice().reverse().map(v=>'<article class="council-report"><strong>'+esc(kinds[v.type])+' · '+esc(intelLabels[intelCertainty(v)])+' · '+esc(statuses[v.status])+'</strong><p>'+esc(v.text)+'</p>'+
      '<small>Источник · '+esc(v.source)+'</small>'+
      (intelCertainty(v)==='pending'?dash('Здесь нет новых фактов. После публикации наблюдения запросите новую сводку или откройте уточнение ведущего.'):'<small>Наблюдение · '+esc(date(v.observedAt))+'</small>')+
      '<small>Получение сводки · '+esc(date(v.at))+' · '+esc(scopes[v.scope])+'</small>'+
      (v.planet?'<small>'+esc(world(s,v.planet))+(v.stage!=null?' · '+esc(s.planets.find(p=>p.id===v.planet).stages[v.stage].name):'')+'</small>':'')+
      (v.unknown?'<p>Неизвестно · '+esc(v.unknown)+'</p>':'')+(v.impact?'<p>Значение · '+esc(v.impact)+'</p>':'')+'</article>').join('')+
      (s.council.staff?dash(r.privateNote||'')+button('Добавить уточнение или опровержение','intel',id):''));
  }
  function pollView(id,s=get()){
    const c=s?.council,p=c?.polls?.find(v=>v.id===id);if(!p)return false;
    const options=(p.options||[]).map(o=>'<article class="council-report"><strong>'+esc(world(s,o.planet))+' · '+esc(o.task)+'</strong>'+
      '<p>'+esc(actions[o.action]||o.action)+'</p>'+
      (p.counts&&Object.hasOwn(p.counts,o.id)?'<small>Голосов · '+p.counts[o.id]+'</small>':'')+
      (p.mine===o.id?'<span class="tag">Ваш голос</span>':'')+(o.eligible===false?dash('Направление сейчас недоступно.'):'')+
      (p.canVote&&!p.closed&&o.eligible?button(p.mine===o.id?'Выбрано':'Проголосовать','vote',id,o.id):'')+'</article>').join('');
    let controls='';
    if(c.staff&&!p.retired&&!p.closed)controls=button('Закрыть голосование','close',id);
    if(c.staff&&!p.retired&&!window.RIM_OFFLINE&&p.closed&&!p.decision)controls=form('decide',id,select('Подтверждённое направление','option',p.options.map(o=>[o.id,o.task])),'Утвердить направление')+button('Отложить назначение','defer',id);
    if(p.decision){const o=(p.options||[]).find(o=>o.id===p.decision.option);controls='<strong>'+esc(o?'Утверждено · '+o.task:'Назначение отложено')+'</strong>'+dash(p.decision.reason&& !Object.values(auditAction).includes(p.decision.reason)?p.decision.reason:'')+dash('Время решения · '+date(p.decision.at))}
    const note=p.retired?'Это архивный бюллетень. Соединение действует автономно; голосование по этой записи больше не проводится.'
      :p.closed?'Голосование закрыто. Новый голос здесь записать нельзя.'
      :!p.canVote?'Для голоса войдите через Discord командиром той стороны, для которой открыт вопрос.'
      :!(p.options||[]).some(o=>o.eligible)?'Сейчас все варианты недоступны. Ведущий может проверить готовность соединения и условия маршрута.'
      :'Голос можно изменить до закрытия. Он сам не отправляет соединение.';
    show('Направления · '+(c.units?.[p.unit]?.name||p.unit),dash(note)+dash('До '+date(p.end))+options+controls);
    return true;
  }
  function openDecision(id){
    const state=host?.session?.()?.state;
    return Boolean(state&&typeof id==='string'&&id&&pollView(id,state));
  }
  document.addEventListener('click',async e=>{
    const btn=e.target.closest?.('[data-council]');if(!btn)return;
    const s=get(),c=s.council,{council:act,uid:id='',extra}=btn.dataset;
    if(act==='tab'){
      if(!['polls','units','intel'].includes(id))return;
      tab=id;document.querySelector('.council-screen').outerHTML=view(s);
      document.querySelector('.council-tabs [aria-pressed="true"]')?.focus?.({preventScroll:true});return
    }
    if(act==='poll'){pollView(id);return}if(act==='report'){reportView(id);return}
    if(window.RIM_OFFLINE)return;
    if(act==='recon'){
      if(c.canRecon)show('Разведсводка по системе',form('recon','',
        select('Система','planet',worldChoices(s))+'<input type="hidden" name="focus" value="briefing">'+
        dash('Сводка собирает свои данные и уже опубликованные для вашей стороны наблюдения. Если подтверждения пока нет, это будет указано в ленте; запрос не раскрывает закрытые сведения.'),'Запросить сводку'));
      return;
    }
    if(act==='new-proposal'){
      if(c.canSubmitProposal&&id===c.proposalUnit)show('Предложение для 4-й армии',form('proposal',id,
        area('Что предлагаете?','text',true,2000)+
        dash('Запись появится в Военном совете со статусом «Ожидает рассмотрения». Это не голосование и не приказ.'),'Подать предложение'));
      return;
    }
    if(act==='vote'){
      const ballot=(c.polls||[]).find(x=>x.id===id), locationAtOpen=location.hash;
      if(!ballot||ballot.closed||!ballot.canVote||!ballot.options?.some(o=>o.id===extra&&o.eligible)){
        host.notify?.('Этот вариант больше не доступен для голосования. Откройте актуальный вопрос.');
        return;
      }
      if(ballot.mine===extra)return;
      if(await host.submit({type:'council_vote',poll:id,option:extra},'Голос записан. До закрытия можно выбрать другой вариант.')&&location.hash===locationAtOpen&&!document.querySelector('#overlay[open]'))pollView(id);
      return
    }
    if(act==='current-order'){
      const u=c.units[id];
      if(u&&!u.sighting&&(c.staff||u.canCommand||combatRetreat(s,u)))currentOrder(s,u);
      return;
    }
    if(['standing','clear-standing'].includes(act)){
      const u=c.units[id];if(!u||!orderAccess(s,u))return;
      if(act==='standing')standingForm(u);
      else show('Отмена следующего приказа',form('clear-standing',id,dash('Следующий цикл больше не будет исполнять этот приказ.'),'Отменить приказ'));
      return;
    }
    if(!c.staff)return;
    if(act==='add'){const container=btn.form.querySelector('.council-choices');if(container.children.length<8)container.insertAdjacentHTML('beforeend',optionFields(s,container.children.length+1));return}
    if(act==='remove'){const g=btn.closest('fieldset');if(g.parentElement.children.length>1)g.remove();return}
    if(act==='defer'){show('Отложить назначение',form('defer',id,dash('Новое направление пока не будет назначено.'),'Зафиксировать решение'));return}
    if(act==='close'){await host.submit({type:'council_close',poll:id});return}
    if(act==='intel'){editIntel(id);return}
    if(act==='clocks'){window.RimCampaign.calendar();return}
    if(act==='autonomous-result'){autonomousResult(id);return}
    if(act==='new-poll'){show('Варианты направлений',form('new-poll','',select('Соединение','unit',[['','Выберите соединение'],...listUnits(c).filter(u=>!u.autonomous&&!['split','closed'].includes(u.status)).map(u=>[u.id,sides[u.side]+' · '+u.name])])+
      '<div data-cis-end hidden>'+input('Закрытие консультации КНС, МСК','end','datetime-local',false)+'</div>'+
      '<div data-rep-repeat hidden>'+checkbox('Повторять доступные варианты в следующих суточных сессиях Республики','repeat',false)+'</div><p data-poll-scope class="line-hint" aria-live="polite"></p><div data-cis-readiness aria-live="polite" hidden></div>'+
      '<div class="council-choices">'+optionFields(s,1)+'</div>'+button('Добавить направление','add'),'Опубликовать'));syncPollMode(document.querySelector('[data-cform="new-poll"]'));return}
    const u=c.units[id];if(!u)return;
    if(act==='unit'){show(u.name,form(act,id,(u.status==='unplaced'?select('Подтверждённая позиция','planet',[['','Выберите фактическую позицию'],...worldChoices(s)]):'')+checkbox('Соединение доступно','available',u.available)+checkbox('Обеспечено снабжением','supplied',u.supplied)));return}
    if(act==='cycle'){show(u.name,form(act,id,select('Задача в текущем цикле','action',dict(actions))+select('Целевая система','planet',worldChoices(s),u.planet)+input('Содержание задачи','task')+'<input type="hidden" name="slot" value="'+esc(c.cisCycle?.index??'')+'">','Подтвердить действие'));return}
    if(['arrive','dispatch','recall'].includes(act)){show(u.name,form(act,id,dash({arrive:'Соединение прибыло в систему назначения.',dispatch:'Соединение отправляется по назначенному направлению.',recall:'Назначение соединения будет отозвано.'}[act]),'Подтвердить'));return}
  });
  function syncPollMode(f){
    const c=council(),u=c.units[f.elements.unit.value],cis=u?.side==='cis';
    const end=f.elements.end,repeat=f.elements.repeat;
    f.querySelector('[data-cis-end]').hidden=!cis;end.disabled=!cis;end.required=cis;
    f.querySelector('[data-rep-repeat]').hidden=!u||cis;repeat.disabled=!u||cis;
    if(cis)repeat.checked=false;else end.value='';
    const waiting=u?.side==='republic'&&c.daily?.index==null;
    f.querySelector('[data-poll-scope]').textContent=!u?'Сначала выберите соединение.':cis?'КНС: консультация только для командиров КНС. Она не отдаёт приказ автоматически.':waiting?'Республика: голосование доступно после начала первой суточной сессии. Дата задаётся в календаре кампании.':'Республика: голосование командиров до конца текущей суточной сессии.';
    const readiness=f.querySelector('[data-cis-readiness]'),checks=cis?(u.consultationChecks||[]):[];
    readiness.hidden=!cis;
    readiness.innerHTML=cis?dash(u.name+' · '+(checks.length?checks.join('; ')+'.':'маршрут и снабжение проверяются отдельно для каждого направления.'))+
      (checks.length&&(u.status==='unplaced'||u.available===false&&!['transit','battle','combat','repair','destroyed'].includes(u.status)&&!u.inBattle&&!u.engineeringLock&&!u.militaryTask)
        ?dash('Если фактические данные изменились, откройте настройки соединения и после сохранения заново заполните форму.')+button('Скорректировать состояние','unit',u.id):'')+
      '<p class="line-hint">Удержание доступно только на текущей позиции. Для других действий проверьте снабжение и, если цель в другой системе, маршрут на <a href="#hq">карте в Штабе</a>.</p>':'';
    const submit=f.querySelector('[type=submit]');
    submit.disabled=!u||waiting||checks.length>0;submit.textContent=cis?'Открыть консультацию КНС':u?'Опубликовать голосование Республики':'Выберите сторону и соединение';
  }
  document.addEventListener('change',e=>{
    const f=e.target.closest?.('form[data-cform]');if(!f)return;
    if(f.dataset.cform==='standing'&&['planet','action'].includes(e.target.name))standingStage(f);
    if(f.dataset.cform==='standing'&&e.target.name==='stage')standingCorridor(f);
    if(f.dataset.cform==='new-poll'&&e.target.name==='unit')syncPollMode(f);
    if(f.dataset.cform==='intel'&&e.target.name==='planet'){
      const p=get().planets.find(p=>p.id===e.target.value);
      f.querySelector('[data-council-objects]').innerHTML=p?select('Объект','stage',[['','Не указан'],...p.stages.map((x,i)=>[i,x.name])]):'';
    }
  });
  document.addEventListener('submit',async e=>{
    const f=e.target;if(!f.matches?.('form[data-cform]'))return;e.preventDefault();if(window.RIM_OFFLINE)return;
    const id=f.dataset.uid,kind=f.dataset.cform,d=new FormData(f),v=Object.fromEntries(d),send={...v,type:'council_'+kind};
    try{
      if(Number(f.dataset.version)!==host.session().version)throw new Error('Состояние изменилось. Откройте форму заново.');
      if(auditAction[kind])send.reason=auditAction[kind];
      if(kind==='standing'){
        send.type='council_order';send.unit=id;
        if(!Object.hasOwn(actions,v.action))throw Error('Сначала выберите действие.');
        if(v.action==='hold'&&council().units[id]?.planet){
          send.planet=council().units[id].planet;
          send.task=holdTask;
        }
        if(v.action==='move'&&(!v.task?.trim()||v.task.trim()===holdTask))send.task=moveTask(get(),v.planet);
        if(v.action==='attack'&&v.stage!=null&&v.stage!=='')send.stage=Number(v.stage);
      }
      if(kind==='clear-standing'){send.type='council_clear_order';send.unit=id;}
      if(kind==='autonomous-result'){send.type='council_resolve';send.id=id;send.effects=[];for(const k of ['capture','disable','destroy'])if(d.has(k))send.effects.push({kind:k});if(Number(v.defenseLoss)>0)send.effects.push({kind:'defense',count:Number(v.defenseLoss)});if(v.force)send.effects.push({kind:'force',target:v.force});if(v.powerUnit&&Number(v.powerLoss)>0)send.effects.push({kind:'power',target:v.powerUnit,count:Number(v.powerLoss)});if(v.deployment&&Number(v.deploymentLoss)>0)send.effects.push({kind:'deployment',target:v.deployment,count:Number(v.deploymentLoss)});for(const k of ['capture','disable','destroy','defenseLoss','force','powerUnit','powerLoss','deployment','deploymentLoss'])delete send[k];}
      if(kind==='clock')send.anchor=stamp(v.anchor);
      if(kind==='new-poll'){
        send.type='council_poll';send.options=[...f.querySelectorAll('fieldset')].map(el=>Object.fromEntries([...el.querySelectorAll('[name]')].map(n=>[n.name,n.value])));
        const unit=council().units[v.unit];
        if(!unit)throw Error('Выберите соединение.');
        const cis=unit.side==='cis';
        if(!cis&&council().daily?.index==null)throw Error('Сначала дождитесь первой суточной сессии Республики.');
        send.repeat=!cis&&d.has('repeat');if(cis)send.end=stamp(v.end);else delete send.end;
      }
      if(kind==='unit'){
        if(council().units[id]?.status==='unplaced'&&!v.planet)throw Error('Выберите подтверждённую позицию соединения.');
        send.type='council_force';send.unit=id;send.available=d.has('available');send.supplied=d.has('supplied');
      }
      if(['arrive','dispatch','recall','cycle'].includes(kind))send.unit=id;
      if(kind==='cycle')send.slot=v.slot===''?null:Number(v.slot);
      if(kind==='decide'||kind==='defer')send.poll=id;
      if(kind==='proposal')send.unit=id;
      if(kind==='intel'){send.observedAt=stamp(v.observedAt);send.stage=v.stage===''||v.stage==null?null:Number(v.stage);if(id)send.report=id;if(!send.privateNote)delete send.privateNote}
      const submit=f.querySelector('[type=submit]');submit.disabled=true;
      try{await host.submit(send,kind==='proposal'?'Предложение для 4-й армии подано. Ожидает рассмотрения.':kind==='recon'?'Запись добавлена в ленту разведки. В ней указан статус сведений.':undefined)}finally{submit.disabled=false}
    }catch(err){f.querySelector('.errorbox').textContent=err.message}
  });
  setInterval(()=>{if(!document.hidden&&document.querySelector('.council-screen')&&!window.RIM_OFFLINE&&Date.now()>=next&&Date.now()-last>=15000){last=Date.now();host?.reload?.()}},15000);
  window.RimCouncil={connect(api){host=api},view,planet,openDecision,formationOrder,autonomous:autonomousView};
})();
