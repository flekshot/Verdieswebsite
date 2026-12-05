// Uses the read-only local preview. Run with the same PLAYWRIGHT_PATH as preview.browser.cjs.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';

async function checkAtlas(page) {
  await page.goto(base + '/?preview_role=GUEST#hq');
  const nodes = page.locator('.om-node');
  await nodes.first().waitFor();
  assert.equal(await nodes.count(), 14);
  assert.equal(await page.locator('.om-key:visible').count(), 3);
  assert.equal(await page.locator('.om-flight').count(), 0);
  assert.equal(await page.locator('#planet-detail [data-act="planet-shop"]').count(), 0);
  const filter = page.getByRole('combobox', { name: 'Фильтр систем' });
  await page.getByRole('link', { name: 'Изучить карту' }).click();
  assert.equal(await page.evaluate(() => {
    const bottom = document.querySelector('.top').getBoundingClientRect().bottom;
    return document.querySelector('#f-map-filter').getBoundingClientRect().top >= bottom &&
      document.querySelector('#map-area h2').getBoundingClientRect().top >= bottom;
  }), true);
  await filter.selectOption('cis');
  assert.equal(await nodes.count(), 7);
  assert.equal(await page.locator('.om-node[aria-pressed="true"]').count(), 0);
  assert.doesNotMatch(await page.locator('#planet-detail').innerText(), /Орто-Плутония/);
  assert.deepEqual(await page.locator('.om-key:visible').allTextContents(), ['КНС']);
  await filter.selectOption('all');
  assert.equal(await page.locator('.om-node[aria-pressed="true"]').count(), 0,
    'Restoring all worlds must not select an unrelated dossier');
  const ukio = page.locator('.om-node[data-world="ukio"]');
  await ukio.focus();
  await ukio.press('Enter');
  assert.equal(await ukio.getAttribute('aria-pressed'), 'true');
  assert.match(await page.locator('#planet-detail').innerText(), /Укио/);
  await page.getByRole('button', { name: 'Список', exact: true }).click();
  await page.getByRole('button', { name: 'Укио', exact: true }).waitFor();
  assert.equal(await page.locator('#map-view [data-act="select-planet"]').count(), 14);
  await page.getByRole('button', { name: 'Карта', exact: true }).click();
  const plus = page.getByRole('button', { name: 'Приблизить карту' });
  await plus.click();
  await plus.click();
  await ukio.focus();
  await ukio.press('ArrowLeft');
  const inView = await page.evaluate(() => {
    const focus = document.activeElement;
    if (!focus.matches('.om-node') || focus.dataset.world === 'ukio') return false;
    const target = focus.querySelector('.om-target').getBoundingClientRect();
    const bounds = document.querySelector('.om-viewport').getBoundingClientRect();
    const x = target.x + target.width / 2, y = target.y + target.height / 2;
    return x > bounds.left && x < bounds.right && y > bounds.top && y < bounds.bottom;
  });
  assert.equal(inView, true, 'Keyboard navigation must keep the focused world on the zoomed map');
  await page.getByRole('button', { name: 'Показать весь сектор' }).click();
  const boxes = await page.evaluate(() => {
    const viewport = document.querySelector('.om-viewport').getBoundingClientRect();
    const controls = document.querySelector('.om-tools').getBoundingClientRect();
    return {
      controlsOutside: controls.top >= viewport.bottom - 1,
      overflow: document.documentElement.scrollWidth > innerWidth,
      labelsClipped: [...document.querySelectorAll('.om-planet-label')].some(el => {
        const b = el.getBoundingClientRect();
        return b.left < viewport.left || b.right > viewport.right;
      }),
    };
  });
  assert.deepEqual(boxes, { controlsOutside: true, overflow: false, labelsClipped: false });
}

const hour = 3_600_000;
const departure = Date.UTC(2026, 11, 5);

async function checkRouteHighlight(page, mobile) {
  async function assertAround(world) {
    const result = await page.locator('.om-canvas').evaluate((svg,id) => {
      const edges = Array.from(svg.querySelectorAll('.om-edge'));
      const adjacent = edges.filter(e => e.dataset.from === id || e.dataset.to === id);
      const expected = adjacent.map(e => e.dataset.from === id ? e.dataset.to : e.dataset.from);
      const label = svg.querySelector('[data-world="'+id+'"]').getAttribute('aria-description');
      return { expected: [...new Set(expected)].sort(),
        actual: [...svg.querySelectorAll('.om-neighbour')].map(e => e.dataset.world).sort(),
        correctPaths: edges.every(e => e.classList.contains('om-adjacent') === adjacent.includes(e)),
        accessible: expected.every(id => label.includes(svg.querySelector('[data-world="'+id+'"] .om-planet-label').textContent)) };
    },world);
    assert.ok(result.expected.length);
    assert.deepEqual(result.actual, result.expected);
    assert.ok(result.correctPaths && result.accessible);
  }
  const pinned = page.locator('.om-node[data-world="orto-plutonia"]');
  if(mobile)await pinned.tap();else await pinned.click();
  await page.locator('#f-map-filter').focus();
  await assertAround('orto-plutonia');
  const ukio = page.locator('.om-node[data-world="ukio"]');
  if(!mobile){
    await ukio.hover();
    await assertAround('ukio');
    assert.equal(await pinned.getAttribute('aria-pressed'),'true');
    await page.mouse.move(0,0);
    await assertAround('orto-plutonia');
  }
  await ukio.focus();
  await assertAround('ukio');
  await ukio.press('Tab');
  await page.locator('#f-map-filter').focus();
  await assertAround('orto-plutonia');
  await page.emulateMedia({reducedMotion:'reduce'});
  await ukio.press('Enter');
  await assertAround('ukio');
  assert.equal(await page.locator('.om-active .om-selection-wave').evaluate(el=>el.getAnimations().length),0);
  assert.equal(await page.locator('#planet-hero-art').evaluate(el=>el.getAnimations().length),0);
}

async function checkDossier(page, mobile) {
  const card = page.locator('#planet-detail');
  const world = page.locator('.om-node[data-world="mandalore"]');
  await world.focus();
  await world.press('Enter');
  assert.equal(await card.locator('h3').innerText(), 'Мандалор');
  assert.equal(await card.locator('.folio-facts > div').count(), 3);
  assert.equal(await card.locator('.folio-facts dd').first().innerText(), 'Нет сведений');
  if (mobile) {
    assert.ok(await card.evaluate(el => document.activeElement === el));
    await card.getByRole('button', { name: 'К карте', exact: true }).press('Enter');
    assert.ok(await world.evaluate(el => document.activeElement === el));
    await world.press('Enter');
  }
  await card.getByLabel('Досье другой системы').selectOption('orto-plutonia');
  assert.match(await card.locator('.folio-facts').innerText(), /60 ЕС/);
  await card.getByRole('button', { name: 'Открыть досье' }).click();
  const detail = page.locator('#overlay .world-dossier');
  await detail.getByText('Силы и объекты', { exact: true }).click();
  await detail.getByRole('heading', { name: 'Стратегические объекты' }).waitFor();
  await page.keyboard.press('Escape');
  await card.getByLabel('Досье другой системы').selectOption('mandalore');
  await card.getByRole('button', { name: 'К закупкам' }).click();
  await page.waitForURL(url => url.hash === '#commerce');
  await page.locator('[data-commerce-category]').selectOption('diplomacy');
  await page.locator('[data-commerce="item"][data-id="agreement"]').click();
  assert.equal(await page.locator('[data-commerce-form="item"] [name=target]').inputValue(), 'mandalore');
}

async function renderFlights(page, overrides = {}) {
  await page.evaluate(({start, end, overrides}) => {
    const route = ['ord-cestus', 'orto-plutonia', 'abafar'];
    const units = ['republic', 'cis'].flatMap(side => ['fleet', 'army'].map(kind => ({
      id: side + '-' + kind, name: side + '-' + kind, side, kind, status: 'transit',
      planet: null, origin: route[0], objective: route[2], route,
      departedAt: start, readyAt: end, at: end, ...overrides,
    })));
    let host = document.getElementById('flight-fixture');
    if (!host) {
      host = document.createElement('div');
      host.id = 'flight-fixture';
      document.body.append(host);
    }
    const formations = window.OuterMap.projectFormations({
      access: {admin: true}, council: {units: Object.fromEntries(units.map(u => [u.id, u]))},
    });
    window.OuterMap.render(host, {planets: route.map(id => ({id, name:id, control:'republic'})),
      routes: [[route[0],route[1]], [route[1],route[2]]], formations});
  }, {start:new Date(departure).toISOString(), end:new Date(departure + 12 * hour).toISOString(), overrides});
}

async function checkFlightPositions(page, fraction, state) {
  const measured = await page.locator('#flight-fixture .om-flight').evaluateAll((flights, fraction) => flights.map(f => {
    const course = f.querySelector('.om-flight-course');
    const marker = f.querySelector('.om-flight-ship');
    if (!marker) return {state:f.dataset.flightState, distance:null};
    const matrix = course.getScreenCTM().inverse().multiply(marker.getScreenCTM());
    const expected = course.getPointAtLength(course.getTotalLength()*fraction);
    return {state:f.dataset.flightState, distance:Math.hypot(matrix.e-expected.x, matrix.f-expected.y)};
  }), fraction);
  assert.equal(measured.length, 4);
  for (const row of measured) {
    if (state) assert.equal(row.state, state);
    assert.ok(row.distance !== null && row.distance < 0.3,
      'Marker must be at '+(100*fraction)+'% of its curved course, got '+JSON.stringify(row));
  }
}

async function checkFlights(browser, viewport) {
  const page = await browser.newPage({viewport, reducedMotion:'no-preference'});
  try {
    await page.clock.install({time:new Date(departure-hour)});
    await page.goto(base + '/?preview_role=GUEST#hq');
    await page.locator('.om-node').first().waitFor();
    await renderFlights(page);
    await checkFlightPositions(page, 0, 'scheduled');
    await page.clock.fastForward(7 * hour);
    await checkFlightPositions(page, 0.5, 'active');
    const flights = page.locator('#flight-fixture .om-flight');
    const hulls = await flights.locator('.om-flight-hull').evaluateAll(els => els.map(e => e.getAttribute('d')));
    assert.equal(new Set(hulls).size, 4);

    // Reconstruct the map from the same server timestamps after a real page reload.
    await page.reload();
    await page.locator('.om-node').first().waitFor();
    await renderFlights(page);
    await checkFlightPositions(page, 0.5, 'active');
    await page.clock.fastForward(3 * hour);
    await checkFlightPositions(page, 0.75, 'active');
    await page.clock.fastForward(3 * hour + 2000);
    await checkFlightPositions(page, 1, 'awaited');
    await page.clock.fastForward(hour);
    await checkFlightPositions(page, 1, 'awaited');

    await renderFlights(page, {arrivalBlocked:true});
    assert.equal(await page.locator('#flight-fixture [data-flight-state="delayed"] .om-flight-course').count(), 4);
    assert.equal(await flights.locator('.om-flight-ship').count(), 0);
    for (const invalid of [{departedAt:null}, {readyAt:null}, {readyAt:new Date(departure-hour).toISOString()}]) {
      await renderFlights(page, invalid);
      assert.equal(await page.locator('#flight-fixture [data-flight-state="untimed"] .om-flight-course').count(), 4);
      assert.equal(await flights.locator('.om-flight-ship').count(), 0);
    }

    await page.emulateMedia({reducedMotion:'reduce'});
    await page.clock.setSystemTime(new Date(departure + 6 * hour));
    await renderFlights(page);
    await checkFlightPositions(page, 0.5, 'active');
    const marker=flights.locator('.om-flight-ship').first();
    const reducedStart=await marker.getAttribute('transform');
    await page.clock.fastForward(20_000);
    assert.equal(await marker.getAttribute('transform'), reducedStart, 'Reduced motion must avoid continuous movement');
    await page.clock.fastForward(100_000);
    await checkFlightPositions(page, 0.5 + 120_000/(12*hour), 'active');
    await page.clock.fastForward(6 * hour - 120_000 + 2000);
    await checkFlightPositions(page, 1, 'awaited');
  } finally { await page.close(); }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{ width: 1440, height: 1000 }, { width: 390, height: 844 }]) {
      const page = await browser.newPage({ viewport, hasTouch: viewport.width < 800 });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await checkAtlas(page);
      await checkFlights(browser, viewport);
      await page.goto(base + '/?preview_role=RC#hq');
      await page.locator('#f-map-filter').selectOption('front');
      assert.equal(await page.locator('.om-node').count(), 0);
      assert.match(await page.locator('#planet-detail').innerText(), /Активных фронтов нет/);
      await page.getByRole('button', { name: 'Сбросить фильтр', exact: true }).click();
      assert.equal(await page.locator('.om-node').count(), 14);
      await checkRouteHighlight(page, viewport.width < 800);
      await checkDossier(page, viewport.width < 800);
      assert.deepEqual(errors, []);
      await page.close();
    }
    console.log('Atlas checks passed on desktop and mobile.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
