/* Beginner help: read only the campaign projection already visible to this role. */
(()=>{
"use strict";
const goal="Для победы ваша сторона должна одновременно полностью контролировать все 14 планет. Соглашение о проходе через нейтральную планету не считается захватом.";
const fmt=new Intl.DateTimeFormat("ru-RU",{timeZone:"Europe/Moscow",day:"numeric",month:"long",hour:"2-digit",minute:"2-digit"});
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const rows=x=>Array.isArray(x)?x:Object.values(x||{});
function time(x){const t=Date.parse(x);return Number.isFinite(t)?fmt.format(t)+" МСК":""}
const link=(page,label,jump="")=>'<a class="btn primary" href="#'+page+'"'+(jump?' data-start-jump="'+jump+'"':"")+'>'+label+'</a>';

const armed={
 RT:["Боец Республики","Вы видите карту, угрозы и брифинги своей стороны. Приказы и голосования командиров вам недоступны."],
 RC:["Командир Республики","Вы голосуете за направления и закупки, а также можете планировать вылеты 5-й армии. Автономным батальонам 4-й армии и 5-му флоту прямые приказы не отдаёте."],
 KT:["Боец КНС","Вы видите обстановку своей стороны и можете голосовать за мелкие расходники, когда командование открывает опрос. Ваш голос совещательный, сам по себе ничего не покупает."],
 KC:["Командир КНС","Вы назначаете приказы своим армиям и флотам. Закупки и советы бойцов проходят отдельно. Остальные игроки не управляют вашими соединениями."]
};
const inspectMap='<a class="btn primary" href="#hq" data-start-jump="map-area">Изучить карту</a>';
const phase=s=>s.ended||s.campaignInfo?.archived?"closed":s.cadence?.status||"unconfigured";
function overview(s,label){
 const status=phase(s);
 const statusLabel={unconfigured:"Подготовка",scheduled:"Старт назначен",active:"Игра идёт",closed:"Кампания завершена"}[status]||"Подготовка";
 return '<p class="start-overview desk-context"><span>'+esc(label)+'</span><span class="desk-phase" data-phase="'+esc(status)+'">'+statusLabel+'</span></p>';
}
function queue(s){
 const item=s.groups?.[s.rotation?.index||0];
 return item?.name?"Ближайшая группа по очереди — "+esc(item.name)+". Это не назначенный вылет.":"";
}
function preparation(s,view){
 if(phase(s)==="active"||phase(s)==="closed")return "";
 const elapsed=Date.parse(s.cadence?.anchor)<=Date.now();
 const reason=phase(s)==="scheduled"?(elapsed?"Дата старта наступила. Ожидается активация кампании.":"Старт кампании: "+(time(s.cadence?.anchor)||"время уточняется")+". Ходы ещё не начались."):"Дата старта ещё не назначена. Ходы пока не идут.";
 return '<p class="start-preparation">'+reason+'</p>'+ (queue(s)?'<p class="line-hint">'+queue(s)+'</p>':"");
}

function decisionRows(s,role,allowed){
 const a=s.access||{}, owner=role==="OWNER";
 if(!a.canReadCampaign||phase(s)!=="active"||(!owner&&!["RC","KC"].includes(role)))return [];
 const now=Date.now(), visible=p=>owner||p.side===a.side, valid=(id,deadline)=>typeof id==="string"&&id&&Date.parse(deadline)>now;
 const side=p=>p.side==="cis"?"КНС":"Республика";
 const planets=new Map(rows(s.planets).map(p=>[p.id,p.name]));
 const units=new Map(rows(s.council?.units).map(u=>[u.id,u.name]));
 const plans=new Map(rows(s.commerce?.plans).map(p=>[p.id,p]));
 const actions=[];
 if(allowed("council"))for(const p of rows(s.council?.polls)){
  if(!visible(p)||p.closed||p.retired||p.needsAuthorityReview||!valid(p.id,p.end))continue;
  if(!owner&&(!p.canVote||!p.options?.some(o=>o.eligible)))continue;
  const desc=[...new Set((p.options||[]).filter(o=>owner||o.eligible).map(o=>planets.get(o.planet)).filter(Boolean))].slice(0,3).join(", ");
  actions.push({id:p.id,section:"council",end:p.end,title:(p.side==="cis"?"Консультация КНС":"Направление")+" · "+(units.get(p.unit)||side(p)),desc,voted:Boolean(p.mine)});
 }
 if(allowed("commerce"))for(const p of rows(s.commerce?.polls)){
  if(!visible(p)||p.status!=="voting"||!valid(p.id,p.endsAt)||!p.plans?.length)continue;
  if(!owner&&!p.canVote)continue;
  const ids=p.plans.filter(id=>id!=="save"),plan=plans.get(ids[0]);
  const desc=ids.length===1?(plan?(window.RimCommerce?.decisionPlanLabel?.(plan)||plan.title||"Один закупочный план"):"Один закупочный план"):"Планов закупки: "+ids.length;
  actions.push({id:p.id,section:"commerce",end:p.endsAt,title:"Закупка · "+side(p),desc,voted:Boolean(p.ownVote)});
 }
 return actions.sort((a,b)=>Date.parse(a.end)-Date.parse(b.end));
}
function decisionDesk(entries,role){
 if(!entries.length)return "";
 const primary=entries.find(x=>!x.voted)||entries[0];
 function row(x){
  const status=role==="OWNER"?"Открыто голосование":x.voted?"Голос учтён":"Нужен ваш голос";
  const label=role==="OWNER"?"Посмотреть вопрос":x.voted?"Проверить голос":"Открыть варианты";
  return '<div class="desk-order'+(x.voted?' recorded':'')+'"><div class="desk-order-copy"><span class="desk-status">'+status+'</span><strong>'+esc(x.desc||x.title)+'</strong></div>'+
   '<div class="desk-order-action"><time datetime="'+esc(x.end)+'">до '+esc(time(x.end))+'</time><button class="btn" type="button" data-start-decision="'+x.section+'" data-id="'+esc(x.id)+'" aria-label="'+esc(label+' · '+x.title)+'">'+label+'</button></div></div>';
 }
 const other=entries.filter(x=>x!==primary);
 return '<section class="start-decision-desk" aria-label="Голосования"><div class="start-action-card">'+row(primary)+'</div>'+
  (other.length?'<details class="desk-more"><summary>Ещё голосования · '+other.length+'</summary>'+other.map(row).join("")+'</details>':'')+
  '<p data-start-decision-note role="status"></p></section>';
}
function nextAction(s,role,allowed){
 const gov=rows(s.governance?.polls);
 if(s.campaignInfo?.archived||s.ended)return ["Кампания завершена или в архиве. Доступен просмотр.",allowed("journal")?link("journal","Открыть журнал"):""];
 if(phase(s)!=="active")return ["Пока можно изучить карту и правила. Назначенный брифинг появится отдельно.",allowed("hq")?inspectMap:""];
 if(role==="OWNER")return ["Можно посмотреть состояние сектора и проверить доступ. Для управления стороной используйте её игровые права.",allowed("front")?link("front","Посмотреть обстановку"):""];
 const entries=decisionRows(s,role,allowed),first=entries.find(x=>!x.voted)||entries[0];
 if(first){
  return [first.voted?"Ваш голос учтён. До закрытия вопроса его можно проверить или изменить.":first.title+". Откройте варианты и подтвердите свой выбор.",'<button class="btn primary" type="button" data-start-decision="'+first.section+'" data-id="'+esc(first.id)+'">'+(first.voted?'Проверить мой голос':'Принять решение')+'</button>'];
 }
 if(role==="KC"&&allowed("council"))return ["Начните с текущих приказов своих соединений. Если новый приказ не нужен, действует предыдущая задача.",link("council","Открыть соединения","start-units")];
 if(role==="KT"&&gov.some(x=>x.canVote)&&allowed("resources"))return ["Открыт опрос бойцов КНС по расходникам.",link("resources","Выбрать расходники","start-field-vote")];
 if(role==="RC"&&allowed("ops"))return ["Сейчас нет открытых голосований для вашей роли. Можно проверить очередь вылетов или посмотреть обстановку.",link("ops","Посмотреть вылеты")];
 const base=role==="KT"?"Открытого опроса по расходникам нет. Прямых приказов от вас не требуется.":"От вас сейчас не требуется приказ. Начните со сводки угроз для своей стороны.";
 return [base,allowed("front")?link("front","Посмотреть обстановку"):""];
}
function campaignClock(s){
 if(phase(s)!=="active")return "";
 const names={supply:"Волна снабжения",republic:"Ход Республики",cis:"Ход КНС",economy:"Начисление дохода",sortie:"Окно вылета"};
 const slots=s.cadence?.slots||{},now=Date.parse(s.cadence?.now)||Date.now();
 const events=Object.entries(slots).filter(([key,slot])=>
  names[key]&&(!["republic","cis"].includes(key)||s.access?.admin||s.access?.side===key)&&Date.parse(slot?.end)>now
 ).sort((a,b)=>Date.parse(a[1].end)-Date.parse(b[1].end));
 if(!events.length)return "";
 const [key,first]=events[0];
 const stamp=x=>'<time datetime="'+esc(x)+'">'+esc(time(x))+'</time>';
 const start=Date.parse(first.start),end=Date.parse(first.end);
 const progress=Number.isFinite(start)&&start<end?'<progress data-start="'+start+'" data-end="'+end+'" aria-label="Прошедшая часть интервала" max="100" value="'+Math.min(100,Math.max(0,100*(now-start)/(end-start)))+'"></progress>':'';
 return '<details class="desk-clock"><summary><span>'+names[key]+'</span><span class="desk-clock-time">'+stamp(first.end)+'</span>'+progress+'</summary>'+
  '<dl>'+events.map(([id,slot])=>'<div><dt>'+names[id]+'</dt><dd>'+stamp(slot.end)+'</dd></div>').join("")+'</dl></details>';
}
const campaignTag=session=>session?.state?.access?.canReadCampaign&&session.state.campaignInfo?.title ? " · Кампания: "+session.state.campaignInfo.title : "";
function basics(guest=false){
 if(guest)return '<details class="start-basics"><summary>Как играть за пару минут</summary><dl><dt>Что можно открыть сразу</dt><dd>На стартовой карте нажмите на планету: паспорт покажет её название и стартовую принадлежность. Можно переключаться между картой и списком и читать брифинг Республики.</dd><dt>Что откроется после входа</dt><dd>Вход через Discord и подтверждённая игровая роль откроют доступные вашей стороне цели, сводки и игровые действия.</dd></dl></details>';
 return '<details class="start-basics"><summary>Как играть за пару минут</summary><dl>'+
 '<dt>Карта и угрозы</dt><dd>Цвет показывает известный контроль. Нажмите на планету, чтобы увидеть её статус и цель. Раскрытые атаки находятся в разделе «Фронт и угрозы»; отсутствие сведений не означает безопасность.</dd>'+
 '<dt>Армии и флоты</dt><dd>Армии действуют на поверхности, флоты на орбите. Позиции и задачи видны в «Силах», приказы — в «Военном совете». 5-я армия отвечает за вторжение, 4-я — за удержание и развитие плацдарма.</dd>'+
 '<dt>Доход и снабжение</dt><dd>ОР — очки ресурсов: это казна для покупок и проектов. Доход начисляется раз за общие сутки; источники видны в «Экономике». Снабжение — физические запасы и доставка, а не деньги. Маршрут может перекрыться: смотрите «Снабжение и развитие».</dd>'+
 '<dt>Голосования и результаты</dt><dd>У голосований есть срок и подписанный результат. Голос, приказ, отправка и исполнение — разные этапы. Брифинги и итоги вылетов находятся в «Операциях» → «Журнал операций». Хронология решений — в «Журнале».</dd>'+
 '<dt>Если ничего не нажимать</dt><dd>Игровое время не останавливается после старта. Уже назначенные задачи и самостоятельные действия продолжаются, а доступные голосования закрываются по своим срокам.</dd></dl></details>';
}
const publicTitle="Штаб Республики";
const publicLogin=session=>window.RIM_DEMO?'<button class="btn primary" type="button" data-act="login">Выбрать роль</button>':session?.username?'<button class="btn primary" type="button" data-act="profile">Посмотреть доступ</button>':'<button class="btn primary" type="button" data-act="login">Войти через Discord</button>';
const publicAffiliation=p=>({republic:"Республика",cis:"КНС",neutral:"Независимый мир"}[p.control]||"Неизвестно");
function publicBrief(session){
 return '<div class="stack"><p>Республика и Конфедерация независимых систем (КНС) борются за Внешнее Кольцо. Вы открыли публичный канал штаба Республики.</p><p><strong>Цель игры.</strong> '+goal+'</p><p>Карта показывает стартовое распределение миров. Текущие позиции армий и флотов, приказы и живую обстановку этот режим не показывает.</p><p>Войдите через Discord, чтобы получить доступ и игровые действия согласно своей роли.</p><div class="btn-row">'+publicLogin(session)+' <a class="btn btn-lite" href="#reference">Правила кампании</a></div></div>';
}
function publicDetail(p,focus){
 if(!p)return "";
 return '<div class="section-head"><h2>Паспорт системы</h2></div><div class="detail-art"><div class="art-canvas" id="planet-hero-art"></div><div class="art-label"><div class="eyebrow">'+(p.id===focus?'Стартовая система Республики':'Публичная карта сектора')+'</div><h3>'+esc(p.name)+'</h3></div></div>'+
 '<div class="detail-body"><dl class="world-fact"><dt>Принадлежность на старте</dt><dd>'+esc(publicAffiliation(p))+'</dd></dl><p class="line-hint">Текущие сводки доступны участникам своей стороны.</p><button class="btn-lite dossier-return" type="button" data-act="focus-map">К карте сектора</button></div>';
}
function publicList(planets){
 return '<ul class="route-status-list" aria-label="Системы сектора">'+planets.map(p=>'<li><button type="button" class="tbtn" data-act="select-planet" data-id="'+esc(p.id)+'">'+esc(p.name)+'</button><span class="tag">'+esc(publicAffiliation(p))+'</span></li>').join("")+'</ul>';
}
function publicMap(s,p,mode,renderList,controls,filter="all",count=s.publicHq.planets?.length||0){
 const empty='<div class="section-body"><h2>Досье системы</h2><p>'+esc(filterMessage(filter,count))+'</p>'+(filter!=="all"?'<button class="btn btn-lite" type="button" data-act="map-reset">Сбросить фильтр</button>':"")+'</div>';
 const total=s.publicHq.planets?.length||0;
 return '<div class="layout sector-workspace"><div class="hq-main"><section class="panel map-panel" id="map-area" tabindex="-1"><div class="section-head"><div><h2>Карта сектора</h2><p class="sector-count">Показано миров: '+count+' из '+total+'</p></div><div class="head-tools">'+controls()+'</div></div><div class="map-frame" id="map-view" tabindex="-1">'+(mode==="map"?'<div id="chart" class="map-body"></div>':renderList())+'</div></section></div><aside class="panel detail" id="planet-detail" tabindex="-1">'+(p?publicDetail(p,s.publicHq.focus):empty)+'</aside></div>';
}

function publicLanding(session){
 const worlds=session.state.publicHq.planets||[],role=session.username?'Доступ не подтверждён':'Гость';
 const figures=[["republic","Республика"],["cis","КНС"],["neutral","Независимые миры"]].map(([side,label])=>
  '<div class="sector-figure" data-side="'+side+'"><dt>'+label+'</dt><dd>'+worlds.filter(p=>p.control===side).length+'</dd></div>').join("");
 return '<section class="start-panel desk-mast" aria-labelledby="start-title"><div class="desk-title-row"><div><p class="start-overview desk-context"><span>Стартовая карта</span><span>'+role+'</span></p><h1 id="start-title">'+publicTitle+'</h1></div>'+
  '<div class="desk-tools">'+inspectMap+'<button class="btn-lite" type="button" data-act="brief">Брифинг кампании</button></div></div>'+
  (worlds.length?'<div class="sector-balance"><h2>Контроль на старте</h2><dl>'+figures+'</dl></div>':'')+'</section>';
}

function render(session,view,allowed){
 const s=session?.state||{},a=s.access||{},d=session?.discord||{};
 if(s.publicHq&&view==="hq"){
  return publicLanding(session);
 }
 if(!a.canReadCampaign && view==="reference"){
  const profile=session?.username?'<button class="btn primary" type="button" data-act="profile">Посмотреть доступ</button>':window.OuterDiscord?.login(session)||"";
  let detail=session?.username?(d.needsSide?"Вы в обоих Discord-серверах. Администратор должен назначить одну сторону. До этого доступны открытая карта и правила.":"Сторона ещё не подтверждена. Проверьте членство в Discord-сервере своей фракции."):"Сторона и роль определятся после входа через Discord и проверки членства. Пока можно посмотреть открытую карту и прочитать правила без доступа к закрытым данным.";
  return '<section class="panel start-panel" aria-labelledby="start-title"><h2 id="start-title">Первый вход в «Системную войну»</h2><p>Это кампания по «Звёздным войнам»: Республика и КНС (Конфедерация независимых систем) борются за сектор.</p><p><strong>Цель игры.</strong> '+goal+'</p><p>'+detail+'</p>'+profile+basics(true)+'</section>';
 }
 if(view==="ops"&&a.canReadCampaign){const prepare=preparation(s,view);return prepare?'<section class="panel start-panel" aria-label="Статус кампании">'+prepare+inspectMap+'</section>':"";}
 if(view!=="hq"||!a.canReadCampaign)return "";
 const role=a.admin?"OWNER":a.gameRole;
 const label=armed[role]?.[0]||(session.role==="gm"?"Ведущий кампании":a.admin?"Владелец штаба":"Наблюдатель");
 const entries=decisionRows(s,role,allowed),status=phase(s),prep=preparation(s,view);
 const threats=new Set(rows(s.frontline?.threats).filter(t=>t.status!=="resolved").map(t=>t.planet).filter(Boolean));
 const fieldVote=role==="KT"&&status==="active"&&rows(s.governance?.polls).some(x=>x.canVote)&&allowed("resources");
 const extra=fieldVote?link("resources","Опрос по расходникам","start-field-vote"):"";
 const turnControl=a.admin&&!s.cadence&&!window.RIM_OFFLINE?'<button class="btn-lite" type="button" data-act="turn">Управление ходом</button>':"";
 return '<section class="start-panel desk-mast" aria-labelledby="start-title"><div class="desk-title-row"><div>'+overview(s,label)+'<h1 id="start-title">Внешнее Кольцо</h1></div>'+
  '<div class="desk-tools">'+turnControl+'<button type="button" class="btn-lite" data-act="brief">Брифинг кампании</button></div></div>'+
  '<div class="desk-strip">'+campaignClock(s)+
  (allowed("front")&&status==="active"&&threats.size?link("front","Угрозы · "+threats.size):'')+extra+'</div>'+
  prep+(status==="closed"&&allowed("journal")?'<a class="desk-archive" href="#journal">Итоги кампании →</a>':'')+
  decisionDesk(entries,role)+'</section>';
}
function routeRows(state,pname){
 const blocked=new Set((state.blockedEdges||[]).map(([a,b])=>[a,b].sort().join("|")));
 return (state.edges||[]).map(([a,b])=>({id:a+"|"+b,name:pname(a)+" — "+pname(b),blocked:blocked.has([a,b].sort().join("|"))}));
}
function routeDesk(state,pname,tools,editing=false){
 const r=routeRows(state,pname), label=x=>x.blocked?"Перекрыт":"Открыт";
 const list=r.length?'<ul class="route-status-list">'+r.map(x=>'<li>'+esc(x.name)+'<span class="tag">'+label(x)+'</span></li>').join("")+'</ul>':'<p>Доступных сведений о маршрутах пока нет.</p>';
 if(!editing||!tools.canEdit){
   tools.modal("Маршруты снабжения",list+(tools.canEdit&&r.length?'<p>'+tools.button("Изменить доступность маршрута","route-edit")+'</p>':""),"Экономика");return;
 }
 const status='<p data-route-current class="line-hint" aria-live="polite"></p>';
 const config=tools.field("Маршрут","edge",tools.select("edge",[["","Выберите маршрут"],...r.map(x=>[x.id,x.name+" · "+label(x)])],"").replace("<select ","<select required "))+
 status+tools.field("Действие","open",tools.select("open",[["","Выберите действие"]],"").replace("<select ","<select required "));
 tools.modal("Изменить доступность маршрута",tools.form(config,"Сохранить маршрут","routes","route"),"Экономика");
 const f=document.getElementById("form-route"),set=f.elements.open,save=f.querySelector('[type="submit"]');
 const canChange=state.turn?.status==="open";
 const refresh=()=>{
   const selected=r.find(x=>x.id===f.elements.edge.value);
   f.querySelector("[data-route-current]").textContent=(selected?"Сейчас: "+label(selected).toLowerCase()+". ":"")+(canChange?(selected?"Выберите новое состояние.":"Сначала выберите маршрут."):"Изменять маршруты можно только в открытом стратегическом ходе.");
   set.replaceChildren(new Option("Выберите действие",""));
   if(selected)set.add(new Option(selected.blocked?"Открыть маршрут":"Перекрыть маршрут",String(selected.blocked)));
   set.disabled=!selected||!canChange;save.disabled=true;
 };
 f.elements.edge.addEventListener("change",refresh);set.addEventListener("change",()=>{save.disabled=set.disabled||set.value==="";});
 refresh();
}
function filterMessage(filter,n){
 if(n===1)return "Выберите найденную систему.";
 if(n>1)return "Выберите одну из "+n+" систем.";
 return filter==="front"?"Активных фронтов нет.":"Под этот фильтр не попала ни одна система.";
}
const navWords={hq:"карта обзор сектор планеты",council:"голосование совет приказ выбор направления",front:"фронт атаки угрозы",ops:"миссии брифинг результаты вылет",armies:"войска флот армии соединения",economy:"доход очки ресурсы казна ор",resources:"склады транспорт снабжение расходники голосование",commerce:"покупки закупки голосование магазин цена",journal:"события история итоги",reference:"правила помощь справка версия документация"};
function searchRows(pages,allowed){
 const entries=pages.filter(([k])=>allowed(k)).map(([k,[name]])=>[name,"Раздел сайта","jump-section",k,navWords[k]||""]);
 entries.push(["Голосование","Правила кампании","glossary","vote","бюллетень варианты голос решение"],["T0 · начало кампании","Термин","glossary","t0","т0 время дата старта первый ход"],["ОР · очки ресурсов","Термин","glossary","or","казна деньги доход ресурсы"],["Pmax · предел мощности","Термин","glossary","pmax","максимальная мощь мощность предел"]);
 return [...window.RimAudit.searchRows(window.OuterShell?.session()?.state||{},allowed),...entries];
}
function term(id,s){
 const defs={vote:"В Военном совете командиры Республики выбирают направление. Закупки выносят на отдельное голосование. В каждом доступном бюллетене указаны варианты и срок.",t0:"T0 — дата и время официального старта. До неё ходы и циклы не идут. "+(s.publicHq?"Дату конкретной кампании участники видят в своём штабе.":phase(s)==="unconfigured"?"Дата старта ещё не назначена.":s.cadence?.anchor?"Дата старта: "+time(s.cadence.anchor)+".":""),or:"ОР — очки ресурсов. Командование тратит их на покупки и проекты. Физическое снабжение и ОР учитываются отдельно.",pmax:"Pmax — утверждённый предел мощности соединения. Его проверяют при усилении и объединении."};
 return defs[id]?'<p>'+esc(defs[id])+'</p><p><a class="btn btn-lite" href="#reference">Открыть справочник</a></p>':"";
}
function brief(session,allowed){
 if(session?.state?.publicHq)return publicBrief(session);
 const s=session?.state||{},a=s.access||{};
 const role=a.admin?(session.role==="gm"?"Ведущий кампании":"Владелец штаба")+(a.side?" · "+(a.side==="cis"?"КНС":"Республика"):" · игровая сторона не назначена"):armed[a.gameRole]?.[0]||"Наблюдатель";
 const prep=preparation(s,"hq");
 const [todo,primary]=nextAction(s,a.admin?"OWNER":a.gameRole,allowed);
 return '<div class="stack"><p><strong>Цель.</strong> '+goal+'</p><p><strong>Ваша роль.</strong> '+esc(role)+
  '</p>'+prep+'<p><strong>Что доступно сейчас.</strong> '+todo+'</p><div class="btn-row">'+primary+'</div>'+
  '<p>Действующая редакция: '+esc(s.reference?.rulesVersion||s.rulesVersion||"указана в справочнике")+'.</p>'+
  (armed[a.gameRole]?'<p>'+esc(armed[a.gameRole][1])+'</p>':'')+basics()+'<p><a class="btn btn-lite" href="#reference">Открыть действующие правила</a></p></div>';
}
let pending="";
if(typeof document!=="undefined")document.addEventListener("click",e=>{
 const vote=e.target.closest?.("[data-start-decision]");
 if(vote){
  e.preventDefault();
  const api=vote.dataset.startDecision==="commerce"?window.RimCommerce:vote.dataset.startDecision==="council"?window.RimCouncil:null;
  if(!api?.openDecision?.(vote.dataset.id)){
   const alert=vote.closest?.("section")?.querySelector("[data-start-decision-note]");
   if(alert)alert.textContent="Голосование больше недоступно. Обновите страницу для проверки.";
  }
  return;
 }
 const go=e.target.closest?.("[data-start-jump]"); if(go){
  pending=go.dataset.startJump;
  e.preventDefault();
  if(go.closest('dialog[open]'))document.querySelector('[data-act="dismiss"]')?.click();
  const hash=go.hash||"#hq";
  if(location.hash===hash)requestAnimationFrame(land);
  else location.hash=hash;
 }
});
let clockTimer;
function updateClock(now){
 clearTimeout(clockTimer);
 const bar=document.querySelector(".desk-clock progress");
 if(!bar)return;
 const start=Number(bar.dataset.start),end=Number(bar.dataset.end);
 function tick(){
  if(!bar.isConnected)return;
  const current=now();
  bar.value=Math.max(0,Math.min(100,100*(current-start)/(end-start)));
  if(current<end)clockTimer=setTimeout(tick,Math.min(60000,end-current));
 }
 tick();
}
function land(){
 if(!pending)return;
 const name=pending;pending="";
 if(location.hash==="#armies")window.RimForces?.revealAnchor(name);
 let el=document.getElementById(name);
 if(name==="start-units"){
  const button=document.querySelector('[data-council="tab"][data-uid="units"]');
  if(button?.getAttribute("aria-pressed")==="false")button.click();
  el=document.querySelector('#council-body h2');
 }
 if(el){if(el.tagName==="DETAILS")el.open=true;focusTarget(el);}
}
function focusTarget(el){
 if(!el)return;
 const header=document.querySelector(".top");
 const offset=Math.ceil(header?.getBoundingClientRect().height||0)+16;
 el.style.scrollMarginTop=offset+"px";
 el.tabIndex=-1;el.focus({preventScroll:true});el.scrollIntoView({block:"start"});
}
window.RimStart={campaignTag,publicTitle,publicMap,publicList,publicDetail,render,land,updateClock,focusTarget,routeRows,routeDesk,filterMessage,searchRows,term,brief,phase,nextAction};
})();
