(() => {
"use strict";
const $ = (sel, el=document) => el.querySelector(sel);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const paths = {
 hq:'<path d="m3 9 9-6 9 6v11H3z"/><path d="M8 20v-7h8v7"/>',
 map:'<circle cx="12" cy="12" r="3"/><ellipse cx="12" cy="12" rx="11" ry="5" transform="rotate(-34 12 12)"/>',
 ops:'<rect x="4" y="5" width="16" height="16" rx="2"/><path d="M9 5V3h6v2M8 11h8M8 15h6"/>',
 armies:'<path d="M12 3 4 6v5c0 5 3.8 8 8 10 4.2-2 8-5 8-10V6z"/><path d="m8 12 4-3 4 3m-8 3.5 4-3 4 3"/>',
 econ:'<path d="M4 20h16M5 16v-4m5 4V8m5 8v-6m5 6V4"/>',
 journal:'<path d="M4 4h13a2 2 0 0 1 2 2v14H6a2 2 0 0 1-2-2zm0 13h15M8 8h7m-7 4h5"/>',
 search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>', login:'<path d="M14 4h5v16h-5M3 12h11m-4-4 4 4-4 4"/>',
 user:'<circle cx="12" cy="8" r="3.5"/><path d="M4.5 21v-2c0-5 15-5 15 0v2"/>',
 phase:'<path d="m3 16 7-12 4 7 2-3 5 8z"/><path d="M3 20h18"/>',
 radio:'<circle cx="12" cy="10" r="2"/><path d="M8.5 6.5a5 5 0 0 0 0 7M15.5 6.5a5 5 0 0 1 0 7M5.5 3.5a9 9 0 0 0 0 13M18.5 3.5a9 9 0 0 1 0 13M12 12v9m-4 0h8"/>',
 shield:'<path d="m12 3 8 3v5c0 5-3.7 8.1-8 10-4.3-1.9-8-5-8-10V6z"/><path d="M12 7v9m-4-5h8"/>',
 cis:'<path d="m12 2 9 5v10l-9 5-9-5V7z"/><path d="m7 8 5-3 5 3v7l-5 3-5-3zm0 0 5 3 5-3m-5 3v7"/>',
 time:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
 routes:'<circle cx="5" cy="6" r="2"/><circle cx="19" cy="7" r="2"/><circle cx="12" cy="18" r="2"/><path d="m7 7 4 9m2 0 5-7M7 6h10"/>',
 target:'<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3"/>',
 list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1"/>',
 grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
 layers:'<path d="m3 8 9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
 doc:'<path d="M6 3h8l4 4v14H6zm8 0v5h4M9 12h6m-6 4h5"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',check:'<path d="m4 12 5 5L20 6"/>',eye:'<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
 rocket:'<path d="M7 14c3-7 8-10 14-11-1 7-4 12-11 15zm0 0-3 1 1-5 5-2m0 10-1 3 5-1 2-5M7 18l-3 3"/><circle cx="15" cy="9" r="1.5"/>',
 signal:'<path d="M5 18v-3m5 3v-6m5 6V9m5 9V5"/>',coins:'<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 4 16 4 16 0V6M4 12v6c0 4 16 4 16 0v-6"/>',
 activity:'<path d="M2 12h5l3-7 4 14 3-7h5"/>', info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.1"/>',
 flag:'<path d="M4 21V4m0 1c5-4 10 4 15 0v9c-5 4-10-4-15 0"/>',
 repair:'<path d="m4 20 8-8a6 6 0 0 1 7-8l-4 4 2 2 4-4a6 6 0 0 1-8 7l-8 8z"/>',
 refresh:'<path d="M20 8a8 8 0 0 0-14-2L3 9m0-5v5h5m-4 7a8 8 0 0 0 14 2l3-3m0 5v-5h-5"/>',
 play:'<path d="m7 4 13 8-13 8z"/>', lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3"/>',
 diplomatic:'<path d="M3 5h13v10H8l-4 4v-4H3z"/><path d="M17 9h4v11l-4-3h-5"/>',
 panel:'<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M15 3v18"/>',
 dice:'<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7 7h.1M17 7h.1M12 12h.1M7 17h.1M17 17h.1"/>',
 globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>'
};
const I = name => '<svg class="i" viewBox="0 0 24 24" aria-hidden="true">'+(paths[name] || paths.doc)+'</svg>';
const sideName = side => side === "republic" ? "Республика" : side === "cis" ? "КНС" : side === "neutral" ? "Независимый мир" : side === "contested" ? "Оспаривается" : "Нет сведений";
const sideColor = side => side==="republic"?"v-blue":side==="cis"?"v-red":side==="neutral"?"v-neutral":"v-amber";
const sideTag = side => '<span class="badge '+sideColor(side)+'">'+I(side==="republic"?"shield":side==="neutral"?"globe":"cis")+esc(sideName(side))+'</span>';
const kinds={rescue:"Спасение",diplomacy:"Дипломатия",assault:"Штурм",recon:"Разведка",defense:"Оборона",repair:"Восстановление",trade:"Торговля",other:"Особая задача",space:"Космическая операция",sabotage:"Диверсия"};
const statName={draft:"Черновик",published:"Запланирована",active:"Проводится",done:"Завершена",cancelled:"Отменена",ready:"Подготовка",open:"Открыт",closed:"Закрыт",finished:"Завершена"};
const outcomes={success:"Успех",partial:"Частичный успех",failure:"Поражение"};
const roleName={owner:"Владелец",gm:"Ведущий",lead:"Координатор",reviewer:"Проверяющий",player:"Участник",guest:"Наблюдатель"};
const pages={hq:["Карта","map"],council:["Военный совет","radio"],front:["Фронт и угрозы","target"],ops:["Операции","ops"],armies:["Силы","armies"],economy:["Экономика","econ"],resources:["Снабжение и развитие","routes"],commerce:["Магазины","coins"],journal:["Журнал","journal"],reference:["Справочник","doc"],admin:["Администратор","lock"]};
const quickSections=["hq","armies","ops"];
const sectionGroups=[
  ["Командование",["council","front"]],
  ["Обеспечение",["economy","resources","commerce"]],
  ["История и правила",["journal","reference"]],
  ["Управление кампанией",["admin"]]
];
const names={"ord-cestus":"Орд-Цестус","orto-plutonia":"Орто-Плутония",abafar:"Абафар",ukio:"Укио",molavar:"Молавар",rodia:"Родия",christophsis:"Кристофсис",ryloth:"Рилот",hypori:"Хайпори",geonosis:"Джеонозис",mandalore:"Мандалор",toydaria:"Тойдария","nal-hutta":"Нал Хатта","ord-mantell":"Орд-Мантелл"};
const headers={resources:["Снабжение и развитие","Физические запасы, транспорт, производство и проекты планет."],reference:["Справочник кампании","Опубликованные правила и стоимость действий."],commerce:["Магазины и закупки","Каталог, решения командиров и фактическая доставка."],admin:["Администрирование кампании","Настройки кампании и служебные действия в пределах вашего допуска."],council:["Военный совет","Голосования командования, позиции соединений и разведывательные сводки."],front:["Обстановка на фронте","Угрозы, назначенная поддержка и результаты за 48 часов."],hq:["Стратегический штаб","Карта влияния, снабжение и вылеты формирований."],ops:["Операции","Планирование вылетов, брифинги и результаты миссий."],armies:["Силы и действия","Мощность, фактическое положение и задачи соединений."],economy:["Экономика сектора","Казна сторон, источники дохода и состояние снабжения."],journal:["Журнал кампании","История решений, сыгранные события и правила кампании."]};
const kindIcon = k=>({rescue:"shield",diplomacy:"diplomatic",trade:"coins",assault:"target",space:"rocket",repair:"repair",defense:"armies",recon:"radio",sabotage:"activity"}[k]||"ops");
const short = id=>String(id||"").split("-").slice(-1)[0];
const button=(text,act,icon="",cls="btn",attr="")=>'<button type="button" class="'+cls+'" data-act="'+act+'" '+attr+'>'+(icon?I(icon):"")+esc(text)+'</button>';
const data=(k,v)=>'data-'+k+'="'+esc(v)+'"';
const titleBar=(title,icon,right="",sub="")=>'<div class="section-head"><div class="bar-title">'+I(icon)+'<div><h2>'+esc(title)+'</h2>'+(sub?'<span class="section-title-meta">'+esc(sub)+'</span>':"")+'</div></div>'+(right?'<div class="head-tools">'+right+'</div>':"")+'</div>';
const panel=(title,icon,body,right="",sub="")=>'<section class="panel">'+titleBar(title,icon,right,sub)+body+'</section>';
const section=(html)=>'<div class="section-body">'+html+'</div>';
const empty=(text)=>'<div class="empty">'+I("info")+esc(text)+'</div>';
const tr=(cells)=>'<tr>'+cells.map(v=>'<td>'+v+'</td>').join("")+'</tr>';
const table=(cols,rows,emptyTxt="Записей пока нет.")=>rows.length?'<div class="table-scroll"><table><thead><tr>'+cols.map(v=>'<th scope="col">'+esc(v)+'</th>').join("")+'</tr></thead><tbody>'+rows.join("")+'</tbody></table></div>':empty(emptyTxt);
const glyph=(icon,tone="v-purple")=>'<span class="glyph tint '+tone+'">'+I(icon)+'</span>';
const statusTag = status=>'<span class="tag '+({active:"v-green",done:"v-green",published:"v-blue",draft:"v-amber",cancelled:"v-red",open:"v-green",ready:"v-purple",closed:"v-amber"}[status]||"")+'">'+esc(statName[status]||status||"—")+'</span>';
const meter=(n,tone)=>n==null?'<span class="line-hint">Нет сведений</span>':'<span class="meter '+tone+'">'+[0,1,2,3].map(i=>'<i class="'+(i<n?"on":"")+'"></i>').join("")+'<b>'+esc(n)+'/4</b></span>';
const line=(key,content)=>'<div class="data-line"><span>'+esc(key)+'</span>'+content+'</div>';
const opt=(items,current)=>items.map(x=>{const [v,t]=Array.isArray(x)?x:[x,x];return '<option value="'+esc(v)+'"'+(String(v)===String(current)?" selected":"")+'>'+esc(t)+'</option>'}).join("");
const field=(label,name,control)=>'<div class="field"><label for="f-'+name+'">'+esc(label)+'</label>'+control+'</div>';
const input=(name,value="",attrs="")=>'<input name="'+name+'" id="f-'+name+'" value="'+esc(value)+'" '+attrs+'>';
const select=(name,items,value)=>'<select name="'+name+'" id="f-'+name+'">'+opt(items,value)+'</select>';
const area=(name,value="",attrs="")=>'<textarea name="'+name+'" id="f-'+name+'" '+attrs+'>'+esc(value)+'</textarea>';
let session=null, view="hq", selected="orto-plutonia", mapMode="map", filter="all", opsTab=window.RIM_PREVIEW_ADMIN?"actual":"plan", opsFilter="all", journalTab="log", journalFilter="all", toastTimer, busy=false, pending=null, conflictVersion=false;
let authEpoch=0,authPending=false;
const principalKey=x=>JSON.stringify([x?.state?.access?.admin,x?.state?.access?.side,x?.state?.access?.member,x?.state?.access?.republicCommander,x?.state?.access?.cisCommander,x?.state?.access?.gameRole]);
const accessKey=()=>authPending?null:[authEpoch,session?.campaign,session?.username,session?.role,session?.access,principalKey(session)].join("|");
let mapClockOffset=0;
const mapNow=()=>Date.now()+mapClockOffset;
function adoptSession(next){
  const serverTime=Date.parse(next.state?.cadence?.now);
  mapClockOffset=Number.isFinite(serverTime)?serverTime-Date.now():0;
  const changed=session&&(["campaign","username","role","access"].some(k=>session[k]!==next[k])||principalKey(session)!==principalKey(next));if(changed){authEpoch++;window.RimAdmin?.clear();window.OuterConsole?.clear();window.RimCommerce?.clear();window.RimCampaign?.clear();window.RimCombat?.clear();window.RimEngineering?.clear();window.RimMilitary?.clear();window.RimResources?.clear();if($("#overlay").open)dismiss()}if(!session||changed){filter="all";selected=next.state?.publicHq?.focus||(next.state?.access?.side==="cis"?"geonosis":"orto-plutonia")}session=next;return changed}
const state=()=>session.state;
const write=()=>!!session && (state().access?state().access.admin:["owner","admin"].includes(session.role)) && !window.RIM_OFFLINE;
const campaignOpen=()=>!state().ended&&!state().campaignInfo?.archived;
const planOperations=()=>campaignOpen()&&(write()||Boolean(session?.username&&!window.RIM_OFFLINE&&state().access?.republicCommander));
const manageOperation=o=>planOperations()&&(write()||String(o?.army)==="5"&&(o?.side||"republic")==="republic");
const readable=()=>!state().access||state().access.canReadCampaign;
const publicHq=()=>!readable()&&state().publicHq;
const moduleVisible=(...ids)=>!state().access||ids.some(id=>state().access.modules?.some(m=>m.id===id&&m.canView));
const pageVisible=key=>key==='reference'||(publicHq()?key==='hq':(key==='admin'&&(session.role==='owner'||session.role==='gm'&&(session.discord?.connected||window.RIM_DEMO&&session.discord?.demo)))||readable()&&({hq:()=>moduleVisible('SW-02','SW-04'),council:()=>moduleVisible('SW-12','SW-15','SW-16'),front:()=>moduleVisible('SW-07','SW-08'),ops:()=>moduleVisible('SW-06','SW-11'),armies:()=>moduleVisible('SW-13','SW-14'),economy:()=>moduleVisible('SW-18'),resources:()=>moduleVisible('SW-19','SW-21'),commerce:()=>moduleVisible('SW-26','SW-27','SW-28')&&Boolean(state().commerce?.shops?.length),journal:()=>moduleVisible('SW-09')}[key]?.()||false));
const fullPreview=()=>Boolean(window.RIM_OFFLINE&&window.RIM_PREVIEW_ADMIN&&session?.role==="owner");
const planets=()=>publicHq()?.planets||state().planets||[];
const getPlanet=id=>planets().find(p=>p.id===id);
const getGroup=id=>state().groups?.find(g=>g.id===id);
const getOp=id=>state().operations?.find(o=>o.id===id);
const gname=id=>getGroup(id)?.name||id||"—";
const pname=id=>getPlanet(id)?.name||names[id]||id||"—";
const currentGroup=()=>state().groups?.[state().rotation?.index||0];
const curHash=()=>{const key=location.hash.replace(/^#/,"");return Object.hasOwn(pages,key)?key:"hq"};
function notify(msg){clearTimeout(toastTimer);$("#toast").textContent=msg;toastTimer=setTimeout(()=>$("#toast").textContent="",4000)}
function msgInline(msg){const el=$("#form-error");if(el)el.textContent=msg;else notify(msg)}
function modal(title,html,tag="Штаб кампании"){$("#dialog-tag").textContent=tag+window.RimStart.campaignTag(session);$("#dialog-title").textContent=title;$("#dialog-body").innerHTML=RimAudit.frame(html,tag);const el=$("#overlay");if(!el.open)el.showModal();else if(!el.contains(document.activeElement))$("#dialog-title").focus({preventScroll:true});el.scrollTop=0;conflictVersion=false}
function dismiss(){RimAudit.reset();pending=null;const overlay=$("#overlay");if(overlay.open)overlay.close();$("#dialog-body").replaceChildren();conflictVersion=false}
function form(html,label,ico="check",id="",back=button("Отмена","dismiss","","btn-lite")){return '<form method="post" class="fields" id="form-'+id+'">'+html+'<div id="form-error" class="errorbox" role="alert"></div><div class="btn-row"><button type="submit" class="btn primary">'+I(ico)+esc(label)+'</button>'+back+'</div></form>'}
async function fetchJSON(url,opts={},campaign=new URLSearchParams(location.search).get("campaign")){
 if(window.RIM_DEMO){
  const target=new URL(url,location.origin),method=(opts.method||"GET").toUpperCase();
  if(target.origin!==location.origin)throw new Error("Демонстрация использует только локальные данные.");
  if(!["GET","HEAD"].includes(method)&&!(method==="POST"&&target.pathname==="/api/preview"))throw new Error("Демонстрация: сохранение и голосование отключены. Можно изучить интерфейс и проверить смету.");
  const params=new URLSearchParams(location.search);
  target.searchParams.set("preview_role",params.get("preview_role")||"RC");
  target.searchParams.set("preview_phase",params.get("preview_phase")||"active");
  url=target.pathname+target.search;
 }
 let res;try{if(campaign)url+=(url.includes("?")?"&":"?")+"campaign="+encodeURIComponent(campaign);res=await fetch(url,{credentials:"same-origin",...opts});}catch{throw new Error("Не удалось связаться с сервером штаба. Проверьте подключение и повторите попытку.")}let obj;try{obj=await res.json()}catch{throw new Error("Сервер штаба не вернул данные. Повторите попытку позднее.")}if(!res.ok){const err=new Error(obj.error||obj.message||"Запрос не выполнен.");err.status=res.status;throw err}return obj;
}
async function refresh(force=true){if(authPending)return session;const epoch=authEpoch,d=await fetchJSON("/api/state");if(epoch!==authEpoch||authPending)return session;if(!d.state)throw new Error("Состояние кампании недоступно.");const changed=force||!session||session.version!==d.version||session.role!==d.role;const accessChanged=adoptSession(d);if(changed||accessChanged){render();refreshOpenDossier()}return d}
function refreshOpenDossier(){
  const overlay=$("#overlay"), body=$(".world-dossier",overlay);
  if(!overlay.open||!body)return;
  const indices=Array.from(body.querySelectorAll("details")).map((el,i)=>el.open?i:-1).filter(i=>i>=0);
  const scroll=overlay.scrollTop;
  const focused=Array.from(body.querySelectorAll("button,summary")).indexOf(document.activeElement);
  dossier(body.dataset.world);
  const current=$(".world-dossier",overlay);
  if(!current)return;
  const sections=current.querySelectorAll("details");
  for(const i of indices)if(sections[i])sections[i].open=true;
  if(focused>=0)current.querySelectorAll("button,summary")[focused]?.focus({preventScroll:true});
  overlay.scrollTop=scroll;
}
function csrfHeaders(){return {"Content-Type":"application/json","X-CSRF-Token":session?.csrf||""}}
function requestId(){return globalThis.crypto?.randomUUID?.()||("cmd-"+Date.now()+"-"+Math.random().toString(36).slice(2))}
let retryId=null, retryFingerprint="";
async function mutate(action,success){if(busy||authPending)return false;const epoch=authEpoch,playerCommand=["council_proposal","council_vote","front_response","field_allocate","field_promise","field_power_select","formation_split_request","formation_merge_request","combat_retreat","combat_resume","commerce_plan","commerce_vote","commerce_order","commerce_use","commerce_request","council_order","council_recon","council_clear_order","council_recall","feature_use","feature_priority","feature_upkeep","military_evacuation","create_operation","edit_operation","start_operation","cancel_operation","set_operation_bonus"].includes(action.type)||/^(advisory_|industry_|logistics_)/.test(action.type);if(!write()&&!(playerCommand&&session?.username&&!window.RIM_OFFLINE)){msgInline("Для проведения операции нужен доступ ведущего.");return false}busy=true;const fingerprint=JSON.stringify([session.version,action]);if(fingerprint!==retryFingerprint){retryFingerprint=fingerprint;retryId=requestId()}
 try{const d=await fetchJSON("/api/action",{method:"POST",headers:csrfHeaders(),body:JSON.stringify({action,version:session.version,request_id:retryId})});if(epoch!==authEpoch||authPending)return false;retryId=null;retryFingerprint="";if(d.state)adoptSession(d);else await refresh();if($("#overlay").open)dismiss();render();notify(success||"Изменения сохранены.");return true}
 catch(e){if(epoch!==authEpoch||authPending)return false;if(e.status===409){await refresh().catch(()=>{});conflictVersion=true}msgInline(e.message);return false}
 finally{busy=false}}
async function auth(url,payload){const epoch=++authEpoch;authPending=true;window.RimAdmin.clear();window.OuterConsole?.clear();window.RimCommerce?.clear();window.RimCampaign?.clear();window.RimCombat?.clear();window.RimEngineering?.clear();window.RimMilitary?.clear();window.RimResources?.clear();try{let d=await fetchJSON("/api/"+url,{method:"POST",headers:csrfHeaders(),body:JSON.stringify(payload)});if(epoch!==authEpoch)return;if(!d.state)d=await fetchJSON("/api/state");if(epoch!==authEpoch)return;if(!d.state)throw new Error("Состояние кампании недоступно.");session=d;authPending=false;retryId=null;retryFingerprint="";const requested=new URLSearchParams(location.search).get("campaign");if(requested&&d.campaign&&requested!==d.campaign){const target=new URL(location.href);target.searchParams.set("campaign",d.campaign);target.hash="hq";location.assign(target.href);return}dismiss();render();notify("Вы вышли из штаба.")}finally{if(epoch===authEpoch)authPending=false}}
let navigationFocus=null, lastRenderedView=null;
function focusSection(target){
  if(target?.type==="public-world"&&publicHq()&&getPlanet(target.id)){
    selectPlanet(target.id);
    window.RimStart.focusTarget($("#planet-detail"));
    return;
  }
  if(target?.id){
    const attr=target.type==="formation"?"data-formation":"data-rotation-group";
    const card=Array.from(document.querySelectorAll("["+attr+"]")).find(e=>e.getAttribute(attr)===target.id);
    if(card){window.RimStart.focusTarget(card);return;}
  }
  window.scrollTo({top:0,behavior:"instant"});
  const heading=$("#content h1");
  if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true})}
}
function navigate(page,target=null){
  if(!Object.hasOwn(pages,page)||!pageVisible(page))return;
  navigationFocus={page,target};
  if(location.hash!=="#"+page)location.hash=page;else render();
}
const sectionNav=$("#nav"), sectionPanel=$("#sections-panel"), sectionToggle=$("#sections-toggle");
let renderedNavigation="";
function fitSectionMenu(){
  if(sectionPanel.hidden)return;
  const bounds=sectionNav.getBoundingClientRect();
  const below=document.documentElement.clientHeight-bounds.bottom;
  const above=bounds.top>below&&below<160;
  sectionPanel.classList.toggle("opens-above",above);
  sectionPanel.style.maxHeight=Math.max(0,(above?bounds.top:below)-8)+"px";
}
function showSectionMenu(open){
  sectionToggle.setAttribute("aria-expanded", String(open));
  sectionPanel.hidden=!open;
  if(open)fitSectionMenu();
}
function renderNavigation(){
  const visible=Object.keys(pages).filter(pageVisible);
  const signature=JSON.stringify([session.campaign,session.role,view,visible]);
  if(signature===renderedNavigation)return;
  renderedNavigation=signature;
  if(sectionPanel.contains(document.activeElement))sectionToggle.focus({preventScroll:true});
  showSectionMenu(false);
  function link(key,linkClass){
    const [label,icon]=pages[key];
    return '<a class="'+linkClass+(key===view?' current':'')+'" href="#'+key+'"'+
      (key===view?' aria-current="page"':'')+'>'+I(icon)+esc(label)+'</a>';
  }
  $("#nav-quick").innerHTML=quickSections.filter(key=>visible.includes(key)).map(key=>link(key,"nav-item")).join("");
  const groups=sectionGroups.map(([title,keys])=>[title,keys.filter(key=>visible.includes(key))]).filter(([,keys])=>keys.length);
  sectionPanel.innerHTML=groups.map(([title,keys])=>'<section class="nav-group"><h2>'+esc(title)+'</h2><ul>'+
    keys.map(key=>'<li>'+link(key,"nav-section-link")+'</li>').join("")+'</ul></section>').join("");
  sectionPanel.classList.toggle("single-group",groups.length===1);
  sectionToggle.hidden=!groups.length;
  sectionToggle.classList.toggle("current",!quickSections.includes(view));
  sectionNav.hidden=false;
}
sectionToggle.addEventListener("click",()=>showSectionMenu(sectionPanel.hidden));
window.addEventListener("resize",fitSectionMenu);
window.addEventListener("scroll",fitSectionMenu,{passive:true});
sectionNav.addEventListener("keydown",event=>{
  if(event.key==="Escape"&&!sectionPanel.hidden){
    event.preventDefault();
    showSectionMenu(false);
    sectionToggle.focus();
  }
});
document.addEventListener("click",event=>{
  if(!sectionNav.contains(event.target))showSectionMenu(false);
});
document.addEventListener("focusin",event=>{
  if(!sectionNav.contains(event.target)&&!sectionPanel.hidden)showSectionMenu(false);
});
sectionNav.addEventListener("click",event=>{
  const link=event.target.closest("a[href]");
  if(!link||event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  event.preventDefault();
  showSectionMenu(false);
  navigate(link.hash.slice(1));
});
function metric(title,icon,tone,number,suffix,meta=""){return '<article class="stat '+tone+'"><div class="stat-head"><span class="metric-icon tint">'+I(icon)+'</span>'+esc(title)+'</div><div class="stat-value">'+esc(number)+(suffix?'<em>'+esc(suffix)+'</em>':"")+'</div><div class="stat-meta">'+meta+'</div></article>'}
function segments(count,total=10){return '<span class="mini-segments" aria-hidden="true">'+Array.from({length:total},(_,i)=>'<i class="'+(i<count?"on":"")+'"></i>').join("")+'</span>'}
function stats(){const p=planets(),r=p.filter(x=>x.control==="republic").length,c=p.filter(x=>x.control==="cis").length;const turn=state().turn;return '<div class="stats">'+metric("Известные миры Республики","shield","v-blue",r,"/ "+p.length,segments(r,p.length))+metric("Известные миры КНС","cis","v-red",c,"/ "+p.length,segments(c,p.length))+metric("Гипермаршруты","routes","v-purple",(state().edges||[]).length,"",'<span class="s-meta-text">в секторе</span>')+metric("Общие сутки кампании","time","v-green",String(turn.status==="ready"?Math.max(1,turn.number):turn.number).padStart(2,"0"),"",statusTag(turn.status))+'</div>'}
function intro(){if(view==="hq"&&(publicHq()||readable()))return "";const [name,sub]=headers[view];let btn=button("Брифинг кампании","brief","radio","btn accent");if(view==="hq"&&write()&&!state().cadence)btn+=button("Управление ходом","turn","time","btn primary");if(view==="ops"&&planOperations()&&!(opsTab==="plan"&&moduleVisible("SW-11")))btn=button("Создать операцию","create","plus","btn primary");if(view==="journal"&&write()&&!state().cadence)btn=button("Управление ходом","turn","time","btn accent");if(!readable()&&!(publicHq()&&view==="hq"))btn=session.username?button("Профиль доступа","profile","user","btn accent"):button("Войти через Discord","login","login","btn accent");return '<div class="intro terminal-intro">'+(window.RimTerminal?.artwork?.(view)||'')+'<div class="intro-copy">'+'<h1>'+name+'</h1><p class="lede">'+sub+'</p>'+(fullPreview()?'<a class="badge v-purple admin-status" href="#admin">Полный предпросмотр · все данные</a>':session.role==="owner"&&!window.RIM_OFFLINE?'<a class="badge v-purple admin-status" href="#admin">Администратор · полный доступ</a>':'')+'</div><div class="intro-actions">'+btn+'</div></div>'}
function render(){if(!session)return;$("#campaign-footer").textContent=window.RimStart.campaignTag(session).slice(3)||"Публичный штаб Республики";const adminEntry=document.querySelector(".admin-entry");if(adminEntry)adminEntry.hidden=!pageVisible("admin");view=curHash();if(!pageVisible(view))view=pageVisible("hq")?"hq":"reference";const didNavigate=lastRenderedView!==null&&lastRenderedView!==view;lastRenderedView=view;document.title=(publicHq()&&view==="hq"?window.RimStart.publicTitle:headers[view][0])+" · Системная война";document.body.dataset.gameView=view;document.body.dataset.gameSkin=publicHq()&&view==="hq"?"republic":window.RimTerminal?.skin?.(state().access)||"neutral";renderNavigation();
$(".header-search").innerHTML=I("search");$(".header-search").hidden=!(readable()||publicHq());$("#identity").innerHTML=window.RIM_DEMO?button("Сменить роль","login","eye","btn"):window.RIM_OFFLINE?'<a class="badge v-purple" href="#admin">'+I("eye")+(fullPreview()?' Полный предпросмотр · все данные':' Предпросмотр')+'</a>':!session.username?button("Войти через Discord","login","login","btn"):button(session.discord?.displayName||session.username,"profile","user","btn");
const body={hq:hq,council:()=>window.RimCouncil.view(state(),session),front:()=>window.RimFrontline.view(state(),session),ops:operations,armies:armies,economy:economy,resources:()=>window.RimResources.render(),commerce:()=>window.RimCommerce.view(state()),reference:referenceView,journal:journal,admin:()=>window.RimAdmin.view(state(),session)}[view]();const heading=view==="armies"?forcesIntro():intro();$("#content").innerHTML=heading+'<div class="terminal-deck'+(didNavigate?' view-enter':'')+'">'+(window.RimStart?.render(session,view,pageVisible)||"")+body+'</div>';if(view==="hq")drawMap();window.RimStart.updateClock(mapNow);if(readable())window.OuterOrders.rendered(state());window.RimAdmin.rendered();
const request=navigationFocus;navigationFocus=null;
if(request?.page===view)focusSection(request.target);else if(didNavigate)focusSection(null);window.RimStart?.land();
}

function selectPlanet(id){
  const chosen=getPlanet(typeof id==="string"?id:id?.id);
  if(!chosen)return;
  const changed=selected!==chosen.id, fromPicker=document.activeElement?.id==="dossier-world";
  selected=chosen.id;
  if(!planetFiltering(chosen)){filter="all";render()}
  const detail=$("#planet-detail");
  if(!detail)return;
  detail.innerHTML=detailContent(chosen);
  drawArt();
  if(mapMode==="list")$("#map-view").innerHTML=mapList();else drawChart();
  if(changed&&!matchMedia("(prefers-reduced-motion:reduce)").matches){
    detail.querySelector(".art-canvas")?.animate([{opacity:.75},{opacity:1}],{duration:180});
  }
  if(fromPicker)document.getElementById("dossier-world")?.focus({preventScroll:true});
  else if(matchMedia("(max-width:800px)").matches)window.RimStart.focusTarget(detail);
}
function returnToPlanetMap(){
  const targets=$("#map-view")?.querySelectorAll(".om-node,[data-act='select-planet']")||[];
  const target=Array.from(targets).find(el=>(el.dataset.world||el.dataset.id)===selected);
  if(!target){window.RimStart.focusTarget($("#map-area"));return}
  target.focus({preventScroll:true});
  target.scrollIntoView({block:"center",inline:"nearest"});
}
document.addEventListener("change",e=>{
  if(e.target.id==="dossier-world")selectPlanet(e.target.value);
});
function planetShopLink(p){
  if(!pageVisible("commerce")||!state().commerce?.shops?.length)return "";
  return button("К закупкам","planet-shop","coins","btn-lite",data("id",p.id));
}
function openPlanetShop(id){
  if(!getPlanet(id)||!pageVisible("commerce")||!state().commerce?.shops?.length)return;
  selected=id;
  if($("#overlay").open)dismiss();
  navigate("commerce");
}
function planetFiltering(p){return filter==="all"||filter===p.control||filter==="blocked"&&(p.blocked||p.supplied===false)||filter==="front"&&(p.control==="contested"||p.blocked||visibleFlights(p).some(o=>o.status==="active"&&combatKinds.has(o.kind)))||filter==="weak"&&p.defense!=null&&p.defense<=2}
function mapFormations(){return window.OuterMap?.projectFormations?.(state())||[]}
function formationSide(u){return u.side==="cis"?"КНС":"Республика"}
function formationKind(u){return u.kind==="fleet"?"Флот":"Армия"}
function formationChip(u){
  const icon=window.OuterMap?.formationIcon?.(u.side,u.kind)||'';
  return '<span class="game-formation-chip game-formation-'+esc(u.side)+'"><span class="game-formation-crest">'+icon+'</span><span class="game-unit-caption"><small>'+esc(formationSide(u))+' · '+esc(formationKind(u))+'</small><b>'+esc(u.name)+'</b></span></span>';
}
function systemFormations(p){
  const found=mapFormations().filter(u=>u.planet===p.id);
  return found.length?'<section class="world-brief game-world-formations"><h4>Армии и флоты в системе</h4><div class="game-formation-chips">'+found.map(formationChip).join("")+'</div></section>':"";
}
function mapForceBrief(){
  const units=mapFormations(); if(!units.length)return "";
  const elsewhere=units.filter(u=>!u.planet);
  const known=id=>getPlanet(id)?.name||"";
  const line=u=>u.status==="transit"?([known(u.origin),known(u.objective)].every(Boolean)?known(u.origin)+" → "+known(u.objective):"В пути"):"Позиция не задана";
  const glyph=(side, kind)=>window.OuterMap?.formationIcon?.(side,kind)||'';
  const legend=['republic','cis'].filter(side=>units.some(u=>u.side===side)).map(side=>'<span class="game-map-faction game-formation-'+side+'">'+glyph(side,'fleet')+glyph(side,'army')+'<b>'+esc(formationSide({side}))+'</b></span>').join('');
  return '<div class="game-formation-guide" aria-label="Обозначения соединений">'+legend+'<span class="game-map-key-copy">Корабль: флот · Техника: армия</span>'
    +(elsewhere.length?'<details><summary>В пути и без позиции ('+elsewhere.length+')</summary><ul>'+elsewhere.map(u=>'<li>'+formationChip(u)+' <span>'+esc(line(u))+'</span></li>').join("")+'</ul></details>':"")+'</div>';
}
function drawChart(){const host=$("#chart");if(!host)return;const mask=planets().filter(planetFiltering);if(!mask.length){host.innerHTML=empty("Миры с выбранным состоянием отсутствуют.");return}if(window.OuterMap){window.OuterMap.render(host,{now:mapNow,planets:publicHq()?mask.map(p=>({...p,controlLabel:"На старте: "+({republic:"Республика",cis:"КНС",neutral:"независимая система"}[p.control]||"нет данных")})):mask,routes:publicHq()?.edges||state().edges,selected,onSelect:selectPlanet,blockedEdges:state().blockedEdges||[],offensives:state().strategy?.groups||[],agreements:state().strategy?.agreements||[],formations:mapFormations(),...(write()&&state().council?.transferOptions?.length?{transfers:state().council.transferOptions,onTransfer:confirmMapTransfer}:{})})}else{host.innerHTML=mapList()}}
let pendingMapTransfer=null;
function confirmMapTransfer(payload){
  if(!write()||payload?.type!=="council_map_transfer")return;
  const {unit,planet}=payload;
  const option=(state().council?.transferOptions||[]).find(x=>x.unit===unit);
  const target=option?.destinations?.find(x=>x.planet===planet);
  if(!target){notify("Маршрут больше не доступен. Обновите карту.");return}
  pendingMapTransfer={key:accessKey(),version:session.version,action:{type:"council_map_transfer",unit,planet}};
  modal("Поставить переброску в очередь?",'<div class="stack"><p class="bodycopy">'+esc(option.name)+' · '+esc(option.originName||pname(option.origin))+' → '+esc(target.name||pname(planet))+'</p>'
    +'<p>'+esc(target.names?.join(" → ")||"")+'</p><p class="line-hint">Переброска запланируется на следующий ход КНС.</p>'
    +'<div id="form-error" class="errorbox" role="alert"></div><div class="btn-row">'+button("Поставить в очередь","confirm-map-transfer","check","btn primary")+button("Отмена","dismiss","","btn-lite")+'</div></div>',"Переброска на карте");
}
function submitMapTransfer(){
  const p=pendingMapTransfer;
  if(!p||!write()||p.key!==accessKey()||p.version!==session.version){msgInline("Данные изменились. Откройте план переброски заново.");return}
  return mutate(p.action,"Переброска поставлена в очередь.");
}
function drawArt(){const el=$("#planet-hero-art");if(el&&window.OuterMap)window.OuterMap.planetArt(el,getPlanet(selected))}
function drawMap(){if(mapMode==="map")drawChart();drawArt()}
function mapList(){if(publicHq())return window.RimStart.publicList(planets().filter(planetFiltering));const relevant=planets().filter(planetFiltering);return table(["Система","Контроль","Доход"],relevant.map(p=>tr(['<button class="tbtn" data-act="select-planet" '+data("id",p.id)+'>'+I("globe")+esc(p.name)+'</button>',controlBadge(p),(p.income==null?"Нет сведений":esc(p.income)+" ОР")])), "Миры с таким состоянием отсутствуют.")}
function controlBadge(entity){
  const tone={republic:"v-blue",cis:"v-red",contested:"v-amber",neutral:"v-neutral"}[entity.control]||"";
  const icon={republic:"shield",cis:"cis",contested:"target",unheld:"flag",unknown:"eye",neutral:"globe"}[entity.control]||"eye";
  return '<span class="badge '+tone+'">'+I(icon)+esc(entity.controlLabel||"Нет подтверждённых данных")+'</span>';
}
function planetFlags(p){
  return [p.blocked&&["v-red","routes","Орбитальная блокада"],p.supplied===false&&["v-amber","signal","Снабжение нарушено"],p.restored===false&&["v-amber","repair","Требуется восстановление"]]
    .filter(Boolean).map(([tone,icon,label])=>'<span class="tag '+tone+'">'+I(icon)+esc(label)+'</span>').join("");
}
function visibleFlights(p){
  return (state().operations||[]).filter(o=>o.planet===p.id&&(state().access?.admin||fullPreview()||o.status!=="draft"&&!o.unpublished)).slice().reverse();
}
function flightLines(p,flights){
  return flights.map(o=>{
    const objective=o.stage==null?"":p.stages[o.stage]?.name||"";
    const assignment=[objective,o.army?o.army+"-я армия":"",o.group?gname(o.group):""].filter(Boolean).join(" · ");
    return '<div class="world-item">'+button(o.title,"op",kindIcon(o.kind),"tbtn",data("id",o.id))
      +(o.primaryGoal&&o.primaryGoal!==o.title?'<span>'+esc(o.primaryGoal)+'</span>':"")
      +'<small>'+esc(assignment)+'</small></div>';
  }).join("");
}
function localOrders(p){
  const orders=(state().majorOrders||[]).filter(o=>o.status==="active"&&o.goals.some(g=>g.planet===p.id));
  return orders.map(o=>{
    const goals=o.goals.filter(g=>g.planet===p.id);
    const list=goals.map(g=>'<li>'+esc(g.label)+(Number.isInteger(g.stage)&&p.stages[g.stage]?' · '+esc(p.stages[g.stage].name):'')+' · '+(g.met?"Достигнута":"В работе")+(g.required?"":" · дополнительная")+'</li>').join("");
    return '<div class="world-orders"><h4>Главный приказ</h4><button type="button" class="tbtn" data-order-action="view" '+data("order-id",o.id)+'>'+I("flag")+esc(o.title)+'</button><ul>'+list+'</ul></div>';
  }).join("");
}
const combatKinds=new Set(["assault","defense","space","sabotage"]);
function currentPlanetGoal(p){
  const confirmed=o=>o.status==="active"&&!o.private&&!o.unpublished&&!o.scenarioDraft;
  const clean=value=>typeof value==="string"?value.trim():"";
  let objective="";
  for(const op of visibleFlights(p)){
    if(!confirmed(op)||!combatKinds.has(op.kind))continue;
    objective=clean(op.primaryGoal)||clean(p.stages?.[op.stage]?.name)||clean(op.title);
    if(objective)break;
  }
  if(!objective){
    const goals=(state().majorOrders||[]).filter(confirmed).flatMap(o=>Array.isArray(o.goals)?o.goals:[])
      .filter(g=>g.planet===p.id&&!g.met);
    const goal=goals.find(g=>g.required&&clean(g.label))||goals.find(g=>clean(g.label));
    objective=clean(goal?.label);
  }
  return '<div class="world-current-goal'+(objective?'':' is-empty')+'">'+I("target")
    +'<div><span>Текущая цель</span><strong>'+esc(objective||"Подтверждённой цели пока нет")+'</strong></div></div>';
}

function battleBrief(p){
  const battles=visibleFlights(p).filter(o=>o.status==="active"&&combatKinds.has(o.kind));
  const separate=(state().strategy?.groups||[]).some(g=>g.planet===p.id&&g.status==="active");
  return battles.length?'<section class="world-brief"><h4>Идут боевые действия</h4>'+flightLines(p,battles)+'</section>':separate?'<p class="line-hint">Отдельная наступательная операция в работе.</p>':'<p class="world-quiet">'+I("shield")+' '+(state().access?.admin||fullPreview()||p.owner===state().access?.side?'Нет известных активных боёв':'Нет подтверждённых сведений о текущих боях')+'</p>';
}
function objectRows(p,full){
  if(!p.stages?.length)return '<p class="line-hint">Нет разрешённых сведений об объектах.</p>';
  const objects=p.stages.map(x=>{
    const condition=x.destroyed?"Уничтожен":x.working===true?"Действует":x.working===false?"Работа остановлена":"Нет сведений о работе";
    return '<li><div><b>'+esc(x.name)+'</b>'+(full?'<small>'+esc(x.typeLabel||"Стратегический объект")+' · '+condition+'</small>':'')+(full&&x.lastReport?'<small>'+esc(dateFmt(x.lastReport.time))+' МСК · '+esc(x.lastReport.text)+'</small>':'')+'</div>'+controlBadge(x)+'</li>';
  }).join("");
  return '<ul class="world-objects">'+objects+'</ul>';
}
function detailContent(p){
  if(publicHq())return window.RimStart.publicDetail(p,publicHq().focus);
  if(!p)return "";
  const stock=state().logistics?.stocks?.[p.id];
  const garrison=(state().combat?.garrisons||[]).find(g=>g.planet===p.id);
  const defense=p.defenseTotal??p.defense;
  const numeral=["0","I","II","III","IV","V"];
  const observed=!state().access?.admin&&!fullPreview()&&p.defenseKnowledge?.observedAt&&!p.defenseKnowledge.own;
  const defenseValue=Number.isFinite(defense)?(numeral[defense]||String(defense))+(observed?" · по разведке":""):"Нет сведений";
  const stockValue=stock?.known&&Number.isFinite(stock.free)?stock.free.toLocaleString("ru-RU")+" ЕС":"Нет сведений";
  const garrisonValue=Number.isFinite(garrison?.health)?(garrison.health>0?"Размещён":"Боеспособных сил нет"):"Нет сведений";
  const flag=planetFlags(p);
  const facts=[["Оборона",defenseValue],["Свободный запас снабжения",stockValue],["Гарнизон",garrisonValue]];
  const transfer=write()&&mapMode==="map"&&(state().council?.transferOptions||[]).some(x=>x.origin===p.id);
  return '<div class="folio-head"><h2>Досье системы</h2>'+button("К карте","return-to-planet","map","btn-lite folio-back")+'</div>'
    +'<div class="folio-photo"><div id="planet-hero-art" class="art-canvas"></div></div><div class="folio-body">'
    +'<h3>'+esc(p.name)+'</h3><p class="folio-control">'+esc(p.controlLabel||"Принадлежность не подтверждена")+'</p>'
    +(flag?'<div class="cluster">'+flag+'</div>':"")
    +'<dl class="folio-facts">'+facts.map(([label,value])=>'<div><dt>'+esc(label)+'</dt><dd>'+esc(value)+'</dd></div>').join("")+'</dl>'
    +'<div class="folio-actions">'+button("Открыть досье","dossier","doc","btn-lite",data("id",p.id))+planetShopLink(p)
    +(transfer?button("Перебросить силы КНС","map-transfer-from","routes","btn-lite",data("id",p.id)):"")+'</div>'
    +'<label class="folio-picker" for="dossier-world">Досье другой системы</label><select id="dossier-world">'
    +planets().filter(planetFiltering).map(w=>'<option value="'+esc(w.id)+'"'+(w.id===p.id?' selected':'')+'>'+esc(w.name)+'</option>').join("")+'</select></div>';
}
function tacticalBrief(){
  const allowed=(state().operations||[]).filter(o=>!o.unpublished&&['active','published'].includes(o.status)&&getPlanet(o.planet));
  const when=o=>Date.parse(o.scheduledAt||o.scheduled||o.startAt||o.started||"")||Number.MAX_SAFE_INTEGER;
  const byTime=(a,b)=>when(a)-when(b);
  const op=allowed.filter(o=>o.status==="active").sort(byTime)[0]||allowed.filter(o=>o.status==="published").sort(byTime)[0];
  const p=(op&&getPlanet(op.planet))||planets().find(x=>x.id==="orto-plutonia")||planets()[0];
  const img=p&&Object.hasOwn(names,p.id)?'/static/art/'+p.id+'.webp':null;
  const heading=op?esc(op.title):"Системная война";
  const tagline=op?(op.primaryGoal&&op.primaryGoal!==op.title?op.primaryGoal:"Откройте брифинг операции."):"Выберите систему, чтобы увидеть её статус и текущую цель.";
  return '<section class="game-brief" aria-labelledby="game-brief-title">'
    +(img?'<img class="game-brief-art" src="'+esc(img)+'" alt="" fetchpriority="high">':'')+'<div class="game-brief-shade"></div>'
    +'<div class="game-brief-body"><p class="game-brief-kicker">'+I(op?"radio":"phase")+esc(op?(op.status==="active"?"Идёт операция":"Ближайшая операция"):"Штаб кампании")+'</p>'
    +'<h2 id="game-brief-title">'+heading+'</h2><p class="game-brief-desc">'+esc(tagline)+'</p>'
    +'<div class="game-brief-actions">'+(op?button("К брифингу","op","play","btn primary",data("id",op.id)):'<a class="btn primary" href="#map-view" data-act="focus-map">'+I("map")+'К карте</a>')
    +(op?button(p.name,"focus-world","globe","btn",data("id",p.id)):'<a class="btn" href="#ops">'+I("rocket")+'Операции</a>')+'</div></div></section>';
}
function hq(){if(!planets().length)return referenceView();const p=getPlanet(selected);if(!p||!planetFiltering(p))selected=null;const f=select("map-filter",[["all","Все системы"],["republic","Республика"],["cis","КНС"],["neutral","Независимые миры"],...(publicHq()?[]:[["front","Фронты"],["blocked","Без снабжения"],["weak","Слабая оборона"]])],filter).replace('<select ','<select class="select-compact" aria-label="Фильтр систем" ');const segment='<div class="seg">'+[["map","map","Карта"],["list","list","Список"]].map(([id,ic,title])=>'<button type="button" class="'+(mapMode===id?"on":"")+'" aria-pressed="'+(mapMode===id)+'" aria-label="'+title+'" title="'+title+'" data-act="map-mode" '+data("id",id)+'>'+I(ic)+'</button>').join("")+'</div>';
if(publicHq())return window.RimStart.publicMap(state(),selected?getPlanet(selected):null,mapMode,mapList,()=>f+segment,filter,planets().filter(planetFiltering).length);
const activeMission=window.RimStart.phase(state())==="active"&&state().operations?.some(o=>["active","published"].includes(o.status)&&getPlanet(o.planet));
const shown=planets().filter(planetFiltering).length;
const map='<section class="panel map-panel" id="map-area" tabindex="-1">'+
  '<div class="section-head"><div><h2>Карта сектора</h2><p class="sector-count">Показано миров: '+shown+' из '+planets().length+'</p></div><div class="head-tools">'+f+segment+'</div></div>'+
  '<div class="map-frame" id="map-view" tabindex="-1">'+(mapMode==="map"?'<div id="chart" class="map-body"></div>':mapList())+'</div>'+mapForceBrief()+'</section>';
const dossier='<aside class="panel detail" id="planet-detail" tabindex="-1">'+(selected?detailContent(getPlanet(selected)):
  '<div class="section-body"><h2>Досье системы</h2><p>'+esc(window.RimStart.filterMessage(filter,planets().filter(planetFiltering).length))+'</p>'+(filter!=="all"?button("Сбросить фильтр","map-reset"):"")+'</div>')+'</aside>';
return '<div class="layout sector-workspace">'+map+dossier+'</div><div class="desk-followup">'+(activeMission?tacticalBrief():"")+
  planStrip()+'<div class="sector-history">'+window.RimFieldwork.historyButton()+'</div>'+
  (moduleVisible("SW-10")?window.OuterOrders.panel(state(),write()&&!state().campaignInfo?.archived):"")+
  '<details class="panel game-campaign-data"><summary>'+I("signal")+'Состояние сектора и календарь</summary>'+stats()+
  '<p class="line-hint">Подтверждённое снабжение · '+planets().filter(x=>x.supplied).length+' из '+planets().length+' систем</p>'+
  window.RimCampaign.timeline(state())+'</details></div>';}
function flightPlan(extra=""){
  const group=currentGroup();
  const action=group&&planOperations()?button("Запланировать вылет","create-rotation","plus","btn primary"):"";
  const brief=group?'<div class="flight-plan-summary"><strong>'+esc(group.name)+'</strong>'
    +(group.members?.length?'<p>'+esc(group.members.join(" · "))+'</p>':"")
    +'<p class="line-hint">Дату, мир и цель сообщит опубликованный брифинг.</p></div>'
    :'<p class="line-hint">Очередь формирований недоступна.</p>';
  return titleBar("Очередь вылетов","rocket",extra,"Не назначенная операция")
    +section('<div class="flight-plan-content">'+brief+action+'</div>');
}
function planStrip(){
  return moduleVisible("SW-11")?'<section class="panel plan-strip">'+flightPlan(button("Все операции","go-ops","list","btn-lite"))+'</section>':"";
}
const tabs=(items,active,act)=>items.map(([v,t])=>button(t,act,"","tab-btn "+(v===active?"on":""),data("id",v)+' aria-pressed="'+(v===active)+'"')).join("");
function operations(){if(!moduleVisible("SW-11")&&opsTab==="plan")opsTab="actual";const tab=tabs([...(moduleVisible("SW-11")?[["plan","План вылетов"]]:[]),["actual","Журнал операций"]],opsTab,"ops-tab");
let content;
if(opsTab==="plan"){content='<section class="panel">'+flightPlan()+section(RimCampaign.rotationHelp(state(),planOperations()))+'</section>'}
if(opsTab==="actual"){const all=state().operations.filter(o=>opsFilter==="all"||o.status===opsFilter).slice().reverse();content=panel("Проведение операций","ops",(all.length?'<div class="terminal-op-grid">'+all.map(o=>'<article class="terminal-op-card"><div class="terminal-op-signal">'+glyph(kindIcon(o.kind))+statusTag(o.status)+'</div><h3>'+button(o.title,"op",kindIcon(o.kind),"tbtn",data("id",o.id))+'</h3><span class="terminal-op-world">'+I("globe")+esc(pname(o.planet))+'</span><div class="terminal-op-meta"><span>'+esc(gname(o.group))+'</span><span>Ход '+esc(o.turn??"—")+'</span></div></article>').join("")+'</div>':empty("В этой выборке пока нет вылетов.")),'<select class="select-compact" aria-label="Фильтр статуса" id="op-filter">'+opt([["all","Все статусы"],...Object.entries(statName).slice(0,5)],opsFilter)+'</select>')}
return '<div class="toolbar">'+tab+'</div>'+content;}
function forcesIntro(){
  return '<div class="intro forces-intro"><h1>'+headers.armies[0]+'</h1>'+button("Брифинг","brief","radio","btn btn-lite")+'</div>';
}
function armies(){
  const target=navigationFocus?.page==="armies"?navigationFocus.target:null;
  return window.RimForces.view(state(),{battles:()=>window.RimCombat.view(state()),reserve:reserveView,history:forcesHistory},target);
}
function forcesHistory(){
  const s=state(), rotation=s.rotation||{}, groups=s.groups||[];
  const queue=moduleVisible("SW-11")&&groups.length?panel("Очередь вылетов","armies",table(
    ["Группа","Специализация","Продолжительность","Очередь"], groups.map((g,i)=>tr([
      esc(g.name),esc(g.role),esc(g.duration),i===rotation.index?'<span class="tag v-purple">Следующая по очереди</span>':"Место "+(i+1)
    ]).replace('<tr>','<tr '+data("rotation-group",g.id)+'>'))),'<span class="tag">Круг '+esc(rotation.cycle)+'</span>'):"";
  return window.RimMilitary.view()+window.RimCampaign.formationRequests(s)+queue+
    (s.council?window.RimCouncil.autonomous(s):"")+window.RimStrategy.armies(s)+fronts()+window.RimCombat.guides(s);
}

function fronts(){
  const s=state(),active=planets().filter(p=>p.owner!=="republic"&&p.progress>0);
  const current=active.map(p=>tr([button(p.name,"dossier","globe","tbtn",data("id",p.id)),p.handedOver?"4-я армия":"5-я армия",esc(p.progress)+" / "+esc(p.stages.length),p.handedOver?"Передан":p.progress<2?"Формируется плацдарм":"Плацдарм занят"]));
  const history=(s.operations||[]).filter(o=>o.status==="done").slice().reverse().map(o=>tr([esc(o.turn),button(o.title,"op","","tbtn",data("id",o.id)),esc(gname(o.group)),esc(o.army)+"-я армия",esc(outcomes[o.outcome])]));
  return '<div class="gap-top">'+panel("Активные фронты","target",table(["Система","Командование","Этапы","Передача фронта"],current,"Высадок на оспариваемые миры ещё не было."))+'</div><div class="gap-top">'+panel("Вылеты формирований","rocket",table(["Ход","Операция","Группа","Командование","Итог"],history,"Завершённых вылетов пока нет."))+'</div>';
}
function reserveView(){
  const s=state(), entries=[];
  for(const [side,inventory] of Object.entries(s.inventory||{})){
    for(const [name,record] of Object.entries(inventory)){
      if(!record||!Object.values(record).some(value=>Number(value)>0))continue;
      entries.push(tr([sideTag(side),esc(s.assetNames?.[name]||name),esc(record.ready),esc(record.damaged),esc(record.repairing),esc(record.lost)]));
    }
  }
  const hasReady=window.RimFrontline.hasReadyReserve(s);
  const manage=write()&&!s.ended&&!s.campaignInfo?.archived;
  const action=manage?button("Учесть поступление","reserve","plus","btn-lite"):"";
  const deploy=manage&&s.frontline?.staff?'<button type="button" class="btn primary" data-front-act="deploy"'+(hasReady?'':' disabled aria-describedby="forces-reserve-status"')+'>Развернуть резерв</button>':"";
  const hint=hasReady?"Готовые единицы можно назначить на усиление после проверки места и доставки.":"Готового резерва пока нет. Он появится после подтверждённого поступления или восстановления доступных сил.";
  const body='<div class="forces-reserve-summary"><p id="forces-reserve-status">'+hint+'</p><div class="btn-row">'+deploy+
    (pageVisible("resources")?'<a class="btn btn-lite" href="#resources">Проверить снабжение</a>':'')+'</div></div>'+
    (entries.length?table(["Сторона","Имущество","В строю","Повреждено","В ремонте","Утрачено"],entries):"");
  return '<div id="reserve-list">'+panel("Дополнительные резервы","layers",body,action)+'</div>';
}
function economicsContext(){
  const s=state();
  const agreements=(s.agreements||[]).map(a=>tr([button(a.title,"op","","tbtn",data("id",a.id)),esc(pname(a.planet)),esc(a.start)+"–"+esc(a.end),s.turn.number>a.end?"Завершено":s.turn.number<a.start?"Ожидается":"Действует"]));
  const effects=(s.effects||[]).map(x=>tr([button(x.title,"op","","tbtn",data("id",x.id)),esc(pname(x.planet)),esc(x.turn),x.used?"Применён":"В резерве"]));
  return '<div class="gap-top">'+panel("Торговые соглашения","diplomatic",table(["Операция","Система","Ходы поставок","Состояние"],agreements,"Заключённых соглашений пока нет."))+'</div><div class="gap-top">'+panel("Бонусы вылетов","layers",table(["Основание","Система","Ход","Состояние"],effects,"Заработанные бонусы появятся после подтверждения вылета."))+'</div>';
}
function turnSummary(num){
  const s=state(),x=(s.summaries||[]).find(y=>String(y.turn)===String(num));
  if(!x){modal("Ход "+num,section('<div class="stack">'+(s.history||[]).filter(h=>String(h.turn)===String(num)).map(h=>'<p class="bodycopy">'+esc(h.text)+'</p>').join("")+'</div>'),"Журнал кампании");return}
  const worlds=Object.entries(x.worlds||{}).map(([id,p])=>tr([esc(pname(id)),sideTag(p.owner),esc(p.income??"Нет сведений")+" ОР",meter(p.stability,"v-purple")]));
  modal("Сводка хода "+num,'<div class="stack"><div class="cluster"><span class="tag v-purple">Редакция '+esc(x.rules)+'</span><span class="tag">'+esc(x.used)+' вылетов</span></div>'+Object.entries(x.treasury||{}).map(([side,amount])=>line("Казна · "+sideName(side),"<b>"+esc(amount)+" ОР</b>")).join("")+(x.rotation&&s.groups?.length?line("Следующая группа","<b>"+esc(s.groups[x.rotation.index]?.name)+"</b>"):"")+table(["Система","Контроль","Доход","Стабильность"],worlds)+(x.endings?.length?'<p class="note">'+esc(x.endings.join(" · "))+'</p>':"")+'</div>',"Закрытый стратегический ход");
}
function ledgerEntry(id){
  const s=state(),l=(s.ledger||[]).find(x=>x.id===id);if(!l)return;
  const op=getOp(l.ref), original=(s.ledger||[]).find(x=>x.id===l.ref), evt=(s.history||[]).find(x=>x.id===l.ref);
  const linked=op?button("Открыть вылет","op","rocket","btn-lite",data("id",op.id)):original?button("Исходная запись","ledger-entry","econ","btn-lite",data("id",original.id)):evt?'<p class="note">'+esc(evt.text)+'</p>':"";
  const canCorrect=write()&&["gm","owner"].includes(session.role)&&s.turn.status==="open";
  modal("Запись казны",'<div class="stack"><div class="cluster">'+sideTag(l.side)+'<span class="tag">Ход '+esc(l.turn)+'</span></div><h3>'+esc(l.reason)+'</h3>'+line("Изменение","<b>"+(l.amount>0?"+":"")+esc(l.amount)+" ОР</b>")+line("Остаток после записи","<b>"+esc(l.balance)+" ОР</b>")+'<div class="btn-row">'+button("Открыть ход","turn-summary","time","btn-lite",data("id",l.turn))+linked+(canCorrect?button("Внести поправку","ledger-correct","econ","btn accent",data("id",id)):"")+'</div></div>',"Движение ресурсов");
}
function correction(id){
  const l=state().ledger.find(x=>x.id===id);
  if(!l||!write()||!["owner","gm"].includes(session.role))return;
  const html='<input type="hidden" name="ref" value="'+esc(id)+'">'+field("Сторона","side",select("side",[["republic","Республика"],["cis","КНС"]],l.side))+field("Изменение остатка, ОР","amount",input("amount","","type=number min=-10000 max=10000 required"))+field("Основание поправки","reason",area("reason","","required maxlength=700"));
  modal("Поправка к записи",form(html,"Записать поправку","check","correction"),l.reason);
}
function membersBlock(group,chosen){
  const items=getGroup(group)?.members||[];
  return '<div class="cluster">'+items.map(m=>'<label class="check"><input type="checkbox" name="members" value="'+esc(m)+'" '+(!chosen||chosen.includes(m)?"checked":"")+'> '+esc(m)+'</label>').join("")+'</div>';
}

function economy(){const s=state(),sides=Object.keys(s.treasury||{}),ecoStats=sides.map(id=>metric("Казна · "+sideName(id),"coins",sideColor(id),s.treasury[id],"ОР",'<span class="s-meta-text">фактический остаток</span>')).join("")+Object.keys(s.income||{}).map(id=>metric("Доход · "+sideName(id),"econ",sideColor(id),s.income[id],"ОР",'<span class="s-meta-text">за общие 24 часа</span>')).join("");
const rows=planets().filter(p=>p.income!=null).map(p=>tr(['<button class="tbtn" data-act="dossier" '+data("id",p.id)+'>'+esc(p.name)+'</button>',sideTag(p.owner),esc(p.base??"Нет сведений")+" ОР",meter(p.stability,"v-purple"),'<span class="'+(p.supplied?"positive":p.supplied===false?"negative":"")+'">'+(p.supplied?"Снабжается":p.supplied===false?"Изолирована":"Нет сведений")+'</span>',"<b>"+esc(p.income)+" ОР</b>"]));
const ledger=(s.ledger||[]).slice().reverse().map(l=>tr([esc(l.turn),sideTag(l.side),button(l.reason||l.text,"ledger-entry","","tbtn",data("id",l.id)),'<b class="'+(l.amount>=0?"positive":"negative")+'">'+(l.amount>0?"+":"")+esc(l.amount)+" ОР</b>"]));
return '<div class="stats">'+ecoStats+'</div>'+panel("Доступные сведения о доходе планет","globe",table(["Система","Контроль","База","Стабильность","Снабжение","Доход"],rows))+'<div class="gap-top">'+panel("Движение ресурсов","econ",table(["Ход","Сторона","Основание","Сумма"],ledger,"Разрешённых записей о начислениях и расходах пока нет."),button("Маршруты снабжения","routes","routes","btn-lite"))+'</div>'+window.RimCampaign.features(s)+window.RimEngineering.render()+window.RimStrategy.economy(s)+economicsContext()}
const publicRules='<div class="stack bodycopy"><h3>Единый календарь</h3><p>Действия КНС обрабатываются каждые 12 часов, два батальона 4-й армии и существующий 5-й флот Республики — каждые 24 часа. Плановый вылет 5-й секториальной армии проходит каждые 48 часов, в очереди пяти групп. Общий доход начисляется один раз за 24 часа; первая обычная выплата — через сутки после T0.</p><h3>Контроль и сведения</h3><p>Все 14 миров входят в одну сеть. Соглашение сохраняет независимость нейтрального мира, завершённый силовой захват меняет владельца. Контроль объектов, работа инфраструктуры и снабжение учитываются отдельно. Чужая оборона известна по конкретному наблюдению, которое устаревает через 72 часа с его получения.</p><h3>Роли и самостоятельность</h3><p>Командиры Республики (RC) и КНС (KC) определяют действия своих сил. Бойцы Республики (RT) видят события и разведданные, открытые своей стороне. Бойцы КНС (KT) видят сведения КНС и могут голосовать за мелкие полевые покупки, предложенные командованием. Автономные батальоны 4-й армии и существующий 5-й флот Республики не принимают адресные приказы RC. Командование КНС доступно четырём назначенным Discord-аккаунтам.</p><h3>Силы и закупки</h3><p>Временное усиление действует 48 часов после фактического прибытия. Постоянное сохраняется до потери или вывода. Они используют общие слоты получателя. Разделение армии или флота даёт ровно две половины текущей мощности; до их фактического объединения усиление всей семьи запрещено. Мощность, резервы и слоты проверяются относительно одного общего предела.</p><h3>Магазины</h3><p>В командирских магазинах Республики и КНС командиры голосуют по планам закупок. Командир КНС также может предложить бойцам выбор из шести полевых расходников ценой 2–3 ОР. Он указывает варианты, получателя, бюджет и срок. Голос бойца совещательный. Окончательный выбор делает командир КНС. Средства списываются при подтверждении покупки.</p><h3>Победа в кампании</h3><p>Для победы одной стороне нужен одновременный полный военный контроль всех 14 миров, включая четыре исходно нейтральных. Если подтверждены встречные решающие результаты в один момент, кампания продолжается из текущего состояния до первого нового однозначного результата.</p><h3>Региональная операция</h3><p>Результаты меняют положение в данном театре войны. Поражение операции не означает закрытие RP-сервера или уничтожение Великой армии Республики.</p></div>';
function referenceView(){const r=state().reference||state();const tariffs=r.tariffs||{},tariffNames={...kinds,armor:"Бронетехника",air:"Авиационная поддержка",orbital:"Орбитальная поддержка"};return (!readable()?panel("Вход и доступ","lock",section('<p class="bodycopy">Игровые сведения доступны после входа и проверки стороны. На стороне Республики права командира дают роли High Command, Deputy Commander, Commander и General на Discord-сервере Rise of Republic. Остальные участники Республики входят как бойцы. Если учётная запись состоит в обоих Discord-серверах, администратор назначает одну игровую сторону.</p>')):"")+panel("Опубликованные правила","doc",section(publicRules),'<span class="tag">v'+esc(r.rulesVersion||state().rulesVersion)+'</span>')+'<div class="gap-top">'+panel("Общие тарифы","coins",table(["Действие","ОР"],Object.entries(tariffs).map(([k,v])=>tr([esc(tariffNames[k]||k),esc(v)]))))+'</div>'}

const journalGroups=[
 {id:"operations",label:"Операции",icon:"ops",kinds:["draft","briefing","operation","result"]},
 {id:"front",label:"Обстановка и разведка",icon:"radio",kinds:["front","world","intel","cis"]},
 {id:"supply",label:"Ресурсы и маршруты",icon:"routes",kinds:["purchase","asset","route","correction"]},
 {id:"calendar",label:"Ходы и итоги",icon:"time",kinds:["turn","ending"]},
];
const otherEvents={id:"other",label:"Другие события",icon:"journal"};
const journalGroup=entry=>journalGroups.find(group=>group.kinds.includes(entry.kind))||otherEvents;
function journalLog(s){
 const history=(s.history||[]).slice().reverse();
 const used=new Set(history.map(entry=>journalGroup(entry).id));
 if(journalFilter!=="all"&&!used.has(journalFilter))journalFilter="all";
 const choices=[["all","Все события"],...[...journalGroups,otherEvents].filter(group=>used.has(group.id)).map(group=>[group.id,group.label])];
 const control=used.size?'<select class="select-compact" id="journal-filter" aria-label="Тип события">'+opt(choices,journalFilter)+'</select>':"";
 const rows=history.filter(entry=>journalFilter==="all"||journalGroup(entry).id===journalFilter).map(entry=>{
  const group=journalGroup(entry);
  const report=entry.kind==="result"&&entry.report?'<details class="journal-report"><summary>Отчёт о вылете</summary><p>'+esc(entry.report)+'</p></details>':"";
  return '<li class="terminal-log-item"><span class="terminal-log-mark" aria-hidden="true">'+I(group.icon)+'</span><div><div class="terminal-log-meta"><span>'+group.label+'</span><span>Ход '+esc(entry.turn??"—")+'</span><time datetime="'+esc(entry.time)+'">'+esc(dateFmt(entry.time))+' МСК</time></div><p>'+esc(entry.text)+'</p>'+report+window.OuterOrders.journalOperation(entry,s,write()||fullPreview(),{button,data})+'</div></li>';
 });
 return panel("Хронология кампании","journal",rows.length?'<ol class="terminal-log">'+rows.join("")+'</ol>':empty("История начнётся с первого события кампании."),control);
}
function journal(){const s=state();let sub="";if(journalTab==="log")sub=journalLog(s);
if(journalTab==="summaries"){const rows=(s.summaries||[]).slice().reverse().map(x=>tr([button("Период "+x.turn,"turn-summary","time","tbtn",data("id",x.turn)),esc(x.used??"—"),Object.entries(x.treasury||{}).map(([side,amount])=>esc(sideName(side))+" · "+esc(amount)+" ОР").join("<br>"),esc(x.rules)]));sub=panel("Сводки завершённых периодов","journal",table(["Период","Вылетов","Разрешённые сведения о казне","Правила"],rows,"Первая сводка появится после завершения периода."))}
if(journalTab==="rules"){sub=panel("Опубликованные правила кампании","doc",section(publicRules),'<span class="tag v-purple">v'+esc(s.rulesVersion)+'</span>')}
if(journalTab==="intel"){const rec=(s.intelligence||[]).map(x=>tr([esc(x.turn),esc(pname(x.planet)),esc(x.text)]));sub=panel("Разведданные","radio",table(["Ход","Система","Сведения"],rec,"Раскрытых разведсведений пока нет."),(write()||fullPreview())?button(fullPreview()?"Читать решения КНС":"Выбрать действие КНС","cis","cis","btn-lite"):"")+window.RimStrategy.intel(s)}
return '<div class="toolbar">'+tabs([["log","Хронология"],["summaries","Сводки ходов"],["rules","Правила"],["intel","Разведка"]],journalTab,"journal-tab")+''+(window.RIM_OFFLINE||!session.username?'':'<span data-console-slot class="tail"></span>')+'</div>'+sub}
function dateFmt(v){if(!v)return "—";const d=new Date(v);return Number.isNaN(+d)?String(v):d.toLocaleString("ru-RU",{timeZone:"Europe/Moscow",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"})}
async function loginForm(){
  if(window.RIM_DEMO){const picker=document.getElementById("preview-role");picker?.scrollIntoView({block:"center"});picker?.focus({preventScroll:true});notify("Выберите роль в панели локальной демонстрации.");return}
  if(window.RIM_OFFLINE)return;
  const info=session||await fetchJSON("/api/state",{},null);
  if(info.discord?.enabled){
    const campaign=new URLSearchParams(location.search).get("campaign")||info.campaign||"sector";
    location.assign("/api/discord/start?"+new URLSearchParams({campaign}));return;
  }
  modal("Вход через Discord",window.OuterDiscord.login(info),"Discord");
}
function profile(){if(window.RIM_DEMO){modal("Демонстрационный профиль",'<p class="bodycopy">Это данные примера. Роль переключается в панели над сайтом. Настоящий аккаунт Discord не используется; сохранение и голосование отключены.</p>');return}modal("Профиль",'<div class="stack"><div class="bodycopy"><h3>'+esc(session.discord?.displayName||session.username)+'</h3></div><div><span data-console-slot></span></div>'+window.OuterDiscord.profile(session)+button("Выйти из аккаунта","logout","login","btn-lite")+'</div>')}
function briefing(){if(readable()||publicHq())modal("Брифинг кампании",window.RimStart.brief(session,pageVisible),publicHq()?"Штаб Республики":state().title||"Кампания")}

function worldLore(p){const l=p.lore;if(!l)return "";const links=(l.references||[]).filter(r=>r.url?.startsWith("https://")).map(r=>'<a href="'+esc(r.url)+'" target="_blank" rel="noopener noreferrer">'+esc(r.label)+'</a>').join('<br>');return '<details class="world-disclosure"><summary>Мир и логика операций · §33</summary><p class="bodycopy">'+esc(l.lore)+'</p><p class="bodycopy">'+esc(l.operationLogic)+'</p><p class="note">'+esc(l.sourceLimit||"Лор не выдаёт бесплатные установки и дополнительные бонусы.")+'</p><div class="line-hint">'+links+'</div></details>'}
function dossier(id){if(publicHq())return;
  const p=getPlanet(id);if(!p)return;
  const path=(p.supplyPath||[]).map(pname).join(" → ");
  const ops=visibleFlights(p),pidOps=new Set(ops.map(o=>o.id));
  const history=(state().history||[]).filter(x=>(state().access?.admin||fullPreview()||!x.private)&&(x.planetIds?.includes(id)||pidOps.has(x.ref)||x.ref===id)).slice().reverse();
  const intel=(state().intelligence||[]).filter(x=>x.planet===id).slice().reverse();
  const events=history.map(x=>'<div class="world-item"><span>'+esc(x.text)+'</span><small>'+esc(dateFmt(x.time))+' МСК · Ход '+esc(x.turn)+'</small></div>').join("");
  const updates=history[0]?.time;
  const visibleGroups=[
    ...((state().access?.admin||state().access?.republicCommander||fullPreview())?[["Черновики вылетов",ops.filter(o=>o.status==="draft")]]:[]),
    ["Запланированные вылеты",ops.filter(o=>o.status==="published")],
    ["Текущие вылеты",ops.filter(o=>o.status==="active")],
    ["Завершённые вылеты",ops.filter(o=>o.status==="done")],
    ["Отменённые вылеты",ops.filter(o=>o.status==="cancelled")]
  ];
  const flightGroups=visibleGroups.filter(([,os])=>os.length).map(([label,os])=>'<h4>'+label+'</h4>'+flightLines(p,os)).join("");
  const controls=write()?'<div class="btn-row">'+button("Опубликовать сводку","situation","radio","btn accent",data("id",id))+button("Параметры","planet-manage","panel","btn-lite",data("id",id))+button("Назначить вылет","create-planet","rocket","btn-lite",data("id",id))+'</div>':"";
  const details='<div class="data-lines">'+line("Принадлежность по учёту","<b>"+esc(sideName(p.owner))+"</b>")+line("Базовый / фактический доход","<b>"+esc(p.base??"Нет сведений")+" / "+esc(p.income??"Нет сведений")+" ОР</b>")+line("Стабильность",meter(p.stability,"v-purple"))+line("Маршрут снабжения","<b>"+esc(path||(p.supplied===true?"Есть путь к тылу":p.supplied===false?"Безопасного пути нет":"Нет разрешённых сведений"))+"</b>")+line("Планетарное преимущество","<b>"+(p.productionActive===true?"Доступно":p.productionActive===false?"Недоступно":"Нет разрешённых сведений")+"</b>")+'</div><p class="note">'+esc(p.bonus||"")+'</p>';
  const section=(label,body)=>'<details class="world-disclosure folio-section"><summary>'+esc(label)+'</summary><div>'+body+'</div></details>';
  const situation=battleBrief(p)+localOrders(p)+window.RimCouncil.planet(state(),p.id)+window.RimFrontline.planet(state(),p.id);
  const forces=systemFormations(p)+'<section><h3>Стратегические объекты</h3>'+objectRows(p,true)+'</section>'
    +window.RimStrategy.planet(state(),p.id)+window.RimCombat.planetDetails(p.id);
  const supplies=details+window.RimEngineering.planet(p.id)+window.RimResources.planet(p.id)+window.RimCampaign.planetFeatures(state(),p.id)+window.RimFieldwork.planet(state(),p.id);
  const historyContent=intel.map(x=>'<p>'+I("radio")+' Ход '+esc(x.turn)+' · '+esc(x.text)+'</p>').join("")+events;
  modal(p.name,'<div class="stack world-dossier" '+data("world",p.id)+'><div class="cluster">'+controlBadge(p)+planetFlags(p)+'</div>'+currentPlanetGoal(p)
    +(p.lastReport?'<p class="note">'+esc(p.lastReport.text)+'</p>':"")
    +'<div class="btn-row">'+planetShopLink(p)+(RimCommerce.reconShortcut?.(state(),p)||"")+'</div>'+controls
    +section("Обстановка",situation)+section("Силы и объекты",forces)+section("Снабжение и развитие",supplies)
    +section("Операции системы ("+ops.length+")",flightGroups||'<p class="line-hint">Опубликованных операций пока нет.</p>')
    +section("Сводки и история",historyContent||'<p class="line-hint">Изменений ещё не зафиксировано.</p>')
    +section("Сведения о системе",'<p class="bodycopy">'+esc(p.description)+'</p>'+worldLore(p))
    +(updates?'<small class="line-hint">Последняя запись · '+esc(dateFmt(updates))+' МСК</small>':"")+'</div>',"Досье системы");
}
function situationForm(id){
  const p=getPlanet(id);if(!p||!write())return;
  const statusOptions=[["auto","По подтверждённому учёту"],["contested","Оспариваемая территория"],["unheld","Не удерживается"],["unknown","Нет подтверждённых данных"]];
  modal("Публичная сводка",form('<input type="hidden" name="planet" value="'+esc(id)+'">'+field("Территория","subject",select("subject",[["","Вся планета"],...p.stages.map((x,i)=>[i,x.name])],""))+field("Статус для карты","control",select("control",statusOptions,p.reportedControl||"auto"))+field("Подтверждённые сведения для игроков","reason",area("reason","","required maxlength=700"))+'<p class="line-hint">При выборе «По подтверждённому учёту» карта использует результаты кампании. Смена владельца оформляется результатом вылета или подтверждением захвата.</p>',"Опубликовать","radio","situation"),p.name);
  $("#f-subject").addEventListener("change",e=>{
    const v=e.target.value;
    $("#f-control").value=(v===""?p:p.stages[Number(v)]).reportedControl||"auto";
  });
}
const operationUI=()=>({currentGroup,getPlanet,planets,selected,opt,select,button,data,form,field,input,area,membersBlock,combatKinds,kinds,findForm:()=>$("#form-create")});
function create(x={}){if(planOperations())window.OuterOrders.operationForm(x,false,operationUI())}
function editDraft(id){const o=getOp(id);if(planOperations()&&o?.status==="draft"&&o.canEditDraft&&!window.RIM_OFFLINE)window.OuterOrders.operationForm(o,true,operationUI())}
function opCard(id){const o=getOp(id);if(!o)return;let acts=planOperations()&&o.status==="draft"&&o.canEditDraft&&!window.RIM_OFFLINE?button("Редактировать черновик","op-edit","","btn accent",data("id",o.id)):"";if(manageOperation(o)){
if(write()&&o.status==="draft")acts+=button("Опубликовать брифинг","op-publish","radio","btn primary",data("id",o.id));if(o.status==="published"&&!o.costError)acts+=button("Начать вылет","op-start","play","btn primary",data("id",o.id));if(write()&&o.status==="active")acts+=button("Оформить результат","finish","check","btn primary",data("id",o.id));if(o.costError&&["draft","published"].includes(o.status))acts+=button("Убрать недоступный бонус","op-clear-bonus","refresh","btn accent",data("id",o.id));if((write()?["draft","published","active"]:["draft","published"]).includes(o.status))acts+=button("Отменить вылет","op-cancel","","btn-lite",data("id",o.id))}
modal(o.title,'<div class="stack">'+(o.costError?'<p class="errorbox" role="alert">'+esc(o.costError)+'</p>':'')+'<div class="cluster">'+statusTag(o.status)+'<span class="tag">'+esc(pname(o.planet))+'</span><span class="tag v-purple">'+esc(gname(o.group))+'</span></div><div class="bodycopy"><h3>Брифинг</h3><p>'+esc(o.briefing||"Брифинг ещё не заполнен.")+'</p></div>'+window.RimFrontline.planet(state(),o.planet)+'<div class="data-lines">'+line("Формирования","<b>"+esc(o.members?.join(", ")||gname(o.group))+"</b>")+line("Тип вылета","<b>"+esc(kinds[o.kind]||o.kind)+"</b>")+(o.primaryGoal?line("Главная цель","<b>"+esc(o.primaryGoal)+"</b>"):"")+(o.extraGoal?line("Дополнительная цель","<b>"+esc(o.extraGoal)+"</b>"):"")+line(o.status==="draft"||o.status==="published"?"Расчётная стоимость":"Стоимость","<b>"+esc(o.cost)+" ОР</b>")+line("Задача","<b>"+esc(o.stage==null?"Вспомогательная":getPlanet(o.planet)?.stages[o.stage]?.name)+"</b>")+line("Режим","<b>"+(o.emergency?"Внеочередной":"Штатный")+"</b>")+'</div>'+(o.report?'<div class="bodycopy"><h3>'+esc(outcomes[o.outcome]||o.outcome)+'</h3><p>'+esc(o.report)+'</p></div>':"")+'<div id="form-error" class="errorbox"></div><div class="btn-row">'+acts+'</div></div>',"Карточка вылета")}
let nextLossRow=0;
function lossFields(){
  const idx=String(++nextLossRow);
  const piece=(label,control)=>'<label class="field"><span>'+label+'</span>'+control+'</label>';
  const choose=(name,items,value)=>'<select data-loss="'+name+'">'+opt(items,value)+'</select>';
  return '<div class="loss-row pair" data-loss-row="'+idx+'">'+
    piece("Сторона",choose("side",[["republic","Республика"],["cis","КНС"]],"republic"))+
    piece("Имущество",choose("item",RimCampaign.inventoryOptions(state(),"republic"),"at-te"))+
    piece("Состояние",choose("status",[["damaged","Повреждено"],["lost","Утрачено"]],"damaged"))+
    piece("Количество",'<input data-loss="count" type="number" min="0" max="10000" value="0">')+
    button("Убрать строку","loss-remove","","btn-lite",data("id",idx))+'</div>';
}
function readLosses(form){
  return Array.from(form.querySelectorAll("[data-loss-row]")).map(row=>({
    side:row.querySelector('[data-loss="side"]').value,
    item:row.querySelector('[data-loss="item"]').value,
    status:row.querySelector('[data-loss="status"]').value,
    count:Number(row.querySelector('[data-loss="count"]').value)
  })).filter(x=>x.count>0);
}
function finish(id){const o=getOp(id);if(!o||!write())return;const html='<input type="hidden" name="id" value="'+esc(id)+'">'+field("Исход","outcome",select("outcome",Object.entries(outcomes),"success"))+field("Фактический результат","report",area("report","","required maxlength=4000"))+'<label class="check"><input type="checkbox" name="achieved" checked> Основная цель достигнута</label>'+(o.extraGoal?.trim()?'<label class="check"><input type="checkbox" name="additionalAchieved"> Дополнительная цель достигнута: '+esc(o.extraGoal)+'</label>':"")+(o.stage==null?'':'<label class="check"><input type="checkbox" name="destroyed"> Объект разрушен при захвате</label>')+(o.kind==="rescue"?field("Спасено единиц личного состава","rescued",input("rescued","1","type=number min=0 max=10000")):"")+(o.kind==="sabotage"?field("Объект для диверсии","object",select("object",[["","Не выбран"],...getPlanet(o.planet).stages.map((x,i)=>[i,x.name])],"")):"")+'<details><summary>Транспорт для эвакуации</summary>'+field("Фактически прибывший транспорт","evacCarrier",input("evacCarrier","","maxlength=160"))+field("Подтверждённое число мест","evacCapacity",input("evacCapacity","","type=number min=1 max=10000"))+'</details><details><summary>Учёт потерь</summary><div id="loss-rows">'+lossFields()+'</div>'+button("Добавить имущество","loss-add","plus","btn-lite")+'</details>' ;
modal("Результат вылета",form(html,"Проверить последствия","eye","finish"),o.title)}
function turn(){const s=state();if(!write())return;const open=s.turn.status==="open";const html='<div class="stack"><div class="cluster">'+statusTag(s.turn.status)+'<span class="tag">Ход '+esc(s.turn.number)+'</span></div><p class="bodycopy">'+(open?"Проведено вылетов: "+esc(s.turn.used)+" из 2. При закрытии будет записана сводка хода.":"При открытии хода доход будет начислен обеим сторонам.")+'</p><div class="data-lines">'+line("Доход Республики","<b>+"+esc(s.income.republic)+" ОР</b>")+line("Доход КНС","<b>+"+esc(s.income.cis)+" ОР</b>")+'</div><div id="form-error" class="errorbox"></div><div class="btn-row">'+button(open?"Закрыть ход":"Открыть ход",open?"close-turn":"open-turn",open?"check":"play","btn primary")+(open?button("Штаб КНС","cis","cis","btn-lite"):"")+'</div>'+((session.role==="owner"&&s.turn.status==="closed"&&!s.ended)?button("Завершение кампании","ending","flag","btn-lite"):"")+'</div>';modal("Стратегический ход",html)}
function cis(){if(fullPreview()){const rows=(state().initiative||[]).slice().reverse();modal("Читать решения КНС",'<div class="stack"><span class="tag v-purple">Только чтение · полный предпросмотр</span>'+table(["Ход","Решение","Система","Состояние"],rows.map(x=>tr([esc(x.turn),esc(x.title),esc(pname(x.planet)),esc(x.status==="suggested"?"Предложено":"Подтверждено")])),"Решения КНС ещё не внесены.")+'</div>',"Архив решений КНС");return}if(!write())return;const s=state(),rows=(s.initiative||[]).filter(i=>i.turn===s.turn.number).slice().reverse();const last=rows.find(x=>x.status==="suggested");modal("Выбрать действие КНС",'<div class="stack"><span class="tag v-red">'+I("lock")+' Закрытые сведения</span><p class="line-hint">Можно выбрать действие вручную или бросить d10. Бросок сохраняется как предложение; действие применяется после подтверждения.</p><div class="btn-row">'+button("Бросить d10","roll","dice","btn accent")+'</div>'+form(field("Решение КНС","roll",select("roll",s.initiativeOptions.map((n,i)=>[i+1,(i+1)+". "+n]),last?.roll||1))+field("Система","planet",select("planet",planets().map(p=>[p.id,p.name]),selected))+(last?'<div class="note">Выпало '+esc(last.roll)+': '+esc(last.title)+'</div><input type="hidden" name="id" value="'+esc(last.id)+'">':""),"Подтвердить решение","check","initiative")+(rows.length?'<h3>Решения этого хода</h3>'+rows.map(x=>'<div class="rule-row"><div><b>'+esc(x.title)+'</b><div class="line-hint">'+(x.status==="suggested"?"Предложено":"Подтверждено")+(x.planet?" · "+esc(pname(x.planet)):"")+'</div></div>'+(x.offensive&&!x.response?button("Ответить","cis-response","shield","btn-lite",data("id",x.id)):"")+'</div>').join(""):"")+'</div>',"Командование сепаратистов")}
function cisResponse(id){const x=state().initiative.find(i=>i.id===id);if(!x)return;modal("Ответ Республики",form('<input type="hidden" name="id" value="'+esc(id)+'">'+field("Решение","response",select("response",[["battle","Принять бой"],["reserve","Выделить резерв"],["concede","Уступить объект"]],"battle"))+field("Объект при уступке","stage",select("stage",getPlanet(x.planet).stages.map((o,i)=>[i,o.name]),0))+field("Вид резерва","item",select("item",RimCampaign.inventoryOptions(state(),"republic"),"infantry")),"Подтвердить ответ","check","cisresponse"),x.title)}
function planetManage(id){const p=getPlanet(id);if(!p||!write())return;
const pairs=[["set_defense","Оборона"],["set_stability","Стабильность"],["set_blockade","Блокада"],["set_object","Состояние объекта"],["set_transit","Коридор через систему"],["handover","Передать фронт 4-й армии"],["restore_planet","Восстановить инфраструктуру"],["confirm_cis_capture","Зафиксировать контроль КНС"]];
modal("Параметры системы",form('<input type="hidden" name="planet" value="'+esc(id)+'">'+field("Действие","worldAction",select("worldAction",pairs,"set_defense"))+'<div id="world-fields"></div>'+field("Основание","reason",input("reason","","maxlength=700")),"Применить","check","world"),p.name);worldFields()}
function worldFields(){const p=getPlanet($("#form-world [name=planet]").value),k=$("#f-worldAction").value;let h="";
if(["set_defense","set_stability"].includes(k))h=field("Значение","value",select("value",k==="set_defense"?[0,1,2,3]:[0,1,2,3,4],k==="set_defense"?p.defense:p.stability));
if(k==="set_blockade")h=field("Состояние","blocked",select("blocked",[["true","Установить блокаду"],["false","Снять блокаду"]],String(!p.blocked)));
if(k==="set_object")h=field("Объект","stage",select("stage",p.stages.map((x,i)=>[i,x.name]),0))+field("Состояние инфраструктуры","condition",select("condition",[["","Оставить текущее"],["working","Работает"],["stopped","Остановлен"],["destroyed","Уничтожен"]],""))+field("Владелец объекта","owner",select("owner",[["","Оставить текущего"],["republic","Республика"],["cis","КНС"]],""));
if(k==="set_transit")h=field("Коридор","side",select("side",[["","Закрыт"],["republic","Республика"],["cis","КНС"]],p.corridor||""));
if(k==="claim_bonus")h=field("Комплект","item",select("item",(p.id==="geonosis"?["heavy","engineerKit"]:["artillery","shield"]).map(k=>[k,state().assetNames[k]])));
if(k==="restore_planet")h='<p class="note">Ведущий подтверждает фактическое восстановление с учётом контроля и снабжения.</p>';
$("#world-fields").innerHTML='<div class="stack">'+h+'</div>'}
function routes(edit=false){window.RimStart.routeDesk(state(),pname,{modal,form,select,field,button,canEdit:write()},edit)}
function reserve(){const statuses=[["","Поступление"],["ready","В строю"],["damaged","Повреждено"],["lost","Утрачено"],["repairing","В ремонте"]];modal("Учёт резерва",form('<div class="pair">'+field("Сторона","side",select("side",[["republic","Республика"],["cis","КНС"]]))+field("Имущество","item",select("item",RimCampaign.inventoryOptions(state(),"republic")))+'</div><div class="pair">'+field("Откуда","from",select("from",statuses))+field("Куда","to",select("to",statuses.slice(1)))+'</div>'+field("Количество","count",input("count",1,"type=number min=1 max=10000 required"))+field("Основание","reason",input("reason","","required maxlength=500")),"Записать","check","reserve"),"Армии")}
function ending(){const options=[...state().endings,"Затяжная война"];modal("Завершение кампании",form(field("Итог закрытого хода","result",select("result",options))+field("Основание решения","reason",area("reason","","required maxlength=900")),"Завершить кампанию","flag","ending"))}
function search(){if(!readable()&&!publicHq())return;modal("Поиск по штабу",field("Планета, формирование, раздел или термин","query",input("query","","autocomplete=off placeholder=Орто-Плутония"))+'<div id="hits" style="margin-top:12px"></div>');results("");$("#f-query").focus()}
function searchKey(value){
  return String(value??"").normalize("NFKC").toLocaleLowerCase("ru").replace(/ё/g,"е").replace(/геонозис/g,"джеонозис").replace(/[^\p{L}\p{N}]+/gu," ").trim();
}
function searchMatches(q){
  const records=[...(window.RimStart?.searchRows(Object.entries(pages),pageVisible)||[]),...planets().map(p=>[p.name,"Планета",publicHq()?"public-world":"dossier",p.id]),...(pageVisible("ops")?state().operations||[]:[]).map(o=>[o.title,"Вылет","op",o.id])];
  if(pageVisible("armies")){
    records.push(...(state().formations?.units||[]).map(u=>[u.name,"Армия или флот","focus-formation",u.id]));
    if(moduleVisible("SW-11"))records.push(...(state().groups||[]).map(g=>[g.name,"Вылетная группа","focus-rotation",g.id]));
  }
  const key=searchKey(q),tokens=key?key.split(" "):[];
  return records.map(row=>({row,label:searchKey(row[0]),haystack:searchKey(row[0]+" "+row[1]+" "+(row[4]||""))}))
    .filter(x=>tokens.every(t=>x.haystack.includes(t)))
    .sort((a,b)=>{const rank=x=>x.label===key?0:x.label.startsWith(key)?1:x.label.includes(key)?2:3;return rank(a)-rank(b)})
    .slice(0,30).map(x=>x.row);
}
function results(q){
  const rows=searchMatches(q);
  $("#hits").innerHTML=rows.length?rows.map(([a,b,x,id])=>'<button type="button" class="search-hit" data-act="'+x+'" '+data("id",id)+'>'+I("search")+esc(a)+'<small>'+esc(b)+'</small></button>').join(""):empty("Совпадений не найдено.");
}
function previewDiff(pre,post){const rows=[],add=(label,a,b)=>{if(String(a)!==String(b))rows.push(tr([esc(label),esc(a),esc(b)]))};for(const side of ['republic','cis']){add("Казна · "+sideName(side),pre.treasury[side],post.treasury[side]);add("Доход · "+sideName(side),pre.income[side],post.income[side]);for(const [item,val] of Object.entries(pre.inventory?.[side]||{}))for(const [status,label] of Object.entries({ready:"в строю",damaged:"повреждено",lost:"утрачено",repairing:"в ремонте"})){add((pre.assetNames[item]||item)+" · "+label,val[status],post.inventory?.[side]?.[item]?.[status])}}
for(const p of post.planets){const o=pre.planets.find(v=>v.id===p.id);if(!o)continue;for(const [key,label] of Object.entries({owner:"контроль",defense:"оборона",stability:"стабильность",income:"доход",progress:"этапы",supplied:"снабжение"})){const val=(x)=>key==="owner"?sideName(x):typeof x==="boolean"?(x?"Есть":"Нет"):x;add(p.name+" · "+label,val(o[key]),val(p[key]))}p.stages.forEach((u,i)=>{add(p.name+" · "+u.name,sideName(o.stages[i].owner)+(o.stages[i].destroyed?" · уничтожен":o.stages[i].working?"":" · остановлен"),sideName(u.owner)+(u.destroyed?" · уничтожен":u.working?"":" · остановлен"))})}
add("Следующая группа",pre.groups[pre.rotation.index]?.name,post.groups[post.rotation.index]?.name);add("Событий за ход",pre.turn.used,post.turn.used);add("Действующих соглашений",pre.agreements?.length,post.agreements?.length);add("Записей эффектов",pre.effects?.length,post.effects?.length);return table(["Показатель","Было","Станет"],rows,"Изменится только протокол вылета.")}
async function formSubmit(e){const f=e.target;const formId=f.getAttribute("id")||"";if(!formId.startsWith("form-"))return;e.preventDefault();if(busy)return;const epoch=authEpoch,d=Object.fromEntries(new FormData(f));const op=formId.slice(5);try{
if(op==="situation"){await mutate({type:"set_situation",planet:d.planet,stage:d.subject===""?null:Number(d.subject),control:d.control,reason:d.reason},"Сводка опубликована.");return}
if(op==="create"){const {fixedRotation,draftVersion,...values}=d;
if(d.id&&draftVersion!==String(session.version)){msgInline("Данные обновились. Вернитесь в карточку и откройте черновик заново.");return}
if(fixedRotation&&d.group!==currentGroup()?.id){msgInline("Очередь изменилась. Откройте план следующего вылета заново.");return}
if(!d.title.trim()){msgInline("Укажите название операции.");return}
const a={...values,type:d.id?"edit_operation":"create_operation",emergency:d.emergency==="on",stage:d.stage?Number(d.stage):null,landingCorridor:d.landingCorridor||null};
if(!fixedRotation)a.members=new FormData(f).getAll("members");
if(await mutate(a,d.id?"Изменения черновика сохранены.":"Черновик вылета сохранён.")){if(d.id)opCard(d.id);else{opsTab="actual";navigate("ops")}}return}
if(op==="finish"){const action={type:"finish_operation",id:d.id,outcome:d.outcome,report:d.report,achieved:d.achieved==="on",additionalAchieved:d.additionalAchieved==="on",destroyed:d.destroyed==="on",losses:readLosses(f)};if(d.evacCarrier||d.evacCapacity)action.evacTransport={carrier:d.evacCarrier,capacity:Number(d.evacCapacity)};if(d.object!==undefined&&d.object!=="")action.object=Number(d.object);if(d.rescued!==undefined)action.rescued=Number(d.rescued);const d0=await fetchJSON("/api/preview",{method:"POST",headers:csrfHeaders(),body:JSON.stringify({action,version:session.version})});if(epoch!==authEpoch||authPending)return;if(!d0.state)throw new Error("Расчёт последствий недоступен.");const before=state(),original=f;pending={action,version:session.version,original};modal("Подтверждение результата",'<div class="stack"><p class="bodycopy">'+esc(d.report)+'</p>'+previewDiff(before,d0.state)+'<div id="form-error" class="errorbox"></div><div class="btn-row">'+button("Подтвердить результат","confirm-result","check","btn primary")+button("Вернуться к отчёту","back-result","","btn-lite")+'</div></div>');return}
let a;if(op==="initiative")a={...d,type:"confirm_initiative",roll:Number(d.roll)};if(op==="cisresponse")a={...d,type:"respond_initiative",stage:Number(d.stage)};if(op==="world"){a={...d,type:d.worldAction};delete a.worldAction;if("condition" in a){if(a.condition==="destroyed")a.destroyed=true;else if(a.condition)a.working=a.condition==="working"?"true":"false";delete a.condition}if("value" in a)a.value=Number(a.value);if("stage" in a)a.stage=Number(a.stage);for(const k of ["blocked","working"])if(k in a)a[k]=a[k]==="true";if(!a.owner)delete a.owner;if(a.side==="")a.side=null}
if(op==="route"){if(!d.edge||!["false","true"].includes(d.open))throw new Error("Выберите маршрут и действие.");const [p,q]=d.edge.split("|");a={type:"set_route",a:p,b:q,open:d.open==="true"}}
if(op==="reserve"){a={...d,type:"reserve",count:Number(d.count)};if(!a.from)delete a.from}
if(op==="correction")a={...d,type:"correction",amount:Number(d.amount)};if(op==="ending")a={...d,type:"end_campaign"};
if(a)await mutate(a);
}catch(err){if(epoch!==authEpoch||authPending)return;if(err.status===409){await refresh().catch(()=>{});conflictVersion=true}msgInline(err.message)}}
function onAction(e){if(window.RimEngineering.handle(e.target))return;const target=e.target.closest?.("[data-act]");if(!target)return;const a=target.dataset.act,id=target.dataset.id;const go=p=>{if($("#overlay").open)dismiss();navigate(p)};
const actions={dismiss,"confirm-map-transfer":submitMapTransfer,"map-transfer-from":()=>window.OuterMap?.openTransfer($("#chart"),id),search,login:loginForm,profile,logout:()=>auth("logout",{}),brief:briefing,
  "return-to-planet":returnToPlanetMap,"planet-shop":()=>openPlanetShop(id),
"map-reset":()=>{filter="all";render();$("#f-map-filter")?.focus()},"jump-section":()=>go(id),"public-world":()=>{if(publicHq()&&getPlanet(id)){dismiss();navigate("hq",{type:"public-world",id})}},glossary:()=>modal("Игровой термин",window.RimStart.term(id,state())),"focus-map":()=>window.RimStart.focusTarget($("#map-area")),"focus-world":()=>{selectPlanet(id);$("#planet-detail")?.scrollIntoView({block:"nearest"});},"go-ops":()=>go("ops"),"go-armies":()=>go("armies"),"focus-formation":()=>{dismiss();navigate("armies",{type:"formation",id})},"focus-rotation":()=>{dismiss();navigate("armies",{type:"rotation",id})},"map-mode":()=>{mapMode=id;render();document.querySelector('[data-act="map-mode"][aria-pressed="true"]')?.focus({preventScroll:true})},"select-planet":()=>selectPlanet(id),dossier:()=>dossier(id),situation:()=>situationForm(id),"ops-tab":()=>{opsTab=id;render()},"journal-tab":()=>{journalTab=id;render()},op:()=>opCard(id),"op-edit":()=>editDraft(id),create:()=>create(),"create-emergency":()=>create({emergency:true}),"create-planet":()=>create({planet:id}),"create-rotation":()=>create({rotation:true}),
"op-clear-bonus":()=>mutate({type:"set_operation_bonus",id,bonus:null},"Недоступный бонус снят. Стоимость пересчитана."),"op-publish":()=>mutate({type:"publish_operation",id},"Брифинг опубликован."),"op-start":()=>mutate({type:"start_operation",id},"Вылет начат."),"op-cancel":()=>modal("Отменить вылет?",'<div class="stack"><p class="bodycopy">'+esc(getOp(id)?.title)+'</p><div id="form-error" class="errorbox"></div><div class="btn-row">'+button("Отменить вылет","op-cancel-ok","","btn accent",data("id",id))+button("Вернуться","op","","btn-lite",data("id",id))+'</div></div>'),"op-cancel-ok":()=>mutate({type:"cancel_operation",id},"Вылет отменён."),finish:()=>finish(id),
"confirm-result":()=>{if(!pending||pending.version!==session.version){msgInline("Состояние изменилось. Вернитесь к отчёту и проверьте его ещё раз.");return}return mutate(pending.action,"Результат сохранён. Карта и очередь обновлены.")},"back-result":()=>{if(!pending)return;const {original,action}=pending;modal("Результат вылета","",getOp(action.id)?.title);$("#dialog-body").append(original);pending=null},
"loss-add":()=>{if($("#loss-rows").children.length<40)$("#loss-rows").insertAdjacentHTML("beforeend",lossFields())},"loss-remove":()=>target.closest("[data-loss-row]")?.remove(),"turn-summary":()=>turnSummary(id),"ledger-entry":()=>ledgerEntry(id),"ledger-correct":()=>correction(id),turn,"open-turn":()=>mutate({type:"open_turn"},"Стратегический ход открыт."),"close-turn":()=>mutate({type:"close_turn"},"Стратегический ход закрыт."),cis,roll:async()=>{if(await mutate({type:"roll_initiative"},"Бросок сохранён."))cis()},"cis-response":()=>cisResponse(id),"planet-manage":()=>planetManage(id),routes,"route-edit":()=>routes(true),reserve,ending,retry:()=>refresh().catch(err=>bootError(err))};
if(actions[a]){if(a==="focus-map")e.preventDefault();Promise.resolve().then(actions[a]).catch(err=>msgInline(err.message))}}
document.addEventListener("click",onAction);document.addEventListener("submit",formSubmit);
$(".skip").addEventListener("click",event=>{
  event.preventDefault();
  $("#content").focus();
});
document.addEventListener("change",e=>{const el=e.target;if(el.id==="f-map-filter"){filter=el.value;render();$("#f-map-filter")?.focus({preventScroll:true})}if(el.id==="journal-filter"){journalFilter=el.value;render();$("#journal-filter")?.focus({preventScroll:true})}if(el.id==="op-filter"){opsFilter=el.value;render()}const operation=el.closest("#form-create");if(operation&&["planet","group","kind","stage","army"].includes(el.name)){if(el.name==="group")$("#members-choices").innerHTML=membersBlock(el.value);window.OuterOrders.operationFields(operation,el.name,operationUI());}if(el.id==="f-emergency"){$("#emergency-reason").hidden=!el.checked;$("#f-reason").required=el.checked}if(el.id==="f-worldAction")worldFields();if(el.id==="f-outcome"&&$("#form-finish")){$("#form-finish [name=achieved]").checked=el.value==="success"}});
document.addEventListener("input",e=>{if(e.target.id==="f-query")results(e.target.value)});
window.addEventListener("hashchange",()=>{if($("#overlay").open)dismiss();render()});
$("#overlay").addEventListener("cancel",e=>{e.preventDefault();dismiss()});
$("#overlay").addEventListener("click",e=>{if(e.target===$("#overlay")){const b=$("#overlay").getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)dismiss()}});
function bootError(err){$("#content").innerHTML='<div class="panel section-body"><h1>Штаб недоступен</h1><p class="bodycopy">'+esc(err.message)+'</p><div class="gap-top">'+button("Повторить","retry","refresh","btn accent")+(err.status===403||err.status===401?button("Войти через Discord","login","login","btn primary"):"")+'</div></div>'}
window.OuterShell={refresh,accessKey,session:()=>session};
const toolsForViews={session:()=>session,selectedPlanet:()=>selected,submit:mutate,reload:refresh,modal,dismiss,dossier,render,esc,notify,auth,fetch:fetchJSON,accessKey};
RimAudit.connect(toolsForViews);
window.RimCouncil.connect(toolsForViews);
window.RimFrontline.connect(toolsForViews);
window.RimFieldwork.connect(toolsForViews);
window.RimStrategy.connect(toolsForViews);
window.RimAdmin.connect(toolsForViews);
window.RimCampaign.connect(toolsForViews);
window.RimCommerce.connect(toolsForViews);
window.RimCombat.connect(toolsForViews);
window.RimEngineering.init(toolsForViews);
window.RimMilitary.connect(toolsForViews);
window.RimForces.connect({...toolsForViews,pageVisible});
window.RimResources.init(toolsForViews);
window.OuterOrders.connect({state,write,modal,mutate,esc,notify,pname,gname,session:()=>session});
refresh().catch(()=>new Promise(r=>setTimeout(r,1500)).then(()=>refresh()).catch(bootError));
if(!window.RIM_OFFLINE)setInterval(async()=>{if(document.hidden||busy||!session)return;try{const d=await fetchJSON("/api/version");const expiredThreat=session.state.frontline?.threats.some(t=>t.status!=="resolved"&&!t.due&&Date.parse(t.deadline)<=Date.now());if(expiredThreat||d.version!==session.version||d.username!==session.username||d.access!==session.access){const changedAccess=d.access!==session.access||d.username!==session.username,oldRole=session.role;if(changedAccess&&$("#overlay").open)dismiss();await refresh();if(oldRole!==session.role&&$("#overlay").open)dismiss()}}catch{}},20000);
})();
