/* LEAD-034: physical construction and repairs use the existing funded procurement lifecycle. */
(() => {
  'use strict';
  let shell, pending = null;
  const rows = value => Array.isArray(value) ? value : Object.values(value || {});
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const state = () => shell?.session().state || {};
  const model = () => state().installations || {};
  const commerce = () => state().commerce || {};
  const live = () => !window.RIM_OFFLINE;
  const staff = () => Boolean(model().staff);
  const shops = () => rows(commerce().shops).filter(x => x.canPropose && x.id !== 'cis_common');
  const shop = side => shops().find(x => x.side === side);
  const detailed = () => staff() || shops().length > 0;
  const writable = side => live() && Boolean(shop(side));
  const templates = () => detailed() ? model().templates || {} : {};
  const units = () => rows(state().formations?.units);
  const sideName = side => ({republic:'Республика',cis:'КНС'}[side] || side || '—');
  const titleOf = value => value?.title || value?.name || value?.id || '—';
  const dockName=x=>x.title||x.name||('Орбитальный док · '+recordName(x.planet)+(x.zone?' · '+x.zone:''));
  const dockPositionLabel=(x,i)=>'Доковая позиция №'+(String(x).match(/:(?:dock|orbit):(\d+)$/)?.[1]||i+1);
  function dockPositions(dock){
    const used=new Set([...rows(model().jobs).filter(j=>!['completed','cancelled','lost'].includes(j.status)).flatMap(j=>j.spec?.dock===dock.id?j.spec.positions||[]:[]),
      ...rows(commerce().orders).filter(o=>!['completed','cancelled','lost','used','expired','withdrawn','quoted'].includes(o.status)).flatMap(o=>o.jobSpec?.dock===dock.id?o.jobSpec.positions||[]:[])]);
    return (dock.positions||[]).map((id,i)=>[id,dockPositionLabel(id,i)]).filter(([id])=>!used.has(id));
  }
  const recordName = id => titleOf(rows(model().objects).find(x => x.id === id) || rows(model().crews).find(x => x.id === id) || units().find(x => x.id === id) || rows(state().planets).find(x => x.id === id) || {id});
  const date = value => value ? (window.RimCampaign?.date ? window.RimCampaign.date(value) : new Date(value).toLocaleString('ru-RU', {timeZone:'Europe/Moscow'})) : '—';
  const numeric = value => value == null ? '—' : Number.isFinite(Number(value)) ? Number(value).toLocaleString('ru-RU', {maximumFractionDigits:2}) : '—';
  const types = {position:'Укреплённая огневая позиция',artillery:'Артиллерийская установка',antiAir:'Установка ПВО',antiLanding:'Установка ПДО',shield:'Защитный генератор щита',warehouse:'Склад',node:'Узел',factory:'Крупный завод'};
  const targets = {ground:'Наземные силы',armor:'Бронетехника',air:'Авиация',transport:'Транспорт',landing_transport:'Посадочные транспорты',external_artillery:'Внешний артиллерийский огонь',external_air:'Внешний авиационный огонь'};
  const statuses = {working:'Выполняются работы',paused:'Приостановлен',waiting:'Ожидает условий',paid:'Оплачен',delivered:'Доставлен',completed:'Завершён',cancelled:'Отменён',lost:'Утрачен',intact:'Целый',damaged:'Повреждён',destroyed:'Уничтожен',ready:'Готов',suppressed:'Подавлен'};
  const groups = {site:'Площадка',crew:'Бригада или расчёт',dock:'Ремонтный узел',ship:'Корабль и неисправности',object:'Фактический объект'};
  const collection = {site:'sites',crew:'crews',dock:'docks',ship:'ships',object:'objects'};
  const note = value => '<p class="line-hint">' + esc(value) + '</p>';
  const tag = value => '<span class="tag">' + esc(statuses[value] || value || '—') + '</span>';
  const button = (label, action, id = '', extra = '') => '<button type="button" class="btn-lite" data-engineering="' + esc(action) + '" data-id="' + esc(id) + '" ' + extra + '>' + esc(label) + '</button>';
  const input = (name, label, value = '', type = 'text', extra = '') => '<label class="field"><span>' + esc(label) + '</span><input name="' + esc(name) + '" type="' + type + '" value="' + esc(value) + '" ' + extra + '></label>';
  const area = (name, label, value = '', extra = '') => '<label class="field"><span>' + esc(label) + '</span><textarea name="' + esc(name) + '" ' + extra + '>' + esc(value) + '</textarea></label>';
  const select = (name, label, choices, value = '', extra = '') => '<label class="field"><span>' + esc(label) + '</span><select name="' + esc(name) + '" ' + extra + '>' + choices.map(([id,text]) => '<option value="' + esc(id) + '"' + (String(id) === String(value) ? ' selected' : '') + '>' + esc(text) + '</option>').join('') + '</select></label>';
  const check = (name, label, checked = false, extra = '') => '<label class="check"><input type="checkbox" name="' + esc(name) + '"' + (checked ? ' checked' : '') + ' ' + extra + '> ' + esc(label) + '</label>';
  const checks = (name, label, choices, selected = []) => '<fieldset class="engineering-checks"><legend>' + esc(label) + '</legend>' + choices.map(([id,text]) => check(name,text,selected.includes(id),'value="' + esc(id) + '"')).join('') + '</fieldset>';
  const pair = body => '<div class="pair">' + body + '</div>';
  const fields = (pairs, className = '') => '<dl class="engineering-facts ' + className + '">' + pairs.map(([label,value]) => '<div><dt>' + esc(label) + '</dt><dd>' + esc(value) + '</dd></div>').join('') + '</dl>';
  const worlds = () => rows(state().planets).map(x => [x.id,x.name || x.id]);
  const known = (list,id,label) => {const result = rows(list).find(x => x.id === id); if (!result) throw new Error('Выберите существующую запись: ' + label + '.'); return result;};
  const finite = (value,label,minimum=0) => {if (value === '' || value == null || !Number.isFinite(Number(value)) || Number(value) < minimum) throw new Error(label + ': требуется конечное число не меньше ' + minimum + '.'); return Number(value);};
  const required = (value,label) => {const result = String(value || '').trim(); if (!result) throw new Error('Заполните поле «' + label + '».'); return result;};
  const ids = value => [...new Set(String(value || '').split(/[\s,;]+/).map(x => x.trim()).filter(Boolean))];
  const checked = (data,name) => data.getAll(name).length > 0;
  const faultKey = (kind,id) => kind + ':' + id;
  const physicalShips = fleet => {
    const delivered = rows(state().formations?.families).flatMap(family => family.reservations || []).filter(x => x.recipient === fleet?.id && ['active','finishing'].includes(x.status)).flatMap(x => (x.physicalIds || []).map(id => ({id})));
    return [...(fleet?.roster || []),...delivered].filter((x,i,all) => all.findIndex(y => y.id === x.id) === i);
  };

  function purchaseCadenceBlock() {
    return state().ended||state().campaignInfo?.archived||state().cadence?.status==='closed'
      ?'Кампания завершена или находится в архиве. Покупки закрыты.':'';
  }

  function form(title, kind, id, body, submitLabel = 'Подтвердить', attributes = '', blocked = false) {
    pending = null;
    shell.modal(title, '<form class="fields engineering-form" data-engineering-form="' + esc(kind) + '" data-id="' + esc(id) + '" data-version="' + esc(shell.session().version) + '" data-access="' + esc(shell.accessKey?.() || '') + '" ' + attributes + '>' + body + '<div class="errorbox" role="alert"></div><button type="submit" class="btn primary"' + (blocked ? ' disabled' : '') + '>' + esc(submitLabel) + '</button></form>', 'Строительство и ремонт');
  }

  function objectCard(object) {
    const structure = object.kind === 'structure';
    const body = [['Планета',recordName(object.planet)],['Сектор',object.sector || 'Не указан'],['Позиция',object.position || object.site || 'Не указана']];
    if (structure) body.push(['Мощь P',numeric(object.power)],['Прочность H / Hmax',numeric(object.health) + ' / ' + numeric(object.maxHealth)],['Цели',(object.targetKinds || []).map(x => targets[x] || x).join(', ') || 'Не подтверждены']);
    body.push(['Готовность',object.operational ? 'Действует' : 'Не действует'],['Снабжение',object.supplied ? 'Есть' : 'Нет'],['Контроль',object.controlled ? 'Есть' : 'Нет']);
    if (structure) body.push(['Питание',object.powered ? 'Есть' : 'Нет'],['Расчёт',object.crewReady ? 'Готов' : 'Не готов'],['Базовый гарнизон',object.inBaseG ? 'Включён в базовый G' : 'Отдельный объект']);
    if (detailed() && object.crew) body.push(['Реальный расчёт',recordName(object.crew)]);
    if (detailed() && object.powerSource) body.push(['Источник питания',object.powerSource]);
    if (object.protectedObject) body.push(['Защищаемый объект',recordName(object.protectedObject)]);
    let actions = '';
    if (writable(object.side)) {
      const sku = !structure ? 'infrastructure_restore' : object.damageClass === 'destroyed' ? 'structure_rebuild' : 'structure_repair';
      if (['damaged','destroyed'].includes(object.damageClass) && (!structure || object.inBaseG === false)) actions += button(object.damageClass === 'destroyed' ? 'Смета восстановления' : 'Смета ремонта', 'buy', sku, 'data-side="' + esc(object.side) + '" data-object="' + esc(object.id) + '"');
    }
    if (staff() && live()) actions += button('Подтвердить состояние','configure','object','data-record="' + esc(object.id) + '"');
    return '<article class="engineering-card"><div class="engineering-heading"><h3>' + esc(object.title || types[object.type] || object.id) + '</h3>' + tag(object.damageClass || object.status) + '</div>' + note(object.id) + fields(body) + (object.suppressed ? note('Объект подавлен текущим эпизодом.') : '') + (actions ? '<div class="btn-row">' + actions + '</div>' : '') + '</article>';
  }

  function jobCard(job) {
    const spec = job.spec || {}, order = rows(commerce().orders).find(x => x.id === job.id), done = Math.max(0,Number(job.workSeconds) || 0), total = Math.max(0,Number(job.requiredSeconds) || 0);
    const percent = total ? Math.min(100,done / total * 100) : 0;
    const body = [['Объект',recordName(spec.objectId || spec.recipient)],['Планета',recordName(spec.planet)],['Оплаченная смета',numeric(job.price) + ' ОР'],['Оплата',date(order?.paidAt || job.paidAt)],['Начало работ',date(job.startedAt)],['Последний учёт',date(job.lastWorkAt)],['Зачтено работы',numeric(done / 3600) + ' из ' + numeric(total / 3600) + ' ч']];
    if (spec.builders) body.push(['Бригада',recordName(spec.builders)]);
    if (spec.crew) body.push(['Расчёт',recordName(spec.crew)]);
    if (spec.dock) body.push(['Ремонтный узел',spec.dock]);
    let actions = '';
    if (staff() && live() && !['completed','cancelled','lost'].includes(job.status)) {
      if (job.status === 'paused') actions += button('Возобновить после проверки','job','resume','data-job="' + esc(job.id) + '"');
      if (job.status === 'working') actions += button('Подтвердить завершение','job','complete','data-job="' + esc(job.id) + '"');
    }
    return '<article class="engineering-card"><div class="engineering-heading"><h3>' + esc(types[spec.type] || order?.title || (spec.kind === 'overhaul' ? 'Доковый ремонт флота' : job.id)) + '</h3>' + tag(job.status) + '</div><progress max="100" value="' + percent.toFixed(2) + '" aria-label="Выполненная работа"></progress>' + fields(body) + (job.pauseReason ? '<p class="engineering-pause">' + esc(job.pauseReason) + '</p>' : '') + (actions ? '<div class="btn-row">' + actions + '</div>' : '') + '</article>';
  }

  function renderCatalog() {
    if (!detailed()) return '';
    return shops().map(store => '<div class="engineering-shop"><h3>' + esc(sideName(store.side)) + '</h3><div class="engineering-catalog">' + Object.entries(templates()).map(([id,t]) => '<article class="engineering-card"><h4>' + esc(t.title || types[id]) + '</h4><strong class="engineering-price">' + esc(numeric(t.prices?.[store.side])) + ' ОР</strong>' + fields([['Работа',numeric(t.hours) + ' ч'],['P / Hmax',numeric(t.power) + ' / ' + numeric(t.maxHealth)],['Цели',(t.targetKinds || []).map(x => targets[x] || x).join(', ')]]) + (live() ? button('Подготовить смету','buy','structure_' + id,'data-side="' + esc(store.side) + '"') : '') + '</article>').join('') + '</div>' + (live() ? '<div class="btn-row engineering-services">' + button('Ремонт или восстановление установки','buy','structure_repair','data-side="' + esc(store.side) + '"') + button('Восстановление инфраструктуры','buy','infrastructure_restore','data-side="' + esc(store.side) + '"') + button('Доковый ремонт флота','buy','fleet_overhaul','data-side="' + esc(store.side) + '"') + '</div>' : '') + '</div>').join('');
  }

  function adminRegistry() {
    if (!staff()) return '';
    return '<details class="engineering-registry"><summary>Фактические площадки, люди и ремонтные узлы</summary>' + note('Стандартные площадки утверждаются автоматически. Здесь можно учесть особые объекты, реальный состав и повреждения.') + Object.entries(groups).map(([kind,label]) => '<section><div class="engineering-heading"><h3>' + esc(label) + '</h3>' + (live() ? button('Добавить запись','configure',kind) : '') + '</div>' + (rows(model()[collection[kind]]).filter(x=>kind!=='site'||!x.automatic).length ? '<div class="engineering-records">' + rows(model()[collection[kind]]).filter(x=>kind!=='site'||!x.automatic).map(record => '<div><span><strong>' + esc(titleOf(record)) + '</strong> · ' + esc(sideName(record.side)) + ' · ' + esc(recordName(record.planet || record.location)) + (kind === 'crew' ? ' · ' + esc((record.physicalIds || []).length) + ' чел.' : '') + (kind === 'dock' ? ' · ' + esc((record.positions || []).length) + ' поз.' : '') + '</span>' + (live() ? button('Открыть','configure',kind,'data-record="' + esc(record.id) + '"') : '') + '</div>').join('') + '</div>' : note('Пока нет подтверждённых записей.')) + '</section>').join('') + '</details>';
  }

  function render() {
    const objects = rows(model().objects), jobs = detailed() ? rows(model().jobs) : [];
    if (!objects.length && !detailed()) return '';
    return '<section class="panel engineering-panel"><h2>Строительство и ремонт</h2>' + note('Установки имеют отдельную прочность, расчёты, питание и сектор. Работы начинаются после фактической доставки; время остановки в срок не входит.') + (window.RIM_OFFLINE ? note('Снимок для просмотра. Изменения и закупки доступны на работающем сайте после входа.') : '') + renderCatalog() + '<h3>Фактические объекты</h3>' + (objects.length ? '<div class="engineering-grid">' + objects.map(objectCard).join('') + '</div>' : note('Объекты пока не зарегистрированы.')) + (detailed() ? '<h3>Оплаченные работы</h3>' + (jobs.length ? '<div class="engineering-grid">' + jobs.map(jobCard).join('') + '</div>' : note('Нет оплаченных инженерных работ. Подготовленные планы проходят общее закупочное голосование.')) : '') + adminRegistry() + '</section>';
  }

  function planet(id) {
    const objects = rows(model().objects).filter(x => x.planet === id), jobs = detailed() ? rows(model().jobs).filter(x => x.spec?.planet === id) : [];
    if (!objects.length && !jobs.length) return '';
    return '<section class="engineering-planet"><h3>Объекты и инженерные работы</h3><div class="engineering-grid">' + objects.map(objectCard).join('') + jobs.map(jobCard).join('') + '</div></section>';
  }

  function routeChoices(side, destination) {
    return rows(commerce().routes).filter(x => x.side === side && x.destination === destination && x.available===true && x.transport).map(x => [x.id,(x.title || x.id) + ' · ' + recordName(x.source) + ' → ' + recordName(x.destination) + ' · ' + numeric(x.durationHours) + ' ч']);
  }
  function chosenValue(choices, value) {return choices.some(x => String(x[0]) === String(value)) ? value : choices[0]?.[0] || '';}
  function purchasePlanet(side,preferred) {
    const planets=rows(state().planets),own=planets.filter(p=>p.owner===side);
    const id=own.some(p=>p.id===preferred)?preferred:!preferred&&own.length===1?own[0].id:'';
    const excluded=planets.find(p=>p.id===preferred&&p.owner!==side);
    const choices=[['','Выберите планету'],...own.map(p=>[p.id,titleOf(p)])];
    return {id,html:select('planet','Планета',choices,id,'required')+
      (excluded?note(excluded.name+' · для этой покупки нужен мир под контролем вашей стороны.'):''),
      needed:own.length?'Выберите свою планету для проверки условий.':'Нет планеты под контролем вашей стороны.'};
  }
  function protectedObjects(side,pid) {
    const actual = rows(model().objects).filter(x => x.side === side && x.planet === pid).map(x => [x.id,titleOf(x)]);
    const stages = rows(state().planets).find(x => x.id === pid)?.stages || [];
    return [...actual,...stages.filter(x => x.id && x.owner===side).map(x => [x.id,x.name || x.id])];
  }

  function groundReadiness(pid,side,type){
    const row=commerce().groundReadiness?.[pid];if(row?.side!==side)return '';
    const plot=row.sites?.[type],route=row.route;
    const label=reason=>String(reason||'').replace(/ (?:Покупка не списана|Заказ не списан)\.$/,'');
    const delivery=route?
      (route.source===route.destination?'Местная доставка · '+recordName(pid):recordName(route.source)+' → '+recordName(pid))+' · '+hourCount(route.durationHours):
      label(row.delivery)||'Не подтверждена';
    const checks=fields([
      ['Площадка, доступ и питание',plot?.status==='ready'?[plot.position,plot.powerSource].filter(Boolean).join(' · '):label(plot?.reason)||'Проверит сервер'],
      ['Строительная бригада',row.builders?label(row.builders):'Есть доступная бригада'],
      ['Расчёт установки',row.operators?(route?label(row.operators):'На планете не найден. Уточняется после подтверждения доставки.'):'Есть доступный расчёт'],
      ['Доставка материалов',delivery]
    ]);
    const manage=staff()&&(row.builders||row.operators)?button('К учёту исполнителей','configure','crew','data-side="'+esc(side)+'" data-planet="'+esc(pid)+'"'):'';
    return '<section aria-label="Что готово для строительства"><h3>Что готово для строительства</h3>'+checks+manage+'</section>';
  }
  function showPurchase(sku, side, values = {}) {
    if (!writable(side)) return false;
    const isFleet = sku === 'fleet_overhaul', isInfra = sku === 'infrastructure_restore', isRepair = ['structure_repair','structure_rebuild'].includes(sku);
    const type = sku.startsWith('structure_') ? sku.slice(10) : '';
    if (!isFleet && !isInfra && !isRepair && !templates()[type]) return false;
    let body = '', routePlanet='', readyBlock=''; const missing=[];
    if (isFleet) {
      const fleets = units().filter(x => x.side === side && x.kind === 'fleet' && !x.split && x.canCommand !== false
        && !['destroyed','closed','unplaced','repair','battle','combat','transit'].includes(x.status));
      const preferred=shell.selectedPlanet?.(), local=fleets.filter(x=>(x.planet||x.location)===preferred);
      const choices=fleets.map(x=>[x.id,titleOf(x)+' · '+recordName(x.planet||x.location)]);
      const recipient=values.recipient??(local.length===1?local[0].id:!preferred&&fleets.length===1?fleets[0].id:'');
      const fleet=fleets.find(x=>x.id===recipient), pid=fleet?.planet||fleet?.location;routePlanet=pid;
      const atPlanet = rows(model().docks).filter(x=>x.side===side&&x.planet===pid);
      const docks = atPlanet.filter(x=>x.working&&x.accessible&&x.controlled&&x.supplied&&x.positions?.length
        &&(!state().logistics||x.passportConfirmed==null||x.passportConfirmed===true&&x.safeApproach&&x.zone&&x.classes?.length));
      if(!fleets.length)missing.push('Нет доступного флота: нужен свой флот на подтверждённой позиции, которым вы вправе управлять. Флот в пути, в бою или на ремонте выбрать нельзя.');
      else if(!fleet)missing.push(preferred&&!local.length?'В выбранной системе нет доступного своего флота. Выберите флот по месту его фактического нахождения.':'Выберите собственный флот для проверки ремонтного дока.');
      else if(!pid)missing.push('Положение флота не подтверждено.');
      else if(!docks.length)missing.push(atPlanet.length?'В системе '+recordName(pid)+' нет готового ремонтного узла. Проверьте паспорт дока, доступ, снабжение и питание.':'Флот должен фактически прибыть в систему с работающим собственным доком.');
      else if(fleet.supplied===false)missing.push('Флот не обеспечен снабжением, доковый ремонт пока не назначается.');
      const choice=docks.find(x=>x.id===values.dock)|| (docks.length===1?docks[0]:null);
      const hub=rows(state().industry?.hubs).find(x=>x.planet===pid&&x.side===side&&x.dock);
      if(staff()&&atPlanet.length&&!docks.length&&hub)body+='<button type="button" class="btn-lite" data-resources="hub" data-id="'+esc(hub.id)+'">Открыть паспорт дока</button>';
      body += choices.length?select('recipient','Флот',[['','Выберите флот'],...choices],recipient,'required'):'';
      if(docks.length===1)body+='<input type="hidden" name="dock" value="'+esc(docks[0].id)+'">'+note('Ремонтный узел: '+dockName(docks[0]));
      else if(docks.length>1)body+=select('dock','Ремонтный узел',
        [['','Выберите ремонтный узел'],...docks.map(x=>[x.id,dockName(x)])],choice?.id||'','required');
      if(choice){
        const positions=dockPositions(choice);
        if(positions.length===1)body+='<input type="hidden" name="position" value="'+esc(positions[0][0])+'">'+note(positions[0][1]+' · доступна');
        else if(positions.length>1)body+=select('position','Свободная доковая позиция',[['','Выберите позицию'],...positions],values.position||'','required');
        else missing.push('Все подтверждённые ремонтные позиции этого узла заняты. Дождитесь завершения работ или выберите другой узел.');
        if(Array.isArray(model().ships)&&!model().ships.some(x=>x.side===side&&x.fleet===recipient&&x.location===pid&&x.alive===true
            &&(!state().logistics||choice.passportConfirmed==null||choice.classes?.includes(x.class))&&rows(x.faults).some(f=>f.damaged===true)))
          missing.push('Нет подтверждённых устранимых неисправностей уцелевших кораблей подходящего класса. Исправный или уничтоженный корабль не оформляется в ремонт.');
      }
      body += note('Стоимость зависит от подтверждённой ремонтной ведомости. Сервер покажет цену, состав и сроки до сохранения.');
    } else if (isRepair || isInfra) {
      const objects = rows(model().objects).filter(x => x.side === side && x.controlled && !x.inBattle
        && ['damaged','destroyed'].includes(x.damageClass) && (isInfra ? x.kind==='infrastructure' : x.kind==='structure'&&x.inBaseG===false));
      const target=purchasePlanet(side,values.planet??objects.find(x=>x.id===values.objectId)?.planet??shell.selectedPlanet?.());
      routePlanet=target.id;body+=target.html;
      const local=objects.filter(x=>x.planet===routePlanet);
      if(!routePlanet)missing.push(target.needed);
      else if(local.length) body += select('objectId','Что восстановить',[['','Выберите объект'],...local.map(x=>[x.id,titleOf(x)+' · '+(statuses[x.damageClass]||x.damageClass)])],
        local.some(x=>x.id===values.objectId)?values.objectId:local.length===1?local[0].id:'','required');
      else {
        missing.push(recordName(routePlanet)+' · '+(isInfra?'нет подтверждённых повреждённых объектов инфраструктуры.':'нет подтверждённых повреждённых или уничтоженных отдельных установок.'));
        const alternatives=[...new Set(objects.map(x=>recordName(x.planet)))];
        if(alternatives.length)body+=note('Подходящие объекты есть в других системах: '+alternatives.join(', ')+'.');
        body+=note('Ремонт появляется после подтверждения реального повреждения. Исправное отдельно не ремонтируется. Уничтоженное восстанавливается по полной смете, а не как ремонт уцелевшего.');
        if(staff())body+=button('Открыть учёт фактических объектов','configure','object');
      }
      body += note('Площадку, бригаду и доставку подберёт сайт. Утраченные запасы ремонт не вернёт.');
    } else {
      const target=purchasePlanet(side,values.planet??shell.selectedPlanet?.()), pid=target.id;routePlanet=pid;
      if(!pid) missing.push(target.needed);
      body += target.html;
      if(pid&&type==='shield'){
        const targets=protectedObjects(side,pid);
        if(targets.length)body+=select('protectedObject','Защищаемый объект',[['','Выберите объект'],...targets],values.protectedObject,'required');
        else{
          missing.push('На этой планете нет подтверждённого защищаемого объекта. Щит нельзя поставить без конкретной цели.');
          if(staff())body+=button('Открыть учёт защищаемого объекта','configure','object','data-side="'+esc(side)+'" data-planet="'+esc(pid)+'"');
        }
      }
      const price=templates()[type]?.prices?.[side];if(price!=null)body+=note('Базовая цена: '+numeric(price)+' ОР. Доставка и условия появятся в смете.');
      if(pid) {body+=note('Площадка утверждается автоматически. При расчёте проверяются доступ, питание, бригада и доставка.');readyBlock=groundReadiness(pid,side,type);body+=readyBlock;}
    }
    if(routePlanet&&(commerce().groundReadiness?.[routePlanet]?.delivery&&!isFleet&&!isInfra&&!isRepair||commerce().routes!=null&&!routeChoices(side,routePlanet).length)){
      if(!readyBlock) body+=note('До системы «'+recordName(routePlanet)+'» не видно подтверждённой доставки материалов. Без неё смета не пройдёт. Маршрут и транспорт подтверждает ведущий.');
      if(staff())body+='<button type="button" class="btn-lite" data-commerce="config" data-id="route" data-side="'+esc(side)+'" data-planet="'+esc(routePlanet)+'"'+(isFleet?' data-no-local="true"':'')+'>Открыть учёт маршрутов</button>';
    }
    const timeBlock=purchaseCadenceBlock();
    if(timeBlock)body+=note(timeBlock);
    else if(state().cadence&&state().cadence.status!=='active')body+=note('До старта можно проверить смету и сохранить черновик. Голосование откроется после активации кампании.');
    body+=missing.map(note).join('');
    body += note('Сначала смета, затем решение о покупке. Сейчас деньги не списываются.');
    form(isFleet ? 'Доковый ремонт флота' : isInfra ? 'Восстановление инфраструктуры' : isRepair ? 'Ремонт и восстановление установки' : types[type] || 'Строительство','purchase',sku,body,'Проверить полную смету','data-side="' + esc(side) + '" data-sku="' + esc(sku) + '"', Boolean(timeBlock||missing.length));
    return true;
  }

  function faultRow(id = '', fault = {}) {
    return '<div class="engineering-fault" data-engineering-fault-row>' + input('faultId','Уникальный ID неисправности',id,'text','required' + (id ? ' readonly' : '')) + select('faultKind','Тип',[['hull','Повреждение корпуса'],['system','Отдельная система']],fault.kind || 'hull') + pair(input('faultHealth','Восстановимые H',fault.health ?? '','number','required min="0" step="any"') + input('faultPower','Возвращаемая P',fault.powerDelta ?? '','number','required min="0" step="any"')) + check('faultDamaged','Неисправность сохраняется',fault.damaged === true) + (id ? note(fault.repairedBy ? 'Устранено оплаченной работой ' + fault.repairedBy : 'Зарегистрированный ID сохраняется в истории.') : button('Убрать строку','fault-remove')) + '</div>';
  }

  function configForm(kind, id = '', values = null) {
    if (!staff() || !live() || !collection[kind]) return;
    const existing = rows(model()[collection[kind]]).find(x => x.id === id) || {}, v = values || existing;
    let body = '', side = v.side || shops()[0]?.side || 'republic';
    if (kind !== 'ship') body += input('id','Уникальный ID',v.id || id,'text','required maxlength="120"' + (id ? ' readonly' : '')) + input('title','Название',v.title || '', 'text','maxlength="180"');
    body += select('side','Сторона',[['republic','Республика'],['cis','КНС']],side);
    if (['site','dock','object'].includes(kind)) body += select('planet','Планета',worlds(),v.planet,'required');
    if (kind === 'site') body += pair(input('sector','Реальный сектор',v.sector,'text','required') + input('position','Реальная позиция',v.position,'text','required')) + input('powerSource','Конкретный источник питания',v.powerSource,'text','required') + checks('suitable','Подходящие виды построек',[...Object.keys(templates()).map(x => [x,types[x]]),...(state().logistics ? [['economic','Экономический модуль E'],['repair_hub','Полевой ремонтный хаб']] : [])],v.suitable || []) + checks('targetKinds','Подтверждённые цели сектора',Object.entries(targets),v.targetKinds || []) + input('stage','Номер связанного объекта планеты (с нуля, если есть)',v.stage ?? '','number','min="0" step="1"') + ['controlled','accessible','supplied','powered'].map((key,i) => check(key,['Площадка под контролем','Есть доступ','Есть снабжение','Есть питание'][i],v[key] === true)).join('');
    if (kind === 'crew') body += select('kind','Назначение',[['builders','Строительная бригада'],['operators','Расчёт установки']],v.kind || 'builders') + select('location','Фактическое место',worlds(),v.location||v.planet,'required') + area('physicalIds','Реальные ID людей — по одному на строку',(v.physicalIds || []).join('\n'),'required') + check('available','Люди фактически доступны',v.available === true);
    if (kind === 'dock') body += area('positions','Уникальные ID реальных ремонтных позиций',(v.positions || []).join('\n'),'required') + ['working','accessible','controlled','supplied'].map((key,i) => check(key,['Узел работает','Есть доступ','Узел под контролем','Есть снабжение'][i],v[key] === true)).join('');
    if (kind === 'dock' && state().logistics) body += area('classes','Реальные допустимые классы кораблей',(v.classes || []).join('\n'),'required') + input('zone','Подтверждённая зона доков',v.zone || '','text','required') + check('safeApproach','Подход реально безопасен',v.safeApproach === true) + check('powered','Питание дока действует',v.powered === true);
    if (kind === 'ship') {
      const fleets = units().filter(x => x.kind === 'fleet' && x.side === side), fleetId = chosenValue(fleets.map(x => [x.id,titleOf(x)]),v.fleet), fleet = fleets.find(x => x.id === fleetId);
      const registered = rows(model().ships).filter(x => x.fleet === fleetId).map(x => ({id:x.id}));
      const physical = id ? registered.filter(x => x.id === id) : [...physicalShips(fleet),...registered].filter((x,i,all) => all.findIndex(y => y.id === x.id) === i);
      body += select('fleet','Реальный флот',fleets.map(x => [x.id,titleOf(x)]),fleetId,'required') + select('id','Корабль из фактического состава',physical.map(x => [x.id,x.id]),v.id || id,'required') + select('location','Фактическое место',worlds(),v.location || fleet?.planet,'required') + select('healthComponent','Компонент прочности',(fleet?.healthComponents || []).map(x => [x.id,x.id + ' · H ' + numeric(x.health) + ' / ' + numeric(x.maxHealth)]),v.healthComponent,'required') + input('recoverableHealth','Всего реально восстановимых H корабля',v.recoverableHealth ?? '','number','required min="0" step="any"') + check('alive','Корабль уцелел',v.alive === true) + '<fieldset><legend>Конкретные неисправности</legend><div data-engineering-faults>' + Object.entries(v.faults || {}).map(([fid,f]) => faultRow(fid,f)).join('') + '</div>' + button('Добавить неисправность','fault-add') + '</fieldset>' + note('Один ID обозначает одно реальное повреждение. Для отдельной системы H = 0. Прочность и мощь возвращаются только оплаченной работой; устранённый дефект не используется повторно.');
    }
    if (kind === 'ship' && state().logistics) body += input('shipClass','Подтверждённый класс этого реального корабля',v.class || '','text','required');
    if (kind === 'object') {
      const objectKind = v.kind || 'infrastructure', typeChoices = objectKind === 'structure' ? Object.keys(templates()).map(x => [x,types[x]]) : ['warehouse','node','factory'].map(x => [x,types[x]]);
      const objectType = chosenValue(typeChoices,v.type), t = templates()[objectType], siteChoices = rows(model().sites).filter(x => x.side === side && (!v.planet || x.planet === v.planet));
      body += select('kind','Вид объекта',[['infrastructure','Инфраструктура'],['structure','Военная установка']],objectKind) + select('type','Подтверждённый тип',typeChoices,objectType,'required') + select('site','Площадка',siteChoices.map(x => [x.id,titleOf(x)]),v.site,'required') + input('stage','Номер связанного объекта планеты (с нуля, если есть)',v.stage ?? '','number','min="0" step="1"');
      if (objectKind === 'structure') body += note('Утверждённый шаблон: P ' + numeric(t?.power) + ', Hmax ' + numeric(t?.maxHealth) + '.') + input('health','Фактическая H',v.health ?? '','number','required min="0" max="' + esc(t?.maxHealth) + '" step="any"') + check('inBaseG','Уже входит в базовый G',v.inBaseG === true) + select('crew','Реальный расчёт',[['','Не назначен'],...rows(model().crews).filter(x => x.side === side && x.kind === 'operators').map(x => [x.id,titleOf(x)])],v.crew) + checks('targetKinds','Подтверждённые цели',(t?.targetKinds || []).map(x => [x,targets[x]]),v.targetKinds || []) + (objectType === 'shield' ? select('protectedObject','Защищаемый объект',protectedObjects(side,v.planet),v.protectedObject) : '') + check('powered','Есть питание',v.powered === true) + check('crewReady','Расчёт готов',v.crewReady === true);
      else body += select('damageClass','Подтверждённый класс повреждения',[['intact','Целый'],['damaged','Повреждён'],['destroyed','Уничтожен']],v.damageClass || 'damaged');
      body += ['controlled','supplied','operational'].map((key,i) => check(key,['Объект под контролем','Есть снабжение','Объект фактически работает'][i],v[key] === true)).join('') + note('Здесь подтверждается состояние существующего объекта. Повышение H и возвращение работоспособности повреждённому объекту требуют оплаченного ремонта.');
    }
    body += area('reason','Основание подтверждения',values?.reason || '', 'required maxlength="1000"');
    form(groups[kind],'configure',kind,body,'Сохранить фактическое состояние','data-record="' + esc(id) + '"');
  }

  function readFaults(formElement, previous = {}) {
    const faults = {...previous}, seen = new Set();
    for (const row of formElement.querySelectorAll('[data-engineering-fault-row]')) {
      const field = name => row.querySelector('[name="' + name + '"]');
      const id = required(field('faultId').value,'ID неисправности');
      if (seen.has(id)) throw new Error('ID неисправности повторяется.'); seen.add(id);
      const kind = field('faultKind').value;
      faults[id] = {...(previous[id] || {}),kind,health:finite(field('faultHealth').value,'Восстановимые H'),powerDelta:finite(field('faultPower').value,'Возвращаемая P'),damaged:field('faultDamaged').checked};
      if (!['hull','system'].includes(kind) || (kind === 'system' && faults[id].health !== 0)) throw new Error('Укажите тип неисправности; отдельная система не восстанавливает H корпуса.');
    }
    return faults;
  }

  function configuration(kind,d,data,f) {
    const record = {id:required(d.id,'ID'),side:required(d.side,'Сторона')};
    if (d.title !== undefined) record.title = d.title.trim();
    if (['site','dock','object'].includes(kind)) record.planet = known(state().planets,d.planet,'планета').id;
    if (d.stage !== undefined && d.stage !== '') {record.stage = finite(d.stage,'Номер объекта'); if (!Number.isInteger(record.stage)) throw new Error('Номер объекта должен быть целым.');}
    if (kind === 'site') Object.assign(record,{sector:required(d.sector,'Сектор'),position:required(d.position,'Позиция'),powerSource:required(d.powerSource,'Питание'),suitable:data.getAll('suitable'),targetKinds:data.getAll('targetKinds'),controlled:checked(data,'controlled'),accessible:checked(data,'accessible'),supplied:checked(data,'supplied'),powered:checked(data,'powered')});
    else if (kind === 'crew') Object.assign(record,{kind:d.kind,location:known(state().planets,d.location,'место').id,physicalIds:ids(d.physicalIds),available:checked(data,'available')});
    else if (kind === 'dock') {Object.assign(record,{positions:ids(d.positions),working:checked(data,'working'),accessible:checked(data,'accessible'),controlled:checked(data,'controlled'),supplied:checked(data,'supplied')});if (state().logistics) Object.assign(record,{classes:ids(d.classes),zone:required(d.zone,'Зона доков'),safeApproach:checked(data,'safeApproach'),powered:checked(data,'powered')});}
    else if (kind === 'ship') {
      const fleet = known(units(),d.fleet,'флот'), previous = rows(model().ships).find(x => x.id === d.id);
      if (fleet.kind !== 'fleet' || fleet.side !== d.side || !physicalShips(fleet).some(x => x.id === d.id) && !previous) throw new Error('Корабль должен находиться в подтверждённом составе своего флота.');
      Object.assign(record,{fleet:fleet.id,location:known(state().planets,d.location,'место').id,healthComponent:known(fleet.healthComponents,d.healthComponent,'компонент H').id,alive:checked(data,'alive'),recoverableHealth:finite(d.recoverableHealth,'Восстановимые H'),faults:readFaults(f,previous?.faults || {})});
      if (state().logistics) record.class = required(d.shipClass,'Класс корабля');
    } else if (kind === 'object') {
      const site = known(model().sites,d.site,'площадка');
      if (site.side !== d.side || site.planet !== d.planet) throw new Error('Площадка должна относиться выбранной стороне и планете.');
      Object.assign(record,{kind:d.kind,type:d.type,site:site.id,sector:site.sector,position:site.position,powerSource:site.powerSource,controlled:checked(data,'controlled'),supplied:checked(data,'supplied'),operational:checked(data,'operational')});
      if (d.kind === 'structure') {
        const t = templates()[d.type]; if (!t) throw new Error('Выберите утверждённый тип установки.');
        const health = finite(d.health,'Фактическая H'); if (health > t.maxHealth) throw new Error('H не превышает исходную Hmax.');
        Object.assign(record,{power:t.power,maxHealth:t.maxHealth,health,inBaseG:checked(data,'inBaseG'),powered:checked(data,'powered'),crewReady:checked(data,'crewReady'),crew:d.crew || '',targetKinds:data.getAll('targetKinds'),damageClass:health === 0 ? 'destroyed' : health < t.maxHealth ? 'damaged' : 'intact'});
        if (d.type === 'shield') record.protectedObject = required(d.protectedObject,'Защищаемый объект');
      } else record.damageClass = d.damageClass;
    } else throw new Error('Неизвестный вид записи.');
    return {type:'installations_configure',kind,record,reason:required(d.reason,'Основание')};
  }

  function purchaseAction(sku,side,d) {
    const store = shop(side); if (!store) throw new Error('Командирская закупка недоступна.');
    const item = {sku,side,shop:store.id};
    if (sku==='fleet_overhaul') {
      item.recipient=required(d.recipient,'Флот'); item.dock=required(d.dock,'Ремонтный узел'); if(d.position)item.position=d.position;
    } else if (['structure_repair','structure_rebuild','infrastructure_restore'].includes(sku)) {
      const object=known(model().objects,d.objectId,'повреждённый объект');
      item.objectId=object.id;
      if(sku!=='infrastructure_restore')item.sku=object.damageClass==='destroyed'?'structure_rebuild':'structure_repair';
    } else {
      item.planet=required(d.planet,'Планета');
      if(sku==='structure_shield')item.protectedObject=required(d.protectedObject,'Защищаемый объект');
    }
    return {type:'commerce_plan',side,items:[item]};
  }

  const hourCount=n=>numeric(n)+' '+({one:'час',few:'часа',many:'часов',other:'часа'}[new Intl.PluralRules('ru').select(Number(n))]);
  function quoteReadiness(item){
    const spec=item.jobSpec||{}, details=[];
    if(spec.site){
      if(spec.position)details.push(['Площадка',spec.position]);
      if(spec.sector)details.push(['Сектор',spec.sector]);
      details.push(['Доступ и питание','Сервер подтвердил для этой сметы'+(spec.powerSource?' · '+spec.powerSource:'')]);
    } else if(spec.position)details.push(['Позиция',spec.position]);
    if(spec.builders)details.push(['Подтверждённая строительная бригада',recordName(spec.builders)]);
    if(spec.crew)details.push(['Подтверждённый расчёт',recordName(spec.crew)]);
    if(spec.dock)details.push(['Подтверждённый док',titleOf(rows(model().docks).find(x=>x.id===spec.dock)||{id:spec.dock})]);
    for(const c of rows(item.components)){
      if(!c.route||!c.source||!c.destination)continue;
      const endpoints=c.source===c.destination?'Местная доставка · '+recordName(c.destination):recordName(c.source)+' → '+recordName(c.destination);
      const transport=[...rows(state().logistics?.ships),...rows(model().ships)].find(x=>x.id===c.transport);
      const readableTransport=transport?.title||transport?.name;
      details.push(['Подтверждённая доставка',endpoints+(c.durationHours!=null?' · '+hourCount(c.durationHours):'')+(readableTransport?' · '+readableTransport:'')]);
    }
    return details;
  }
  async function quote(action) {
    const token = shell.accessKey?.(), version = shell.session().version;
    pending = null;
    if (!token || !writable(action.side)) return;
    const old = new Set(rows(commerce().plans).map(x => x.id));
    const response = await shell.fetch('/api/preview',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':shell.session().csrf || ''},body:JSON.stringify({action,version})});
    if (token !== shell.accessKey?.() || version !== shell.session().version || !writable(action.side)) return;
    const plan = rows(response.state?.commerce?.plans).find(x => !old.has(x.id));
    if (!plan) throw new Error('Сервер не вернул проверенную смету.');
    pending = {action,token,version};
    shell.modal('Проверенная инженерная смета','<div class="stack">' + (plan.items || []).map(item => '<article class="engineering-card"><h3>' + esc(item.title || types[item.jobSpec?.type] || item.sku) + '</h3>' + fields([['Полная цена',numeric(item.price) + ' ОР'],['Время работ',item.durationHours!=null?hourCount(item.durationHours):'Не подтверждено'],['Планета',recordName(item.jobSpec?.planet || item.planet)],...quoteReadiness(item),...((item.jobSpec?.kind!=='construction'&&(item.jobSpec?.objectId || item.objectId || item.recipient))?[['Объект',recordName(item.jobSpec?.objectId || item.objectId || item.recipient)]]:[])]) + (item.jobSpec?.manifest ? note('В смете кораблей: ' + item.jobSpec.manifest.length + '.') : '') + '</article>').join('') + '<strong class="engineering-total">Всего ' + esc(numeric(plan.total)) + ' ОР</strong>' + note('Готовность подтверждена на момент сметы. Перед исполнением условия проверяются снова.') + note('План сохраняется для закупочного голосования. Списание ОР и запуск работ выполняются на отдельных этапах после принятия плана.') + '<div class="errorbox" role="alert"></div>' + button('Сохранить план для голосования','commit') + '</div>','Проверка сервера');
  }

  function handleOrder(order, command) {
    if (!order?.jobSpec || order.category === 'military' || !live()) return false;
    if (!staff()) return true;
    if (!(order.actions || []).some(x => String(x).replace(/^commerce_/,'') === command)) return true;
    const spec = order.jobSpec;
    let body = fields([['Заказ',order.title || order.id],['Смета',numeric(order.price) + ' ОР'],['Оплата',date(order.paidAt)],['Работа',numeric(order.durationHours) + ' ч']]);
    if (command === 'prepare' && Object.values(order.composition || {}).some(value => Number(value) > 0)) {
      body += note('Укажите реальные ID выделенного оборудования. Количество сверяется с утверждённым составом каждой части поставки.');
      for (const part of order.components || []) body += area('equipment:' + part.id,'Фактическое оборудование · ' + (part.id || ''),'','required');
    }
    if (spec.kind === 'overhaul') body += note('Корабли и неисправности уже закреплены принятой сметой. Завершение возвращает только фактически восстановимые H и P.');
    body += area('reason','Подтверждённые материалы, условия и результат','','required maxlength="1000"');
    form('Исполнение инженерного заказа','order',order.id,body,'Подтвердить','data-command="' + esc(command) + '"');
    return true;
  }

  async function perform(buttonElement) {
    const {engineering:action,id,side,record,object,job} = buttonElement.dataset;
    if (!live()) return;
    if (action === 'buy') {showPurchase(id,side,{objectId:object}); return;}
    if (action === 'configure') {configForm(id,record,{side,planet:buttonElement.dataset.planet}); return;}
    if (action === 'prepare-cadence') {
      if(state().cadence?.canManage&&state().cadence?.needsT0)window.RimCampaign?.calendar?.();
      return;
    }
    if (action === 'fault-add') {if (staff()) buttonElement.closest('form')?.querySelector('[data-engineering-faults]')?.insertAdjacentHTML('beforeend',faultRow()); return;}
    if (action === 'fault-remove') {if (staff()) buttonElement.closest('[data-engineering-fault-row]')?.remove(); return;}
    if (action === 'job') {
      if (!staff()) return;
      const current = known(model().jobs,job,'работа');
      if (!['resume','complete'].includes(id)) return;
      form(id === 'resume' ? 'Возобновление работы' : 'Завершение работы','job',current.id,jobCard(current) + area('reason','Фактическое основание','','required'),'Подтвердить','data-command="' + esc(id) + '"'); return;
    }
    if (action === 'commit') {
      if (!pending) return;
      if (pending.token !== shell.accessKey?.() || pending.version !== shell.session().version || !writable(pending.action.side)) {pending = null; throw new Error('Доступ или состояние изменились. Проверьте смету заново.');}
      buttonElement.disabled = true;
      try {const current = pending; if (await shell.submit(current.action)) pending = null;} finally {buttonElement.disabled = false;}
    }
  }

  function handle(target) {
    const element = target?.closest?.('[data-engineering]'); if (!element || !shell) return false;
    perform(element).catch(error => {const box = document.querySelector('.engineering-form .errorbox') || document.querySelector('.modal .errorbox'); if (box) box.textContent = error.message; else shell.notify?.(error.message);});
    return true;
  }

  document.addEventListener('change', event => {
    const formElement = event.target.closest?.('[data-engineering-form]'); if (!formElement || !live()) return;
    const data = new FormData(formElement), values = Object.fromEntries(data), kind = formElement.dataset.engineeringForm;
    if (formElement.dataset.access !== shell.accessKey?.() || Number(formElement.dataset.version) !== shell.session().version) return;
    if (kind === 'purchase' && ['objectId','recipient','dock','planet'].includes(event.target.name)) {
      for (const [key] of data) if (key === 'targetKinds' || key.startsWith('hull:') || key.startsWith('systems:')) values[key] = data.getAll(key);
      showPurchase(formElement.dataset.sku,formElement.dataset.side,values);
      document.querySelector('[data-engineering-form="purchase"]')?.elements.namedItem(event.target.name)?.focus({preventScroll:true});
    }
    if (kind === 'configure' && (['side','planet','kind','type','fleet'].includes(event.target.name) || formElement.dataset.id === 'ship' && event.target.name === 'id')) {
      for (const name of ['suitable','targetKinds']) values[name] = data.getAll(name);
      for (const name of ['controlled','accessible','supplied','powered','available','working','alive','crewReady','inBaseG','operational','safeApproach']) values[name] = checked(data,name);
      for (const name of ['physicalIds','positions','classes']) if (values[name] !== undefined) values[name] = ids(values[name]);
      if (formElement.dataset.id === 'ship') {
        if (event.target.name === 'id') {const chosen = rows(model().ships).find(x => x.id === values.id); configForm('ship',chosen?.id || '',chosen || {...values,faults:{},recoverableHealth:'',healthComponent:'',alive:false}); return;}
        if (['side','fleet'].includes(event.target.name)) {configForm('ship','',{...values,id:'',faults:{},recoverableHealth:'',healthComponent:'',alive:false}); return;}
        try {values.faults = readFaults(formElement,rows(model().ships).find(x => x.id === values.id)?.faults || {});} catch (error) {formElement.querySelector('.errorbox').textContent = error.message; return;}
      }
      configForm(formElement.dataset.id,formElement.dataset.record,values);
    }
  });

  document.addEventListener('submit',async event => {
    const f = event.target; if (!f.matches?.('[data-engineering-form]')) return;
    event.preventDefault(); if (!live() || !shell) return;
    const data = new FormData(f), d = Object.fromEntries(data), kind = f.dataset.engineeringForm, error = f.querySelector('.errorbox'), submit = f.querySelector('button[type="submit"]');
    const wasDisabled=submit?.disabled;
    try {
      if (!shell.accessKey?.() || f.dataset.access !== shell.accessKey() || Number(f.dataset.version) !== shell.session().version) throw new Error('Доступ или состояние изменились. Откройте форму заново.');
      if (kind === 'purchase') {
        if (!writable(f.dataset.side)) return;
        const sku=f.dataset.sku, issue=purchaseCadenceBlock();
        if (issue) {if(error) error.textContent=issue; return;}
        submit.disabled = true;
        await quote(purchaseAction(sku,f.dataset.side,d,data));
        return;
      }
      if (!staff()) return;
      submit.disabled = true;
      if (kind === 'configure') await shell.submit(configuration(f.dataset.id,d,data,f));
      if (kind === 'job') {
        if (!['complete','resume'].includes(f.dataset.command)) return;
        known(model().jobs,f.dataset.id,'работа');
        await shell.submit({type:'installations_' + f.dataset.command,id:f.dataset.id,reason:required(d.reason,'Основание')});
      }
      if (kind === 'order') {
        const order = known(commerce().orders,f.dataset.id,'заказ'), command = f.dataset.command;
        if (!order.jobSpec || !(order.actions || []).some(x => String(x).replace(/^commerce_/,'') === command)) throw new Error('Этап заказа изменился. Откройте его заново.');
        const action = {type:'commerce_' + command,id:order.id,reason:required(d.reason,'Основание')};
        if (command === 'prepare' && Object.values(order.composition || {}).some(value => Number(value) > 0)) action.physicalIds = Object.fromEntries((order.components || []).map(part => [part.id,ids(d['equipment:' + part.id])]));
        await shell.submit(action);
      }
    } catch (problem) {if (error) error.textContent = problem.message; else shell.notify?.(problem.message);} finally {if (submit) submit.disabled = wasDisabled;}
  });

  window.RimEngineering = {init(context){shell = context;},render,planet,handle,showPurchase,handleOrder,clear(){pending = null;}};
})();
