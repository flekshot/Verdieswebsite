// Start preview.py first, then run with the same PLAYWRIGHT_PATH as preview.browser.cjs.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';

function sampleVoyages(ship) {
  const baseVoyage = {
    ship, side: 'republic', source: 'abafar', target: 'ord-cestus',
    route: ['abafar', 'orto-plutonia', 'ord-cestus'], amount: 20, loaded: 0, delivered: 0,
    departAt: '2026-12-01T00:00:00Z', expectedAt: '2026-12-01T06:00:00Z',
    returnAt: '2026-12-01T09:00:00Z',
  };
  return {
    scheduled: {...baseVoyage, status:'scheduled'},
    waiting: {...baseVoyage, loaded:17, delivered:5, status:'waiting', pauseReason:'Порт временно закрыт.',
      actualDepartAt:'2026-12-01T01:30:00Z'},
    oneWay: {...baseVoyage, status:'completed', purpose:'hub_relocation', completedAt:'2026-12-02T12:00:00Z',
      actualReturnAt:'2026-12-02T12:00:00Z', loaded:17, delivered:17},
  };
}

const {openSection} = require('./open-section.cjs');

async function openJourneys(page) {
  await page.goto(base + '/?preview_role=RC#hq');
  await openSection(page,'resources');
  await page.getByRole('link', {name:'К рейсам',exact:true}).click();
  await page.getByRole('heading', {name:'Рейсы и разгрузки',exact:true}).waitFor();
  assert.equal(await page.locator('#supply-voyages').evaluate(el=>el.open && el === document.activeElement), true);
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1440,390]) {
      const page = await browser.newPage({viewport:{width,height:width===390?844:1000}});
      const errors = [];
      page.on('pageerror', error=>errors.push(error.message));
      await openJourneys(page);
      assert.match(await page.locator('#supply-voyages').innerText(), /Запланированных и действующих рейсов пока нет/);
      assert.match(await page.locator('#supply-voyages').innerText(), /Обычный снабженец №1/);

      // Fill this local preview response with deterministic voyage records, retaining the real role projection.
      await page.route('**/api/state*', async route=>{
        const response=await route.fetch(), session=await response.json();
        const supply=session.state.logistics;
        supply.voyages=sampleVoyages(Object.keys(supply.ships)[0]);
        await route.fulfill({response,json:session});
      });
      await page.goto('about:blank');
      await openJourneys(page);
      const journal=page.locator('#supply-voyages');
      const scheduled=journal.locator('.resource-voyage').filter({has:page.locator('[data-status="scheduled"]')});
      assert.match(await scheduled.innerText(), /Откуда\s*Абафар\s*Куда\s*Орд-Цестус/);
      assert.match(await scheduled.innerText(), /Запланировано\s*20 ЕС\s*Погружено\s*0 ЕС\s*Доставлено\s*0 ЕС/);
      await scheduled.getByText('Маршрут и сроки',{exact:true}).click();
      assert.match(await scheduled.innerText(), /Абафар → Орто-Плутония → Орд-Цестус/);
      assert.match(await scheduled.innerText(), /Подтверждённых событий рейса пока нет/);
      const waiting=journal.locator('.resource-voyage').filter({has:page.locator('[data-status="waiting"]')});
      assert.match(await waiting.innerText(), /Порт временно закрыт/);
      await waiting.getByText('Маршрут и сроки',{exact:true}).click();
      assert.match(await waiting.innerText(), /Подтверждённые события[\s\S]*04:30 МСК[\s\S]*Первоначальный план[\s\S]*03:00 МСК/);
      await journal.getByText('Архив рейсов · 1',{exact:true}).click();
      const transfer=journal.locator('.resource-voyage').filter({has:page.locator('[data-status="completed"]')});
      await transfer.getByText('Маршрут и сроки',{exact:true}).click();
      assert.match(await transfer.innerText(), /Перенос завершён/);
      assert.doesNotMatch(await transfer.innerText(), /Возврат борта|supply:|ord-cestus/);
      assert.equal(await journal.evaluate(el=>el.scrollWidth <= el.clientWidth),true);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),true);
      assert.deepEqual(errors,[]);
      await page.close();
    }
    const command = await browser.newPage({ viewport: { width: 390, height: 844 } });
    await command.route('**/api/state*', async route => {
      const response = await route.fetch(), session = await response.json();
      const state = session.state, shop = state.commerce, at = Date.parse(shop.now);
      const iso = delta => new Date(at + delta).toISOString();
      const droid = { id: 'fixture-droid', title: 'Дроид полевой группы', side: 'cis', kind: 'droid',
        alive: true, damaged: true, location: 'geonosis', recipient: 'field-group' };
      shop.assets.push(droid);
      shop.budgets = [0, 1].map(i => ({ id: 'budget-' + i, side: 'cis', status: 'active', remaining: 6,
        startsAt: iso(i ? 7200000 : -3600000), endsAt: iso(10800000), categories: ['consumable'], recipients: [droid.id] }));
      shop.routes = ['geonosis', 'ryloth'].map(destination => ({ id: 'to-' + destination, side: 'cis', source: 'hypori',
        destination, available: true, transport: 'fixture-freighter' }));
      shop.templates.push({ id:'droid-kit', sku:'droid_repair', approved:true, title:'Полевой ремонтный комплект' });
      state.governance.polls = [{ id:'fixture-poll', title:'Полевой комплект', options:['droid_repair','energy'],
        canExecute:true, recipient:droid.id, budget:'budget-0', maxPrice:2, status:'closed', endsAt:iso(-1000) }];
      await route.fulfill({ response, json:session });
    });
    await command.goto(base + '/?preview_role=KC#resources');
    await command.locator('[data-resources="poll-open"]').click();
    const opening=command.locator('[data-resources-form="poll-open"]');
    assert.deepEqual(await opening.locator('[name="budget"] option').evaluateAll(opts=>opts.map(o=>o.value)), ['budget-0']);
    assert.equal(await opening.locator('[name="recipient"]').inputValue(), 'fixture-droid');
    await command.getByRole('button',{name:'Закрыть',exact:true}).click();
    await command.locator('[data-resources="execute"]').click();
    const execution=command.locator('[data-resources-form="execute"]');
    assert.equal(await execution.locator('[name="route"]').inputValue(),'to-geonosis');
    assert.equal(await execution.locator('[name="route"] option').count(),1);
    assert.equal(await execution.locator('[name="asset"]').inputValue(),'fixture-droid');
    assert.match(await execution.innerText(),/Дроид полевой группы/);
    await command.getByRole('button',{name:'Закрыть',exact:true}).click();
    await command.evaluate(()=>{ location.hash='commerce'; });
    await command.locator('[data-commerce="budget"]').click();
    assert.equal(await command.locator('[name="budgetRecipients"][value="fixture-droid"]').count(),1);
    await command.getByRole('button',{name:'Закрыть',exact:true}).click();
    await command.locator('[data-commerce="shop"][data-id="cis_common"]').click();
    await command.locator('[data-commerce="item"][data-id="droid_repair"]').click();
    const common=command.locator('[data-commerce-form="item"]');
    assert.equal(await common.locator('[name="recipient"]').inputValue(),'fixture-droid');
    assert.equal(await common.locator('[name="asset"]').inputValue(),'fixture-droid');
    await command.close();
    console.log('Supply journeys passed on desktop/mobile. CIS assets, delivery routes and budget windows passed on mobile.');
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
