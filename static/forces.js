/* The roster combines authorized position, integrity and order projections. */
(() => {
  'use strict';

  const tabs = { roster:'Соединения', battles:'Бои и гарнизоны', reserve:'Резерв', history:'Задачи и история' };
  const sides = { republic:'Республика', cis:'КНС' };
  const kinds = { army:'Армия', battalion:'Батальон', fleet:'Флот', group:'Отдельная группа' };
  const statuses = {
    ready:'На позиции', arrived:'Прибыл', unplaced:'Позиция не задана', assigned:'Направление назначено',
    transit:'В пути', delayed:'Прибытие задержано', battle:'В бою', combat:'В бою', active:'В бою',
    repair:'На ремонте', split:'Разделено', aggregate:'Сводное соединение', destroyed:'Небоеспособно',
    ordered:'Отход назначен', blocked:'Отход заблокирован', retreat_blocked:'Отход заблокирован',
    loading:'Погрузка', evacuating:'Эвакуация', interrupted:'Переход прерван'
  };
  const warningStates = new Set(['unplaced','delayed','repair','destroyed','blocked','retreat_blocked','interrupted']);
  const rows = value => Array.isArray(value) ? value : Object.values(value || {});
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const plain = value => typeof value === 'string' ? value : '';
  const normalize = value => String(value ?? '').toLocaleLowerCase('ru').replaceAll('ё','е').trim();
  const date = value => window.RimCampaign.date(value);
  const worlds = (state, id) => state.planets?.find(planet => planet.id === id);
  const names = (state, route) => Array.isArray(route) ? route.map(id => worlds(state,id)?.name || 'Система не раскрыта') : [];
  const actionable = state => !window.RIM_OFFLINE && !state.ended && !state.campaignInfo?.archived;

  let host, identity, tab = 'roster', selected = '';
  const filters = {query:'', type:'all', side:'all', status:'all'};

  function resetFilters() {
    Object.assign(filters, {query:'', type:'all', side:'all', status:'all'});
  }

  function roster(state) {
    const units = new Map();
    const sources = [
      ['formation', rows(state.formations?.units)],
      ['council', rows(state.council?.units)],
      ['combat', rows(state.combat?.units)]
    ];
    for (const [source, records] of sources) {
      for (const row of records) {
        if (!row?.id || row.sighting) continue;
        if (state.access && !state.access.admin && row.side !== state.access.side) continue;
        const entry = units.get(row.id) || {id:row.id, side:row.side};
        if (entry.side !== row.side) continue;
        entry[source] = row;
        units.set(row.id, entry);
      }
    }

    return Array.from(units.values(), unit => {
      const {formation, council, combat} = unit;
      // The council adjusts starting readiness in its projection. Combat
      // overrides physical status only for confirmed retreat or destruction.
      const physical = council || formation || combat;
      const split = Boolean(formation?.split && !formation.parentId || physical.status === 'split');
      const aggregate = split || physical.aggregate === true || unit.id === 'rep_army4';
      const battle = rows(state.council?.pendingBattles).find(row => row.unit === unit.id && row.side === unit.side);
      const withdrawal = window.RimCombat.formationRetreat(state, unit);
      const retreat = withdrawal?.record;
      let status = physical.status;
      if (physical.inBattle || battle || combat?.status === 'battle') status = 'battle';
      if (combat?.status === 'destroyed') status = 'destroyed';
      if (retreat) status = retreat.status;
      if (aggregate) status = split ? 'split' : 'aggregate';
      if (status === 'ready' && !physical.planet) status = 'unplaced';
      const moving = ['transit','interrupted'].includes(status);
      const delayed = status === 'transit' && Boolean(physical.arrivalBlocked);
      if (delayed) status = 'delayed';
      const planet = aggregate || moving || ['unplaced','closed'].includes(status) ? null : worlds(state, physical.planet);
      const origin = worlds(state, retreat?.origin || physical.origin)?.name;
      const destination = worlds(state, retreat?.destination || retreat?.plan?.route?.at(-1) || physical.objective)?.name;
      const position = planet?.name || (moving ? 'В перелёте' : aggregate ? 'Позиции по частям' :
        physical.planet && status !== 'unplaced' ? 'Система не раскрыта' : 'Позиция не задана');
      const name = formation?.name || physical.name || 'Соединение';
      const kind = formation?.kind || physical.kind;
      const reason = withdrawal?.reason || plain(physical.arrivalBlocked) || plain(physical.blockReason);
      return {...unit, physical, aggregate, battle, retreat, status, moving, planet, origin, destination, position, name, kind, reason,
        autonomous: Boolean(council?.autonomous ?? formation?.autonomous),
        label: statuses[status] || 'Нет сведений',
        attention: !aggregate && (warningStates.has(status) || physical.available === false || physical.supplied === false || Boolean(reason))
      };
    }).filter(unit => unit.status !== 'closed');
  }

  function visibleUnits(units) {
    const query = normalize(filters.query);
    return units.filter(unit => {
      if (filters.type === 'fleet' && unit.kind !== 'fleet') return false;
      if (filters.type === 'ground' && unit.kind === 'fleet') return false;
      if (filters.side !== 'all' && unit.side !== filters.side) return false;
      if (filters.status === 'moving' && !unit.moving) return false;
      if (filters.status === 'attention' && !unit.attention) return false;
      return !query || normalize([unit.name, unit.position, unit.origin, unit.destination, sides[unit.side]].join(' ')).includes(query);
    });
  }

  function matchSelection(units) {
    const unit = units.find(item => item.id === selected) || units[0];
    selected = unit?.id || '';
    return unit;
  }

  function selectOptions(options, value) {
    return options.map(([id,label]) => `<option value="${esc(id)}"${id===value?' selected':''}>${esc(label)}</option>`).join('');
  }

  function statusText(unit) {
    const tone = unit.attention ? 'attention' : unit.moving ? 'moving' : unit.status === 'ready' || unit.status === 'arrived' ? 'ready' : 'neutral';
    return `<span class="forces-state" data-tone="${tone}">${esc(unit.label)}</span>`;
  }

  function rosterChoices(units, showSides) {
    if (!units.length) return '';
    const items = units.map(unit => {
      const text = unit.moving ? (unit.destination ? 'Курс на '+unit.destination : 'Назначение уточняется') : unit.position;
      const subtitle = [showSides?sides[unit.side]:'', text!==unit.label?text:''].filter(Boolean).join(' · ');
      return `<li><button type="button" class="forces-unit" data-forces-unit="${esc(unit.id)}" data-side="${esc(unit.side)}" aria-pressed="${unit.id===selected}" aria-controls="forces-dossier">
        <span><strong>${esc(unit.name)}</strong>${subtitle?`<small>${esc(subtitle)}</small>`:''}</span>
        ${statusText(unit)}</button></li>`;
    }).join('');
    const options = units.map(unit => [unit.id, unit.name]);
    return `<ul class="forces-unit-list">${items}</ul>
      <select class="forces-mobile-picker" id="forces-picker" aria-label="Выбрать соединение">${selectOptions(options, selected)}</select>`;
  }

  function nextBallot(state, unit) {
    if (!actionable(state) || window.RimStart.phase(state) !== 'active') return null;
    return rows(state.council?.polls).filter(poll => poll.unit === unit.id && poll.side === unit.side && poll.canVote &&
      !poll.closed && !poll.retired && !poll.needsAuthorityReview && Date.parse(poll.end) > Date.now() &&
      poll.options?.some(option => option.eligible)).sort((a,b) => Date.parse(a.end)-Date.parse(b.end))[0];
  }

  function nextDeadline(state, unit, ballot) {
    const {physical, retreat, status} = unit;
    if (unit.aggregate || window.RimStart.phase(state) === 'closed') return null;
    if (['delayed','interrupted','blocked','retreat_blocked'].includes(status)) return ['Срок прибытия', null, 'Уточняется'];
    if (unit.moving) return ['Расчётное прибытие', retreat?.arrivalAt || physical.readyAt, 'Не подтверждено'];
    if (status === 'loading') return ['Окончание погрузки', retreat?.loadingUntil, 'Уточняется'];
    if (status === 'ordered') return ['Начало отхода', null, 'Ожидает подтверждения'];
    if (status === 'battle' && unit.battle) return ['Срок реакции', unit.battle.deadline, 'Уточняется'];
    if (window.RimStart.phase(state) !== 'active' || ['destroyed','split','unplaced'].includes(status)) return null;

    const deadlines = [];
    if (ballot) deadlines.push(['Закрытие голосования',ballot.end]);
    const slot = state.cadence?.slots?.[unit.id==='rep_army5'?'sortie':unit.side];
    if (unit.id !== 'rep_army4' && slot?.end) {
      deadlines.push([unit.id==='rep_army5'?'Граница окна вылетов':'Следующий цикл стороны',slot.end]);
    }
    return deadlines.filter(([,end]) => Date.parse(end)>Date.now()).sort((a,b) => Date.parse(a[1])-Date.parse(b[1]))[0];
  }

  function assignment(state, unit, standing) {
    const {physical, retreat, status} = unit;
    if (retreat) return [retreat.status==='transit'?'Отход в пути':unit.label,''];
    if (unit.moving) return [status==='delayed'?'Переброска задержана':'Переброска выполняется',''];
    if (['battle','combat','active'].includes(status)) return ['Соединение в бою',plain(unit.battle?.task || physical.task)];
    if (physical.engineeringLock || status === 'repair') return ['Соединение занято ремонтом',''];
    if (physical.militaryTask) return ['Соединение выполняет специальную задачу',''];
    if (status==='destroyed' || status==='split') return ['Новый приказ недоступен',''];
    if (status==='assigned' && unit.destination) return ['Направление назначено', 'Цель — '+unit.destination];
    if (standing.order) {
      const orderTitle = standing.order.needsAuthorityReview?'Приказ ожидает проверки':standing.label;
      const target = worlds(state, standing.order.planet)?.name;
      const task = plain(standing.order.task);
      return [orderTitle, [target ? 'Цель — '+target : '', task==='Переброска в систему '+target?'':task].filter(Boolean).join(' · ')];
    }
    const arrived = unit.combat?.retreat?.status==='arrived' || physical.order?.action==='move' && physical.order?.status==='completed';
    const task = plain(physical.task || unit.formation?.task);
    if (arrived && (!task || physical.action==='move' || task.startsWith('Переброска в систему '))) return ['Прибытие подтверждено',''];
    return task ? ['Текущая задача',task] : ['Отдельного приказа нет',''];
  }

  function positionDetail(unit) {
    const combat = unit.combat;
    if (!unit.planet || combat?.planet !== unit.planet.id || !Number.isInteger(combat.stage)) return '';
    return unit.planet.stages?.[combat.stage]?.name || '';
  }

  function routeDetail(state, unit, order) {
    const actualRoute = unit.moving ? unit.physical.route || unit.retreat?.route ||
      (unit.retreat?.departedAt ? unit.retreat.plan?.route : null) : null;
    const plannedRoute = unit.retreat?.plan?.route || (!unit.retreat && !unit.moving ? order?.route : null);
    const path = names(state, actualRoute?.length > 1 ? actualRoute : plannedRoute);
    if (path.length > 1) return `<div class="forces-route"><span>${actualRoute?.length>1?'Маршрут':'Запланированный маршрут'}</span><p>${esc(path.join(' → '))}</p></div>`;
    const direction = unit.origin && unit.destination ? `${unit.origin} → ${unit.destination}` : unit.destination;
    return direction && (unit.moving || unit.retreat) ? `<div class="forces-route"><span>Направление</span><p>${esc(direction)}</p></div>` : '';
  }

  function councilButton(label, action, id, primary = false) {
    return `<button type="button" class="btn ${primary?'primary':'btn-lite'}" data-council="${action}" data-uid="${esc(id)}">${label}</button>`;
  }

  function actionNote(state, unit, standing, hasPrincipalAction) {
    if (!actionable(state)) return '';
    const {physical, retreat, combat, formation} = unit;
    if ((combat?.retreatLocked || formation?.retreatLocked) && !retreat) return 'До возвращения в строй нельзя начать новое наступление.';
    if (unit.autonomous && !state.council?.staff) return 'Соединение действует самостоятельно по своему циклу.';
    if (standing.block && !hasPrincipalAction && !unit.reason) return standing.block;
    if (physical.canCommand && physical.supplied === false && standing.canSet) return 'Без снабжения доступны удержание и задачи по восстановлению.';
    return '';
  }

  function dossier(state, unit, openSections = []) {
    if (!unit) return '<div class="panel forces-empty"><h2>Нет соединений в списке</h2><p>Попробуйте изменить поиск или сбросить фильтры.</p><button class="btn btn-lite" type="button" data-forces-reset>Сбросить фильтры</button></div>';
    const {physical, formation, combat} = unit;
    const stats = {...combat, ...formation};
    const standing = window.RimCouncil.formationOrder(state,unit.council);
    const ballot = nextBallot(state,unit);
    const [title, description] = assignment(state,unit,standing);
    const deadline = nextDeadline(state,unit,ballot);
    const zone = positionDetail(unit);
    const operating = actionable(state);
    const canSet = standing.canSet && !unit.retreat && !unit.aggregate && !['destroyed','delayed','battle','combat','active'].includes(unit.status);
    const principalAction = ballot ? councilButton(ballot.mine?'Проверить голос':'К голосованию','poll',ballot.id,true)
      : canSet ? councilButton('Новый приказ','standing',unit.id,true)
      : unit.id==='rep_army5' && host.pageVisible('ops') ? '<a class="btn primary" href="#ops">К вылетам 5-й армии</a>' : '';
    const combatActions = operating && !unit.aggregate ? window.RimCombat.formationActions(combat) : {orders:'',staff:''};
    const composeActions = operating ? window.RimCampaign.formationActions(formation, state.formations?.canManage && !unit.aggregate) : '';
    const cancel = standing.canCancel && !unit.retreat && !unit.aggregate ? councilButton('Отменить следующий приказ','clear-standing',unit.id) : '';
    const worldLink = unit.planet ? `<button type="button" class="btn btn-lite" data-act="dossier" data-id="${esc(unit.planet.id)}">Паспорт системы</button>` : '';
    const footer = principalAction + combatActions.orders + worldLink;
    const secondary = cancel + combatActions.staff + composeActions;
    const callout = unit.aggregate ? '' : actionNote(state,unit,standing,Boolean(principalAction));
    const reason = unit.aggregate ? '' : unit.reason || (standing.order?.needsAuthorityReview ? 'Ведущий должен проверить, кто вправе исполнять этот приказ.' : '');
    const related = [formation?.parentId, ...rows(formation?.children)].map(id =>
      rows(state.formations?.units).find(row => row.id === id)).filter(Boolean);
    const readiness = unit.moving ? 'Занято переброской' : physical.available === true ? 'Подтверждена'
      : physical.available === false ? 'Не подтверждена' : 'Нет данных';
    const supply = physical.supplied === true ? 'Есть' : physical.supplied === false ? 'Не подтверждено' : 'Нет данных';
    const children = unit.aggregate && related.length ? `<div class="forces-actions btn-row">${related.map(row =>
      `<button type="button" class="btn btn-lite" data-act="focus-formation" data-id="${esc(row.id)}">${esc(row.name)}</button>`).join('')}</div>` : '';
    const parent = !unit.aggregate && related.length ? `<p class="forces-hint">Родительское соединение · ${esc(related[0].name)}</p>` : '';
    const upgrade = plain(formation?.upgradeBlock);
    const profile = window.RimCombat.profileNames[stats.profile];
    return `<article class="panel forces-dossier" data-formation="${esc(unit.id)}" data-side="${esc(unit.side)}" tabindex="-1">
      <header class="forces-identity"><div><p class="forces-faction">${esc([sides[unit.side],kinds[unit.kind]].filter(Boolean).join(' · '))}</p>
        <h2>${esc(unit.name)}</h2>${profile?`<p class="forces-hint">${esc(profile)}</p>`:''}</div>${statusText(unit)}</header>
      <div class="forces-facts">
        <div class="forces-position"><span>${unit.aggregate?'Учёт состава':'Фактическая позиция'}</span>
          <strong>${unit.aggregate?'Сумма по действующим частям':esc(unit.position)}</strong>${zone?`<small>${esc(zone)}</small>`:''}</div>
        ${window.RimCombat.health(stats)}
        ${unit.aggregate?'':`<dl class="forces-readiness"><div><dt>Готовность</dt><dd>${esc(readiness)}</dd></div><div><dt>Снабжение</dt><dd>${esc(supply)}</dd></div></dl>`}
      </div>
      ${unit.aggregate?'<p class="forces-hint">Откройте действующую часть, чтобы проверить её позицию и приказы.</p>'+children:`<section class="forces-assignment" aria-label="Приказ и срок"><div><span>Приказ</span><h3>${esc(title)}</h3>${description?`<p>${esc(description)}</p>`:''}</div>
        ${deadline?`<div class="forces-deadline"><span>${esc(deadline[0])}</span>${Date.parse(deadline[1])>0?`<time datetime="${esc(deadline[1])}">${esc(date(deadline[1]))}</time>`:`<strong>${esc(deadline[2]||'Не назначено')}</strong>`}</div>`:''}
        ${routeDetail(state,unit,standing.order)}</section>`}
      ${reason?`<p class="forces-warning">${esc(reason)}</p>`:''}
      ${callout?`<p class="forces-hint forces-action-note">${esc(callout)}</p>`:''}
      ${footer?`<div class="forces-actions btn-row">${footer}</div>`:''}
      <details class="forces-composition" data-forces-disclosure="composition"${openSections.includes('composition')?' open':''}><summary>Состав и мощность</summary>
        ${window.RimCombat.powerStats(stats)}${window.RimCombat.components(stats)||'<p class="forces-hint">Состав не подтверждён.</p>'}${parent}
        ${upgrade?`<p class="forces-hint">${esc(upgrade.replace('Pmax','максимальная мощность'))}</p>`:''}</details>
      ${secondary?`<details class="forces-more" data-forces-disclosure="manage"${openSections.includes('manage')?' open':''}><summary>Управление соединением</summary><div class="forces-actions btn-row">${secondary}</div></details>`:''}
      <button class="btn btn-lite forces-to-list" type="button" data-forces-back>К выбору соединения</button>
    </article>`;
  }

  function filterControl(key, label, options) {
    return `<select data-forces-filter="${key}" aria-label="${label}">${selectOptions(options, filters[key])}</select>`;
  }

  function rosterView(state, units) {
    const matches = visibleUnits(units);
    const current = matchSelection(matches);
    const sideFilter = Boolean(state.access?.admin);
    const old = document.querySelector('[data-formation]');
    const openSections = old && old.dataset.formation === current?.id
      ? Array.from(old.querySelectorAll('[data-forces-disclosure][open]'), element => element.dataset.forcesDisclosure) : [];
    const details = !units.length ? '<div class="panel forces-empty"><h2>Сведения о соединениях пока не опубликованы</h2><p>Доступные вашей роли карточки появятся здесь после учёта состава.</p></div>' : dossier(state,current,openSections);
    if (!units.length) return details;
    return `<div class="forces-board">
      <section class="panel forces-roster" aria-label="Список соединений">
        <div class="forces-filters">
          <input id="forces-search" type="search" aria-label="Найти соединение" placeholder="Название или система" value="${esc(filters.query)}" autocomplete="off">
          <div class="forces-selects">
            ${filterControl('type','Тип соединения',[['all','Все типы'],['ground','Наземные'],['fleet','Флоты']])}
            ${filterControl('status','Состояние соединения',[['all','Все состояния'],['moving','В пути'],['attention','Требуют внимания']])}
            ${sideFilter?filterControl('side','Сторона соединения',[['all','Обе стороны'],...Object.entries(sides)]):''}
          </div>
        </div>
        <div data-forces-choices>${rosterChoices(matches,sideFilter)}</div>
        <p class="forces-count" role="status" data-forces-count>${matches.length} из ${units.length} соединений</p>
      </section>
      <div id="forces-dossier">${details}</div>
    </div>`;
  }

  function view(state, panels, target) {
    const key = host.accessKey();
    if (key !== identity) {
      identity = key;
      tab = 'roster';
      selected = '';
      resetFilters();
    }
    if (target?.type === 'formation') {
      tab = 'roster';
      selected = target.id;
      resetFilters();
    } else if (target?.type === 'rotation') tab = 'history';

    const nav = Object.entries(tabs).map(([id,label]) => `<button type="button" data-forces-tab="${id}" aria-pressed="${tab===id}" aria-controls="forces-panel">${label}</button>`).join('');
    const body = tab === 'roster' ? rosterView(state,roster(state)) : panels[tab]();
    return `<div data-forces><nav class="forces-tabs" aria-label="Вкладки раздела «Силы и действия»">${nav}</nav>
      <section id="forces-panel" class="forces-panel" aria-label="${tabs[tab]}">${body}</section></div>`;
  }

  function updateRoster() {
    const choices = document.querySelector('[data-forces-choices]');
    if (!choices) return;
    const state = host.session().state;
    const units = roster(state), matches = visibleUnits(units), current = matchSelection(matches);
    choices.innerHTML = rosterChoices(matches,Boolean(state.access?.admin));
    document.querySelector('[data-forces-count]').textContent = `${matches.length} из ${units.length} соединений`;
    const target = document.getElementById('forces-dossier');
    if (target.querySelector('[data-formation]')?.dataset.formation !== current?.id) target.innerHTML = dossier(state,current);
  }

  function revealAnchor(id) {
    const destination = { 'reserve-list':'reserve', 'military-actions':'history' }[id];
    if (!destination || tab === destination || !document.querySelector('[data-forces]')) return;
    tab = destination;
    host.render();
  }

  document.addEventListener('input', event => {
    if (event.target.id !== 'forces-search') return;
    filters.query = event.target.value;
    updateRoster();
  });

  document.addEventListener('change', event => {
    const element = event.target;
    const key = element.dataset.forcesFilter;
    if (key && Object.hasOwn(filters,key)) {
      filters[key] = element.value;
      updateRoster();
    }
    if (element.id === 'forces-picker') {
      selected = element.value;
      updateRoster();
      window.RimStart.focusTarget(document.querySelector('[data-formation]'));
    }
  });

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-forces-tab],[data-forces-unit],[data-forces-reset],[data-forces-back]');
    if (!button) return;
    const target = button.dataset.forcesTab;
    if (target && Object.hasOwn(tabs,target) && target !== tab) {
      tab = target;
      host.render();
      document.querySelector(`[data-forces-tab="${target}"]`)?.focus({preventScroll:true});
    } else if (button.dataset.forcesUnit) {
      selected = button.dataset.forcesUnit;
      updateRoster();
      document.querySelector('[data-forces-unit][aria-pressed="true"]')?.focus({preventScroll:true});
    } else if (button.hasAttribute('data-forces-reset')) {
      resetFilters();
      host.render();
      document.getElementById('forces-search')?.focus({preventScroll:true});
    } else if (button.hasAttribute('data-forces-back')) {
      window.RimStart.focusTarget(document.querySelector('.forces-roster'));
      document.getElementById('forces-picker')?.focus({preventScroll:true});
    }
  });

  window.RimForces = {connect(api){host=api;}, view, revealAnchor};
})();
