// 실제 제품에 접속하지 않는 교재 회귀시험. 출력 디렉터리를 지정하면 화면·인쇄본을 보관한다.
const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
const fs = require('node:fs');
const dir = path.resolve(__dirname, '..');
const out = process.argv[2];
if (out) fs.mkdirSync(out, {recursive: true});

async function test(browser) {
  const ctx = await browser.newContext({offline: true, viewport: {width: 1366, height: 768}});
  const errors = [], external = [];
  ctx.on('page', p => {
    p.on('pageerror', e => errors.push(e.message));
    p.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  });
  await ctx.route('**/*', route => {
    if (route.request().url().startsWith('file:')) return route.continue();
    external.push(route.request().url());
    return route.abort();
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(3500);
  const get = id => page.locator('#' + id);
  const click = id => get(id).click();
  const read = async (id, pattern) => assert.match(await get(id).innerText(), pattern);
  const select = (id, value) => get(id).selectOption(value);
  const go = id => page.click('nav [data-open=' + id + ']');
  const follow = async name => {
    await Promise.all([page.waitForURL('**/' + name), page.click('footer [href="' + name + '"]')]);
    await page.waitForLoadState();
  };
  async function shot(name) {
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), '화면 폭 초과 ' + name);
    assert(await get('warning').isHidden(), '초기화 결과 확인 ' + name);
    const ids = await page.locator('[id]').evaluateAll(els => els.map(el => el.id));
    assert.equal(ids.length, new Set(ids).size, '중복 ID ' + name);
    if (out) await page.screenshot({path: path.join(out, name + '.png'), fullPage: true});
  }
  async function start() {
    await page.click('#start [data-open=read]');
    await read('required', /예상/);
    await page.keyboard.press('Space');
    await page.keyboard.press('Tab');
    await page.keyboard.press('Enter');
    assert(await get('read').isVisible());
  }
  async function answer(values) {
    for (const [id, value] of Object.entries(values)) await select(id, value);
    await click('grade');
  }
  async function quiz(prefix, first, second, name) {
    await go('test');
    if (prefix === 'T') assert.equal(await page.locator('[id=evidence]').count(), 1, '판정 항목 ID 중복');
    await click('grade');
    assert.equal(await get('feedback').innerText(), '');
    await click('hint');
    await read('feedback', /연습/);
    await answer(first);
    await read('progress', /미완료/);
    await read('feedback', /연습 정답/);
    await click('another');
    await read('question', new RegExp(prefix + '02'));
    await answer(second);
    await read('progress', new RegExp('완료 · ' + prefix + '02'));
    await read('caseTitle', /통과/);
    await shot(name + '-quiz');
    await answer(first);
    await read('progress', new RegExp('완료 · ' + prefix + '02'));
    await go('talk');
    await get('talk').locator('textarea').first().fill('관찰 메모 <b>비공개</b>');
    assert.equal(await get('talk').locator('textarea b').count(), 0);
    assert(!await page.evaluate(() => JSON.stringify(localStorage).includes('비공개')));
    if (out) await page.pdf({path: path.join(out, name + '.pdf'), preferCSSPageSize: true});
    await page.reload();
    await read('progress', new RegExp('완료 · ' + prefix + '02'));
    assert.equal(await get('talk').locator('textarea').first().inputValue(), '');
    await start();
    await go('test');
    await read('question', new RegExp(prefix + '03'));
    await answer(first);
    await read('feedback', /다시 볼/);
    await click('another');
    await read('question', new RegExp(prefix + '04'));
    for (const width of [390, 320, 1024]) {
      await page.setViewportSize({width, height: 844});
      for (const step of ['read', 'mine', 'lab', 'diagnose', 'test', 'talk']) {
        await go(step);
        await shot(name + '-' + step + '-' + width);
      }
    }
    await page.setViewportSize({width: 1366, height: 768});
  }
  const old = {
    'lac.services.run-boot.v1': JSON.stringify({lesson: 'lac.services.run-boot', version: 1, seen: ['S01'], passed: 'S01'}),
    'lac.storage.df.v1': JSON.stringify({lesson: 'lac.storage.df', version: 1, seen: ['D01', 'D02'], passed: 'D02'})
  };
  const checkOld = async () => {
    for (const [key, raw] of Object.entries(old)) {
      assert.equal(await page.evaluate(k => localStorage.getItem(k), key), raw);
    }
  };
  await page.goto(pathToFileURL(path.join(dir, 'index.html')).href);
  await page.evaluate(records => {
    for (const [key, value] of Object.entries(records)) localStorage.setItem(key, value);
  }, old);
  await page.reload();
  await read('progress', /완료 · S01/);
  await follow('permissions.html');
  await shot('permissions');
  await start();
  await select('parentCheck', 'x');
  await read('readingCheck', /나누고/);
  await select('parentCheck', 'w');
  await read('readingCheck', /맞아요/);
  await go('mine');
  await select('observationScope', 'same');
  await select('modeCli', '0640');
  await select('modeGui', '0644');
  await read('permissionPairs', /입력 차이/);
  await select('modeGui', '0640');
  await read('permissionPairs', /입력한 값이 일치함/);
  await select('modeCli', 'denied');
  await read('permissionPairs', /보이지 않는 값/);
  await go('lab');
  await read('creation', /0640/);
  await read('specialInfo', /-rw-r-----/);
  await page.locator('#bits input').nth(7).check();
  assert.equal(await get('octal').inputValue(), '0660');
  await page.click('[data-mode="1777"]');
  await read('specialInfo', /drwxrwxrwt/);
  await get('octal').fill('<img onerror=alert(1)>');
  assert.equal(await get('specialInfo').innerText(), '');
  assert.equal(await page.locator('#bits :disabled').count(), 12);
  await read('readout', /숫자/);
  await get('octal').fill('3770');
  await read('specialInfo', /drwxrws--T/);
  await shot('mode');
  await select('request', '0777');
  await read('creation', /0750/);
  await select('defaultAcl', 'yes');
  await read('creation', /보류/);
  await select('defaultAcl', 'none');
  await get('mask').fill('098');
  await read('creation', /세 자리/);
  await go('diagnose');
  await read('verdict', /가능/);
  await get('file').fill('');
  await select('role', '');
  await select('action', 'create');
  assert(await get('file').isDisabled());
  assert(await get('role').isDisabled());
  await read('verdict', /거부/);
  await get('folder').fill('0700');
  await read('verdict', /가능/);
  await page.click('[data-scene=sticky]');
  await read('verdict', /거부/);
  assert(await get('role').isEnabled());
  await select('role', '');
  await read('verdict', /판단 보류 · Sticky/);
  await select('role', 'owner');
  await read('verdict', /가능/);
  await page.click('[data-scene=acl]');
  await read('verdict', /보류/);
  await quiz('P', {outcome: 'deny', basis: 'path', proof: 'parent'}, {outcome: 'deny', basis: 'entry', proof: 'parent'}, 'permissions');
  await checkOld();
  await follow('storage.html');
  await read('progress', /완료 · D02/);
  await follow('permissions.html');
  await read('progress', /완료 · P02/);
  await follow('processes.html');
  await shot('processes');
  await start();
  await select('webCheck', 'received');
  await read('httpCheck', /맞아요/);
  await go('mine');
  await select('observationScope', 'same');
  await select('ownerPidCli', 'same');
  await select('ownerPidGui', 'dash');
  await read('processPairs', /판단 보류 · 소유 정보/);
  await select('ownerPidGui', 'same');
  await read('processPairs', /입력한 값이 일치함/);
  await go('lab');
  await read('reading', /404/);
  await page.click('[data-moment="1"]');
  await read('reading', /200/);
  await shot('timeline');
  await page.click('[data-moment="2"]');
  await read('reading', /UNCONN/);
  await read('reading', /요청 미실시/);
  await page.click('[data-moment="3"]');
  await read('reading', /같은 PID 확인/);
  await read('reading', /해당 행 없음/);
  await select('closedCheck', 'udp');
  await read('socketCheck', /맞아요/);
  await go('diagnose');
  await read('limit', /4개/);
  await select('http', 'ok');
  await read('limit', /3개/);
  await read('evidenceBoard', /외부 접근성 미확인/);
  await page.click('[data-set=local]');
  await read('limit', /1개/);
  await page.click('[data-set=timeout]');
  await read('evidenceBoard', /끝나지 않았/);
  await page.click('[data-set=mismatch]');
  await read('limit', /5개/);
  await quiz('T', {conclusion: 'yes', evidence: 'process', followup: 'ps'}, {conclusion: 'hold', evidence: 'http', followup: 'request'}, 'processes');
  await follow('permissions.html');
  await read('progress', /완료 · P02/);
  await follow('processes.html');
  await read('progress', /완료 · T02/);
  await follow('index.html');
  await read('progress', /완료 · S01/);
  await checkOld();
  // 기록 접근이 막히거나 다른 버전의 자료가 있어도 같은 문제로 통과하거나 원래 기록을 덮지 않는다.
  const oldRecord = '{"lesson":"lac.processes.evidence","version":99,"seen":[],"passed":null}';
  await page.evaluate(record => localStorage.setItem('lac.processes.evidence.v1', record), oldRecord);
  await follow('processes.html');
  await read('warning', /이 창에서만/);
  await start();
  await go('test');
  await answer({conclusion: 'yes', evidence: 'process', followup: 'ps'});
  await read('progress', /완료 · T01/);
  assert.equal(await page.evaluate(() => localStorage.getItem('lac.processes.evidence.v1')), oldRecord);
  await page.addInitScript(() => {
    if (location.pathname.endsWith('/permissions.html')) {
      Object.defineProperty(window, 'localStorage', {get() { throw new Error('읽기 제한'); }});
    }
  });
  await follow('permissions.html');
  await read('warning', /이 창에서만/);
  await start();
  await go('test');
  await click('hint');
  await answer({outcome: 'deny', basis: 'path', proof: 'parent'});
  await read('progress', /미완료/);
  await click('another');
  await answer({outcome: 'deny', basis: 'entry', proof: 'parent'});
  await read('progress', /완료 · P02/);
  await follow('index.html');
  await checkOld();
  assert.deepEqual(errors, []);
  assert.deepEqual(external, []);
  console.log('PASS · HOME · 키보드, 오답, 재진입, 화면 4종, 오프라인, 기존 익명 진도 보존 · ' + browser.version());
  await ctx.close();
}
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined});
  try { await test(browser); } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
