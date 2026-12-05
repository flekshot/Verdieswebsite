/* Three faction stores. Quotes, votes, spending and fulfilment remain distinct server operations. */
(() => {
  'use strict';
  let shell,shopId=null,cart=[],pending=null,identity=null,category='all';
  const carts=new Map(), categoriesByShop=new Map();
  const PLAN_LIMIT=3;
  let selectionKey=null, lastSelection=null, storedSelection=false;
  const itemFields=['scale','recipient','route','operation','target','asset','cargo','cargoComponent'];
  const selectionStorage=()=>window.RIM_DEMO?window.localStorage:window.sessionStorage;
  function readSelection(shops){
    const me=shell.session();
    cart=[];pending=null;category='all';shopId=null;carts.clear();categoriesByShop.clear();
    lastSelection=null;storedSelection=false;selectionKey=null;
    if(!live()||!me.username||!shops.length)return;
    const phase=window.RIM_DEMO?new URLSearchParams(location.search).get('preview_phase')||'active':'';
    selectionKey='rim.store-selection.v1/'+JSON.stringify([me.campaign,me.username,me.role,me.access,phase]);
    try{
      const saved=JSON.parse(selectionStorage().getItem(selectionKey));
      if(!saved||!Array.isArray(saved.stores))return;
      for(const shop of shops){
        const record=saved.stores.find(row=>row?.id===shop.id);
        if(!record)continue;
        if(typeof record.category==='string')categoriesByShop.set(shop.id,record.category);
        if(!shop.canPropose||!Array.isArray(record.items))continue;
        const items=[];
        for(const line of record.items.slice(0,PLAN_LIMIT)){
          if(!line||!shop.catalog.some(item=>item.id===line.sku))continue;
          const item={sku:line.sku,shop:shop.id,side:shop.side};
          for(const field of itemFields)if(typeof line[field]==='string')item[field]=line[field];
          if(Number.isInteger(line.stage))item.stage=line.stage;
          items.push(item);
        }
        carts.set(shop.id,items);
      }
      shopId=shops.find(shop=>shop.id===saved.shop)?.id||shops[0].id;
      cart=carts.get(shopId)||[];category=categoriesByShop.get(shopId)||'all';
    }catch{/* A blocked or obsolete browser store still allows an in-memory plan. */}
  }
  function rememberSelection(shops){
    if(!selectionKey)return;
    carts.set(shopId,cart);
    categoriesByShop.set(shopId,category);
    const stores=shops.map(shop=>({id:shop.id,category:categoriesByShop.get(shop.id)||'all',
      items:shop.canPropose?carts.get(shop.id)||[]:[]}));
    const value=JSON.stringify({shop:shopId,stores});
    if(value===lastSelection)return;
    try{
      selectionStorage().setItem(selectionKey,value);
      lastSelection=value;storedSelection=true;
    }catch{storedSelection=false;}
  }
  function clearSelection(){
    try{if(selectionKey)selectionStorage().removeItem(selectionKey);}catch{}
    shopId=null;cart=[];carts.clear();categoriesByShop.clear();pending=null;identity=null;category='all';
    selectionKey=null;lastSelection=null;storedSelection=false;
  }
  let timeSample, clockOffset=0, pollTimer=null;
  function serverNow(){
    const sample=model().now||state().cadence?.now;
    if(sample!==timeSample){
      timeSample=sample;
      const parsed=Date.parse(sample);
      clockOffset=Number.isFinite(parsed)?parsed-Date.now():0;
    }
    return Date.now()+clockOffset;
  }
  function msToClose(poll){
    const end=Date.parse(poll?.endsAt);
    return Number.isFinite(end)?end-serverNow():Infinity;
  }
  function closeLabel(ms){
    if(ms===Infinity)return 'Срок голосования не подтверждён.';
    if(ms<=0)return 'Срок истёк. Ведущий может подвести итог.';
    const seconds=Math.ceil(ms/1000), hours=Math.floor(seconds/3600), mins=Math.floor(seconds%3600/60);
    return 'До закрытия: '+(hours?hours+' ч ':'')+mins+' мин '+String(seconds%60).padStart(2,'0')+' с';
  }
  function refreshPollTimers(){
    const cards=[...document.querySelectorAll('[data-commerce-poll-timer]')];
    if(!cards.length){
      if(pollTimer!==null){clearInterval(pollTimer);pollTimer=null;}
      return;
    }
    const polls=rows(model().polls);
    for(const card of cards){
      const poll=polls.find(x=>x.id===card.dataset.commercePollTimer);
      const remaining=msToClose(poll), label=card.querySelector('[data-commerce-poll-countdown]');
      if(label)label.textContent=closeLabel(remaining);
      const close=card.querySelector('[data-commerce="close"]');
      if(close&&!close._closing)close.disabled=!staff()||poll?.status!=='voting'||remaining>0;
      if(poll?.status!=='voting'||remaining<=0)for(const vote of card.querySelectorAll('[data-commerce="vote"]'))vote.disabled=true;
    }
  }
  const positionCount=count=>count+' '+({one:'позиция',few:'позиции',many:'позиций'}[new Intl.PluralRules('ru').select(count)]||'позиции');
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state=()=>shell.session().state, model=()=>state().commerce||{};
  const live=()=>!window.RIM_OFFLINE;
  const votingStarted=()=>window.RimStart.phase(state())==='active';
  const staff=()=>Boolean(model().staff)&&live();
  const rows=x=>Array.isArray(x)?x:Object.values(x||{});
  const currentShop=()=>rows(model().shops).find(x=>x.id===shopId)||rows(model().shops)[0];
  const separatePurchase=id=>Boolean(window.RimResources?.isSku?.(id))||id.startsWith('structure_')||['infrastructure_restore','fleet_overhaul'].includes(id)||id.startsWith('military_');
  const sideName=x=>({republic:'Республика',cis:'КНС'}[x]||x||'—');
  const date=x=>window.RimCampaign.date(x);
  const utc=x=>x?new Date(x+(x.length===16?':00':'')+'+03:00').toISOString():null;
  const note=x=>'<p class="line-hint">'+esc(x)+'</p>';
  const names={B:'Отдельная группа / батальон',A:'Основная армия',F:'Флот'};
  const statuses={draft:'Черновик',voting:'Голосование',open:'Голосование открыто',closed:'Закрыто',accepted:'Принято',rejected:'Не принято',review:'Нужен пересмотр',needs_review:'Нужен пересмотр',confirmed:'Подтверждено к исполнению',created:'Создан',reserved:'Зарезервировано',paid:'Оплачен',prepared:'Подготовлен',transit:'В пути',delivered:'Доставлен',active:'Действует',completed:'Исполнен',used:'Использован',expired:'Срок истёк',lost:'Утрачен',cancelled:'Отменён',tie:'Повторное голосование',no_votes:'Нет голосов',quoted:'Заявка без оплаты',not_accepted:'Не принято',saved:'ОР сохранены',in_transit:'В пути',partially_delivered:'Доставлено частично',working:'Выполняются работы',paused:'Приостановлен',withdrawn:'Фактически выведен',deployed:'Развёрнут',waiting:'Ожидает условий',transferring:'Передаётся'};
  const categories={construction:'Постройка установок',installation_repair:'Ремонт установок',infrastructure:'Восстановление инфраструктуры',overhaul:'Доковый ремонт флота',military:'Военные задачи',repair:'Ремонт',agreement:'Соглашения',recon:'Разведка',sabotage:'Диверсии',stabilization:'Стабилизация',transport:'Перевозка усилений',supply:'Резерв снабжения',supply_logistics:'Транспорт и штабы снабжения',economy:'Развитие экономики планет',engineering_support:'Инженеры и резервное питание',repair_infrastructure:'Ремонтные хабы и доки',route_recon:'Разведка маршрута',base:'Основные покупки',group:'Отдельные группы',defense:'Оборона',intelligence:'Разведка и диверсии',support:'Боевая поддержка',diplomacy:'Соглашения',temporary:'Временные усиления',permanent:'Постоянные усиления',complex:'Комплексы',service:'Услуги',services:'Услуги',common:'Расходники',consumable:'Расходники',consumables:'Расходники'};
  const btn=(label,action,id='',attrs='')=>'<button type="button" class="btn-lite" data-commerce="'+esc(action)+'" data-id="'+esc(id)+'" '+attrs+'>'+esc(label)+'</button>';
  const input=(name,label,type='text',value='',extra='')=>'<label class="field"><span>'+esc(label)+'</span><input name="'+esc(name)+'" type="'+type+'" value="'+esc(value)+'" '+extra+'></label>';
  const area=(name,label,value='',extra='maxlength="2000"')=>'<label class="field"><span>'+esc(label)+'</span><textarea name="'+esc(name)+'" '+extra+'>'+esc(value)+'</textarea></label>';
  const select=(name,label,items,value='',extra='')=>'<label class="field"><span>'+esc(label)+'</span><select name="'+esc(name)+'" '+extra+'>'+items.map(([id,text,disabled])=>'<option value="'+esc(id)+'"'+(String(id)===String(value)?' selected':'')+(disabled===true?' disabled':'')+'>'+esc(text)+'</option>').join('')+'</select></label>';
  const checks=(name,label,items,chosen=[])=>'<fieldset><legend>'+esc(label)+'</legend><div class="commerce-checks">'+items.map(([id,text])=>'<label class="check"><input type="checkbox" name="'+esc(name)+'" value="'+esc(id)+'"'+(chosen.includes(id)?' checked':'')+'> '+esc(text)+'</label>').join('')+'</div></fieldset>';
  const check=(name,label)=>'<label class="check"><input type="checkbox" name="'+esc(name)+'"> '+esc(label)+'</label>';
  const tag=status=>'<span class="tag">'+esc(statuses[status]||status||'—')+'</span>';
  const panel=(name,body)=>'<section class="panel commerce-panel"><h2>'+esc(name)+'</h2>'+body+'</section>';
  const recipientLabel=(id, fallback)=>{
    const alternatives=[
      rows(model().recipients).find(x=>x.id===id)?.name,
      state().council?.units?.[id]?.name,
      rows(state().council?.units).find(x=>x.id===id)?.name,
      rows(state().formations?.units).find(x=>x.id===id)?.name,
      fallback
    ];
    return alternatives.find(name=>name&&name!==id)||id||'Не назначен';
  };
  const recordName=id=>rows(model().assets).find(x=>x.id===id)?.title||rows(state().planets).find(x=>x.id===id)?.name||recipientLabel(id);
  const titleOverrides={temp_air:'Временное авиакрыло',perm_air:'Закреплённое авиакрыло',
    perm_infantry:'Резервная рота в составе соединения',temp_armor:'Временная бронегруппа',
    perm_armor:'Бронерота в составе соединения',perm_artillery:'Артиллерийская батарея в составе соединения',
    temp_fourth:'Временное усиление двух батальонов 4-й армии',perm_fourth:'Постоянное усиление двух батальонов 4-й армии'};
  const shopTitle=item=>titleOverrides[item?.id]||item?.title||item?.id||'Покупка';
  const displayCategory=cat=>({recon:'intelligence',route_recon:'intelligence',sabotage:'intelligence',
    transport:'supply',supply_logistics:'supply',agreement:'diplomacy',stabilization:'diplomacy'}[cat]||cat);
  const categoryLabel=cat=>({intelligence:'Разведка и диверсии',supply:'Снабжение и перевозки',diplomacy:'Соглашения и стабилизация'}[cat]||categories[cat]||cat);
  const effects={
    recon:'После подтверждённой разведки даёт стороне разведснимок одной чужой планеты: состояние обороны и другие сведения по факту наблюдения. Снимок актуален 72 часа.',
    route_recon:'Даёт донесение только об обследованном маршруте. Не открывает сведения обо всей планете и не выдаёт право прохода.',
    sabotage:'Одна попытка вывести из строя подтверждённый действующий объект противника. Нарушение работы происходит только при подтверждённом успехе; захвата нет.',
    support_armor:'Добавляет бронеподразделение для одной назначенной операции. Поддержка вступает в действие после доставки; исход боя не гарантируется.',
    support_air:'Добавляет авиаподразделение для одной назначенной операции после доставки. Это не постоянное авиакрыло.',
    support_orbital:'Предоставляет орбитальную поддержку для одной назначенной операции после доставки. Для отдельных боёв она может быть закрыта, например городским щитом.',
    temp_fourth:'Каждый из двух батальонов 4-й армии получает по одному пехотному и бронеподразделению. Усиление действует 48 часов после прибытия.',
    perm_fourth:'Каждый из двух батальонов 4-й армии получает по одному пехотному и бронеподразделению. Они остаются в составе до потери или вывода.',
    agreement:'Переговоры с независимым миром на 72 часа. Соглашение сохраняет его независимость и не передаёт контроль над планетой.'
  };
  function explanation(item){
    return effects[item?.id]||item?.effect||'Сайт рассчитает цену, сроки и условия применения по выбранной цели.';
  }
  function operationChoices(side){
    const s=state(),legacy=[...(s.operations||[]),...(s.strategy?.groups||[])].filter(o=>(!side||(o.side||'republic')===side)&&!['draft','cancelled','done','resolved','completed','lost','closed'].includes(o.status));
    const contacts=rows(s.combat?.battles).filter(b=>b.status==='active'&&(!side||(b.participants||[]).some(p=>p.side===side)||(b.supports||[]).some(p=>p.side===side)||rows(s.combat?.garrisons).some(g=>g.side===side&&g.controlled&&g.allocations?.[b.id]?.health>0))).map(b=>({id:b.id,title:'Бой · '+recordName(b.planet)+' · '+(b.description||b.id)}));
    return [...legacy,...contacts].filter((o,i,all)=>all.findIndex(x=>x.id===o.id)===i).map(o=>[o.id,o.title||o.id]);
  }
  const sku=id=>rows(model().shops).flatMap(x=>x.catalog||[]).find(x=>x.id===id);
  const composition=x=>Object.entries(x||{}).map(([k,n])=>(state().assetNames?.[k]||k)+' × '+n).join(' · ')||'Состав для услуги не создаётся';
  function groupComposition(item){
    const tier=/^group_([123])$/.exec(item?.id||'')?.[1];
    const spec=tier&&state().strategy?.compositions?.[tier];
    if(!spec||!Object.keys(spec).length)return "";
    const labels={infantry:'Пехота',lightArmor:'Лёгкая бронетехника',armor:'Бронетехника',artillery:'Артиллерия',air:'Авиация',reserve:'Резерв'};
    return '<p class="commerce-group-spec"><strong>Состав по правилам:</strong> '+esc(Object.entries(spec).map(([k,n])=>(labels[k]||state().assetNames?.[k]||k)+' × '+n).join(' · '))+'</p>';
  }
  function purchaseTerms(item){
    return (item.slots>0?note('Слотов усиления: '+item.slots):'')+
      (item.requirements?.length?'<ul class="commerce-requirements">'+item.requirements.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>':'');
  }
  const hourCount=n=>n+' '+({one:'час',few:'часа',many:'часов',other:'часа'}[new Intl.PluralRules('ru').select(Number(n))]);
  const duration=x=>x.durationType==='temporary'?'Временное — '+hourCount(x.durationHours??48)+' после прибытия':x.durationType==='permanent'?'Постоянное — до потери или вывода':x.durationType==='reserve'?'После доставки: до 48 часов с момента разрыва снабжения':x.durationType==='service'?(x.durationHours==null?'Срок по подтверждённой смете':hourCount(x.durationHours)+' фактической работы'):x.durationHours?hourCount(x.durationHours):['consumable','single_use'].includes(x.durationType)?'Одно применение':x.durationType==='operation'?'Одна операция':x.durationType==='instant'?'Однократный результат':x.durationType||'Условия услуги';
  const json=x=>'<pre class="commerce-json">'+esc(JSON.stringify(x,null,2))+'</pre>';
  function form(title,kind,id,body,label,blocked=false){
    shell.modal(title,'<form class="fields" data-commerce-form="'+esc(kind)+'" data-id="'+esc(id)+'" data-version="'+esc(shell.session().version)+'" data-access="'+esc(shell.accessKey?.()||'')+'" data-shop="'+esc(currentShop()?.id||'')+'">'+body+'<div id="form-error" class="errorbox" role="alert"></div><button class="btn primary" type="submit"'+(blocked?' disabled':'')+'>'+esc(label||'Продолжить')+'</button></form>','Закупки и снабжение');
  }
  function prices(item,shop,scale){
    const p=item.prices||{};if(typeof p==='number')return p+' ОР';
    if(p[shop.side]!=null)return p[shop.side]+' ОР';
    if(p.flat!=null)return p.flat+' ОР';
    if(p.formula)return 'По подтверждённой смете';
    if(scale&&p[scale]!=null)return p[scale]+' ОР';
    return (item.scales||[]).filter(k=>p[k]!=null).map(k=>(names[k]||k)+' · '+p[k]+' ОР').join(' / ')||'Цена требует проверки';
  }
  function destinationLines(item,draft=false){
    const spec=item.jobSpec||{};
    if(item.sku==='supply_transport'&&spec.planet&&spec.target)
      return [['Маршрут снабжения',recordName(spec.planet)+' → '+recordName(spec.target)]];
    const lines=[];
    const recipient=item.recipient;
    const explicitWorld=item.planet||item.target||spec.planet;
    const unit=draft&&recipient&&rows(model().recipients).find(x=>x.id===recipient);
    const worlds=explicitWorld?[explicitWorld]:[...new Set(rows(item.components).map(c=>c.destination).filter(Boolean))];
    if(!worlds.length&&unit?.planet)worlds.push(unit.planet);
    if(recipient&&!worlds.includes(recipient))
      lines.push(['Получатель',recipient==='new_group'?'Новая отдельная группа':recordName(recipient)]);
    if(worlds.length)lines.push([worlds.length===1?'Планета':'Планеты',worlds.map(recordName).join(', ')]);
    if(item.asset&&item.asset!==recipient)lines.push(['Объект',recordName(item.asset)]);
    if(item.route&&!lines.length){
      const route=rows(model().routes).find(r=>r.id===item.route);
      lines.push(['Маршрут',route?.title||(route?.source&&route.destination?
        recordName(route.source)+' → '+recordName(route.destination):item.route)]);
    }
    return lines;
  }
  function destinationMarkup(lines){
    return lines.length?'<dl class="commerce-destination">'+lines.map(([label,value])=>
      '<div><dt>'+esc(label)+'</dt><dd>'+esc(value)+'</dd></div>').join('')+'</dl>':'';
  }
  function ledgerLine(item,product,price,priceLabel,{draft=false,action=''}={}){
    const title=draft?shopTitle(product):item.title||shopTitle(product);
    return '<div class="commerce-ledger-line" data-illustration-side="'+(item.side==='cis'?'cis':'republic')+'">'+
      '<div class="commerce-ledger-product">'+catalogArt(product)+'<div><strong>'+esc(title)+'</strong>'+
      (item.scale?'<small>'+esc(names[item.scale]||item.scale)+'</small>':'')+'</div></div>'+
      '<div class="commerce-ledger-destination">'+destinationMarkup(destinationLines(item,draft))+'</div>'+
      '<div class="commerce-ledger-price"><span>'+esc(priceLabel)+'</span><strong class="commerce-price">'+esc(price)+'</strong></div>'+action+'</div>';
  }
  function quoteCard(item,{logistics=false}={}){
    const inventory=row=>Object.keys(row.composition||{}).length?note(composition(row.composition)):'';
    const stats=row=>[row.slots>0?'Места: '+row.slots:'',row.powerDelta>0?'Усиление: +'+row.powerDelta:''].filter(Boolean).join(' · ');
    const components=(item.components||[]).map(c=>{
      const detail=(c.recipient&&c.recipient!==item.recipient?'<strong>'+esc(recordName(c.recipient))+'</strong>':'')+
        inventory(c)+(stats(c)?note(stats(c)):'')+
        (logistics&&c.route?note('Маршрут · '+(rows(model().routes).find(r=>r.id===c.route)?.title||c.route)+' · '+c.durationHours+' ч · транспорт '+c.transport):'');
      return detail?'<div class="commerce-component">'+detail+'</div>':'';
    }).join('');
    const operation=item.operation&&operationChoices(item.side).find(([id])=>id===item.operation)?.[1];
    const product=sku(item.sku)||{id:item.sku,category:item.category};
    return '<article class="commerce-quote-row">'+ledgerLine(item,product,(item.price??item.cost??'—')+' ОР','По смете')+'<div class="commerce-quote-details">'
      +((item.durationType||item.durationHours)?'<p class="commerce-duration">'+esc(duration(item))+'</p>':'')
      +inventory(item)+(stats(item)?note(stats(item)):'')
      +(item.sku==='supply_transport'&&item.jobSpec?.maintenanceAccepted===true?note('Обслуживание: 1 ОР авансом за каждые активные 24 часа, отдельно от цены покупки.'):'')
      +(operation?note('Операция: '+operation):'')+(item.discount?note('Скидка: '+item.discount.amount+' ОР'):'')+components
      +'</div></article>';
  }
  function budgetCard(budget){
    const lines=[
      note('Резерв: '+budget.amount+' ОР'),
      budget.startsAt&&budget.endsAt?note('Срок: '+date(budget.startsAt)+' – '+date(budget.endsAt)):'',
      budget.categories?.length?note('Что можно купить: '+budget.categories.map(c=>categories[c]||c).join(', ')):'',
      budget.recipients?.length?note('Для кого: '+budget.recipients.map(recordName).join(', ')):'',
      budget.perActorLimit!=null?note('На бойца: до '+budget.perActorLimit+' ОР'):'',
      ...(budget.packageLimits||[]).map(x=>note((sku(x.sku)?.title||'Усиление')+' · '+recordName(x.recipient)+' · до '+x.quantity+' шт. по '+x.maxPrice+' ОР'))
    ];
    return '<h3>Бюджет бойцов КНС</h3>'+lines.join('');
  }
  // Small, decorative holograms keyed by what the product does, not by its price.
  const shopIllustrations={
    cargo:'<path d="M37 24l16-9 17 9v17l-17 9-16-9zM37 24l16 9 17-9m-17 9v17m-8-30 17 9m-26 8-8 4 14 8 7-4"/>',
    shield:'<path d="M53 11l19 8v12c0 11-9 17-19 22-10-5-19-11-19-22V19zM53 18l12 5v8c0 6-5 11-12 15-7-4-12-9-12-15v-8z"/><path d="M49 32l3 3 6-7" fill="none"/>',
    freighter:'<path d="M22 26h38v-7h12l13 14v8H22zM61 26v15m5-16h5l6 7H66zM29 29h10v9H29zm14 0h10v9H43zM29 41v5h9l3-5m25 0 4 5h9v-5"/><path d="M14 30h8m-11 6h11" fill="none"/>',
    fighter:'<path d="M53 10l7 17 22 16v4l-25-8-4 11-4-11-25 8v-4l22-16zM53 18l3 11h-6zM44 33l-8 6m26-6 8 6"/>',
    cruiser:'<path d="M17 38l20-10h10l6-10h10l5 8h10l12 9-16 8H32zM37 34h40M43 39h25m-12-16h4m-29 14h3"/><path d="M14 33h12m-10 9h13" fill="none"/>',
    armor:'<path d="M24 37l8-8h8l4-9h17l6 7 17-3 1 4-20 5H46l-4 4h34l4 5-7 7H33l-9-7zM32 38h42m-28-12h13"/><circle cx="37" cy="43" r="3"/><circle cx="49" cy="43" r="3"/><circle cx="61" cy="43" r="3"/><circle cx="71" cy="43" r="2"/>',
    artillery:'<path d="M27 40h35l8 7H35zM40 40l8-14 12-1 18-14 3 4-21 17-8 1-5 7M28 48l9-4m30 0 9 5"/><circle cx="41" cy="44" r="4"/><circle cx="57" cy="44" r="4"/>',
    squad:'<path d="M47 22c0-10 15-10 15 0v9l-3 5H50l-3-5zM42 49v-7l9-5h7l9 5v7zM48 23h13m-11 0 2 5h6l2-5M31 38v-9c0-7 10-7 10 0v8l-5 4zm-4 9 2-6 5-2m33-2v-8c0-7 10-7 10 0v9l-4 3zm8 2 5 2 2 6"/>',
    radar:'<path d="M40 23l24 16c-7 7-19 6-25 0-5-5-5-11 1-16zM51 34l9-13m-6 23v6m-12 0h24"/><path d="M63 16a8 8 0 0 1 8 9m-7-15a15 15 0 0 1 14 15" fill="none"/><circle cx="60" cy="21" r="2"/>',
    power:'<path d="M43 18h20l5 8v19H37V26zM37 29h31m-24 16v5m17-5v5M54 23l-6 13h7l-4 6 10-11h-8l4-8z"/>',
    repair:'<path d="M37 44l15-15c-3-8 3-14 10-13l-4 6 4 4 7-4c1 7-5 13-13 11L41 49c-2 2-6-2-4-5zM30 33V19h14m18 27h14V32"/>',
    outpost:'<path d="M33 45h42M39 45V31l8-6 4 3V16h8v16l10-6v19zM49 45v-8h9v8m-15-9h2m17 0h3"/><path d="M55 15v-5m7 4 5-4m-20 4-5-4" fill="none"/>',
    upgrade:'<path d="M35 41l18-11 18 11-18 10zM35 34l18-11 18 11m-27-6 9-15 9 15m-9-15v20"/>',
    intel:'<path d="M31 31l22-14 22 14-22 14zM43 31a10 10 0 1 0 20 0 10 10 0 1 0-20 0z"/><circle cx="53" cy="31" r="3"/>',
    agreement:'<path d="M37 18h23l7 7v24H37zM59 18v8h8M43 27h10M43 33h16m-16 7h8m7 3 3 3 8-8"/>',
    economy:'<path d="M36 21v27h37M43 36h5v12h-5zM54 30h5v18h-5zM65 23h5v25h-5zM42 31l21-14m-7 0h7v7"/>'
  };
  const shopSubjects={
    base:'cargo', group:'squad', defense:'shield', military:'squad', support:'squad', stabilization:'shield',
    recon:'radar', route_recon:'radar', sabotage:'intel', intelligence:'intel',
    transport:'freighter', supply_logistics:'freighter', supply:'cargo',
    construction:'outpost', complex:'outpost', infrastructure:'outpost', agreement:'agreement', diplomacy:'agreement',
    engineering_support:'power', overhaul:'repair', repair:'repair', repair_infrastructure:'repair', installation_repair:'repair',
    service:'repair', services:'repair', economy:'economy', temporary:'upgrade', permanent:'upgrade'
  };
  // Pair the catalogue subject with the service performed on it.
  const productSymbols={
    recon:['intel','radar'],sabotage:['outpost','intel'],route_recon:['freighter','radar'],transport:['freighter','upgrade'],
    support_armor:['armor','squad'],support_air:['fighter','squad'],support_orbital:['cruiser','squad'],
    repair_light:['repair','squad'],repair_heavy:['armor','repair'],repair_ship:['cruiser','repair'],
    ammo:['cargo','squad'],energy:['power'],droid_repair:['repair','power'],engineering:['squad','repair'],
    relay:['radar','power'],evacuation:['freighter','squad'],stabilization:['outpost','agreement'],
    structure_position:['outpost','squad'],structure_artillery:['artillery','outpost'],structure_antiAir:['outpost','fighter'],
    structure_antiLanding:['outpost','cargo'],structure_shield:['outpost','shield'],
    structure_repair:['outpost','repair'],structure_rebuild:['outpost','upgrade'],infrastructure_restore:['repair','outpost'],
    fleet_overhaul:['cruiser','repair'],military_scorch:['outpost','intel'],military_strike:['fighter','intel'],
    supply_transport:['freighter','cargo'],supply_replace:['freighter','upgrade'],supply_repair:['freighter','repair'],
    supply_relocate:['outpost','freighter'],economy_repair:['economy','repair'],economy_rebuild:['economy','upgrade'],
    engineer_regiment:['repair','squad'],backup_power:['power','outpost'],repair_hub:['repair','outpost'],
    repair_dock:['outpost','repair'],reserve_army:['squad','outpost'],reserve_restore:['squad','repair'],
    formation_group:['squad'],formation_battalion:['squad','shield'],formation_army:['outpost','squad']
  };
  const equipmentSymbols={infantry:'squad',armor:'armor',artillery:'artillery',air:'fighter',antiAir:'radar',antiArmor:'artillery',
    escort:'cruiser',fourth:'squad',air_cover:'fighter'};
  function catalogArt(item){
    const pack=/^(temp|perm)_(.+)$/.exec(item.id);
    const tier=Number(/^(?:group_|defense_|economy_e)([123])$/.exec(item.id)?.[1]||0);
    const [type,badge]=productSymbols[item.id]||(pack?[equipmentSymbols[pack[2]]||'upgrade',pack[1]==='perm'?'upgrade':'radar']:[shopSubjects[item.category]||'cargo']);
    const inset=badge?'<g class="commerce-thumb-inset" transform="translate(55 25) scale(.53)">'+shopIllustrations[badge]+'</g>':'';
    const rank=tier?'<g class="commerce-thumb-rank">'+[0,1,2].slice(0,tier).map(i=>'<path d="M'+(79+5*i)+' 15v8"/>').join('')+'</g>':'';
    return '<svg class="commerce-thumb" data-illustration="'+type+'" viewBox="0 0 106 64" width="58" height="35" aria-hidden="true" focusable="false">'
      +'<path class="commerce-thumb-grid" d="M8 19V8h16m58 0h16v11M8 45v11h16m58 0h16V45M18 45h72M18 24h72M29 51l14-36m16 36 14-36"/><ellipse class="commerce-thumb-orbit" cx="53" cy="43" rx="33" ry="13"/>'
      +'<g class="commerce-thumb-object"'+(badge?' transform="translate(-9 0)"':'')+'>'+shopIllustrations[type]+'</g>'+inset+rank+'</svg>';
  }

  const formationShops = {
    group: {title:'Отдельная группа', detail:'Самостоятельный вылет или усиление существующей группы.', scale:'B'},
    battalion: {title:'Батальон', detail:'Временное и постоянное усиление для батальона.', scale:'B'},
    army: {title:'Основная армия', detail:'Усиление армии и комплексы для её батальонов.', scale:'A'}
  };
  function formationVariants(shop,kind){
    const scale=formationShops[kind]?.scale;
    if(!scale||shop.id==='cis_common')return [];
    return (shop.catalog||[]).filter(item=>
      kind==='group'&&item.category==='group'||
      ['temporary','permanent','complex'].includes(item.category)&&
      item.scales?.includes(scale)&&item.recipientKinds?.includes(kind));
  }
  function formationItem(shop,kind,id){
    const options=formationVariants(shop,kind), item=options.find(x=>x.id===id)||(!id&&options[0]);
    if(!item)return;
    const {title,scale}=formationShops[kind];
    const scoped=option=>option.category==='group'?option:{
      ...option, scales:[scale], recipientKinds:[kind],
      prices:option.prices?.[scale]!=null?{flat:option.prices[scale]}:option.prices
    };
    const picker=select('variant','Вариант закупки',options.map(x=>[x.id,shopTitle(x)+' · '+prices(scoped(x),shop)]),
      item.id,'data-commerce-formation="'+esc(kind)+'"');
    if(!shop.canPropose||!live()){
      const spec=item.compositionByScale?.[scale];
      shell.modal(title,picker+note(explanation(item))+groupComposition(item)+(spec?note(composition(spec)):'')+note(duration(item)),'Каталог подразделений');
      return;
    }
    itemForm(item.id,{item:scoped(item),picker,title});
  }

  function catalog(shop){
    const list=shop.catalog||[],cats=Array.from(new Set(list.map(x=>displayCategory(x.category))));
    if(category!=='all'&&!cats.includes(category))category='all';
    const chooser=select('commerceCategory','Категория',[['all','Весь каталог'],...cats.map(x=>[x,x==='group'?'Подразделения':categoryLabel(x)])],category,'data-commerce-category');
    const canDraft=live()&&(shop.canPropose||shop.canPurchase);
    const full=item=>shop.id!=='cis_common'&&cart.length>=PLAN_LIMIT&&!separatePurchase(item.id);
    const groupCards=[],grouped=new Set();
    if(shop.id!=='cis_common'&&['all','group'].includes(category)){
      for(const [kind,entry] of Object.entries(formationShops)){
        const variants=formationVariants(shop,kind);
        if(!variants.length)continue;
        variants.forEach(x=>grouped.add(x.id));
        groupCards.push('<article class="commerce-item commerce-formation" data-formation-shop="'+kind+'">'+
          '<div class="commerce-item-heading">'+catalogArt({id:'formation_'+kind,category:'group'})+'<h3>'+entry.title+'</h3></div><p>'+entry.detail+'</p>'+
          btn(canDraft&&cart.length>=PLAN_LIMIT?'План заполнен':canDraft?'Добавить в план':'Посмотреть варианты','formation',kind,
            canDraft&&cart.length>=PLAN_LIMIT?'disabled aria-describedby="commerce-limit-note"':'')+'</article>');
      }
    }
    const cards=list.filter(x=>!grouped.has(x.id)&&(category==='all'||displayCategory(x.category)===category)).map(item=>{
      const terms=purchaseTerms(item);
      const action=canDraft?btn(full(item)?'План заполнен':item.id.startsWith('military_')?'Проверить условия':shop.id==='cis_common'?'Подготовить заявку':'Добавить в план',
        'item',item.id,full(item)?'disabled aria-describedby="commerce-limit-note"':''):note(window.RIM_OFFLINE?'Справочный каталог. Изменения отключены.':'Покупка требует соответствующего права.');
      return '<article class="commerce-item" data-commerce-sku="'+esc(item.id)+'"><div class="commerce-item-top"><span class="tag v-purple">'+
        esc(categoryLabel(displayCategory(item.category)))+'</span><strong class="commerce-price">'+esc(prices(item,shop))+'</strong></div>'+
        '<div class="commerce-item-heading">'+catalogArt(item)+'<h3>'+esc(shopTitle(item))+'</h3></div><p class="commerce-duration">'+esc(duration(item))+'</p><p>'+esc(explanation(item))+'</p>'+
        (terms?'<details><summary>Условия закупки</summary>'+terms+'</details>':'')+
        (item.available===false?'<p class="commerce-block">'+esc(item.reason||'Не выполнены условия получения.')+'</p>':'')+action+'</article>';
    }).join('');
    const grid='<div class="commerce-catalog" data-illustration-side="'+(shop.side==='cis'?'cis':'republic')+'">';
    return chooser+(groupCards.length?'<h3 class="commerce-section-heading">Подразделения</h3>'+grid+groupCards.join('')+'</div>':'')+
      (cards?(groupCards.length?'<h3 class="commerce-section-heading">Прочие закупки</h3>':'')+grid+cards+'</div>':'');
  }
  function activeBudgets(){
    const m=model(),at=Date.parse(m.now)||Date.now();
    return rows(m.budgets).filter(b=>(b.side==='cis'||!b.side)&&b.status==='active'&&
       Date.parse(b.startsAt)<=at&&at<Date.parse(b.endsAt)&&Number(b.remaining)>0);
  }
  function commonAccess(shop){
    if(shop.id!=='cis_common')return "";
    const role=state().access?.gameRole,active=activeBudgets();
    if(role==='KT'&&!staff()){
      const vote=rows(state().governance?.polls).some(p=>p.canVote);
      return '<div class="commerce-budget" id="common-budget"><h3>Бюджет бойца</h3>'+
        note('Казна КНС не является личным балансом. Боец не оплачивает покупки напрямую.')+
        note(vote?'Опрос по полевым расходникам открыт. Голос ничего не списывает.':'Открытого опроса по полевым расходникам сейчас нет.')+
        (vote?'<a class="btn primary" href="#resources" data-start-jump="start-field-vote">Открыть опрос бойцов</a>':'')+'</div>';
    }
    const total=active.reduce((a,b)=>a+Number(b.remaining),0);
    return '<div class="commerce-budget" id="common-budget"><h3>Бюджет общего магазина</h3>'+
      (active.length?note('Общий остаток выделенных средств: '+total+' ОР. Доступность конкретной покупки зависит от получателя, категории и лимитов.'):
        note('Оплата недоступна: нет действующего утверждённого бюджета с остатком. Можно оставить заявку без оплаты.'))+
      '</div>';
  }
  function treasury(shop){
    const t=model().treasury?.[shop.side];if(!t)return '';
    return '<div class="commerce-treasury">'+[['Фактическая казна',t.total],['Отложено на заказы',t.reservedOrders],['Выделено бойцам',t.reservedBudget],['Доступно для нового решения',t.available]].map(([label,v])=>'<div><span>'+esc(label)+'</span><strong>'+esc(v??'—')+' ОР</strong></div>').join('')+'</div>';
  }
  function cartView(shop){
    if(!live()||!shop.canPropose||shop.id==='cis_common')return '';
    const content=cart.length?cart.map((item,index)=>{
      const product=shop.catalog.find(x=>x.id===item.sku)||{id:item.sku};
      const action=btn('Убрать','remove',index,'aria-label="Убрать из плана: '+esc(shopTitle(product))+'"');
      return '<div class="commerce-cart-row">'+ledgerLine(item,product,prices(product,shop,item.scale),'Базовая цена',{draft:true,action})+'</div>';
    }).join(''):note('Добавьте покупки. Итоговую цену сайт проверит перед сохранением.');
    const saved=cart.length?note(storedSelection?(window.RIM_DEMO?'Выбранные позиции сохранены в этом браузере для текущего примера.':'Выбранные позиции сохраняются в этой вкладке. Чтобы записать план в кампанию, проверьте смету и сохраните черновик.'):'Хранилище браузера недоступно. Выбор сохранится до обновления страницы.'):'';
    return '<section id="commerce-cart" class="panel commerce-panel" tabindex="-1"><h2>Закупочный план <span class="commerce-cart-count">'+cart.length+' / '+PLAN_LIMIT+'</span></h2><div class="commerce-cart-lines">'+content+'</div>'+saved+
      '<div class="btn-row">'+(cart.length?btn('Проверить цену и состав','quote-cart')+btn('Очистить план','clear-cart'):'')+(shop.side==='cis'?btn('Настроить бюджет бойцов','budget'):'')+'</div></section>';
  }
  function planBrief(shop){
    if(!live()||!shop.canPropose||shop.id==='cis_common')return '';
    const full=cart.length>=PLAN_LIMIT;
    return '<section class="panel commerce-plan-brief" aria-label="Подготовка закупочного плана"><div><h2>План закупки</h2><ol class="commerce-purchase-steps"><li'+(!cart.length?' aria-current="step"':'')+'>Выбрать покупки</li><li'+(cart.length?' aria-current="step"':'')+'>Проверить смету</li><li>Открыть голосование</li></ol><p id="commerce-limit-note">'+(full?'План заполнен. Уберите одну позицию, чтобы добавить другую.':'В план войдут до трёх позиций. Черновик и голосование не расходуют ОР.')+'</p></div><div class="commerce-plan-summary"><strong data-commerce-plan-count="'+cart.length+'" role="status" aria-live="polite">'+cart.length+' / '+PLAN_LIMIT+' позиций</strong>'+btn('К закупочному плану','cart-jump')+'</div></section>';
  }
  function planLabel(plan){
    const items=rows(plan.items);
    const world=id=>rows(state().planets).find(p=>p.id===id)?.name;
    const transportRoutes=items.filter(x=>x.sku==='supply_transport').flatMap(item=>{
      const from=world(item.jobSpec?.planet), to=world(item.jobSpec?.target);
      return from&&to?[{item,route:from+' → '+to}]:[];
    });
    if(!transportRoutes.length)return plan.title;
    if(items.length===1){
      const {item,route}=transportRoutes[0];
      return (item.title||sku(item.sku)?.title||'Собственный транспорт снабжения')+' · '+route;
    }
    const routes=[...new Set(transportRoutes.map(x=>x.route))];
    return plan.title+' · '+routes.join('; ');
  }
  function planChoices(plans){
    const text=plan=>planLabel(plan)+' · '+plan.total+' ОР';
    const isTransport=plan=>rows(plan.items).some(x=>x.sku==='supply_transport');
    const counts=new Map();
    const keys=plans.map(plan=>text(plan));
    keys.forEach(key=>counts.set(key,(counts.get(key)||0)+1));
    const pool=[...new Map([...rows(model().plans),...plans].map(plan=>[plan.id,plan])).values()];
    const byCreation=plan=>Number.isFinite(Date.parse(plan.createdAt))?Date.parse(plan.createdAt):Infinity;
    const rankByLabel=new Map();
    return plans.map((plan,index)=>{
      const label=keys[index];
      if(!isTransport(plan)||counts.get(label)<2)return [plan.id,label,''];
      const key=JSON.stringify([plan.side,label]);
      if(!rankByLabel.has(key)){
        // Rank within all authorized matching plans, not this picker order:
        // the same plan keeps its cue in a ballot and in a repeated vote.
        const ranked=pool.filter(x=>x.side===plan.side&&isTransport(x)&&text(x)===label)
          .sort((a,b)=>byCreation(a)-byCreation(b)||String(a.id).localeCompare(String(b.id)));
        rankByLabel.set(key,new Map(ranked.map((x,i)=>[x.id,i+1])));
      }
      const suffix=' · вариант '+rankByLabel.get(key).get(plan.id);
      return [plan.id,label+suffix,suffix];
    });
  }
  function planCard(plan,suffix=''){
    let controls=btn('Цена и состав','plan-view',plan.id);
    if(staff()&&plan.status==='draft'&&votingStarted())controls+=btn('Открыть голосование','poll-new',plan.id);
    if(staff()&&['accepted','approved'].includes(plan.status)){
      const spend=rows(plan.items).reduce((sum,line)=>sum+(line.price||0),0);
      const label=plan.payOnConfirmation&&spend?'Подтвердить и оплатить до '+spend+' ОР':plan.budget&&!spend?'Подтвердить выделение бюджета':'Подтвердить резерв заказа';
      controls+=btn(label,'confirm',plan.id);
    }
    const positions=rows(plan.items).map(item=>ledgerLine(item,sku(item.sku)||{id:item.sku,category:item.category},(item.price??'—')+' ОР','По смете')).join('');
    return '<article class="commerce-record"><div class="commerce-item-top"><h3>'+esc(planLabel(plan)+suffix)+'</h3>'+tag(plan.status)+'</div>'+note(sideName(plan.side)+' · '+date(plan.createdAt))+
      (positions?'<div class="commerce-plan-lines">'+positions+'</div>':'')+
      '<strong>Итого · '+esc(plan.total??'—')+' ОР</strong>'+note(positionCount((plan.items||[]).length)+(plan.budget?' · бюджет бойцов '+plan.budget.amount+' ОР':''))+
      (plan.status==='needs_review'&&plan.reason?note(plan.reason):'')+'<div class="btn-row">'+controls+'</div></article>';
  }
  function pollCard(poll){
    const plans=(poll.plans||[]).map(id=>typeof id==='string'?rows(model().plans).find(x=>x.id===id):id).filter(Boolean);
    const options=[...planChoices(plans),['save','Сохранить ОР / ничего не покупать']];
    const winner=plans.find(x=>x.id===poll.winner);
    const voting=poll.status==='voting', closesIn=msToClose(poll);
    if(voting && pollTimer===null)pollTimer=setInterval(refreshPollTimers,1000);
    const votingHelp=!live()?'Личный голос недоступен без связи с сервером.':
      !voting?'Личный голос недоступен: голосование завершено или не открыто.':
      closesIn<=0?'Личный голос недоступен: срок истёк. Итог подводит ведущий.':
      closesIn===Infinity?'Срок закрытия не подтверждён сервером.':
      !poll.canVote?'Личный голос недоступен: голосуют только командиры этой стороны. Роль ведущего сама по себе не даёт права голосовать.':'';
    const choices=options.map(([id,title])=>'<div class="commerce-ballot-option"><div><strong>'+esc(title)+'</strong>'+note('Голосов · '+(poll.counts?.[id]??0)+(poll.ownVote===id?' · ваш выбор':''))+'</div>'+(live()&&poll.canVote&&voting&&closesIn>0&&Number.isFinite(closesIn)?btn(poll.ownVote===id?'Выбрано':'Голосовать','vote',poll.id,'data-plan="'+esc(id)+'"'):'')+(id==='save'?'':btn('Цена и состав','plan-view',id,'data-poll="'+esc(poll.id)+'"'))+'</div>').join('');
    const controls=staff()&&voting?btn('Подвести итог','close',poll.id,closesIn>0?'disabled':''):staff()&&poll.status==='tie'?btn('Повторное голосование лидеров','repeat',poll.id):'';
    return '<article class="commerce-record"'+(voting?' data-commerce-poll-timer="'+esc(poll.id)+'"':'')+'><div class="commerce-item-top"><h3>Закупочное голосование</h3>'+tag(poll.status)+'</div>'+note(sideName(poll.side)+' · до '+date(poll.endsAt))+(voting?'<p class="line-hint" data-commerce-poll-countdown>'+esc(closeLabel(closesIn))+'</p>':'')+(votingHelp?note(votingHelp):'')+choices+(poll.winner?note('Результат · '+(poll.winner==='save'?'Сохранить ОР':winner?planLabel(winner)+(options.find(([id])=>id===winner.id)?.[2]||''):poll.winner)):'')+'<div class="btn-row">'+controls+'</div></article>';
  }
  function openPlan(id,pollId){
    if(!shell||!shell.accessKey?.()||typeof id!=='string')return false;
    const poll=rows(model().polls).find(x=>x.id===pollId);
    const ballot=poll?rows(poll.plans).map(x=>typeof x==='string'?rows(model().plans).find(p=>p.id===x):x).filter(Boolean):null;
    const p=(ballot||rows(model().plans)).find(x=>x.id===id);
    if(!p||!rows(model().shops).some(x=>x.side===p.side&&x.id!=='cis_common'))return false;
    const comparison=ballot||rows(model().plans).filter(x=>x.side===p.side);
    const labels=planChoices(comparison), suffix=labels.find(([id])=>id===p.id)?.[2]||'';
    const similar=suffix?comparison.filter(x=>x.id!==p.id&&x.total===p.total&&planLabel(x)===planLabel(p)):[];
    const compare=similar.length?'<div class="btn-row">'+similar.map(x=>btn('Сравнить '+(labels.find(([id])=>id===x.id)?.[2]||'план').replace(/^ · /,''),'plan-view',x.id,poll?'data-poll="'+esc(poll.id)+'"':'')).join('')+'</div>':'';
    shell.modal(planLabel(p)+suffix,'<div class="stack">'+tag(p.status)+rows(p.items).map(item=>quoteCard(item,{logistics:true})).join('')+
      (p.budget?budgetCard(p.budget):'')+note('Итого · '+p.total+' ОР')+compare+(poll?btn('Вернуться к голосованию','decision-back',poll.id):'')+'</div>','Закупочный план');
    return true;
  }
  function openDecision(id){
    if(!shell||!live()||!shell.accessKey?.()||typeof id!=='string')return false;
    const poll=rows(model().polls).find(x=>x.id===id);
    if(!poll)return false;
    shell.modal('Закупочное голосование',pollCard(poll)+'<div id="form-error" class="errorbox" role="alert"></div>','Решение командования');
    return true;
  }
  function reconOffers(s,id){
    if(!live()||!id)return [];
    const planet=rows(s?.planets).find(p=>p.id===id);
    if(!planet)return [];
    return rows(s?.commerce?.shops).flatMap(shop=>{
      if(!shop.canPropose||shop.id==='cis_common'||planet.owner===shop.side)return [];
      const item=rows(shop.catalog).find(x=>x.id==='recon'&&x.category==='recon');
      return item?[{shop,item}]:[];
    });
  }
  function reconShortcut(s,planet){
    const id=typeof planet==='string'?planet:planet?.id, offers=reconOffers(s,id);
    if(!offers.length)return '';
    const name=rows(s?.planets).find(p=>p.id===id)?.name;
    return '<div data-commerce-recon><div class="btn-row">'+offers.map(({shop,item})=>btn('Разведка · '+(name||'планета')+
      (offers.length>1?' · '+sideName(shop.side):'')+' · '+prices(item,shop),'recon-shortcut',id,
      'data-shop="'+esc(shop.id)+'" title="Базовая цена. Нажмите, чтобы проверить точную смету без списания."')).join('')+
      '</div><p class="line-hint">Указана базовая цена. Нажатие проверит точную смету без списания ОР.</p>'+
      '<div class="errorbox" data-commerce-recon-status role="status"></div></div>';
  }
  function orderCard(order){
    const labels={pay:'Оплатить заказ',prepare:'Подготовить',dispatch:'Отправить',arrive:'Подтвердить прибытие',use:'Применить по задаче',complete:'Зафиксировать результат',loss:'Зафиксировать утрату',cancel:'Отменить с причиной',withdraw:'Подтвердить реальный вывод',battle_start:'Назначить на бой',battle_end:'Завершить участие в бою',transfer:'Передать другому получателю',transfer_arrive:'Подтвердить передачу',supply_start:'Включить доставленный резерв',supply_restore:'Подтвердить основное снабжение',resume:'Возобновить работы'};
    const actions=live()?(order.actions||[]).map(a=>String(a).replace(/^commerce_/,'')):[];
    return '<article class="commerce-record" data-commerce-order="'+esc(order.id)+'"><div class="commerce-item-top"><h3>'+esc(order.title||sku(order.sku)?.title||order.sku)+'</h3>'+tag(order.status)+'</div><p class="commerce-duration">'+esc(duration(order))+'</p>'+note('Получатель · '+recordName(order.recipient))+'<strong>'+esc(order.price??'—')+' ОР</strong>'+note('Прибытие · '+date(order.arrivedAt)+(order.expiresAt?' · срок до '+date(order.expiresAt):''))+(order.reason?note(order.reason):'')+(order.components?.length?'<details><summary>Части поставки · '+order.components.length+'</summary>'+order.components.map(c=>'<div class="commerce-component"><strong>'+esc(recordName(c.recipient||c.id))+'</strong>'+note((statuses[c.status]||c.status||'Ожидает')+' · прибытие '+date(c.arrivedAt)+(c.expiresAt?' · до '+date(c.expiresAt):''))+'</div>').join('')+'</details>':'')+'<div class="btn-row">'+btn('Карточка заказа','order-view',order.id)+actions.map(a=>btn(labels[a]||a,'order-'+a,order.id)).join('')+'</div></article>';
  }
  function view(s){
    const key=shell.accessKey?.(),d=s.commerce||{},shops=rows(d.shops);
    if(identity!==key){readSelection(shops);identity=key;}
    if(!shops.length)return panel('Магазины',note('У текущей учётной записи нет доступа к магазинам.'));
    const shop=currentShop();shopId=shop.id;
    const contents=catalog(shop);
    rememberSelection(shops);
    const world=rows(s.planets).find(p=>p.id===shell.selectedPlanet?.());
    const mapLink=world?'<a class="commerce-map-link" href="#hq" data-start-jump="planet-detail">На карте · '+esc(world.name)+'</a>':'';
    const tabs='<div class="btn-row commerce-tabs">'+shops.map(x=>btn(x.title,'shop',x.id,'aria-pressed="'+(x.id===shopId)+'"')).join('')+mapLink+'</div>';
    const plans=rows(d.plans).filter(p=>p.side===shop.side),polls=rows(d.polls).filter(p=>p.side===shop.side),orders=rows(d.orders).filter(o=>o.side===shop.side&&(shop.id!=='cis_common'||o.shop==='cis_common'||o.budget));
    const budgets=rows(d.budgets).filter(b=>b.side==='cis'||!b.side);
    const jump=live()&&polls.length&&shop.id!=='cis_common'?'<div class="btn-row">'+btn('К закупочным голосованиям','poll-jump')+'</div>':'';
    let html=tabs+planBrief(shop)+panel(shop.title,jump+commonAccess(shop)+(shop.id==='cis_common'?(s.access?.gameRole==='KT'&&!staff()?'':'<details class="commerce-side-treasury"><summary>Казна стороны</summary>'+treasury(shop)+'</details>'):treasury(shop))+(shop.id==='cis_common'?note('Расходники и услуги оплачиваются из утверждённого бюджета КНС.'): '')+contents)+cartView(shop);
    if(shop.side==='cis'&&(s.access?.gameRole!=='KT'||staff()))html+=panel('Бюджет бойцов КНС',budgets.length?budgets.map(b=>'<article class="commerce-budget"><strong>'+esc(b.remaining??b.amount??'—')+' ОР</strong>'+note(date(b.startsAt)+' — '+date(b.endsAt))+note('Категории · '+(b.categories||[]).map(x=>categories[x]||x).join(', '))+note('Состояние · '+(statuses[b.status]||b.status||'Утверждён'))+'</article>').join(''):note('Утверждённого бюджета пока нет. Каталог доступен, оплата до решения командиров закрыта.'));
    const planSuffixes=new Map(planChoices(plans).map(([id,,suffix])=>[id,suffix]));
    if(shop.id!=='cis_common')html+=panel('Планы и голосования','<div id="start-shop-vote" class="commerce-record-grid" tabindex="-1">'+(polls.map(pollCard).join('')||note('Закупочные голосования пока не открыты.'))+'</div><div class="commerce-record-grid">'+(plans.map(p=>planCard(p,planSuffixes.get(p.id))).join('')||note('Закупочных планов пока нет.'))+'</div>');
    html+=panel('Заказы и доставка','<div class="commerce-record-grid">'+(orders.map(orderCard).join('')||note('Разрешённых заказов пока нет.'))+'</div>');
    if(d.staff)html+=panel('Подготовка реальных данных',note('Пустой шаблон, незаданный Pmax или неподтверждённый маршрут не подменяются вымышленными параметрами. Каталог описывает правила, а исполнение требует утверждённых данных.')+(live()?'<div class="btn-row">'+[['template','Шаблон сил'],['route','Маршрут'],['assignment','Назначение бойца'],['asset','Единица для ремонта'],['repair_point','Ремонтная площадка'],['discount','Разрешённая скидка']].map(([id,title])=>btn(title,'config',id)).join('')+'</div>':'')+'<details><summary>Утверждённые записи обеспечения</summary>'+json({templates:d.templates||[],routes:d.routes||[],assignments:d.assignments||[],assets:d.assets||[],repairPoints:d.repairPoints||[],discounts:d.discounts||[]})+'</details>');
    return '<div class="commerce-screen">'+html+'</div>';
  }
  function stabilizationWorlds(side) {
    return rows(state().planets).filter(p=>p.owner===side&&p.supplied&&!p.blocked&&!p.groundBattle&&(p.stability??4)<4);
  }
  function stabilizationRoutes(side,pid) {
    return rows(model().routes).some(r=>r.side===side&&r.destination===pid&&r.available===true&&r.transport);
  }
  function stabilizationBlock(shop,pid=null,operation=null) {
    if(shop.id==='cis_common'&&!operationChoices(shop.side).length)return 'Нет действующей операции КНС. Она нужна для заявки в общем магазине.';
    const worlds=stabilizationWorlds(shop.side);
    if(!worlds.length)return 'Нет подходящей планеты: нужна своя снабжаемая планета со стабильностью ниже 4, без блокады и наземного боя.';
    if(pid!==null&&!worlds.some(p=>p.id===pid))return 'Выберите подходящую свою планету.';
    if(!worlds.some(p=>(pid===null||p.id===pid)&&stabilizationRoutes(shop.side,p.id)))return 'Нет подтверждённого маршрута снабжения до подходящей планеты. Маршрут регистрирует ведущий.';
    if(shop.id==='cis_common'&&operation!==null&&!operationChoices(shop.side).some(([id])=>id===operation))return 'Выберите действующую операцию КНС.';
    return '';
  }
  const unitCategories=['temporary','permanent','complex','support','supply','consumable'];
  const worldCategories=['defense','agreement','stabilization','group','sabotage','recon'];
  const routeCategories=['transport','route_recon'];
  const scalesToKinds={B:['battalion','group'],A:['army'],F:['fleet']};
  const knownRoutes=side=>rows(model().routes).filter(x=>x.side===side&&x.available===true&&x.transport);
  const needsOperation=(shop,item)=>['support','consumable'].includes(item.category)||shop.id==='cis_common';
  const stillBooked=o=>!['cancelled','quoted','lost'].includes(o.status);
  const repairKinds={repair_light:['light'],repair_heavy:['heavy','air'],repair_ship:['ship_system'],droid_repair:['droid']};

  function targetWorlds(shop,item) {
    const {side}=shop, cat=item.category, all=rows(state().planets);
    if(cat==='sabotage')return rows(model().sabotageTargets?.[side]);
    if(cat==='group' && model().groupTargets?.[side])return rows(model().groupTargets[side]);
    if(cat==='agreement' && model().agreementTargets?.[side])return rows(model().agreementTargets[side]);
    return all.flatMap(p=>{
      let offer=false, stages=[];
      if(cat==='defense')offer=p.owner===side&&p.defense===Number(item.id.slice(-1))-1&&p.supplied&&p.garrison&&!p.blocked;
      if(cat==='stabilization')offer=stabilizationWorlds(side).some(w=>w.id===p.id);
      if(cat==='agreement')offer=(p.originalNeutral||p.isNeutral||p.originalOwner==='neutral')&&p.owner==='neutral';
      if(cat==='recon')offer=p.owner!==side;
      if(cat==='group'){
        stages=rows(p.stages).flatMap((x,i)=>x.owner&&x.owner!==side&&(i===0||p.stages[i-1].owner===side)?[{index:i,name:x.name}]:[]);
        offer=stages.length>0;
      }
      return offer?[{planet:p.id,name:p.name,stages}]:[];
    });
  }
  function unavailableWorld(shop,item,p){
    if(item.category==='defense'){
      if(p.owner!==shop.side)return 'оборону можно повышать только на своей планете';
      if(p.defense===3)return 'уже достигнута оборона III';
      if(p.blocked)return 'действует блокада';
      if(!p.supplied)return 'нет подтверждённого снабжения';
      if(!p.garrison)return 'нужен свой гарнизон';
      return 'нужна исходная ступень '+(['0','I','II'][Number(item.id.slice(-1))-1]);
    }
    if(item.category==='stabilization'){
      if(p.owner!==shop.side)return 'стабилизация доступна только на своей планете';
      if(p.blocked)return 'действует блокада';
      if(!p.supplied)return 'нет подтверждённого снабжения';
      if(p.groundBattle)return 'идёт наземный бой';
      return 'нужна стабильность ниже 4';
    }
    return {recon:'разведка доступна на чужих планетах',group:'нет опубликованного доступного рубежа',
      sabotage:'нет подтверждённой цели для диверсии',agreement:'нет доступного предложения о переговорах'}[item.category];
  }
  function worldField(shop,item,worlds,chosen,active){
    const candidates=new Set(worlds.map(w=>w.planet));
    const disabled=rows(state().planets).filter(p=>!candidates.has(p.id)&&
      (p.id===active?.id||(['defense','stabilization'].includes(item.category)&&p.owner===shop.side)));
    const choices=[['',worlds.length?'Выберите планету':'Нет доступной цели'],...worlds.map(w=>[w.planet,w.name]),
      ...disabled.map(p=>[p.id,p.name+' · '+unavailableWorld(shop,item,p),true])];
    const hint=active&&!candidates.has(active.id)?note('На карте выбрана система '+active.name+' · '+unavailableWorld(shop,item,active)+'.'):'';
    return select('target','Планета',choices,chosen?.planet||'','required')+hint;
  }
  function recipientRows(shop,item,scale,canOnly=true) {
    const allowed=scalesToKinds[scale];
    const entries=rows(model().recipients);
    const pool=shop.id==='cis_common'&&item.category==='consumable'?entries.concat(fieldAssets()):entries;
    return pool.filter(x=>x.side===shop.side&&x.kind!=='planet'
      &&(!allowed||allowed.includes(x.kind))
      &&(!item.recipientKinds?.length||item.recipientKinds.includes(x.kind))
      &&(shop.id!=='cis_common'||item.category==='consumable'||x.kind==='group')
      &&(!['temp_fourth','perm_fourth'].includes(item.id)||x.battalions?.length===2)
      &&(!canOnly||shop.id==='cis_common'||x.canProcure!==false));
  }
  function fieldAssets(){
    return rows(model().assets).filter(x=>x.side==='cis'&&x.alive).map(x=>({id:x.id,name:x.title||x.id,kind:'asset',side:x.side}));
  }
  function supplyIssue(shop,item,recipient){
    if(item.category!=='supply')return '';
    if(!recipient.planet)return 'позиция не подтверждена';
    if('routes' in model()&&!knownRoutes(shop.side).some(r=>r.destination===recipient.planet))return 'нет подтверждённого маршрута доставки';
    if(rows(model().orders).some(o=>o.sku==='supply'&&o.recipient===recipient.id&&
      !['completed','lost','withdrawn','cancelled','expired','quoted'].includes(o.status)))return 'запас уже оформлен';
    return '';
  }
  function recipientField(shop,item,scale){
    const permitted=recipientRows(shop,item,scale);
    const choices=permitted.map(r=>{
      const issue=supplyIssue(shop,item,r);
      return [r.id,recipientLabel(r.id,r.name)+(issue?' · '+issue:''),Boolean(issue)];
    });
    const valid=choices.filter(([, ,blocked])=>!blocked);
    return select('recipient','Получатель',[['',valid.length?'Выберите соединение':'Нет доступного получателя'],...choices],
      valid.length===1?valid[0][0]:'','required');
  }
  function operationRows(shop,item) {
    const opts=operationChoices(shop.side);
    return item.category==='support'?opts.filter(([id])=>!rows(model().orders).some(o=>o.side===shop.side&&o.sku===item.id&&o.operation===id&&!['cancelled','quoted'].includes(o.status))):opts;
  }
  function assetRows(shop,item,recipient){
    return rows(model().assets).filter(x=>x.side===shop.side&&x.alive&&(!repairKinds[item.id]||repairKinds[item.id].includes(x.kind))
      &&(!recipient||item.category!=='consumable'||x.id===recipient||x.recipient===recipient)
      &&(item.id==='energy'||x.damaged&&!x.inBattle)
      &&(item.category!=='repair'||shop.id==='cis_common'||rows(model().recipients).find(r=>r.id===x.recipient)?.canRepair!==false));
  }
  function assetField(shop,item,recipient){
    const assets=assetRows(shop,item,recipient);
    const options=[['',assets.length?'Выберите объект':'Нет подходящих объектов'],...assets.map(x=>[x.id,x.title||x.id])];
    return select('asset','Что отремонтировать или пополнить',options,assets.length===1?assets[0].id:'',
      item.category==='repair'||item.id==='droid_repair'?'required':'');
  }
  function cargoRows(side){
    const orders=rows(model().orders);
    return orders.filter(x=>x.side===side&&x.paidAt&&['temporary','permanent','complex'].includes(x.category)
      &&(x.components?.length>1?x.components.some(part=>!orders.some(o=>o.sku==='transport'&&o.cargo===x.id&&o.cargoComponent===part.id&&stillBooked(o))):
         !orders.some(o=>o.sku==='transport'&&o.cargo===x.id&&stillBooked(o))));
  }
  const routeTargetBlock=(shop,item,target)=>['group','sabotage','recon'].includes(item.category)&&'routes' in model()&&
    !knownRoutes(shop.side).some(r=>r.destination===target)?'Для этой цели нет подтверждённого маршрута. Его регистрирует ведущий.':'';
  function noWorldHint(item){
    return {
      defense:'Нужна своя снабжаемая планета с гарнизоном и предыдущей ступенью: оборона '+({1:'0',2:'I',3:'II'}[item.id.slice(-1)]||'предыдущего уровня')+'. Через ступень повышать нельзя.',
      agreement:'Нет независимых миров для переговоров по доступным сведениям. Уточните статус у ведущего.',
      group:'Нет известного доступного рубежа. Нужна опубликованная разведка орбиты, либо подтверждённый контроль предыдущего рубежа.',
      sabotage:'Нет подтверждённых вражеских целей. Сначала получите свежие разведданные о работающем объекте противника.',
      recon:'Нет подходящих чужих планет.'
    }[item.category]||'Нет подходящих планет для этой покупки.';
  }
  function missingChoices(shop,item,inputs={},exact=false){
    const {category:cat}=item, side=shop.side, worlds=targetWorlds(shop,item), notes=[];
    const scale=inputs.scale||item.scales?.[0];
    if(worldCategories.includes(cat)&&cat!=='stabilization'){
      if(!worlds.length)notes.push(noWorldHint(item));
      else if(exact&&!worlds.some(w=>w.planet===inputs.target))notes.push('Выберите подходящую планету.');
      else if(['group','sabotage','recon'].includes(cat)&&'routes' in model()){
        if(inputs.target&&routeTargetBlock(shop,item,inputs.target))notes.push(routeTargetBlock(shop,item,inputs.target));
        else if(!worlds.some(w=>!routeTargetBlock(shop,item,w.planet)))notes.push('Для известных целей нет подтверждённого маршрута. Его регистрирует ведущий.');
      }
      if(exact&&['group','sabotage'].includes(cat)&&!rows(worlds.find(w=>w.planet===inputs.target)?.stages).some(s=>String(s.index)===String(inputs.stage)))notes.push('Выберите подтверждённую цель на планете.');
    }
    if(cat==='stabilization'){
      const issue=stabilizationBlock(shop,inputs.target||(exact?'':null),exact?inputs.operation||'':null);
      if(issue)notes.push(issue);
    }
    if(unitCategories.includes(cat)){
      const permitted=recipientRows(shop,item,scale), possible=recipientRows(shop,item,scale,false);
      if(!permitted.length){
        const reason=possible.find(x=>x.directProcurementReason)?.directProcurementReason;
        notes.push(reason||'Нет соединения, подходящего этому типу и масштабу покупки.');
      }else{
        const available=permitted.filter(r=>!supplyIssue(shop,item,r));
        const selected=permitted.find(r=>r.id===inputs.recipient);
        if(selected&&supplyIssue(shop,item,selected))notes.push(recipientLabel(selected.id,selected.name)+' · '+supplyIssue(shop,item,selected)+'.');
        else if(!available.length)notes.push('Для этих получателей нет доступной доставки. Причина указана рядом с каждым соединением.');
        else if(exact&&!selected)notes.push('Выберите доступное соединение своего масштаба.');
      }
    }
    if(['temporary','permanent','complex','support','consumable'].includes(cat)&&'templates' in model()&&
      !rows(model().templates).some(t=>t.approved===true&&t.sku===item.id&&(!t.side||t.side===side)&&(!t.scale||t.scale===scale)))
      notes.push('Для выбранного варианта нет утверждённого шаблона. Его оформляет ведущий в магазине.');
    if(needsOperation(shop,item)&&!(cat==='stabilization'&&shop.id==='cis_common')){
      const ops=operationRows(shop,item);
      if(!ops.length)notes.push('Нет действующей собственной операции для этой покупки. Сначала опубликуйте подходящую операцию или дождитесь боевого контакта.');
      else if(exact&&!ops.some(([id])=>id===inputs.operation))notes.push('Выберите действующую собственную операцию.');
    }
    if(routeCategories.includes(cat)){
      const routes=knownRoutes(side);
      if(!routes.length)notes.push('Нет подтверждённых маршрутов с доступным транспортом. Их регистрирует ведущий.');
      else if(exact&&!routes.some(r=>r.id===inputs.route))notes.push('Выберите подтверждённый маршрут.');
    }
    if(cat==='transport'){
      const cargo=cargoRows(side);
      const chosen=cargo.find(c=>c.id===inputs.cargo);
      if(!cargo.length)notes.push('Нет оплаченного усиления, свободного для отдельной перевозки.');
      else if(exact&&!chosen)notes.push('Выберите доступный оплаченный груз.');
      else if(exact&&chosen?.components?.length>1&&!chosen.components.some(x=>x.id===inputs.cargoComponent))notes.push('Выберите одну часть груза для рейса.');
    }
    if(cat==='repair'||item.id==='droid_repair'){
      const assets=assetRows(shop,item,inputs.recipient);
      if(!assets.length)notes.push('Нет подходящей повреждённой техники. В ремонтный список попадают только свои уцелевшие объекты вне боя.');
      else if(exact&&!assets.some(a=>a.id===inputs.asset))notes.push('Выберите подходящий повреждённый объект.');
    }
    return notes;
  }
  function selectStages(world,value=''){
    const stages=rows(world?.stages).map(x=>[x.index,x.name]);
    return select('stage','Объект цели',[['',world?'Выберите цель':'Сначала выберите планету'],...stages],value!==''?value:stages.length===1?stages[0][0]:'','required');
  }
  function itemForm(id,formation=null){
    const shop=currentShop(),item=formation?.item||shop?.catalog.find(x=>x.id===id);if(!item||!live()||!(shop.canPropose||shop.canPurchase))return;
    if(window.RimResources?.isSku(id)){window.RimResources.showPurchase(id,shop.side);return;}
    if(id.startsWith('structure_')||['infrastructure_restore','fleet_overhaul'].includes(id)){
      if(!window.RimEngineering?.showPurchase)throw new Error('Форма строительства ещё не загружена. Обновите страницу.');
      window.RimEngineering.showPurchase(id,shop.side);return;
    }
    if(id.startsWith('military_')){
      if(!window.RimMilitary?.purchase)throw new Error('Форма военной задачи ещё не загружена. Обновите страницу.');
      window.RimMilitary.purchase(id,shop.side);return;
    }
    if(shop.id!=='cis_common'&&cart.length>=PLAN_LIMIT){shell.notify('В плане уже 3 позиции. Уберите одну, чтобы добавить другую.');return;}
    const options=(records,label)=>[['',label],...records];
    const side=shop.side, cat=item.category, worlds=targetWorlds(shop,item);
    const active=rows(state().planets).find(p=>p.id===shell.selectedPlanet?.());
    const chosen=worlds.find(w=>w.planet===active?.id)||(worlds.length===1?worlds[0]:null);
    const multiScale=item.scales?.length>1, scale=item.scales?.[0];
    const initialIssues=missingChoices(shop,item,{target:chosen?.planet,scale});
    let body=(formation?.picker||'')+'<p class="commerce-duration">'+esc(duration(item))+'</p><p>'+esc(explanation(item))+'</p>'+groupComposition(item)+
      (item.compositionByScale?'<p class="line-hint" data-commerce-composition>'+esc(composition(item.compositionByScale[scale]))+'</p>':'')+
      purchaseTerms(item);
    if(multiScale)body+=select('scale','Масштаб',item.scales.map(x=>[x,names[x]||x]),scale);
    if(item.scales?.length===1)body+='<input type="hidden" name="scale" value="'+esc(scale)+'">';
    if(unitCategories.includes(cat))body+='<div data-commerce-units>'+recipientField(shop,item,scale)+'</div>';
    if(cat==='stabilization')body+=note('Нужны своя планета со стабильностью ниже 4, снабжение и подтверждённый маршрут. Во время блокады, наземного боя или 72-часового перерыва стабилизация недоступна.');
    if(worldCategories.includes(cat))body+=worldField(shop,item,worlds,chosen,active);
    if(needsOperation(shop,item)){
      const ops=operationRows(shop,item);
      if(ops.length)body+=select('operation','Операция',options(ops,'Выберите операцию'),ops.length===1?ops[0][0]:'','required');
    }
    if(routeCategories.includes(cat)){
      const routes=knownRoutes(side);
      body+=select('route','Маршрут',options(routes.map(x=>[x.id,x.title||recordName(x.source)+' → '+recordName(x.destination)]),
        routes.length?'Выберите маршрут':'Нет доступных маршрутов'),routes.length===1?routes[0].id:'','required');
    }
    if(['group','sabotage'].includes(cat))body+='<div data-commerce-stages>'+selectStages(chosen)+'</div>';
    if(cat==='repair'||['droid_repair','energy'].includes(id)){
      body+='<div data-commerce-assets>'+assetField(shop,item)+'</div>';
    }
    if(cat==='transport')body+=select('cargo','Груз',options(cargoRows(side).map(x=>[x.id,x.title||x.sku]),'Выберите груз'),'','required')+'<div data-commerce-cargo></div>';
    if(shop.id==='cis_common')body+=select('budget','Расходный бюджет',options(activeBudgets().filter(b=>!b.categories?.length||b.categories.includes(item.category)).map(x=>[x.id,(x.remaining??x.amount)+' ОР · до '+date(x.endsAt)]),'Сохранить заявку без оплаты'));
    body+='<div data-commerce-readiness role="status">'+initialIssues.map(note).join('')+'</div>'+
      '<div class="commerce-selection-summary"><div data-commerce-selection-destination></div><strong data-commerce-base-price>Базовая цена · '+esc(prices(item,shop,scale))+'</strong></div>'+
      note('Сайт проверит цену и доступность покупки. ОР не списываются при проверке.');
    form(formation?.title||shopTitle(item),'item',id,body,shop.id==='cis_common'?'Проверить заявку':'Добавить в план',initialIssues.length>0);
    const openedForm=document.querySelector('[data-commerce-form="item"]');
    if(openedForm)updateSelectionDestination(openedForm);
    if(cat==='consumable'){
      const f=document.querySelector('[data-commerce-form="item"]'),field=f?.querySelector('[data-commerce-assets]');
      if(field&&f.elements.recipient.value)field.innerHTML=assetField(shop,item,f.elements.recipient.value);
    }
  }
  function updateSelectionDestination(f){
    const summary=f.querySelector('[data-commerce-selection-destination]');
    const data=Object.fromEntries(new FormData(f));
    summary.innerHTML=destinationMarkup(destinationLines(data,true));
    summary.hidden=!summary.childElementCount;
  }
  const packageSkus=['temp_infantry','perm_infantry','temp_armor','perm_armor'];
  const budgetNumber=(value,label,integer=false)=>{const n=Number(value);if(value===''||value==null||!Number.isFinite(n)||n<(integer?1:0)||(integer&&!Number.isInteger(n)))throw new Error(label+': укажите '+(integer?'положительное целое':'конечное неотрицательное')+' число.');return n;};
  function packageLimitRow(){
    const catalogue=rows(model().shops).find(x=>x.id==='cis_common')?.catalog||[];
    const recipients=rows(model().recipients).filter(x=>x.side==='cis'&&x.kind==='group');
    return '<fieldset class="commerce-package-limit" data-commerce-package-limit><legend>Точный допуск Б-пакета</legend>'+select('packageSku','Пакет',catalogue.filter(x=>packageSkus.includes(x.id)).map(x=>[x.id,x.title||x.id]))+select('packageRecipient','Реальная отдельная группа',recipients.map(x=>[x.id,x.name||x.title||x.id]),'','required')+select('packageType','Тип усиления',[['temporary','Временное'],['permanent','Постоянное']])+input('packageMaxPrice','Максимальная цена одного пакета, ОР','number','','required min="0" step="any"')+input('packageQuantity','Разрешённое количество пакетов','number','','required min="1" step="1"')+btn('Убрать разрешение','package-remove')+'</fieldset>';
  }
  function packageLimits(formElement,data,categories,recipients){
    const output=[],seen=new Set();
    for(const row of formElement.querySelectorAll('[data-commerce-package-limit]')){
      const read=name=>row.querySelector('[name="'+name+'"]').value;
      const sku=read('packageSku'),recipient=read('packageRecipient'),type=read('packageType');
      if(!packageSkus.includes(sku)||type!==(sku.startsWith('temp_')?'temporary':'permanent')||!categories.includes(type)||!recipients.includes(recipient)||!rows(model().recipients).some(x=>x.id===recipient&&x.side==='cis'&&x.kind==='group'))throw new Error('Б-пакету нужны совпадающий тип, разрешённая категория и выбранная отдельная группа из получателей бюджета.');
      const key=sku+'|'+recipient+'|'+type;if(seen.has(key))throw new Error('Не повторяйте одинаковое разрешение Б-пакета.');seen.add(key);
      output.push({sku,recipient,type,maxPrice:budgetNumber(read('packageMaxPrice'),'Максимальная цена'),quantity:budgetNumber(read('packageQuantity'),'Количество пакетов',true)});
    }
    if(categories.some(x=>['temporary','permanent','complex'].includes(x))&&!output.length)throw new Error('Для усилений добавьте точные разрешения Б-пакетов.');
    return output;
  }
  function planForm(){
    const shop=currentShop();if(!shop?.canPropose||!live()||shop.side!=='cis')return;
    let body=note(positionCount(cart.length)+' в плане. Название создаётся автоматически.');
    body+='<details open><summary>Бюджет общего магазина КНС</summary>'+input('budgetAmount','Резерв, ОР','number','','min="1" step="1"')+'<div class="pair">'+input('budgetStart','Начало, Москва','datetime-local')+input('budgetEnd','Окончание, Москва','datetime-local')+'</div>'+checks('budgetCategories','Разрешённые категории',Array.from(new Set(rows(model().shops).find(x=>x.id==='cis_common')?.catalog.map(x=>x.category)||[])).map(x=>[x,categories[x]||x]))+checks('budgetRecipients','Разрешённые получатели',rows(model().recipients).filter(x=>x.side==='cis').concat(fieldAssets()).map(x=>[x.id,x.name||x.title||x.id]))+input('perActorLimit','Лимит на бойца, ОР (если нужен)','number','','min="1" step="1"')+'<h3>Разрешённые усиления Б</h3>'+note('Для каждого допуска задайте пакет, реальную отдельную группу, тип, максимальную цену и количество. Это общий фракционный лимит; новый пакет не выдаётся чаще одного раза за 24 часа.')+'<div data-commerce-package-limits></div>'+btn('Добавить разрешение Б-пакета','package-add')+'</details>';
    form('Настроить бюджет бойцов','plan','',body,'Проверить цену и состав');
    document.querySelector('[data-commerce-form="plan"] [name="budgetAmount"]')?.focus();
  }
  function pollForm(planId,repeatId){
    if(!staff())return;const previous=rows(model().polls).find(x=>x.id===repeatId),first=rows(model().plans).find(x=>x.id===planId),side=previous?.side||first?.side||currentShop().side;
    const options=rows(model().plans).filter(x=>x.side===side&&(previous?previous.leaders?.includes(x.id):x.status==='draft'));
    form(previous?'Повторное голосование':'Открыть закупочное голосование','poll',repeatId||'',checks('plans','Конкретные планы',planChoices(options),previous?options.map(x=>x.id):[planId])+input('endsAt','Окончание, Москва','datetime-local','','required')+note('Вариант «Сохранить ОР» добавляется сервером. Администратор не создаёт голоса игроков.'),'Открыть голосование');
  }
  const sitePlanetName=id=>rows(state().planets).find(p=>p.id===id)?.name||id||'Система не подтверждена';
  const namedWorlds=()=>rows(state().planets).map(p=>[p.id,p.name||p.id]);
  const routeStop=()=>'<div data-commerce-route-stop>'+select('waypoint','Промежуточная планета',[['','Выберите планету'],...namedWorlds()],'','required')+btn('Убрать пункт','route-stop-remove')+'</div>';
  function templateComponent(){
    const choices=Object.entries(state().assetNames||{});
    return '<div class="stack" data-commerce-template-component>'+ (choices.length?
      select('templateType','Тип по справочнику',[['','Не выбран'],...choices]):
      note('Справочник названий не опубликован.'))+
      input('templateCode','Код фактического типа, если его нет в списке','text')+
      input('templateCount','Фактическое количество','number','','required min="0" step="1"')+
      input('templatePower','Вклад одной единицы этого типа, если утверждён','number','','min="0" step="any"')+
      btn('Убрать тип','template-remove')+'</div>';
  }
  function templateFields(f){
    const composition=Object.create(null),unitPowers=Object.create(null);
    for(const row of f.querySelectorAll('[data-commerce-template-component]')){
      const read=name=>row.querySelector('[name="'+name+'"]')?.value||'';
      const code=read('templateCode').trim(), selected=read('templateType'), type=selected||code;
      if(!type||(selected&&code)||Object.hasOwn(composition,type))throw new Error('Для каждой строки выберите один уникальный тип.');
      const count=read('templateCount'),n=Number(count), power=read('templatePower');
      if(!count||!Number.isInteger(n)||n<0)throw new Error('Укажите целое неотрицательное количество.');
      composition[type]=n;if(power!=='')unitPowers[type]=budgetNumber(power,'Мощь единицы');
    }
    return {composition,unitPowers};
  }
  function actualTransports(){
    return [...new Map([...rows(state().logistics?.ships).filter(x=>x.health>0),
      ...rows(state().installations?.ships).filter(x=>x.alive===true),
      ...rows(model().assets).filter(x=>x.kind==='transport'&&x.alive===true)]
      .filter(x=>x.id).map(x=>[x.id,x])).values()];
  }
  function configForm(kind,context={}){
    if(!staff())return;const shop=currentShop(),worlds=namedWorlds(),recipients=rows(model().recipients).map(x=>[x.id,x.name||x.title||x.id]);
    let body=input('id','ID записи','text','','required maxlength="120"')+input('title','Название','text','','maxlength="180"');
    if(kind!=='template')body+=select('side','Сторона',[['republic','Республика'],['cis','КНС']],(['republic','cis'].includes(context.side)?context.side:shop?.side));
    if(kind==='template')body+=select('sku','Позиция каталога',rows(model().shops).flatMap(x=>x.catalog).filter((x,i,a)=>a.findIndex(z=>z.id===x.id)===i).map(x=>[x.id,x.title]))+select('scale','Масштаб',[['','Без масштаба'],...Object.entries(names)])+'<div data-commerce-template-components></div>'+btn('Добавить тип','template-add')+input('powerDelta','Общий вклад в мощь','number','','required min="0" step="any"')+note('Сохранение означает утверждение реальных характеристик. Числа не берутся из калибровки 60/55/25.');
    if(kind==='route'){
      const transportChoices=actualTransports().map(x=>[x.id,(x.title||x.name||x.id)+(x.side?' · '+sideName(x.side):'')]);
      body+=select('destination','Планета назначения',[['','Выберите назначение'],...worlds],context.planet||'','required')+
        select('source','Планета отправления',[['','Выберите отдельное отправление'],...worlds])+
        (state().logistics&&context.noLocal!=='true'?check('local','Местная наземная доставка внутри планеты назначения'):'')+
        '<div data-commerce-route-stops></div>'+btn('Добавить промежуточную планету','route-stop-add')+
        note('Для межпланетного маршрута заполните путь по порядку. Если прямой связи нет, добавьте промежуточные планеты. Для местной доставки оставьте отправление и промежуточные пункты пустыми.')+
        input('durationHours','Фактическое время в пути, ч','number','','required min="0" step="any"')+
        (transportChoices.length?select('transportKnown','Учтённый транспорт',[['','Не выбран'],...transportChoices]):'')+
        input('transport','Код реального транспорта, только если его нет в списке','text')+
        check('available','Маршрут фактически доступен');
    }
    if(kind==='assignment')body+=input('actor','Учётная запись бойца','text','','required')+checks('recipients','Допустимые получатели',recipients)+checks('operations','Назначенные операции',operationChoices())+input('startsAt','Начало допуска, Москва','datetime-local','','required')+input('endsAt','Окончание допуска, Москва','datetime-local','','required');
    if(kind==='asset')body+=select('recipient','Получатель',recipients)+select('assetKind','Вид',Object.entries({light:'Лёгкая техника',heavy:'Тяжёлая техника',air:'Авиация',ship_system:'Корабельная подсистема',droid:'Боевой дроид',transport:'Транспорт'}))+select('location','Текущее место',worlds)+select('repairPoint','Учтённое место ремонта',[['','Не выбрано'],...rows(model().repairPoints).map(x=>[x.id,(x.title||sitePlanetName(x.planet)+' · '+(x.domain==='orbital'?'орбитальная позиция':'наземная позиция'))+' · '+sideName(x.side)])])+input('repairPower','Восстанавливаемый прирост мощности','number','','min="0" step="any"')+check('alive','Объект реально уцелел')+check('damaged','Есть ремонтопригодное повреждение')+check('inBattle','Сейчас участвует в бою')+check('repairAvailable','Подходящий ремонтный пункт работает')+check('supplied','Ремонтный пункт снабжается')+note('Подтвердите фактическое состояние. Уничтоженные силы этим учётом не восстанавливаются.');
    if(kind==='repair_point')body+=select('planet','Планета',worlds)+select('domain','Размещение',[['ground','Наземная позиция'],['orbital','Орбитальная позиция']])+input('position','ID фактической позиции','text','','required')+input('physicalIds','ID реальных средств и исполнителей через запятую','text','','required')+checks('suitableKinds','Допустимые работы',Object.entries({infantry:'Реабилитация пехоты',light:'Лёгкая техника',heavy:'Тяжёлая техника',air:'Авиация',ship_system:'Корабельная подсистема'}))+select('hub','Учтённый ремонтный хаб',[['','Не относится к хабу'],...rows(state().industry?.hubs).map(x=>[x.id,(x.title||'Хаб · '+sitePlanetName(x.planet))+' · '+sideName(x.side)])])+select('dock','Учтённый орбитальный док',[['','Не относится к доку'],...rows(state().installations?.docks).map(x=>[x.id,(x.title||'Док · '+sitePlanetName(x.planet))+(x.zone?' · '+x.zone:'')+' · '+sideName(x.side)])])+check('controlled','Позиция фактически контролируется стороной')+check('accessible','Реальный доступ открыт')+check('powered','Основное питание работает')+check('functional','Оборудование и исполнители работоспособны')+area('reason','Основание подтверждения реальной позиции','','required');
    if(kind==='discount')body+=input('source','Основание скидки','text','','required')+checks('skus','Допустимые позиции',(shop.catalog||[]).map(x=>[x.id,x.title]))+input('amount','Скидка, ОР','number','','required min="0"')+input('startsAt','Начало, Москва','datetime-local','','required')+input('endsAt','Окончание, Москва','datetime-local','','required')+area('reason','Основание','','required');
    const headings={template:'Утвердить шаблон сил',route:'Подтвердить маршрут доставки',assignment:'Назначить допуск бойца',asset:'Учесть единицу для ремонта',repair_point:'Подтвердить ремонтную площадку',discount:'Подтвердить скидку'};
    form(headings[kind]||'Утверждённая запись обеспечения','config',kind,body,'Сохранить запись');
  }
  async function quote(action,origin,{keepCart=false}={}){
    const token=shell.accessKey?.(),version=shell.session().version;if(!token||!live())return;
    const result=await shell.fetch('/api/preview',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':shell.session().csrf||''},body:JSON.stringify({action,version})});
    if(token!==shell.accessKey?.()||version!==shell.session().version||!origin?.isConnected)return;
    const next=result.state?.commerce;if(!next)throw new Error('Сервер не вернул расчёт закупки.');
    const collection=action.type==='commerce_plan'?'plans':'orders',old=new Set(rows(model()[collection]).map(x=>x.id));
    const record=rows(next[collection]).find(x=>!old.has(x.id));if(!record)throw new Error('Не удалось выделить проверенную заявку.');
    if(action.type==='commerce_order'&&action.budget)action={...action,maxPrice:record.price};
    pending={action,version,token,keepCart};
    const items=action.type==='commerce_plan'?record.items||[]:[record];
    const disabled=window.RIM_DEMO?'disabled':'';
    let controls;
    if(action.type==='commerce_plan'){
      const current=rows(model().polls).find(p=>p.side===action.side&&p.status==='voting');
      const cycle=action.side==='cis'?state().council?.cisCycle:state().council?.daily;
      const end=Date.parse(cycle?.end);
      const defaultEnd=end>serverNow()?new Date(end+3*3600000).toISOString().slice(0,16):'';
      const canPublish=votingStarted()&&!current;
      controls=(!votingStarted()?note('До старта кампании можно подготовить черновик. Голосование откроется после активации.'):
        current?note('У стороны уже открыт закупочный бюллетень до '+date(current.endsAt)+'. Эту смету можно сохранить как черновик.'):
        input('pollEndsAt','Закрытие голосования, МСК','datetime-local',defaultEnd,'required')+
        note('После открытия командиры увидят этот план и вариант «Сохранить ОР». Оплата победившего плана потребует отдельного подтверждения.'))+
        '<div class="btn-row">'+(canPublish?btn('Открыть голосование','publish','',disabled):'')+
        btn('Сохранить черновик','commit','',disabled)+'</div>';
    }else{
      controls=note(action.budget?'После подтверждения покупка будет оплачена из действующего бюджета.':'Заявка сохранится без оплаты.')+
        btn(action.budget?'Подтвердить покупку':'Сохранить заявку','commit','',disabled);
    }
    shell.modal('Проверенный состав и цена','<div class="stack">'+items.map(item=>quoteCard(item)).join('')+(record.budget?note('Резерв бюджета бойцов · '+record.budget.amount+' ОР'):'')+
      '<p class="commerce-total">Итого · '+esc(record.total??record.price)+' ОР</p>'+
      (window.RIM_DEMO?note('Смета рассчитана на данных примера. Запись черновика в кампанию и публикация доступны в игровом штабе.'):'')+controls+
      '<div id="form-error" class="errorbox" role="alert"></div></div>','Проверка сервера');
  }
  document.addEventListener('change',e=>{
    if(e.target.matches?.('[data-commerce-formation]')){
      formationItem(currentShop(),e.target.dataset.commerceFormation,e.target.value);
      document.querySelector('#overlay [data-commerce-formation]')?.focus({preventScroll:true});
      return;
    }
    if(e.target.matches?.('[data-commerce-category]')){
      category=e.target.value;shell.render();
      document.querySelector('[data-commerce-category]')?.focus({preventScroll:true});
      document.querySelectorAll('.commerce-catalog').forEach(grid=>grid.classList.add('is-filtered'));
      return;
    }
    if(e.target.name==='packageSku'){
      const row=e.target.closest?.('[data-commerce-package-limit]');if(row)row.querySelector('[name="packageType"]').value=e.target.value.startsWith('temp_')?'temporary':'permanent';
    }
    const f=e.target.closest?.('[data-commerce-form="item"]');if(!f)return;
    const shop=currentShop(),item=shop?.catalog.find(x=>x.id===f.dataset.id);
    if(!item)return;
    if(e.target.name==='cargo'&&f.querySelector('[data-commerce-cargo]')){
      const cargo=cargoRows(shop.side).find(x=>x.id===e.target.value);
      const booked=rows(model().orders).filter(o=>o.sku==='transport'&&o.cargo===cargo?.id&&stillBooked(o));
      const parts=rows(cargo?.components).filter(c=>!booked.some(o=>o.cargoComponent===c.id));
      f.querySelector('[data-commerce-cargo]').innerHTML=cargo?.components?.length>1?select('cargoComponent','Часть груза для рейса',
        [['','Выберите одну часть'],...parts.map(c=>[c.id,recordName(c.recipient)+' · '+composition(c.composition)])],
        parts.length===1?parts[0].id:'','required'):'';
    }
    if(e.target.name==='target'&&f.querySelector('[data-commerce-stages]')){
      const world=targetWorlds(shop,item).find(x=>x.planet===e.target.value);
      f.querySelector('[data-commerce-stages]').innerHTML=selectStages(world);
    }
    if(e.target.name==='scale'&&f.querySelector('[data-commerce-units]')){
      f.querySelector('[data-commerce-units]').innerHTML=recipientField(shop,item,e.target.value);
      f.querySelector('[data-commerce-base-price]').textContent='Базовая цена · '+prices(item,shop,e.target.value);
      const spec=f.querySelector('[data-commerce-composition]');
      if(spec)spec.textContent=composition(item.compositionByScale[e.target.value]);
    }
    if(e.target.name==='recipient'&&f.querySelector('[data-commerce-assets]')){
      f.querySelector('[data-commerce-assets]').innerHTML=assetField(shop,item,e.target.value);
    }
    updateSelectionDestination(f);
    if(['target','scale','recipient'].includes(e.target.name)){
      const readiness=f.querySelector('[data-commerce-readiness]');
      const data=Object.fromEntries(new FormData(f));
      const notes=missingChoices(shop,item,data);
      if(readiness)readiness.innerHTML=notes.map(note).join('');
      const submit=f.querySelector('button[type="submit"]');
      if(submit)submit.disabled=notes.length>0;
    }
  });
  document.addEventListener('click',async e=>{
    const b=e.target.closest?.('[data-commerce]');if(!b)return;const {commerce:a,id}=b.dataset;
    try{
      if(a==='shop'){
        if(shopId===id||!rows(model().shops).some(x=>x.id===id))return;
        if(shopId){carts.set(shopId,cart);categoriesByShop.set(shopId,category);}
        shopId=id;cart=carts.get(id)||[];pending=null;category=categoriesByShop.get(id)||'all';shell.render();
        document.querySelector('.commerce-tabs [aria-pressed="true"]')?.focus({preventScroll:true});return;
      }
      if(a==='decision-back'){openDecision(id);return;}
      if(a==='formation'){formationItem(currentShop(),id);return;}
      if(a==='plan-view'){openPlan(id,b.dataset.poll);return;}
      if(a==='order-view'){const o=rows(model().orders).find(x=>x.id===id);if(o)shell.modal(o.title||sku(o.sku)?.title||o.id,quoteCard(o,{logistics:true})+json(o),'Заказ и фактическое исполнение');return;}
      if(!live())return;
      if(a==='recon-shortcut'){
        const offer=reconOffers(state(),id).find(x=>x.shop.id===b.dataset.shop);
        if(!offer||b.disabled)return;
        const {shop,item}=offer;
        const status=b.closest('[data-commerce-recon]')?.querySelector('[data-commerce-recon-status]');
        const token=shell.accessKey?.();
        if(status)status.textContent='';
        b.disabled=true;
        try{await quote({type:'commerce_plan',side:shop.side,items:[{sku:item.id,side:shop.side,shop:shop.id,target:id}]},b,{keepCart:true});}
        catch(error){
          if(token!==shell.accessKey?.()||!b.isConnected)return;
          const reason=error.message||'Не удалось проверить смету разведки.';
          if(status)status.textContent=reason+(/нет подтвержд[её]нного доступного маршрута/i.test(reason)?
            ' Согласуйте маршрут с ведущим в разделе «Снабжение и развитие».' : '');
          else shell.notify(reason);
        }
        finally{if(b.isConnected)b.disabled=false;}
        return;
      }
      if(a==='package-add'){if(currentShop()?.canPropose)b.closest('form')?.querySelector('[data-commerce-package-limits]')?.insertAdjacentHTML('beforeend',packageLimitRow());return;}
      if(a==='package-remove'){if(currentShop()?.canPropose)b.closest('[data-commerce-package-limit]')?.remove();return;}
      if(a==='cart-jump'||a==='poll-jump'){const el=document.querySelector(a==='cart-jump'?'#commerce-cart':'#start-shop-vote');window.RimStart.focusTarget(el);return;}
      if(a==='item'){itemForm(id);return;}if(a==='budget'||a==='plan'){planForm();return;}
      if(a==='quote-cart'){
        const shop=currentShop();if(!shop?.canPropose||!cart.length||b.hasAttribute('aria-busy'))return;
        b.setAttribute('aria-busy','true');
        try{await quote({type:'commerce_plan',side:shop.side,items:cart.map(x=>({...x}))},b);}
        finally{b.removeAttribute('aria-busy');}
        return;
      }
      if(a==='remove'){cart.splice(Number(id),1);shell.render();return;}if(a==='clear-cart'){cart=[];shell.render();return;}
      if(a==='commit'||a==='publish'){
        if(window.RIM_DEMO||!pending||pending.token!==shell.accessKey?.())return;
        if(pending.version!==shell.session().version){
          await quote(pending.action,b,{keepCart:pending.keepCart});return;
        }
        const item=pending,commitShop=shopId;
        let action=item.action, feedback;
        if(a==='publish'){
          const deadline=b.closest('.stack')?.querySelector('[name="pollEndsAt"]');
          if(action.type!=='commerce_plan'||!deadline?.reportValidity())return;
          const end=utc(deadline.value);
          if(Date.parse(end)<=serverNow())throw new Error('Укажите будущее время закрытия голосования по Москве.');
          action={...action,pollEndsAt:end};
          feedback='Голосование открыто. Казна не изменилась.';
        }else if(action.type==='commerce_plan')feedback='Черновик закупочного плана сохранён.';
        b.disabled=true;
        try{
          if(await shell.submit(action,feedback)){
            if(!item.keepCart&&item.token===shell.accessKey?.()&&item.action.type==='commerce_plan'){
              carts.delete(commitShop);if(shopId===commitShop)cart=[];
              rememberSelection(rows(model().shops));
              if(document.querySelector('.commerce-screen'))shell.render();
            }
            pending=null;
          }
        }finally{if(b.isConnected)b.disabled=false;}
        return;
      }
      if(a==='poll-new'){pollForm(id);return;}if(a==='repeat'){pollForm(null,id);return;}
      if(a==='vote'){const poll=rows(model().polls).find(x=>x.id===id);if(poll?.canVote&&poll.status==='voting'&&Number.isFinite(msToClose(poll))&&msToClose(poll)>0)await shell.submit({type:'commerce_vote',id,plan:b.dataset.plan});return;}
      if(a==='close'){
        const poll=rows(model().polls).find(x=>x.id===id);
        if(!staff()||poll?.status!=='voting'||msToClose(poll)>0||b._closing)return;
        b._closing=true;b.disabled=true;
        try{await shell.submit({type:'commerce_close',id});}finally{b._closing=false;}
        return;
      }
      if(a==='confirm'){if(staff())await shell.submit({type:'commerce_confirm',id});return;}
      if(a==='config'){configForm(id,b.dataset);return;}
      if(['route-stop-add','route-stop-remove','template-add','template-remove'].includes(a)){
        if(!staff())return;
        const f=b.closest('[data-commerce-form="config"]');
        if(a==='route-stop-add'&&f?.dataset.id==='route')f.querySelector('[data-commerce-route-stops]')?.insertAdjacentHTML('beforeend',routeStop());
        if(a==='route-stop-remove'&&f?.dataset.id==='route')b.closest('[data-commerce-route-stop]')?.remove();
        if(a==='template-add'&&f?.dataset.id==='template')f.querySelector('[data-commerce-template-components]')?.insertAdjacentHTML('beforeend',templateComponent());
        if(a==='template-remove'&&f?.dataset.id==='template')b.closest('[data-commerce-template-component]')?.remove();
        return;
      }
      if(a.startsWith('order-')){
        const o=rows(model().orders).find(x=>x.id===id),command=a.slice(6);if(!o||(o.actions||[]).every(x=>String(x).replace(/^commerce_/,'')!==command))return;
        if(o.category==='military'&&window.RimMilitary?.order?.(o,command))return;
        if(o.jobSpec&&window.RimEngineering?.handleOrder?.(o,command))return;
        let body=quoteCard(o,{logistics:true});
        if(o.components?.length)body+=select('component','Часть поставки',[['','Заказ целиком / по правилам'],...o.components.map(c=>[c.id,recordName(c.recipient||c.id)])]);
        if(['use','battle_start'].includes(command))body+=select('operation','Назначенная операция',operationChoices(o.side),o.operation);
        if(command==='prepare'&&['temporary','permanent','complex','support'].includes(o.category))body+=area('physicalIds','Реальные ID выделенных единиц по частям заказа (JSON)',JSON.stringify(Object.fromEntries((o.components||[]).map(c=>[c.id,[]])),null,2),'required')+note('Впишите фактические уникальные ID. Количество должно совпадать с составом каждой части; пустой список не создаёт силы.');
        if(command==='loss')body+=input('powerLoss','Частичная потеря мощности выбранной части (пусто — утрата выбранных частей целиком)','number','','min="0.01" step="any"');
        if(['withdraw','transfer'].includes(command))body+=select('route','Фактический маршрут',rows(model().routes).filter(x=>x.side===o.side).map(x=>[x.id,x.title||x.id]));
        if(command==='withdraw')body+=input('departedAt','Подтверждённое начало вывода, Москва','datetime-local','','required')+note('Слоты освобождаются только после реального завершения обратного маршрута.');
        if(command==='transfer')body+=select('recipient','Кому передать',rows(model().recipients).filter(x=>x.side===o.side).map(x=>[x.id,x.name||x.title||x.id]));
        if(command==='complete'&&['group','recon','sabotage'].includes(o.category))body+='<details><summary>Подтверждённые дополнительные сведения о результате</summary>'+area('result','Результат по схеме услуги (JSON, если требуется)','{}')+'</details>';
        body+=area('reason','Фактическое основание','','required maxlength="1000"');
        form('Исполнение заказа','order',id,body+input('command','','hidden',command),'Подтвердить');
      }
    }catch(ex){const error=document.querySelector('#form-error');if(error)error.textContent=ex.message;else shell.notify(ex.message);}finally{b.disabled=false;}
  });
  document.addEventListener('submit',async e=>{
    const f=e.target;if(!f.matches?.('[data-commerce-form]'))return;e.preventDefault();if(!live())return;
    const token=shell.accessKey?.(),version=Number(f.dataset.version);if(!token)return;
    const data=new FormData(f),d=Object.fromEntries(data),kind=f.dataset.commerceForm,id=f.dataset.id,button=f.querySelector('button[type="submit"]'),error=f.querySelector('#form-error');
    const wasDisabled=button.disabled;
    try{
      if(version!==shell.session().version||f.dataset.access!==token||f.dataset.shop!==currentShop()?.id)throw new Error('Доступ или состояние изменились. Откройте форму заново.');button.disabled=true;
      if(kind==='item'){
        const shop=currentShop();
        if(shop.id!=='cis_common'&&cart.length>=PLAN_LIMIT)throw new Error('В плане уже 3 позиции. Уберите одну, чтобы добавить другую.');
        const skuInfo=shop.catalog.find(x=>x.id===id);
        if(!skuInfo||!(shop.canPropose||shop.canPurchase))return;
        const issues=missingChoices(shop,skuInfo,d,true);
        if(issues.length)throw new Error(issues[0]);
        const item={sku:id,side:shop.side,shop:shop.id};for(const k of ['scale','recipient','route','operation','target','asset','cargo','cargoComponent'])if(d[k])item[k]=d[k];
        if(d.stage!==undefined&&d.stage!=='')item.stage=Number(d.stage);
        if(currentShop().id==='cis_common')await quote({type:'commerce_order',...item,budget:d.budget},f);
        else{
          const formation=f.querySelector('[data-commerce-formation]')?.dataset.commerceFormation;
          cart.push(item);shell.dismiss();shell.render();
          document.querySelector('.commerce-cart-row:last-child .commerce-ledger-line')?.classList.add('is-added');
          document.querySelector('[data-commerce-plan-count]')?.classList.add('is-added');
          const selector=formation?'[data-commerce="formation"]':'[data-commerce="item"]';
          const opener=Array.from(document.querySelectorAll(selector)).find(el=>el.dataset.id===(formation||id)&&!el.disabled);
          (opener||document.querySelector('[data-commerce="cart-jump"]'))?.focus({preventScroll:true});
          shell.notify('Добавлено в план · '+cart.length);
        }
        return;
      }
      if(kind==='plan'){
        const action={type:'commerce_plan',side:currentShop().side,items:cart.map(x=>({...x}))};
        if(d.budgetAmount!==undefined&&d.budgetAmount!==''){
          const categories=data.getAll('budgetCategories'),recipients=data.getAll('budgetRecipients');
          action.budget={amount:budgetNumber(d.budgetAmount,'Бюджет',true),startsAt:utc(d.budgetStart),endsAt:utc(d.budgetEnd),categories,recipients,packageLimits:packageLimits(f,data,categories,recipients)};
          if(d.perActorLimit!==undefined&&d.perActorLimit!=='')action.budget.perActorLimit=budgetNumber(d.perActorLimit,'Лимит на бойца',true);
        }
        if(!action.items.length&&!action.budget)throw new Error('Добавьте позиции или конкретный бюджет.');await quote(action,f);return;
      }
      if(kind==='poll'){const action={type:'commerce_poll',side:currentShop().side,plans:data.getAll('plans'),endsAt:utc(d.endsAt)};if(id)action.repeatOf=id;await shell.submit(action);return;}
      if(kind==='order'){const action={type:'commerce_'+d.command,id,reason:d.reason};for(const k of ['component','operation','route','recipient'])if(d[k])action[k]=d[k];if(d.physicalIds)action.physicalIds=JSON.parse(d.physicalIds);if(d.powerLoss)action.powerLoss=Number(d.powerLoss);if(d.departedAt)action.departedAt=utc(d.departedAt);if(d.result)action.result=JSON.parse(d.result);await shell.submit(action);return;}
      if(kind==='config'){
        let record={id:d.id,title:d.title};if(d.side)record.side=d.side;
        if(id==='template')record={...record,sku:d.sku,scale:d.scale||null,...templateFields(f),powerDelta:Number(d.powerDelta),approved:true};
        if(id==='route'){
          const local=data.has('local'),stops=data.getAll('waypoint'),source=local?d.destination:d.source;
          if(local&&!state().logistics)throw new Error('В текущей кампании режим местной наземной доставки не поддерживается.');
          if(!d.destination||(!local&&(!source||source===d.destination))||(local&&(d.source||stops.length)))throw new Error('Выберите отдельное отправление или отметьте местную доставку без отправления и промежуточных пунктов.');
          const path=local?[d.destination]:[source,...stops,d.destination];
          if(path.some(x=>!namedWorlds().some(([id])=>id===x))||new Set(path).size!==path.length)throw new Error('Укажите известные планеты без повторов.');
          if(Array.isArray(state().edges)&&path.some((dest,i)=>i>0&&!state().edges.some(edge=>Array.isArray(edge)&&edge.includes(dest)&&edge.includes(path[i-1]))))throw new Error('Между двумя соседними пунктами нет связи на карте.');
          const code=d.transport.trim(), known=actualTransports().find(x=>x.id===d.transportKnown&&x.side===d.side);
          if((code&&d.transportKnown)||(!code&&!known))throw new Error('Укажите один реальный транспорт выбранной стороны.');
          record={...record,source,destination:d.destination,path,durationHours:budgetNumber(d.durationHours,'Время в пути'),transport:known?.id||code,available:data.has('available')};
        }
        if(id==='assignment')record={...record,actor:d.actor,recipients:data.getAll('recipients'),operations:data.getAll('operations'),startsAt:utc(d.startsAt),endsAt:utc(d.endsAt)};
        if(id==='asset')record={...record,recipient:d.recipient,kind:d.assetKind,alive:data.has('alive'),damaged:data.has('damaged'),inBattle:data.has('inBattle'),repairAvailable:data.has('repairAvailable'),supplied:data.has('supplied'),location:d.location,repairPoint:d.repairPoint,...(d.repairPower!==''?{repairPower:Number(d.repairPower)}:{})};
        if(id==='repair_point')record={...record,planet:d.planet,domain:d.domain,position:d.position,physicalIds:d.physicalIds.split(',').map(x=>x.trim()).filter(Boolean),suitableKinds:data.getAll('suitableKinds'),controlled:data.has('controlled'),accessible:data.has('accessible'),powered:data.has('powered'),functional:data.has('functional'),...(d.hub?{hub:d.hub}:{}),...(d.dock?{dock:d.dock}:{})};
        if(id==='discount')record={...record,source:d.source,skus:data.getAll('skus'),amount:Number(d.amount),startsAt:utc(d.startsAt),endsAt:utc(d.endsAt),reason:d.reason};
        await shell.submit({type:'commerce_config',kind:id,record,...(id==='repair_point'?{reason:d.reason}:{})});
      }
    }catch(ex){if(token===shell.accessKey?.())error.textContent=ex.message||'Не удалось проверить покупку.'}finally{button.disabled=wasDisabled;}
  });
  window.RimCommerce={connect(api){shell=api},view,operationChoices,openDecision,openPlan,reconShortcut,decisionPlanLabel:planLabel,clear:clearSelection};
})();
