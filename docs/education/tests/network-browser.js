// Local file only, fresh browser storage. Existing lesson records are synthetic.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const out = process.argv[2];
if (out) fs.mkdirSync(out, {recursive: true});
const url = name => pathToFileURL(path.resolve(__dirname, '..', name + '.html')).href;
const key = 'lac.network.interfaces.v1';

async function test(browser) {
  const ctx = await browser.newContext({offline: true, viewport: {width: 1366, height: 768}});
  const issues = [];
  ctx.on('page', p => {
    p.on('pageerror', e => issues.push(e.message));
    p.on('console', m => { if (m.type() === 'error') issues.push(m.text()); });
  });
  await ctx.route('**/*', route => {
    if (route.request().url().startsWith('file:')) return route.continue();
    issues.push(route.request().url());
    return route.abort();
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(4500);
  const get = id => page.locator('#' + id);
  const click = id => get(id).click();
  const go = step => page.click('nav [data-open=' + step + ']');
  const see = async (id, pattern) => assert.match(await get(id).innerText(), pattern);
  const select = (id, value) => get(id).selectOption(value);
  const stored = () => page.evaluate(() => Object.fromEntries(Object.entries(localStorage)));
  const answer = async (conclusion, basis, followup) => {
    for (const [name, value] of Object.entries({conclusion, basis, followup})) await select(name, value);
    await click('grade');
  };
  async function shot(name) {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name);
    const ids = await page.locator('[id]').evaluateAll(els => els.map(el => el.id));
    assert.equal(new Set(ids).size, ids.length);
    if (out) await page.screenshot({path: path.join(out, 'network-' + name + '.png'), fullPage: true});
  }
  const old = {};
  for (const file of ['rules', 'storage-rules', 'permission-rules', 'process-rules']) {
    const r = require('../' + file + '.js');
    const seen = r.bank.slice(0, 3).map(q => q.id);
    old[r.lesson + '.v' + r.version] = JSON.stringify({...r.initial(), seen, passed: seen[1]});
  }
  await page.goto(url('index'));
  await page.evaluate(data => {for (const [k,v] of Object.entries(data)) localStorage.setItem(k,v);}, old);
  async function follow(name) {
    await Promise.all([page.waitForURL(url(name)), page.click('footer a[href="' + name + '.html"]')]);
    await page.waitForLoadState();
  }
  await follow('network');
  await shot('start');
  await see('progress', /미완료/);
  const teacherOpened = ctx.waitForEvent('page');
  await page.click('a[href="teacher.html#network"]');
  const teacher = await teacherOpened;
  await teacher.waitForLoadState();
  assert.match(await teacher.innerText('#network'), /③과 ④/);
  await teacher.close();
  await page.click('#start [data-open=mine]');
  await see('required', /예상/);
  for (const press of ['Space','Tab','Enter']) await page.keyboard.press(press);
  assert(await get('mine').isVisible());
  for (const [id, v] of Object.entries({target: 'same', period: 'fresh', deviceCli: 'found', deviceGui: 'found',
    adminCli: 'up', carrierCli: 'lost', operCli: 'DOWN', operGui: 'UP', v4Cli: 'none', v4Gui: 'dash', v6Cli: 'one', v6Gui: 'one'})) await select(id,v);
  for (const re of [/입력 차이/, /켜짐/, /감지 안 됨/, /확정하지/, /범주 일치 · 1개/]) await see('networkPairs',re);
  await select('operGui','DOWN');
  await see('networkPairs', /범주 일치 · DOWN/);
  await shot('mine');
  await select('period','old');
  await see('networkPairs', /시점 차이/);
  await select('target','other');
  await see('networkPairs', /비교 중단/);
  await click('clear');
  assert.equal(await get('operCli').inputValue(), '');
  await go('read');
  await see('read', /UNKNOWN/);
  await go('lab');
  for (const [scene, text] of [['off', /꺼짐/], ['lost', /신호 없음/], ['link', /0개/], ['multi', /3개/]]) {
    await page.click('[data-scene=' + scene + ']');
    await see('facts', text);
    await see('badge', ['off','lost'].includes(scene) ? /^DOWN$/ : /^UP$/);
    await see('ipv4', scene === 'multi' ? /192\.0\.2\.8\/24.*192\.0\.2\.9\/24/ : /^—$/);
  }
  assert.equal(await page.locator('#linkLine mark').innerText(), 'UP');
  await page.click('[data-mark=v4]');
  assert.equal(await page.locator('#addrLines mark').count(), 2);
  assert.equal(await page.locator('#briefLine mark').count(), 2);
  await page.click('[data-mark=v6]');
  assert.equal(await page.locator('#ipv6 mark').innerText(), '2001:db8::8/64');
  assert.equal(await page.locator('#addrLines mark').innerText(), 'inet6 2001:db8::8/64');
  await page.click('[data-scene=link]');
  assert.equal(await page.locator('#addrLines mark').count(), 0);
  await see('trace', /단정할 수 없/);
  await page.click('[data-scene=multi]');
  await select('flagCheck','badge');
  await see('principle', /독립된 UP/);
  await select('flagCheck','flag');
  await see('principle', /맞아요/);
  await shot('lab');
  await go('sources');
  await select('timeCheck','now');
  await see('sourceCheck', /이전 결과/);
  await select('timeCheck','then');
  await select('sourceQuiz','addr');
  await see('sourceCheck', /발견 결과에 해당/);
  await go('test');
  await click('grade');
  assert.equal(await get('feedback').innerText(),'');
  await click('hint');
  await answer('yes','admin','link');
  await see('feedback', /연습 정답/);
  await see('progress', /미완료/);
  await click('another');
  await answer('yes','family','addr');
  await see('feedback', /두 줄 모두 IPv6/);
  await answer('no','family','addr');
  await see('progress', /미완료/);
  await click('another');
  await answer('yes','carrier','link');
  await see('progress', /완료 · N03/);
  await click('another');
  await answer('yes','admin','link');
  await see('progress', /완료 · N03/);
  await go('talk');
  await see('prediction', /주소도 있을 거예요/);
  await get('talk').locator('textarea').first().fill('면접비공개메모');
  if (out) await page.pdf({path: path.join(out, 'network.pdf'), preferCSSPageSize: true});
  const saved = {...old, [key]: JSON.stringify({lesson:'lac.network.interfaces',version:1,seen:['N01','N02','N03','N04'],passed:'N03'})};
  assert.deepEqual(await stored(), saved);
  await page.reload();
  await see('progress', /완료 · N03/);
  assert.equal(await get('talk').locator('textarea').first().inputValue(), '');
  await page.locator('[name=guess]').last().check();
  await page.click('#start [data-open=read]');
  await go('test');
  await see('question', /N05/);
  for (const width of [320,390,1024,1366]) {
    await page.setViewportSize({width,height:800});
    for (const step of ['mine','read','lab','sources','test','talk','start']) {
      if (step === 'mine' && await get('start').isVisible()) await page.click('#start [data-open=mine]');
      else await go(step);
      await shot(step + '-' + width);
    }
  }
  for (const [file, id] of [['index','S02'],['storage','D02'],['permissions','P02'],['processes','T02']]) {
    await follow(file);
    await see('progress',new RegExp(id));
    await follow('network');
    assert.deepEqual(await stored(), saved);
  }
  await page.evaluate(k => localStorage.setItem(k,'{"version":99}'),key);
  await page.reload();
  await see('warning', /이 창에서만/);
  await page.locator('[name=guess]').first().check();
  await page.click('#start [data-open=mine]');
  await go('test');
  await answer('yes','admin','link');
  await see('progress', /완료 · N01/);
  assert.deepEqual(await stored(), {...old,[key]:'{"version":99}'});
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', {get() { throw new Error('읽기 제한'); }});
  });
  await page.reload();
  await see('warning', /이 창에서만/);
  await page.locator('[name=guess]').first().check();
  await page.click('#start [data-open=read]');
  await go('test');
  await click('hint');
  await answer('yes','admin','link');
  await see('progress', /미완료/);
  await click('another');
  await answer('no','family','addr');
  await see('progress', /완료 · N02/);
  assert.deepEqual(issues,[]);
  await ctx.close();
  console.log('PASS · B4-1 · 오프라인, 네 화면 폭, 비교·복습·독립 평가, 기존 네 기록과 다른 버전 보존 · ' + browser.version());
}
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined});
  try { await test(browser); } finally { await browser.close(); }
})().catch(e => {console.error(e); process.exitCode = 1;});
