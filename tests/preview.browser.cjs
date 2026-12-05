// Run against `python -B preview.py`. PLAYWRIGHT_PATH may point to an existing installation.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const {openSection} = require('./open-section.cjs');
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';
const output = process.env.PREVIEW_ARTIFACTS || require('node:os').tmpdir();

(async () => {
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ headless: true });
  try {
    for (const [name, viewport] of [['desktop', { width: 1440, height: 1000 }], ['mobile', { width: 390, height: 844 }]]) {
      const page = await browser.newPage({ viewport, reducedMotion: 'reduce' });
      const errors = [], external = [], writes = [];
      page.on('pageerror', error => errors.push(error.message));
      page.on('request', request => {
        if (new URL(request.url()).origin !== base) external.push(request.url());
        if (request.method() === 'POST' && new URL(request.url()).pathname !== '/api/preview') writes.push(request.url());
      });
      await page.goto(base + '/#hq');
      await page.waitForSelector('#start-title');
      assert.equal(await page.locator('#preview-role').inputValue(), 'RC');
      assert.match(await page.locator('.start-overview').textContent(), /Командир Республики/);
      await page.screenshot({ path: path.join(output, `demo-hq-${name}.png`) });
      for (const [role, label] of [['KC', 'Командир КНС'], ['RT', 'Боец Республики'], ['KT', 'Боец КНС'], ['OWNER', 'Владелец штаба'], ['GUEST', 'Гость'], ['RC', 'Командир Республики']]) {
        await page.locator('#preview-role').selectOption(role);
        await page.waitForURL(url => url.searchParams.get('preview_role') === role);
        await page.waitForSelector('#start-title', { timeout: 10000 }).catch(async error => {
          throw new Error(`${name}/${role} failed at ${page.url()}: ${errors.join('; ')}; ${(await page.locator('#content').innerText()).slice(0,600)}`);
        });
        assert.match(await page.locator('.start-overview').textContent(), new RegExp(label));
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true, role + ' must fit');
        if (['RT', 'KT', 'GUEST'].includes(role)) assert.equal(await page.locator('.start-panel [data-start-decision]').count(), 0);
      }
      for (const [phase, label] of [['unconfigured', 'Дата старта ещё не назначена'], ['scheduled', 'Ходы ещё не начались'], ['awaiting', 'Ожидается активация'], ['closed', 'Кампания завершена'], ['active', 'Игра идёт']]) {
        await page.locator('#preview-phase').selectOption(phase);
        await page.waitForURL(url => url.searchParams.get('preview_phase') === phase);
        await page.waitForSelector('#start-title');
        assert.match(await page.locator('.start-panel').textContent(), new RegExp(label));
      }
      await page.locator('.start-action-card [data-start-decision]').click();
      await page.waitForSelector('#overlay[open]');
      await page.locator('#overlay [data-commerce="vote"]').first().click();
      await page.waitForFunction(() => document.querySelector('#form-error')?.textContent.includes('Демонстрация'));
      await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      await page.evaluate(() => { location.hash = 'council'; });
      await page.locator('[data-council="new-proposal"][data-uid="rep_army4"]').click();
      assert.equal(await page.locator('[data-cform="proposal"] textarea').count(), 1);
      assert.equal(await page.getByLabel('Что предлагаете?').isVisible(), true);
      await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      await page.evaluate(() => { location.hash = 'commerce'; });
      await page.waitForSelector('.commerce-screen');
      assert.equal(await page.locator('[data-commerce-plan-count]').getAttribute('data-commerce-plan-count'), '0');
      await page.screenshot({ path: path.join(output, `demo-commerce-${name}.png`) });
      await page.locator('[data-commerce-category]').selectOption('group');
      assert.deepEqual(await page.locator('[data-formation-shop] h3').allTextContents(),
        ['Отдельная группа', 'Батальон', 'Основная армия']);
      await page.locator('[data-commerce="formation"][data-id="group"]').click();
      for (const tier of [1, 2, 3]) {
        await page.locator('[data-commerce-formation]').selectOption('group_' + tier);
        assert.match(await page.locator('.commerce-group-spec').textContent(), /Пехота/);
      }
      await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      for (const [kind, scale] of [['battalion', 'B'], ['army', 'A']]) {
        await page.locator(`[data-commerce="formation"][data-id="${kind}"]`).click();
        await page.locator('[data-commerce-formation]').selectOption('temp_infantry');
        assert.equal(await page.locator('[data-commerce-form] [name="scale"]').inputValue(), scale);
        assert.match(await page.locator('[data-commerce-composition]').textContent(), scale === 'A' ? /× 2/ : /× 1/);
        await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      }
      await page.locator('[data-commerce-category]').selectOption('defense');
      for (let count = 1; count <= 3; count++) {
        await page.locator('[data-commerce="item"][data-id="defense_3"]').click();
        await page.locator('[data-commerce-form="item"] select[name="target"]').selectOption('orto-plutonia');
        await page.locator('[data-commerce-form="item"] button[type="submit"]').click();
        await page.waitForSelector(`[data-commerce-plan-count="${count}"]`);
      }
      assert.ok(await page.locator('[data-commerce="item"]').count() > 0);
      assert.equal(await page.locator('[data-commerce="item"]:not(:disabled)').count(), 0);
      assert.match(await page.locator('#commerce-limit-note').textContent(), /План заполнен/);
      await page.locator('[data-commerce-category]').selectOption('military');
      assert.equal(await page.locator('[data-commerce="item"][data-id="military_scorch"]').isEnabled(), true,
        'An independent military-task form must remain available when the ordinary cart is full');
      await page.locator('[data-commerce="item"][data-id="military_scorch"]').click();
      await page.waitForSelector('#overlay[open]');
      await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      await page.locator('[data-commerce-category]').selectOption('defense');
      await page.locator('[data-commerce="cart-jump"]').first().click();
      await page.waitForFunction(() => document.activeElement.id === 'commerce-cart');
      const cart = await page.locator('#commerce-cart').boundingBox();
      const header = await page.locator('.top').boundingBox();
      assert.ok(cart.y >= header.y + header.height && cart.y < viewport.height / 2);
      await page.locator('[data-commerce="remove"]').first().click();
      await page.waitForSelector('[data-commerce-plan-count="2"]');
      assert.ok(await page.locator('[data-commerce="item"]:not(:disabled)').count() > 0);
      await page.locator('[data-commerce="remove"]').first().click();
      await page.waitForSelector('[data-commerce-plan-count="1"]');
      await page.locator('[data-commerce="quote-cart"]').click();
      await page.waitForSelector('#overlay[open] .commerce-total');
      assert.match(await page.locator('.commerce-total').textContent(), /8 ОР/);
      assert.equal(await page.locator('#overlay [data-commerce="commit"]').isDisabled(), true);
      assert.match(await page.locator('#overlay').textContent(), /уже открыт закупочный бюллетень/);
      assert.equal(await page.locator('#overlay [data-commerce="publish"]').count(), 0);
      await page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      await page.locator('#preview-role').selectOption('OWNER');
      await page.waitForURL(url => url.searchParams.get('preview_role') === 'OWNER');
      await page.waitForSelector('.commerce-screen');
      await openSection(page,'economy');
      await page.waitForSelector('[data-forecast]');
      await page.locator('[data-forecast]').evaluate(el => { el.open = true; });
      await page.waitForFunction(() => document.querySelector('.forecast-body p:last-child')?.textContent.includes('Республика 7 ОР'));
      await page.locator('.forecast-choices input[value="ord-cestus"]').check();
      await page.waitForFunction(() => document.querySelector('.forecast-body p:last-child')?.textContent.includes('Республика 5 ОР'));
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.deepEqual(errors, []);
      assert.deepEqual(external, []);
      assert.deepEqual(writes, []);
      console.log(`${name}: six roles, five phases, read-only vote, cart limit/removal and in-memory quote passed`);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exit(1); });
