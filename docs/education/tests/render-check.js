// observe_storage.py가 읽은 네 분류만으로 LAC의 장치 배지와 교재의 선택지를 대조한다.
// 임시 오프라인 문서에서 원래 모듈을 읽는다. 로그인, 제품 HTTP API, 변경 동작을 사용하지 않는다.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');
const storage = require('../storage-rules.js');
const permissions = require('../permission-rules.js');
const scripts = path.resolve(__dirname, '../../../lac/static/js');
const origin = 'https://lac.invalid';

async function compare(browser, record) {
  const [disk, pttype, part, fsType] = record.cli;
  assert.equal(disk, 'disk');
  assert.equal(part, 'part');
  assert(['dos', 'gpt'].includes(pttype));
  assert(['ext4', 'xfs', 'vfat', 'btrfs'].includes(fsType));
  assert.deepEqual(record.model, {type: disk, pttype, children: [{type: part, fstype: fsType}]});

  const ctx = await browser.newContext({offline: true, locale: 'ko-KR', serviceWorkers: 'block'});
  const blocked = [], errors = [];
  await ctx.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === origin && route.request().method() === 'GET') {
      if (url.pathname === '/') {
        return route.fulfill({contentType: 'text/html', headers: {
          'Content-Security-Policy': "default-src 'none'; script-src 'self'; connect-src 'none'; style-src 'unsafe-inline'"
        }, body: '<!doctype html><html lang="ko"><title>LAC 표시 시험</title><main></main></html>'});
      }
      if (/^\/(?:[\w-]+\/)*[\w.-]+\.js$/.test(url.pathname)) {
        const filename = fs.realpathSync(path.join(scripts, url.pathname));
        if (filename.startsWith(scripts + path.sep)) return route.fulfill({path: filename, contentType: 'text/javascript'});
      }
    }
    blocked.push(url.pathname);
    return route.abort();
  });
  const page = await ctx.newPage();
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(origin);
  const report = await page.evaluate(async device => {
    const {api} = await import('/api.js');
    const {render} = await import('/pages/storage.js');
    const {symbolic} = await import('/pages/permissions.js');
    // 이 문서에서만 읽기 모델을 전달한다. 장치 트리의 type·pttype·fstype만 검증한다.
    const loads = [];
    api.get = async key => {
      loads.push(key);
      if (key !== '/api/storage') throw new Error('예상하지 않은 자료 요청');
      return {devices: [device]};
    };
    const container = document.querySelector('main');
    await render(container, {params: {tab: 'tree'}});
    const rows = Array.from(container.querySelectorAll('.tree-row'), el =>
      Array.from(el.querySelectorAll('.badge'), cell => cell.textContent));
    const modes = Array.from({length: 4096}, (_, i) => [symbolic(i, '-'), symbolic(i, 'd')]);
    return {rows, modes, loads};
  }, record.model);
  assert.deepEqual(report.loads, ['/api/storage']);
  const label = id => storage.rows.find(r => r.id === id);
  assert.deepEqual(report.rows, [[label('deviceType').values[disk], label('tableType').guiValues[pttype]],
    [label('deviceType').values[part], label('fsType').values[fsType]]]);
  for (const [n, pair] of report.modes.entries()) {
    const mode = n.toString(8).padStart(4, '0');
    assert.deepEqual(pair, [permissions.describe(mode, false).symbolic, permissions.describe(mode, true).symbolic]);
  }
  assert.deepEqual(errors, []);
  assert.deepEqual(blocked, []);
  console.log('PASS · 독립 렌더링 · 장치 배지', report.rows.flat().join(' / '), '· 권한 표기 8192개 · 운영 GUI 로그인 미실시');
  await ctx.close();
}

(async () => {
  const data = fs.readFileSync(0, 'utf8');
  if (!data.trim()) throw Error('실측 입력이 없습니다. observe_storage.py 결과를 표준 입력으로 전달하세요.');
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined});
  try { await compare(browser, JSON.parse(data)); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
