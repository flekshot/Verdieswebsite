// Uses preview.py's read-only shop and its real server preview endpoint.
const assert = require('node:assert/strict');
const {chromium} = require(process.env.PLAYWRIGHT_PATH || 'playwright');
const {openSection} = require('./open-section.cjs');
const base = process.env.PREVIEW_URL || 'http://127.0.0.1:8057';

async function openItem(page,category,sku) {
  await page.locator('[data-commerce-category]').selectOption(category);
  await page.locator('[data-commerce="item"][data-id="'+sku+'"]').click();
  await page.locator('#overlay[open]').waitFor();
}
async function pickWorld(page,world) {
  await openSection(page,'hq');
  const node=page.locator('.om-node[data-world="'+world+'"]');
  await node.focus();
  await node.press('Enter');
  assert.equal(await node.getAttribute('aria-pressed'),'true');
  await openSection(page,'commerce');
}
(async()=>{
  const browser=await chromium.launch();
  try {
    for(const width of [390,1440]){
      const page=await browser.newPage({viewport:{width,height:844},reducedMotion:'reduce'});
      const errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      await page.goto(base+'/?preview_role=RC#hq');
      await page.locator('.om-node').first().waitFor();
      await pickWorld(page,'abafar');
      await openItem(page,'supply','supply_transport');
      const target=page.locator('#overlay select[name="target"]');
      assert.equal(await target.inputValue(),'');
      assert.equal(await target.locator('option[value="abafar"]').evaluate(el=>el.disabled),true);
      assert.match(await page.locator('#overlay').innerText(),/Абафар · действующий центральный хаб/);
      await target.selectOption('orto-plutonia');
      await page.locator('#overlay [name="maintenanceAccepted"]').check();
      const request=page.waitForResponse(r=>new URL(r.url()).pathname==='/api/preview');
      await page.locator('#overlay button[type="submit"]').click();
      const response=await request;
      const action=response.request().postDataJSON().action;
      assert.equal(action.items[0].target,'orto-plutonia');
      assert.equal(response.status(),200,await response.text());
      await page.locator('#overlay .resource-form').waitFor({state:'hidden'});
      await page.keyboard.press('Escape');

      for(const [category,sku] of [['economy','economy_e1'],['construction','structure_position']]){
        await openItem(page,category,sku);
        const planet=page.locator('#overlay select[name="planet"]');
        assert.equal(await planet.inputValue(),'abafar');
        await planet.selectOption('ord-cestus');
        assert.equal(await planet.inputValue(),'ord-cestus');
        assert.equal(await planet.evaluate(el=>el===document.activeElement),true);
        await page.keyboard.press('Escape');
      }
      await pickWorld(page,'ukio');
      await openItem(page,'construction','structure_position');
      assert.equal(await page.locator('#overlay [name="planet"]').inputValue(),'');
      assert.match(await page.locator('#overlay').innerText(),/Укио · для этой покупки нужен мир под контролем вашей стороны/);
      assert.equal(await page.locator('#overlay button[type="submit"]').isDisabled(),true);
      for(const phase of ['scheduled','closed']){
        await page.goto(base+'/?preview_role=RC&preview_phase='+phase+'#commerce');
        await openItem(page,'supply','supply_transport');
        assert.equal(await page.locator('#overlay select[name="target"]').inputValue(),'orto-plutonia');
        assert.equal(await page.locator('#overlay button[type=submit]').isEnabled(),phase==='scheduled');
        assert.match(await page.locator('#overlay').innerText(),phase==='scheduled'?/До старта можно проверить смету/:/Покупки закрыты/);
      }
      await page.route('**/api/state*',async route=>{
        const response=await route.fetch(), data=await response.json();
        const repair={kind:'structure',side:'republic',damageClass:'damaged',controlled:true,inBaseG:false};
        data.state.installations.objects=[
          {...repair,id:'repair-a',planet:'abafar',title:'Батарея Абафара'},
          {...repair,id:'repair-o',planet:'ord-cestus',title:'Батарея Орд-Цестуса'},
        ];
        await route.fulfill({response,json:data});
      });
      await page.goto(base+'/?preview_role=RC#hq');
      await pickWorld(page,'abafar');
      await openItem(page,'installation_repair','structure_repair');
      assert.equal(await page.locator('#overlay [name=objectId]').inputValue(),'repair-a');
      await page.locator('#overlay [name=planet]').selectOption('ord-cestus');
      assert.equal(await page.locator('#overlay [name=objectId]').inputValue(),'repair-o');
      assert.equal(await page.locator('#overlay [name=objectId] option[value="repair-a"]').count(),0);
      assert.deepEqual(errors,[]);
      await page.close();
    }
    console.log('Shop planet selection passed on mobile and desktop.');
  }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
