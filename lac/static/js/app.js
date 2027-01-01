// App shell: auth screen, sidebar + inset content frame, breadcrumb, command palette, activity panel,
// status bar (last executed command), hash router and the global rollback bar.
import { api, setCsrf, getTarget, setTarget } from './api.js';
import { t, setLang, getLang, addStrings } from './i18n.js';
import { h, clear, icon, drawer, closeDrawers, toast, cmdLine, statusBadge, fmt, setPageContext } from './ui.js';
import { history, rollbackControls } from './actions.js';
import { getDesign, getTheme, initLook, nextDesign, setDesign, toggleTheme } from './theme.js';
import { buildFrame, designPicker } from './shell.js';
import { SERVICES, serviceName } from './svc/catalog.js';

addStrings({
  'pal.trigger': ['Search or jump to…', '검색 또는 이동…'], 'pal.theme': ['Toggle light / dark theme', '라이트 / 다크 테마 전환'],   // used before palette.js is there
  'pal.design': ['Switch to the next design', '다음 디자인으로 바꾸기'], 'pal.lang': ['Switch language (한국어 / English)', '언어 전환 (한국어 / English)'], 'pal.sidebar': ['Collapse / expand sidebar', '사이드바 접기 / 펼치기'],
  activity: ['Activity', '활동'], 'act.empty': ['Nothing has run yet. Every action you run appears here with its exact commands.', '아직 실행한 작업이 없습니다. 실행한 모든 작업이 정확한 명령과 함께 여기에 표시됩니다.'],
  live_preview: ['live preview', '실시간 미리보기'], 'sb.none': ['No commands run in this session yet', '이 세션에서 아직 실행한 명령이 없습니다'],
  'sb.last': ['Last command', '마지막 명령'], console: ['Console', '콘솔'],
  'login.h': ['Every click is a real Linux command.', '모든 클릭은 실제 리눅스 명령입니다.'],
  'login.p': ['Administer this Ubuntu machine from the browser — and see exactly which command runs, what it printed and how the result was verified.',
    '브라우저에서 이 Ubuntu 컴퓨터를 관리하세요. 어떤 명령이 실행되고, 무엇을 출력했고, 결과를 어떻게 검증했는지 그대로 보여 줍니다.'],
  'login.f1': ['Runs as a normal account', '일반 계정으로 실행'], 'login.f2': ['Root only through a verified helper', 'root 는 검증된 헬퍼로만'], 'login.f3': ['Every action audited', '모든 작업 감사 기록'],
  'login.code': ['Set-up code', '설정 코드'], 'login.code_hint': ['Shows that you own this LAC. Run this in the LAC folder on the server (./run.sh start shows it too):', 'LAC 를 설치한 사람인지 확인합니다. 서버의 LAC 폴더에서 아래 명령으로 볼 수 있습니다 (./run.sh start 도 보여 줍니다).'],
  'login.code_wrong': ['The set-up code is not right. Look it up again with ./run.sh setup-code.', '설정 코드가 맞지 않습니다. ./run.sh setup-code 로 다시 확인하세요.'], 'login.busy': ['Too many sign-ins at this moment. Try again in a few seconds.', '지금 로그인 요청이 많습니다. 몇 초 뒤 다시 시도하세요.'],
  'login.welcome': ['Welcome back', '다시 오신 것을 환영합니다'], 'lt.will': ['will run', '실행 예정'], 'lt.verify': ['verified', '검증'],
  'tg.title': ['Managed server', '관리 대상 서버'], 'tg.local': ['This server (local)', '이 서버 (로컬)'], 'tg.remote': ['Remote · SSH/Ansible', '원격 · SSH/Ansible'], 'tg.remote_short': ['remote', '원격'], 'tg.local_short': ['local', '로컬'],
  'tg.desc': ['Pages read and change the selected server. Remote servers are reached over SSH with LAC\'s key; changes run as Ansible modules.',
    '화면은 선택한 서버를 조회·변경합니다. 원격 서버는 LAC 키로 SSH 접속하며, 변경은 Ansible 모듈로 실행됩니다.'],
  'tg.manage': ['Manage servers', '서버 관리'], 'tg.unsupported': ['{page} is not available for remote servers yet', '{page} 화면은 아직 원격 서버를 지원하지 않습니다'],
  'tg.unsupported_p': ['LAC never shows this server\'s own data as if it came from {name}. Available for remote servers now: {pages}.',
    'LAC 는 이 서버의 데이터를 {name} 의 데이터처럼 표시하지 않습니다. 현재 원격 서버에서 사용 가능: {pages}.'],
  'srv.st.new': ['Not tested', '미검사'], 'srv.st.ok': ['Connected', '연결됨'], 'srv.st.auth_failed': ['Key rejected', '키 인증 실패'],
  'srv.st.unreachable': ['Unreachable', '연결 불가'], 'srv.st.host_key_unknown': ['Host key not trusted', '호스트 키 미신뢰'],
  'srv.st.host_key_changed': ['Host key CHANGED', '호스트 키 변경됨'], 'srv.st.ssh_error': ['SSH error', 'SSH 오류'],
  'srv.st.too_much_output': ['Answer too large', '응답이 너무 큼'],
  cli_equiv_remote: ['Ansible ran a module on the server; this is the Linux command with the same effect (not executed).', 'Ansible 이 서버에서 모듈을 실행했습니다. 아래는 같은 효과의 Linux 명령입니다 (실행되지 않음).'],
  'tg.all': ['All servers', '전체 서버'], 'tg.down': ['Cannot reach {name}', '{name} 에 연결할 수 없습니다'], 'tg.too_much': ['{name} answered with more than this page can show', '{name} 의 응답이 이 화면에 표시할 수 있는 양을 넘었습니다'], 'tg.check': ['Test the connection', '연결 테스트'],
  'srv.st.timeout': ['Timed out', '응답 시간 초과'], 'tg.switch_local': ['Switch to this server (local)', '이 서버(로컬)로 전환'], 'tg.gone': ['The selected server was removed; switched back to local.', '선택한 서버가 삭제되어 로컬로 전환했습니다.'],
});
// pages whose API reads/changes follow the selected target (see REMOTE_OK in lac/web/app.py)
export const REMOTE_PAGES = new Set(['fleet', 'dashboard', 'servers', 'topology', 'users', 'groups', 'permissions', 'processes', 'services', 'logs', 'packages', 'scheduler', 'storage', 'encryption', 'infra', 'svc', 'compression', 'backup', 'integrity', 'firewall', 'network', 'terminal', 'audit', 'academy', 'guide', 'security', 'settings', 'sysconf']);

export const NAV = [
  { section: 'nav.s.overview', items: [['fleet', 'gauge'], ['dashboard', 'dashboard'], ['servers', 'layers'], ['topology', 'network']] },
  { section: 'nav.s.identity', items: [['users', 'user'], ['groups', 'users'], ['permissions', 'key']] },
  { section: 'nav.s.network', items: [['network', 'network'], ['firewall', 'shield']] },
  { section: 'nav.s.system', items: [['processes', 'activity'], ['services', 'server'], ['infra', 'database'], ['logs', 'logs'], ['packages', 'package'], ['scheduler', 'clock'], ['sysconf', 'sliders']] },
  { section: 'nav.s.data', items: [['storage', 'disk'], ['encryption', 'lock'], ['compression', 'archive'], ['backup', 'save'], ['integrity', 'fingerprint']] },
  { section: 'nav.s.learn', items: [['academy', 'book'], ['guide', 'book'], ['audit', 'history'], ['security', 'shieldcheck']] },
  { section: 'nav.s.tools', items: [['terminal', 'terminal'], ['settings', 'cog']] },
];
const PAGE = Object.fromEntries(NAV.flatMap(s => s.items.map(([id, ic]) => [id, { section: s.section, icon: ic }])));

PAGE.svc = { section: 'nav.s.system', icon: 'database', nav: 'infra' };   // consoles live under Infrastructure, not in the menu
const state = { meta: null, page: null, user: null, target: null };
const root = document.getElementById('app');

const look = initLook();   // before the first render; boot() waits for it: Orbit's stylesheet is fetched only when it is the chosen design
// Prompt (프롬프트), the HackNyang LAC mascot — the cat of the HackNyang home page, never redrawn (docs/brand)
const logoMark = (size = 30) => h('img.logo-img', { src: size > 40 ? '/ui/img/prompt-176.png' : '/ui/img/prompt-96.png', width: size, height: size, alt: 'Prompt', draggable: 'false' });
const wordmark = () => h('div.wordmark', h('span.wm-a', 'HackNyang '), h('b', 'LAC'));

// ---------------------------------------------------------------- auth screen
function authScreen(setup) {
  const user = h('input', { type: 'text', autocomplete: 'username', value: setup ? 'admin' : '' });
  const pw = h('input', { type: 'password', autocomplete: setup ? 'new-password' : 'current-password' });
  const pw2 = h('input', { type: 'password', autocomplete: 'new-password' });
  const code = h('input.mono', { type: 'text', autocomplete: 'off', spellcheck: 'false', placeholder: 'XXXX-XXXX-XXXX', 'aria-describedby': 'setup-code-hint' });
  const err = h('div.err.small', { style: { color: 'var(--err)', minHeight: '20px' } });
  const btn = h('button.btn.primary', { type: 'submit' }, setup ? t('create_admin') : t('login'), icon('arrowright', 'sm'));
  const form = h('form', { onsubmit: async e => {
    e.preventDefault(); err.textContent = '';
    if (setup && pw.value !== pw2.value) { err.textContent = t('pw_mismatch'); return; }
    if (setup && !/^[A-Za-z0-9_.-]{3,32}$/.test(user.value.trim())) { err.textContent = t('setup_user_hint'); return; }
    if (setup && (Array.from(pw.value).length < 8 || Array.from(pw.value).length > 256)) { err.textContent = t('setup_pw_hint'); return; }
    btn.disabled = true;
    try {
      const r = await api.post(setup ? '/api/setup' : '/api/login', { username: user.value.trim(), password: pw.value, ...(setup ? { code: code.value.trim() } : {}) });
      setCsrf(r.csrf); state.user = r.user; boot();
    } catch (ex) {
      const d = String(ex.detail || '');
      err.textContent = d.startsWith('locked:') ? t('login_locked', { s: d.split(':')[1] }) : d === 'busy' ? t('login.busy') : d === 'setup_code' ? t('login.code_wrong') : setup ? d : t('login_failed');
      btn.disabled = false;
    }
  } },
  h('div.field', h('label', t('username')), user), h('div.field', h('label', t('password')), pw),
  setup ? h('div.field', h('label', t('password_repeat')), pw2) : null,
  setup ? h('div.field', h('label', t('login.code')), code, h('p.small.muted', { id: 'setup-code-hint' }, t('login.code_hint'), h('br'), h('code', './run.sh setup-code'))) : null,
  setup ? h('p.small.muted', t('setup_hint')) : null, err, btn);
  const term = h('div.login-term', h('div.lt-head', h('i'), h('i'), h('i')), h('div.lt-body',
    h('div', h('span.c', `# ${t('lt.will')}`)), h('div', h('span.p', '$ '), 'sudo useradd -m -s /bin/bash alice'),
    h('div', h('span.p', '$ '), "printf 'alice:••••' | sudo chpasswd"),
    h('div', h('span.c', `# ${t('lt.verify')}`)), h('div', h('span.p', '$ '), 'getent passwd alice  ', h('span.ok', '✓'))));
  clear(root, h('div.login-wrap',
    h('div.login-art', h('div.login-brand', logoMark(64), h('div', h('div.lb-name', 'HackNyang ', h('b', 'LAC')),
        h('div.lb-sub', h('span', 'Prompt (프롬프트)'), h('span.lb-pill', '리눅스·운영')), h('div.lb-full', 'Linux Administration Center'))),
      h('div', h('h2', t('login.h')), h('p', t('login.p')), term),
      h('div.foot', h('span', icon('user'), t('login.f1')), h('span', icon('shieldcheck'), t('login.f2')), h('span', icon('history'), t('login.f3')))),
    h('div.login-side', h('div.login-card',
      h('div.login-mini', logoMark(44), h('div', wordmark(), h('div.small.muted', 'Prompt (프롬프트) · Linux Administration Center'))),
      h('h1', setup ? t('first_setup') : t('login.welcome')), h('p', setup ? t('setup_hint') : t('sign_in')), form,
      h('div.l-foot', langToggle(), h('span.row', { style: { gap: '4px' } }, themeButton(), designButton()))))));
  setTimeout(() => (setup ? pw : user).focus(), 50);
}

// Two switches, next to each other: sun/moon = brightness (moon: a click gives dark), layout icon = design picker. Every instance
// follows the 'lac:theme' event, so the header, the login screen and the Settings page can never disagree.
function syncThemeButtons() {
  const dark = getTheme() === 'dark', tip = t(dark ? 'theme.to_light' : 'theme.to_dark'), dtip = t('ds.open', { n: t('ds.' + getDesign()) });
  document.querySelectorAll('button.theme-btn').forEach(b => { clear(b, icon(dark ? 'sun' : 'moon')); b.title = tip; b.setAttribute('aria-label', tip); });
  document.querySelectorAll('button.design-btn').forEach(b => { b.title = dtip; b.setAttribute('aria-label', dtip); });
}
window.addEventListener('lac:theme', syncThemeButtons);
// kind: whose button it is — LAC's own (btn) or the shared frame's (hn-btn)
function themeButton(kind = 'btn') { queueMicrotask(syncThemeButtons); return h(`button.${kind}.ghost.icon.theme-btn`, { type: 'button', onclick: toggleTheme }); }
function designButton(kind = 'btn') { return h(`button.${kind}.ghost.icon.design-btn`, { type: 'button', 'aria-haspopup': 'dialog', onclick: e => designPicker(e.currentTarget) }, icon('palette')); }   // labelled together with the theme button
function langToggle() {
  return h('div.btn-group', ['ko', 'en'].map(l => h('button.btn.sm', { class: getLang() === l ? 'on' : '', onclick: () => { setLang(l); location.reload(); } }, l === 'ko' ? '한국어' : 'English')));
}

// ---------------------------------------------------------------- shell
let mainEl, topHelper, rbBar, sbLast, frame = null, lastRun = null;
function dropFrame() { frame?.destroy(); frame = null; }
// keepMain: going to or coming from Orbit builds the other frame around the page and moves the page itself over untouched (open forms, an
// unsaved editor and running timers stay as they are; nothing is requested again). The other four designs share one frame: nothing is built.
function shell(keepMain = false) {
  const m = state.meta, sv = state.target, top = keepMain ? mainEl.scrollTop : 0, on = document.activeElement;
  dropFrame();
  if (!keepMain) mainEl = h('main.main', { tabindex: '-1' });
  topHelper = h('span');
  sbLast = h('button.sb-last', { onclick: openActivity, title: t('cli_history') });
  frame = buildFrame({ mount: root, main: mainEl, nav: NAV, off: id => !!sv && !REMOTE_PAGES.has(id), user: state.user, logout, openTargets, openPalette: palette,
    server: sv ? { name: sv.name, note: `${t('tg.remote')} · ${sv.user}@${sv.host}`, icon: 'globe', remote: true } : { name: m.host, note: m.os, icon: 'server' },
    tools: kind => [themeButton(kind), designButton(kind), topHelper,
      h(`button.${kind}.ghost.sm.act-btn`, { type: 'button', onclick: openActivity, title: t('cli_history'), 'aria-label': t('activity') }, icon('history', 'sm'), h('span.lbl.hide-sm', t('activity'))),
      h('span.hide-sm.lang-sw', langToggle())],
    status: [sbLast, h('span.sb-item', icon('user', 'sm'), sv ? `${sv.user}@${sv.name} (ssh)` : `${m.app_user}@${m.host}`), h('span.sb-item', icon('globe', 'sm'), m.bind)] });
  mainEl.scrollTop = top;
  if (keepMain && mainEl.contains(on)) on.focus({ preventScroll: true });      // moving the page took the keyboard away from the field it was in
  renderHelperBadge();
  renderLast(lastRun);
  if (!keepMain) (window.requestIdleCallback || (f => setTimeout(f, 1500)))(() => paletteModule().catch(() => {}), { timeout: 5000 });
  if (!keepMain) api.get('/api/audit', { limit: 1 }).then(d => d.items[0] && renderLast(d.items[0])).catch(() => {});
}
window.addEventListener('lac:design', () => {
  if (!frame?.el.isConnected) return;                  // the sign-in page has no frame: its CSS follows the attribute
  if (frame.orbit !== (getDesign() === 'orbit')) { const y = frame.scroll(); shell(true); frame.scroll(y); }
  paintHeader();
  if (state.page?.redesign) state.page.redesign();     // a page composed differently per design (the server dashboard)
});
async function logout() { await api.post('/api/logout'); location.hash = ''; location.reload(); }
// Not part of the first screen, so not part of the first load: fetched once the screen is idle, or by the first use, whichever is earlier.
const paletteModule = () => import('./palette.js');
async function palette() {
  let openPalette;
  try { ({ openPalette } = await paletteModule()); } catch { return toast(t('server_unreachable'), '', 'error'); }
  openPalette({
    pages: NAV.flatMap(s => s.items.map(([id, ic]) => ({ label: t('nav.' + id), sub: t(s.section), icon: ic, href: `#/${id}` }))),
    commands: [{ label: t('pal.theme'), icon: 'moon', run: toggleTheme }, { label: t('pal.design'), sub: `${t('ds.' + getDesign())} → ${t('ds.' + nextDesign())}`, icon: 'palette', run: async () => { if (await setDesign(nextDesign()) === false) toast(t('ds.failed'), '', 'error'); } }, { label: t('pal.lang'), icon: 'globe', run: () => { setLang(getLang() === 'ko' ? 'en' : 'ko'); location.reload(); } },
      { label: t('activity'), sub: t('cli_history'), icon: 'history', run: openActivity }, ...(frame.foldable() ? [{ label: t('pal.sidebar'), icon: 'sidebar', run: frame.toggle }] : []),
      { label: t('logout'), icon: 'logout', run: logout }],
  });
}
function renderHelperBadge() {
  const hs = state.meta.helper;
  frame.mark(state.target ? '' : hs.usable && hs.current ? 'ok' : hs.usable ? 'warn' : 'perm');   // the helper says nothing about a remote server
  clear(topHelper, hs.usable ? (hs.current ? h('span.badge.ok', { title: t('helper_ok_tip') }, h('span.hide-sm', t('helper_ok')))
    : h('span.badge.warn', { title: t('helper_outdated_tip') }, h('span.hide-sm', t('helper_outdated'))))
    : h('span.badge.perm-req', { title: t('helper_missing_tip') }, h('span.hide-sm', t('helper_missing'))));
}
const cls = { success: 'ok', failed: 'err', invalid: 'err', no_change: 'info', permission_required: 'perm' };
function renderLast(r) {
  lastRun = r;
  if (!r) return clear(sbLast, icon('terminal', 'sm'), h('span', t('sb.none')));
  const s = (r.steps || [])[0];
  const cmd = s ? (s.kind === 'api' ? (s.api || s.display) : s.display) : (r.cli || [])[0] || r.action;
  const rc = s && s.kind !== 'api' && Number.isInteger(s.returncode) ? s.returncode : null;   // only a real exit status of a command that ran
  clear(sbLast, h('span.dot', { class: cls[r.status] || 'warn' }), h('span', t('sb.last') + ':'), h('code', (s && s.privileged ? '# ' : '$ ') + cmd),
    rc === null ? null : h('span.sb-exit', { class: rc ? 'bad' : '' }, `exit ${rc}`), h('span.hide-sm', `· ${r.title || r.action}`));
}
export function helperNotice() {
  const hs = state.meta.helper;
  if (hs.usable && hs.current) return null;
  return h('div.helper-warning', icon('lock'), h('span', hs.usable ? t('helper_outdated_tip') : t('helper_missing_tip')),
    h('code.small', 'sudo bash scripts/setup-privileged.sh'));
}

// ---------------------------------------------------------------- target switcher (Phase 4)
async function openTargets() {
  const body = h('div', h('div.loading', h('span.spinner')));
  const dr = drawer({ title: t('tg.title'), iconName: 'layers', body, foot: [h('a.btn', { href: '#/fleet', onclick: () => dr.close() }, icon('gauge', 'sm'), t('nav.fleet')),
    h('a.btn', { href: '#/servers', onclick: () => dr.close() }, icon('cog', 'sm'), t('tg.manage'))] });
  let items = [];
  try { items = (await api.get('/api/servers')).items; } catch { items = []; }
  const cur = getTarget();
  const row = (id, ic, name, sub, badge) => h('button.target-row', { class: String(id) === cur ? 'on' : '', 'aria-current': String(id) === cur ? 'true' : null,
    onclick: () => { selectTarget(id); dr.close(); } }, icon(ic, 'sm'), h('span.tr-text', h('b', name), h('small', sub)), badge);
  clear(body, h('p.small.muted', { style: { marginTop: 0 } }, t('tg.desc')),
    row('local', 'server', state.meta.host, `${t('tg.local')} · ${state.meta.app_user}`, null),
    items.map(s => row(s.id, 'globe', s.name, `${s.role} · ${s.user}@${s.host}:${s.port}`, h('span.badge', { class: s.status === 'ok' ? 'ok' : s.status === 'new' ? 'info' : 'err' }, t('srv.st.' + s.status)))));
}
export async function selectTarget(id, hash = null) {
  if (state.page && state.page.canLeave && !(await state.page.canLeave())) return;
  if (state.page && state.page.destroy) { state.page.destroy(); state.page = null; }
  navSeq++;                       // a page still rendering for the old server is dropped when it finishes
  closeDrawers();                 // a detail panel of the old server must not act on the new one
  if (mainEl) clear(mainEl, h('div.loading', h('span.spinner'), ' ', t('loading')));   // nothing of the old server stays clickable
  // pushState (not location.hash =) : no hashchange may render the next page before boot() has switched the target
  if (hash && hash !== location.hash) { window.history.pushState(null, '', hash); lastHash = hash; }
  else if (!location.hash) window.history.replaceState(null, '', '#/dashboard');
  boot(String(id));               // the target changes only together with the header, in one step (boot)
}

// ---------------------------------------------------------------- activity panel (what really ran)
async function openActivity() {
  const body = h('div', h('div.loading', h('span.spinner')));
  drawer({ title: t('activity'), iconName: 'history', body });
  let rows = [];
  try { rows = (await api.get('/api/audit', { limit: 60 })).items; } catch { rows = []; }
  const ic = { success: 'check', failed: 'x', invalid: 'x', no_change: 'info', permission_required: 'lock' };
  const dc = { success: 'ok', failed: 'err', invalid: 'err', no_change: 'info', permission_required: 'perm-req' };
  clear(body, h('p.small.muted', { style: { marginTop: 0 } }, t('cli_history_desc')),
    rows.length ? h('div.feed', rows.map(r => h('div.feed-item',
      h('span.f-dot', { class: dc[r.status] || 'warn' }, icon(ic[r.status] || 'alert')),
      h('div', h('div.f-title', h('b', r.title || r.action), statusBadge(r.status), r.privileged ? h('span.badge.outline', 'root') : null),
        h('div.f-meta', h('span', fmt.time(r.ts)), h('span.mono', r.action), h('a', { href: `#/audit?id=${r.id}` }, `#${r.id}`)),
        (r.steps || []).map(s => cmdLine(s.kind === 'api' ? (s.api || s.display) : s.display, s.kind === 'api' ? 'api' : 'exec', s.kind === 'api' ? 'API' : (s.privileged ? '#' : '$'))),
        (r.cli || []).map(c => cmdLine(c, 'edu')))))) : h('div.empty', icon('terminal'), t('act.empty')));
}

// ---------------------------------------------------------------- rollback bar
let rbTimer = null, rbShown = null;
async function refreshRollbacks() {
  let pend = [], ended;
  try { const r = await api.get('/api/rollbacks'); pend = r.pending; ended = (r.history || []).find(x => x.id === rbShown); } catch { return; }
  // the time was up while this page was open: say how it ended, also when it did not go back
  if (ended && rbShown && !pend.some(p => p.id === rbShown)) {
    const bad = { failed: 'rollback_failed', elsewhere: 'rollback_elsewhere', unknown: 'rollback_unknown' }[ended.state];
    if (ended.state !== 'kept') toast(t(bad || 'rolled_back'), ended.title || '', bad ? 'error' : 'warn');
    window.dispatchEvent(new CustomEvent('lac:action-done', { detail: {} }));
  }
  showRollbackBar(pend[0] ? { id: pend[0].id, deadline: pend[0].deadline, title: pend[0].title, remote: pend[0].remote } : null);
}
function showRollbackBar(rb) {
  if (rbBar) rbBar.remove(); rbBar = null;
  clearTimeout(rbTimer);
  rbShown = rb && rb.id;
  if (!rb) return;
  rbBar = h('div.rollback-bar', icon('alert'), h('b', t('rollback_pending')), h('span.small', rb.title || ''), h('div', { style: { flex: 1 } }),
    rollbackControls(rb, () => showRollbackBar(null)));
  mainEl.prepend(rbBar);
  rbTimer = setTimeout(refreshRollbacks, Math.max(1000, (rb.deadline - Date.now() / 1000 + 2) * 1000));
}
window.addEventListener('lac:rollback', e => showRollbackBar({ ...e.detail, title: '' }));
window.addEventListener('lac:rollback-cleared', () => { showRollbackBar(null); refreshRollbacks(); });      // the next one that waits for an answer

// ---------------------------------------------------------------- router
let lastHash = location.hash;
let navSeq = 0;     // the newest navigation: an older page that finishes rendering later is destroyed, not shown
let here = null;    // { id, pg, sub } of the page on screen
const pageTitle = () => here.id === 'svc' && SERVICES.includes(here.sub[0]) ? serviceName(here.sub[0]) : t('nav.' + (here.pg.nav || here.id));
// menu state and breadcrumb: which page this is and which machine it reads and changes — on every page
function paintHeader() {
  if (!here) return;
  const { id, pg, sub } = here, nav = pg.nav || id, tg = state.target, title = pageTitle();
  frame.place({ nav, title, section: pg.section, trail: id === 'svc' && SERVICES.includes(sub[0]) ? { section: pg.section } : null,
    chip: id === 'fleet' ? { all: true, icon: 'layers', name: t('tg.all'), title: t('tg.title') }
      : { remote: !!tg, icon: tg ? 'globe' : 'server', name: tg ? tg.name : state.meta.host, note: t(tg ? 'tg.remote_short' : 'tg.local_short'), title: `${t('tg.title')}: ${tg ? `${tg.name} — ${tg.user}@${tg.host}` : state.meta.host}` } });
}
async function route() {
  // a page with unsaved edits (the file editor) may refuse to be left: put the address back and stay
  if (state.page && state.page.canLeave && location.hash !== lastHash) {
    if (!(await state.page.canLeave())) { window.history.replaceState(null, '', lastHash || '#/dashboard'); return; }
  }
  lastHash = location.hash;
  const my = ++navSeq;
  closeDrawers();
  const [path, qs] = (location.hash.slice(2) || 'dashboard').split('?');
  const [first, ...sub] = path.split('/').filter(Boolean);
  const id = first || 'dashboard';
  const params = Object.fromEntries(new URLSearchParams(qs || ''));
  const pg = PAGE[id] || { section: '', icon: 'info' };
  here = { id, pg, sub };
  paintHeader();
  const title = pageTitle(), fleetPage = id === 'fleet';   // the overview is about every server, so no single target is shown as "current"
  setPageContext(pg.section ? t(pg.section) : '', pg.icon);
  if (state.page && state.page.destroy) state.page.destroy();
  state.page = null;
  if (state.target && !REMOTE_PAGES.has(id)) {
    clear(mainEl, h('div.card', h('div.card-body', h('div.empty', icon('globe'), h('h3', t('tg.unsupported', { page: t('nav.' + id) })),
      h('p.small.muted', { style: { maxWidth: '560px' } }, t('tg.unsupported_p', { name: state.target.name, pages: NAV.flatMap(g => g.items).filter(([id]) => REMOTE_PAGES.has(id)).map(([id]) => t('nav.' + id)).join(', ') })),
      h('button.btn.primary', { onclick: () => selectTarget('local') }, icon('server', 'sm'), t('tg.switch_local'))))));
    return;
  }
  clear(mainEl, h('div.loading', h('span.spinner'), ' ', t('loading')));
  document.title = `${title} · LAC`;
  try {
    const mod = await import(`./pages/${id}.js`);
    if (my !== navSeq) return;
    const container = h('div');
    clear(mainEl, state.target || fleetPage ? null : helperNotice(), container);   // the local helper is irrelevant for a remote target
    mainEl.scrollTop = 0;
    const page = (await mod.render(container, { meta: state.meta, params, sub, refreshMeta, target: state.target })) || {};
    if (my !== navSeq) { page.destroy?.(); return; }
    state.page = page;
    refreshRollbacks();
  } catch (e) {
    if (my !== navSeq) return;
    const remote = String(e.detail || '').match(/^remote:(\w+)/);
    if (remote && state.target) {   // the selected server cannot be reached: say which one and why, offer the way back
      clear(mainEl, h('div.card', h('div.card-body', h('div.empty', icon('globe'), h('h3', t(remote[1] === 'too_much_output' ? 'tg.too_much' : 'tg.down', { name: state.target.name })),
        h('p.small.muted', `${state.target.user}@${state.target.host}:${state.target.port} · ${t('srv.st.' + remote[1]) || remote[1]}`), e.reason && remote[1] === 'too_much_output' ? h('p.tiny.muted.mono', { style: { maxWidth: '760px', overflowWrap: 'anywhere' } }, e.reason) : null,
        h('div.row', { style: { gap: '8px', justifyContent: 'center', flexWrap: 'wrap' } },
          h('button.btn.primary', { onclick: () => route() }, icon('refresh', 'sm'), t('refresh')),
          h('a.btn', { href: '#/fleet' }, icon('gauge', 'sm'), t('nav.fleet')),
          h('a.btn', { href: '#/servers' }, icon('pulse', 'sm'), t('tg.check')),
          h('button.btn', { onclick: () => selectTarget('local') }, icon('server', 'sm'), t('tg.switch_local')))))));
      return;
    }
    console.error(e);
    clear(mainEl, h('div', h('div.card', h('div.card-body', h('div.empty', icon('alert'), h('div', t('page_error')), h('pre.code.plain', { style: { textAlign: 'left', marginTop: '10px' } }, String(e.stack || e)))))));
  }
}
async function refreshMeta() { state.meta = await api.get('/api/meta', { fresh: 1 }); renderHelperBadge(); return state.meta; }
window.addEventListener('hashchange', () => { if (frame) route(); });   // before the frame exists there is nothing to route: boot() reads the address itself
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') frame?.close();
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && state.meta) { e.preventDefault(); palette(); }
});
window.addEventListener('lac:action-done', e => {
  if (e.detail && e.detail.status) renderLast(e.detail);
  if (state.page && state.page.refresh) state.page.refresh();
});
window.addEventListener('lac:logout', () => { if (state.user) { state.user = null; toast(t('session_expired'), '', 'warn'); boot(); } });

// ---------------------------------------------------------------- boot
let bootSeq = 0;
async function boot(next = getTarget()) {
  // everything needed to show the next server is read first (these paths do not depend on the target); only then the
  // target, the header and the page change together, so no request goes to one server while the screen names another
  const my = ++bootSeq;
  document.documentElement.lang = getLang();
  let s, meta, srv = null;
  const unreachable = () => { dropFrame(); clear(root, h('div.loading', icon('alert'), t('server_unreachable'))); };
  try { s = await api.get('/api/session', undefined, 'local'); } catch (e) { unreachable(); return; }
  await look;
  if (!s.authenticated) {
    ++navSeq;
    state.page?.destroy?.();
    state.page = null;
    window.dispatchEvent(new Event('lac:clear-session'));
    dropFrame();
  }
  if (s.setup_required) return authScreen(true);
  if (!s.authenticated) return authScreen(false);
  state.user = s.user;
  const first = location.hash.slice(2).split(/[/?]/)[0] || 'dashboard';
  if (PAGE[first]) import(`./pages/${first}.js`).catch(() => {});      // fetch the page's code while /api/meta is read; route() imports it again and reports errors
  try {
    meta = await api.get('/api/meta', undefined, 'local');
    if (next !== 'local') {
      srv = (await api.get('/api/servers', undefined, 'local')).items.find(x => String(x.id) === next) || null;
      if (!srv) toast(t('tg.gone'), '', 'warn');           // the list was read and the server is not in it any more
    }
  } catch (e) { if (my === bootSeq) unreachable(); return; }    // not read: never fall back to another server silently
  if (my !== bootSeq) return;
  state.meta = meta;
  setTarget(srv ? next : 'local');
  state.target = srv;
  shell();
  route();
}
boot();
export { state, history };
