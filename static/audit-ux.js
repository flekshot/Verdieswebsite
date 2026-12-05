/* Commander audit helpers: use only the authorized view already loaded. */
(() => {
"use strict";
const rows=x=>Array.isArray(x)?x:Object.values(x||{});
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const nf=new Intl.NumberFormat("ru-RU",{maximumFractionDigits:2});
const pl=new Intl.PluralRules("ru-RU");
const clock=new Intl.DateTimeFormat("ru-RU",{timeZone:"Europe/Moscow",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});
const number=n=>n==null||!Number.isFinite(Number(n))?"—":nf.format(Number(n));
const quantity=(n,words)=>number(n)+" "+words[({one:0,few:1})[pl.select(Number(n))]??2];
const date=(v)=>Number.isFinite(Date.parse(v))?clock.format(new Date(v))+" МСК":"";
const side=s=>s==="cis"?"КНС":"Республика";
function searchRows(s,allowed,now=Date.now()){
 const access=s.access||{},visible=r=>access.admin||r.side===access.side, out=[];
 if(!access.canReadCampaign)return out;
 const units=rows(s.council?.units),worlds=rows(s.planets), pn=id=>worlds.find(x=>x.id===id)?.name;
 const unit=id=>units.find(x=>x.id===id)||rows(s.formations?.units).find(x=>x.id===id);
 const routeName=ids=>rows(ids).map(pn).filter(Boolean).join(" → ");
 const deadline=v=>Date.parse(v)>now;
 if(allowed("council")){
  for(const p of rows(s.council?.polls))if(visible(p)&&!p.closed&&!p.retired&&deadline(p.end))
   out.push(["Голосование · "+(unit(p.unit)?.name||side(p.side)),"Направление · до "+date(p.end),"audit-council",p.id,"бюллетень военный совет"]);
 }
 if(allowed("armies")){
  const busy=new Set();
  for(const r of rows(s.combat?.retreats))if(visible(r)&&["blocked","retreat_blocked","ordered","loading","transit","interrupted"].includes(r.status)&&!busy.has(r.unit)){
   const u=unit(r.unit);if(!u||!visible(u))continue;busy.add(r.unit);
   const blocked=["blocked","retreat_blocked","interrupted"].includes(r.status);
   const reason=typeof r.blockedReason==="string"&&(s.combat?.canManage||r.blockedReason.startsWith("Не подтверждено время перелёта:"))?r.blockedReason:"";
   out.push([(blocked?"Отход заблокирован":"Действующий отход")+" · "+u.name,
    [routeName(r.plan?.route||r.route),reason].filter(Boolean).join(" · ")||"Открыть соединение","focus-formation",u.id,"приказ блокировка перелёт"]);
  }
  for(const u of units)if(visible(u)&&!busy.has(u.id)&&u.task)
   out.push(["Приказ · "+u.name,[pn(u.objective||u.planet),u.task].filter(Boolean).join(" · "),"focus-formation",u.id,"действующий приказ задача"]);
 }
 if(allowed("commerce")){
  for(const p of rows(s.commerce?.polls))if(visible(p)&&p.status==="voting"&&deadline(p.endsAt))
   out.push(["Голосование · закупка "+side(p.side),"До "+date(p.endsAt),"audit-purchase",p.id,"бюллетень магазин"]);
  for(const p of rows(s.commerce?.plans))if(visible(p)&&!["expired","withdrawn","cancelled","used"].includes(p.status)){
   const routes=(p.items||[]).map(x=>routeName([x.jobSpec?.planet||x.source,x.jobSpec?.target||x.target||x.planet])).filter(x=>x.includes(" → "));
   if(!routes.length)continue;
   const title=window.RimCommerce?.decisionPlanLabel?.(p)||p.title||"План закупки";
   out.push([title,routes.join("; ")+(p.total!=null?" · "+number(p.total)+" ОР":""),"audit-plan",p.id,"транспорт закупка план маршрут"]);
  }
 }
 if(allowed("resources")||allowed("commerce")){
  for(const r of rows(s.commerce?.routes))if(visible(r)&&pn(r.source)&&pn(r.destination))
   out.push(["Маршрут · "+pn(r.source)+" → "+pn(r.destination),(r.available?"Доступен":"Недоступен")+(r.durationHours!=null?" · "+quantity(r.durationHours,["час","часа","часов"]):""),"audit-route",r.id,"транспорт доставка снабжение"]);
 }
 return out;
}
function groupRouteEvents(events){
 const groups=[], indexed=new Map();
 for(const event of events){
  const cut=String(event.id).lastIndexOf("/");
  const isRoute=/^(Открыт|Перекрыт) маршрут .+ — .+$/.test(event.text||"");
  const key=cut>0&&isRoute?JSON.stringify([event.id.slice(0,cut),event.scope,event.at,event.text]):null;
  if(key&&indexed.has(key)){indexed.get(key).push(event);continue;}
  const group=[event];groups.push(group);if(key)indexed.set(key,group);
 }
 return groups;
}
let host,back;
const get=()=>host?.session()?.state||{};
const overlay=()=>document.getElementById("overlay");
function connect(api){
 host=api;
 const dialog=overlay();
 dialog.addEventListener("cancel",e=>{if(restore()){e.preventDefault();e.stopImmediatePropagation();}},true);
}
function frame(html,tag){
 const dialog=overlay();
 const prior=dialog?.open&&dialog.querySelector(".world-dossier");
 if(tag==="Досье системы"||tag==="Discord"){back=null;return html;}
 if(prior){
  const nodes=[...prior.querySelectorAll("button,summary")];
  const open=[...prior.querySelectorAll("details")].map(x=>x.open);
  back={id:prior.dataset.world,key:host?.accessKey(),scroll:dialog.scrollTop,open,focus:nodes.indexOf(document.activeElement)};
 }
 if(back&&back.key===host?.accessKey()){
  const world=rows(get().planets).find(p=>p.id===back.id);
  if(world)return '<p class="audit-dossier-back"><button type="button" class="btn-lite" data-audit-back>К досье: '+esc(world.name)+'</button></p>'+html;
 }
 return html;
}
function restore(){
 if(!back)return false;
 const snapshot=back;back=null;
 if(snapshot.key!==host?.accessKey()||!get().access?.canReadCampaign||!rows(get().planets).some(x=>x.id===snapshot.id))return false;
 host.dossier(snapshot.id);
 const d=overlay(), body=d.querySelector(".world-dossier");
 if(!body)return false;
 body.querySelectorAll("details").forEach((item,i)=>{if(snapshot.open[i])item.open=true;});
 body.querySelectorAll("button,summary")[snapshot.focus]?.focus({preventScroll:true});
 d.scrollTop=snapshot.scroll;
 return true;
}
document.addEventListener("click",e=>{
 const target=e.target.closest?.("[data-audit-back], [data-act^='audit-'], .modal-head [data-act='dismiss']");
 if(!target)return;
 if(target.hasAttribute("data-audit-back")||(e.isTrusted&&target.dataset.act==="dismiss")){
  if(restore()){e.preventDefault();e.stopImmediatePropagation();}
  return;
 }
 const s=get(), id=target.dataset.id, type=target.dataset.act;
 if(!s.access?.canReadCampaign)return;
 const allowed=p=>Array.from(document.querySelectorAll("#nav a")).some(a=>a.hash==="#"+p);
 const entry=searchRows(s,allowed).find(x=>x[2]===type&&x[3]===id);
 if(!entry)return;
 if(type==="audit-council")window.RimCouncil.openDecision(id);
 if(type==="audit-purchase")window.RimCommerce.openDecision(id);
 if(type==="audit-plan"&&(!window.RimCommerce.openPlan||window.RimCommerce.openPlan(id)===false))
  host.modal(entry[0],"<p>"+esc(entry[1])+"</p>", "Закупки");
 if(type==="audit-route")host.modal(entry[0],"<p>"+esc(entry[1])+"</p>", "Снабжение");
},true);
window.RimAudit={connect,frame,reset(){back=null;},searchRows,groupRouteEvents,number,quantity};
})();
