// Spec §17: the chain of one service drawn from the data the console loaded. A link into a stage that comes from a
// configuration (config / loaded / history) is dashed; a link into something observed on the running system (runtime /
// probe) is solid. A stage that was not read is 'unknown', never 0, and a probe that was not sent says so.
import { t, addStrings } from '../i18n.js';
import { h } from '../ui.js';
import { prov } from './prov.js';

addStrings({
  'flow.title': ['How this service fits together', '이 서비스의 구조'],
  'flow.legend': ['Dashed: written in a configuration or a record, or not observed (not requested, not readable). Solid: observed on the running system just now. Click a step to open its tab.',
    '점선: 설정이나 기록에 적힌 관계, 또는 관찰하지 못한 것(요청 전·읽지 못함). 실선: 지금 실행 중인 시스템에서 관찰한 것. 단계를 누르면 해당 탭이 열립니다.'],
  'flow.unknown': ['unknown (not read)', '알 수 없음 (읽지 못함)'], 'flow.not_sent': ['not requested yet', '아직 요청하지 않음'],
  'flow.server': ['Service', '서비스'], 'flow.pool': ['Pool', '주소 풀'], 'flow.pools_n': ['{n} ranges', '범위 {n}개'],
  'flow.free_total': ['{n} free in the pools read', '읽은 풀에 남은 주소 {n}개'], 'flow.lease': ['Lease (dhcpd.leases)', '임대 (dhcpd.leases)'],
  'flow.answer': ['Real answer', '실제 응답'], 'flow.export': ['Export', '내보내기'], 'flow.allowed': ['Allowed clients', '허용 클라이언트'],
  'flow.connected': ['Connected clients', '연결된 클라이언트'], 'flow.rights': ['Who may connect', '접속 허용 대상'], 'flow.anyone': ['any account', '모든 계정'],
  'flow.rights_p': ['valid users in smb.conf', 'smb.conf 의 valid users'], 'flow.vhost': ['Virtual host', '가상 호스트'],
  'flow.proxy': ['Reverse proxy targets', '리버스 프록시 대상'], 'flow.conns': ['Connections', '연결'], 'flow.state.running': ['running', '실행 중'], 'flow.state.other': ['not running', '실행 중 아님'],
});

const OBSERVED = new Set(['runtime', 'probe']);

// stages: [{ label, value, sub?, kind, unknown?, idle?, tab? }] — unknown: not read (shows 'unknown'); idle: a probe not sent yet
export function flow(ws, stages) {
  const parts = [];
  stages.forEach((s, i) => {
    // solid only into something really observed: a probe not sent or a table not read is not 'observed just now'
    if (i) parts.push(h('div.flow-link', { class: OBSERVED.has(s.kind) && !s.unknown && !s.idle ? 'obs' : 'cfg', 'aria-hidden': 'true' }));
    const body = [h('div.flow-label.small.muted', s.label), h('div.flow-value', s.unknown ? t('flow.unknown') : s.value ?? '—'),
      s.sub ? h('div.flow-sub.tiny', s.sub) : null, h('div', prov(s.kind))];
    parts.push(s.tab
      ? h('button.flow-stage', { class: s.unknown || s.idle ? 'unknown' : '', type: 'button', onclick: () => ws.go(s.tab) }, ...body)
      : h('div.flow-stage', { class: s.unknown || s.idle ? 'unknown' : '' }, ...body));
  });
  return h('div.svc-flow', { role: 'group', 'aria-label': t('flow.title') }, h('div.flow-row', parts), h('p.tiny.muted', t('flow.legend')));
}

// the first stage of every chain: the unit as systemd reports it now
export const serverStage = (ws, name) => ({ label: t('flow.server'), value: name, kind: 'runtime',
  sub: t(ws.running() ? 'flow.state.running' : 'flow.state.other') });

// a short list of names for a stage's second line
export const names = (xs, n = 3) => xs.length > n ? `${xs.slice(0, n).join(', ')} +${xs.length - n}` : xs.join(', ');
