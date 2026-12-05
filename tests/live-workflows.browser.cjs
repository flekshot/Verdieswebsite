const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { join } = require('node:path');
const { createInterface } = require('node:readline');
const { chromium } = require(process.env.PLAYWRIGHT_PATH || 'playwright');

async function run(browser, viewport) {
  const fixture = spawn(process.env.PYTHON || 'python', ['-B', join(__dirname, 'fixture_http.py')], {stdio:['pipe','pipe','inherit']});
  const exited = once(fixture, 'exit');
  const lines = createInterface({input:fixture.stdout});
  const errors = [];
  try {
    const line = await Promise.race([once(lines, 'line').then(([value]) => value),
      exited.then(() => {throw Error('Fixture stopped before startup');})]);
    const {port, sessions} = JSON.parse(line);
    const url = 'http://127.0.0.1:' + port;
    async function visit(role, hash) {
      const page = await browser.newPage({viewport, reducedMotion:'reduce'});
      page.on('pageerror', error => errors.push(role + ' ' + error.message));
      if (sessions[role]) await page.context().addCookies([{name:'rim_session', value:sessions[role], url}]);
      await page.goto(url + '/#' + hash);
      await page.waitForSelector('body[data-game-view]');
      return page;
    }
    const rc = await visit('RC', 'commerce');
    await rc.locator('[data-commerce-category]').selectOption('defense');
    await rc.locator('[data-commerce="item"][data-id="defense_3"]').click();
    const form = rc.locator('[data-commerce-form="item"]');
    await form.locator('[name="target"]').selectOption('orto-plutonia');
    await form.locator('[type="submit"]').click();
    await rc.locator('[data-commerce="quote-cart"]').click();
    await rc.locator('#overlay[open] .commerce-total').waitFor();
    assert.match(await rc.locator('.commerce-total').innerText(), /8 ОР/);
    const saved = rc.waitForResponse(r => new URL(r.url()).pathname === '/api/action');
    await rc.locator('[data-commerce="commit"]').click();
    assert.equal((await saved).status(), 200);
    await rc.locator('[data-commerce-plan-count="0"]').waitFor();
    await rc.reload();
    const record = rc.locator('.commerce-record').filter({hasText:'8 ОР'});
    await record.waitFor();
    assert.match(await record.innerText(), /Орто-Плутония/);
    const snapshot = async page => (await (await page.request.get(url + '/api/state')).json()).state;
    assert.equal((await snapshot(rc)).commerce.plans[0].items[0].target, 'orto-plutonia');

    const kc = await visit('KC', 'commerce');
    assert.deepEqual((await snapshot(kc)).commerce.plans, []);
    assert.equal(await kc.locator('.commerce-record').count(), 0);
    const rt = await visit('RT', 'commerce');
    assert.equal(await rt.locator('body').getAttribute('data-game-view'), 'hq');
    await rt.goto(url + '/#journal');
    for (const tab of ['summaries','rules','intel','log']) {
      const button = rt.locator('[data-act="journal-tab"][data-id="' + tab + '"]');
      await button.click();
      assert.ok((await rt.locator('#content').innerText()).trim().length > 100);
    }
    const owner = await visit('OWNER', 'admin');
    const search = owner.locator('[data-admin-search]');
    await search.fill('orto-plutonia');
    assert.ok(await owner.locator('[data-admin-record]:visible').count());
    await search.fill('no_such_record_123456');
    assert.equal(await owner.locator('[data-admin-record]:visible').count(), 0);
    const archive = await owner.request.get(await owner.locator('.admin-download').evaluate(el => el.href));
    assert.equal(archive.status(), 200);
    const stored = (await archive.json()).game;
    assert.equal(stored.planets.length, 14);
    await owner.goto(url + '/#economy');
    const forecast = owner.locator('[data-forecast]');
    await forecast.locator('summary').click();
    await forecast.locator('[aria-live]').getByText(/Республика \d+ ОР/).waitFor();
    const projection = owner.waitForResponse(r => new URL(r.url()).pathname === '/api/forecast');
    await forecast.locator('input[type="checkbox"]').first().check();
    assert.equal((await projection).status(), 200);
    assert.deepEqual((await snapshot(owner)).treasury, stored.treasury);
    await owner.locator('#identity [data-act="profile"]').click();
    await owner.locator('#overlay [data-console-slot] button').click();
    const office = owner.locator('#office-dialog[open]');
    for (const tab of ['tasks', 'versions', 'members', 'operations'])
      await office.locator('[data-office-tab="' + tab + '"]').click();
    await office.locator('a[href*="campaign=second"]').click();
    await owner.waitForSelector('body[data-game-view="hq"]');
    assert.equal(new URL(owner.url()).searchParams.get('campaign'), 'second');
    const guest = await visit('GUEST', 'admin');
    assert.equal(await guest.locator('body').getAttribute('data-game-view'), 'hq');
    assert.equal(await guest.locator('.admin-entry').isVisible(), false);
    await guest.goto(url + '/?campaign=second#hq');
    await guest.locator('#content [data-act="login"]').click();
    await guest.locator('#overlay[open]').waitFor();
    assert.match(await guest.locator('#dialog-body').innerText(), /Вход через Discord станет доступен/);
    await guest.route('**/api/state', route => route.abort(), {times:2});
    await guest.goto(url + '/');
    await guest.locator('[data-act="retry"]').click();
    await guest.waitForSelector('body[data-game-view="hq"]');
    await rc.locator('#identity [data-act="profile"]').click();
    await rc.locator('#overlay [data-act="logout"]').click();
    await rc.locator('#identity [data-act="login"]').waitFor();
    assert.equal(await rc.locator('body').getAttribute('data-game-view'), 'hq');
    assert.ok((await snapshot(rc)).publicHq);
    for (const page of [rc, kc, rt, owner, guest]) await page.context().close();
    assert.deepEqual(errors, []);
    console.log(viewport.width + 'px: saved purchase, journal, archive, forecast, office, access recovery and logout passed');
  } finally {
    fixture.stdin.end('\n');
    await exited;
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const viewport of [{width:1440,height:900},{width:390,height:844}]) await run(browser, viewport);
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
