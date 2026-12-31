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
  async function answer(now, install, reason, evidence) {
    await get('now').selectOption(now);
    await get('install').selectOption(install);
    await get('reason').selectOption(reason);
    await get('evidence').selectOption(evidence);
    await click('grade');
  }
  await answer('dead', 'enabled', 'cause', 'server');
  await see('progress', /완료 · S01/);
  await shot('correct');
  await click('next');
  await answer('running', 'disabled', 'sure', 'time');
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
  const start = async route => {
    await page.locator('[name=prediction]').last().check();
    await page.click('[data-start=' + route + ']');
  };
  const snapshot = () => page.evaluate(() => JSON.stringify(localStorage));
  const before = await snapshot();
  await click('group');
  await see('groupView', /활성 상태 옆/);
  await shot('projection');
  await page.click('#groupView [data-home]');
  assert.equal(await snapshot(), before);
  const teacherPromise = ctx.waitForEvent('page');
  await page.click('a[href="teacher.html"]');
  const teacher = await teacherPromise;
  await teacher.waitForLoadState();
  assert.match(await teacher.locator('body').innerText(), /강사용 진행 카드/);
  await teacher.close();
  await start('observe');
  await shot('observe-mobile');
  await get('steps').locator('summary').click();
  await get('observation').locator('summary').click();
  const raw = 'Id=demo.service\nLoadState=loaded\nActiveState=active\nSubState=running\nUnitFileState=disabled';
  async function paste(value) {
    await get('paste').fill(value);
    await click('parse');
    assert.equal(await get('paste').inputValue(), '');
  }
  for (const bad of [raw + '\nId=other.service', raw + '\nBad=field', raw.replace('active', '<img>'), 'x'.repeat(513)]) {
    await paste(bad);
    assert.notEqual(await get('parsed').innerText(), '');
    assert.equal(await get('Id').inputValue(), '');
  }
  await paste(raw);
  await paste(raw.replace('disabled', 'enabled'));
  await see('parsed', /기존 입력/);
  assert.equal(await get('UnitFileState').inputValue(), 'disabled');
  await get('observation').locator('summary').click();
  async function observe(target, state) {
    for (const [field, value] of Object.entries({server: '가', target, source: 'detail', runState: 'current', bootState: state, fresh: 'yes', LoadState: 'loaded'})) {
      await get(field).selectOption(value);
    }
    for (const [field, value] of Object.entries({unit: 'demo.service', Id: 'demo.service',
      active: 'active', sub: 'running', enabled: state === 'pending' ? '' : 'disabled', ActiveState: 'active',
      SubState: 'running', UnitFileState: 'disabled', runAt: '16:10:12'})) await get(field).fill(value);
    await click('compare');
  }
  await observe('나', 'current');
  await see('comparison', /비교 중단/);
  await get('target').selectOption('가');
  await get('unit').fill('<img>.service');
  await click('compare');
  await see('invalid', /유닛 이름/);
  await observe('가', 'pending');
  await see('comparison', /실행 · 입력한 값이 일치함/);
  await see('comparison', /판단 보류 · 읽는 중/);
  await see('comparison', /16:10:12/);
  await shot('pending-mobile');
  await get('bootState').selectOption('current');
  await get('enabled').fill('disabled');
  await click('compare');
  await click('reread');
  assert.equal(await get('active').inputValue(), '');
  await observe('가', 'current');
  await see('comparison', /실행 값 그대로 · 설정 값 그대로/);
  await get('enabled').fill('enabled');
  await see('invalid', /이전 비교/);
  assert(await get('reread').isHidden());
  await click('compare');
  await see('comparison', /입력 차이/);
  await see('comparison', /설정 변화 판단 보류/);
  assert.equal(await snapshot(), before);
  await page.setViewportSize({width: 1366, height: 768});
  await shot('compare');
  await page.evaluate(() => document.documentElement.style.fontSize = '200%');
  await shot('large');
  await page.evaluate(() => document.documentElement.style.fontSize = '');
  await page.reload();
  await start('record');
  await go('quiz');
  await see('quizTitle', /S03/);
  await click('reveal');
  await see('feedback', /해설/);
  await answer('failed', 'enabled', 'cause', 'time');
  await see('feedback', /연습 정답/);
  await page.reload();
  await start('record');
  await go('quiz');
  await see('quizTitle', /S04/);
  await go('practice');
  await get('boot').selectOption('enabled-runtime');
  await go('quiz');
  await see('quizTitle', /연습 문제/);
  await click('next');
  await see('quizTitle', /S05/);
  await page.setViewportSize({width: 390, height: 844});
  for (const step of ['record', 'practice', 'quiz', 'talk']) {
    await go(step);
    await shot(step + '-mobile');
  }

  await page.setViewportSize({width: 1366, height: 768});
  await page.click('nav [data-home]');
  await page.click('footer a[href="storage.html"]');
  await page.waitForURL('**/storage.html', {waitUntil: 'load'});
  await shot('disk-home');
  await see('progress', /미완료/);
  await page.click('[data-open=read]');
  await see('required', /예상을/);
  await page.keyboard.press('Space');
  const disk = step => page.click('[data-open=' + step + ']:visible');
  await disk('read');
  await page.click('#displayCheck summary');
  await see('displayCheck', /disk · GPT/);
  await see('displayCheck', /part · ext4/);
  await click('wrong');
  await see('check', /PTTYPE/);
  await disk('mine');
  await get('same').selectOption('yes');
  await get('terminal').selectOption('yes');
  await get('df').selectOption('yes');
  await page.click('#observeDisk button');
  await see('compareDisk', /판단 보류/);
  await get('lac').selectOption('yes');
  await page.click('#observeDisk button');
  await see('compareDisk', /입력한 값이 일치함/);
  await page.locator('details:has(#diskPairs) summary').click();
  await get('observationScope').selectOption('same');
  await get('tableTypeCli').selectOption('dos');
  await get('tableTypeGui').selectOption({label: 'MBR'});
  await see('diskPairs', /입력한 값이 일치함 · dos/);
  await get('tableTypeGui').selectOption('gpt');
  await see('diskPairs', /입력 차이/);
  await get('observationScope').selectOption('different');
  await see('diskPairs', /비교 중단/);
  await shot('disk-pairs');
  await disk('lab');
  await get('currentMount').selectOption('');
  await get('configMount').selectOption('automount');
  await see('mountResult', /현재 연결 판단 보류/);
  await see('mountResult', /접근할 때/);
  await get('example').selectOption('mbr');
  await see('diagram', /dos · MBR/);
  await page.locator('details:has(#diskChecks) summary').click();
  await get('lvCheck').selectOption('pv');
  await see('diskChecks', /구성원 표시/);
  await get('lvCheck').selectOption('lv');
  await see('diskChecks', /VG를 거쳐/);
  await see('progress', /미완료/);
  await get('example').selectOption('lv');
  await see('diagram', /물리 볼륨/);
  await shot('disk-lab');
  await disk('test');
  await click('hint');
  const choose = async (layer, mount, reason, separate) => {
    for (const [id, value] of Object.entries({layer, mount, reason, separate})) await get(id).selectOption(value);
    await page.click('#diskAnswers button.primary');
  };
  await choose('part', 'no', 'offline', 'fstab');
  await see('progress', /미완료/);
  await click('another');
  await choose('lv', 'yes', 'source', 'swap');
  await see('progress', /완료 · D02/);
  await page.setViewportSize({width: 390, height: 844});
  await shot('disk-quiz-mobile');
  await click('another');
  await choose('whole', 'no', 'empty', 'df');
  await see('feedback', /아직 모릅니다/);
  await see('progress', /완료 · D02/);
  await disk('explain');
  await page.locator('#explain textarea').last().fill('나의 저장소 답변');
  await shot('disk-talk-mobile');
  if (out) await page.pdf({path: path.join(out, 'disk.pdf'), preferCSSPageSize: true});
  await page.reload();
  await see('progress', /완료 · D02/);
  await page.click('.brand');
  // The new DOM can be interactive before deferred scripts have restored progress.
  await page.waitForURL('**/index.html', {waitUntil: 'load'});
  await see('progress', /완료 · S01/);

  // Exercise file:// from a separate Korean path, with all storage denied and no product assets.
  const tmp = fs.mkdtempSync(path.join(require('node:os').tmpdir(), '수업 자료 '));
  try {
    for (const file of ['index.html', 'reboot.svg', 'lesson.css', 'academy.js', 'rules.js', 'lesson.js']) {
      fs.copyFileSync(path.join(dir, file), path.join(tmp, file));
    }
    await page.addInitScript(() => {
      Object.defineProperty(window, 'localStorage', {get() { throw new Error('storage unavailable'); }});
    });
    await page.goto(pathToFileURL(path.join(tmp, 'index.html')).href);
    await see('warning', /이 창에서만/);
    await start('record');
    await go('quiz');
    await click('reveal');
    await answer('dead', 'enabled', 'cause', 'server');
    await see('progress', /미완료/);
    await click('next');
    await answer('exited', 'static', 'daemon', 'unit');
    await see('progress', /완료 · S02/);
    await go('talk');
    await shot('without-storage');
  } finally {
    fs.rmSync(tmp, {recursive: true, force: true});
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log('PASS · file, keyboard, independent answer, correction, reload, offline · ' + browser.version());
}
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined});
  try { await test(browser); } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
