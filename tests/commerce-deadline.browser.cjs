// Browser form validation with an empty ballot list and a captured, local-only write.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const health = await (await page.request.get(base + '/api/health')).json();
    assert.equal(health.mode, 'demo');
    const captured = [];
    await page.route('**/api/state*', async route => {
      const result = await route.fetch();
      const state = await result.json();
      state.state.commerce.polls = [];
      await route.fulfill({ response: result, json: state });
    });
    await page.route('**/api/action*', async route => {
      captured.push(route.request().postDataJSON().action);
      await route.fulfill({ status: 422, json: { error: 'Запрос перехвачен тестом' } });
    });
    await page.goto(base + '/?preview_role=RC#commerce');
    await page.waitForSelector('[data-commerce-category]');
    await page.evaluate(() => { window.RIM_DEMO = false; });
    await page.locator('[data-commerce-category]').selectOption('defense');
    await page.locator('[data-commerce="item"][data-id="defense_3"]').click();
    await page.locator('[data-commerce-form] [type="submit"]').click();
    await page.locator('[data-commerce="quote-cart"]').click();
    const deadline = page.locator('#overlay [name="pollEndsAt"]');
    const publish = page.locator('#overlay [data-commerce="publish"]');
    await deadline.fill('');
    await publish.click();
    assert.equal(await deadline.evaluate(input => input.validity.valueMissing), true);
    assert.equal(await publish.isEnabled(), true);
    await deadline.fill('2001-01-01T09:00');
    await publish.click();
    assert.match(await page.locator('#form-error').innerText(), /будущее время/);
    assert.equal(await publish.isEnabled(), true);
    assert.equal(captured.length, 0);
    await deadline.fill('2099-01-01T09:00');
    await publish.click();
    await page.waitForFunction(() => document.querySelector('#form-error')?.textContent.includes('перехвачен'));
    assert.equal(captured.length, 1);
    assert.equal(captured[0].pollEndsAt, '2099-01-01T06:00:00.000Z');
    console.log('Empty, expired and corrected Moscow deadline passed without modifying the preview.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
