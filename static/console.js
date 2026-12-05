/* Cross-campaign access, editorial tasks and future tariffs. Uses regular server permissions. */
(() => {
  'use strict';
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const cid = new URLSearchParams(location.search).get('campaign');
  const url = path => '/api/' + path + (cid ? '?campaign=' + encodeURIComponent(cid) : '');
  const dlg = document.createElement('dialog');
  dlg.id = 'office-dialog';
  document.body.append(dlg);
  let reply = null, page='operations', error='';
  const access=()=>window.OuterShell?.accessKey?.();
  function clear(){reply=null;error='';if(dlg.open)dlg.close();dlg.replaceChildren()}
  const vocabulary={owner:'Владелец',gm:'Ведущий',lead:'Координатор',reviewer:'Проверяющий',player:'Участник',guest:'Наблюдатель'};
  const taskNames={OPEN:'Выдано',IN_PROGRESS:'В работе',REVIEW:'На проверке',REVISION:'Доработка',ACCEPTED:'Принято',DONE:'Завершено',BLOCKED:'Есть препятствие'};
  const tariffNames={recon:'Разведка',sabotage:'Диверсия',assault:'Наступление на поверхности',space:'Космическое наступление',fortify:'Укрепление',infantry:'Пехота',armor:'Бронетехника',air:'Авиация',orbital:'Орбитальная поддержка',repair:'Восстановление'};
  const option=(v,s)=>'<option value="'+esc(v)+'">'+esc(s)+'</option>';
  const field=(label,name,control)=>'<label class="field"><span>'+esc(label)+'</span>'+control.replace('FIELD','name="'+name+'"')+'</label>';
  const input=(label,name,attrs='')=>field(label,name,'<input FIELD required '+attrs+'>');
  const select=(label,name,opts)=>field(label,name,'<select FIELD>'+opts+'</select>');
  const form=(kind,inner,caption)=>'<form class="fields" data-office="'+kind+'">'+inner+'<button class="btn accent" type="submit">'+esc(caption)+'</button></form>';
  const note=s=>'<p class="line-hint">'+esc(s)+'</p>';
  function taskMarkup(office,role) {
    const mayAssign=['owner','gm','lead'].includes(role);
    let html=office.tasks.length?'':note('Поручений пока нет.');
    for (const task of [...office.tasks].reverse()) {
      const next={OPEN:['IN_PROGRESS'],IN_PROGRESS:['REVIEW'],REVIEW:['ACCEPTED','REVISION'],REVISION:['IN_PROGRESS'],ACCEPTED:['DONE'],BLOCKED:[task.previous||'IN_PROGRESS']}[task.status]||[];
      if (!['DONE','BLOCKED'].includes(task.status))next.push('BLOCKED');
      const choices=next.filter(s=>!['ACCEPTED','REVISION','DONE'].includes(s)||['lead','owner'].includes(role));
      html+='<details class="office-item"><summary>'+esc(task.id)+' · '+esc(task.title)+' · '+esc(taskNames[task.status])+'</summary>'+note(task.criteria)+'<p>'+esc(task.assignee)+(task.report?' · '+esc(task.report):'')+'</p>';
      if(choices.length)html+=form('task_move','<input type="hidden" name="id" value="'+esc(task.id)+'">'+select('Новый статус','status',choices.map(k=>option(k,taskNames[k])).join(''))+input('Отчёт или основание','report','maxlength="1800"'),'Сохранить изменение');
      html+='</details>';
    }
    if(mayAssign)html+=form('task_create',input('Задача','title','maxlength="180"')+input('Исполнитель (логин)','assignee','maxlength="48"')+input('Критерии приёмки','criteria','maxlength="1200"'),'Выдать поручение');
    return html;
  }
  function render() {
    const {state,role}=reply, office=state.office||{tasks:[],revisions:[],audit:[]};
    const tabs=[['operations','Кампании']];
    if(state.office)tabs.push(['tasks','Поручения'],['versions','Редакции']);
    if(state.access?.admin||role==='owner')tabs.push(['members','Доступ']);
    if(!tabs.some(([id])=>id===page))page=tabs[0][0];
    let body='';
    if(page==='operations'){
      body+='<div class="office-links">'+reply.campaigns.map(x=>'<a class="btn-lite" href="?campaign='+encodeURIComponent(x.id)+'#hq">'+esc(x.title)+(reply.campaign===x.id?' · открыта':'')+'</a>').join('')+'</div>';
      if(role==='owner')body+=form('campaign_create',input('Название новой кампании','title','maxlength="90"')+note('Это отдельная кампания с базовыми правилами текущей версии сайта. Ходы, ресурсы и история открытой кампании не копируются.'),'Создать новую кампанию');
      if(role==='owner')body+=form('campaign_archive','<input type="hidden" name="archived" value="'+(!state.campaignInfo.archived)+'">'+note('Архив сохраняет историю и приостанавливает запись результатов.'),state.campaignInfo.archived?'Вернуть в работу':'Перевести в архив');
    }
    if(page==='tasks')body=taskMarkup(office,role);
    if(page==='versions'){
      body+=note('Правила открытой кампании: '+(state.rulesVersion||'смотрите справочник')+'. Новый тариф вступит в силу при открытии выбранного хода.');
      body+=office.revisions.map(r=>'<div class="office-item"><b>'+esc(r.title)+'</b> · '+esc(tariffNames[r.field]||r.field)+' '+esc(r.value)+' ОР · ход '+esc(r.turn)+' · '+(r.status==='active'?'применено':r.status==='obsolete'?'отменено правилами':'ожидает')+'<p>'+esc(r.reason)+'</p>'+(r.outcome?'<p class="line-hint">'+esc(r.outcome)+'</p>':'')+'</div>').join('');
      if(role==='owner')body+=form('revision_queue',input('Название редакции','title')+select('Тариф','field',Object.keys(state.tariffs).map(k=>option(k,tariffNames[k]||k)).join(''))+'<div class="pair">'+input('Стоимость, ОР','value','type="number" min="0" max="1000" value="1"')+input('Ход вступления','turn','type="number" min="'+(state.turn.number+1)+'" value="'+(state.turn.number+1)+'"')+'</div>'+input('Основание','reason'),'Утвердить на будущий ход');
    }
    if(page==='members'){
      const members=state.members||[];
      body+='<div>'+members.map(m=>'<p class="office-row"><strong>'+esc(m.name)+'</strong> '+esc(vocabulary[m.role]||m.role)+'</p>').join('')+'</div>';
      if(role==='owner')body+=form('member_grant',input('Логин участника','name','autocomplete="off" maxlength="48"')+select('Права в кампании','role',['player','gm'].map(v=>option(v,vocabulary[v])).join(''))+note('Для назначения ведущего нужен служебный допуск Discord. Права владельца задаются в конфигурации сервера.'),'Сохранить доступ');
      body+='<h3>Сторона участника Discord</h3>'+note('При членстве в обоих серверах одну игровую сторону назначает администратор. До назначения игровые сведения скрыты.');
      body+=form('member_side',input('Учётная запись Discord','name','autocomplete="off" maxlength="48" pattern="discord:[0-9]{15,22}" list="office-discord-members" placeholder="discord:123456789012345678"')+'<datalist id="office-discord-members">'+members.filter(m=>m.name.startsWith('discord:')).map(m=>option(m.name,m.name)).join('')+'</datalist>'+select('Игровая сторона','side',option('republic','Республика')+option('cis','КНС'))+input('Основание назначения','reason','maxlength="500"'),'Назначить сторону');
      body+='<h3>Командирские права Discord</h3>'+note('Назначение стороны не выдаёт командирские права. Право командира Республики определяется ролью на её Discord-сервере. Для командования КНС нужны членство на сервере КНС и один из четырёх назначенных Discord-аккаунтов.')+note('Интеграция Discord · '+(reply.discord?.enabled?'настроена':'ожидает настройки'))+note('Администратор может приостановить доступ назначенного командира КНС, но не может добавить сюда посторонний аккаунт.');
    }
    dlg.setAttribute('aria-labelledby','office-title');dlg.innerHTML='<div class="modal-head"><div><div class="eyebrow">Штаб кампании</div><h2 id="office-title">Управление штабом</h2></div><button class="icon-btn" type="button" data-office-close aria-label="Закрыть">×</button></div><div class="office-body"><div class="cluster">'+tabs.map(([id,l])=>'<button class="btn '+(page===id?'accent':'')+'" type="button" aria-pressed="'+(page===id)+'" data-office-tab="'+id+'">'+esc(l)+'</button>').join('')+'</div><p class="errorbox" role="alert">'+esc(error)+'</p>'+body+'</div>';
  }
  async function read() {
    const token=access();if(!token)return false;
    const res=await fetch(url('state'),{cache:'no-store'});
    if(!res.ok)throw Error('Не удалось загрузить штаб.');
    const data=await res.json();if(token!==access())return false;
    reply=data;return true;
  }
  async function open() {
    if(window.RIM_OFFLINE)return;
    const token=access();if(!token)return;error='';
    try{if(!await read()||token!==access())return;render();if(!dlg.open)dlg.showModal();}
    catch(e){if(token!==access())return;dlg.innerHTML='<p>'+esc(e.message)+'</p><button data-office-close>Закрыть</button>';if(!dlg.open)dlg.showModal();}
  }
  dlg.addEventListener('click',ev=>{
    if(ev.target.closest('[data-office-close]'))dlg.close();
    const node=ev.target.closest('[data-office-tab]');if(node){page=node.dataset.officeTab;error='';render();dlg.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});}
  });
  dlg.addEventListener('submit', async ev=>{
    ev.preventDefault();const token=access();if(!token||!reply)return;const f=ev.target,action=Object.fromEntries(new FormData(f));action.type=f.dataset.office;
    if(action.type==='revision_queue'){action.turn=Number(action.turn);action.value=Number(action.value);}
    if(action.type==='campaign_archive')action.archived=action.archived==='true';
    const btn=f.querySelector('[type=submit]');btn.disabled=true;error='';
    const signature=JSON.stringify([reply.version,action]);
    if(f._command?.signature!==signature)f._command={signature,id:globalThis.crypto?.randomUUID?.()||String(Date.now())+Math.random()};
    try{
      const res=await fetch(url('action'),{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':reply.csrf},body:JSON.stringify({version:reply.version,request_id:f._command.id,action})});
      const obj=await res.json();if(token!==access())return;if(!res.ok){if(res.status===409){if(!await read()||token!==access())return;render();}throw Error(obj.error||'Не удалось сохранить.');}
      reply=obj;render();if(window.OuterShell?.refresh)await window.OuterShell.refresh();
    }catch(e){if(token!==access())return;error=e.message;const box=dlg.querySelector('[role=alert]');if(box)box.textContent=error;btn.disabled=false;}
  });
  function attachControls() {
    const loggedIn=!window.RIM_OFFLINE && !!document.querySelector('#identity [data-act="profile"]');
    if(!loggedIn){
      if(dlg.open)dlg.close();
      dlg.replaceChildren();reply=null;
      return;
    }
    for(const slot of document.querySelectorAll('[data-console-slot]:empty')){
      const b=document.createElement('button');b.type='button';b.className='btn-lite';
      b.textContent='Управление штабом';slot.append(b);
    }
  }
  const watcher=new MutationObserver(attachControls);
  for(const key of ['#content','#identity','#dialog-body']){
    const host=document.querySelector(key);if(host)watcher.observe(host,{childList:true,subtree:true});
  }
  attachControls();
  window.OuterConsole={clear};
  window.addEventListener('outer-console',open);
  document.addEventListener('click',e=>{if(e.target.closest('[data-console-slot]'))open();});
  const css=document.createElement('style');css.textContent='.office-body{padding:18px 22px;display:grid;gap:16px}.office-item,.office-row{padding:10px 0;border-bottom:1px solid #343440}.office-item summary{cursor:pointer}.office-item .fields{margin-top:10px}.office-links,.office-body .fields{display:grid;gap:10px}.office-body .fields{border-top:1px solid #343440;padding-top:16px}';document.head.append(css);
})();
