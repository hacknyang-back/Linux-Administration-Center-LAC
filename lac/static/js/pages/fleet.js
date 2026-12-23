// Fleet Overview: one row per managed server with a small live summary. Details stay on the server dashboard — this page
// only answers "how many, which are reachable, which need a look, where is it". Rules and caching: lac/web/fleet.py.
import { api } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, pageHead, dataTable, fmt, toast, drawer, sourceLine } from '../ui.js';
import { selectTarget } from '../app.js';

addStrings({
  'fl.desc': ['Every registered Linux server at a glance. Open a server to see its dashboard and manage it.',
    '등록된 모든 Linux 서버를 한눈에 봅니다. 서버를 열면 그 서버의 대시보드와 관리 화면으로 이동합니다.'],
  'fl.total': ['Servers', '전체 서버'], 'fl.ok': ['Normal', '정상'], 'fl.warn': ['Caution', '주의'], 'fl.crit': ['Critical', '위험'],
  'fl.unreachable': ['Unreachable', '연결 불가'], 'fl.unknown': ['Unknown', '확인 불가'],
  'fl.state': ['State', '상태'], 'fl.server': ['Server', '서버'], 'fl.os': ['OS', 'OS'], 'fl.cpu': ['CPU', 'CPU'], 'fl.mem': ['Memory', '메모리'],
  'fl.disk': ['Fullest filesystem', '가장 찬 파일시스템'], 'fl.failed': ['Failed services', '실패 서비스'], 'fl.seen': ['Connection · last good data', '연결 · 마지막 정상 수집'],
  'fl.open': ['Open', '열기'], 'fl.more': ['Manage', '관리'], 'fl.local': ['local (manager)', '로컬(관리 서버)'], 'fl.remote': ['remote · SSH', '원격 · SSH'],
  'fl.ssh_ok': ['SSH connected', 'SSH 연결됨'], 'fl.local_conn': ['read locally', '로컬에서 직접 조회'], 'fl.collecting': ['Collecting…', '수집 중…'],
  'fl.r.nokey': ['No LAC SSH key yet', 'LAC SSH 키 없음'], 'fl.r.untrusted': ['Host key not trusted yet', '호스트 키 미신뢰'],
  'fl.r.pending': ['Not collected yet', '아직 수집 전'], 'fl.r.collect': ['Collection failed', '수집 실패'], 'fl.r.stale': ['Data too old', '데이터가 오래됨'],
  'fl.r.missing': ['Could not read: {m}', '읽지 못함: {m}'], 'fl.m.mem': ['memory', '메모리'], 'fl.m.disks': ['filesystems', '파일시스템'], 'fl.m.failed': ['services', '서비스'],
  'fl.c.auth_failed': ['Key rejected', '키 인증 실패'], 'fl.c.unreachable': ['No SSH connection', 'SSH 연결 불가'], 'fl.c.timeout': ['Timed out', '응답 시간 초과'],
  'fl.c.host_key_unknown': ['Host key not trusted', '호스트 키 미신뢰'], 'fl.c.host_key_changed': ['Host key CHANGED', '호스트 키 변경됨'], 'fl.c.ssh_error': ['SSH error', 'SSH 오류'],
  'fl.c.too_much_output': ['Answer too large', '응답이 너무 큼'],
  'fl.win_avg': ['{n} s average', '{n}초 평균'], 'fl.win_now': ['{n} s sample, not judged', '{n}초 순간값 · 판정 제외'],
  'fl.was': ['Last value {v}', '이전 값 {v}'], 'fl.last_at': ['as of {t}', '{t} 기준'], 'fl.never': ['never collected', '수집한 적 없음'], 'fl.now': ['collected {t}', '{t} 수집'],
  'fl.updated': ['Updated {t} · every {s} s while this page is open', '{t} 갱신 · 이 화면이 열려 있는 동안 {s}초 간격'],
  'fl.busy': ['collecting {n} server(s)', '{n}대 수집 중'],
  'fl.rule': ['Caution from {w} %, critical from {c} % (CPU on a {n} s average; disks per filesystem)', '{w}% 이상 주의, {c}% 이상 위험 (CPU 는 {n}초 평균, 디스크는 파일시스템별)'],
  'fl.no_remote': ['Only this server is registered. Add Linux servers to see them here.', '지금은 이 서버만 있습니다. Linux 서버를 등록하면 여기에 함께 표시됩니다.'],
  'fl.add': ['Add a server', '서버 등록'], 'fl.go': ['Go to on {name}', '{name} 에서 이동'], 'fl.filter_clear': ['Show all', '전체 보기'],
  'fl.load_failed': ['Could not load the overview', '통합 현황을 불러오지 못했습니다'],
});

const BADGE = { ok: 'ok', warn: 'warn', crit: 'err', unreachable: 'err', unknown: '' };
const RANK = { crit: 0, unreachable: 1, warn: 2, unknown: 3, ok: 4 };
const MANAGE = [['services', 'server'], ['logs', 'logs'], ['users', 'user'], ['permissions', 'key'], ['network', 'network'], ['firewall', 'shield'],
  ['storage', 'disk'], ['processes', 'activity'], ['infra', 'database'], ['sysconf', 'sliders'], ['terminal', 'terminal']];   // existing pages that work on remote targets

const reason = w => w.k === 'svc' ? w.v : w.k === 'conn' ? t('fl.c.' + w.v) : w.k === 'missing' ? t('fl.r.missing', { m: t('fl.m.' + w.v) })
  : ['nokey', 'untrusted', 'pending', 'collect', 'stale'].includes(w.k) ? t('fl.r.' + w.k) : `${w.k === 'cpu' ? 'CPU' : w.k === 'mem' ? t('fl.mem') : ''} ${w.v}`.trim();
const lvl = (pct, th) => pct >= th.crit ? 'err' : pct >= th.warn ? 'warn' : '';

export async function render(root) {
  let data = null, filter = 'all', alive = true, timer = null, seq = 0;
  const strip = h('div.fleet-sum', { role: 'group', 'aria-label': t('fl.state') });
  const note = h('div.small.muted.fleet-note'), empty = h('div'), src = h('div');
  const refreshBtn = h('button.btn', { onclick: () => load(true) }, icon('refresh', 'sm'), t('refresh'));

  const open = (r, page = 'dashboard') => selectTarget(r.local ? 'local' : r.id, `#/${page}`);
  const manage = r => {
    const d = drawer({ title: t('fl.go', { name: r.name }), iconName: 'layers', body: h('div.fleet-go', MANAGE.map(([p, ic]) =>
      h('button.btn', { onclick: () => { d.close(); open(r, p); } }, icon(ic, 'sm'), t('nav.' + p)))) });
  };

  // one metric cell: current value, or a clearly labelled previous value — never a previous value shown as current
  const metric = (r, label, get, fmtSub) => {
    const th = data.thresholds, cur = r.current && get(r.current);
    if (cur) {
      const judged = cur.judged !== false;
      return h('div.fm', { 'data-l': label }, h('b', { class: judged ? lvl(cur.pct, th) : '' }, `${Math.round(cur.pct)}%`),
        h('div.bar', { class: judged ? lvl(cur.pct, th) || 'ok' : 'neutral' }, h('span', { style: { width: Math.min(100, cur.pct) + '%' } })),
        h('small', fmtSub(cur)));
    }
    const old = r.last_ok && get(r.last_ok.data);
    return h('div.fm.none', { 'data-l': label }, h('b', '—'), old ? h('small', t('fl.was', { v: `${Math.round(old.pct)}%` })) : null);
  };

  const table = dataTable({
    key: 'id', search: true, searchKeys: ['name', 'address', 'os', 'role'], initialSort: 'state', pageSize: 500,
    onRow: r => open(r), rowClass: r => `fleet-row st-${r.state}`,
    columns: [
      { key: 'state', label: t('fl.state'), sort: r => RANK[r.state] * 1000 + (r.local ? 0 : 1), render: r => h('div.fleet-state',
        h('span.badge', { class: BADGE[r.state] }, t('fl.' + r.state)),
        r.reasons.length ? h('small', { title: r.reasons.map(reason).join('\n') }, r.reasons.slice(0, 2).map(reason).join(' · ') + (r.reasons.length > 2 ? ` +${r.reasons.length - 2}` : '')) : null) },
      { key: 'name', label: t('fl.server'), sort: r => r.name, render: r => h('div.fleet-name',
        h('b', h('span.fl-nm', icon(r.local ? 'server' : 'globe', 'sm'), h('span', r.name)), r.role ? h('span.badge.outline', r.role) : null),
        r.local ? h('small', t('fl.local')) : h('small.mono', r.address), r.local ? null : h('small', t('fl.remote'))) },
      { key: 'os', label: t('fl.os'), sort: r => r.os || '', cls: 'fleet-os', render: r => r.os || '—' },
      { key: 'cpu', label: t('fl.cpu'), sort: r => -(r.current?.cpu?.pct ?? -1), render: r => metric(r, t('fl.cpu'), d => d.cpu, c => t(c.judged ? 'fl.win_avg' : 'fl.win_now', { n: c.window_s })) },
      { key: 'mem', label: t('fl.mem'), sort: r => -(r.current?.mem?.pct ?? -1), render: r => metric(r, t('fl.mem'), d => d.mem, c => `${fmt.bytes(c.used)} / ${fmt.bytes(c.total)}`) },
      { key: 'disk', label: t('fl.disk'), sort: r => -(r.current?.disk?.pct ?? -1), render: r => metric(r, t('fl.disk'), d => d.disk, c => `${c.mount} · ${fmt.bytes(c.avail)}`) },
      { key: 'failed', label: t('fl.failed'), num: true, sort: r => -(r.current?.failed?.length ?? -1), render: r => {
        const f = r.current?.failed;
        if (!f) return h('div.fm.none', { 'data-l': t('fl.failed'), title: r.last_ok?.data.failed ? t('fl.was', { v: String(r.last_ok.data.failed.length) }) : '' }, '—');
        return h('div.fm', { 'data-l': t('fl.failed') }, h('b', { class: f.length ? (r.reasons.some(w => w.k === 'svc' && w.level === 'crit') ? 'err' : 'warn') : '' }, String(f.length)),
          f.length ? h('small', { title: f.join('\n') }, f[0].replace('.service', '') + (f.length > 1 ? ` +${f.length - 1}` : '')) : null); } },
      { key: 'seen', label: t('fl.seen'), sort: r => r.collected_at || r.last_ok?.at || 0, render: r => h('div.fleet-seen',
        h('span', r.collecting ? t('fl.collecting') : r.connection === 'ok' ? t('fl.ssh_ok') : r.connection === 'local' ? t('fl.local_conn')
          : r.connection === 'nokey' || r.connection === 'untrusted' ? t('fl.r.' + r.connection) : r.connection === 'unchecked' ? t('fl.r.pending') : t('fl.c.' + r.connection)),
        h('small', r.collected_at ? t('fl.now', { t: fmt.time(r.collected_at) }) : r.last_ok ? t('fl.last_at', { t: fmt.time(r.last_ok.at) }) : t('fl.never'))) },
      { key: 'go', label: '', render: r => h('div.fleet-actions',
        h('button.btn.sm', { onclick: () => open(r), 'aria-label': `${t('fl.open')} ${r.name}` }, icon('dashboard', 'sm'), t('fl.open')),
        h('button.btn.sm.ghost', { onclick: () => manage(r), 'aria-label': `${t('fl.more')} ${r.name}` }, t('fl.more'))) },
    ],
  });

  function paint() {
    const s = data.summary;
    clear(strip, ['total', 'ok', 'warn', 'crit', 'unreachable', 'unknown'].map(k => {
      const key = k === 'total' ? 'all' : k;
      return h('button.fleet-card', { class: `k-${k}${s[k] ? '' : ' zero'}`, 'aria-pressed': String(filter === key), onclick: () => { filter = filter === key ? 'all' : key; paint(); } },
        h('span', k === 'total' ? icon('layers', 'sm') : h('span.dot', { class: BADGE[k] }), t('fl.' + k)), h('b', String(s[k])));
    }));
    table.setRows(data.items.filter(r => filter === 'all' || r.state === filter));
    const th = data.thresholds;
    clear(note, h('span', t('fl.updated', { t: fmt.time(data.now), s: data.refresh_s })),
      data.collecting ? h('span', h('span.spinner'), ' ', t('fl.busy', { n: data.collecting })) : null, h('span', t('fl.rule', { w: th.warn, c: th.crit, n: th.cpu_window_s })),
      filter !== 'all' ? h('button.linkish', { onclick: () => { filter = 'all'; paint(); } }, t('fl.filter_clear')) : null);
    clear(empty, data.items.length > 1 ? null : h('div.card', h('div.card-body', h('div.empty', icon('layers'), h('p', t('fl.no_remote')),
      h('a.btn.primary', { href: '#/servers' }, icon('plus', 'sm'), t('fl.add'))))));
    clear(src, sourceLine(data.commands));
  }

  async function load(force = false) {
    clearTimeout(timer);
    if (!alive || !root.isConnected) return;          // left the page: no more polling, no more SSH
    const mine = ++seq;
    if (force) refreshBtn.disabled = true;
    try {
      const d = await (force ? api.post('/api/fleet/refresh') : api.get('/api/fleet'));
      if (!alive || mine !== seq) return;              // a newer request (or leaving the page) wins
      data = d; paint();
    } catch (e) {
      if (!alive || mine !== seq) return;
      toast(t('fl.load_failed'), e.detail || String(e), 'error');
    }
    refreshBtn.disabled = false;
    // poll quickly while collections run, otherwise at the refresh interval; a hidden tab does not open SSH connections
    const next = () => { if (!alive) return; if (document.hidden) timer = setTimeout(next, 5000); else load(); };
    timer = setTimeout(next, data?.collecting ? 1500 : (data?.refresh_s || 30) * 1000);
  }

  root.append(pageHead('gauge', t('nav.fleet'), t('fl.desc'), [refreshBtn, h('a.btn', { href: '#/servers' }, icon('layers', 'sm'), t('nav.servers'))]),
    strip, note, h('div.card.fleet-card-table', table.el), empty, src);
  load();   // not awaited: the router can only destroy() a page whose render() has returned
  return { refresh: () => load(), destroy: () => { alive = false; clearTimeout(timer); } };
}
