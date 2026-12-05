// Run against preview.py with PREVIEW_URL and an installed Playwright.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';

async function run(browser, viewport) {
  const page = await browser.newPage({ viewport, reducedMotion: 'reduce' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(base + '/?preview_role=GUEST#reference');
  const search = page.getByRole('button', { name: 'Поиск по штабу' });
  await search.click();
  for (const query of ['голосование', 'справочник', 'T0']) {
    await page.locator('#f-query').fill(query);
    assert.ok(await page.locator('#hits .search-hit').count(), query);
    assert.equal(await page.locator('#hits [data-start-decision], #hits [data-act="audit-council"]').count(), 0);
  }
  await page.locator('#hits [data-act="glossary"][data-id="t0"]').click();
  assert.equal(await page.evaluate(() => document.activeElement.id), 'dialog-title');
  await page.keyboard.press('Escape');
  assert.ok(await search.evaluate(el => el === document.activeElement));
  await search.click();
  await page.locator('#f-query').fill('Укио');
  await page.locator('#hits .search-hit').click();
  await page.waitForURL(url => url.hash === '#hq');
  await page.waitForFunction(() => document.activeElement.id === 'planet-detail');
  assert.equal(await page.locator('#planet-detail h3').innerText(), 'Укио');
  assert.equal(await page.locator('#content h1').count(), 1);
  assert.equal(await page.locator('#overlay').isVisible(), false);
  if (viewport.width <= 740) {
    await page.getByRole('button', { name: 'К карте сектора' }).click();
    assert.equal(await page.evaluate(() => document.activeElement.id), 'map-area');
    const map = await page.locator('#map-area').boundingBox();
    const top = await page.locator('.top').boundingBox();
    assert.ok(map.y >= top.y + top.height - 1);
  }

  await page.goto(base + '/?preview_role=RC#ops');
  await page.getByRole('button', { name: 'Запланировать вылет' }).click();
  const form = page.locator('#form-create');
  const next = form.getByRole('button', { name: 'Далее' });
  await next.click();
  assert.equal(await form.locator('#f-planet').inputValue(), '');
  assert.ok(await form.locator('#f-planet').isVisible());
  await form.locator('#f-planet').selectOption('ukio');
  await form.locator('#f-kind').selectOption('recon');
  assert.ok(await form.locator('#f-stage').isDisabled());
  assert.equal(await form.locator('#f-stage option').count(), 1);
  await next.click();
  await form.locator('#f-title').fill('Разведка Укио');
  await form.locator('#f-briefing').fill('Проверить состояние системы.');
  await next.click();
  const review = form.locator('[data-operation-review]');
  assert.match(await review.innerText(), /Укио/);
  assert.match(await review.innerText(), /104th/);
  assert.match(await review.innerText(), /Проверить состояние системы/);
  assert.doesNotMatch(await review.innerText(), /Дополнительная цель/);
  await form.getByRole('button', { name: 'Назад' }).click();
  assert.equal(await form.locator('#f-title').inputValue(), 'Разведка Укио');
  await form.locator('#f-extraGoal').fill('Проверить связь.');
  await next.click();
  assert.match(await review.innerText(), /Проверить связь/);
  assert.ok(await form.getByRole('button', { name: 'Сохранить черновик' }).isVisible());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.ok(await page.locator('#overlay').evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  await page.keyboard.press('Escape');
  for (const role of ['RC', 'GM']) {
    await page.goto(base + '/?preview_role=' + role + '&preview_phase=closed#ops');
    await page.locator('#content h1').waitFor();
    assert.equal(await page.locator('[data-act^="create"]').count(), 0);
  }
  await page.goto(base + '/?preview_role=GM#admin');
  await page.getByRole('heading', { name: 'Ведущий кампании', exact: true }).waitFor();
  await page.goto(base + '/?preview_role=GM#journal');
  await page.getByRole('heading', { name: 'Хронология кампании' }).waitFor();
  const filter = page.getByRole('combobox', { name: 'Тип события' });
  if (await filter.count()) {
    await filter.selectOption({ index: 1 });
    assert.equal(await filter.evaluate(el => el === document.activeElement), true);
    assert.ok(await page.locator('.terminal-log-item').count());
  }
  assert.deepEqual(errors, []);
  await page.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {
      await run(browser, viewport);
      console.log('Штаб, поиск, брифинг:', viewport.width, '×', viewport.height);
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
