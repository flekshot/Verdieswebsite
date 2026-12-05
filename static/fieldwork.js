/* Object reports and audience-filtered map history. All mutations use the shared API. */
(() => {
  'use strict';
  let shell;
  const session=()=>shell.session(), state=()=>session().state;
  const esc=x=>String(x??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
  const staff=()=>state().access?Boolean(state().access.admin):['owner','admin'].includes(session().role);
  const permitted=side=>staff()||(state().access?state().access.member&&state().access.side===side:Boolean(session().discord?.rights?.[side]));
  const planets=()=>state().planets||[];
  const assignedOps=pid=>{const ids=new Set((state().commerce?.assignments||[]).filter(a=>Date.parse(a.startsAt)<=Date.now()&&Date.now()<Date.parse(a.endsAt)).flatMap(a=>a.operations||[]));return (state().operations||[]).filter(o=>ids.has(o.id)&&o.planet===pid)};
  const statuses={issued:'Выпущена',loaded:'Погружена',travel:'В пути',arrived:'Доставлена',lost:'Перехвачена',returning:'Возвращается'};
  const recipients={garrison:'Местный гарнизон',cis_army1:'Армия дроидов №1',cis_army2:'Армия дроидов №2'};
  const button=(label,kind,id='',pid='')=>window.RIM_OFFLINE&&!['history','history-event','current'].includes(kind)?'':'<button type="button" class="btn-lite" data-field-action="'+esc(kind)+'" data-id="'+esc(id)+'" data-planet="'+esc(pid)+'">'+esc(label)+'</button>';
  const pick=(name,label,items)=>'<label class="field"><span>'+esc(label)+'</span><select name="'+esc(name)+'">'+items.map(([k,s])=>'<option value="'+esc(k)+'">'+esc(s)+'</option>').join('')+'</select></label>';
  const input=(name,label,type='text',attrs='required')=>'<label class="field"><span>'+esc(label)+'</span><input name="'+esc(name)+'" type="'+type+'" '+attrs+'></label>';
  const fmt=t=>new Intl.DateTimeFormat('ru-RU',{dateStyle:'short',timeStyle:'short',timeZone:'Europe/Moscow'}).format(new Date(t))+' МСК';
  const when=s=>s?new Date(s+':00+03:00').toISOString():null;
  const heading=(t,body)=>'<section class="world-brief"><h4>'+esc(t)+'</h4>'+body+'</section>';
  const note=t=>'<p class="line-hint">'+esc(t)+'</p>';
  const controls=(...xs)=>'<div class="btn-row">'+xs.join('')+'</div>';
  const seal=(txt='Записать')=>'<div class="errorbox" id="form-error" role="alert"></div><button class="btn primary" type="submit">'+esc(txt)+'</button>';
  function planet(s,pid){
    const p=s.planets.find(x=>x.id===pid), d=s.fieldwork;
    if(!p||!d)return '';
    let out='';
    const opTitle=id=>s.operations.find(x=>x.id===id)?.title||'Вылет';
    const canPromise=staff()||assignedOps(pid).length>0;
    const promises=d.promises.filter(x=>x.planet===pid);
    if(promises.length||canPromise){
      const records=promises.map(x=>{
        const done=new Set(x.results.flatMap(r=>r.people||[])),left=x.evacuees.filter(n=>!done.has(n));
        return '<article class="field-record"><b>'+esc(p.stages[x.stage].name)+' · '+(x.closed?'Выполнено':'Открыто')+'</b><p>Жители: '+esc(x.local)+'</p><p>Обязательство: '+esc(x.pledge)+'</p>'+note('Срок · '+fmt(x.due))+(left.length?note('Ожидают · '+left.join(', ')):'')+x.results.map(r=>note((r.operation?opTitle(r.operation)+' · ':'')+r.report+(r.people?' · вывезены: '+r.people.join(', '):''))).join('')+(!x.closed&&staff()?button('Зафиксировать исполнение','fulfil',x.id,pid):'')+'</article>';
      }).join('');
      out+=heading('Договорённости с жителями', records+(canPromise?button('Записать договорённость','promise','',pid):''));
    }
    const power=d.power.filter(x=>x.planet===pid);
    if(power.length||staff()){
      out+=heading('Аварийное питание',power.map(x=>'<article class="field-record"><b>'+esc(p.stages[x.stage].name)+'</b><p>'+esc(x.closed?(x.ending==='Полное питание восстановлено'?x.ending+' · '+x.options.join(' и '):x.ending):x.chosen==null?'Дежурная смена выбирает потребителя':'Под напряжением · '+x.options[x.chosen])+'</p>'+(!x.closed&&permitted(x.side)&&(staff()||assignedOps(pid).length)?'<label class="field"><span>Куда подать питание</span><select data-field-power-select data-stage="'+esc(x.stage)+'" data-planet="'+esc(pid)+'">'+(x.chosen==null?'<option value="" selected disabled>Выберите объект</option>':'')+x.options.map((op,i)=>'<option value="'+i+'"'+(x.chosen===i?' selected':'')+'>'+esc(op)+'</option>').join('')+'</select></label>':'')+'</article>').join('')+(staff()?button('Назначить два потребителя','power','',pid):''));
    }
    const reports=(d.reports||[]).filter(r=>r.planet===pid);
    if(reports.length)out+=heading('Обнаруженные транспорты',reports.map(r=>note(fmt(r.at)+' · '+r.text)).join(''));
    if(pid==='hypori'&&permitted('cis')){
      if(d.productionReview)out+=note(d.productionReview);
      out+=heading('Партии B1/B2',d.batches.map(b=>{
        const next={issued:['loaded','Подтвердить погрузку'],loaded:['travel','Подтвердить отправку'],travel:['arrived','Подтвердить прибытие']}[b.status];
        return '<article class="field-record"><b>Ход '+esc(b.turn)+' · '+esc(statuses[b.status])+'</b><p>'+esc(recipients[b.recipient]||'Получатель не назначен')+
          (b.destination?' · '+esc(s.planets.find(x=>x.id===b.destination)?.name||''):'')+'</p>'+(b.arrivalAt?note('Расчётное прибытие · '+fmt(b.arrivalAt)):'')+(b.returnAt?note('Расчётный возврат · '+fmt(b.returnAt)):'')+(b.waitingReason?note(b.waitingReason):'')+
          controls(b.status==='issued'&&(staff()||state().access?.cisCommander)?button('Назначить получателя','allocate',b.id,pid):'',staff()&&next&&b.recipient?button(next[1],next[0],b.id,pid):'',staff()&&['loaded','travel','returning'].includes(b.status)?button(b.status==='returning'?'Подтвердить разгрузку после возврата':'Вернуть партию','return',b.id,pid):'',staff()&&b.carrier&&b.status==='travel'?button('Опубликовать обнаружение','reveal',b.id,pid):'',staff()&&b.status==='travel'&&b.sightings?.length?button('Подтвердить перехват вылетом','intercept',b.id,pid):'')+'</article>';
      }).join('')||note('У завода пока нет выпущенных партий.'));
    }
    return out;
  }
  const key=()=>['outer-rim:last-sortie',session().campaign||'sector',session().username||'guest'].join(':');
  function getMark(){try{return localStorage.getItem(key())||''}catch{return ''}}
  function history(){
    const ops=state().operations.filter(o=>o.status==='done'&&o.finished);
    let saved=getMark(), chosen=ops.find(o=>o.id===saved);
    const form=pick('historySortie','Показывать изменения после вылета',[['','Вся доступная история'],...ops.slice().reverse().map(o=>[o.id,o.title+' · '+fmt(o.finished)])]);
    const items=state().fieldwork.chronicle.filter(e=>!chosen||Date.parse(e.at)>Date.parse(chosen.finished));
    const name=pid=>state().planets.find(p=>p.id===pid)?.name;
    const list=window.RimAudit.groupRouteEvents(items).map(group=>{
      const e=group[0],places=[...new Set(group.map(x=>name(x.planet)).filter(Boolean))].join(" — ");
      return '<li class="field-record"><small>'+esc(fmt(e.at))+(places?' · '+esc(places):'')+'</small><p>'+esc(e.text)+'</p>'+
        group.map(row=>button(group.length>1?'Обстановка: '+(name(row.planet)||'система'):'Обстановка на тот момент','history-event',row.id)).join(' ')+'</li>';
    }).join('');
    shell.modal('Что изменилось с моего вылета?',form+note(ops.length?'Выбери свой последний сыгранный вылет. Выбор сохраняется в этом браузере.':'Первый результат вылета ещё не подтверждён.')+(list?'<ol class="field-history">'+list+'</ol>':note('С выбранного момента новых доступных сводок нет.')),'История карты');
    const select=document.querySelector('select[name="historySortie"]');
    select.value=chosen?.id||'';
    select.addEventListener('change',()=>{try{localStorage.setItem(key(),select.value)}catch{}history()});
  }
  function eventView(id){
    const e=state().fieldwork.chronicle.find(x=>x.id===id);if(!e)return;
    const snap=e.snapshot;
    const ageHours=snap?.ageHours??(snap?.observedAt?Math.max(0,(Date.now()-Date.parse(snap.observedAt))/3600000):null);
    const stale=snap?.stale??(snap?.expiresAt?Date.now()>=Date.parse(snap.expiresAt):ageHours!=null&&ageHours>=72);
    const shields=snap?.defense==null?'':heading('Оборона на момент наблюдения',window.RimStrategy.defense({defense:snap.defense,defenseTotal:snap.defenseTotal,defenseKnowledge:{observedTurn:snap.observedTurn,observedAt:snap.observedAt,expiresAt:snap.expiresAt,ageHours,extra:Math.max(0,(snap.defenseTotal??snap.defense)-snap.defense)}})+(stale?note('Этот исторический снимок устарел. Текущая оборона из него неизвестна.'):''));
    const body=note('Получено · '+fmt(e.at))+'<p>'+esc(e.text)+'</p>'+(snap?'<p><b>'+esc(snap.control)+'</b></p>'+shields+note([snap.blocked?'Орбитальная блокада':'',snap.supplied===true?'Снабжение есть':snap.supplied===false?'Снабжение нарушено':''].filter(Boolean).join(' · '))+(snap.forces?.length?note('Известные соединения · '+snap.forces.join(', ')):'')+'<ul>'+(snap.objects||[]).map(o=>'<li>'+esc(o.name)+' · '+esc(o.control)+' · '+esc(o.condition)+'</li>').join('')+'</ul>':note('Это ранняя запись. Подробная обстановка на тот момент не сохранена.'))+
      controls(button('Вернуться к хронологии','history'),button('Текущая карточка планеты','current','',e.planet));
    shell.modal(snap?.name||state().planets.find(x=>x.id===e.planet)?.name,body,'Обстановка на момент получения сведений');
  }
  function editor(kind,id,pid){
    const s=state(),p=planets().find(w=>w.id===pid);if(!p)return;
    let title='',body='',type='';
    const stages=objects=>pick('stage','Стратегический объект',p.stages.map((o,i)=>[i,o]).filter(([,o])=>objects(o)).map(([i,o])=>[i,o.name]));
    if(kind==='reveal'||kind==='intercept'){
      const b=s.fieldwork.batches.find(x=>x.id===id);if(!b)return;
      const worlds=kind==='reveal'?b.route:[...new Set(b.sightings.filter(n=>n.status==='seen').map(n=>n.planet))];
      title=kind==='reveal'?'Обнаружение конвоя разведкой Республики':'Игровой результат перехвата';
      type=kind==='reveal'?'field_reveal':'field_intercept';
      body=pick('convoyPlanet','Система на маршруте',worlds.map(x=>[x,s.planets.find(p=>p.id===x)?.name||x]))+
        (kind==='reveal'?input('source','Источник сведений'):pick('operation','Сыгранный боевой вылет',s.operations.filter(o=>o.status==='done'&&o.achieved&&worlds.includes(o.planet)&&['space','sabotage','assault','defense'].includes(o.kind)).map(o=>[o.id,o.title]))+input('report','Подтверждённый итог'));
    }
    if(kind==='promise'){title='Договорённость с местными';type='field_promise';body=(staff()?'':pick('operation','Назначенная операция',assignedOps(pid).map(o=>[o.id,o.title])))+stages(()=>true)+input('local','Что предоставляют жители')+input('pledge','Что обязуется сделать сторона')+input('due','Срок, МСК','datetime-local')+'<label class="field"><span>Для эвакуации — один человек или группа на место, по одному на строку</span><textarea name="people"></textarea></label>'}
    if(kind==='fulfil'){
      const x=s.fieldwork.promises.find(x=>x.id===id);if(!x)return;title='Фактический результат';type='field_fulfil';
      body=input('report','Что выполнено')+(x.evacuees.length?pick('operation','Сыгранный вылет на этой планете',s.operations.filter(o=>o.status==='done'&&o.evacTransport&&o.planet===pid).map(o=>[o.id,o.title+' · '+o.evacTransport.carrier+' · мест: '+o.evacTransport.capacity]))+
        note('В протоколе завершения вылета ведущий подтверждает прибывший транспорт и количество мест.')+
        x.evacuees.filter(n=>!x.results.some(r=>r.people?.includes(n))).map(n=>'<label class="check"><input type="checkbox" name="carried" value="'+esc(n)+'">'+esc(n)+'</label>').join(''):'');
    }
    if(kind==='power'){
      title='Настроить аварийное питание';type='field_power_open';
      const choices=s.fieldwork.powerOptions?.[pid]||{};
      const available=Object.keys(choices).filter(i=>Object.keys(choices[i]).length&&!s.fieldwork.power.some(x=>x.planet===pid&&x.stage===Number(i)&&!x.closed));
      if(!available.length){shell.modal(title,note('Нет повреждённого объекта с двумя доступными точками питания.'),p.name);return;}
      body=pick('stage','Повреждённый объект',available.map(i=>[i,p.stages[i].name]))+pick('side','Дежурная смена',[])+pick('one','Первый объект',[])+pick('two','Второй объект',[]);
    }
    if(kind==='allocate'){title='Распределить груз';type='field_allocate';body=pick('recipient','Куда направить груз',Object.entries(recipients))}
    if(kind==='return'){const b=s.fieldwork.batches.find(x=>x.id===id);if(!b)return;title='Возврат на завод';type='field_return';body=(b.status==='travel'?pick('returnFrom','Фактический текущий узел конвоя',(b.route||[]).map(x=>[x,s.planets.find(p=>p.id===x)?.name||x])):b.returnAt?note('Подтверждение разгрузки после '+fmt(b.returnAt)):'')+note('Партия будет направлена обратно на завод.')}
    if(!type)return;
    shell.modal(title,'<form class="fields" data-field-form="'+esc(type)+'" data-id="'+esc(id)+'" data-planet="'+esc(pid)+'" data-version="'+esc(session().version)+'">'+body+seal(type==='field_power_open'?'Включить':'Записать')+'</form>',p.name);
    if(type==='field_power_open')powerForm(document.querySelector('[data-field-form="field_power_open"]'),true);
  }
  function powerForm(form, updateSide){
    const stage=form.elements.stage.value, sides=state().fieldwork.powerOptions?.[form.dataset.planet]?.[stage]||{};
    const side=form.elements.side;
    if(updateSide)side.innerHTML=Object.keys(sides).map(k=>'<option value="'+esc(k)+'">'+(k==='cis'?'КНС':'Республика')+'</option>').join('');
    const values=sides[side.value]||[];
    ['one','two'].forEach((key,i)=>{
      const select=form.elements[key],old=updateSide?'':select.value;
      select.innerHTML=values.map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');
      if(values.includes(old))select.value=old;
      else select.selectedIndex=i;
    });
  }
  document.addEventListener('change',async e=>{
    const target=e.target;
    if(target.matches?.('[data-field-power-select]')&&target.value!==''){
      if(window.RIM_OFFLINE)return;
      const {planet:pid,stage}=target.dataset;
      target.disabled=true;
      try{const ok=await shell.submit({type:'field_power_select',planet:pid,stage:Number(stage),chosen:Number(target.value),...(!staff()?{operation:assignedOps(pid)[0]?.id}:{})},'Питание переключено.');if(!ok)target.value=String(state().fieldwork.power.find(x=>x.planet===pid&&x.stage===Number(stage))?.chosen??'');}
      finally{target.disabled=false;}
      return;
    }
    const form=target.closest?.('[data-field-form="field_power_open"]');
    if(form&&['stage','side'].includes(target.name))powerForm(form,target.name==='stage');
  });
  document.addEventListener('click',async e=>{
    const b=e.target.closest?.('[data-field-action]');if(!b)return;
    const {fieldAction:k,id,planet:pid}=b.dataset;
    if(k==='history')return history();
    if(k==='history-event')return eventView(id);
    if(k==='current'){shell.dismiss();shell.dossier(pid);return}
    if(window.RIM_OFFLINE)return;
    if(['loaded','travel','arrived'].includes(k))return shell.submit({type:'field_ship',id,next:k},'Этап доставки записан.');
    if(k==='power-switch'){
      const [stage,chosen]=id.split('/').map(Number);
      return shell.submit({type:'field_power_select',planet:pid,stage,chosen,...(!staff()?{operation:assignedOps(pid)[0]?.id}:{})},'Питание переключено.');
    }
    editor(k,id,pid);
  });
  document.addEventListener('submit',async e=>{
    const f=e.target;if(!f.matches('form[data-field-form]'))return;e.preventDefault();if(window.RIM_OFFLINE)return;
    if(String(session().version)!==f.dataset.version){f.querySelector('.errorbox').textContent='Данные обновились. Откройте форму ещё раз.';return}
    const d=new FormData(f),a={type:f.dataset.fieldForm,planet:f.dataset.planet,id:f.dataset.id};
    for(const n of ['local','pledge','report','recipient','operation','carrier','side','reason','source','returnFrom'])if(d.has(n))a[n]=d.get(n);
    for(const n of ['stage','capacity'])if(d.has(n))a[n]=Number(d.get(n));
    if(d.has('convoyPlanet'))a.planet=d.get('convoyPlanet');
    if(d.has('due'))a.due=when(d.get('due'));
    if(d.has('people'))a.evacuees=d.get('people').split('\n').map(s=>s.trim()).filter(Boolean);
    if(d.has('operation'))a.people=d.getAll('carried');
    if(d.has('one'))a.options=[d.get('one'),d.get('two')];
    if(a.type==='field_return')a.reason='Ведущий подтвердил возврат';
    await shell.submit(a);
  });
  window.RimFieldwork={connect(api){shell=api},planet,historyButton:()=>button('Что изменилось с моего вылета?','history')};
})();
