/* Physical tactical tasks use only the permitted server snapshot. */
(() => {
  'use strict';
  let shell;
  const rows=x=>Array.isArray(x)?x:Object.values(x||{});
  const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state=()=>shell?.session()?.state||{};
  const data=()=>state().military||{};
  const live=()=>!window.RIM_OFFLINE;
  const units=()=>rows(state().combat?.units).filter(u=>!['closed','split','unplaced','destroyed'].includes(u.status));
  const unit=id=>units().find(u=>u.id===id);
  const objects=()=>rows(state().installations?.objects);
  const title=id=>rows(state().formations?.units).find(u=>u.id===id)?.name||unit(id)?.name||id||'Не назначено';
  const planet=id=>state().planets?.find(p=>p.id===id)?.name||id;
  const note=s=>'<p class="line-hint">'+esc(s)+'</p>';
  const btn=(s,action,id='')=>live()?'<button type="button" class="btn-lite" data-military="'+esc(action)+'" data-id="'+esc(id)+'">'+esc(s)+'</button>':'';
  const input=(name,label,type='text',value='',attrs='')=>'<label class="field"><span>'+esc(label)+'</span><input name="'+esc(name)+'" type="'+type+'" value="'+esc(value)+'" '+attrs+'></label>';
  const select=(name,label,options,value='',required=false)=>'<label class="field"><span>'+esc(label)+'</span><select name="'+esc(name)+'"'+(required?' required':'')+'>'+options.map(([id,text])=>'<option value="'+esc(id)+'"'+(String(id)===String(value)?' selected':'')+'>'+esc(text)+'</option>').join('')+'</select></label>';
  const check=(name,label,checked=false)=>'<label class="check"><input type="checkbox" name="'+esc(name)+'"'+(checked?' checked':'')+'> '+esc(label)+'</label>';
  const statuses={working:'Выполняется',paused:'Приостановлено',completed:'Подтверждён результат',failed:'Задача не выполнена',cancelled:'Отменено',left_at_position:'Оставлено на позиции'};
  function form(name,kind,id,body){if(!live())return;shell.modal(name,'<form class="fields" data-military-form="'+esc(kind)+'" data-id="'+esc(id)+'" data-version="'+esc(shell.session().version)+'" data-access="'+esc(shell.accessKey())+'">'+body+(kind==='purchase'?'':'<label class="field"><span>Что произошло</span><textarea name="reason" required maxlength="1500"></textarea></label>')+'<div class="errorbox" role="alert"></div><button class="btn primary" type="submit">Подтвердить</button></form>','Военные задачи');}
  function purchase(sku,side){
    if(!live()||!data().canCommand)return;
    const kind=sku==='military_strike'?'strike':'scorch',list=rows(data().capabilities).filter(x=>x.side===side&&x.actions?.includes(kind));
    if(!list.length){
      shell.modal('Запланировать пока нельзя','<div class="stack">'+
        note(kind==='strike'?'Для этой задачи ещё нет подтверждённого десантного флота и доступной цели.':'Для этой задачи ещё нет подтверждённого инженерного соединения и подходящего своего объекта.')+
        note(data().canManage?'Подтвердите силы и объект в разделе «Силы» → «Военные объекты и эвакуация» → «Средства задачи», затем вернитесь к покупке.':'Ведущий должен подтвердить силы и подходящий объект. После этого задача появится в форме.')+
        '<div class="btn-row">'+(data().canManage?'<a class="btn accent" href="#armies" data-start-jump="military-actions">К военным объектам</a><button type="button" class="btn-lite" data-military="configure" data-id="capability">Открыть «Средства задачи»</button>':'')+'<button type="button" class="btn-lite" data-act="dismiss">Вернуться в магазин</button></div></div>','Военные задачи');return;
    }
    const cost=kind==='scorch'?4:side==='republic'?12:9;
    const preferred=shell.selectedPlanet?.();
    const local=list.filter(x=>x.planet===preferred);
    const chosen=local.length===1?local[0].id:!preferred&&list.length===1?list[0].id:'';
    form(kind==='scorch'?'План: уничтожение своего военного объекта':'План: удар десантного флота','purchase',sku,
      select('capability','Подтверждённые силы и цель',[['','Выберите силы и цель'],...list.map(x=>[x.id,(planet(x.planet)||'Планета не указана')+' · '+title(x.unit)+' · '+(objects().find(o=>o.id===x.object)?.title||'Зарегистрированный объект')])],chosen,true)+
      (preferred&&!local.length?note('На выбранной планете нет подтверждённой цели этой задачи. В списке указаны системы, где командование зарегистрировало силы и цель.'):'')+
      input('side','','hidden',side)+note('Цена: '+cost+' ОР. План пойдёт на закупочное голосование.'));
  }
  function order(o,command){
    if(o.category!=='military'||!data().canManage||!live())return false;
    let body=note(o.title+' · '+title(o.jobSpec?.unit)+' · '+(o.objectId||o.jobSpec?.object||''));
    if(command==='complete')body+=select('result','Фактический результат',[['failed','Не удалось выполнить задачу'],['damaged','Объект повреждён'],['destroyed','Объект уничтожен'],['suppressed','Подавлена противодесантная батарея']])+input('damage','Потерянная прочность отдельной установки (при повреждении)','number','','min="0" step="any"')+(objects().find(x=>x.id===(o.objectId||o.jobSpec?.object))?.inBaseG?input('garrisonDamage','Подтверждённая потеря внутри G (без второго списания)','number','','min="0" step="any"'):'');
    form('Исполнение оплаченной задачи','order',o.id,body+input('command','','hidden',command));return true;
  }
  function configure(kind){
    if(!data().canManage||!live())return;
    const forceOptions=units().map(u=>[u.id,title(u.id)+' · '+planet(u.planet)]);
    let body=input('id','Устойчивый ID записи','text','','required');
    if(kind!=='corridor')body+=select('unit','Реальное соединение',forceOptions);
    if(kind==='capability')body+=select('object','Конкретный военный объект',objects().map(o=>[o.id,(o.title||o.id)+' · '+planet(o.planet)]))+
      check('scorch','Инженерное уничтожение своего объекта')+check('strike','Самостоятельный удар десантного флота')+
      input('workHours','Подтверждённое рабочее время, часы','number','','required min="0.01" step="any"')+
      ['accessible','supplied','materials','means','orbitAccess'].map((k,i)=>check(k,['Есть доступ к цели','Снабжение обеспечено','Материалы в наличии','Средства пригодны для цели','Есть орбитальный доступ'][i])).join('');
    if(kind==='equipment')body+=note('ID записи должен совпадать с физическим ID машины в составе выбранного соединения.')+
      select('kind','Тип техники',[['heavy','Тяжёлая машина'],['armor','Бронетехника'],['artillery','Артиллерия'],['vehicle','Транспортная машина']])+
      input('power','Уже учтённая мощность этой единицы','number','','required min="0" step="any"')+input('transportLoad','Занимаемая вместимость','number','','required min="0.01" step="any"');
    if(kind==='evacuation')body+=note('Выберите только подтверждённые машины этой армии. Остаток вместимости сервер рассчитает по фактическому составу.')+
      rows(data().equipment).map(x=>check('abandon:'+x.id,x.id+' · '+title(x.unit)+' · объём '+x.transportLoad)).join('')+
      input('personnelLoad','Вместимость для спасаемого личного состава','number','','required min="0.01" step="any"')+
      input('healthLoss','Подтверждённая потеря H от оставления техники','number','','required min="0" step="any"');
    if(kind==='corridor')body+=select('planet','Планета',rows(state().planets).map(p=>[p.id,p.name]))+
      select('side','Сторона',[['republic','Республика'],['cis','КНС']])+input('sector','Реальный разведанный сектор','text','','required')+check('accessible','Путь действительно доступен');
    form('Подтвердить: '+({capability:'средства задачи',equipment:'тяжёлую технику',evacuation:'погрузочную ведомость',corridor:'коридор высадки'}[kind]),'configure',kind,body);
  }
  function evacuate(planId){
    const plan=rows(data().evacuationPlans).find(x=>x.id===planId&&!x.usedAt);if(!plan||!data().canCommand||!live())return;
    const carriers=rows(state().features?.assets).filter(a=>a.kind==='transport'&&a.side===plan.side&&!a.lost&&a.surviving!==false);
    form('Эвакуация с оставлением техники','evacuate',planId,note(title(plan.unit)+' · остаются: '+plan.abandon.join(', ')+'. Погрузочный объём людей и сохраняемого имущества: '+plan.remainingLoad+'. Максимальная прочность соединения не меняется.')+
      select('transport','Реальный транспорт',carriers.map(a=>[a.id,a.id+' · вместимость '+(a.capacity??'не задана')]))+
      input('route','Маршрут по порядку, ID планет через запятую','text',unit(plan.unit)?.planet+', ','required')+
      note('Блокада, фактическое время погрузки, доступность пути и место назначения проверяются сервером.'));
  }
  function suppression(){
    if(!data().canManage||!live())return;
    const episodes=[...rows(state().combat?.battles),...rows(state().operations),...rows(data().tasks)];
    form('Подтвердить состояние ПДО','suppression','',select('object','Реальная противодесантная батарея',objects().filter(o=>o.type==='antiLanding').map(o=>[o.id,(o.title||o.id)+' · '+planet(o.planet)]))+
      select('operation','Фактический эпизод',episodes.map(o=>[o.id,o.description||o.title||o.id]))+select('suppressed','Текущее состояние',[['true','Подавлена по фактическому результату'],['false','Работоспособность огня подтверждена']])+note('Это запись реального результата. Она не добавляет повреждения повторно и не открывает контроль планеты.'));
  }
  function view(){
    const d=data();if(!Object.keys(d).length)return '';
    const controls=d.canManage?btn('Средства задачи','configure','capability')+btn('Тяжёлая техника','configure','equipment')+btn('Ведомость эвакуации','configure','evacuation')+btn('Коридор высадки','configure','corridor')+btn('Состояние ПДО','suppression'):'';
    const tasks=rows(d.tasks).map(t=>'<article class="military-card"><h3>'+esc(t.kind==='strike'?'Удар десантного флота':'Инженерное уничтожение')+'</h3>'+note(title(t.unit)+' · '+t.object)+'<span class="tag">'+esc(statuses[t.status]||t.status)+'</span>'+note('Работа: '+(t.progressHours||0).toFixed(2)+' / '+t.workHours+' ч')+(t.pauseReason?'<p class="combat-warning">'+esc(t.pauseReason)+'</p>':'')+(t.report?note(t.report):'')+'</article>');
    const plans=rows(d.evacuationPlans).filter(p=>!p.usedAt).map(p=>'<article class="military-card"><h3>'+esc(title(p.unit))+'</h3>'+note('Оставляемая техника: '+p.abandon.join(', '))+note('Объём груза: '+p.remainingLoad)+(d.canCommand?btn('Выполнить допустимую эвакуацию','evacuate',p.id):'')+'</article>');
    const caps=rows(d.capabilities);const sides=[...new Set(caps.map(x=>x.side))];
    return '<section class="panel military-panel" id="military-actions" tabindex="-1"><div class="campaign-heading"><div><h2>Военные объекты и эвакуация</h2></div></div>'+note('Самостоятельные задачи используют реальные силы, оплаченную смету и подтверждённый результат. Оставление техники не снимает блокаду.')+'<div class="btn-row">'+controls+'</div>'+
      (d.canCommand&&live()?'<div class="btn-row">'+sides.map(side=>['scorch','strike'].filter(k=>caps.some(c=>c.side===side&&c.actions?.includes(k))).map(k=>'<button class="btn-lite" type="button" data-military="purchase" data-id="military_'+k+'" data-side="'+esc(side)+'">'+(k==='scorch'?'План уничтожения':'План орбитального удара')+' · '+(side==='cis'?'КНС':'Республика')+'</button>').join('')).join('')+'</div>':'')+
      '<div class="military-grid">'+tasks.join('')+plans.join('')+'</div>'+(!tasks.length&&!plans.length?note('Реальные задачи и погрузочные ведомости пока не подтверждены.'):'')+
      (rows(d.abandoned).length?'<details><summary>Оставленная техника · '+d.abandoned.length+'</summary>'+d.abandoned.map(x=>note(x.id+' · '+planet(x.planet)+' · дальнейшая судьба определяется результатом операции')).join('')+'</details>':'')+'</section>';
  }
  document.addEventListener('click',e=>{const b=e.target.closest?.('[data-military]');if(!b||!shell||!live())return;try{
    if(b.dataset.military==='configure')configure(b.dataset.id);
    if(b.dataset.military==='evacuate')evacuate(b.dataset.id);
    if(b.dataset.military==='suppression')suppression();
    if(b.dataset.military==='purchase')purchase(b.dataset.id,b.dataset.side||data().side);
  }catch(ex){shell.notify(ex.message);}});
  document.addEventListener('submit',async e=>{
    const f=e.target.closest?.('[data-military-form]');if(!f||!shell)return;e.preventDefault();if(!live())return;
    const error=f.querySelector('.errorbox'),button=f.querySelector('[type=submit]');error.textContent='';
    const key=shell.accessKey();
    try{
      if(f.dataset.access!==String(key)||Number(f.dataset.version)!==Number(shell.session().version))throw new Error('Состояние или доступ изменились. Откройте форму заново.');
      const fd=new FormData(f),d=Object.fromEntries(fd),kind=f.dataset.militaryForm,id=f.dataset.id;
      if(['purchase','evacuate'].includes(kind)&&!data().canCommand)throw new Error('Для этой задачи нужны действующие командирские права.');
      if(['order','configure','suppression'].includes(kind)&&!data().canManage)throw new Error('Фактические записи и результаты подтверждает администратор.');
      let action;
      if(kind==='purchase')action={type:'commerce_plan',side:d.side,items:[{sku:id,side:d.side,capability:d.capability}]};
      if(kind==='order'){action={type:'commerce_'+d.command,id,reason:d.reason};if(d.result)action.result=d.result;if(d.damage!==undefined&&d.damage!=='')action.damage=Number(d.damage);if(d.garrisonDamage!==undefined&&d.garrisonDamage!=='')action.garrisonDamage=Number(d.garrisonDamage);}
      if(kind==='suppression')action={type:'military_suppression',object:d.object,operation:d.operation,suppressed:d.suppressed==='true',reason:d.reason};
      if(kind==='evacuate'){const plan=rows(data().evacuationPlans).find(p=>p.id===id&&!p.usedAt);if(!plan)throw new Error('Ведомость больше не доступна.');action={type:'military_evacuation',unit:plan.unit,side:plan.side,plan:id,transport:d.transport,route:d.route.split(',').map(x=>x.trim()).filter(Boolean),reason:d.reason};}
      if(kind==='configure'){
        const u=unit(d.unit);let record={id:d.id,unit:d.unit};
        if(id==='capability')record={...record,side:u?.side,planet:u?.planet,object:d.object,actions:['scorch','strike'].filter(k=>fd.has(k)),workHours:Number(d.workHours),...Object.fromEntries(['accessible','supplied','materials','means','orbitAccess'].map(k=>[k,fd.has(k)]))};
        if(id==='equipment')record={...record,kind:d.kind,power:Number(d.power),transportLoad:Number(d.transportLoad)};
        if(id==='evacuation')record={...record,abandon:rows(data().equipment).filter(x=>fd.has('abandon:'+x.id)).map(x=>x.id),personnelLoad:Number(d.personnelLoad),healthLoss:Number(d.healthLoss)};
        if(id==='corridor')record={id:d.id,planet:d.planet,side:d.side,sector:d.sector,accessible:fd.has('accessible')};
        action={type:'military_configure',kind:id,record,reason:d.reason};
      }
      if(!action)throw new Error('Неизвестная форма.');
      for(const key of ['damage','garrisonDamage'])if(action[key]!==undefined&&!Number.isFinite(action[key]))throw new Error('Введите конечное число для потерь.');
      for(const key of ['workHours','power','transportLoad','personnelLoad','healthLoss'])if(action.record?.[key]!==undefined&&!Number.isFinite(action.record[key]))throw new Error('Введите конечное число: '+key+'.');
      button.disabled=true;await shell.submit(action);
    }catch(ex){if(key===shell.accessKey())error.textContent=ex.message;}finally{button.disabled=false;}
  });
  window.RimMilitary={connect(api){shell=api},view,purchase,order,clear(){}};
})();
