import { api } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, pageHead, sourceLine, dataTable, drawer, kv, loading, fmt } from '../ui.js';
import { runAction } from '../actions.js';
import { every } from '../visible.js';

addStrings({
  'svc.desc': ['systemd services (systemctl list-units + list-unit-files). Start/stop changes the running state; enable/disable changes boot behaviour.', 'systemd 서비스 (systemctl list-units + list-unit-files). 시작/중지는 현재 상태를, 활성화/비활성화는 부팅 동작을 바꿉니다.'],
  'svc.unit': ['Unit', '유닛'], 'svc.active': ['Active', '활성 상태'], 'svc.sub': ['Sub', '세부'], 'svc.boot': ['At boot', '부팅 시'],
  'svc.start': ['Start', '시작'], 'svc.stop': ['Stop', '중지'], 'svc.restart': ['Restart', '재시작'], 'svc.reload': ['Reload', '설정 다시 읽기'],
  'svc.enable': ['Enable', '자동 시작'], 'svc.disable': ['Disable', '자동 시작 해제'], 'svc.running': ['Running', '실행 중'], 'svc.failed': ['Failed', '실패'],
  'svc.stopped': ['Stopped', '중지됨'], 'svc.unit_file': ['Unit file', '유닛 파일'], 'svc.status': ['systemctl status', 'systemctl status'], 'svc.logs': ['Recent logs', '최근 로그'],
  'svc.mask': ['Mask', '마스크'], 'svc.unmask': ['Unmask', '마스크 해제'], 'svc.ports': ['Listening ports (ss -tulpn, processes in this unit\'s cgroup)', '리스닝 포트 (ss -tulpn, 이 유닛 cgroup 의 프로세스)'],
  'svc.no_ports': ['No listening socket belongs to this unit\'s processes.', '이 유닛의 프로세스가 연 리스닝 소켓이 없습니다.'],
  'svc.no_ports_unpriv': ['None seen. Without root, ss cannot show which process owns another account\'s socket (see Processes & ports).', '보이지 않습니다. root 권한 없이 ss 는 다른 계정 소켓의 소유 프로세스를 보여주지 못합니다 (프로세스와 포트 화면 참고).'],
  'svc.not_running': ['Not running: no processes, so no sockets.', '실행 중이 아니므로 프로세스도 소켓도 없습니다.'], 'svc.masked_tip': ['Masked (linked to /dev/null): systemd refuses to start it until it is unmasked.', '마스크됨 (/dev/null 로 연결): 마스크를 해제하기 전에는 systemd 가 시작을 거부합니다.'], 'svc.default': ['Default target', '기본 타깃'], 'svc.change': ['Change', '변경'],
  'svc.default_help': ['multi-user.target = text console (runlevel 3), graphical.target = desktop (runlevel 5). Applies at the next boot.', 'multi-user.target = 텍스트 콘솔 (런레벨 3), graphical.target = 데스크톱 (런레벨 5). 다음 부팅부터 적용됩니다.'],
  'svc.run_read': ['Running state read {at}', '실행 상태 {at} 에 읽음'], 'svc.run_unread': ['Running state could not be read: {why}', '실행 상태를 읽지 못함: {why}'],
  'svc.boot_read': ['Boot setting read {at}, unit files unchanged since', '부팅 설정 {at} 에 읽음, 그 뒤 유닛 파일 변화 없음'],
  'svc.boot_pending': ['Reading the boot settings… the running state shown is current', '부팅 설정을 읽는 중… 실행 상태는 지금 값입니다'],
  'svc.boot_unread': ['Boot settings could not be read: {why}', '부팅 설정을 읽지 못함: {why}'], 'svc.unknown': ['unknown', '알 수 없음'], 'svc.reading': ['reading…', '읽는 중…'],
  'svc.main_pid': ['Main PID', '주 PID'], 'svc.memory': ['Memory', '메모리'], 'svc.since': ['Active since', '활성 시작'], 'svc.all_logs': ['Open in Logs', '로그 화면에서 보기'],
});
const badgeFor = a => h('span.badge', { class: a === 'active' ? 'ok' : a === 'failed' ? 'err' : a === 'activating' ? 'warn' : '' }, a || t('svc.unknown'));
const clock = ts => new Date(ts * 1000).toLocaleTimeString();

export async function render(root, ctx) {
  const src = h('div'), note = h('div.small.row', { style: { gap: '10px', margin: '0 2px 8px', flexWrap: 'wrap' } });
  let bootState = 'pending', seq = 0, gone = false, shown = '', runAt = null;
  const svcAction = (verb, u) => runAction({ action: `service.${verb}`, title: `${t('svc.' + verb)}: ${u.unit}`, iconName: { start: 'play', stop: 'stop', restart: 'restart', reload: 'refresh', enable: 'power', disable: 'power', mask: 'lock', unmask: 'unlock' }[verb],
    fixed: { unit: u.unit }, submitLabel: t('svc.' + verb) });
  const table = dataTable({ key: 'unit', initialSort: 'unit', pageSize: 400, columns: [
    { key: 'unit', label: t('svc.unit'), sort: true, render: u => h('div', h('div.name.small', u.unit.replace(/\.service$/, '')), h('div.sub', u.description)) },
    { key: 'active', label: t('svc.active'), sort: true, render: u => h('div.row', { style: { gap: '6px', flexWrap: 'nowrap' } }, badgeFor(u.active), h('span.muted.small', u.sub)) },
    { key: 'enabled', label: t('svc.boot'), sort: true, render: u => u.enabled === null ? h('span.muted.small', t(bootState === 'pending' ? 'svc.reading' : 'svc.unknown'))
      : h('span.badge', { class: u.enabled === 'enabled' ? 'accent' : u.enabled === 'masked' ? 'err' : '' }, u.enabled || '—') },
    { key: '', label: '', cls: 'actions', render: u => h('div.row', { style: { gap: '4px', justifyContent: 'flex-end', flexWrap: 'nowrap' } },
      u.enabled === 'masked' && u.active !== 'active' ? h('button.btn.sm', { title: t('svc.masked_tip'), onclick: () => svcAction('unmask', u) }, icon('unlock', 'sm'), h('span.hide-sm', t('svc.unmask')))   // a masked unit cannot start
      : u.active === 'active' ? h('button.btn.sm', { title: t('svc.stop'), onclick: () => svcAction('stop', u) }, icon('stop', 'sm'), h('span.hide-sm', t('svc.stop')))
        : h('button.btn.sm.ok', { title: t('svc.start'), onclick: () => svcAction('start', u) }, icon('play', 'sm'), h('span.hide-sm', t('svc.start'))),
      u.enabled === 'masked' ? null : h('button.btn.sm.icon', { title: t('svc.restart'), onclick: () => svcAction('restart', u) }, icon('restart', 'sm')),
      ['enabled', 'disabled'].includes(u.enabled) ? h('button.btn.sm', { onclick: () => svcAction(u.enabled === 'enabled' ? 'disable' : 'enable', u) }, t(u.enabled === 'enabled' ? 'svc.disable' : 'svc.enable')) : null) }],
    searchKeys: ['unit', 'description'],
    filters: [{ key: 'st', options: [{ value: 'all', label: t('all') }, { value: 'active', label: t('svc.running') }, { value: 'failed', label: t('svc.failed') }, { value: 'inactive', label: t('svc.stopped') }],
      test: (u, v) => u.active === v }, { key: 'en', options: [{ value: 'all', label: t('svc.boot') + ': ' + t('all') }, { value: 'enabled', label: 'enabled' }, { value: 'disabled', label: 'disabled' }, { value: 'static', label: 'static' }, { value: 'masked', label: 'masked' }],
      test: (u, v) => u.enabled === v }],
    onRow: u => details(u) });
  const tgt = h('span.mono', '…');
  const setDefault = () => runAction({ action: 'service.set_default', title: t('svc.default'), iconName: 'power', values: { target: tgt.textContent },
    fields: [{ name: 'target', label: 'systemctl set-default', type: 'select', full: true, help: t('svc.default_help'), options: ['multi-user.target', 'graphical.target'].map(x => ({ value: x, label: x })) }] }).then(load);
  root.append(pageHead('server', t('nav.services'), t('svc.desc'), [h('button.btn', { onclick: load }, icon('refresh', 'sm'), t('refresh'))]),
    h('div.card', { style: { marginBottom: '12px', padding: '12px 16px' } }, h('div.row', { style: { gap: '10px', alignItems: 'center', flexWrap: 'wrap' } }, icon('power', 'sm'), h('b', t('svc.default')), tgt,
      h('span.small.muted', '(systemctl get-default)'), h('div', { style: { flex: 1 } }), h('button.btn.sm', { onclick: setDefault }, t('svc.change')))),
    note, h('div.card', table.el), src);

  function draw(d) {
    bootState = d.boot.state; runAt = d.run.read_at;
    const rows = JSON.stringify([d.items, bootState]);
    if (rows !== shown) { table.setRows(d.items); shown = rows; }          // a periodic read without news leaves the table alone
    tgt.textContent = d.default_target || '—';
    clear(note, d.run.state === 'current' ? h('span.muted', t('svc.run_read', { at: clock(d.run.read_at) })) : h('span.badge.err', icon('alert', 'sm'), t('svc.run_unread', { why: d.run.error || '—' })),
      bootState === 'current' ? h('span.muted', t('svc.boot_read', { at: clock(d.boot.read_at) }))
        : bootState === 'pending' ? h('span', h('span.spinner'), ' ', t('svc.boot_pending')) : h('span.badge.err', icon('alert', 'sm'), t('svc.boot_unread', { why: d.boot.error || '—' })));
    clear(src, sourceLine(d._source));
    if (ctx.params.q) { table.setQuery(ctx.params.q); ctx.params.q = null; }
  }
  // The running state is on screen at once. Boot settings that have to be read (seconds on a slow machine) arrive in a second
  // answer, which carries a fresh running state too; until then the column says so instead of showing an older value.
  async function load() {
    const my = ++seq, d = await api.get('/api/services', { defer: 1 });
    if (my !== seq || gone) return;
    draw(d);
    if (d.boot.state === 'pending') full(my);
  }
  async function full(my) {
    try { const d = await api.get('/api/services'); if (my === seq && !gone) draw(d); }
    catch (e) { if (my === seq && !gone) { bootState = 'unread'; shown = ''; table.render(); clear(note, h('span.badge.err', icon('alert', 'sm'), t('svc.boot_unread', { why: e.detail || e.message || '—' }))); } }
  }
  async function details(u) {
    const body = h('div', loading()), foot = h('div.row', { style: { gap: '8px', flexWrap: 'wrap' } });
    const dr = drawer({ title: u.unit, iconName: 'server', body, foot });
    const buttons = en => clear(foot, ['start', 'stop', 'restart', 'enable', 'disable', en === 'masked' ? 'unmask' : 'mask'].map(v => h('button.btn.sm', { onclick: () => { dr.close(); svcAction(v, u); } }, t('svc.' + v))));
    buttons(u.enabled);
    const [d, logs, ports] = await Promise.all([api.get(`/api/services/${encodeURIComponent(u.unit)}`), api.get('/api/logs', { unit: u.unit, lines: 60 }),
      api.get('/api/ports').catch(() => null)]);
    const p = d.props;
    buttons(d.enabled);
    // unit → its processes (cgroup tree in systemctl status) → their listening sockets (ss -tulpn)
    const pids = new Set([...(d.status || '').matchAll(/[└├]─\s*(\d+)\s/g)].map(m => Number(m[1])).concat(p.MainPID !== '0' ? [Number(p.MainPID)] : []));
    const socks = ports ? ports.listening.filter(s => s.processes.some(x => pids.has(x.pid))) : [];
    const portsBox = [h('div.section-title', t('svc.ports')),
      socks.length ? h('div.row', { style: { gap: '6px' } }, socks.map(s => h('span.badge', { title: s.processes.map(x => `${x.name} (pid ${x.pid})`).join(', ') }, `${s.proto} ${s.local}`)))
        : h('div.small.muted', !ports ? '—' : pids.size ? (ports.privileged ? t('svc.no_ports') : t('svc.no_ports_unpriv')) : t('svc.not_running'))];
    clear(body, kv([[t('description'), p.Description], [t('svc.active'), h('span', badgeFor(p.ActiveState), ' ', p.SubState)], [t('svc.boot'), d.enabled || '—'],
      [t('svc.main_pid'), p.MainPID !== '0' ? p.MainPID : '—'], [t('svc.memory'), p.MemoryCurrent && !isNaN(p.MemoryCurrent) ? fmt.bytes(Number(p.MemoryCurrent)) : '—'],
      [t('svc.since'), p.ActiveEnterTimestamp || '—'], ['Type', p.Type], ['User', p.User || 'root'], [t('path'), h('span.mono.small', p.FragmentPath)]]),
      portsBox, h('div.section-title', t('svc.status')), h('pre.code', d.status),
      h('div.section-title', t('svc.logs'), h('a.small', { href: `#/logs?unit=${encodeURIComponent(u.unit)}`, onclick: () => dr.close() }, t('svc.all_logs'), ' →')),
      h('pre.code', { style: { maxHeight: '260px' } }, logs.entries.map(e => `${new Date(e.ts * 1000).toLocaleString()} ${e.ident}: ${e.message}`).join('\n') || '—'),
      d.unit_file ? [h('div.section-title', t('svc.unit_file')), h('pre.code.plain', d.unit_file)] : null);
  }
  await load();
  // Changes made outside LAC (systemctl in a terminal) show up by themselves while the page is visible. This server only: on a
  // remote one every look at the boot settings is a full, live read of that server.
  const stop = ctx.target ? () => {} : every(10000, () => {
    if (document.querySelector('.overlay') || bootState === 'pending') return;
    load().catch(e => { if (!gone) clear(note, h('span.badge.err', icon('alert', 'sm'), t('svc.run_unread', { why: e.detail || e.message || '—' })), runAt ? h('span.muted', t('svc.run_read', { at: clock(runAt) })) : null); });
  });
  return { refresh: load, destroy: () => { gone = true; stop(); } };
}
