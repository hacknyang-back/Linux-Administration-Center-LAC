// Spec §17: how a service fits together, drawn from the data the console loaded. The line INTO a stage says how strong the
// relation is, never stronger than its evidence:
//   obs  solid   observed on the running system just now (runtime / probe)
//   cfg  dashed  written in a configuration or a record (config / loaded / history)
//   unv  dotted ?  not verified: not read, not requested, or on a machine that was not looked at
//   down red ×   observed that nothing is there (e.g. no program waits on a configured target)
// A stage that was not read is 'unknown', never 0, and a probe that was not sent says so.
import { t, addStrings } from '../i18n.js';
import { h } from '../ui.js';
import { prov } from './prov.js';

addStrings({
  'flow.title': ['How this service fits together', '이 서비스의 구조'],
  'flow.legend': ['How to read the lines. A step that is a button opens its tab.', '선 읽는 법. 버튼인 단계를 누르면 해당 탭이 열립니다.'],
  'flow.l.obs': ['observed just now', '지금 관찰됨'], 'flow.l.cfg': ['from a configuration or record', '설정·기록에서 유도'],
  'flow.l.unv': ['not verified (not read, not requested, another machine)', '확인 못 함 (읽지 못함·요청 전·다른 컴퓨터)'],
  'flow.l.down': ['observed: nothing is there', '관찰: 받는 쪽 없음'], 'flow.to': ['{s}: {k}', '{s}: {k}'],
  'flow.unknown': ['unknown (not read)', '알 수 없음 (읽지 못함)'], 'flow.not_sent': ['not requested yet', '아직 요청하지 않음'],
  'flow.server': ['Service', '서비스'], 'flow.pool': ['Pool', '주소 풀'], 'flow.pools_n': ['{n} ranges', '범위 {n}개'],
  'flow.free_total': ['{n} free in the pools read', '읽은 풀에 남은 주소 {n}개'], 'flow.lease': ['Lease (dhcpd.leases)', '임대 (dhcpd.leases)'],
  'flow.answer': ['Real answer', '실제 응답'], 'flow.export': ['Export', '내보내기'], 'flow.allowed': ['Allowed clients', '허용 클라이언트'],
  'flow.connected': ['Connected clients', '연결된 클라이언트'], 'flow.rights': ['Who may connect', '접속 허용 대상'], 'flow.anyone': ['any account', '모든 계정'],
  'flow.rights_p': ['valid users in smb.conf', 'smb.conf 의 valid users'], 'flow.vhost': ['Virtual host', '가상 호스트'],
  'flow.proxy': ['Reverse proxy targets', '리버스 프록시 대상'], 'flow.conns': ['Connections', '연결'], 'flow.state.running': ['running', '실행 중'], 'flow.state.other': ['not running', '실행 중 아님'],
});

const OBSERVED = new Set(['runtime', 'probe']);

// solid only into something really observed: a probe not sent or a table not read is not 'observed just now'
export const linkState = s => s.link ?? (s.unknown || s.idle ? 'unv' : OBSERVED.has(s.kind) ? 'obs' : 'cfg');

// stages: [{ label, value, sub?, kind, unknown?, idle?, tab?, link? }] — unknown: not read; idle: a probe not sent yet
export function chain(ws, stages) {
  const parts = [];
  stages.forEach((s, i) => {
    if (i) {
      const state = linkState(s);
      parts.push(h('div.flow-link', { class: state, role: 'img', 'aria-label': t('flow.to', { s: s.label, k: t('flow.l.' + state) }), title: t('flow.l.' + state) }));
    }
    const body = [h('div.flow-label.small.muted', s.label), h('div.flow-value', s.unknown ? t('flow.unknown') : s.value ?? '—'),
      s.sub ? h('div.flow-sub.tiny', s.sub) : null, s.kind ? h('div', prov(s.kind)) : null];
    const cls = s.unknown || s.idle ? 'unknown' : '';
    parts.push(s.tab ? h('button.flow-stage', { class: cls, type: 'button', onclick: () => ws.go(s.tab) }, ...body) : h('div.flow-stage', { class: cls }, ...body));
  });
  return h('div.flow-row', parts);
}

export const legend = () => h('div.flow-legend.tiny.muted', h('span', t('flow.legend')),
  ['obs', 'cfg', 'unv', 'down'].map(k => h('span.flow-key', h('span.flow-link', { class: k, 'aria-hidden': 'true' }), t('flow.l.' + k))));

// one chain with its legend; several chains share one legend
export const diagram = (ws, chains) => h('div.svc-flow', { role: 'group', 'aria-label': t('flow.title') }, chains.map(c => chain(ws, c)), legend());
export const flow = (ws, stages) => diagram(ws, [stages]);

// the first stage of every chain: the unit as systemd reports it now
export const serverStage = (ws, name) => ({ label: t('flow.server'), value: name, kind: 'runtime',
  sub: t(ws.running() ? 'flow.state.running' : 'flow.state.other') });

// a short list of names for a stage's second line
export const names = (xs, n = 3) => xs.length > n ? `${xs.slice(0, n).join(', ')} +${xs.length - n}` : xs.join(', ');
