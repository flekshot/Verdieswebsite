// Run against the local preview. The shop and quote use the real projected campaign.
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';
const filter = '[data-commerce-category]';
const form = '[data-commerce-form="item"]';

(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    for (const viewport of [{ width: 1440, height: 950 }, { width: 390, height: 844 }]) {
      const reduced = viewport.width === 390;
      const page = await browser.newPage({ viewport, reducedMotion: reduced ? 'reduce' : 'no-preference' });
      page.setDefaultTimeout(8000);
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      const item = id => page.locator(`[data-commerce="item"][data-id="${id}"]`);
      const field = name => page.locator(`${form} [name="${name}"]`);
      const close = () => page.getByRole('button', { name: 'Закрыть', exact: true }).click();
      const role = async (name, planet) => {
        await page.goto(base + '/?preview_role=' + name + '#hq');
        if (planet) await page.locator(`.om-node[data-world="${planet}"]`).click();
        await page.evaluate(() => { location.hash = 'commerce'; });
        await page.waitForSelector(filter);
      };

      await role('RC', 'mandalore');
      await page.locator(filter).selectOption('diplomacy');
      const filtered = page.locator('.commerce-catalog.is-filtered').first();
      assert.equal(await filtered.evaluate(el => getComputedStyle(el).animationName), reduced ? 'none' : 'commerce-filter-appear');
      await item('agreement').click();
      assert.equal(await field('target').inputValue(), 'mandalore');
      assert.ok(await field('target').locator('option:not([disabled])').count() >= 4);
      assert.match(await page.locator('.commerce-selection-summary').innerText(), /Планета\s+Мандалор/);
      assert.match(await page.locator('[data-commerce-base-price]').innerText(), /5 ОР/);
      await page.locator(form + ' button[type="submit"]').click();
      const line = page.locator('#commerce-cart .commerce-ledger-line');
      assert.equal(await line.locator('dd').innerText(), 'Мандалор');
      assert.match(await line.locator('.commerce-ledger-price').innerText(), /Базовая цена\s+5 ОР/);
      assert.equal(await line.evaluate(el => getComputedStyle(el).animationName), reduced ? 'none' : 'commerce-position-added');
      assert.equal(await item('agreement').evaluate(el => el === document.activeElement), true);
      const fits = el => el.scrollWidth <= el.clientWidth + 1 && el.clientWidth > 0;
      assert.equal(await line.evaluate(fits), true);
      await page.locator('[data-commerce="quote-cart"]').click();
      const quoted = page.locator('.commerce-quote-row .commerce-ledger-line');
      assert.equal(await quoted.locator('dd').innerText(), 'Мандалор');
      assert.match(await quoted.locator('.commerce-ledger-price').innerText(), /По смете\s+5 ОР/);
      assert.equal(await quoted.evaluate(fits), true);
      assert.match(await page.locator('.commerce-total').innerText(), /5 ОР/);
      await close();
      await page.locator(filter).selectOption('support');
      for (const [sku, subject] of [['support_armor', 'armor'], ['support_air', 'fighter'], ['support_orbital', 'cruiser']]) {
        const art = page.locator(`[data-commerce-sku="${sku}"] [data-illustration]`);
        assert.equal(await art.getAttribute('data-illustration'), subject);
        assert.equal(await art.getAttribute('aria-hidden'), 'true');
      }
      await page.locator(filter).selectOption('group');
      await page.locator('[data-commerce="formation"][data-id="army"]').click();
      await page.locator('[data-commerce-formation]').selectOption('temp_infantry');
      const selectedUnit = await field('recipient').locator('option:checked').innerText();
      const destination = page.locator('[data-commerce-selection-destination]');
      assert.match(selectedUnit, /5-я секториальная армия/);
      assert.deepEqual(await destination.locator('dd').allTextContents(), [selectedUnit, 'Орто-Плутония']);
      assert.match(await page.locator('[data-commerce-base-price]').innerText(), /7 ОР/);
      await close();

      await role('KC', 'hypori');
      await page.locator(filter).selectOption('defense');
      await item('defense_3').click();
      assert.equal(await field('target').inputValue(), 'hypori');
      await close();
      await item('defense_1').click();
      assert.equal(await field('target').locator('option[value="hypori"]').evaluate(o=>o.disabled), true);
      assert.match(await page.locator(form).innerText(), /На карте выбрана система Хайпори/);
      await field('target').selectOption('molavar');
      assert.equal(await page.locator('[data-commerce-selection-destination] dd').innerText(), 'Молавар');
      await page.locator(form + ' button[type="submit"]').click();
      assert.equal(await line.locator('dd').innerText(), 'Молавар');
      assert.match(await line.locator('.commerce-ledger-price').innerText(), /15 ОР/);
      await page.locator('[data-commerce="quote-cart"]').click();
      assert.match(await page.locator('.commerce-quote-row').innerText(), /Молавар/);
      assert.match(await page.locator('.commerce-total').innerText(), /15 ОР/);
      await close();
      await page.locator(filter).selectOption('supply');
      assert.equal(await page.locator('[data-commerce-sku="supply_transport"] [data-illustration]').getAttribute('data-illustration'), 'freighter');
      const price = page.locator('[data-commerce-sku="supply"] .commerce-price');
      assert.doesNotMatch(await price.innerText(), /батальон/);
      await item('supply').click();
      assert.match(await page.locator('[data-commerce-base-price]').innerText(), /7 ОР$/);
      await field('scale').selectOption('F');
      assert.match(await page.locator('[data-commerce-base-price]').innerText(), /8 ОР$/);
      assert.equal(await field('recipient').locator('option[value="cis_fleet2"]').evaluate(o=>o.disabled), true);
      assert.match(await field('recipient').locator('option[value="cis_fleet2"]').innerText(), /позиция не подтверждена/);
      assert.equal(await page.locator(form + ' button[type="submit"]').isDisabled(), true);
      await close();
      await page.locator('[data-commerce="shop"][data-id="cis_common"]').click();
      await page.locator(filter).selectOption('diplomacy');
      await item('stabilization').click();
      assert.equal(await field('target').inputValue(), 'hypori');
      assert.ok(await field('target').locator('option[value="molavar"]:enabled').count());
      assert.match(await page.locator('[data-commerce-readiness]').innerText(), /Нет действующей операции КНС/);
      assert.equal(await page.locator(form + ' button[type="submit"]').isDisabled(), true);
      await close();
      await page.locator(filter).selectOption('supply');
      assert.doesNotMatch(await price.innerText(), /Флот|Основная армия/);
      await item('supply').click();
      assert.equal(await field('scale').inputValue(), 'B');
      await close();
      await page.locator('[data-commerce="shop"][data-id="cis_commander"]').click();
      assert.equal(await page.locator(filter).inputValue(), 'supply');
      assert.equal(await page.locator('[data-commerce-plan-count]').getAttribute('data-commerce-plan-count'), '1');

      await role('KT');
      assert.equal(await page.locator('[data-commerce="shop"]').count(), 1);
      assert.equal(await page.locator('[data-commerce="item"], [data-commerce="quote-cart"]').count(), 0);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      assert.deepEqual(errors, []);
      await page.close();
      console.log(`${viewport.width}x${viewport.height}: RC/KC world selection and real quotes, store-specific scales, recipient restrictions and KT access passed`);
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
