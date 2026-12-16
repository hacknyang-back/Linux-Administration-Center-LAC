// Topology (v1.1) — two views that never mix their evidence:
//  * Live (default): what really runs on the SELECTED server, discovered from that server (package → unit → PID →
//    LISTEN socket → config → actions). A LISTEN socket proves only that a program waits on the port locally; it says
//    nothing about reachability from elsewhere (firewall, routing, bind address), so it is never drawn as a green link.
//  * Roles: Client → WEB → WAS → DB from the registered servers' roles. A line is only "reachable" after a real TCP
//    connect run ON the source machine; until then it is drawn dashed as "configured, not tested".
import { api, getTarget } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, pageHead, card, fmt, loading, cmdLine, tabs, sourceLine } from '../ui.js';
import { openEditorModal } from '../editor.js';
import { CONSOLES } from '../svc/catalog.js';
import { STATE_TONE } from '../svc/summary.js';
import { prov } from '../svc/prov.js';
import { diagram } from '../svc/flow.js';
import { proxyChains, sshChains, timeChains } from '../svc/relations.js';

addStrings({
  'topo.desc': ['Live: every service discovered on the selected server, from its own package, systemd, process and socket tables. Roles: the WEB → WAS → DB chain of the registered servers, with real connection tests.',
    '실시간: 선택한 서버의 패키지·systemd·프로세스·소켓 정보로 찾은 모든 서비스. 역할 기반: 등록된 서버의 WEB → WAS → DB 연결 구조와 실제 연결 테스트.'],
  'topo.tab_live': ['Live (discovered)', '실시간 (자동 발견)'], 'topo.tab_roles': ['Roles (WEB → WAS → DB)', '역할 기반 (WEB → WAS → DB)'],
  'topo.test': ['Test links', '연결 테스트'], 'topo.client': ['Client', '클라이언트'], 'topo.client_sub': ['LAC manager (this machine)', 'LAC 관리 서버 (이 컴퓨터)'],
  'topo.empty': ['No server has the role WEB, WAS or DB yet. Set the role in Servers. (The Live tab needs no roles.)', '아직 WEB, WAS, DB 역할의 서버가 없습니다. 서버 화면에서 역할을 지정하세요. (실시간 탭은 역할 없이 동작합니다.)'],
  'topo.ports': ['Service ports', '서비스 포트'], 'topo.links': ['Links', '연결'], 'topo.from': ['From', '출발'], 'topo.to': ['To', '도착'],
  'topo.st.configured': ['Configured, not tested', '구성됨, 미검사'], 'topo.st.ok': ['Reachable', '연결됨'], 'topo.st.fail': ['Not reachable', '연결 실패'],
  'topo.st.untested': ['Source not usable', '출발 서버 사용 불가'], 'topo.st.appfail': ['Port open, application failed', '포트 열림, 애플리케이션 실패'],
  'topo.st.appskip': ['Port open, application not checked', '포트 열림, 애플리케이션 미검사'],
  'topo.app': ['Application answer', '애플리케이션 응답'], 'topo.ran_on': ['Run on {n}', '{n} 에서 실행'],
  'topo.port': ['Port', '포트'], 'topo.last_ok': ['Last connection test OK: {t}', '마지막 연결 테스트 성공: {t}'], 'topo.never_ok': ['No successful connection test yet', '아직 성공한 연결 테스트 없음'],
  'topo.legend': ['Solid green = a real connect and the application answer (HTTP status / DB greeting) succeeded just now. Amber = port open but the application failed (e.g. HTTP 5xx, DB host not allowed). Blue = port open, the application check could not run (e.g. no curl on the source). Dashed = only configured by role. Red = the connect failed. The registered role says nothing about the network.',
    '초록 실선 = 방금 실제 연결과 애플리케이션 응답(HTTP 코드 / DB 인사 패킷) 성공. 주황 = 포트는 열렸지만 애플리케이션 실패(예: HTTP 5xx, DB 접속 허용 안 됨). 파랑 = 포트는 열렸지만 애플리케이션 검사를 못 함(예: 출발 서버에 curl 없음). 점선 = 역할로만 구성됨. 빨강 = 연결 실패. 등록된 역할만으로는 네트워크 상태를 알 수 없습니다.'],
  // live
  'lv.refresh': ['Re-read now', '지금 다시 읽기'], 'lv.checked': ['Read {t} · {ms} ms', '{t} 에 읽음 · {ms} ms'], 'lv.cached': ['from cache ({s} s old, re-read after 20 s)', '캐시 ({s}초 전, 20초 뒤 다시 읽음)'],
  'lv.manager': ['LAC manager', 'LAC 관리 서버'], 'lv.manager_here': ['This LAC process runs on this server', '이 LAC 프로세스가 이 서버에서 실행 중'],
  'lv.manager_remote': ['Manages {n} over SSH (Ansible for changes)', 'SSH 로 {n} 관리 (변경은 Ansible)'],
  'lv.mgmt_link': ['SSH :{p} management link', 'SSH :{p} 관리 연결'], 'lv.mgmt_ok': ['last connection test OK {t}', '마지막 연결 테스트 성공 {t}'], 'lv.mgmt_never': ['connection test never run', '연결 테스트 안 함'],
  'lv.mgmt_read': ['read over SSH at {t}', '{t} 에 SSH 로 읽음'],
  'lv.node_local': ['this machine', '이 컴퓨터'], 'lv.node_remote': ['remote server', '원격 서버'],
  'lv.active': ['Running and problem services', '실행 중이거나 문제가 있는 서비스'], 'lv.inactive': ['Installed but stopped, removed, or not installed', '설치·중지, 제거됨, 미설치'],
  'lv.others': ['Other programs listening on this server', '이 서버에서 LISTEN 중인 다른 프로그램'], 'lv.others_p': ['Sockets that belong to no catalog service. A loopback address (127.x, ::1) only accepts connections from this server itself.',
    '카탈로그 서비스에 속하지 않는 소켓입니다. 루프백 주소(127.x, ::1)는 이 서버 자신의 접속만 받습니다.'],
  'lv.owner_unknown_prog': ['owner unknown (needs root)', '소유 프로그램 모름 (root 필요)'], 'lv.loopback': ['loopback only', '루프백 전용'], 'lv.all_addr': ['all addresses', '모든 주소'],
  'lv.owners_unknown': ['Socket owners are unknown: reading them needs root (ss -p), and the root helper refused ({s}). Ports in use are shown as "in use, owner unknown", never as the service\'s own.',
    '소켓 소유 프로그램을 알 수 없습니다: root 권한(ss -p)이 필요한데 root 헬퍼가 거부했습니다 ({s}). 사용 중인 포트는 "사용 중, 소유자 모름"으로 표시하며 서비스 소유로 단정하지 않습니다.'],
  'lv.error': ['The server could not be read: {e}', '서버를 읽을 수 없습니다: {e}'],
  'lv.p.listening': ['LISTEN (owned)', 'LISTEN (소유)'], 'lv.p.unknown': ['in use, owner unknown', '사용 중, 소유자 모름'], 'lv.p.other': ['held by {p}', '{p} 가 사용 중'], 'lv.p.closed': ['not listening', 'LISTEN 없음'],
  'lv.p.unread': ['not read', '읽지 못함'],
  'lv.unread': ['Part of this server could not be read ({e}): services that depend on it are "Not checked", not absent or stopped.', '이 서버의 일부를 읽지 못했습니다 ({e}): 그 정보가 필요한 서비스는 없음·중지가 아니라 "확인 안 됨"으로 표시합니다.'],
  'lv.p.extra': ['not the default port: found on the unit\'s own process', '기본 포트 아님: 이 유닛의 프로세스가 LISTEN'],
  'lv.pkg': ['Package', '패키지'], 'lv.unit': ['Unit', '유닛'], 'lv.pid': ['PID', 'PID'], 'lv.sock': ['Sockets', '소켓'], 'lv.conf': ['Config', '설정'],
  'lv.detail': ['Service detail', '서비스 상세'], 'lv.console': ['Console', '전문 콘솔'], 'lv.logs': ['Logs', '로그'], 'lv.edit': ['Open config', '설정 열기'],
  'lv.shares': ['{p} is also wanted by {s}: only one program can listen on it.', '{p} 는 {s} 도 사용하려는 포트입니다: 한 프로그램만 LISTEN 할 수 있습니다.'],
  'lv.conflict': ['{p} is held by {o} — this service cannot bind it.', '{p} 를 {o} 가 사용 중 — 이 서비스는 그 포트를 쓸 수 없습니다.'],
  'lv.removed': ['dpkg: removed, configuration kept (rc): {p}', 'dpkg: 제거됨, 설정 유지 (rc): {p}'],
  'lv.legend': ['LISTEN means a program waits on that port ON this server. It does not prove that another machine can reach it (firewall, bind address, routing): test that in the Roles tab or with Processes & ports. Green appears only for a socket owned by the service\'s own process.',
    'LISTEN 은 이 서버에서 프로그램이 그 포트를 기다린다는 뜻입니다. 다른 컴퓨터에서 접속할 수 있다는 증거는 아닙니다(방화벽, 바인드 주소, 라우팅): 역할 기반 탭이나 프로세스와 포트 화면에서 시험하세요. 초록은 서비스 자신의 프로세스가 가진 소켓에만 표시합니다.'],
  'lv.none': ['none', '없음'],
  'lv.empty_p': ['No catalog service runs on this server yet. Try it: sudo apt install apache2 → sudo systemctl start apache2 → ss -lntp shows 80 LISTEN → Refresh here: the service appears with its unit, process and port.',
    '이 서버에서 실행 중인 카탈로그 서비스가 아직 없습니다. 실습: sudo apt install apache2 → sudo systemctl start apache2 → ss -lntp 에 80 LISTEN 확인 → 여기서 새로고침하면 유닛·프로세스·포트와 함께 서비스가 나타납니다.'],
  'lv.links': ['Connections between services inside this server', '이 서버 안의 서비스 간 연결'],
  'lv.links_p': ['Observed just now with ss -tn state established: TCP connections whose both ends are on this server, grouped by the service that listens. Without root the connecting program is not named, only its address. A connection is visible only while it is open (a connection pool keeps it open; a single request may be gone already).',
    'ss -tn state established 로 방금 관찰한 연결: 양 끝이 모두 이 서버인 TCP 연결을, 받는 쪽 서비스별로 묶었습니다. root 없이 읽어 접속한 프로그램 이름은 모르고 주소만 압니다. 연결은 열려 있는 동안만 보입니다(연결 풀은 계속 열려 있고, 한 번의 요청은 이미 끝났을 수 있음).'],
  'lv.links_none': ['No open connection between services right now.', '지금 서비스 사이에 열린 연결이 없습니다.'],
  'lv.links_unknown': ['unknown: the connection table could not be read', '알 수 없음: 연결 표를 읽지 못했습니다'],
  'lv.rel': ['Relations of this server', '이 서버의 관계'], 'lv.rel_p': ['Reverse-proxy targets from the loaded web configuration, the time source, and the clients connected over SSH.',
    '읽어 들인 웹 설정의 리버스 프록시 대상, 시간 소스, SSH 로 접속한 클라이언트입니다.'],
  'lv.rel_proxy': ['Reverse proxy', '리버스 프록시'], 'lv.rel_time': ['Time synchronisation', '시간 동기화'], 'lv.rel_ssh': ['SSH connections', 'SSH 연결'],
  'lv.rel_none': ['none', '없음'], 'lv.rel_unread': ['Not read, so missing from this picture: {e}', '읽지 못해 이 그림에 없는 것: {e}'],
  'lv.link_row': ['{n} connection(s) from {c}', '{c} 에서 연결 {n}개'], 'lv.local_proc': ['a local program', '이 서버의 프로그램'],
});

const ST = { configured: ['info', 'info'], ok: ['ok', 'check'], fail: ['err', 'x'], untested: ['warn', 'alert'], appfail: ['warn', 'alert'], appskip: ['info', 'info'] };
// 'ok' (green) needs both the TCP connect and the application answer; a skipped or missing application check is not green
const edgeState = e => e.state !== 'ok' ? (e.state || 'configured') : e.app?.state === 'ok' ? 'ok' : e.app?.state === 'fail' ? 'appfail' : 'appskip';
const badge = s => h('span.badge', { class: ST[s][0] }, icon(ST[s][1], 'sm'), t('topo.st.' + s));
const LV = STATE_TONE;      // shared with the consoles (svc/summary.js)
const ACTIVE = new Set(['running', 'running_client', 'running_noport', 'owner_unknown', 'port_conflict', 'failed', 'not_checked']);

export async function render(root, ctx) {
  const body = h('div');
  let view = ['live', 'roles'].includes(ctx.params.view) ? ctx.params.view : (sessionStorage.getItem('lac.topo.view') || 'live');
  const bar = tabs([{ id: 'live', label: t('topo.tab_live'), icon: 'pulse' }, { id: 'roles', label: t('topo.tab_roles'), icon: 'network' }],
    id => { view = id; sessionStorage.setItem('lac.topo.view', id); show(); }, view);
  root.append(pageHead('network', t('nav.topology'), t('topo.desc')), bar, body);

  async function show(refresh = false) {
    if (view === 'live') return live(refresh);
    clear(body, loading());
    await rolesView(body).load();
  }

  // ---------------------------------------------------------------- live
  async function live(refresh) {
    clear(body, loading());
    const rel = relations();       // independent of discovery: asked at the same time, not after it
    let d;
    try { d = await api.get('/api/discovery', refresh ? { refresh: 1 } : null); }
    catch (e) { clear(body, h('div.guard.deny', icon('x'), h('div', t('lv.error', { e: e.detail || e.message || e })))); return; }
    const n = d.node;
    const head = h('div.lv-head',
      h('span.ed-server', { class: n.remote ? 'remote' : 'local' }, icon(n.remote ? 'globe' : 'server', 'sm'), h('b', n.name), h('span', n.remote ? `${t('tg.remote_short')} · ${n.address}` : t('tg.local_short'))),
      h('span.small.muted', t('lv.checked', { t: fmt.time(d.checked_at), ms: d.ms ?? '—' }), d.cached ? ' · ' + t('lv.cached', { s: d.age }) : ''),
      h('div.spacer'),
      h('button.btn.sm', { onclick: () => live(true), 'data-testid': 'lv-refresh' }, icon('refresh', 'sm'), t('lv.refresh')));
    if (d.error) { clear(body, head, h('div.guard.deny', icon('x'), h('div', t('lv.error', { e: d.error })))); return; }
    const act = d.services.filter(s => ACTIVE.has(s.state));
    const rest = d.services.filter(s => !ACTIVE.has(s.state));
    const mgr = d.manager
      ? h('div.lv-mgr', icon('terminal'), h('div', h('b', t('lv.manager')), h('div.small.muted', t('lv.manager_here')),
          h('div.small.mono', `PID ${d.manager.pid} · ${d.manager.bind}:${d.manager.port} · ${d.manager.user} · v${d.manager.version}`)),
          h('span.badge', `${d.manager.bind}:${d.manager.port} · ${t('lv.loopback')}`))
      : null;
    const remoteMgr = n.remote ? h('div.lv-rmgr',
      h('div.lv-mgr', icon('terminal'), h('div', h('b', t('lv.manager')), h('div.small.muted', t('lv.manager_remote', { n: n.name })))),
      h('div.lv-mlink', h('span.lv-mline'), h('div.small', t('lv.mgmt_link', { p: n.port ?? 22 })),
        h('span.badge.ok', icon('check', 'sm'), t('lv.mgmt_read', { t: fmt.time(d.checked_at) })),
        h('div.tiny.muted', n.last_ok_at ? t('lv.mgmt_ok', { t: fmt.time(n.last_ok_at) }) : t('lv.mgmt_never')))) : null;
    clear(body,
      head,
      d.owners_known ? null : h('div.guard.warn.small', icon('alert'), h('div', t('lv.owners_unknown', { s: d.owners_note || '—' }))),
      d.unread?.length ? h('div.guard.warn.small', icon('alert'), h('div', t('lv.unread', { e: d.unread.join(' · ') }))) : null,
      h('div.lv-wrap', { class: n.remote ? 'remote' : '' }, remoteMgr,
        h('div.lv-node', { 'data-testid': 'lv-node' },
          h('div.lv-node-h', icon('server'), h('b', n.name), h('span.small.muted', n.remote ? `${n.address} · ${t('lv.node_remote')}` : t('lv.node_local')),
            n.role ? h('span.badge.outline', n.role) : null),
          mgr,
          h('div.lv-sec', h('span', t('lv.active')), h('span.badge', String(act.length))),
          h('div.lv-grid', act.length ? act.map(svc) : h('div.lv-empty.small', icon('info', 'sm'), h('span', t('lv.empty_p')))),
          act.length ? links(d) : null,
          rel,
          d.other_listeners.length ? [h('div.lv-sec', h('span', t('lv.others')), h('span.badge', String(d.other_listeners.length))), h('p.tiny.muted', t('lv.others_p')),
            h('div.lv-others', d.other_listeners.map(other))] : null,
          h('details.lv-rest', h('summary.lv-sec', h('span', t('lv.inactive')), h('span.badge', String(rest.length))), h('div.lv-grid.compact', rest.map(svc))))),
      h('p.small.muted', icon('info', 'sm'), ' ', t('lv.legend')),
      sourceLine(d._source));
  }

  // what connects to what inside this server, as observed (solid: runtime), never inferred from a configuration
  function links(d) {
    const title = id => d.services.find(s => s.id === id)?.title || id;
    const body = d.local_links === null || d.local_links === undefined ? h('div.small.muted', t('lv.links_unknown'))
      : d.local_links.length ? h('div.stack', { style: { gap: '6px' } }, d.local_links.map(l => h('div.lv-link',
          h('span.small', t('lv.local_proc')), h('span.lv-link-line', { 'aria-hidden': 'true' }),
          h('b', title(l.to)), h('span.lv-port.listening', h('b.mono', l.port)),
          h('span.small.muted', t('lv.link_row', { n: l.count, c: l.clients.join(', ') })))))
        : h('div.small.muted', t('lv.links_none'));
    return h('div.lv-links', h('div.lv-sec', h('span', t('lv.links')), prov('runtime')), body, h('p.tiny.muted', t('lv.links_p')));
  }

  // configuration-derived and observed relations, each drawn with its own line (svc/flow.js)
  function relations() {
    const box = h('div.stack', { style: { gap: '10px' } }, loading());
    const ws = { go: () => {} };
    const part = (title, chains, unknown) => [h('b.small', title), chains.length ? diagram(ws, chains) : h('div.small.muted', t(unknown ? 'svc.unknown' : 'lv.rel_none'))];
    api.get('/api/infra/relations').then(r => {
      clear(box,
        r.unread.length ? h('div.guard.warn.small', icon('alert'), h('div', t('lv.rel_unread', { e: r.unread.join(', ') }))) : null,
        ...part(t('lv.rel_proxy'), proxyChains(r.proxies), r.unknown.proxy),
        r.proxies_partial ? h('div.small.muted', t('rel.partial')) : null,
        ...part(t('lv.rel_time'), r.time.daemon ? timeChains(r.time) : [], r.unknown.time),
        ...part(t('lv.rel_ssh'), sshChains(r.ssh.tcp, r.ssh.records_read), r.unknown.ssh), sourceLine(r._source));
    }).catch(e => clear(box, h('div.guard.deny.small', icon('x'), h('div', String(e.detail || e.message || e)))));
    return h('div.lv-links.lv-rel', h('div.lv-sec', h('span', t('lv.rel'))), h('p.tiny.muted', t('lv.rel_p')), box);
  }

  function svc(s) {
    const tg = getTarget();
    const portRow = p => h('span.lv-port', { class: p.state, title: (p.addrs || []).join(', ') },
      h('b.mono', p.port), ' ', p.state === 'other' ? t('lv.p.other', { p: p.others.join(', ') || '?' }) : t('lv.p.' + p.state),
      p.extra ? h('span.tiny.muted', ' · ' + t('lv.p.extra')) : null,
      p.state === 'listening' && p.addrs.length ? h('span.tiny.muted', ' ' + [...new Set(p.addrs.map(a => ['0.0.0.0', '*', '::'].includes(a) ? t('lv.all_addr') : a))].join(', ')) : null);
    const installed = Object.entries(s.packages).filter(([, v]) => v);
    const compact = !ACTIVE.has(s.state);
    const loaded = s.units.filter(u => u.LoadState === 'loaded');
    return h('div.lv-svc', { class: `st-${s.state}`, 'data-svc': s.id },
      h('div.lv-svc-h', h('b', s.title), h('span.badge', { class: LV[s.state] }, t('lv.s.' + s.state))),
      compact ? [s.removed_packages.length ? h('div.tiny.muted', t('lv.removed', { p: s.removed_packages.join(', ') })) : null,
        // stopped / config only: the unit's boot state and the config stay reachable (stop → fix config → start)
        loaded.length ? h('div.tiny.mono', loaded.map(u => `${u.unit}.service ${u.ActiveState}${u.UnitFileState ? ' · ' + u.UnitFileState : ''}`).join(', ')) : null,
        s.configs_present.map(c => h('span.cfg-path', h('span.mono.tiny', c), h('button.btn.sm.ghost', { onclick: () => openEditorModal(c, { target: tg }) }, icon('eye', 'sm'), t('lv.edit'))))] : h('dl.lv-chain',
        h('dt', t('lv.pkg')), h('dd.mono.small', installed.length ? installed.map(([p, v]) => `${p} ${v}`).join(', ') : '—'),
        h('dt', t('lv.unit')), h('dd.small', loaded.map(u => h('span.chip.static.mono', `${u.unit}.service ${u.ActiveState}/${u.SubState}`, u.UnitFileState ? h('span.muted', ` · ${u.UnitFileState}`) : null)),
          s.aliases.length > 1 ? h('span.tiny.muted', ` = ${s.aliases.join(' / ')}`) : null),
        h('dt', t('lv.pid')), h('dd.mono.small', s.pids.length ? s.pids.join(', ') : '—'),
        h('dt', t('lv.sock')), h('dd', s.state === 'running_client' ? h('span.small.muted', t('lv.s.running_client')) : s.ports.map(portRow)),
        h('dt', t('lv.conf')), h('dd.small', s.configs_present.length ? s.configs_present.map(c => h('span.cfg-path', h('span.mono', c),
          h('button.btn.sm.ghost', { onclick: () => openEditorModal(c, { target: tg }) }, icon('eye', 'sm'), t('lv.edit')))) : '—')),
      (s.conflicts || []).map(c => h('div.guard.deny.small', icon('alert'), h('div', t('lv.conflict', { p: c.port, o: c.held_by.join(', ') || '?' })))),
      Object.entries(s.shares_port_with || {}).map(([p, ids]) => h('div.guard.warn.small', icon('info'), h('div', t('lv.shares', { p, s: ids.join(', ') })))),
      s.state === 'not_installed' ? null : h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } },
        CONSOLES.includes(s.id) ? h('a.btn.sm', { href: `#/svc/${s.id}` }, icon('arrowright', 'sm'), t('lv.console')) : null,
        h('a.btn.sm', { href: `#/infra?svc=${s.id}` }, icon('server', 'sm'), t('lv.detail')),
        loaded.length ? h('a.btn.sm', { href: `#/logs?unit=${loaded[0].unit}.service` }, icon('logs', 'sm'), t('lv.logs')) : null));
  }

  function other(o) {
    return h('div.lv-other', h('b.mono', o.port), h('span.small', o.procs.length ? o.procs.join(', ') : h('span.muted', t('lv.owner_unknown_prog'))),
      h('span.tiny.muted.mono', o.addrs.join(', ')), o.loopback ? h('span.badge', t('lv.loopback')) : h('span.badge.info', t('lv.all_addr')),
      o.looks_like.length ? h('span.badge.warn', '≈ ' + o.looks_like.join(', ')) : null);
  }

  await show();
  return { refresh: () => show(false) };
}

// ---------------------------------------------------------------- roles (same evidence rules as v1.0)
function rolesView(body) {
  const ports = { WEB: 80, WAS: 8080, DB: 3306 };
  const portIn = tier => h('label.small', { style: { display: 'inline-flex', gap: '6px', alignItems: 'center' } }, tier,
    h('input.input', { type: 'number', min: 1, max: 65535, value: ports[tier], style: { width: '90px' }, oninput: e => { ports[tier] = +e.target.value; } }));
  const testBtn = h('button.btn.primary', { onclick: test, 'data-testid': 'topo-test' }, icon('pulse', 'sm'), t('topo.test'));
  const out = h('div');
  clear(body, h('div.row', { style: { justifyContent: 'flex-end', marginBottom: '10px' } }, testBtn), out);

  async function test() {
    testBtn.disabled = true; testBtn.prepend(h('span.spinner'));
    try { draw(await api.post('/api/topology/check', { ports })); }
    finally { testBtn.disabled = false; testBtn.querySelector('.spinner')?.remove(); }
  }

  function draw(topo) {
    if (!topo.tiers.length) { clear(out, h('div.card', h('div.card-body', h('div.empty', icon('network'), t('topo.empty'))))); return; }
    const name = id => id === 'client' ? t('topo.client') : (topo.nodes.find(n => n.id === id) || {}).name;
    const worst = tier => { const es = topo.edges.filter(e => e.tier === tier).map(edgeState);
      return ['fail', 'appfail', 'untested', 'appskip', 'configured', 'ok'].find(s => es.includes(s)) || 'configured'; };
    const col = (title, nodes) => h('div.topo-col', h('div.topo-tier', title), nodes);
    const node = n => h('div.topo-node', h('b', n.name), h('div.small.muted', n.host),
      h('div.small.muted', n.last_ok_at ? t('topo.last_ok', { t: fmt.time(n.last_ok_at) }) : t('topo.never_ok')));
    const link = tier => h('div.topo-link', { class: worst(tier) }, h('span.topo-line'), h('span.small', `:${topo.ports[tier]}`), badge(worst(tier)));
    const cols = [col(t('topo.client'), h('div.topo-node', h('b', t('topo.client')), h('div.small.muted', t('topo.client_sub'))))];
    topo.tiers.forEach(tier => cols.push(link(tier), col(tier, topo.nodes.filter(n => n.role === tier).map(node))));
    const rows = topo.edges.map(e => h('tr',
      h('td', name(e.from)), h('td', name(e.to)), h('td', String(e.port || topo.ports[e.tier])), h('td', badge(edgeState(e))),
      h('td', e.app ? [h('span.badge', { class: e.app.state === 'ok' ? 'ok' : e.app.state === 'fail' ? 'err' : '' }, e.app.detail), e.app.command ? cmdLine(e.app.command) : null] : '—'),
      h('td', e.command ? [h('div.small.muted', t('topo.ran_on', { n: name(e.from) })), cmdLine(e.command)] : '—',
        e.detail ? h('div.small', e.detail) : null, e.ms != null ? h('div.small.muted', fmt.ms(e.ms)) : null)));
    clear(out,
      card(null, h('div.topo', cols), { cls: 'topo-card' }),
      h('p.small.muted', t('topo.legend')),
      card(t('topo.ports'), h('div.row', { style: { gap: '14px', flexWrap: 'wrap' } }, topo.tiers.map(portIn))),
      card(t('topo.links'), h('div.table-wrap', h('table.t', h('thead', h('tr', [t('topo.from'), t('topo.to'), t('topo.port'), t('status'), t('topo.app'), t('command')].map(x => h('th', x)))),
        h('tbody', rows))), { flush: true }));
  }
  return { load: async () => draw(await api.get('/api/topology')) };
}
