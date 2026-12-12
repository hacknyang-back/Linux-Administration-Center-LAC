// Infrastructure services: per service the real chain package → systemd unit → processes → listening ports, read on the
// selected server. A port is green only when a process of that unit owns the socket (ss -p as root); a port held by
// another program is shown with that program's name. The config check runs the program's own checker (sshd -t, nginx -t…).
import { api, getTarget } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, pageHead, card, loading, sourceLine } from '../ui.js';
import { runAction } from '../actions.js';
import { svcState, svcBadge, svcChain, svcConfigs, svcButtons, loadedUnits } from '../svc/summary.js';
import { CONSOLES } from '../svc/catalog.js';

addStrings({
  'inf.desc': ['Network services on the selected server, read live: package (dpkg-query) → systemd unit (systemctl show) → processes → listening ports (ss -p as root). A port counts as the service\'s only when one of the unit\'s processes owns the socket.',
    '선택한 서버의 네트워크 서비스를 실시간으로 읽습니다: 패키지(dpkg-query) → systemd 유닛(systemctl show) → 프로세스 → LISTEN 포트(root 로 ss -p). 유닛의 프로세스가 소켓을 가진 경우에만 그 서비스의 포트로 봅니다.'],
   'inf.nfs_remove': ['Remove', '삭제'],  
  'inf.time': ['Time synchronisation', '시간 동기화'], 'inf.time_desc': ['Read live: timedatectl show, and for chrony chronyc -N sources / tracking (state * = selected, reach = last 8 polls), for systemd-timesyncd timedatectl timesync-status. Upstream sources → this server → clients it serves (chrony allow, 123/udp).',
    '실시간 조회: timedatectl show, chrony 는 chronyc -N sources / tracking (상태 * = 선택됨, reach = 최근 8번 폴링), systemd-timesyncd 는 timedatectl timesync-status. 상위 소스 → 이 서버 → 이 서버가 시간을 주는 클라이언트(chrony allow, 123/udp).'],
  'inf.time_synced': ['synchronised', '동기화됨'], 'inf.time_not_synced': ['not synchronised', '동기화 안 됨'], 'inf.time_none': ['no NTP service', 'NTP 서비스 없음'],
  'inf.time_up': ['Upstream sources', '상위 소스'], 'inf.time_me': ['This server', '이 서버'], 'inf.time_clients': ['Serves clients', '클라이언트에 제공'],
  'inf.time_client_only': ['client only (timesyncd cannot serve time)', '클라이언트 전용 (timesyncd 는 시간 제공 불가)'], 'inf.time_src_add': ['Add NTP source', 'NTP 소스 추가'],
  'inf.time_host': ['NTP server (host or IP)', 'NTP 서버 (호스트 또는 IP)'], 'inf.time_allow_add': ['Serve a network', '네트워크에 시간 제공'], 'inf.time_net': ['Network (e.g. 192.168.111.0/24)', '네트워크 (예: 192.168.111.0/24)'],
  'inf.time_install_chrony': ['Install chrony (replaces timesyncd)', 'chrony 설치 (timesyncd 대체)'],
  'inf.sftp_set': ['SFTP-only group', 'SFTP 전용 그룹'], 'inf.sftp_group': ['Group (members: SFTP only)', '그룹 (멤버: SFTP 만 허용)'],
  'inf.sftp_chroot_help': ['%u = user name. The folder and every parent must be root-owned and not group/other-writable (checked below); give the user a writable subfolder, e.g. /srv/sftp/%u/upload.',
    '%u = 사용자 이름. 폴더와 모든 상위 폴더는 root 소유이며 그룹/기타 쓰기 권한이 없어야 합니다(아래에서 검사). 사용자에게는 /srv/sftp/%u/upload 같은 쓰기 가능한 하위 폴더를 주세요.'],
  'inf.ssh_set': ['Change sshd setting', 'sshd 설정 변경'], 'inf.ssh_key': ['Setting', '설정 항목'], 'inf.ssh_value': ['Value', '값'],
  'inf.ssh_change': ['Change', '변경'], 'inf.ssh_reset': ['Reset', '되돌리기'],
  'inf.ssh_value_help': ['Allowed: {v}. Written to /etc/ssh/sshd_config.d/10-lac.conf; the table shows what sshd -T reports afterwards.', '허용 값: {v}. /etc/ssh/sshd_config.d/10-lac.conf 에 기록되며, 표에는 그 뒤 sshd -T 결과가 표시됩니다.'],
  'inf.ssh': ['SSH / SFTP details', 'SSH / SFTP 상세'], 'inf.ssh_desc': ['Effective settings from sshd -T (what sshd really uses: defaults, sshd_config and sshd_config.d — the first value wins) and the Match blocks. ChrootDirectory paths are checked as sshd requires: every component owned by root and not writable by group/others.',
    'sshd -T 의 실제 적용 설정(기본값, sshd_config, sshd_config.d — 먼저 나온 값 우선)과 Match 블록입니다. ChrootDirectory 는 sshd 요구대로 모든 경로가 root 소유이고 그룹/기타 쓰기 불가인지 검사합니다.'],
  'inf.ssh_user': ['Evaluate for user (sshd -T -C user=…)', '사용자 기준 평가 (sshd -T -C user=…)'], 'inf.match': ['Match blocks', 'Match 블록'], 'inf.no_match': ['No Match blocks.', 'Match 블록 없음.'],
  'inf.chroot_ok': ['chroot path OK', 'chroot 경로 정상'], 'inf.sftp_on': ['SFTP subsystem enabled', 'SFTP 서브시스템 사용'], 'inf.sftp_off': ['No SFTP subsystem', 'SFTP 서브시스템 없음'],
  'inf.files': ['Files read', '읽은 파일'], 'inf.show': ['Show', '보기'],
});


export async function render(root, ctx) {
  const body = h('div', loading());
  const sshBox = h('div', { style: { marginTop: '16px' } });
  root.append(pageHead('database', t('nav.infra'), t('inf.desc'), [h('button.btn', { onclick: load }, icon('refresh', 'sm'), t('refresh'))]), body, sshBox);

  async function load() {
    clear(body, loading());
    const d = await api.get('/api/infra');
    clear(body, h('div.stack', { style: { gap: '14px' } },
      d.owners_known ? null : h('div.guard.warn', icon('alert'), h('div', t('inf.owners_unknown'))),
      h('div.infra-grid', d.services.map(svcCard)), sourceLine(d._source)));
    // deep link from the live topology: #/infra?svc=nginx scrolls to that service and marks it
    const want = ctx.params.svc && body.querySelector(`.svc-${CSS.escape(ctx.params.svc)}`);
    if (want) { want.classList.add('flash'); want.scrollIntoView({ block: 'center' }); ctx.params.svc = null; }
  }

  function svcCard(s) {
    const installed = svcState(s) !== 'not_installed';
    const [cls, key] = svcBadge(s);
    const units = loadedUnits(s);
    const run = opts => runAction(opts).then(load);
    return card(h('span', s.title), h('div.stack', { style: { gap: '8px' } },
      svcChain(s), svcConfigs(s, getTarget()),
      h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } },
        CONSOLES.includes(s.id) ? h('a.btn.sm.primary', { href: `#/svc/${s.id}` }, icon('arrowright', 'sm'), t('svc.console')) : null,
        svcButtons(s, run),
        units.length ? h('a.btn.sm', { href: `#/logs?unit=${units[0].unit}.service` }, icon('logs', 'sm'), t('inf.logs')) : null,
        s.id === 'ssh' && installed ? h('button.btn.sm', { onclick: () => ssh('') }, icon('key', 'sm'), t('inf.ssh')) : null,
        s.id === 'time' ? h('button.btn.sm', { onclick: time }, icon('clock', 'sm'), t('inf.time')) : null)),
      { iconName: 'server', actions: [h('span.badge', { class: cls }, t(key))], cls: `svc-${s.id}` });
  }

  async function time() {
    clear(sshBox, loading());
    const d = await api.get('/api/infra/time');
    const ms = x => `${(x * 1000).toFixed(3)} ms`;
    const sync = d.show.NTPSynchronized === 'yes';
    const lacSrc = new Set(d.lac_sources || []), lacAllow = new Set(d.lac_allow || []);
    const reachBits = r => h('span.mono.tiny', { title: `reach ${r.toString(8)} (octal): last 8 polls` }, r.toString(2).padStart(8, '0').replace(/1/g, '●').replace(/0/g, '○'));
    const upstream = d.daemon === 'chrony' ? (d.sources || []).map(x => h('div.small', h('span.badge', { class: x.state === '*' ? 'ok' : x.state === '?' || x.state === 'x' ? 'err' : '' }, `${x.state} ${x.state_text}`), ' ',
        h('b.mono', x.name), h('span.muted.tiny', ` stratum ${x.stratum} · `), reachBits(x.reach), h('span.mono.tiny', ` ${ms(x.offset)}`),
        lacSrc.has(x.name) ? h('button.btn.sm.ghost', { title: t('inf.nfs_remove'), onclick: () => runAction({ action: 'time.source_remove', title: `${t('inf.nfs_remove')}: ${x.name}`, iconName: 'x', fixed: { host: x.name } }).then(time) }, '×') : null))
      : d.timesync ? [h('div.small', h('b.mono', d.timesync.Server || '—'), h('span.muted.tiny', ` stratum ${d.timesync.Stratum || '?'} · poll ${d.timesync['Poll interval'] || '?'}`))] : [h('span.muted.small', '—')];
    const me = d.daemon === 'chrony' && d.tracking ? [h('div.mono.small', `stratum ${d.tracking.stratum}`), h('div.mono.small', `offset ${ms(d.tracking.system_offset)}`), h('div.mono.tiny.muted', `ref ${d.tracking.ref_name} · ${d.tracking.leap}`)]
      : d.timesync ? [h('div.mono.small', `offset ${d.timesync.Offset || '?'}`), h('div.mono.tiny.muted', `delay ${d.timesync.Delay || '?'}`)] : [h('span.muted.small', '—')];
    const clients = d.daemon === 'chrony' ? [h('span.badge', { class: d.port123 ? 'ok' : '' }, d.port123 ? '123/udp open' : '123/udp closed'),
      ...(d.allow || []).map(n => h('div.small', h('span.mono', `allow ${n}`), lacAllow.has(n) ? h('button.btn.sm.ghost', { onclick: () => runAction({ action: 'time.allow_remove', title: `${t('inf.nfs_remove')}: allow ${n}`, iconName: 'x', fixed: { network: n } }).then(time) }, '×') : null))]
      : [h('span.muted.small', t('inf.time_client_only'))];
    clear(sshBox, card(t('inf.time'), h('div.stack', { style: { gap: '10px' } },
      h('p.small.muted', t('inf.time_desc')),
      h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } },
        h('span.badge', { class: sync ? 'ok' : 'warn' }, sync ? t('inf.time_synced') : t('inf.time_not_synced')), h('span.mono.small', d.show.TimeUSec || ''), h('span.muted.small', d.show.Timezone || ''),
        h('span.badge', d.daemon || t('inf.time_none')), h('span.muted.small', `NTP=${d.show.NTP || '?'}`)),
      h('div.infra-chain',
        h('div.infra-step', h('div.tiny.muted', t('inf.time_up')), upstream),
        h('div.infra-arrow', '→'),
        h('div.infra-step', h('div.tiny.muted', t('inf.time_me')), me),
        h('div.infra-arrow', '→'),
        h('div.infra-step', h('div.tiny.muted', t('inf.time_clients')), clients)),
      h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } },
        d.show.CanNTP !== 'yes' ? null : h('button.btn.sm', { onclick: () => runAction({ action: 'time.set_ntp', title: `timedatectl set-ntp ${d.show.NTP === 'yes' ? 'false' : 'true'}`, iconName: 'clock', fixed: { enabled: d.show.NTP !== 'yes' } }).then(time) }, `set-ntp ${d.show.NTP === 'yes' ? 'false' : 'true'}`),
        d.chrony_installed ? h('button.btn.sm', { onclick: () => runAction({ action: 'time.source_add', title: t('inf.time_src_add'), iconName: 'plus', values: { host: '', kind: 'server', iburst: true },
          fields: [{ name: 'host', label: t('inf.time_host'), required: true }, { name: 'kind', label: 'server / pool', type: 'select', options: ['server', 'pool'].map(x => ({ value: x, label: x })) }, { name: 'iburst', label: 'iburst', type: 'checkbox' }] }).then(time) }, icon('plus', 'sm'), t('inf.time_src_add')) : null,
        d.chrony_installed ? h('button.btn.sm', { onclick: () => runAction({ action: 'time.allow_add', title: t('inf.time_allow_add'), iconName: 'plus', values: { network: '' },
          fields: [{ name: 'network', label: t('inf.time_net'), required: true }] }).then(time) }, icon('plus', 'sm'), t('inf.time_allow_add')) : h('button.btn.sm', { onclick: () => runAction({ action: 'package.install', title: 'chrony', iconName: 'package', fixed: { packages: ['chrony'] } }).then(time) }, icon('package', 'sm'), t('inf.time_install_chrony'))),
      sourceLine(d._source)), { iconName: 'clock' }));
    sshBox.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  async function ssh(user) {
    clear(sshBox, loading());
    const d = await api.get('/api/infra/ssh', user ? { user } : {});
    const userIn = h('input.input', { value: user, placeholder: 'username', style: { width: '160px' } });
    const eff = d.effective || {};
    const lacSet = d.lac_settings || {}, choices = d.setting_choices || {};
    const byLower = Object.fromEntries(Object.keys(choices).map(k => [k.toLowerCase(), k]));
    const setForm = key => runAction({ action: 'ssh.setting_set', title: t('inf.ssh_set'), iconName: 'key', values: { key: key || 'PasswordAuthentication', value: '' },
      fields: [{ name: 'key', label: t('inf.ssh_key'), type: 'select', options: Object.keys(choices).map(k => ({ value: k, label: k })) },
        { name: 'value', label: t('inf.ssh_value'), required: true, help: t('inf.ssh_value_help', { v: Object.entries(choices).map(([k, c]) => `${k}: ${c.join(c.length === 2 && /^\d+$/.test(c[0]) ? '–' : ' / ')}`).join(' · ') }) }] }).then(() => ssh(userIn.value.trim()));
    const rows = Object.entries(eff).map(([k, v]) => { const key = byLower[k];
      return h('tr', h('td.mono', k), h('td', h('div.row', { style: { gap: '6px', alignItems: 'center', flexWrap: 'wrap' } },
        h('span.mono', { style: { flex: '1 1 auto' } }, Array.isArray(v) ? v.join(', ') : v), key && lacSet[key] ? h('span.badge.info', `LAC: ${lacSet[key]}`) : null,
          key ? h('button.btn.ghost.sm', { onclick: () => setForm(key) }, t('inf.ssh_change')) : null,
          key && lacSet[key] ? h('button.btn.ghost.sm', { onclick: () => runAction({ action: 'ssh.setting_reset', title: `${t('inf.ssh_reset')}: ${key}`, iconName: 'key', fixed: { key } }).then(() => ssh(userIn.value.trim())) }, t('inf.ssh_reset')) : null))); });
    const chroot = p => { const probs = (d.chroot || {})[p]; if (!probs) return null;
      return probs.length ? h('div.guard.deny', icon('alert'), h('div', probs.map(x => h('div.mono.small', x)))) : h('span.badge.ok', t('inf.chroot_ok')); };
    clear(sshBox, card(t('inf.ssh'), h('div.stack', { style: { gap: '10px' } },
      h('p.small.muted', t('inf.ssh_desc')),
      d.error ? h('div.guard.deny', icon('alert'), h('div', `${d.error.status}: ${d.error.message || ''}`)) : null,
      h('div.row', { style: { gap: '8px', alignItems: 'center' } }, h('span.small', t('inf.ssh_user')), userIn, h('button.btn.sm', { onclick: () => ssh(userIn.value.trim()) }, t('inf.show')),
        h('span.badge', { class: d.sftp ? 'ok' : '' }, t(d.sftp ? 'inf.sftp_on' : 'inf.sftp_off'))),
      h('table.acl', h('tbody', rows)),
      eff.chrootdirectory && eff.chrootdirectory !== 'none' ? h('div.row', { style: { gap: '8px' } }, h('span.mono.small', `ChrootDirectory ${eff.chrootdirectory}`), chroot(eff.chrootdirectory)) : null,
      h('div.row', { style: { gap: '8px', alignItems: 'center' } }, h('div.vol-h', t('inf.match')), h('div', { style: { flex: 1 } }),
        h('button.btn.sm.primary', { onclick: () => runAction({ action: 'ssh.sftp_jail_set', title: t('inf.sftp_set'), iconName: 'key',
          values: { group: 'sftpusers', chroot: '/srv/sftp/%u' }, fields: [{ name: 'group', label: t('inf.sftp_group'), required: true },
            { name: 'chroot', label: 'ChrootDirectory', full: true, help: t('inf.sftp_chroot_help') }] }).then(() => ssh(userIn.value.trim())) }, icon('plus', 'sm'), t('inf.sftp_set'))),
      d.match.length ? d.match.map(b => h('div.vol-raid', h('div.row', { style: { gap: '8px', alignItems: 'center' } }, h('div.mono.small', h('b', 'Match '), b.criteria),
          (() => { const g = (b.criteria.match(/^Group (\S+)$/) || [])[1]; return g && (d.lac || {})[g] ? [h('span.badge.info', 'LAC'), h('div', { style: { flex: 1 } }),
            h('button.btn.sm.danger', { onclick: () => runAction({ action: 'ssh.sftp_jail_remove', title: `${t('inf.nfs_remove')}: Match Group ${g}`, iconName: 'x', fixed: { group: g } }).then(() => ssh(userIn.value.trim())) }, t('inf.nfs_remove'))] : null; })()),
        Object.entries(b.settings).map(([k, v]) => h('div.row', { style: { gap: '8px' } }, h('span.mono.small', `  ${k} ${v}`), k === 'ChrootDirectory' ? chroot(v) : null)))) : h('div.muted.small', t('inf.no_match')),
      h('div.tiny.muted', t('inf.files'), ': ', d.files.join(', ')), sourceLine(d._source)), { iconName: 'key' }));
    sshBox.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  await load();
  return { refresh: load };
}
