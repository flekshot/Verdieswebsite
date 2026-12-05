// Run against `python -B preview.py`. PLAYWRIGHT_PATH may point to an existing installation.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';
const output = process.env.PREVIEW_ARTIFACTS;

async function screenshot(page, name) {
  if (!output) return;
  fs.mkdirSync(output, { recursive: true });
  await page.screenshot({ path: path.join(output, name) });
}

async function checkForces(page, mobile) {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`${base}/?preview_role=KC#armies`);
  await page.getByRole('heading', { name: 'Силы и действия', exact: true }).waitFor();
  assert.equal(await page.locator('[data-formation]').count(), 1,
    'The roster should show one detailed card for the selected formation');
  const card = page.locator('[data-formation]');
  assert.match(await card.innerText(), /Джеонозис/);
  assert.match(await card.innerText(), /100\s*\/\s*100/);
  const newOrder = card.getByRole('button', { name: 'Новый приказ', exact: true });
  await newOrder.click();
  await page.locator('[data-cform="standing"]').waitFor();
  await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
  await newOrder.focus();
  await newOrder.press('Enter');
  await page.keyboard.press('Escape');
  assert.equal(await newOrder.evaluate(el => el === document.activeElement), true);

  await screenshot(page, `forces-${mobile ? 'mobile' : 'desktop'}.png`);
  await page.getByRole('combobox', { name: 'Тип соединения' }).selectOption('fleet');
  const search = page.getByRole('searchbox', { name: 'Найти соединение' });
  await search.fill('несуществующая часть');
  assert.equal(await card.count(), 0, 'A filtered-out formation must disappear from the detail panel');
  await page.getByRole('button', { name: 'Сбросить фильтры' }).click();
  assert.match(await card.innerText(), /Армия дроидов №1/);

  if (mobile) await page.getByRole('combobox', { name: 'Выбрать соединение' }).selectOption('cis_fleet2');
  else await page.getByRole('button', { name: /Флот КНС №2/ }).click();
  assert.match(await card.innerText(), /В пути/);
  assert.match(await card.innerText(), /Джеонозис\s*→\s*Хайпори/);
  assert.match(await card.innerText(), /Расчётное прибытие[\s\S]*МСК/);
  assert.equal(await newOrder.count(), 0);
  await screenshot(page, `forces-transit-${mobile ? 'mobile' : 'desktop'}.png`);
  if (mobile) {
    await card.getByRole('button', { name: 'К выбору соединения' }).click();
    assert.equal(await page.evaluate(() => document.activeElement.id), 'forces-picker');
  }

  await page.getByRole('button', { name: 'Бои и гарнизоны', exact: true }).click();
  await page.getByRole('heading', { name: 'Местные гарнизоны' }).waitFor();
  assert.equal(await page.locator('[data-combat-unit]').count(), 0);
  await page.getByRole('button', { name: 'Резерв', exact: true }).click();
  assert.match(await page.locator('#reserve-list').innerText(), /Готового резерва пока нет/);
  await page.getByRole('button', { name: 'Задачи и история', exact: true }).click();
  await page.locator('#military-actions').waitFor();

  // The global search opens the relevant card even when another forces tab is active.
  await page.getByRole('button', { name: 'Поиск по штабу', exact: true }).click();
  await page.locator('#f-query').fill('Армия дроидов №2');
  await page.locator('#overlay .search-hit[data-act="focus-formation"]').first().click();
  await page.locator('[data-formation="cis_army2"]').waitFor();
  assert.match(await card.innerText(), /Позиция не задана/);
  assert.match(await card.innerText(), /Ведущий должен подтвердить фактическую позицию/);
  assert.equal(await newOrder.count(), 0);

  await page.goto(`${base}/?preview_role=RC#armies`);
  await card.waitFor();
  if (mobile) await page.getByRole('combobox', { name: 'Выбрать соединение' }).selectOption('rep_fleet5');
  else await page.getByRole('button', { name: /5-й флот/ }).click();
  assert.match(await card.innerText(), /Прибытие задержано/);
  assert.match(await card.innerText(), /Маршрут или допуск к прибытию больше не подтверждён/);
  assert.match(await card.innerText(), /Срок прибытия[\s\S]*Уточняется/);
  assert.equal(await card.locator('time').count(), 0, 'A blocked arrival cannot be presented as scheduled');

  await page.goto(`${base}/?preview_role=KT#armies`);
  await card.waitFor();
  assert.equal(await newOrder.count(), 0);
  assert.doesNotMatch(await page.locator('[data-forces]').innerText(), /5-я секториальная армия/);
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);

  await page.goto(`${base}/?preview_role=OWNER#front`);
  await page.getByRole('button', { name: 'Развернуть из резерва' }).click();
  await page.getByRole('link', { name: 'Открыть дополнительные резервы' }).click();
  await page.locator('#reserve-list').waitFor();
  assert.equal(await page.getByRole('button', { name: 'Развернуть резерв', exact: true }).isDisabled(), true);

  await page.getByRole('button', { name: 'Соединения', exact: true }).click();
  const aggregate = page.locator('[data-formation="rep_army4"]');
  await aggregate.waitFor();
  assert.match(await aggregate.innerText(), /Сводное соединение/);
  assert.doesNotMatch(await aggregate.innerText(), /Фактическая позиция|Готовность/);
  await aggregate.getByRole('button', { name: /Батальон А/ }).click();
  await page.locator('[data-formation="rep_battalion_a"]').waitFor();
  await page.getByRole('combobox', { name: 'Сторона соединения' }).selectOption('cis');
  if (mobile) await page.getByRole('combobox', { name: 'Выбрать соединение' }).selectOption('cis_army2');
  else await page.getByRole('button', { name: /Армия дроидов №2/ }).click();
  await card.getByText('Управление соединением', { exact: true }).click();
  await card.getByRole('button', { name: 'Положение и готовность', exact: true }).click();
  assert.equal(await page.locator('[data-combat-form="position"] select[name="planet"]').inputValue(), '');
  await page.getByRole('button', { name: 'Закрыть', exact: true }).click();

  await page.route('**/api/state?*', async route => {
    const response = await route.fetch();
    const snapshot = await response.json();
    // Member views disclose the contact, but omit the raw inBattle pointer.
    snapshot.state.council.pendingBattles.push({
      id: 'preview-contact', unit: 'cis_army1', side: 'cis', action: 'attack', status: 'confirmed',
      planet: 'geonosis', deadline: new Date(Date.now() + 3600000).toISOString(), task: 'Задача из учтённого контакта'
    });
    await route.fulfill({ response, json: snapshot });
  });
  await page.goto(`${base}/?preview_role=KC#armies`);
  await card.waitFor();
  assert.match(await card.innerText(), /В бою/);
  assert.match(await card.innerText(), /Срок реакции/);
  assert.equal(await newOrder.count(), 0);
  assert.deepEqual(errors, []);
}

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const [name, viewport] of [['desktop', { width: 1440, height: 1024 }], ['mobile', { width: 390, height: 844 }]]) {
      const page = await browser.newPage({ viewport, reducedMotion: 'reduce' });
      page.setDefaultTimeout(8000);
      await checkForces(page, name === 'mobile');
      console.log(`${name}: roster, search and links, order forms, role scope, transit, blocked arrival and empty reserve passed`);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
