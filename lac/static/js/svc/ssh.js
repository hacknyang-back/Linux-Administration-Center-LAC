// SSH/SFTP console. "In the file" and "effective" (sshd -T) are two columns: the files are what was written, sshd -T is
// what sshd reads from them. Changes go through the existing guarded actions or the editor, never a direct write.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, clear, loading, sourceLine, fmt } from '../ui.js';
import { listCard, mono, badge, row, warn, deny, wrap } from './common.js';
import { prov } from './prov.js';
import { diagram, serverStage, names } from './flow.js';
import { sshChains } from './relations.js';

addStrings({
  'sshc.user': ['Account', '계정'], 'sshc.settings': ['Settings', '설정 값'], 'sshc.key': ['Keyword', '항목'], 'sshc.file': ['In the files', '파일의 값'], 'sshc.effective': ['Effective (sshd -T)', '유효 값 (sshd -T)'],
  'sshc.default': ['default', '기본값'], 'sshc.differs': ['differs', '다름'], 'sshc.match_note': ['A user is chosen: Match blocks can make the effective value differ from the global one.', '사용자를 지정했습니다. Match 블록 때문에 유효 값이 전역 값과 다를 수 있습니다.'],
  'sshc.file_error': ['A configuration file could not be read: the file column is unknown and the Match list may be incomplete.', '설정 파일을 읽지 못해 파일의 값은 알 수 없고, Match 목록은 완전하지 않을 수 있습니다.'],
  'sshc.listen': ['Listen (effective)', '리스닝 (유효 설정)'], 'sshc.keys': ['Authorized keys', '등록된 공개키'], 'sshc.pick_user': ['Account', '계정'],
  'sshc.show_keys': ['Show keys', '키 보기'], 'sshc.no_keys': ['No authorized_keys entry.', 'authorized_keys 항목이 없습니다.'], 'sshc.fingerprint': ['Fingerprint', '지문'],
  'sshc.comment': ['Comment', '주석'], 'sshc.add_key': ['Add public key', '공개키 추가'], 'sshc.remove_key': ['Remove', '삭제'], 'sshc.pubkey': ['Public key', '공개키'],
  'sshc.logins_now': ['Logged in now (who)', '지금 로그인 (who)'], 'sshc.tcp': ['TCP connections to sshd', 'sshd 의 TCP 연결'], 'sshc.peer': ['Peer', '접속 주소'], 'sshc.local': ['Local', '이 서버'],
  'sshc.no_tcp': ['No established connection on the SSH port.', 'SSH 포트의 연결이 없습니다.'], 'sshc.no_login': ['Nobody is logged in.', '로그인한 사용자가 없습니다.'],
  'sshc.map': ['How a login works on this server', '이 서버의 로그인 구조'], 'sshc.live': ['Connections open now', '지금 열린 연결'],
  'sshc.methods': ['Methods allowed', '허용된 인증 방법'], 'sshc.no_method': ['none', '없음'], 'sshc.root': ['root login: {v}', 'root 로그인: {v}'],
  'sshc.required': ['required: {v}', '필수 조합: {v}'], 'sshc.session': ['Session', '세션'], 'sshc.shell': ['shell / command', '셸 / 명령'],
  'sshc.only_sftp': ['SFTP only', 'SFTP 전용'], 'sshc.match': ['Match block', 'Match 블록'], 'sshc.restrict': ['Restriction', '제한'],
  'sshc.no_port': ['unknown: the port sshd uses was not read (sshd -T needs root), so connections are not listed.', '알 수 없음: sshd 가 쓰는 포트를 읽지 못해(sshd -T 는 root 필요) 연결을 나열하지 않습니다.'],
  'sshc.no_conn': ['No open connection on the SSH port right now.', '지금 SSH 포트에 열린 연결이 없습니다.'], 'sshc.auth_col': ['Authentication (log)', '인증 (로그)'],
  'sshc.sessions': ['Session processes (ps)', '세션 프로세스 (ps)'], 'sshc.kind': ['Kind', '종류'], 'sshc.k.terminal': ['terminal', '터미널'],
  'sshc.k.sftp': ['SFTP (internal-sftp)', 'SFTP (internal-sftp)'], 'sshc.k.no_terminal': ['no terminal (SFTP or a remote command)', '터미널 없음 (SFTP 또는 원격 명령)'],
  'sshc.history': ['Login history', '로그인 기록'], 'sshc.failed': ['Failed logins', '실패한 로그인'], 'sshc.no_history': ['No record.', '기록이 없습니다.'], 'sshc.console': ['on the machine itself', '서버 본체(콘솔)'], 'sshc.from': ['From', '접속 위치'], 'sshc.since': ['Since', '시각'],
});

addStrings({
  'inf.nfs_remove': ['Remove', '삭제'],
  'inf.sftp_set': ['SFTP-only group', 'SFTP 전용 그룹'],
  'inf.sftp_group': ['Group (members: SFTP only)', '그룹 (멤버: SFTP 만 허용)'],
  'inf.sftp_chroot_help': ['%u = user name. The folder and every parent must be root-owned and not group/other-writable (checked below); give the user a writable subfolder, e.g. /srv/sftp/%u/upload.',
    '%u = 사용자 이름. 폴더와 모든 상위 폴더는 root 소유이며 그룹/기타 쓰기 권한이 없어야 합니다(아래에서 검사). 사용자에게는 /srv/sftp/%u/upload 같은 쓰기 가능한 하위 폴더를 주세요.'],
  'inf.ssh_set': ['Change sshd setting', 'sshd 설정 변경'],
  'inf.ssh_key': ['Setting', '설정 항목'],
  'inf.ssh_value': ['Value', '값'],
  'inf.ssh_change': ['Change', '변경'],
  'inf.ssh_reset': ['Reset', '되돌리기'],
  'inf.ssh_value_help': ['Allowed: {v}. Written to /etc/ssh/sshd_config.d/10-lac.conf; the table shows what sshd -T reports afterwards.', '허용 값: {v}. /etc/ssh/sshd_config.d/10-lac.conf 에 기록되며, 표에는 그 뒤 sshd -T 결과가 표시됩니다.'],
  'inf.ssh_desc': ['Effective settings from sshd -T (what sshd really uses: defaults, sshd_config and sshd_config.d — the first value wins) and the Match blocks. ChrootDirectory paths are checked as sshd requires: every component owned by root and not writable by group/others.',
    'sshd -T 의 실제 적용 설정(기본값, sshd_config, sshd_config.d — 먼저 나온 값 우선)과 Match 블록입니다. ChrootDirectory 는 sshd 요구대로 모든 경로가 root 소유이고 그룹/기타 쓰기 불가인지 검사합니다.'],
  'inf.ssh_user': ['Evaluate for user (sshd -T -C user=…)', '사용자 기준 평가 (sshd -T -C user=…)'],
  'inf.match': ['Match blocks', 'Match 블록'],
  'inf.no_match': ['No Match blocks.', 'Match 블록 없음.'],
  'inf.chroot_ok': ['chroot path OK', 'chroot 경로 정상'],
  'inf.sftp_on': ['SFTP subsystem enabled', 'SFTP 서브시스템 사용'],
  'inf.sftp_off': ['No SFTP subsystem', 'SFTP 서브시스템 없음'],
  'inf.files': ['Files read', '읽은 파일'],
  'inf.show': ['Show', '보기'],
});

export const meta = { id: 'ssh', title: ['SSH / SFTP', 'SSH / SFTP'], audit: 'ssh.',
  desc: ['Effective settings next to the files, Match and SFTP jails, keys and logins.', '파일과 비교한 유효 설정, Match·SFTP 제한, 키와 로그인 상태를 봅니다.'] };
export const load = api => api.get('/api/infra/ssh');

const text = v => Array.isArray(v) ? v.join(', ') : v;
const METHODS = [['pubkeyauthentication', 'publickey'], ['passwordauthentication', 'password'], ['kbdinteractiveauthentication', 'keyboard-interactive'],
  ['hostbasedauthentication', 'hostbased'], ['gssapiauthentication', 'gssapi']];

// what the configuration allows: the general path, then one chain per Match block
function configChains(ws, data) {
  const eff = { ...data.effective, ...data.auth_extra }, known = !data.error;
  const on = METHODS.filter(([k]) => text(eff[k]) === 'yes').map(([, n]) => n);
  const required = text(eff.authenticationmethods);
  const sshd = { ...serverStage(ws, 'sshd'), sub: known ? `port ${text(eff.port)}` : t('svc.unknown'), link: 'cfg', tab: 'settings' };
  const out = [[{ label: t('rel.client'), value: 'SSH / SFTP', sub: t('rel.client_sub') }, sshd,
    { label: t('sshc.methods'), kind: 'loaded', tab: 'settings', unknown: !known, value: on.join(', ') || t('sshc.no_method'),
      sub: !known ? null : [t('sshc.root', { v: text(eff.permitrootlogin) }), required && required !== 'any' ? t('sshc.required', { v: required }) : null].filter(Boolean).join(' · ') },
    { label: t('sshc.session'), kind: 'loaded', unknown: !known, value: names([t('sshc.shell'), data.sftp ? 'SFTP' : null].filter(Boolean)) }]];
  for (const b of data.match || []) {
    const s = Object.fromEntries(Object.entries(b.settings).map(([k, v]) => [k.toLowerCase(), v]));
    const sftpOnly = /internal-sftp/.test(s.forcecommand || '');
    const rest = Object.entries(b.settings).filter(([k]) => !['forcecommand', 'chrootdirectory'].includes(k.toLowerCase()));
    const problems = s.chrootdirectory && (data.chroot || {})[s.chrootdirectory];
    out.push([sshd, { label: t('sshc.match'), value: b.criteria, kind: 'config', tab: 'match' },
      { label: t('sshc.session'), kind: 'config', tab: 'match', value: sftpOnly ? t('sshc.only_sftp') : s.forcecommand ? `ForceCommand ${s.forcecommand}` : t('sshc.shell') },
      { label: t('sshc.restrict'), kind: 'config', tab: 'match', value: s.chrootdirectory ? `chroot ${s.chrootdirectory}` : '—',
        sub: [problems ? (problems.length ? problems.join(' · ') : t('inf.chroot_ok')) : null, names(rest.map(([k, v]) => `${k} ${v}`), 2)].filter(Boolean).join(' · ') }]);
  }
  return out;
}

const sessionsList = s => listCard(t('sshc.sessions'), [{ key: 'user', label: t('sshc.user'), render: r => mono(r.user) },
  { key: 'kind', label: t('sshc.kind'), render: r => h('span.small', t('sshc.k.' + r.kind)) }, { key: 'tty', label: 'tty', render: r => mono(r.tty) }],
s.sessions, { empty: t('sshc.no_login'), kind: 'runtime', key: 'n' });

const banners = (data, ws) => [data.error ? ws.blocked(data.error) : null, data.file_error ? warn(t('sshc.file_error'), h('div.small.mono', data.file_error)) : null].filter(Boolean);

function settings(data, ws, user) {
  const choices = data.setting_choices || {}, lac = data.lac_settings || {}, file = data.file_values;
  const byLower = Object.fromEntries(Object.keys(choices).map(k => [k.toLowerCase(), k]));
  const set = key => ws.action({ action: 'ssh.setting_set', title: t('inf.ssh_set'), iconName: 'key', values: { key, value: '' },
    fields: [{ name: 'key', label: t('inf.ssh_key'), type: 'select', options: Object.keys(choices).map(k => ({ value: k, label: k })) },
      { name: 'value', label: t('inf.ssh_value'), required: true, help: t('inf.ssh_value_help', { v: Object.entries(choices).map(([k, c]) => `${k}: ${c.join(c.length === 2 && /^\d+$/.test(c[0]) ? '–' : ' / ')}`).join(' · ') }) }] });
  const rows = data.error ? null : Object.entries(data.effective || {}).map(([k, v]) => ({ key: k, effective: text(v), file: file === null ? null : file[k] }));
  return listCard(t('sshc.settings'), [
    { key: 'key', label: t('sshc.key'), sort: true, render: r => h('b.mono.small', r.key) },
    { key: 'file', label: t('sshc.file'), render: r => file === null ? h('span.muted.small', t('svc.unknown')) : r.file === undefined ? h('span.muted.small', t('sshc.default')) : mono(r.file) },
    { key: 'effective', label: t('sshc.effective'), render: r => row(mono(r.effective),
      (data.differs || []).includes(r.key) ? badge('warn', t('sshc.differs')) : null,
      byLower[r.key] && lac[byLower[r.key]] ? badge('info', `LAC: ${lac[byLower[r.key]]}`) : null) },
    { key: 'ops', label: '', render: r => { const key = byLower[r.key]; return key ? row(h('button.btn.sm', { onclick: () => set(key) }, t('inf.ssh_change')),
      lac[key] ? h('button.btn.sm', { onclick: () => ws.action({ action: 'ssh.setting_reset', title: `${t('inf.ssh_reset')}: ${key}`, iconName: 'key', fixed: { key } }) }, t('inf.ssh_reset')) : null) : null; } }],
  rows, { empty: '—', kind: 'loaded', key: 'key', search: ['key', 'effective'] });
}

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    el.append(...banners(data, ws));
    const eff = data.effective || {}, known = !data.error;
    const live = h('div.stack', { style: { gap: '10px' } }, loading());
    el.append(card(t('sshc.map'), diagram(ws, configChains(ws, data)), { actions: [prov('loaded')] }),
      card(t('sshc.live'), live, { actions: [prov('runtime')] }));
    ws.get('/api/infra/ssh/sessions').then(s => {
      clear(live, s.tcp === null ? h('div.muted.small', t(s.ports ? 'svc.unknown' : 'sshc.no_port')) : s.tcp.length ? diagram(ws, sshChains(s.tcp, s.records_read)) : h('div.muted.small', t('sshc.no_conn')),
        s.sessions?.length ? sessionsList(s) : null, sourceLine(s._source));
    }).catch(e => clear(live, deny(String(e.detail || e))));
    el.append(card('SSH', kv([[t('sshc.listen'), known ? mono(text(eff.listenaddress)) : t('svc.unknown')], ['port', known ? mono(text(eff.port)) : t('svc.unknown')],
      ['SFTP', known ? badge(data.sftp ? 'ok' : '', t(data.sftp ? 'inf.sftp_on' : 'inf.sftp_off')) : t('svc.unknown')], [t('inf.match'), data.file_error ? t('svc.unknown') : String(data.match.length)],
      [t('inf.files'), mono(data.files.join(', '))]]), { actions: [prov('loaded')] }), h('p.small.muted', t('inf.ssh_desc')));
  } },
  { id: 'settings', label: ['Effective settings', '유효 설정'], icon: 'sliders', render(el, data, ws) {
    const out = h('div.stack', { style: { gap: '10px' } });
    const user = h('input.input', { value: ws.params.user || '', placeholder: 'username', 'aria-label': t('inf.ssh_user'), style: { width: '160px', maxWidth: '100%' } });
    const paint = (d, name) => clear(out, ...banners(d, ws), name ? h('p.small.muted', t('sshc.match_note')) : null, settings(d, ws, name), sourceLine(d._source));
    let asked = 0;
    const show = async () => {
      const name = user.value.trim(), my = ++asked;
      ws.setParams({ user: name });
      if (!name) return paint(data, '');
      clear(out, loading());
      try {
        const d = await ws.get('/api/infra/ssh', { user: name });
        if (my === asked) paint(d, name);
      } catch (e) { if (my === asked) clear(out, deny(String(e.detail || e))); }
    };
    el.append(row(h('span.small', t('inf.ssh_user')), user, h('button.btn.sm', { onclick: show }, t('inf.show'))), out);
    if (ws.params.user) show(); else paint(data, '');
  } },
  { id: 'match', label: ['Match and SFTP', 'Match·SFTP'], icon: 'folder', render(el, data, ws) {
    el.append(...banners(data, ws));
    const chroot = p => { const probs = (data.chroot || {})[p]; if (!probs) return null;
      return probs.length ? deny(probs.map(x => h('div.mono.small', x))) : badge('ok', t('inf.chroot_ok')); };
    const jail = () => ws.action({ action: 'ssh.sftp_jail_set', title: t('inf.sftp_set'), iconName: 'key', values: { group: 'sftpusers', chroot: '/srv/sftp/%u' },
      fields: [{ name: 'group', label: t('inf.sftp_group'), required: true }, { name: 'chroot', label: 'ChrootDirectory', full: true, help: t('inf.sftp_chroot_help') }] });
    el.append(card(t('inf.match'), h('div.stack', { style: { gap: '12px' } }, data.match.length ? data.match.map(b => {
      const g = (b.criteria.match(/^Group (\S+)$/) || [])[1];
      return h('div.vol-raid', row(h('div.mono.small', h('b', 'Match '), b.criteria), g && (data.lac || {})[g] ? [badge('info', 'LAC'),
        h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'ssh.sftp_jail_remove', title: `${t('inf.nfs_remove')}: Match Group ${g}`, iconName: 'x', fixed: { group: g } }) }, t('inf.nfs_remove'))] : null),
        Object.entries(b.settings).map(([k, v]) => h('div', h('span.mono.small', { style: wrap }, `  ${k} ${v}`), k === 'ChrootDirectory' ? chroot(v) : null)));
    }) : h('div.muted.small', t(data.file_error ? 'svc.unknown' : 'inf.no_match'))), { actions: [prov('config'), h('button.btn.sm.primary', { onclick: jail }, icon('plus', 'sm'), t('inf.sftp_set'))] }));
    const c = data.effective?.chrootdirectory;
    if (c && c !== 'none') el.append(row(mono(`ChrootDirectory ${c}`), chroot(c)));
  } },
  { id: 'keys', label: ['Keys', '키'], icon: 'key', render(el, data, ws) {
    const out = h('div');
    const select = h('select.input', { 'aria-label': t('sshc.pick_user'), style: { maxWidth: '100%' } });
    let asked = 0;
    const show = async () => {
      const name = select.value, my = ++asked;
      if (!name) return void clear(out);
      ws.setParams({ account: name });
      clear(out, loading());
      try {
        const s = await ws.get(`/api/users/${encodeURIComponent(name)}/keys`);
        if (my !== asked) return;
        if (s.status !== 'success') return void clear(out, ws.blocked({ status: s.status, message: s.message }));
        const add = () => ws.action({ action: 'sshkey.add', title: `${t('sshc.add_key')}: ${name}`, iconName: 'key', fixed: { user: name },
          fields: [{ name: 'key', label: t('sshc.pubkey'), required: true, full: true }] });
        clear(out, listCard(`${t('sshc.keys')}: ${name}`, [
          { key: 'type', label: 'type', render: k => mono(k.type) }, { key: 'fingerprint', label: t('sshc.fingerprint'), render: k => mono(k.fingerprint) },
          { key: 'comment', label: t('sshc.comment'), render: k => mono(k.comment) },
          { key: 'ops', label: '', render: k => row(k.lac ? badge('info', 'LAC') : h('span.tiny.muted', t('inf.nfs_manual')),
            k.lac ? h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'sshkey.remove', title: `${t('sshc.remove_key')}: ${name}`, iconName: 'trash', fixed: { user: name, fingerprint: k.fingerprint } }) }, t('sshc.remove_key')) : null) }],
        s.keys, { empty: t('sshc.no_keys'), key: 'n', actions: [h('button.btn.sm.primary', { onclick: add }, icon('plus', 'sm'), t('sshc.add_key'))] }), sourceLine(s._source));
      } catch (e) { if (my === asked) clear(out, deny(String(e.detail || e))); }
    };
    select.onchange = show;
    el.append(row(h('span.small', t('sshc.pick_user')), select), out);
    ws.get('/api/users').then(d => {
      const names = (d.users || d.rows || []).filter(u => !u.system || u.name === 'root').map(u => u.name);
      clear(select, h('option', { value: '' }, '—'), ...names.map(n => h('option', { value: n, selected: n === ws.params.account ? '' : null }, n)));
      show();
    }).catch(e => clear(out, deny(String(e.detail || e))));
  } },
  { id: 'logins', label: ['Logins and sessions', '로그인·세션'], icon: 'history', render(el, data, ws) {
    const out = h('div.stack', { style: { gap: '10px' } }, loading());
    el.append(out);
    Promise.all([ws.get('/api/infra/ssh/sessions'), ws.get('/api/logs/logins', { n: 50 })]).then(([s, l]) => {
      // wtmp also records boots ('reboot … system boot'): not logins. A login on the machine itself has no peer address (last -i prints 0.0.0.0).
      const hist = (title, rows) => listCard(title, [
        { key: 'user', label: t('sshc.user'), render: r => mono(r.user) }, { key: 'host', label: t('sshc.from'), render: r => !r.host || r.host === '0.0.0.0' ? h('span.small.muted', t('sshc.console')) : mono(r.host) },
        { key: 'tty', label: 'tty', render: r => mono(r.tty) }, { key: 'start', label: t('sshc.since'), render: r => mono(r.start || r.time || r.when) }],
      rows.filter(r => r.kind !== 'boot'), { empty: t('sshc.no_history'), kind: 'history', key: 'n' });
      clear(out,
        listCard(t('sshc.logins_now'), [{ key: 'user', label: t('sshc.user'), render: r => mono(r.user) }, { key: 'tty', label: 'tty', render: r => mono(r.tty) },
          { key: 'from', label: t('sshc.from'), render: r => mono(r.from) }, { key: 'since', label: t('sshc.since'), render: r => mono(r.since) }],
        s.logins, { empty: t('sshc.no_login'), kind: 'runtime', key: 'n' }),
        listCard(t('sshc.tcp'), [{ key: 'peer', label: t('sshc.peer'), render: r => mono(r.peer) }, { key: 'local', label: t('sshc.local'), render: r => mono(r.local) },
          { key: 'auth', label: t('sshc.auth_col'), render: r => r.auth ? mono(`${r.auth.user} · ${r.auth.method}`) : h('span.muted.small', t(s.records_read ? 'rel.no_record' : 'rel.records_unread')) }],
          s.tcp, { empty: t('sshc.no_tcp'), kind: 'runtime', key: 'n' }),
        sessionsList(s),
        l.last_status?.status === 'failed' ? ws.blocked(l.last_status) : hist(t('sshc.history'), l.last.rows),
        l.failed_status.status === 'success' ? hist(t('sshc.failed'), l.failed.rows) : ws.blocked(l.failed_status),
        sourceLine([...s._source, ...l._source]));
    }).catch(e => clear(out, deny(String(e.detail || e))));
  } },
];
