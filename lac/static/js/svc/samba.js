// Samba console. Shares are the effective configuration (testparm -s); who is connected and which files are open come
// from smbstatus. "Allowed users" and "connected now" are different things and are never mixed.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, clear, loading, sourceLine } from '../ui.js';
import { listCard, mono, badge, row, warn, deny, wrap } from './common.js';
import { prov } from './prov.js';

addStrings({
  'smb.conf_open': ['Open smb.conf [{s}]', 'smb.conf [{s}] 열기'],
  'smb.shares': ['Shares (effective configuration)', '공유 (적용 설정)'], 'smb.no_shares': ['No share.', '공유가 없습니다.'],
  'smb.conf_error': ['testparm could not read the configuration, so the shares are unknown.', 'testparm 이 설정을 읽지 못해 공유를 알 수 없습니다.'],
  'smb.allowed': ['Allowed users (configured)', '허용 사용자 (설정)'], 'smb.path_perm': ['Linux permissions of the directory', '디렉터리의 리눅스 권한'],
  'smb.open_files_page': ['Open in Files and permissions', '파일과 권한에서 열기'], 'smb.no_path': ['This share has no path.', '경로가 없는 공유입니다.'],
  'smb.sessions': ['Sessions now (connected)', '지금 세션 (접속 중인 연결)'], 'smb.no_sessions': ['smbstatus reports no session.', 'smbstatus 에 세션이 없습니다.'],
  'smb.tree': ['Connected shares', '연결된 공유'], 'smb.locks': ['Open files', '열린 파일'], 'smb.no_locks': ['smbstatus reports no open file.', 'smbstatus 에 열린 파일이 없습니다.'],
  'smb.raw': ['row in a format LAC does not parse', 'LAC 가 해석하지 못하는 형식의 행'], 'smb.machine': ['Client', '클라이언트'], 'smb.user': ['User', '사용자'],
  'smb.protocol': ['Protocol', '프로토콜'], 'smb.no_users': ['No Samba user.', 'Samba 사용자가 없습니다.'],
});

addStrings({
  'inf.smb': ['Samba shares & users', 'Samba 공유와 사용자'],
  'inf.smb_desc': ['Shares are read from testparm -s (the effective smb.conf with defaults); LAC writes only its own [share] blocks, checked with testparm before the file is replaced. Samba users have their own password database (pdbedit -L); open connections come from smbstatus -S.',
    '공유는 testparm -s(기본값이 합쳐진 실제 smb.conf)에서 읽습니다. LAC 는 자기 [공유] 블록만 쓰며 파일을 바꾸기 전에 testparm 으로 검사합니다. Samba 사용자는 별도 비밀번호 DB(pdbedit -L), 열린 연결은 smbstatus -S 입니다.'],
  'inf.smb_add': ['Add share', '공유 추가'],
  'inf.smb_name': ['Share name', '공유 이름'],
  'inf.smb_valid': ['Allowed users / @groups (empty = any Samba user)', '허용 사용자 / @그룹 (비우면 모든 Samba 사용자)'],
  'inf.smb_writable': ['Writable', '쓰기 허용'],
  'inf.smb_any': ['any Samba user', '모든 Samba 사용자'],
  'inf.smb_users': ['Samba users (pdbedit -L)', 'Samba 사용자 (pdbedit -L)'],
  'inf.smb_user_add': ['Add Samba user', 'Samba 사용자 추가'],
  'inf.smb_linux_user': ['Existing Linux user', '기존 Linux 사용자'],
  'inf.smb_pw': ['Samba password', 'Samba 비밀번호'],
});

export const meta = { id: 'samba', title: ['Samba (SMB)', 'Samba (SMB)'], audit: 'samba.',
  desc: ['Shares, Samba users, connected sessions and open files.', '공유, Samba 사용자, 접속 세션과 열린 파일을 봅니다.'] };
export const load = api => api.get('/api/infra/samba');

const yes = v => /^(yes|true|1)$/i.test(v || '');
const raw = r => h('div', h('div.mono.tiny', { style: wrap }, r.raw), h('div.tiny.muted', t('smb.raw')));

const SMB_CONF = '/etc/samba/smb.conf';
function banners(data, ws) {
  return [data.conf_error ? deny(t('smb.conf_error'), h('div.small.mono', data.conf_error)) : null, data.error ? ws.blocked(data.error) : null].filter(Boolean);
}

async function shareDetail(ws, sh) {
  const box = h('div', loading());
  ws.detail(`[${sh.name}]`, h('div.stack', { style: { gap: '10px' } },
    kv(Object.entries(sh).filter(([k]) => !['name', 'n'].includes(k)).map(([k, v]) => [k, mono(v)])),
    h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } },     // the share is a section of smb.conf: open it in the shared editor
      h('button.btn.sm', { onclick: () => ws.openFile(SMB_CONF) }, icon('eye', 'sm'), t('smb.conf_open', { s: sh.name })),
      h('button.btn.sm', { onclick: () => ws.openFile(SMB_CONF, true) }, icon('edit', 'sm'), t('inf.cfg_edit'))),
    h('b.small', t('smb.path_perm')), box));
  if (!sh.path) return void clear(box, h('div.muted.small', t('smb.no_path')));
  try {
    const d = await ws.get('/api/files/detail', { path: sh.path });
    clear(box, h('div.stack', { style: { gap: '8px' } }, h('pre.code.plain.small', [d.ls_output, d.acl].filter(Boolean).join('\n\n')),
      h('a.btn.sm', { href: `#/permissions?path=${encodeURIComponent(sh.path)}` }, icon('folder', 'sm'), t('smb.open_files_page')),
      sourceLine(d._source || [`ls -ld -- ${sh.path}`, `getfacl -p -- ${sh.path}`])));
  } catch (e) {
    clear(box, warn(String(e.detail || e)));
  }
}

const addShare = ws => ws.action({ action: 'samba.share_add', title: t('inf.smb_add'), iconName: 'folder',
  values: { name: 'lac-test-share', path: '/srv/lac-test-share', writable: true, browseable: true, guest: false, valid_users: [], comment: '' },
  fields: [{ name: 'name', label: t('inf.smb_name'), required: true }, { name: 'path', label: t('inf.nfs_path'), required: true },
    { name: 'valid_users', label: t('inf.smb_valid'), type: 'list', full: true }, { name: 'writable', label: t('inf.smb_writable'), type: 'checkbox' },
    { name: 'browseable', label: 'browseable', type: 'checkbox' }, { name: 'guest', label: 'guest ok', type: 'checkbox' }, { name: 'comment', label: 'comment', full: true }] });

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    el.append(...banners(data, ws));
    const n = x => x === null ? t('svc.unknown') : String(x.length);
    el.append(card(t('inf.smb'), kv([
      ['server role', mono(data.global['server role'])], ['workgroup', mono(data.global.workgroup)], [t('smb.shares'), n(data.shares)],
      [t('inf.smb_users'), n(data.users)], [t('smb.sessions'), ws.running() ? n(data.sessions) : ws.notRunning()], [t('smb.locks'), ws.running() ? n(data.locks) : ws.notRunning()]]),
    { actions: [prov('loaded')] }), h('p.small.muted', t('inf.smb_desc')));
  } },
  { id: 'shares', label: ['Shares', '공유'], icon: 'folder', render(el, data, ws) {
    el.append(...banners(data, ws));
    const lac = new Set(data.lac);
    el.append(listCard(t('smb.shares'), [
      { key: 'name', label: t('inf.smb_name'), sort: true, render: r => row(h('b.mono', `[${r.name}]`), lac.has(r.name) ? badge('info', 'LAC') : h('span.tiny.muted', t('inf.nfs_manual'))) },
      { key: 'path', label: t('inf.nfs_path'), render: r => mono(r.path) },
      { key: 'mode', label: 'read only', render: r => row(badge(yes(r['read only'] ?? 'yes') ? '' : 'warn', yes(r['read only'] ?? 'yes') ? 'read only' : 'writable'), yes(r['guest ok']) ? badge('warn', 'guest ok') : null,
        r.browseable && !yes(r.browseable) ? badge('', 'hidden') : null) },
      { key: 'valid', label: t('smb.allowed'), render: r => mono(r['valid users'] || t('inf.smb_any')) },
      { key: 'ops', label: '', render: r => lac.has(r.name) ? h('button.btn.sm.danger', { onclick: e => { e.stopPropagation(); ws.action({ action: 'samba.share_remove', title: `${t('inf.nfs_remove')}: ${r.name}`, iconName: 'x', fixed: { name: r.name } }); } }, t('inf.nfs_remove')) : null }],
    data.shares, { empty: t('smb.no_shares'), kind: 'loaded', onRow: r => shareDetail(ws, r),
      actions: [h('button.btn.sm.primary', { onclick: () => addShare(ws) }, icon('plus', 'sm'), t('inf.smb_add'))] }));
  } },
  { id: 'users', label: ['Users', '사용자'], icon: 'user', render(el, data, ws) {
    el.append(...banners(data, ws));
    el.append(listCard(t('inf.smb_users'), [
      { key: 'name', label: t('smb.user'), sort: true, render: r => h('b.mono', r.name) },
      { key: 'ops', label: '', render: r => h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'samba.user_remove', title: `smbpasswd -x ${r.name}`, iconName: 'x', fixed: { username: r.name } }) }, 'smbpasswd -x') }],
    data.users && data.users.map(name => ({ name })), { empty: t('smb.no_users'), kind: 'runtime',
      actions: [h('button.btn.sm.primary', { onclick: () => ws.action({ action: 'samba.user_add', title: t('inf.smb_user_add'), iconName: 'user',
        fields: [{ name: 'username', label: t('inf.smb_linux_user'), required: true }, { name: 'password', label: t('inf.smb_pw'), type: 'password', required: true }] }) }, icon('plus', 'sm'), t('inf.smb_user_add'))] }));
  } },
  { id: 'sessions', label: ['Sessions and open files', '세션·열린 파일'], icon: 'network', render(el, data, ws) {
    el.append(...banners(data, ws));
    if (!ws.running()) return void el.append(ws.notRunning());
    const cell = (k, label) => ({ key: k, label, render: r => r.raw ? (k === 'pid' ? raw(r) : '') : mono(r[k]) });
    el.append(listCard(t('smb.sessions'), [cell('pid', 'PID'), cell('user', t('smb.user')), cell('machine', t('smb.machine')), cell('protocol', t('smb.protocol')), cell('encryption', 'encryption')],
      data.sessions, { empty: t('smb.no_sessions'), kind: 'runtime' }),
    listCard(t('smb.tree'), [{ key: 'share', label: t('inf.smb_name'), render: r => mono(r.share) }, { key: 'pid', label: 'PID', render: r => mono(r.pid) }, { key: 'machine', label: t('smb.machine'), render: r => mono(r.machine) }],
      data.connections, { empty: '—', kind: 'runtime' }),
    listCard(t('smb.locks'), [cell('pid', 'PID'), cell('name', t('smb.locks')), cell('path', t('inf.nfs_path')), cell('rw', 'R/W'), cell('time', 'time')],
      data.locks, { empty: t('smb.no_locks'), kind: 'runtime' }));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    el.append(h('div', prov('history')));
    ws.logs(el, { unit: 'smbd.service' });
  } },
];
