/* Administrator access requires a server-verified Discord owner session. */
(() => {
  'use strict';
  let shell,archive=null,loadingKey=null,downloadURL=null;
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const note=text=>'<p class="line-hint">'+esc(text)+'</p>';
  const panel=(title,body)=>'<section class="panel admin-panel"><h2>'+esc(title)+'</h2>'+body+'</section>';
  const session=()=>shell?.session?.();
  const fullPreview=()=>Boolean(window.RIM_OFFLINE&&window.RIM_PREVIEW_ADMIN);
  const owner=()=>(!window.RIM_OFFLINE||fullPreview())&&session()?.role==='owner'&&shell.accessKey?.()!=null;
  const gameAdmin=(me=session())=>!window.RIM_OFFLINE&&me?.role==="gm"&&(me.discord?.connected===true||window.RIM_DEMO&&me.discord?.demo);
  const key=()=>[fullPreview(),shell.accessKey?.(),session()?.campaign||'sector',session()?.username,session()?.version].join('|');
  const labels={game:'Полное состояние кампании',office:'Администрирование и аудит',members:'Участники и права',campaign:'Сведения о кампании',version:'Версия записи',planets:'Все миры и объекты',operations:'Все операции, черновики и закрытые заметки',council:'Военный совет, голоса, позиции и разведка',frontline:'Угрозы, силы и внутренние оценки',strategy:'Стратегические группы, покупки и соглашения',defenseIntel:'Все наблюдения обороны и публикации',majorOrders:'Все главные приказы и история',fieldwork:'Обстановка, обязательства и партии снабжения',ledger:'Полная история ресурсов',history:'Полная хронология',tasks:'Все поручения и история изменений',audit:'Журнал административных действий',inventory:'Резервы обеих сторон',treasury:'Казна обеих сторон',summaries:'Сводки ходов',intelligence:'Все разведданные'};
  function record(label,value){
    const text=JSON.stringify(value,null,2),count=Array.isArray(value)?value.length:value&&typeof value==='object'?Object.keys(value).length:null;
    return '<details class="admin-record" data-admin-record><summary>'+esc(label)+(count==null?'':' <span class="tag">'+count+'</span>')+'</summary><pre tabindex="0"><code>'+esc(text)+'</code></pre></details>';
  }
  function archiveBody(data){
    const sections=[];
    for(const [name,value] of Object.entries(data)){
      if(['game','office'].includes(name)&&value&&typeof value==='object'&&!Array.isArray(value)){
        sections.push('<section class="admin-data-group"><h3>'+esc(labels[name])+'</h3>'+Object.entries(value).map(([field,entry])=>record(labels[field]||field,entry)).join('')+'</section>');
      }else sections.push(record(labels[name]||name,value));
    }
    return '<label class="field"><span>Найти запись в полном архиве</span><input type="search" data-admin-search placeholder="Планета, имя, ID или текст записи" autocomplete="off"></label><p class="line-hint" data-admin-search-status aria-live="polite">Доступны все разделы архива.</p><div class="admin-records">'+sections.join('')+'</div>';
  }
  function gameRoleForms(s){
    const members=(s.members||[]).filter(m=>m.name?.startsWith('discord:'));
    const intro=note('Аккаунт действует за одну сторону: RC или RT Республики, KT или KC КНС. Командирский допуск Республики подтверждает Discord; право KC назначается здесь отдельно. Игровая роль не предоставляет административный доступ.');
    if(fullPreview())return panel('Игровая сторона и командование',intro+note('Назначение прав доступно в серверной версии.'));
    if(!members.length)return panel('Игровая сторона и командование',intro+note('Участник должен сначала войти через Discord.'));
    const memberSelect='<label class="field"><span>Discord-участник</span><select name="name">'+members.map(m=>'<option value="'+esc(m.name)+'">'+esc(m.name)+' · '+esc(m.side==='republic'?'Республика':m.side==='cis'?'КНС':'Сторона по членству')+(m.cisCommander?' · CIS_COMMANDER':'')+'</option>').join('')+'</select></label>';
    const reason='<label class="field"><span>Основание назначения или отзыва</span><input name="reason" required maxlength="500"></label><div class="errorbox" role="alert"></div>';
    return panel('Игровая сторона и командование',intro+'<form class="fields" data-admin-form="side">'+memberSelect+'<label class="field"><span>Активная сторона</span><select name="side"><option value="republic">Республика</option><option value="cis">КНС</option></select></label>'+reason+'<button class="btn primary" type="submit">Назначить сторону</button></form><form class="fields" data-admin-form="commander">'+memberSelect+'<label class="field"><span>Серверное право CIS_COMMANDER</span><select name="enabled"><option value="true">Назначить KC при действующем членстве КНС</option><option value="false">Отозвать право; оставить KT</option></select></label>'+reason+'<button class="btn primary" type="submit">Сохранить право КНС</button></form>');
  }
  function view(s,me){
    if(window.RIM_OFFLINE&&!fullPreview())return panel('Вход администратора',note('Админка доступна в серверной версии сайта. Этот предпросмотр показывает демонстрационные данные и не выполняет вход по коду.'));
    if(gameAdmin(me))return panel('Ведущий кампании', note('Следите за положением обеих сторон, публикуйте брифинги и подтверждайте результаты операций.')+'<div class="admin-links"><a class="btn-lite" href="#hq">Карта сектора</a><a class="btn-lite" href="#council">Военный совет</a><a class="btn-lite" href="#ops">Операции</a><a class="btn-lite" href="#resources">Снабжение</a><a class="btn-lite" href="#commerce">Магазины</a><a class="btn-lite" href="#journal">Журнал кампании</a></div>');
    if(me?.role!=='owner')return panel('Вход через Discord', me?.username?note('Этому Discord-аккаунту не назначены права администратора.'):window.OuterDiscord.login(me));
    const id=me.campaign||'sector',download=fullPreview()?(downloadURL||'#admin'):'/api/admin/state?campaign='+encodeURIComponent(id);
    const links=[['hq','Карта всех миров'],['council','Совет и соединения'],['front','Угрозы и результаты'],['ops','Все операции'],['armies','Армии и резервы'],['economy','Экономика обеих сторон'],['commerce','Магазины и закупки'],['resources','Рейсы и разгрузки','supply-voyages'],['journal','История кампании']];
    let html=panel('Полный обзор кампании','<span class="badge v-purple">'+(fullPreview()?'Полный предпросмотр · все данные':'Администратор · полный доступ')+'</span><p class="bodycopy">Доступны сведения Республики, КНС и независимых миров, включая закрытые записи. '+(fullPreview()?'Код и разведка для просмотра не требуются. Изменения отключены.':'Все разделы штаба открыты с правами владельца.')+'</p><div class="admin-links">'+links.map(([href,title,jump])=>'<a class="btn-lite" href="#'+href+'"'+(jump?' data-start-jump="'+jump+'"':'')+'>'+esc(title)+'</a>').join('')+(fullPreview()?'<button type="button" class="btn-lite" data-act="cis">Решения штаба КНС</button>':'')+'</div><div class="admin-totals"><span>Миров <b>'+esc(s.planets.length)+'</b></span><span>Операций <b>'+esc(s.operations.length)+'</b></span><span>Казна Республики <b>'+esc(s.treasury.republic)+' ОР</b></span><span>Казна КНС <b>'+esc(s.treasury.cis)+' ОР</b></span></div>');
    html+=gameRoleForms(s);
    html+=panel('Вся информация кампании',note('Полный архив включает голоса, историю публикаций, закрытые позиции, записи ведущих, поручения и административный аудит.')+'<div class="btn-row"><a class="btn accent admin-download" href="'+esc(download)+'" download="orbital-campaign-'+esc(id)+'.json">Скачать всю кампанию (JSON)</a><button type="button" class="btn-lite" data-admin="refresh">Обновить архив</button></div><div id="admin-archive" aria-live="polite">'+(archive?.key===key()?archiveBody(archive.data):note('Загрузка полного архива…'))+'</div>');
    return '<div class="admin-screen">'+html+'</div>';
  }
  async function loadArchive(force=false){
    const host=document.querySelector('#admin-archive');if(!host||!owner())return;
    const currentKey=key();if(loadingKey===currentKey||!force&&archive?.key===currentKey)return;
    loadingKey=currentKey;host.innerHTML=note('Загрузка полного архива…');
    try{
      const data=await shell.fetch('/api/admin/state');
      if(!owner()||currentKey!==key())return;
      archive={key:currentKey,data};const currentHost=document.querySelector('#admin-archive');if(currentHost)currentHost.innerHTML=archiveBody(data);
      if(fullPreview()){
        if(downloadURL)URL.revokeObjectURL(downloadURL);
        downloadURL=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
        document.querySelector('.admin-download')?.setAttribute('href',downloadURL);
      }
    }catch(error){
      if(owner()&&currentKey===key()){
        if([401,403].includes(error.status)){archive=null;await shell.reload?.().catch(()=>{})}
        const currentHost=document.querySelector('#admin-archive');if(owner()&&currentKey===key()&&currentHost)currentHost.innerHTML='<p class="errorbox" role="alert">'+esc(error.message)+'</p>';
      }
    }
    finally{if(loadingKey===currentKey)loadingKey=null}
  }
  function rendered(){
    if(gameAdmin()){
      const entry=document.querySelector('.admin-entry');if(entry)entry.hidden=false;
      const intro=document.querySelector('.terminal-intro .intro-copy');
      if(intro&&!intro.querySelector('.admin-status')){
        const a=document.createElement('a');a.className='badge v-purple admin-status';a.href='#admin';a.textContent='Администратор кампании';intro.append(a);
      }
    }
    if(!owner()){archive=null;loadingKey=null;return}loadArchive()
  }
  document.addEventListener('click',e=>{if(e.target.closest?.('[data-admin="refresh"]'))loadArchive(true)});
  document.addEventListener('input',e=>{
    if(!e.target.matches?.('[data-admin-search]')||!owner())return;
    const q=e.target.value.toLocaleLowerCase('ru').trim();let count=0;
    for(const row of document.querySelectorAll('[data-admin-record]')){row.hidden=!!q&&!row.textContent.toLocaleLowerCase('ru').includes(q);if(!row.hidden){count++;if(q)row.open=true}}
    const status=document.querySelector('[data-admin-search-status]');if(status)status.textContent=q?'Найдено разделов: '+count:'Доступны все разделы архива.';
  });
  document.addEventListener('submit',async e=>{
    const f=e.target;if(!f.matches?.('form[data-admin-form]'))return;e.preventDefault();
    if(['side','commander'].includes(f.dataset.adminForm)){
      if(window.RIM_OFFLINE||!owner())return;
      const data=Object.fromEntries(new FormData(f)),button=f.querySelector('[type=submit]'),error=f.querySelector('.errorbox');
      button.disabled=true;error.textContent='';
      try{await shell.submit({type:f.dataset.adminForm==='side'?'member_side':'member_commander',name:data.name,reason:data.reason,...(f.dataset.adminForm==='side'?{side:data.side}:{enabled:data.enabled==='true'})})}
      catch(err){error.textContent=err.message}finally{button.disabled=false}
      return;
    }
  });
  window.RimAdmin={connect:api=>{shell=api},view,rendered,clear(){archive=null;loadingKey=null;if(downloadURL)URL.revokeObjectURL(downloadURL);downloadURL=null;document.querySelector('#admin-archive')?.replaceChildren()}};
})();
