const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const {openSection} = require('./open-section.cjs');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';
const participants = ['hq', 'council', 'front', 'ops', 'armies', 'economy', 'resources', 'commerce', 'journal', 'reference'];
const sections = {
  GUEST: ['hq', 'reference'],
  RT: participants.filter(key => key !== 'commerce'),
  RC: participants, KT: participants, KC: participants,
  GM: [...participants, 'admin'], OWNER: [...participants, 'admin'],
};
const phases = ['unconfigured', 'scheduled', 'awaiting', 'active', 'closed'];

async function run(browser, viewport) {
  const failures = [];
  let visits = 0;
  for (const [role, expected] of Object.entries(sections)) {
    const page = await browser.newPage({ viewport, reducedMotion: 'reduce' });
    let point = role;
    page.on('pageerror', error => failures.push(point + ' ' + error.message));
    page.on('response', response => {
      if (response.status() >= 400) failures.push(point + ' HTTP ' + response.status() + ' ' + new URL(response.url()).pathname);
    });
    try {
      for (const phase of phases) {
        point = role + '/' + phase;
        await page.goto(base + '/?preview_role=' + role + '&preview_phase=' + phase + '#hq');
        await page.waitForSelector('body[data-game-view="hq"]');
        const nav = page.locator('#nav');
        assert.deepEqual(await nav.locator('a').evaluateAll(list => list.map(el => el.hash.slice(1)).sort()), [...expected].sort(), point);
        assert.deepEqual(await nav.locator('#nav-quick a').allTextContents(), role === 'GUEST' ? ['Карта'] : ['Карта','Силы','Операции'], point);
        assert.equal(await nav.locator('#sections-toggle').getAttribute('aria-expanded'), 'false', point);
        for (const key of expected) {
          point = role + '/' + phase + '/' + key;
          await openSection(page,key);
          assert.equal(await nav.locator('[aria-current="page"]').getAttribute('href'), '#' + key, point);
          assert.equal(await nav.locator('#sections-panel').isVisible(), false, point);
          const state = await page.evaluate(() => ({
            heading: document.querySelectorAll('h1').length,
            text: document.querySelector('#content').innerText.trim(),
            overflow: document.documentElement.scrollWidth - innerWidth,
          }));
          if (state.heading !== 1 || state.text.length < 40 || /\b(?:undefined|NaN)\b/.test(state.text) || state.overflow > 1)
            failures.push(point + ' heading=' + state.heading + ' overflow=' + state.overflow + ' text=' + state.text.slice(0, 100));
          visits++;
        }
      }
    } finally {
      await page.close();
    }
  }
  console.log(viewport.width + 'px: ' + visits + ' section visits, ' + failures.length + ' failures');
  assert.deepEqual([...new Set(failures)], []);
}

async function checkWidths(browser) {
  const page = await browser.newPage({reducedMotion:'reduce'});
  try {
    await page.goto(base + '/?preview_role=OWNER#hq');
    for (const width of [320,360,600,768,980,1024,1280]) {
      await page.setViewportSize({width,height:900});
      const toggle = page.locator('#sections-toggle');
      await toggle.waitFor();
      await toggle.focus();
      await page.keyboard.press('Enter');
      await page.locator('#sections-panel').waitFor();
      await page.keyboard.press('Tab');
      assert.equal(await page.evaluate(() => document.activeElement.hash), '#council');
      assert.equal(await page.locator('#nav a[href="#front"]').textContent(), 'Фронт и угрозы');
      assert.ok(await page.locator('#sections-panel').evaluate(el => {
        const r = el.getBoundingClientRect();
        return r.x >= 0 && r.right <= innerWidth && r.bottom <= innerHeight;
      }), width + 'px dropdown bounds');
      await page.keyboard.press('Escape');
      assert.ok(await toggle.evaluate(el => el === document.activeElement && el.getAttribute('aria-expanded') === 'false'));
      for (const key of sections.OWNER) {
        await page.evaluate(view => {location.hash = view;}, key);
        await page.waitForSelector('body[data-game-view="' + key + '"]');
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), width + 'px ' + key);
      }
    }
    await openSection(page,'front');
    await openSection(page,'ops');
    await page.goBack();
    await page.locator('body[data-game-view="front"]').waitFor();
    await page.goForward();
    await page.locator('body[data-game-view="ops"]').waitFor();
    console.log('Layout, keyboard disclosure and browser history passed at seven additional widths');
  } finally {
    await page.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    await Promise.all([run(browser, {width:1440, height:900}), run(browser, {width:390, height:844})]);
    await checkWidths(browser);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
