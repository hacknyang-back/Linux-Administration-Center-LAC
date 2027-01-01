import { api, getTarget } from '../api.js';
import { h, clear, icon } from '../ui.js';
import { t, addStrings } from '../i18n.js';
import { every } from '../visible.js';
import { lessons, assessment } from '../academy-course.js';

addStrings({
  'ac.sampleTime': ['Target time · boot ID', '대상 시각 · 부팅 ID'],
  'ac.trail': ['Observed changes · last 12 · UTC', '관찰한 변화 · 최근 12건 · UTC'],
  'ac.before': ['Before', '변경 전'], 'ac.now': ['Latest reading', '최근 관찰'],
  'ac.live': ['Server observation', '현재 서버 관찰'], 'ac.start': ['Capture before', '변경 전 남기기'],
  'ac.manual': ['Read again', '다시 확인'], 'ac.pause': ['Freeze comparison', '비교 고정'],
  'ac.resume': ['Resume live readings', '실시간 복귀'], 'ac.reset': ['New observation', '새 관찰'],
  'ac.predict': ['Predict what will change. Check the same target in a separate terminal, then compare.', '어떤 값이 바뀔지 예상하세요. 별도 터미널에서 같은 대상을 확인한 뒤 비교하세요.'],
  'ac.class': ['Projector', '강의 모드'], 'ac.paper': ['Sample & A4 (KO)', '교재 표본 · A4'],
  'ac.user': ['User unit', '사용자 유닛'], 'ac.http': ['Repeat local GET on an approved test endpoint', '허용된 실습 경로에 로컬 GET 반복'],
  'ac.missing': ['Unknown', '미확인'], 'ac.noRows': ['No rows in this scope', '이 범위에서 조회된 행 없음'],
  'ac.changed': ['Changed', '변경'], 'ac.same': ['Unchanged', '동일'],
  'ac.source': ['Source · command · manager time (UTC)', '출처 · 명령 · 관리 서버 시각(UTC)'],
  'ac.stale': ['Current reading unavailable. Last observation retained.', '현재 미확인 · 마지막 관찰을 유지합니다.'],
  'ac.unstable': ['Identity changed during collection. Read again.', '수집 도중 실행 또는 부팅이 바뀌었습니다. 다시 확인하세요.'],
  'ac.identity': ['Cannot confirm the target, boot or time. Check the connection and capture again.', '대상·부팅·시각을 확인할 수 없습니다. 연결을 확인하고 다시 관찰하세요.'],
  'ac.different': ['Comparison suspended. Check node, clock, unit and boot ID.', '비교 보류 · 노드, 시계, 유닛과 부팅 ID를 확인하세요.'],
  'ac.history': ['Events between samples, cause, command, actor and external access remain unobserved.', '관측 사이의 중단 여부, 원인, 실행 명령과 사람, 외부 접근은 미확인입니다.'],
  'ac.config': ['Disk', '디스크 설정'], 'ac.loaded': ['Loaded by systemd', 'systemd가 읽은 값'],
  'ac.runtime': ['Runtime', '실행 상태'], 'ac.probe': ['Probe', '실제 요청'], 'ac.historyLabel': ['History', '기록'],
  'ac.timestamp': ['Target time', '대상 시각'], 'ac.more': ['Identity, sources & other fields', '식별 정보 · 출처 · 나머지 필드'],
  'ac.reason': ['Counterexamples & next CLI check', '반례와 다음 확인 명령'],
  'ac.scenes': ['Restart can change both start and invocation while keeping the socket address. A reload may replace workers only. Saving a file does not prove it was loaded. A failed nginx syntax check before reload can leave old workers answering. A failed restart can leave no listener. Compare / with the failing path and verify the expected code. The active nginx configuration is unknown without independent evidence.',
    '재시작 뒤 수신 주소가 같아도 시작 시각과 InvocationID가 바뀔 수 있습니다. reload 때는 작업자만 바뀔 수 있습니다. 파일 저장만으로 적용 여부는 모릅니다. reload 전 nginx 문법 검사에서 막히면 기존 작업자가 계속 응답할 수 있습니다. 재시작 실패 때는 수신이 사라질 수도 있습니다. /와 문제 경로의 기대 코드를 따로 비교하세요. 실제 적재한 nginx 설정은 독립 근거가 없으면 미확인입니다.'],
  'ac.notes': ['Changed · unchanged · unknown · next command and column', '바뀐 값 · 그대로인 값 · 아직 모르는 것 · 다음 명령과 열'],
  'ac.report': ['3 minutes · two hypotheses and conflicting observations for each, remaining possibilities, next check, same request after repair', '3분 설명 · 두 가설과 각각에 충돌하는 근거, 남는 가능성, 다음 확인, 복구 뒤 동일 요청 결과'],
  'ac.volatile': ['Private notes disappear on leaving this page. Only anonymous quiz milestones persist.', '메모는 이 화면을 떠나면 사라집니다. 익명 문제 진도만 저장합니다.'],
  'ac.invalid': ['Check the unit, absolute path and request scope.', '유닛·절대 경로·요청 범위를 다시 확인하세요.'],
  'ac.partial': ['Command warning or limited visibility', '명령 경고 또는 조회 범위 제한'],
  'ac.last': ['Previous successful read', '이전 정상 관찰'],
  'ac.auto': ['Visible only · automatic', '보일 때 자동 확인'],
  'ac.pin': ['Checking again will keep the baseline. New observation clears both readings.', '다시 확인해도 변경 전은 유지합니다. 새 관찰은 두 값을 지웁니다.'],
  'ac.clear': ['Discard this comparison and start over?', '현재 비교를 지우고 새로 시작할까요?'],
});

// Ephemeral snapshots per tab, server and lesson. Never put server data in browser storage.
const rooms = new Map();
window.addEventListener('lac:clear-session', () => rooms.clear());
const clock = at => new Date(at * 1000).toISOString().slice(11, 23);
const num = i => String(i + 1).padStart(2, '0');
const btn = (label, onclick, cls = '') => h('button.btn' + cls, { type: 'button', onclick }, t(label));
const link = (href, title) => h('a.btn.sm', { href }, title, ' ↗');

function evidence(o, sample, target) {
  const q = encodeURIComponent;
  const to = (page, params = '') => link('#/' + page + params, t('nav.' + page));
  if (o.lesson === 2) return [to('storage'), link('#/storage?tab=mounts', 'findmnt'), link('#/storage?tab=swap', 'swap')];
  if (o.lesson === 3) return [to('permissions', '?file=' + q(o.path)), to('users'), to('groups')];
  if ([5, 6, 7].includes(o.lesson)) return [to('network', '?tab=' + ['interfaces', 'routes', 'dns'][o.lesson - 5]), to('topology')];
  const pid = sample?.rows.MainPID?.value;
  return [
    !o.user_unit && to('services', '?q=' + q(o.unit)),
    to('processes', pid && pid !== '0' ? '?q=' + q(pid) : ''),
    link('#/processes?tab=listening&q=' + o.port, 'TCP ' + o.port),
    to('network'), !o.user_unit && to('logs', '?unit=' + q(o.unit)), to('audit', '?target=' + q(target)),
    o.lesson !== 8 && to('permissions', '?open=1&file=' + q(o.path)),
    o.unit === 'nginx.service' && !o.user_unit && link('#/svc/nginx', 'nginx'),
  ];
}

const mainFields = ['ActiveState', 'SubState', 'is-active', 'is-enabled', 'MainPID', 'ExecMainStartTimestamp',
  'InvocationID', 'PID PPID STAT COMM', 'TCP LISTEN', 'inode · size · mtime', 'journal UTC'];
function comparable(before, latest) {
  return latest && before.node && before.boot && before.node === latest.node && before.boot === latest.boot
    && before.epoch && latest.epoch >= before.epoch && (!before.rows.Id ||
      (before.rows.Id.value && before.rows.Id.value === latest.rows.Id?.value));
}

function comparison(area, room, stale) {
  const { before, latest } = room;
  if (!before) { clear(area); return; }
  const ok = !stale && comparable(before, latest);
  const stamp = sample => sample ? new Date(sample.started * 1000).toISOString().slice(0, 23) + ' – ' + clock(sample.ended) + ' UTC' : '—';
  const display = row => row?.value == null ? t('ac.missing') : row.value === '' ? t('ac.noRows') : String(row.value);
  const source = row => row && h('div', h('b', t(row.group === 'history' ? 'ac.historyLabel' : 'ac.' + row.group)),
    ' · ', clock(row.at), row.exit != null ? ' · exit ' + row.exit : '', row.warning ? ' · ' + t('ac.partial') : '', h('code', row.command));
  function line(key) {
    const a = before.rows[key], b = latest?.rows[key];
    const status = !ok || a.value == null || b?.value == null ? 'missing' : a.value === b.value ? 'same' : 'changed';
    const previous = b && b.value == null && ok && room.good?.get(key);
    const field = h('div.ac-row', {'data-field': key, 'data-status': status},
      h('div.ac-label', h('b', key), h('span', latest ? t('ac.' + status) : '')),
      h('pre', display(a)), h('pre', latest ? display(b) : '—',
        previous ? h('small', t('ac.last'), ' · ', clock(previous.at), ' UTC\n', display(previous)) : null));
    return field;
  }
  const keys = Object.keys(before.rows);
  const primary = room.options.lesson === 8 ? ['journal UTC', 'boots', 'LAC'] :
    keys.includes('MainPID') ? [...mainFields.slice(0, 9), ...keys.filter(k => k.startsWith('GET ')), ...mainFields.slice(9)] :
      keys.filter(k => !['boot', 'node', 'clock'].includes(k));
  const opened = area.querySelector('details')?.open;
  const focused = document.activeElement === area.querySelector('summary');
  const scroll = new Map([...area.querySelectorAll('[data-field] pre')].filter(p => p.scrollTop)
    .map(p => [p.parentNode.dataset.field + p.matches(':last-child'), p.scrollTop]));
  const details = h('details', {open: opened}, h('summary', t('ac.more')), keys.filter(k => !primary.includes(k)).map(line),
    h('h3', t('ac.source')), keys.map(key => h('div.ac-row.ac-source', h('b', key), source(before.rows[key]), source(latest?.rows[key]) || h('div'))));
  const head = h('div.ac-row.ac-head', h('b', before.node || t('ac.missing')),
    h('div', h('b', t('ac.before')), h('small', stamp(before))),
    h('div', h('b', t(stale ? 'ac.last' : 'ac.now')), h('small', stamp(latest))));
  const targetStamp = s => s ? h('div', s.epoch ? new Date(s.epoch * 1000).toISOString() : t('ac.missing'),
    h('small', s.boot || t('ac.missing'))) : h('div', '—');
  const changes = room.trail?.length ? h('div.ac-trail', h('b', t('ac.trail')), room.trail.map(s => h('div', s))) : null;
  clear(area, !stale && latest && !ok ? h('p.guard.warn', t('ac.different')) : null, head,
    h('div.ac-row.ac-target', h('b', t('ac.sampleTime')), targetStamp(before), targetStamp(latest)),
    primary.map(line), changes, details);
  if (focused) area.querySelector('summary').focus({preventScroll: true});
  if (scroll.size) for (const p of area.querySelectorAll('[data-field] pre'))
    p.scrollTop = scroll.get(p.parentNode.dataset.field + p.matches(':last-child')) || 0;
}

export function render(root, ctx) {
  const i = /^[1-9]$/.test(ctx.sub[0]) ? Number(ctx.sub[0]) - 1 : 0;
  const target = getTarget(), key = target + '/' + i;
  const service = [0, 3, 8].includes(i), unit = service || i === 7;
  const initial = { lesson: i + 1, unit: ctx.params.unit || 'nginx.service', user_unit: false, port: 80,
    probe: false, route: '/docs', path: service ? '/etc/nginx/nginx.conf' : i === 1 ? '/tmp' : '/etc/hosts',
    interface: 'lo', destination: '127.0.0.1', name: 'localhost' };
  let room = rooms.get(key) || {options: initial};
  if (ctx.params.unit && ctx.params.unit !== room.options.unit) room = {options: initial};
  rooms.set(key, room);
  if (rooms.size > 24) rooms.delete(rooms.keys().next().value);
  const o = room.options, inputs = {};
  let gone = false, busy = false, stale = !!room.before, revision = 0;
  const shell = h('section.academy'), status = h('span', {role: 'status'}), board = h('div.ac-board');
  const actions = h('div.ac-tools'), paths = h('div.ac-tools'), fields = h('div.ac-tools');
  const period = ctx.target ? 10000 : i === 1 ? 15000 : 3000;
  function field(id, label, type = 'text') {
    const control = h('input', {type, name: id, autocomplete: 'off'});
    if (type === 'checkbox') control.checked = o[id]; else control.value = o[id];
    inputs[id] = control;
    fields.append(h('label', type === 'checkbox' ? control : null, label, type === 'checkbox' ? null : control));
  }
  if (unit) { field('unit', 'systemd'); field('user_unit', t('ac.user'), 'checkbox'); }
  if (service || i === 1 || i === 2) field('path', t('path'));
  if (service) { field('port', 'TCP', 'number'); field('route', 'HTTP'); field('probe', t('ac.http'), 'checkbox'); }
  if (i === 4) field('interface', 'ip link');
  if (i === 5) field('destination', 'ip route get');
  if (i === 6) field('name', 'getent / dig');
  function controls() {
    for (const el of Object.values(inputs)) el.disabled = !!room.before || busy;
    clear(actions, !room.before ? btn('ac.start', () => read(true), '.primary') : [
      btn('ac.manual', () => read(false), '.primary'),
      btn(room.paused ? 'ac.resume' : 'ac.pause', () => { room.paused = !room.paused; revision++; controls(); if (!room.paused) read(); }),
      btn('ac.reset', () => {
        if (!window.confirm(t('ac.clear'))) return;
        room = {options: o}; rooms.set(key, room); stale = false; clear(board); clear(status); controls();
      })], status);
    if (room.paused) clear(status, t('ac.pause'));
    clear(paths, evidence(o, room.latest || room.before, target));
  }
  async function read(start = false) {
    if (gone || busy || document.hidden || (!start && !room.before)) return;
    if (start) {
      for (const [id, el] of Object.entries(inputs)) {
        o[id] = el.type === 'checkbox' ? el.checked : el.type === 'number' ? Number(el.value) : el.value.trim();
      }
    }
    const previous = room, current = revision;
    const active = () => current === revision && !gone && !document.hidden && previous === room && target === getTarget();
    busy = true;
    if (start) { controls(); clear(status, t('loading')); }
    try {
      const data = await api.post('/api/academy/observe', {...o, since: room.before?.epoch}, target);
      if (!active()) return;
      if (data.target !== target || data.unstable) throw Error('unstable');
      if (!data.node || !data.boot || !data.epoch || (room.before && data.node !== room.before.node)) throw Error('identity');
      if (start) room.before = data;
      else {
        const prev = room.latest || room.before;
        if (comparable(room.before, data) && comparable(prev, data)) {
          const delta = Object.entries(data.rows).filter(([k, r]) => !['clock', 'journal UTC'].includes(k)
            && prev.rows[k]?.value !== r.value);
          if (delta.length) {
            room.trail ||= [];
            const fields = delta.map(([k, r]) => k + (r.value == null ? ' ?' : r.value.length <= 42 ? ' ' + r.value : ''));
            room.trail.push(clock(data.ended) + ' · ' + fields.join(' · '));
            if (room.trail.length > 12) room.trail.shift();
          }
        }
        room.latest = data;
      }
      if (!room.good) room.good = new Map();
      if (comparable(room.before, data)) {
        for (const [name, item] of Object.entries(data.rows)) if (item.value != null) room.good.set(name, item);
      }
      stale = false;
      clear(status, room.paused ? t('ac.pause') : t('ac.auto') + ' · ' + period / 1000 + 's');
      comparison(board, room, false);
      if (paths.dataset.pid !== (data.rows.MainPID?.value || '')) {
        paths.dataset.pid = data.rows.MainPID?.value || '';
        clear(paths, evidence(o, data, target));
      }
    } catch (e) {
      if (!active()) return;
      stale = true;
      clear(status, h('b', t(e.message === 'unstable' ? 'ac.unstable' : e.message === 'identity' ? 'ac.identity' :
        [400, 422].includes(e.status) ? 'ac.invalid' : 'ac.stale')));
      comparison(board, room, true);
    } finally {
      busy = false;
      if (!gone && start) controls();
      if (!gone && current !== revision && !room.paused) read();
    }
  }
  const project = btn('ac.class', () => {
    const on = shell.classList.toggle('ac-large');
    project.setAttribute('aria-pressed', String(on));
    if (on) shell.querySelectorAll('details').forEach(d => { d.open = false; });
  });
  const [file] = lessons[i];
  const notes = h('label', t('ac.notes'), h('textarea', {rows: 2, autocomplete: 'off'}));
  clear(shell, h('nav.ac-tools', lessons.map((_, n) => h('a.btn.sm', {href: '#/academy/' + (n + 1),
    class: n === i ? 'on' : '', 'aria-current': n === i ? 'page' : null}, num(n), ' ', t('ac.name' + n)))),
    h('div.card.ac-intro', h('div.ac-tools', h('b', t('ac.live') + ' · ' + (ctx.target?.name || ctx.meta.host) + ' · ' + target),
      project, h('a.btn.sm', {href: '/academy/' + file + '.html', target: '_blank', rel: 'noopener'}, icon('book', 'sm'), t('ac.paper'))),
      h('h2', t('ac.question' + i)), h('p', t('ac.predict')), fields, actions),
    paths, board, unit ? h('p', t('ac.history')) : null,
    h('details', h('summary', t('ac.reason')), h('p', t('ac.hint' + i)), service ? h('p', t('ac.scenes')) : null),
    assessment(i), notes, i === 8 ? h('label', t('ac.report'), h('textarea', {rows: 4, autocomplete: 'off'})) : null,
    h('p.small.muted', t('ac.volatile'), ' ', t('ac.pin')));
  root.append(shell);
  controls();
  if (room.before) {
    clear(status, t(room.paused ? 'ac.pause' : 'ac.stale'));
    comparison(board, room, stale && !room.paused);
    if (!room.paused) read();
  }
  const stop = every(period, () => { if (!room.paused) read(); }, { onShow() {
    revision++;
    if (!room.paused) read();
  }});
  return {destroy() { gone = true; stop(); }, refresh: () => read()};
}
