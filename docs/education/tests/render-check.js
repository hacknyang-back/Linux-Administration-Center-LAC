// 기본은 저장소 실측 분류와 권한 표기, --network는 수업용 네트워크 카드 두 개를 대조한다.
// 임시 오프라인 문서에서 원래 모듈을 읽는다. 로그인, 제품 HTTP API, 변경 동작을 사용하지 않는다.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require('playwright');
const storage = require('../storage-rules.js');
const permissions = require('../permission-rules.js');
const scripts = path.resolve(__dirname, '../../../lac/static/js');
const origin = 'https://lac.invalid';

async function compareStorage(page, record) {
  const [disk, pttype, part, fsType] = record.cli;
  assert.equal(disk, 'disk');
  assert.equal(part, 'part');
  assert(['dos', 'gpt'].includes(pttype));
  assert(['ext4', 'xfs', 'vfat', 'btrfs'].includes(fsType));
  assert.deepEqual(record.model, {type: disk, pttype, children: [{type: part, fstype: fsType}]});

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
  return report.rows.flat().join(' / ');
}

async function compareNetwork(page) {
  // 수업용 조건을 실제 인터페이스 카드에 전달한다. 제품 세션을 열지 않는다.
  const cards = await page.evaluate(async () => {
    const {api} = await import('/api.js');
    const {render} = await import('/pages/network.js');
    api.get = async key => {
      if (key !== '/api/network') throw new Error('예상하지 않은 자료 요청');
      return {connections: [], default_devices: [], interfaces: [
        {name: 'lab0', state: 'DOWN', flags: ['UP'], ipv4: [], ipv6: []},
        {name: 'lab1', state: 'UP', ipv4: ['192.0.2.8/24', '192.0.2.9/24'], ipv6: ['2001:db8::8/64']}
      ]};
    };
    const main = document.querySelector('main');
    await render(main, {params: {tab: 'interfaces'}});
    return Array.from(main.querySelectorAll('.grid .card'), el => [
      el.querySelector('h3').textContent.trim(), el.querySelector('.badge').textContent,
      ...Array.from(el.querySelectorAll('dd')).slice(0, 2).map(dd => dd.innerText)
    ]);
  });
  assert.deepEqual(cards, [['lab0', 'DOWN', '—', '—'],
    ['lab1', 'UP', '192.0.2.8/24\n192.0.2.9/24', '2001:db8::8/64']]);
}

async function compare(browser, record) {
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
  const labels = record ? await compareStorage(page, record) : await compareNetwork(page);
  assert.deepEqual(errors, []);
  assert.deepEqual(blocked, []);
  if (record) console.log('PASS · 독립 렌더링 · 장치 배지', labels, '· 권한 표기 8192개 · 운영 GUI 로그인 미실시');
  else console.log('PASS · 수업용 조건 · LAC 상태 배지, IPv4·IPv6와 빈 칸 · 운영 GUI 로그인 미실시');
  await ctx.close();
}

(async () => {
  const network = process.argv[2] === '--network';
  const input = network ? '' : fs.readFileSync(0, 'utf8').trim();
  if (!network && !input) throw Error('실측 입력이 없습니다. observe_storage.py 결과를 표준 입력으로 전달하세요.');
  const record = network ? null : JSON.parse(input);
  if (!network) assert(record?.model);
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM || undefined});
  try { await compare(browser, record); } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
