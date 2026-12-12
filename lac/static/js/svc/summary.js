// One service's real chain (package → systemd unit → listening ports), its configuration files and its operations.
// Used by the overview cards (pages/infra.js) and by the service consoles (svc/workspace.js).
import { t, addStrings } from '../i18n.js';
import { h, icon } from '../ui.js';
import { openEditorModal } from '../editor.js';

addStrings({
  'inf.cfg_open': ['Open', '열기'],
  'inf.cfg_edit': ['Edit', '편집'],
  'inf.cfg_open_t': ['Read {p} in the editor (read-only until you choose Edit)', '{p} 를 편집기에서 읽기 (편집을 누르기 전까지 읽기 전용)'],
  'inf.not_installed': ['Not installed', '미설치'],
  'inf.running': ['Running', '실행 중'],
  'inf.stopped': ['Stopped', '중지됨'],
  'inf.failed': ['Failed', '실패'],
  'inf.pkg': ['Package', '패키지'],
  'inf.unit': ['Unit', '유닛'],
  'inf.ports': ['Ports', '포트'],
  'inf.config': ['Config', '설정 파일'],
  'inf.p.listening': ['listening', 'LISTEN'],
  'inf.p.closed': ['not listening', 'LISTEN 안 함'],
  'inf.p.other': ['used by {p}', '{p} 가 사용 중'],
  'inf.p.unknown': ['in use (owner unknown)', '사용 중 (소유자 모름)'],
  'inf.p.extra': ['not the default port', '기본 포트 아님'],
  'inf.check': ['Config check', '설정 검사'],
  'inf.install': ['Install', '설치'],
  'inf.logs': ['Logs', '로그'],
  'inf.start': ['Start', '시작'],
  'inf.stop': ['Stop', '중지'],
  'inf.restart': ['Restart', '재시작'],
  'inf.not_checked': ['Not checked', '확인 안 됨'], 'inf.unread': ['Could not read: {e}. Installed and running are unknown, not "no".', '읽지 못함: {e}. 설치·실행 여부를 모르는 것이지 "없음"이 아닙니다.'],
  'inf.p.unread': ['not read', '읽지 못함'], 'inf.reload': ['Reload', '다시 읽기'],
  'inf.owners_unknown': ['Socket owners could not be read as root (helper / sudo -n); ports are shown as "in use" only.', 'root 로 소켓 소유자를 읽지 못했습니다(헬퍼 / sudo -n). 포트는 "사용 중"으로만 표시합니다.'],
});

export const UNIT_ST = u => u.ActiveState === 'active' ? ['ok', 'inf.running'] : u.ActiveState === 'failed' ? ['err', 'inf.failed'] : ['warn', 'inf.stopped'];
export const installedPackages = s => Object.entries(s.packages).filter(([, v]) => v);
export const loadedUnits = s => s.units.filter(u => u.LoadState === 'loaded');
const mainUnit = s => loadedUnits(s).find(u => u.ActiveState === 'active') || loadedUnits(s)[0];
/** 'not_checked' | 'not_installed' | 'running' | 'failed' | 'stopped' — not_checked: the package or unit table could not be read */
export const tablesUnread = s => (s.unread || []).filter(x => /^(dpkg-query|systemctl):/.test(x));
export function svcState(s) {
  if (tablesUnread(s).length) return 'not_checked';
  if (!installedPackages(s).length) return 'not_installed';
  const u = mainUnit(s);
  return u?.ActiveState === 'active' ? 'running' : u?.ActiveState === 'failed' ? 'failed' : 'stopped';
}
// one vocabulary for a service's state on the consoles, the services page and the topology (discovery.classify on the
// server, field `discovered`); the coarse state below remains for older answers and for 'is it running' decisions
addStrings({
  'lv.s.running': ['Running · port owned', '실행 중 · 포트 소유'], 'lv.s.running_noport': ['Running · not listening', '실행 중 · LISTEN 없음'], 'lv.s.running_client': ['Running (client, no port)', '실행 중 (클라이언트, 포트 없음)'],
  'lv.s.port_conflict': ['Port conflict', '포트 충돌'], 'lv.s.owner_unknown': ['Running · port owner unknown', '실행 중 · 포트 소유자 모름'], 'lv.s.failed': ['Failed', '실패'],
  'lv.s.stopped': ['Installed · stopped', '설치됨 · 중지'], 'lv.s.config_only': ['Config only (package removed)', '설정만 남음 (패키지 제거)'], 'lv.s.not_installed': ['Not installed', '미설치'],
  'lv.s.not_checked': ['Not checked', '확인 안 됨'],
});
export const STATE_TONE = { running: 'ok', running_client: 'ok', running_noport: 'warn', owner_unknown: 'info', port_conflict: 'err', failed: 'err', stopped: '', config_only: 'warn', not_installed: '', not_checked: 'warn' };
export const svcBadge = s => s?.discovered ? [STATE_TONE[s.discovered] ?? '', `lv.s.${s.discovered}`] : ({ not_checked: ['warn', 'inf.not_checked'], not_installed: ['', 'inf.not_installed'], running: ['ok', 'inf.running'], failed: ['err', 'inf.failed'], stopped: ['warn', 'inf.stopped'] })[svcState(s)];

export function svcChain(s) {
  const portBadge = p => h('span.badge', { class: p.state === 'listening' ? 'ok' : p.state === 'closed' ? '' : 'warn', title: p.addrs.join(', '), style: { height: 'auto', minHeight: '22px', flexWrap: 'wrap', whiteSpace: 'normal', padding: '3px 8px', rowGap: '2px' } },
    h('b.mono', { style: { whiteSpace: 'nowrap' } }, p.port), ' ', p.state === 'other' ? t('inf.p.other', { p: p.others.join(', ') || '?' }) : t('inf.p.' + p.state),
    p.extra ? h('span.tiny', ' · ' + t('inf.p.extra')) : null);
  return h('div.infra-chain',
    h('div.infra-step', h('div.tiny.muted', t('inf.pkg')), Object.entries(s.packages).map(([p, v]) => h('div', h('div.mono.small', { class: v ? '' : 'muted' }, p, v ? null : ' —'), v ? h('div.mono.tiny.muted', v) : null))),
    h('div.infra-arrow', '→'),
    h('div.infra-step', h('div.tiny.muted', t('inf.unit')), s.units.map(u => h('div.small', h('span.mono', u.unit + '.service'), ' ',
      u.LoadState === 'loaded' ? h('span.badge', { class: UNIT_ST(u)[0] }, `${u.ActiveState}/${u.SubState}`) : h('span.muted', '—'),
      u.UnitFileState ? h('span.muted.tiny', ` ${u.UnitFileState}`) : null, u.MainPID && u.MainPID !== '0' ? h('span.mono.tiny', ` PID ${u.MainPID}`) : null))),
    h('div.infra-arrow', '→'),
    h('div.infra-step', h('div.tiny.muted', t('inf.ports')), h('div.row', { style: { gap: '4px', flexWrap: 'wrap' } }, s.ports.map(portBadge))));
}

/** Configuration files; opened only in the shared editor, on the given target. */
export function svcConfigs(s, target) {
  const installed = svcState(s) !== 'not_installed';
  return h('div.small.infra-cfg', h('span.muted', t('inf.config') + ': '), s.configs.map(c => h('span.cfg-path', h('span.mono', c),
    installed ? [h('button.btn.sm.ghost', { title: t('inf.cfg_open_t', { p: c }), onclick: () => openEditorModal(c, { target }) }, icon('eye', 'sm'), t('inf.cfg_open')),
      h('button.btn.sm.ghost', { title: t('inf.cfg_edit') + ': ' + c, onclick: () => openEditorModal(c, { target, edit: true }) }, icon('edit', 'sm'), t('inf.cfg_edit'))] : null)));
}

const RELOAD = new Set(['nginx', 'apache2', 'named', 'smbd']);   // ExecReload defined in the Ubuntu units
/** Install, config check and start/stop/restart buttons; `run` is runAction bound to the page (target + reload). */
export function svcButtons(s, run) {
  const st = svcState(s), installed = st !== 'not_installed';
  const pkg = Object.keys(s.packages)[0];
  const verb = (v, u) => h('button.btn.sm', { onclick: () => run({ action: `service.${v}`, title: `systemctl ${v} ${u}`, iconName: 'server', fixed: { unit: u } }) }, t('inf.' + v));
  return [
    !installed ? h('button.btn.sm.primary', { onclick: () => run({ action: 'package.install', title: `${t('inf.install')}: ${pkg}`, iconName: 'package', fixed: { packages: [pkg] } }) }, icon('package', 'sm'), `${t('inf.install')} ${pkg}`) : null,
    installed && s.check ? h('button.btn.sm', { style: { height: 'auto', minHeight: '28px', whiteSpace: 'normal', textAlign: 'left', flexWrap: 'wrap', maxWidth: '100%' }, onclick: () => run({ action: 'infra.check', title: s.check, iconName: 'check', fixed: { service: s.id }, submitLabel: t('inf.check') }) }, icon('check', 'sm'), t('inf.check'), h('span.mono.tiny.muted', { style: { overflowWrap: 'anywhere', minWidth: 0 } }, ` ${s.check}`)) : null,
    // reload: re-read the configuration without dropping connections (systemctl reload), only where the unit supports it
    ...loadedUnits(s).flatMap(u => u.ActiveState === 'active' ? [RELOAD.has(u.unit) ? verb('reload', u.unit) : null, verb('restart', u.unit), verb('stop', u.unit)] : [verb('start', u.unit)]),
  ];
}
