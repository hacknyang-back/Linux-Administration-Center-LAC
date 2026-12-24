// Server dashboard, the two new compositions. Same data and the same judgement as the classic view (dashboard.js); a view only
// draws what the controller hands over. Filled warning colours are used for a real warning or critical state and nothing else.
//   ember  answer first: is everything all right, how much is left, then the live curve and what to act on
//   orbit  workspace: titled columns — load and storage | this server and its resources | checks, services, history
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, fmt, sourceLine, statusBadge } from '../ui.js';
import { lineChart } from '../chart.js';
import { quick } from '../actions.js';
import { THRESHOLDS, CPU_WINDOW, usageState, gauge } from '../../hsf/dist/hn-foundation.esm.js';
import { stateText, isReadOnlyFs } from './dashboard.js';

addStrings({
  'dv.all_ok': ['Everything is normal', '모든 항목이 정상입니다'], 'dv.need': ['{n} item(s) need attention', '확인할 항목 {n}개'], 'dv.crit': ['{n} critical item(s)', '위험 항목 {n}개'],
  'dv.lac': ['LAC can run administrator actions', 'LAC 관리자 작업 가능'], 'dv.lac_no': ['LAC cannot run administrator actions until the helper is reinstalled', '헬퍼를 다시 설치할 때까지 LAC 관리자 작업 불가'],
  'dv.capacity': ['Resource use', '자원 사용'], 'dv.limits': ['Marks: caution {w}%, critical {c}%', '눈금: 주의 {w}%, 위험 {c}%'], 'dv.live_load': ['Live load', '실시간 부하'],
  'dv.checks': ['Status checks', '상태 점검'], 'dv.storage': ['Storage', '저장 공간'], 'dv.cores_load': ['Load average {v}', '평균 부하 {v}'], 'dv.cores': ['{n} cores', '코어 {n}개'],
  'dv.resources': ['Resources', '자원'], 'dv.this': ['This server', '이 서버'], 'dv.remote_server': ['Remote server', '원격 서버'], 'dv.commands': ['What LAC ran last', 'LAC 이 최근 실행한 작업'],
  'dv.cpumem': ['CPU · Memory', 'CPU · 메모리'], 'dv.more': ['More', '더 보기'], 'dv.readonly': ['read-only', '읽기 전용'], 'dv.left': ['{v} left', '{v} 남음'],
});

const STATE_CLS = { ok: 'ok', warn: 'warn', crit: 'err' };
const xLabels = () => [-5, -4, -3, -2, -1].map(n => `${n}${t('u.m')}`).concat(t('dash.now'));
const legend = pairs => h('div.legend', pairs.map(([c, l, v]) => h('span', h('i', { style: { background: `var(${c})` } }), l, v || null)));
const marks = [[THRESHOLDS.warn, '--warn'], [THRESHOLDS.crit, '--err']];
const cpuChart = (c, opt = {}) => lineChart(c, { series: [{ color: '--chart-1', label: 'CPU' }, { color: '--chart-2', label: 'MEM', fill: false }], max: 100, fmtY: v => `${Math.round(v)}%`, xLabels: xLabels(), marks, tip: true, steps: 2, ...opt });
const netChart = (c, opt = {}) => lineChart(c, { series: [{ color: '--chart-1', label: 'RX' }, { color: '--chart-2', label: 'TX', fill: false }], fmtY: v => fmt.rate(v), xLabels: xLabels(), steps: 2, tip: true, ...opt });
const go = (href, label = t('dash.all')) => h('a.go', { href, 'aria-label': label, title: label }, icon('arrowright', 'sm'));
const box = (cls, title, sub, actions, ...body) => h(`section.card.${cls}`, h('div.card-head', h('h3', title, sub ? h('small', sub) : null), h('div.actions', actions)), h('div.card-body', body));
const setCharts = (a, b, hist) => { a.set([hist.map(p => p.cpu), hist.map(p => p.mem)]); b.set([hist.map(p => p.rx), hist.map(p => p.tx)]); };
const QUICK = [['#/users?new=1', 'user', 'dash.q_user'], ['#/terminal', 'terminal', 'dash.q_term'], ['#/logs', 'logs', 'dash.q_logs'], ['#/firewall', 'shield', 'dash.q_fw'], ['#/backup', 'save', 'dash.q_backup']];

function facts(d) {
  const i = d.info;
  return [['layers', `${i.os}`], ['hash', `${i.kernel} · ${i.arch}`], ['cpu', `${i.cores} ${t('cores')} · ${i.cpu_model}`], i.virtualization ? ['server', i.virtualization] : null].filter(Boolean);
}
// services: state word + the operations that make sense now; stop and restart still go through preview and guards
function serviceRows(list) {
  return list.map(s => {
    const on = s.active === 'active', name = s.unit.replace('.service', '');
    const act = (a, ic, k) => h('button.btn.icon.sm', { title: `${t(k)} ${s.unit}`, 'aria-label': `${t(k)} ${s.unit}`, onclick: () => quick(a, { unit: s.unit }, `${t(k)}: ${s.unit}`, ic, t(k)) }, icon(ic, 'sm'));
    return h('div.sv', { class: on ? 'on' : s.active === 'failed' ? 'bad' : 'off' }, h('span.dot', { class: on ? 'ok' : s.active === 'failed' ? 'err' : '' }),
      h('a.sv-n', { href: `#/services?q=${encodeURIComponent(s.unit)}`, title: s.description }, h('b', name), h('small', `${s.active} · ${s.enabled}`)),
      h('div.sv-a', on ? [act('service.restart', 'restart', 'dash.restart'), act('service.stop', 'stop', 'dash.stop')] : act('service.start', 'play', 'dash.start')));
  });
}
function fsRows(disks) {
  return disks.map(x => {
    const ro = isReadOnlyFs(x), st = ro ? 'ro' : usageState(x.percent);
    return h('a.fsx', { href: '#/storage', 'data-state': st, title: `${x.source} · ${x.fstype}` },
      h('span.fsx-n', h('b', x.target), h('small', ro ? `${x.fstype} · ${t('dv.readonly')}` : t('dash.free_of', { free: fmt.bytes(x.avail), size: fmt.bytes(x.size) }))),
      h('b.fsx-p', `${x.percent}%`), track(x.percent, st, false));
  });
}
// a capacity bar: solid = used, hatched = free; the two notches are the caution and critical limits
function track(pct, st, withMarks = true) {
  return h('div.trk', { 'data-state': st }, h('i', { style: { width: `${Math.min(100, Math.max(0, pct))}%` } }),
    withMarks ? [h('u', { style: { left: THRESHOLDS.warn + '%' } }), h('u', { style: { left: THRESHOLDS.crit + '%' } })] : null);
}
function coreBars(el, cores) {
  if (el.children.length !== cores.length) clear(el, cores.map((_, k) => h('div.core', h('b'), h('span.core-t', h('i')), h('small', `${k}`))));
  el.classList.toggle('many', cores.length > 16);
  cores.forEach((c, k) => {
    const e = el.children[k], v = Math.round(c);
    e.title = `CPU${k} ${v}%`; e.firstChild.textContent = `${v}%`; e.querySelector('i').style.height = `${Math.max(2, v)}%`;
  });
}
function activityRows(items) {
  return items.length ? items.map(r => {
    const s = (r.steps || [])[0], cmd = s ? (s.kind === 'api' ? (s.api || s.display) : s.display) : r.action;
    return h('a.run', { href: `#/audit?id=${r.id}` }, h('span.run-t', h('b', r.title || r.action), h('time', fmt.time(r.ts))), h('code', { title: cmd }, (s && s.kind !== 'api' ? (s.privileged ? '# ' : '$ ') : '') + cmd), statusBadge(r.status));
  }) : h('div.empty', icon('terminal'), t('dash.no_activity'));
}
// the server's own checks decide the verdict; whether LAC itself may run root actions is a separate line, not a server fault
function verdict(checks) {
  const own = checks.filter(c => c.id !== 'helper'), crit = own.filter(c => c.st === 'crit').length, warn = own.filter(c => c.st === 'warn').length;
  return { st: crit ? 'crit' : warn ? 'warn' : 'ok', text: crit ? t('dv.crit', { n: crit }) : warn ? t('dv.need', { n: warn }) : t('dv.all_ok') };
}
function checkRows(checks) {
  return checks.map(c => {
    const lac = c.id === 'helper', st = lac && c.st !== 'ok' ? 'perm' : c.st;
    const text = lac ? t(c.st === 'ok' ? 'dv.lac' : 'dv.lac_no') : c.st === 'crit' ? c.bad : c.ok;
    return h('a.ck', { href: c.href, 'data-state': st }, icon(st === 'ok' ? 'check' : st === 'perm' ? 'lock' : 'alert', 'sm'), h('span', text),
      c.v === null ? null : h('b', c.st === 'ok' || lac ? c.v : `${c.v} · ${stateText(c.st)}`));
  });
}
const remoteBadge = ctx => ctx.target ? h('span.badge.accent', icon('globe', 'sm'), `ssh ${ctx.target.user}@${ctx.target.host}`) : null;
const mascot = size => h('img.mascot', { src: '/static/img/prompt-176.png', width: size, height: size, alt: 'Prompt', title: 'Prompt', draggable: 'false' });

// ================================================================ ember
export function emberView(root, ctx) {
  const name = h('h1'), tags = h('div.eb-tags'), meta = h('p.eb-meta'), upEl = h('b');
  const lane = (key, label) => {
    const num = h('b.lane-n'), st = h('span.lane-s'), tr = h('div'), sub = h('small');
    return { el: h('div.lane', h('div.lane-h', h('span', label), st), num, tr, sub), set(pct, state, note, foot) {
      num.replaceChildren(String(Math.round(pct)), h('small', '%'));
      clear(st, h('span.dot', { class: STATE_CLS[state] || '' }), stateText(state)); st.title = note || '';
      st.dataset.state = state; clear(tr, track(pct, state)); sub.textContent = foot;
    } };
  };
  const cpu = lane('cpu', t('dash.cpu')), mem = lane('mem', t('dash.memory')), disk = lane('disk', t('dash.disk_root'));
  const say = h('h2'), list = h('div.cks'), attn = h('section.card.attn', h('div.card-head', h('h3', t('dash.summary')), h('div.actions', go('#/logs', t('dash.q_logs')))), h('div.card-body', say, list));
  const c1 = h('canvas'), c2 = h('canvas'), nowCpu = h('b'), nowMem = h('b'), rx = h('b.big'), tx = h('b.big'), cores = h('div.cores-x'), load = h('small');
  const svc = h('div.svs'), fs = h('div.fsl'), runs = h('div.runs'), src = h('div');
  root.append(h('div.eb',
    h('header.eb-hero', mascot(64), h('div', tags, name, meta), h('nav.eb-quick', { 'aria-label': t('dash.quick') }, QUICK.map(([href, ic, k], i) => h('a.btn', { href, class: i ? '' : 'primary' }, icon(i ? ic : 'plus', 'sm'), t(k))))),
    h('div.bento',
      box('cap', t('dv.capacity'), t('dv.limits', { w: THRESHOLDS.warn, c: THRESHOLDS.crit }), null, h('div.lanes', cpu.el, mem.el, disk.el)),
      attn,
      box('mon', t('dv.live_load'), `${t('dash.last5')} · ${t('dash.every2')}`, legend([['--chart-1', t('dash.cpu'), nowCpu], ['--chart-2', t('dash.memory'), nowMem]]), h('div.chart-box', c1)),
      box('srv', t('dash.services'), null, go('#/services'), svc),
      box('netx', t('dash.net'), t('dash.last5'), go('#/network', t('nav.network')), h('div.net-n', h('span', h('small', h('i', { style: { background: 'var(--chart-1)' } }), t('dash.receive')), rx), h('span', h('small', h('i', { style: { background: 'var(--chart-2)' } }), t('dash.send')), tx)), h('div.chart-box', c2)),
      box('fsx-c', t('dash.disks'), null, go('#/storage', t('nav.storage')), fs),
      box('core-c', t('dash.cores'), null, go('#/processes', t('nav.processes')), cores, load),
      box('log', t('dv.commands'), null, go('#/audit'), runs)), src));
  const a = cpuChart(c1), b = netChart(c2, { steps: 1 });
  return {
    full(d, hist, liveEl) {
      setCharts(a, b, hist);
      name.textContent = d.info.hostname;
      clear(tags, liveEl, remoteBadge(ctx), h('span', t('dash.uptime'), ' ', upEl)); upEl.textContent = fmt.dur(d.uptime);
      clear(meta, facts(d).map(([ic, x]) => h('span', icon(ic, 'sm'), x)));
      clear(svc, serviceRows(d.services)); clear(fs, fsRows(d.disks)); clear(src, sourceLine(d._source));
    },
    push(x) { a.push([x.cpu, x.mem]); b.push([x.rx, x.tx]); },
    uptime(s) { upEl.textContent = fmt.dur(s); },
    tick({ p, d, cpuAvg, root: r, st, checks }) {
      const m = d.memory, v = verdict(checks);
      cpu.set(p.cpu, st.cpu, t('dash.th_cpu', { n: CPU_WINDOW * 2 }), t('dash.avg', { n: CPU_WINDOW * 2, v: Math.round(cpuAvg) }));
      mem.set(p.mem, st.mem, '', `${fmt.bytes(m.used)} / ${fmt.bytes(m.total)} · ${t('dash.swap')} ${Math.round(p.swap)}%`);
      if (r) disk.set(r.percent, st.disk, '', t('dash.free_of', { free: fmt.bytes(r.avail), size: fmt.bytes(r.size) }));
      attn.dataset.state = v.st; say.textContent = v.text; clear(list, checkRows(checks));
      nowCpu.textContent = `${Math.round(p.cpu)}%`; nowMem.textContent = `${Math.round(p.mem)}%`;
      rx.textContent = fmt.rate(p.rx); tx.textContent = fmt.rate(p.tx);
      coreBars(cores, p.cores || []); load.textContent = t('dv.cores_load', { v: d.load.map(x => x.toFixed(2)).join(' · ') });
    },
    activity(items) { clear(runs, activityRows(items)); },
    redraw() { a.redraw(); b.redraw(); },
    destroy() { a.destroy(); b.destroy(); },
  };
}

// ================================================================ orbit
export function orbitView(root, ctx) {
  const name = h('h1.fold-n'), tags = h('div.fold-t'), meta = h('dl.fold-m'), upEl = h('b'), mood = h('span');
  const ring = (label, href) => {
    const g = gauge({ label: t('dash.usage_of', { n: label }) }), st = h('span.rg-s'), sub = h('small');
    return { el: h('a.rg', { href }, g, h('b', label), st, sub), set(pct, state, foot, note = '') {
      g.set(pct, state, { text: String(Math.round(pct)), valuetext: `${Math.round(pct)}% — ${stateText(state)}` });
      clear(st, h('span.dot', { class: STATE_CLS[state] || '' }), stateText(state)); st.dataset.state = state; st.title = note; sub.textContent = foot;
    } };
  };
  const cpu = ring(t('dash.cpu'), '#/processes'), mem = ring(t('dash.memory'), '#/processes'), disk = ring(t('dash.disk_root'), '#/storage');
  const c1 = h('canvas'), c2 = h('canvas'), rx = h('b'), tx = h('b'), nowCpu = h('b'), nowMem = h('b'), cores = h('div.cores-x'), load = h('small.muted');
  const checks = h('div.cks'), svc = h('div.svs'), fs = h('div.fsl'), runs = h('div.runs'), src = h('div');
  const sec = (title, side, ...body) => h('section.ob-sec', h('div.ob-h', h('h2', title), side), body);
  const more = (href, label) => h('a.more', { href }, label || t('dash.all'));
  root.append(h('div.ob',
    h('div.ob-c',
      sec(t('dv.live_load'), h('small', `${t('dash.last5')} · ${t('dash.every2')}`), h('div.card.ob-load', legend([['--chart-1', t('dash.cpu'), nowCpu], ['--chart-2', t('dash.memory'), nowMem]]), h('div.chart-box', c1))),
      sec(t('dv.storage'), more('#/storage', t('nav.storage')), fs),
      sec(t('dv.commands'), more('#/audit'), runs)),
    h('div.ob-c',
      h('a.fold', { href: ctx.target ? '#/servers' : '#/sysconf' }, h('div.fold-h', h('span', t(ctx.target ? 'dv.remote_server' : 'dv.this')), tags), h('div.fold-b', mascot(56), h('div', name, mood)), meta),
      sec(t('dv.resources'), h('small', t('dv.limits', { w: THRESHOLDS.warn, c: THRESHOLDS.crit })), h('div.card.ob-rings', cpu.el, mem.el, disk.el)),
      sec(t('dash.net'), more('#/network', t('nav.network')), h('div.card.ob-net', h('div.net-n', h('span', rx, h('small', t('dash.receive'))), h('span', tx, h('small', t('dash.send')))), h('div.chart-box', c2))),
      sec(t('dash.cores'), load, h('div.card.ob-cores', cores))),
    h('div.ob-c',
      sec(t('dv.checks'), null, checks),
      sec(t('dash.services'), more('#/services'), h('div.card.ob-svc', svc)),
      sec(t('dash.quick'), null, h('nav.ob-quick', QUICK.map(([href, ic, k]) => h('a', { href }, icon(ic, 'sm'), t(k))))))), src);
  const a = cpuChart(c1), b = netChart(c2, { spark: true, points: 150 });
  return {
    full(d, hist, liveEl) {
      setCharts(a, b, hist);
      name.textContent = d.info.hostname;
      clear(tags, remoteBadge(ctx), liveEl); upEl.textContent = fmt.dur(d.uptime);
      clear(meta, [['OS', d.info.os], [t('kernel'), `${d.info.kernel} · ${d.info.arch}`], ['CPU', `${d.info.cores} ${t('cores')} · ${d.info.cpu_model}`], [t('dash.uptime'), upEl]].map(([k, v]) => h('div', h('dt', k), h('dd', v))));
      clear(svc, serviceRows(d.services)); clear(fs, fsRows(d.disks)); clear(src, sourceLine(d._source));
    },
    push(x) { a.push([x.cpu, x.mem]); b.push([x.rx, x.tx]); },
    uptime(s) { upEl.textContent = fmt.dur(s); },
    tick({ p, d, cpuAvg, root: r, st, checks: cs }) {
      const m = d.memory, v = verdict(cs);
      mood.textContent = v.text; mood.dataset.state = v.st;
      cpu.set(p.cpu, st.cpu, t('dash.avg', { n: CPU_WINDOW * 2, v: Math.round(cpuAvg) }), t('dash.th_cpu', { n: CPU_WINDOW * 2 }));
      mem.set(p.mem, st.mem, `${fmt.bytes(m.used)} / ${fmt.bytes(m.total)}`, `${t('dash.swap')} ${Math.round(p.swap)}%`);
      if (r) disk.set(r.percent, st.disk, t('dv.left', { v: fmt.bytes(r.avail) }));
      nowCpu.textContent = `${Math.round(p.cpu)}%`; nowMem.textContent = `${Math.round(p.mem)}%`;
      rx.textContent = fmt.rate(p.rx); tx.textContent = fmt.rate(p.tx);
      coreBars(cores, p.cores || []); load.textContent = t('dv.cores_load', { v: d.load.map(x => x.toFixed(2)).join(' · ') });
      clear(checks, checkRows(cs));
    },
    activity(items) { clear(runs, activityRows(items)); },
    redraw() { a.redraw(); b.redraw(); },
    destroy() { a.destroy(); b.destroy(); },
  };
}
