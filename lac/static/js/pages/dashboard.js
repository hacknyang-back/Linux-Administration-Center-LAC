import { api } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, fmt, bar, card, sourceLine, statusBadge } from '../ui.js';
import { lineChart } from '../chart.js';
import { quick } from '../actions.js';
import { THRESHOLDS, CPU_WINDOW, usageState, sustained, gauge } from '../../hsf/dist/hn-foundation.esm.js';
import { getDesign } from '../theme.js';
import { every } from '../visible.js';
import { emberView, orbitView } from './dashboard-views.js';

addStrings({
  'dash.desc': ['Live state of this machine, sampled every 2 seconds from /proc and standard tools.', '/proc 와 표준 도구에서 2초마다 수집한 이 컴퓨터의 실시간 상태입니다.'],
  'dash.cpu': ['CPU', 'CPU'], 'dash.live': ['Live', '실시간'], 'dash.stale': ['Not updated since {t}', '{t} 이후 갱신 안 됨'], 'dash.memory': ['Memory', '메모리'], 'dash.swap': ['Swap', '스왑'], 'dash.disk_root': ['Disk /', '디스크 /'],
  'dash.net': ['Network', '네트워크'], 'dash.uptime': ['Uptime', '가동 시간'], 'dash.load': ['Load average', '평균 부하'],
  'dash.cpu_history': ['CPU & memory', 'CPU와 메모리'], 'dash.net_history': ['Network throughput', '네트워크 처리량'], 'dash.last5': ['last 5 min', '최근 5분'],
  'dash.cores': ['Per core', '코어별'], 'dash.system': ['System', '시스템'], 'dash.disks': ['Filesystems', '파일시스템'], 'dash.services': ['Key services', '주요 서비스'],
  'dash.summary': ['Health', '상태 점검'], 'dash.receive': ['Receive', '수신'], 'dash.send': ['Send', '송신'], 'dash.recent': ['Recent activity', '최근 작업'],
  'dash.quick': ['Quick actions', '빠른 작업'], 'dash.q_user': ['New user', '사용자 추가'], 'dash.q_term': ['Terminal', '터미널'], 'dash.q_svc': ['Services', '서비스'],
  'dash.q_fw': ['Firewall', '방화벽'], 'dash.q_logs': ['Logs', '로그'], 'dash.q_backup': ['Backup', '백업'], 'dash.free': ['{v} free', '{v} 남음'],
  'dash.start': ['Start', '시작'], 'dash.stop': ['Stop', '중지'], 'dash.restart': ['Restart', '재시작'], 'dash.no_activity': ['No actions yet', '아직 실행한 작업이 없습니다'],
  'dash.all': ['View all', '전체 보기'], 'dash.check_cpu': ['CPU below 90 %', 'CPU 90% 미만'], 'dash.check_mem': ['Memory below 90 %', '메모리 90% 미만'],
  'dash.check_disk': ['All filesystems below 90 %', '모든 파일시스템 90% 미만'], 'dash.check_svc': ['No failed key services', '실패한 주요 서비스 없음'],
  'dash.check_helper': ['Privileged helper ready', '권한 헬퍼 준비됨'],
  'dash.s_ok': ['Normal', '정상'], 'dash.s_warn': ['Caution', '주의'], 'dash.s_crit': ['Critical', '위험'], 'dash.s_unknown': ['No data', '데이터 없음'],
  'dash.th': ['Caution ≥ {w}% · Critical ≥ {c}% of used share', '주의 {w}% 이상 · 위험 {c}% 이상 (사용 비율)'],
  'dash.th_cpu': ['Judged on the {n}-second average, not a single spike', '순간 값이 아니라 최근 {n}초 평균으로 판단'],
  'dash.avg': ['{n} s avg {v}%', '{n}초 평균 {v}%'], 'dash.usage_of': ['{n} usage', '{n} 사용률'], 'dash.now': ['now', '현재'], 'dash.every2': ['every 2 s', '2초 간격'],
  'dash.free_of': ['{free} free of {size}', '전체 {size} 중 {free} 남음'],
  hostname: ['Hostname', '호스트 이름'], os: ['OS', '운영체제'], kernel: ['Kernel', '커널'], cpu_model: ['CPU model', 'CPU 모델'], cores: ['Cores', '코어'],
  virtualization: ['Virtualization', '가상화'], used_of: ['{used} of {total}', '{total} 중 {used}'], mount: ['Mount', '마운트'],
  'sum.ok': ['All checks normal', '모든 항목 정상'], 'sum.cpu_high': ['CPU usage is high', 'CPU 사용률이 높습니다'], 'sum.mem_high': ['Memory usage is high', '메모리 사용률이 높습니다'],
  'sum.disk_high': ['{m} is {p}% full', '{m} 사용률 {p}%'], 'sum.svc_failed': ['{u} has failed', '{u} 실패 상태'], 'sum.helper': ['Privileged helper not ready', '권한 헬퍼 미준비'],
});

const RO = ['iso9660', 'squashfs', 'udf'];
const STATE_KEY = { ok: 'dash.s_ok', warn: 'dash.s_warn', crit: 'dash.s_crit', unknown: 'dash.s_unknown' };
export const stateText = st => t(STATE_KEY[st] || STATE_KEY.unknown);

// ---------------------------------------------------------------- one reading of the data for every design
// The controller below owns requests, timers and judgement; a view only draws. So the designs cannot disagree about a state.
const worst = (...sts) => sts.includes('crit') ? 'crit' : sts.includes('warn') ? 'warn' : 'ok';
function judge(d, p, cpuHist, ctx) {
  const cpuAvg = sustained(cpuHist), root = d.disks.find(x => x.target === '/') || d.disks[0] || null;
  const failed = d.services.filter(s => s.active === 'failed');
  const rw = d.disks.filter(x => !RO.includes(x.fstype)), maxFs = rw.length ? Math.max(...rw.map(x => x.percent)) : null;
  const full90 = rw.filter(x => usageState(x.percent) === 'crit'), hs = ctx.meta.helper;
  const st = { cpu: usageState(cpuAvg), mem: usageState(p.mem), disk: root ? usageState(root.percent) : 'unknown', fs: maxFs === null ? 'ok' : worst(...rw.map(x => usageState(x.percent))), svc: failed.length ? 'crit' : 'ok' };
  // same rule as the rings: a row fails only at "critical" (>= 90 %, so "below 90 %" is literally true); caution (>= 75 %) keeps the check but is marked
  const checks = [
    { id: 'cpu', st: st.cpu, ok: t('dash.check_cpu'), bad: t('sum.cpu_high'), v: `${Math.round(p.cpu)}%`, href: '#/processes' },
    { id: 'mem', st: st.mem, ok: t('dash.check_mem'), bad: t('sum.mem_high'), v: `${Math.round(p.mem)}%`, href: '#/processes' },
    { id: 'fs', st: st.fs, ok: t('dash.check_disk'), bad: full90.map(x => t('sum.disk_high', { m: x.target, p: x.percent })).join(', '), v: maxFs === null ? null : `max ${maxFs}%`, href: '#/storage' },
    { id: 'svc', st: st.svc, ok: t('dash.check_svc'), bad: failed.map(s => t('sum.svc_failed', { u: s.unit })).join(', '), v: `${failed.length}`, href: '#/services' }];
  if (!ctx.target) checks.push({ id: 'helper', st: hs.usable && hs.current ? 'ok' : 'crit', ok: t('dash.check_helper'), bad: t('sum.helper'), v: null, href: '#/settings' });
  return { p, d, cpuAvg, root, st, checks };
}
export const isReadOnlyFs = x => RO.includes(x.fstype);

function classicView(root, ctx) {
  const heroTitle = h('h1'), heroMeta = h('div.h-meta'), heroTop = h('div.h-top');
  const q = (href, ic, key) => h('a', { href }, icon(ic), t(key));
  root.append(h('section.dash-hero',
    h('img.hero-mascot', { src: '/static/img/prompt-176.png', width: 72, height: 72, alt: 'Prompt', title: 'Prompt', draggable: 'false' }),
    h('div', heroTop, heroTitle, heroMeta),
    h('div.quick', { 'aria-label': t('dash.quick') }, q('#/users?new=1', 'user', 'dash.q_user'), q('#/terminal', 'terminal', 'dash.q_term'), q('#/services', 'server', 'dash.q_svc'),
      q('#/firewall', 'shield', 'dash.q_fw'), q('#/logs', 'logs', 'dash.q_logs'), q('#/backup', 'save', 'dash.q_backup'))));

  // Usage tiles (CPU / memory / disk): label, state word (colour is never the only signal), detail line, ring with the real % in the middle.
  // Network has no known link capacity, so it shows throughput + sparkline and no percentage.
  const tile = (ic, label, kind) => {
    const v = h('div.value'), f = h('div.foot'), c = h('canvas'), st = h('div.gt-state'), g = kind === 'usage' ? gauge({ label: t('dash.usage_of', { n: label }) }) : null;
    const el = h('div.card.gauge-tile', { class: kind === 'usage' ? 'usage' : '' }, kind === 'usage' ? [h('div.gt-main', h('div.label', icon(ic), label), st), g, f] : [h('div.gt-main', h('div.label', icon(ic), label), v, f), c]);
    return { el, v, f, c, g, st };
  };
  const cpu = tile('cpu', t('dash.cpu'), 'usage'), mem = tile('memory', t('dash.memory'), 'usage'), disk = tile('disk', t('dash.disk_root'), 'usage'), net = tile('network', t('dash.net'), 'net');
  const setUsage = (tl, pct, state, foot, extra = '') => {
    tl.g.set(pct, state, { text: String(Math.round(pct)), valuetext: `${Math.round(pct)}% — ${stateText(state)}` });
    tl.el.dataset.state = state;
    clear(tl.st, h('span.dot', { class: state === 'ok' ? 'ok' : state === 'warn' ? 'warn' : state === 'crit' ? 'err' : '' }), h('b', stateText(state)), extra ? h('span.gt-note', extra) : null);
    tl.st.title = t('dash.th', { w: THRESHOLDS.warn, c: THRESHOLDS.crit }) + (tl === cpu ? ' — ' + t('dash.th_cpu', { n: CPU_WINDOW * 2 }) : '');
    tl.f.textContent = foot;
  };
  root.append(h('div.grid.c4', { style: { marginBottom: '16px' } }, cpu.el, mem.el, disk.el, net.el));
  const netSpark = lineChart(net.c, { series: [{ color: '--chart-1', fill: false }, { color: '--chart-2', fill: false }], spark: true, points: 60 });

  const c1 = h('canvas'), c2 = h('canvas');
  const legend = pairs => h('div.legend', pairs.map(([c, l]) => h('span', h('i', { style: { background: `var(${c})` } }), l)));
  const diskBox = h('div'), heatBox = h('div.heat'), svcBox = h('div'), sumBox = h('div'), actBox = h('div'), src = h('div');
  root.append(h('div.dash-grid',
    h('div.stack',
      card(t('dash.cpu_history'), [legend([['--chart-1', 'CPU %'], ['--chart-2', t('dash.memory') + ' %']]), h('div.chart-box', { style: { height: '196px' } }, c1)],
        { iconName: 'activity', actions: h('span.muted.tiny', t('dash.last5') + ' · ' + t('dash.every2')) }),
      card(t('dash.net_history'), [legend([['--chart-1', t('dash.receive')], ['--chart-2', t('dash.send')]]), h('div.chart-box', { style: { height: '168px' } }, c2)],
        { iconName: 'network', actions: h('span.muted.tiny', t('dash.last5') + ' · ' + t('dash.every2')) }),
      h('div.grid.c2', card(t('dash.disks'), diskBox, { iconName: 'disk', flush: true, actions: h('a.small', { href: '#/storage' }, t('nav.storage'), ' →') }),
        card(t('dash.cores'), heatBox, { iconName: 'cpu' }))),
    h('div.stack',
      card(t('dash.summary'), sumBox, { iconName: 'shieldcheck', flush: true }),
      card(t('dash.services'), svcBox, { iconName: 'server', flush: true, actions: h('a.small', { href: '#/services' }, t('dash.all'), ' →') }),
      card(t('dash.recent'), actBox, { iconName: 'history', flush: true, actions: h('a.small', { href: '#/audit' }, t('dash.all'), ' →') }))), src);

  const xLabels = [-5, -4, -3, -2, -1].map(n => `${n}${t('u.m')}`).concat(t('dash.now'));   // 150 points x 2 s = 5 minutes, right edge = newest sample
  const cpuChart = lineChart(c1, { series: [{ color: '--chart-1', label: 'CPU', fill: false }, { color: '--chart-2', label: 'MEM', fill: false }], max: 100, fmtY: v => `${Math.round(v)}%`, xLabels });
  const netChart = lineChart(c2, { series: [{ color: '--chart-1', label: 'RX', fill: false }, { color: '--chart-2', label: 'TX', fill: false }], fmtY: v => fmt.rate(v), xLabels });

  let uptimeEl = null;
  return {
    activity(items) {
      clear(actBox, items.length ? items.map(r => {
        const s = (r.steps || [])[0];
        return h('a.svc-row', { href: `#/audit?id=${r.id}`, style: { color: 'inherit', textDecoration: 'none' } },
          h('div.s-main', h('b', r.title || r.action), h('span.mono', s ? (s.kind === 'api' ? (s.api || s.display) : s.display) : r.action)), statusBadge(r.status));
      }) : h('div.empty', icon('history'), t('dash.no_activity')));
    },
    full(d, hist, liveEl) {
      cpuChart.set([hist.map(p => p.cpu), hist.map(p => p.mem)]);
      netChart.set([hist.map(p => p.rx), hist.map(p => p.tx)]);
      netSpark.set([hist.map(p => p.rx), hist.map(p => p.tx)]);
      const i = d.info;
      clear(heroTop, liveEl, ctx.target ? h('span.badge.accent', icon('globe', 'sm'), `ssh ${ctx.target.user}@${ctx.target.host}`) : null, h('span', i.os));
      heroTitle.textContent = i.hostname;
      clear(heroMeta, h('span', icon('cpu'), `${i.cores} ${t('cores')} · ${i.cpu_model}`), h('span', icon('layers'), `${i.kernel} · ${i.arch}`),
        h('span', icon('clock'), t('dash.uptime'), ' ', uptimeEl = h('b', fmt.dur(d.uptime))), i.virtualization ? h('span', icon('server'), i.virtualization) : null);
      clear(diskBox, d.disks.map(x => h('div.fs-row', h('div.fs-top', h('b', { title: x.target }, x.target), h('span', `${x.percent}% · ${t('used_of', { used: fmt.bytes(x.used), total: fmt.bytes(x.size) })}`)),
        bar(x.percent, RO.includes(x.fstype) ? 'neutral' : ''), h('div.sub.tiny.muted', { style: { marginTop: '5px' } }, `${x.source} · ${x.fstype}`))));
      clear(svcBox, d.services.map(s => {
        const on = s.active === 'active';
        const act = (a, ic, k) => h('button.btn.sm', { title: `${t(k)} ${s.unit}`, 'aria-label': `${t(k)} ${s.unit}`, onclick: () => quick(a, { unit: s.unit }, `${t(k)}: ${s.unit}`, ic, t(k)) }, t(k));
        return h('div.svc-row', h('span.dot', { class: on ? 'ok' : s.active === 'failed' ? 'err' : '' }),
          h('div.s-main', h('b.mono', s.unit.replace('.service', '')), h('span', `${s.active} · ${s.enabled} · ${s.description}`)),
          h('div.s-act', on ? [act('service.restart', 'restart', 'dash.restart'), act('service.stop', 'stop', 'dash.stop')] : act('service.start', 'play', 'dash.start')));
      }));
      clear(src, sourceLine(d._source));
    },
    push(x) { cpuChart.push([x.cpu, x.mem]); netChart.push([x.rx, x.tx]); netSpark.push([x.rx, x.tx]); },
    uptime(s) { if (uptimeEl) uptimeEl.textContent = fmt.dur(s); },
    tick({ p, d, cpuAvg, root: r, st, checks }) {
      const m = d.memory;
      setUsage(cpu, p.cpu, st.cpu, `${t('dash.load')} ${d.load.map(x => x.toFixed(2)).join(' · ')}`, t('dash.avg', { n: CPU_WINDOW * 2, v: Math.round(cpuAvg) }));
      setUsage(mem, p.mem, st.mem, `${fmt.bytes(m.used)} / ${fmt.bytes(m.total)} · ${t('dash.swap')} ${fmt.pct(p.swap)}`);
      if (r) setUsage(disk, r.percent, st.disk, t('dash.free_of', { free: fmt.bytes(r.avail), size: fmt.bytes(r.size) }));
      net.v.replaceChildren(h('span', '↓ ', fmt.rate(p.rx))); net.f.textContent = `↑ ${fmt.rate(p.tx)}`;
      clear(heatBox, (p.cores || []).map((c, k) => { const el = h('div', { title: `CPU${k} ${Math.round(c)}%` }, h('span', `CPU${k}`), h('b', `${Math.round(c)}%`)); el.style.setProperty('--p', Math.round(c * .85)); return el; }));
      const chip = (st, v) => h('span.mono-chip', { class: st === 'ok' ? '' : st === 'warn' ? 'warn' : 'err' }, st === 'ok' ? v : `${v} · ${stateText(st)}`);
      clear(sumBox, checks.map(c => h('div.health-item', icon(c.st === 'ok' ? 'check' : 'alert', c.st === 'ok' ? 'ok' : c.st === 'warn' ? 'warn' : 'err'), h('span', c.st === 'crit' ? c.bad : c.ok), c.v === null ? null : chip(c.st, c.v))));
    },
    redraw() { cpuChart.redraw(); netChart.redraw(); netSpark.redraw(); },
    destroy() { [cpuChart, netChart, netSpark].forEach(c => c.destroy()); },
  };
}

// Arena is drawn on Ember's composition and One screen on Classic's: between those two nothing is built again, the charts only take the new colours
const VIEWS = { classic: classicView, dense: classicView, ember: emberView, arena: emberView, orbit: orbitView };
export async function render(root, ctx) {
  const cpuHist = [];   // recent CPU samples (2 s apart) for the sustained-average state
  let d = null, hist = [], items = null, view = null, drawn = null, last = 0, liveEl = null, live = true, gone = false;
  const now = () => hist[hist.length - 1];
  function build() {
    view?.destroy();
    view = (drawn = VIEWS[getDesign()])(clear(root), ctx);
    if (!d) return;
    liveEl = h('span');
    view.full(d, hist, liveEl);
    setLive(live);
    if (now()) view.tick(judge(d, now(), cpuHist, ctx));
    if (items) view.activity(items);
  }
  async function recent() {
    // the history of the server this dashboard shows, not of every server
    try { items = (await api.get('/api/audit', { limit: 5, target: ctx.target ? String(ctx.target.id) : 'local' })).items; } catch { items = []; /* audit optional here */ }
    if (!gone) view.activity(items);
  }
  async function full() {
    const x = await api.get('/api/dashboard');
    if (gone) return;
    d = x; hist = (d.history || []).slice(-150); last = now()?.t || 0;
    cpuHist.splice(0, cpuHist.length, ...hist.map(p => p.cpu).slice(-CPU_WINDOW));
    live = true;
    if (view) {
      liveEl = h('span');
      view.full(d, hist, liveEl); setLive(true);
      if (now()) view.tick(judge(d, now(), cpuHist, ctx));
    } else build();
    recent();
  }
  // 'Live' only while new samples arrive: a failed poll (server unreachable) or a sample older than 10 s turns the badge
  // into 'not updated since …' — old values are never shown as the current state
  function setLive(ok) {
    live = ok;
    if (!liveEl) return;
    liveEl.className = `badge live-badge ${ok ? 'ok' : 'warn'}`;
    clear(liveEl, h('span.dot', { class: ok ? 'ok' : 'warn' }), ok ? t('dash.live') : t('dash.stale', { t: last ? new Date(last * 1000).toLocaleTimeString() : '—' }));
  }
  async function poll() {
    try {
      const m = await api.get('/api/metrics');
      if (gone) return;
      setLive(!!m.latest && (m.now ?? Date.now() / 1000) - m.latest.t < 10);   // both times from the manager's clock
      if (m.latest && m.latest.t !== last) {
        last = m.latest.t;
        d.memory = m.memory; d.load = m.load; d.uptime = m.uptime;
        hist.push(m.latest); if (hist.length > 150) hist.shift();
        cpuHist.push(m.latest.cpu); if (cpuHist.length > CPU_WINDOW) cpuHist.shift();
        view.push(m.latest);
        view.tick(judge(d, m.latest, cpuHist, ctx));
        view.uptime(m.uptime);
      }
    } catch { setLive(false); /* keep polling */ }
  }
  await full();
  // only while the tab is shown; back in view it reads the whole history again, so the graphs have no hole for the hidden time
  const refull = () => full().catch(() => setLive(false));
  const stopPoll = every(2000, poll, { onShow: refull });
  const stopFull = every(30000, refull, { onShow: false });
  const redraw = () => view.redraw();
  window.addEventListener('lac:theme', redraw);
  return { refresh: full, redesign() { if (drawn !== VIEWS[getDesign()]) build(); }, destroy() { gone = true; stopPoll(); stopFull(); window.removeEventListener('lac:theme', redraw); view.destroy(); } };
}
