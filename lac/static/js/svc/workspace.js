// The common console of one infrastructure service: summary (package → unit → ports, config files, operations), tabs from
// the service module, data source and a link to the audit history.
//
// Module contract (svc/<id>.js): `meta = { id, title: [en, ko], audit }`, `load(api)`, `tabs = [{ id, label: [en, ko], icon,
// render(el, data, ws) }]`. Every read and change is pinned to the server that was selected when the console opened, and a
// late answer of an earlier load is dropped (request sequence), so data of another server or an older state is never shown.
import { api, getTarget } from '../api.js';
import { t, addStrings, getLang } from '../i18n.js';
import { h, clear, icon, pageHead, card, loading, sourceLine, tabs, drawer, fmt } from '../ui.js';
import { runAction } from '../actions.js';
import { openEditorModal } from '../editor.js';
import { svcState, svcBadge, svcChain, svcConfigs, svcButtons } from './summary.js';
import { GROUPS, CONSOLES, serviceName } from './catalog.js';
import { prov } from './prov.js';

addStrings({
  'svc.logfiles': ['Log files', '로그 파일'], 'svc.log_unreadable': ['This log file cannot be read with this account.', '이 계정으로는 이 로그 파일을 읽을 수 없습니다.'],
  'svc.log_empty': ['The file is empty.', '파일이 비어 있습니다.'], 'svc.logfiles_unknown': ['The log folder could not be listed with this account: its files are unknown, not absent.', '이 계정으로 로그 폴더를 볼 수 없습니다: 파일이 없는 것이 아니라 알 수 없습니다.'],
  'svc.not_installed_p': ['{name} is not installed on this server, so there is nothing to show yet. After installing it, the configuration and operation views open here.',
    '이 서버에는 {name} 이(가) 설치되어 있지 않아 아직 보여 줄 내용이 없습니다. 설치하면 설정·운영 화면이 여기에 열립니다.'],
  'svc.down_p': ['The service is not running (stopped or failed). Configuration below is read from its files; runtime state and real answers cannot be checked.',
    '서비스가 실행 중이 아닙니다 (중지 또는 실패). 아래 설정 내용은 파일에서 읽은 것이며, 실행 상태와 실제 응답은 확인할 수 없습니다.'],
  'svc.no_runtime': ['Cannot check: the service is not running.', '서비스가 실행 중이 아니라 확인할 수 없습니다.'],
  'svc.read_failed': ['This could not be read', '읽지 못했습니다'],
  'svc.client_only': ['{name} (server) is not installed here. What this server does as a client is still shown below.',
    '이 서버에는 {name} 서버가 설치되어 있지 않습니다. 클라이언트로서의 정보는 아래에 표시합니다.'],
  'svc.perm': ['Permission needed', '권한이 필요합니다'], 'svc.perm_partial': ['Only part of the log is readable with this account.', '이 계정으로는 로그의 일부만 읽을 수 있습니다.'],
  'svc.no_logs': ['No log lines in this period.', '이 기간의 로그가 없습니다.'],
  'svc.logs_cut': ['Only the newest {n} lines of the period are shown.', '이 기간에서 최신 {n}줄만 표시합니다.'],
  'svc.unreachable': ['This server could not be read. Nothing is shown rather than old data.', '이 서버를 읽지 못했습니다. 이전 데이터를 보여 주지 않고 비워 둡니다.'],
  'svc.history': ['Change history of this console', '이 콘솔의 작업 기록'], 'svc.overview': ['All services', '전체 서비스'],
});

export const L = pair => pair[getLang() === 'ko' ? 1 : 0];

export function workspace(root, { mod, ctx }) {
  const id = mod.meta.id, target = getTarget();
  const get = (url, params) => api.get(url, params, target);
  let seq = 0, gone = false, state = null, unread = [], data = null, open = null;
  let tab = mod.tabs.some(x => x.id === ctx.sub[1]) ? ctx.sub[1] : mod.tabs[0].id;
  const params = { ...ctx.params };
  const summary = h('div'), bar = h('div'), body = h('div'), foot = h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } });
  const peers = GROUPS.find(([, ids]) => ids.includes(id))[1].filter(x => x !== id && CONSOLES.includes(x));
  root.append(h('div.svc-page', pageHead('database', L(mod.meta.title), mod.meta.desc ? L(mod.meta.desc) : '', [
    ...peers.map(x => h('a.btn', { href: `#/svc/${x}` }, serviceName(x))),
    h('a.btn', { href: `#/infra?svc=${id}` }, icon('database', 'sm'), t('svc.overview')),
    h('button.btn', { onclick: () => load() }, icon('refresh', 'sm'), t('refresh'))]),
  h('div.stack', { style: { gap: '12px' } }, summary, bar, body, foot)));

  const setUrl = () => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString();
    window.history.replaceState(null, '', `#/svc/${id}/${tab}${q ? `?${q}` : ''}`);
  };
  const run = opts => runAction({ ...opts, target }).then(() => { if (!gone) return load(); });

  function blocked(err) {
    if (!err) return null;
    return h('div.guard.warn', icon('lock'), h('div', h('b', t(err.status === 'permission_required' ? 'svc.perm' : 'svc.read_failed')), h('div.small', err.message || err.status)));
  }

  const ws = {
    get, target, params,
    get state() { return state; },
    running: () => state === 'running',
    notRunning: () => h('div.muted.small', t('svc.no_runtime')),
    blocked,
    go(next, p = {}) {
      tab = next;
      for (const k of Object.keys(params)) delete params[k];
      Object.assign(params, p);
      setUrl(); paintBar();
    },
    setParams(p) { Object.assign(params, p); setUrl(); },
    refresh: () => load(),
    openFile: (path, edit = false) => openEditorModal(path, { target, edit }),
    action: run,
    detail(title, content) { open = drawer({ title, iconName: 'info', body: content }); return open; },
    // journal lines of one unit (the existing /api/logs); a partly readable journal is said to be partial
    async logs(el, { unit, match = '', since = '-1h' }) {
      const box = h('div', loading()), my = seq;
      el.append(box);
      const lines = 200;
      const r = await get('/api/logs', { unit, since, q: match, lines });
      if (gone || my !== seq) return;
      const denied = /insufficient permissions|not seeing messages/i.test(r.stderr || '');
      clear(box, denied ? blocked({ status: 'permission_required', message: r.entries.length ? t('svc.perm_partial') : r.stderr }) : null,
        r.entries.length ? h('pre.code.plain.small', r.entries.map(e => `${fmt.time(e.ts)}  ${e.message}`).join('\n')) : denied ? null : h('div.muted.small', t('svc.no_logs')),
        r.entries.length >= lines ? h('div.guard.warn', icon('info'), h('div', t('svc.logs_cut', { n: lines }))) : null,
        sourceLine([r.command.join(' ')]));
    },
    // the service's own log files under /var/log (tail via /api/logs/file); null = the folder could not be listed
    logFiles(el, files) {
      if (files === null) return void el.append(h('div.guard.warn', icon('alert'), h('div', t('svc.logfiles_unknown'))));
      if (!files.length) return;
      const out = h('div');
      let asked = 0;                       // a slower answer for another file must not replace the one asked for last
      const open = async path => {
        const my = ++asked;
        clear(out, loading());
        let r;
        try { r = await get('/api/logs/file', { path, lines: 200 }); }
        catch (e) { if (my === asked) clear(out, h('div.guard.deny', icon('alert'), h('div', String(e.detail || e)))); return; }
        if (my !== asked || gone) return;
        clear(out, h('div.small.mono.muted', path), r.returncode ? h('div.guard.warn', icon('alert'), h('div', t('svc.log_unreadable'), h('div.small.mono', r.error)))
          : r.content.trim() ? h('pre.code.plain.small', r.content) : h('div.muted.small', t('svc.log_empty')), sourceLine(r._source));
      };
      el.append(card(t('svc.logfiles'), h('div.stack', { style: { gap: '10px' } },
        h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } }, files.map(f => h('button.btn.sm', { onclick: () => open(f) }, f))), out), { actions: [prov('history')] }));
    },
  };

  function paint() {
    const el = h('div.stack', { style: { gap: '14px' } });
    clear(body, el);
    mod.tabs.find(x => x.id === tab).render(el, data, ws);
  }
  function paintBar() {
    if (state === 'not_installed' && !mod.meta.client) {      // meta.client: there is something to show without the server
      clear(bar);
      clear(body, h('div.card', h('div.card-body', h('div.empty', icon('package'), h('p', t('svc.not_installed_p', { name: serviceName(id) }))))));
      return;
    }
    clear(bar, state === 'running' ? null : h('div.guard.warn', icon('alert'), h('div',
      state === 'not_checked' ? t('inf.unread', { e: unread.join(' · ') }) : state === 'not_installed' ? t('svc.client_only', { name: serviceName(id) }) : t('svc.down_p'))),
      Object.assign(tabs(mod.tabs.map(x => ({ id: x.id, label: L(x.label), icon: x.icon })), v => { tab = v; setUrl(); paint(); }, tab), { className: 'tabs svc-tabs' }));
    paint();
  }

  async function load() {
    const my = ++seq;
    open?.close(); open = null;
    clear(summary, loading()); clear(bar); clear(body); clear(foot);
    let sum, d;
    try {
      [sum, d] = await Promise.all([get('/api/infra', { only: id }), mod.load({ get })]);
    } catch (e) {
      if (gone || my !== seq) return;
      clear(summary, h('div.guard.deny', icon('alert'), h('div', h('b', t('svc.unreachable')), h('div.small.mono', String(e.detail || e)))));
      return;
    }
    if (gone || my !== seq) return;
    const s = sum.services.find(x => x.id === id), [cls, key] = svcBadge(s);   // by id: never show another service in its place
    state = svcState(s); unread = s.unread || [];
    data = d;
    clear(summary, card(h('span', s.title), h('div.stack', { style: { gap: '8px' } },
      sum.owners_known ? null : h('div.guard.warn', icon('alert'), h('div', t('inf.owners_unknown'))),
      svcChain(s),
      h('div.svc-ops', svcConfigs(s, target), h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } }, svcButtons(s, run)), sourceLine(sum._source))),
    { iconName: 'server', actions: [prov('runtime'), h('span.badge', { class: cls }, t(key))], cls: `svc-summary svc-${id}` }));
    paintBar();
    clear(foot, h('a.btn.sm', { href: `#/audit?q=${mod.meta.audit}&target=${encodeURIComponent(target)}` }, icon('history', 'sm'), t('svc.history')), sourceLine(d._source));
  }

  load();
  return {
    refresh: load,
    destroy: () => { gone = true; open?.close(); },
  };
}
