// Restore an unfinished cart, its planet and category after a full reload.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';

async function checkSelection(browser, viewport) {
  const context = await browser.newContext({ viewport, reducedMotion: 'reduce' });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  try {
    await page.goto(base + '/?preview_role=RC#commerce');
    const category = page.locator('[data-commerce-category]');
    const cart = page.locator('#commerce-cart');
    await category.selectOption('defense');
    assert.ok(await category.evaluate(el => el === document.activeElement));
    const product = page.locator('[data-commerce="item"][data-id="defense_3"]');
    await product.click();
    const item = page.locator('[data-commerce-form="item"]');
    await item.locator('[name="target"]').selectOption('orto-plutonia');
    await item.locator('[type="submit"]').click();
    await page.locator('[data-commerce-plan-count="1"]').waitFor();
    assert.ok(await product.evaluate(el => el === document.activeElement));
    await page.reload();
    await page.locator('[data-commerce-plan-count="1"]').waitFor();
    assert.equal(await category.inputValue(), 'defense');
    assert.match(await cart.innerText(), /Орто-Плутония/);
    const quote = cart.locator('[data-commerce="quote-cart"]');
    await quote.click();
    await page.locator('#overlay[open] .commerce-total').waitFor();
    assert.match(await page.locator('#overlay .commerce-total').innerText(), /8 ОР/);
    await page.keyboard.press('Escape');
    assert.ok(await quote.evaluate(el => el === document.activeElement));
    await page.goto(base + '/?preview_role=KC#commerce');
    await page.locator('[data-commerce-plan-count="0"]').waitFor();
    await page.goto(base + '/?preview_role=RC&preview_phase=scheduled#commerce');
    await page.locator('[data-commerce-plan-count="0"]').waitFor();
    await page.goto(base + '/?preview_role=RC#commerce');
    await page.locator('[data-commerce-plan-count="1"]').waitFor();
    await cart.locator('[data-commerce="remove"]').click();
    await page.reload();
    await page.locator('[data-commerce-plan-count="0"]').waitFor();
    assert.equal(await category.inputValue(), 'defense');
    assert.deepEqual(errors, []);
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{width: 1440, height: 900}, {width: 390, height: 844}]) {
      await checkSelection(browser, viewport);
      console.log('Категория, планета, смета, перезагрузка и смена роли:', viewport.width);
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
