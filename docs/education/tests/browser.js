// Run directly with Node and Playwright. All requests outside the local files are blocked.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const { pathToFileURL } = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const dir = path.resolve(__dirname, '..');
const out = process.argv[2];
if (out) fs.mkdirSync(out, {recursive: true});
const url = pathToFileURL(path.join(dir, 'index.html')).href;

async function test(browser) {
  const ctx = await browser.newContext({viewport: {width: 1366, height: 768}, offline: true});
  const errors = [], external = [];
  ctx.on('page', p => p.on('pageerror', e => errors.push(e.message)));
  await ctx.route('**/*', route => {
    if (route.request().url().startsWith('file:')) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(3500);
  const get = id => page.locator('#' + id);
  const click = id => get(id).click();
  const see = async (id, re) => assert.match(await get(id).innerText(), re);
  async function shot(name) {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'overflow ' + name);
    if (out) await page.screenshot({path: path.join(out, name + '.png'), fullPage: true});
  }
  await page.goto(url);
  await shot('home');
  assert.doesNotMatch(await page.locator('body').innerText(), /enabled|disabled|활성화|정답/);
  await click('start');
  await see('predictNote', /먼저/);
  await page.keyboard.press('Space');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  assert(await get('record').isVisible());
  await shot('record');
  await page.click('[data-guess=no]');
  await see('recordFeedback', /다음 부팅/);
  const go = name => page.click('nav [data-go=' + name + ']');
  await go('practice');
  await shot('practice');
  await go('quiz');
  async function answer(now, install, reason) {
    await get('now').selectOption(now);
    await get('install').selectOption(install);
    await get('reason').selectOption(reason);
    await click('grade');
  }
  await answer('dead', 'enabled', 'cause');
  await see('progress', /완료 · S01/);
  await shot('correct');
  await click('next');
  await answer('running', 'disabled', 'sure');
  await see('feedback', /데몬/);
  await see('progress', /완료 · S01/);
  await go('talk');
  await page.locator('#talk textarea').first().fill('현재 실행에 관한 내 설명');
  await shot('talk');
  if (out) await page.pdf({path: path.join(out, 'sheet.pdf'), preferCSSPageSize: true});
  await page.reload();
  await see('progress', /완료 · S01/);
  await page.setViewportSize({width: 390, height: 844});
  await shot('mobile');
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log('PASS · file, keyboard, independent answer, correction, reload, offline · ' + browser.version());
}
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined});
  try { await test(browser); } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
