/* Strategic front and referee desk. All consequential changes use the versioned campaign API. */
(() => {
  'use strict';
  let shell;
  const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const names={rep_army4:'4-я секториальная армия',rep_battalion_a:'Батальон А · 4-я армия',rep_battalion_b:'Батальон Б · 4-я армия',rep_fleet5:'5-й флот',cis_army1:'Армия дроидов №1',cis_army2:'Армия дроидов №2',cis_fleet1:'Флот КНС №1',cis_fleet2:'Флот КНС №2'};
  const sides={republic:'Республика',cis:'КНС'}, statuses={threat:'Угроза',attack:'Атака',response:'Ответ назначен',resolved:'Разрешена'};
  const scopes={staff:'Только ведущему',republic:'Республике',cis:'КНС',public:'Всем участникам'};
  const kinds={capture:'Переход объекта к КНС',disable:'Остановка объекта',destroy:'Разрушение объекта',blockade:'Орбитальная блокада',defense:'Снижение обороны',garrison:'Потеря гарнизона',deployment:'Потеря развёрнутого усиления',force:'Потеря боеготовности соединения',batch:'Перехват партии в пути'};
  const outcomes={repelled:'Атака отражена',partial:'Частичный успех КНС',success:'Успех КНС',withdrawn:'Атакующие отозваны'};
  const state=()=>shell.session().state;
  const world=(s,id)=>s.planets.find(p=>p.id===id);
  const date=x=>window.RimCampaign.date(x);
  const btn=(label,action,id='')=>window.RIM_OFFLINE?'':'<button type="button" class="btn-lite" data-front-act="'+esc(action)+'" data-front-id="'+esc(id)+'">'+esc(label)+'</button>';
  const opt=(v,l)=>'<option value="'+esc(v)+'">'+esc(l)+'</option>';
  const input=(name,label,type='text',attributes='required')=>'<label class="field"><span>'+esc(label)+'</span><input name="'+name+'" type="'+type+'" '+attributes+'></label>';
  const area=(n,l)=>'<label class="field"><span>'+esc(l)+'</span><textarea name="'+n+'" required maxlength="800"></textarea></label>';
  const select=(n,l,rows)=>'<label class="field"><span>'+esc(l)+'</span><select name="'+n+'">'+rows+'</select></label>';
  const options=obj=>Object.entries(obj).map(([k,v])=>opt(k,v)).join('');
  const scopeSelect=(name='scope')=>select(name,'Кому доступны сведения',options(scopes));
  const form=(name,id,content,submit)=>'<form class="fields" data-front-form="'+name+'" data-id="'+esc(id)+'" data-ver="'+shell.session().version+'">'+content+'<div class="errorbox" id="form-error" role="alert"></div><div class="btn-row"><button class="btn primary">'+esc(submit)+'</button></div></form>';
  const empty=message=>'<p class="line-hint">'+esc(message)+'</p>';
  const box=(title,body)=>'<section class="panel front-box"><h2>'+esc(title)+'</h2>'+body+'</section>';
  const title=(a)=>(names[a.unit]||state().council?.units?.[a.unit]?.name||a.unit)+' · '+a.task;
  function threatCard(s,t,f) {
    const p=world(s,t.planet);
    let body='<header><b>'+esc(t.title)+'</b><span class="tag">'+esc(statuses[t.status])+'</span></header>';
    body+='<p>'+esc(p?.name||t.planet)+' · '+esc(p?.stages?.[t.stage]?.name||'Объект не раскрыт')+'</p><small>Срок реакции · '+esc(date(t.deadline))+'</small>';
    if(t.due)body+='<small>Срок реакции истёк</small>';
    body+='<p>'+esc(t.warnings)+'</p>';
    if(t.notice)body+='<p>'+esc(t.notice)+'</p>';
    if(t.response)body+='<small>Решение командования · '+esc(t.response.text)+'</small>';
    if(t.summary)body+='<p>'+esc(t.summary)+'</p>';
    if(f.staff&&t.initialDefense){
      const x=t.initialDefense;
      body+='<details><summary>Силы на момент регистрации</summary><p>Оборона '+esc(x.defense)+' · '+(x.supplied?'снабжается':'изолирована')+(x.blocked?' · блокада':'')+'</p>'+x.support.map(u=>'<small>'+esc(u.name)+' · '+esc(u.disabled?"Поддержка временно недоступна":typeof u.disabled==="boolean"?"Подкрепление на позиции":u.benefit)+'</small>').join('')+'</details>';
    }
    if(t.effects?.length)body+='<ul>'+t.effects.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>';
    body+='<div class="btn-row">';
    if(f.staff&&['threat','response'].includes(t.status)&&!t.begunAt)body+=btn('Отметить начало','begin',t.id);
    if(f.canRespond&&t.status!=='resolved'&&!t.due)body+=btn('Записать ответ','response',t.id);
    if(f.staff&&t.status!=='resolved')body+=btn('Разрешить атаку','resolve',t.id);
    if(f.staff)body+=btn('Опубликовать сводку','notice',t.id);
    return '<article class="front-row">'+body+'</div></article>';
  }
  function dossier(s,pid) {
    const f=s.frontline;if(!f)return '';
    const troops=f.worldSupport?.[pid]||[],local=(f.threats||[]).filter(t=>t.planet===pid);
    if(!troops.length&&!local.length)return '';
    return '<details class="front-support"><summary>Силы и угрозы</summary>'+
      troops.map(u=>'<p><b>'+esc(u.name)+'</b> · '+esc(u.domain==='ground'?'Поверхность':'Орбита')+'<br>'+esc(u.disabled?"Поддержка временно недоступна":typeof u.disabled==="boolean"?"Подкрепление на позиции":u.benefit||"")+'<br><small>'+esc(u.ends)+'</small></p>').join('')+
      local.map(t=>'<p><b>'+esc(t.title)+'</b> · '+esc(statuses[t.status])+'<br>'+esc(t.summary||t.notice||t.warnings)+'</p>').join('')+'</details>';
  }
  function balance(f,s) {
    const b=f.balance, current=b.current,rotation=b.rotation;
    const ratio=v=>v.ratio==null?'Недостаточно сопоставимых оценок':v.ratio.toLocaleString('ru-RU');
    const line=(name,v)=>'<tr><th>'+esc(name)+'</th><td>'+v.republic+'</td><td>'+v.cis+'</td><td>'+v.pending+'</td></tr>';
    let html='<p>Нанесённый боевой урон в условных единицах. Перемещения и номер вылета сами по себе урона не дают.</p><div class="front-table"><table><thead><tr><th>Период</th><th>Республика</th><th>КНС</th><th>Без оценки</th></tr></thead><tbody>';
    html+=line('Итог за 10 дней (включает последние 48 часов)',rotation)+line('Итог за последние 48 часов',current)+'</tbody></table></div>';
    html+='<details><summary>Разбивка последних 48 часов</summary><p class="line-hint">Эти интервалы уже учтены в итоге за 48 часов. Не прибавляйте их повторно.</p><div class="front-table"><table><thead><tr><th>Интервал</th><th>Республика</th><th>КНС</th><th>Без оценки</th></tr></thead><tbody>'+
      b.cycles.map((v,i)=>line(['48–36 ч назад','36–24 ч назад','24–12 ч назад','Последние 12 ч'][i],v)).join('')+'</tbody></table></div></details>';
    html+='<p>Отношение КНС к Республике за 48 часов · '+esc(ratio(current))+'. За 10 дней · '+esc(ratio(rotation))+'.</p>';
    if(b.calibration){const c=b.calibration;html+='<details><summary>Рабочая калибровка администратора</summary><p>КНС · '+esc(c.cis)+' за цикл; автономная Республика · '+esc(c.republic)+' за сутки; вылет · '+esc(c.sortie)+'.</p><p>За 48 часов: самостоятельные действия · '+esc(c.autonomous48?.republic)+':'+esc(c.autonomous48?.cis)+'; с плановым боевым вылетом · '+esc(c.withSortie48?.republic)+':'+esc(c.withSortie48?.cis)+'.</p><p class="line-hint">Это оценки для сравнения. Они не определяют исход боя.</p></details>';}
    if(b.indirect?.length)html+='<details><summary>Косвенные результаты</summary>'+b.indirect.map(x=>'<p>'+esc(date(x.at))+' · '+esc(x.description||x.note||x.text)+'</p>').join('')+'</details>';
    if(f.records.length)html+='<details><summary>Подтверждённые результаты</summary>'+f.records.slice().reverse().map(r=>'<div class="front-row"><b>'+esc(world(s,r.planet)?.name||r.planet||'Система не указана')+' · '+esc(r.source==='sortie'?'Вылет':'Стратегическая атака')+'</b><small>'+esc(date(r.at))+'</small><p>'+esc(r.description)+'</p>'+(r.impact?'<p>Республика '+r.impact.republic+' · КНС '+r.impact.cis+'<br>'+esc(r.impact.note)+'</p>':btn('Внести оценку','evaluate',r.id))+'</div>').join('')+'</details>';
    return box('Урон по периодам',html);
  }
  function view(s) {
    const f=s.frontline;if(!f)return empty('Сведения штаба ещё не загружены.');
    const active=(f.threats||[]).filter(t=>t.status!=='resolved'),closed=(f.threats||[]).filter(t=>t.status==='resolved');
    let html=box('Угрозы и атаки',active.map(t=>threatCard(s,t,f)).join('')||empty('Подтверждённых угроз, доступных вам, пока нет.'));
    if(f.staff){
      html+=box('Действия КНС для разбора',f.pendingAttacks.map(a=>'<div class="front-row"><b>'+esc(title(a))+'</b><small>'+esc(world(s,a.planet).name)+' · '+esc(date(a.at))+'</small>'+btn('Зарегистрировать угрозу','register',a.id)+'</div>').join('')||empty('Все подтверждённые наступления разобраны. Новое наступление оформляется в военном совете.'));
      html+=balance(f,s);
    }
    const deployed=(f.deployments||[]).filter(d=>d.count>0);
    if(f.staff||deployed.length){
      const controls=f.staff?btn('Развернуть из резерва','deploy'):'';
      const rows=deployed.map(d=>'<div class="front-row"><b>'+esc(world(s,d.planet)?.name||d.planet)+' · '+esc(s.assetNames?.[d.asset]||d.asset)+' × '+esc(d.count)+'</b>'+
        (d.side?'<small>'+esc(sides[d.side]||d.side)+(d.suppressedBy?' · Поддержка временно недоступна':'')+'</small>':'')+
        (f.staff?'<div class="btn-row">'+btn('Сдерживание противника','contain',d.id)+btn('Вернуть в резерв','release',d.id)+'</div>':'')+'</div>').join('');
      html+=box('Развёрнутые усиления',controls+(rows||empty('Развёрнутых усилений пока нет.')));
    }
    if(closed.length)html+=box('Разрешённые атаки',closed.map(t=>threatCard(s,t,f)).join(''));
    return '<div class="front-grid">'+html+'</div>';
  }
  function effectRow(s,t) {
    const deps=s.frontline.deployments.filter(d=>d.planet===t.planet&&d.count);
    const units=Object.values(s.council?.units||{}).filter(u=>u.available&&(u.planet===t.planet||u.objective===t.planet));
    const bs=(s.fieldwork?.batches||[]).filter(b=>b.status==='travel'&&(b.route||[]).includes(t.planet)&&b.sightings?.some(r=>r.status==='seen'&&r.planet===t.planet));
    return '<fieldset class="front-effect"><legend>Подтверждаемое изменение</legend>'+select('effectKind','Изменение',options(kinds))+
      '<div data-front-param="defense deployment">'+input('count','Количество','number','min="1" max="10000" value="1"')+'</div>'+
      '<div data-front-param="deployment">'+select('deployment','Усиление',deps.map(d=>opt(d.id,s.assetNames[d.asset]+' × '+d.count)).join(''))+'</div>'+
      '<div data-front-param="force">'+select('force','Соединение',units.map(u=>opt(u.id,names[u.id])).join(''))+'</div>'+
      '<div data-front-param="batch">'+select('batch','Партия в пути',bs.map(b=>opt(b.id,b.id+' · '+world(s,b.source).name)).join(''))+'</div>'+btn('Убрать изменение','remove-effect')+'</fieldset>';
  }
  function params(node){const k=node.querySelector('[name=effectKind]').value;for(const el of node.querySelectorAll('[data-front-param]'))el.hidden=!el.dataset.frontParam.split(' ').includes(k)}
  function open(action,id){
    const s=state(),f=s.frontline,t=f.threats.find(r=>r.id===id);
    const modal=(title,inner,save)=>shell.modal(title,form(action,id,inner,save),'Стратегический фронт');
    if(action==='register'){
      const src=f.pendingAttacks.find(r=>r.id===id),p=world(s,src.planet);
      const others=f.pendingAttacks.filter(r=>r.id!==src.id&&r.planet===src.planet&&r.slot===src.slot);
      modal('Угроза · '+p.name,'<p>'+esc(title(src))+'</p>'+others.map(r=>'<label class="check"><input type="checkbox" name="also" value="'+esc(r.id)+'">'+esc(title(r))+'</label>').join('')+
        input('title','Название', 'text','required maxlength="160"')+select('stage','Целевой объект',p.stages.map((o,i)=>opt(i,o.name)).join(''))+
        input('deadline','Срок реакции, МСК','datetime-local')+area('warnings','Возможные последствия')+input('plan','Общее плановое воздействие всей атаки, условные единицы','number','required min="0" max="100000" value="0"'),'Зарегистрировать');return;
    }
    if(action==='notice'){modal('Опубликовать сводку',select('scope','Кто получит сведения',options({republic:scopes.republic,cis:scopes.cis,public:scopes.public}))+area('notice','Раскрываемые сведения')+'<p class="line-hint">Вместе со сводкой станут видны название угрозы, объект, срок, возможные последствия и текущий статус.</p>','Опубликовать');return}
    if(action==='response'){modal('Ответ командования',area('response','Что решило командование')+'<p class="line-hint">Прибытие соединения и выдача резерва фиксируются отдельно.</p>','Записать решение');return}
    if(action==='release'||action==='begin'){modal(action==='begin'?'Отметить начало атаки':'Отозвать усиление',empty(action==='begin'?t.title:'Оставшиеся единицы вернутся в доступный резерв.'),'Подтвердить');return}
    if(action==='evaluate'){modal('Оценка подтверждённого результата',input('republic','Урон, нанесённый Республикой','number','min="0" max="100000" required')+input('cis','Урон, нанесённый КНС','number','min="0" max="100000" required')+area('note','Откуда известен нанесённый урон')+'<label class="field"><span>Косвенный результат: восстановление, предотвращённые потери, разведка (отдельно от урона)</span><textarea name="indirect" maxlength="1000"></textarea></label>','Зафиксировать');return}
    if(action==='contain'){
      const d=f.deployments.find(x=>x.id===id);
      const active=Object.values(s.council?.units||{}).filter(u=>{
        const zone=u.status==='ready'&&['attack','support'].includes(u.action)?u.objective||u.planet:u.planet;
        return u.side!==d.side&&u.available&&u.status!=='transit'&&zone===d.planet&&d.domain===(u.kind==='army'?'ground':'orbit');
      });
      const choices=(d.containment?opt('','Снять сдерживание'):'')+active.map(u=>opt(u.id,names[u.id])).join('');
      if(!choices){shell.modal('Сдерживание противника',empty('В зоне нет подходящего противостоящего соединения.'),'Стратегический фронт');return}
      modal('Сдерживание противника',select('unit','Соединение',choices)+select('extent','Подтверждённый вклад противника',options({partial:'Поддержка ограничена',full:'Вклад в данной зоне пресечён'}))+area('note','Какая поддержка остаётся и чем подтверждён исход'),'Зафиксировать');return;
    }
    if(action==='deploy'){
      modal('Прибытие усиления',select('planet','Система',s.planets.map(p=>opt(p.id,p.name)).join(''))+select('side','Сторона',options(sides))+'<p data-reserve-note class="line-hint" aria-live="polite"></p>'+select('asset','Готовый резерв','')+input('count','Количество','number','min="1" max="10000" required')+scopeSelect()+'<p><a class="btn-lite" href="#armies" data-start-jump="reserve-list">Открыть дополнительные резервы</a></p>','Развернуть');
      updateAssets(document.querySelector('form[data-front-form="deploy"]'));return;
    }
    if(action==='resolve'){
      const p=world(s,t.planet);
      const ops=s.operations.filter(o=>t.eligibleOperations.includes(o.id));
      modal('Исход атаки · '+p.stages[t.stage].name,dossier(s,t.planet)+select('outcome','Исход',options(outcomes))+
        select('operation','Как известен исход',opt('','Стратегический разбор после срока')+ops.map(o=>opt(o.id,'Подтверждённый вылет · '+o.title)).join(''))+
        '<p class="line-hint">Укажите, какие силы реально успели прибыть и какой рубеж удержан или потерян. Для сыгранного вылета берётся уже записанный результат.</p>'+
        area('summary','Что произошло и какие силы участвовали')+'<div data-front-effects></div>'+btn('Добавить фактическое последствие','add-effect',id),'Проверить последствия');return;
    }
  }
  function reserveChoices(s,side){
    const inv=s.inventory?.[side]||{};
    const allowed=['infantry','armor','heavy','droids','at-te','garrison','artillery','shield','air','orbital','transport'];
    return allowed.filter(k=>Number(inv[k]?.ready)>0).map(k=>[k,Number(inv[k].ready),s.assetNames?.[k]||k]);
  }
  function updateAssets(f,rebuild=true,useDefault=false){
    const {side,asset,count}=f.elements,choices=reserveChoices(state(),side.value);
    const submit=f.querySelector('button.primary'),status=f.querySelector('[data-reserve-note]');
    if(rebuild){
      asset.innerHTML=opt('',choices.length?'Выберите вид резерва':'Готовых сил нет')+choices.map(([k,n,title])=>opt(k,title+' · в резерве '+n)).join('');
      count.value='';asset.required=true;asset.disabled=!choices.length;
    }
    const selected=choices.find(([k])=>k===asset.value);
    count.disabled=!selected;
    count.max=selected?.[1]||1;
    if(!selected)count.value='';else if(useDefault)count.value='1';
    const amount=Number(count.value);
    submit.disabled=!selected||!Number.isInteger(amount)||amount<1||amount>selected[1];
    if(!choices.length)status.textContent='У '+(side.value==='cis'?'КНС':'Республики')+' нет готовых сил. Ведущий может учесть подтверждённое поступление во вкладке «Резерв».';
    else status.textContent=selected?'Выбрано: '+selected[2]+'. Доступно: '+selected[1]+'. Сервер проверит маршрут до системы.':'Выберите вид резерва, затем укажите количество.';
  }
  document.addEventListener('change',e=>{
    const f=e.target.closest('form[data-front-form]');if(!f)return;
    if(e.target.name==='effectKind')params(e.target.closest('fieldset'));
    if(f.dataset.frontForm==='deploy'&&['side','asset','count'].includes(e.target.name))updateAssets(f,e.target.name==='side',e.target.name==='asset');
    if(e.target.name==='operation'){
      const selected=!!e.target.value;f.querySelector('[data-front-effects]').replaceChildren();f.querySelector('[data-front-act=add-effect]').hidden=selected;
    }
  });
  document.addEventListener('input',e=>{const f=e.target.closest('form[data-front-form=deploy]');if(f&&e.target.name==='count')updateAssets(f,false);});
  document.addEventListener('click',e=>{
    const el=e.target.closest('[data-front-act]');if(!el)return;
    if(window.RIM_OFFLINE)return;
    const act=el.dataset.frontAct,id=el.dataset.frontId;
    if(act==='remove-effect'){el.closest('fieldset').remove();return}
    if(act==='add-effect'){const d=el.form.querySelector('[data-front-effects]'),s=state();d.insertAdjacentHTML('beforeend',effectRow(s,s.frontline.threats.find(t=>t.id===id)));params(d.lastElementChild);return}
    open(act,id);
  });
  function read(f){
    const kind=f.dataset.frontForm,id=f.dataset.id,d=new FormData(f);
    const a={type:'front_'+kind,...Object.fromEntries(d)};if(id)a.id=id;
    if(kind==='register'){a.actions=[id,...d.getAll('also')];a.stage=Number(a.stage);a.plan=Number(a.plan);a.deadline=new Date(a.deadline+':00+03:00').toISOString()}
    if(kind==='deploy'){
      const source=reserveChoices(state(),a.side).find(([k])=>k===a.asset);
      a.count=Number(a.count);
      if(!source||!Number.isInteger(a.count)||a.count<1||a.count>source[1])throw Error('Выберите готовый резерв и допустимое количество.');
      a.task='Поддержка на месте';
    }
    if(kind==='evaluate'){a.republic=Number(a.republic);a.cis=Number(a.cis)}
    if(kind==='resolve'){
      a.effects=[...f.querySelectorAll('.front-effect')].map(el=>{
        const val=n=>el.querySelector('[name="'+n+'"]').value,k=val('effectKind'),ef={kind:k};
        if(['deployment','force','batch'].includes(k))ef.target=val(k);
        if(['defense','deployment'].includes(k))ef.count=Number(val('count'));
        return ef;
      });
      if(!a.operation)delete a.operation;
    }
    return a;
  }
  let pending=null;
  document.addEventListener('submit',async e=>{
    const f=e.target.closest('form[data-front-form]');if(!f)return;
    e.preventDefault();if(window.RIM_OFFLINE)return;const token=shell.accessKey?.();if(!token)return;const err=f.querySelector('#form-error'),v=Number(f.dataset.ver);
    if(v!==shell.session().version){err.textContent='Состояние изменилось. Откройте форму повторно.';return}
    const b=f.querySelector('button[type=submit],button.primary');b.disabled=true;
    try{
      const a=f.dataset.frontForm==='confirm'?pending:read(f);
      if(f.dataset.frontForm==='resolve'){
        const u=new URL('/api/preview',location.origin);u.searchParams.set('campaign',shell.session().campaign);
        const resp=await fetch(u,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':shell.session().csrf},body:JSON.stringify({action:a,version:v})});
        const data=await resp.json();if(token!==shell.accessKey?.())return;if(!resp.ok)throw Error(data.error||'Расчёт не выполнен.');
        if(shell.session().version!==v)throw Error('Состояние изменилось. Откройте форму повторно.');
        const t=data.state.frontline.threats.find(t=>t.id===a.id);pending=a;
        const lines=t.effects?.length?t.effects.map(x=>'<li>'+esc(x)+'</li>').join(''):'<li>Пересчёт уже внесённых потерь не требуется.</li>';
        shell.modal('Подтвердить исход',form('confirm',a.id,'<p>'+esc(outcomes[t.result])+'</p><p>'+esc(t.summary)+'</p><ul>'+lines+'</ul>','Подтвердить итог'),'Стратегический фронт');
      } else if(await shell.submit(a,'Запись фронта сохранена.'))pending=null;
    }catch(ex){if(token===shell.accessKey?.())err.textContent=ex.message||'Не удалось сохранить изменение.'}finally{b.disabled=false}
  });
  window.RimFrontline={view,planet:dossier,hasReadyReserve:s=>Object.keys(s.inventory||{}).some(side=>reserveChoices(s,side).length>0),connect:api=>{shell=api}};
})();
