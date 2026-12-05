async function openSection(page, section) {
  const nav = page.locator('#nav');
  await nav.waitFor();
  const link = nav.locator('a[href="#' + section + '"]');
  if (!await link.isVisible()) await nav.locator('#sections-toggle').click();
  await link.click();
  await page.locator('body[data-game-view="' + section + '"]').waitFor();
}

module.exports = {openSection};
