/* Convenience presets only: existing server actions remain authoritative. */
(()=>{
 "use strict";
 const missionTypes=Object.freeze({
  rescue:["Спасение","Организовать спасательную операцию"],
  diplomacy:["Переговоры","Установить контакт с местным руководством"],
  assault:["Штурм","Провести штурм"],
  recon:["Разведка","Уточнить обстановку и доложить"],
  defense:["Оборона","Удержать позицию и отразить нападение"],
  repair:["Восстановление","Оценить повреждения и приступить к восстановлению"],
  trade:["Торговый вылет","Согласовать торговую поставку"],
  other:["Особая задача",""],
  space:["Космическая операция","Выполнить задачу на орбите"],
  sabotage:["Диверсия","Провести диверсионную операцию"],
 });
 const orderKinds=Object.freeze({
  hold:"Удерживать позицию",move:"Перебросить соединение",prepare:"Подготовить соединение",
  attack:"Атаковать",support:"Поддержать союзные силы",supply:"Восстановить снабжение",recover:"Восстановить боеготовность"
 });
 const responses=Object.freeze({defend:"Удерживать позиции у объекта. Доложить при изменении обстановки.",
  support:"Запросить подкрепление. До его прибытия удерживать доступные позиции.",
  observe:"Уточнить обстановку и передать подтверждённые сведения.",
  withdraw:"Подготовить организованный отход. Выполнение оформить отдельно."});
 const combat=new Set(["assault","space","defense","sabotage"]);
 const clean=v=>typeof v==="string"?v.trim():"";
 const limited=(x,max)=>x.slice(0,max);
 const stageIndex=x=>x!==null&&x!==undefined&&x!==""&&Number.isInteger(Number(x))&&Number(x)>=0?Number(x):null;
 function mission(kind,p,stage,manual={}){
   const [label,goal]=Object.hasOwn(missionTypes,kind)?missionTypes[kind]:missionTypes.other;
   const name=clean(p?.name),i=stageIndex(stage),target=i===null?"":clean(p?.stages?.[i]?.name),place=[name,target].filter(Boolean).join(" · ");
   const custom=clean(manual.primaryGoal);
   const phrase=custom|| (goal?limited(place?goal+". Район: "+place+".":goal+".",300):"");
   return {title:clean(manual.title)||limited(place?label+" · "+place:label,180),primaryGoal:phrase,
    briefing:clean(manual.briefing)||(name&&phrase?limited("Район операции: "+name+". "+phrase,4000):""),
    requiresCustom:!phrase};
 }
 function operationStages(kind,p,group,isStaff,army){
   if(!combat.has(kind)&&!(group==="g3"&&kind==="other"))return [];
   return (p?.stages||[]).map((s,i)=>[i,(i+1)+". "+s.name]).filter(([i])=>kind==="defense"||String(isStaff?army:"5")===(i<2?"5":"4"));
 }
 function order(kind,planet,target){
   if(!Object.hasOwn(orderKinds,kind))return "";
   const title=orderKinds[kind],context=kind==="hold"?"":[clean(planet),clean(target)].filter(Boolean).join(" · ");
   return limited(title+(context?" · "+context:""),500);
 }
 function pollEnd(hours,until,now=Date.now()){
   const maximum=Date.parse(until),count=Number(hours);
   if(![1,3,6,12,24].includes(count)||!Number.isFinite(maximum)||maximum<=now)return null;
   return new Date(Math.min(maximum,now+count*3600000)).toISOString();
 }
 function routes(state,side,origin){
   if(!origin||!["cis","republic"].includes(side))return [];
   const worlds=new Map((state?.planets||[]).map(p=>[p.id,p]));
   const key=(a,b)=>[a,b].sort().join("|");
   const edges=new Set((state?.edges||[]).map(x=>key(...x)));
   const closed=new Set((state?.blockedEdges||[]).map(x=>key(...x)));
   const raw=[...(Array.isArray(state?.commerce?.routes)?state.commerce.routes:Object.values(state?.commerce?.routes||{}))];
   const out=new Map();
   for(const r of raw){
     const path=r.path||r.route;
     if(r.side!==side||r.available!==true||!Array.isArray(path)||path.length<2||path[0]!==origin||new Set(path).size!==path.length)continue;
     if(!path.every((id,i)=>worlds.has(id)&&(!i||!worlds.get(id).blocked&&edges.has(key(path[i-1],id))&&!closed.has(key(path[i-1],id)))))continue;
     const dest=worlds.get(path.at(-1)),owner=dest.owner||dest.control;
     if(owner!==side&&!(owner==="neutral"&&dest.transitSides?.includes(side)))continue;
     out.set(path.join(","),path.map(id=>worlds.get(id).name||id).join(" → "));
   }
   return [...out];
 }
 function routeNameOptions(scope,origin){
   return (scope?.planets||[]).filter(p=>p.id!==origin).map(p=>[p.id,p.name||p.id]);
 }
 function routeValue(fields,origin){
   if(fields.routeEnd&&origin){
     const result=[origin,...Array.from({length:12},(_,i)=>fields["via"+i]).filter(Boolean),fields.routeEnd];
     if(new Set(result).size!==result.length)throw new Error("Маршрут не должен дважды заходить в одну систему.");
     return result;
   }
   const raw=fields.routeTemplate||fields.route||"";
   const path=raw.split(",").map(x=>x.trim()).filter(Boolean);
   if(path.length<2)throw new Error("Выберите готовый маршрут или укажите место сбора.");
   return path;
 }
 function routeFields(scope,side,origin,previous,selector){
   const ready=routes(scope,side,origin);
   const options=routeNameOptions(scope,origin),worlds=new Map((scope?.planets||[]).map(p=>[p.id,p.name]));
   if(Array.isArray(previous)&&previous.length>=2&&previous[0]===origin&&previous.every(p=>worlds.has(p))){
     const k=previous.join(",");
     if(!ready.some(([id])=>id===k))ready.unshift([k,"Сохранённый: "+previous.map(p=>worlds.get(p)).join(" → ")]);
   }
   return (ready.length?selector("routeTemplate","Готовый маршрут",ready,previous?.join(",")||ready[0][0]):"")+
     '<details class="world-disclosure"'+(ready.length?'':' open')+'><summary>Выбрать другой путь</summary>'+
     selector("routeEnd","Место сбора",[["","Не выбрано"],...options],"")+
     '<details><summary>Указать промежуточные системы</summary><p class="line-hint">Укажите системы по порядку, без начальной точки и места сбора.</p>'+
     Array.from({length:12},(_,i)=>selector("via"+i,"Остановка "+(i+1),[["","Без остановки"],...options],"")).join("")+'</details>'+
     (ready.length?'<p class="line-hint">Если указать другое место сбора, готовый маршрут не используется.</p>':'')+'</details>';
 }
 window.RimCommander=Object.freeze({mission,operationStages,order,responses,pollEnd,routes,routeFields,routeValue});
})();

