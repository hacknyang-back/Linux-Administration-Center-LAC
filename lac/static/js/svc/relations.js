// The relation chains shared by the consoles and the topology. Evidence decides the line (flow.js). A proxy relation comes
// from the configuration, so it is never solid: an open connection to the target is shown on the target, because the
// socket table (read without root) does not say which program opened it. A local target nothing waits on is red; another
// machine that was not looked at is dotted.
import { t, addStrings } from '../i18n.js';

addStrings({
  'rel.client': ['Client', '클라이언트'], 'rel.client_sub': ['any host allowed to reach it', '접속할 수 있는 모든 호스트'],
  'rel.upstream_sub': ['upstream {n}', 'upstream {n}'], 'rel.target': ['Proxy target', '프록시 대상'],
  'rel.st.connected': ['{n} connection(s) open to it now (by which program is unknown)', '지금 이 대상에 연결 {n}개 (어느 프로그램인지는 모름)'], 'rel.st.listening': ['a program listens here; no connection right now', '이 서버에서 LISTEN 중, 지금 연결은 없음'],
  'rel.st.closed': ['nothing listens on this port', '이 포트에서 기다리는 프로그램 없음'], 'rel.st.unverified': ['not verified', '확인 못 함'],
  'rel.per_request': ['target not resolved (variable, socket, or a group defined elsewhere)', '대상을 해석하지 못함 (변수·소켓·다른 곳에 정의한 그룹)'],
  'rel.partial': ['Some proxy settings (include, rewrite [P], stream, unreadable file …) are not in this picture.', '일부 프록시 설정(include, rewrite [P], stream, 읽지 못한 파일 등)은 이 그림에 없습니다.'],
});

const LINK = { connected: 'cfg', listening: 'cfg', closed: 'down', unverified: 'unv' };
const hostPort = tg => `${tg.host.includes(':') ? `[${tg.host}]` : tg.host}:${tg.port}`;

/** One chain per (site, location, target): client → web server site → location → target. */
export function proxyChains(proxies) {
  const out = [];
  for (const p of proxies) {
    const head = [{ label: t('rel.client'), value: 'HTTP', sub: t('rel.client_sub') },
      { label: p.server, value: p.listen.join(', '), sub: p.names.join(' ') || '_', kind: 'loaded', link: 'cfg' }];
    const up = p.upstream ? t('rel.upstream_sub', { n: p.upstream }) : null;
    if (!p.targets.length) {
      out.push([...head, { label: `${t('rel.target')} · ${p.location}`, value: p.url, sub: t('rel.per_request'), kind: 'loaded', link: 'unv', idle: true }]);
      continue;
    }
    for (const tg of p.targets) {
      out.push([...head, { label: `${t('rel.target')} · ${p.location}`, value: hostPort(tg),
        sub: [up, t('rel.st.' + tg.state, { n: tg.connections })].filter(Boolean).join(' · '),
        kind: tg.state === 'unverified' ? 'loaded' : 'runtime', link: LINK[tg.state] || 'unv', idle: tg.state === 'unverified' }]);
    }
  }
  return out;
}

addStrings({
  'rel.server': ['This server', '이 서버'], 'rel.peer': ['Connected client', '접속한 클라이언트'], 'rel.auth': ['Authentication', '인증'],
  'rel.account': ['Account', '계정'], 'rel.auth_record': ['sshd log record of this connection', '이 연결의 sshd 로그 기록'],
  'rel.no_record': ['no login record for this connection', '이 연결의 로그인 기록 없음'], 'rel.records_unread': ['the sshd log could not be read', 'sshd 로그를 읽지 못함'],
  'rel.source': ['Time source', '시간 소스'], 'rel.configured_source': ['Configured source', '설정된 소스'], 'rel.clock': ['clock synchronized: {v}', '시계 동기화: {v}'],
  'rel.answers': ['answers received, {s}', '응답 받음, {s}'], 'rel.selected': ['selected', '선택됨'], 'rel.not_selected': ['not selected', '선택 안 됨'],
  'rel.no_answer': ['no answer in the last 8 polls', '최근 8회 응답 없음'], 'rel.packets': ['{n} packets exchanged', '패킷 {n}개 교환'], 'rel.no_packets': ['no packet exchanged yet', '아직 교환한 패킷 없음'],
});

/** Open SSH connections: client → sshd (observed), then how it logged in — only from the log record of that very process. */
export function sshChains(tcp, recordsRead) {
  return (tcp || []).map(c => {
    const a = c.auth;
    return [{ label: t('rel.peer'), value: c.peer, kind: 'runtime' }, { label: 'sshd', value: c.local, kind: 'runtime', link: 'obs' },
      { label: t('rel.auth'), value: a ? a.method : t('rel.st.unverified'), sub: a ? [a.key, t('rel.auth_record'), a.time].filter(Boolean).join(' · ') : t(recordsRead ? 'rel.no_record' : 'rel.records_unread'),
        kind: a ? 'history' : null, link: a ? 'cfg' : 'unv', idle: !a },
      { label: t('rel.account'), value: a ? a.user : t('rel.st.unverified'), kind: a ? 'history' : null, link: a ? 'cfg' : 'unv', idle: !a }];
  });
}

/** Where the time comes from. A line is solid only when the daemon reports packets from that source. */
export function timeChains(data) {
  const synced = data.show?.NTPSynchronized;
  const server = link => ({ label: t('rel.server'), value: data.daemon, sub: synced === undefined ? null : t('rel.clock', { v: synced }), kind: 'runtime', link });
  if (data.daemon === 'chrony') {
    return (data.sources || []).map(s => [{ label: t('rel.source'), value: s.name, sub: `stratum ${s.stratum}`, kind: 'runtime' },
      { ...server(s.reach ? 'obs' : 'unv'), sub: s.reach ? t('rel.answers', { s: t(s.state === '*' ? 'rel.selected' : 'rel.not_selected') }) : t('rel.no_answer') }]);
  }
  const out = [], ts = data.timesync || {}, packets = Number(ts['Packet count'] || 0);
  if (ts.Server) {
    out.push([{ label: t('rel.source'), value: ts.Server, sub: ts.Stratum ? `stratum ${ts.Stratum}` : null, kind: 'runtime' },
      { ...server(packets ? 'obs' : 'unv'), sub: [packets ? t('rel.packets', { n: packets }) : t('rel.no_packets'), synced === undefined ? null : t('rel.clock', { v: synced })].filter(Boolean).join(' · ') }]);
  }
  const current = ts.Server || '';
  for (const s of data.configured_sources || []) {
    if (!current.includes(s.name)) out.push([{ label: t('rel.configured_source'), value: s.name, sub: s.from, kind: 'config' }, server('cfg')]);
  }
  return out;
}
