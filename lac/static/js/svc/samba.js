// Samba console. Shares are the effective configuration (testparm -s); who is connected and which files are open come
// from smbstatus. "Allowed users" and "connected now" are different things and are never mixed.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, clear, loading, sourceLine } from '../ui.js';
import { listCard, mono, badge, row, warn, deny, wrap } from './common.js';
import { prov } from './prov.js';
import { flow, serverStage, names } from './flow.js';

addStrings({
  'smb.access': ['Who can do what: smb.conf vs the shared folder', '누가 무엇을 할 수 있나: smb.conf 와 공유 폴더 권한'], 'smb.who': ['Account / group', '계정 / 그룹'],
  'smb.fs': ['Folder (mode, ACL)', '폴더 (권한, ACL)'], 'smb.result': ['Result for a client', '클라이언트가 겪는 결과'], 'smb.others': ['any other account', '그 밖의 계정'],
  'smb.no_account': ['no such account here', '이 서버에 없는 계정'], 'smb.raw_perm': ['ls -ld and getfacl output', 'ls -ld 와 getfacl 출력'],
  'smb.access_unknown': ['The comparison could not be made', '비교할 수 없습니다'],
  'smb.access_p': ['Both must allow it: Samba checks smb.conf, then the kernel checks the folder as that Linux account. Parent folders and the account\'s smbpasswd entry are not evaluated here.', '둘 다 허용해야 합니다: Samba 가 smb.conf 를 보고, 그다음 커널이 그 Linux 계정으로 폴더 권한을 확인합니다. 상위 폴더와 smbpasswd 등록 여부는 여기서 판단하지 않습니다.'],
  'smb.v.write': ['can read and write', '읽기·쓰기 가능'], 'smb.v.read': ['read only', '읽기만 가능'], 'smb.v.fs_denies_write': ['smb.conf allows writing, the folder does not: writes fail', 'smb.conf 는 쓰기를 허용하지만 폴더가 막음: 쓰기 실패'],
  'smb.v.fs_denies': ['the folder denies access: the share cannot be opened', '폴더 권한이 막음: 공유를 열 수 없음'], 'smb.v.smb_read_only': ['folder writable, smb.conf read only: read only', '폴더는 쓰기 가능, smb.conf 가 읽기 전용: 읽기만'],
  'smb.v.unknown': ['unknown', '알 수 없음'],
  'smb.why_acl': ['unknown: ACL not readable', '알 수 없음: ACL 을 읽지 못함'], 'smb.why_folder': ['unknown: folder not readable', '알 수 없음: 폴더를 읽지 못함'],
  'smb.forced': ['Files are opened as this account for every client: the folder column is judged for it.', '모든 클라이언트의 파일 접근이 이 계정으로 이루어집니다: 폴더 열은 이 계정 기준입니다.'],
  'smb.acl_unread': ['getfacl could not read the folder\'s ACL: only the owner is judged, the others are unknown.', 'getfacl 로 폴더의 ACL 을 읽지 못했습니다: 소유자만 판단하고 나머지는 알 수 없음입니다.'],
  'smb.probe': ['What the server announces (anonymous client)', '서버가 알리는 공유 (익명 클라이언트)'], 'smb.probe_run': ['Ask the server', '서버에 묻기'],
  'smb.no_smbclient': ['smbclient is not installed on this server (apt install smbclient), so no client-side check can be made.', '이 서버에 smbclient 가 없어 클라이언트 쪽 확인을 할 수 없습니다 (apt install smbclient).'],
  'smb.announced': ['{n} disk shares announced', '디스크 공유 {n}개를 알림'],
  'smb.probe_p': ['A real SMB request from this server to itself. An access-denied answer is a result too (anonymous listing refused); hidden shares ($ or browseable = no) are not listed.', '이 서버가 자기 자신에게 보낸 실제 SMB 요청입니다. 접근 거부도 결과입니다(익명 목록 거부). 숨긴 공유($ 또는 browseable = no)는 목록에 없습니다.'],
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

// smb.conf (config) next to the directory's mode/ACL (config of the filesystem) for each principal: where the two disagree
// a client sees 'access denied' although the share looks writable, or a read-only share hides a writable folder
const VERDICT = { write: ['ok', 'smb.v.write'], read: ['info', 'smb.v.read'], fs_denies_write: ['err', 'smb.v.fs_denies_write'],
  fs_denies: ['err', 'smb.v.fs_denies'], smb_read_only: ['warn', 'smb.v.smb_read_only'], unknown: ['', 'smb.v.unknown'] };
const rw = fs => fs ? `${fs.read ? 'r' : '-'}${fs.write ? 'w' : '-'}` : '?';
function accessTable(a) {
  if (a.failed) return warn(t('smb.access_unknown'), h('div.small.mono', a.failed));
  if (a.error) return warn(t('smb.access_unknown'), h('div.small.mono', a.error));
  return h('div.stack', { style: { gap: '6px' } },
    h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } }, h('b.small', t('smb.access')), prov('config'),
      h('span.mono.small', `${a.owner}:${a.group} ${a.mode}`), a.acl?.some(e => e.name || e.tag === 'mask') ? badge('info', 'ACL') : null),
    a.acl_unread ? h('div.small.muted', t('smb.acl_unread')) : null,
    a.force_user ? h('div.small', badge('info', `force user = ${a.force_user}`), ' ', t('smb.forced')) : null,
    h('div.table-wrap', h('table.t', h('thead', h('tr', [t('smb.who'), 'smb.conf', t('smb.fs'), t('smb.result')].map(x => h('th', x)))),
      h('tbody', a.rows.map(r => h('tr', h('td.mono', r.principal === '*' ? t('smb.others') : r.principal),
        h('td', badge(r.smb_write ? 'warn' : '', r.smb_write ? 'read/write' : 'read only')),
        h('td.mono.small', r.fs ? `${rw(r.fs)} · ${r.fs.via}` : h('span.muted', t({ no_account: 'smb.no_account', acl_unread: 'smb.why_acl', no_folder: 'smb.why_folder' }[r.why] || 'smb.v.unknown'))),
        h('td', badge(VERDICT[r.verdict][0], t(VERDICT[r.verdict][1])))))))),
    h('p.tiny.muted', t('smb.access_p')));
}

async function probe(out, ws) {
  clear(out, loading());
  let d;
  try { d = await ws.get('/api/infra/samba/probe'); } catch (e) { return void clear(out, deny(String(e.detail || e))); }
  if (!d.installed) return void clear(out, h('div.muted.small', t('smb.no_smbclient')));
  clear(out, h('div.stack', { style: { gap: '6px' } }, h('div.row', { style: { gap: '8px' } }, d.error ? badge('warn', d.error) : badge('ok', t('smb.announced', { n: d.shares.filter(s => s.type === 'Disk').length })), prov('probe')),
    d.shares.length ? h('div.mono.small', d.shares.map(s => h('div', `${s.type.padEnd(7)} ${s.name}  ${s.comment}`))) : null,
    h('p.tiny.muted', t('smb.probe_p')), sourceLine(d._source)));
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
    const [d, a] = await Promise.all([ws.get('/api/files/detail', { path: sh.path }), ws.get('/api/infra/samba/access', { share: sh.name }).catch(e => ({ failed: String(e.detail || e) }))]);
    clear(box, h('div.stack', { style: { gap: '8px' } }, accessTable(a),
      h('details.small', h('summary', t('smb.raw_perm')), h('pre.code.plain.small', [d.ls_output, d.acl].filter(Boolean).join('\n\n'))),
      h('a.btn.sm', { href: `#/permissions?path=${encodeURIComponent(sh.path)}` }, icon('folder', 'sm'), t('smb.open_files_page')),
      sourceLine([...(d._source || [`ls -ld -- ${sh.path}`, `getfacl -p -- ${sh.path}`]), ...(a._source || [])])));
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
    const sh = data.shares, who = sh && [...new Set(sh.flatMap(s => s['valid users'] ? s['valid users'].split(/[\s,]+/).filter(Boolean) : [t('flow.anyone')]))];
    const ses = data.sessions && data.sessions.filter(s => !s.raw);
    el.append(card(t('flow.title'), flow(ws, [serverStage(ws, 'smbd'),
      { label: t('smb.shares'), kind: 'loaded', tab: 'shares', unknown: !sh, value: sh && String(sh.length), sub: sh && names(sh.map(s => s.name)) },
      { label: t('flow.rights'), kind: 'config', tab: 'shares', unknown: !sh, value: who && names(who), sub: t('flow.rights_p') },
      { label: t('smb.sessions'), kind: 'runtime', tab: 'sessions', unknown: !ses, value: ses && String(ses.length), sub: ses && names([...new Set(ses.map(s => s.user))]) }])));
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
    const out = h('div');
    el.append(card(t('smb.probe'), h('div.stack', { style: { gap: '8px' } }, h('div.row', { style: { gap: '8px', alignItems: 'center', flexWrap: 'wrap' } },
      h('span.mono.small', 'smbclient -N -L //127.0.0.1'), ws.running() ? h('button.btn.sm.primary', { onclick: () => probe(out, ws) }, t('smb.probe_run')) : ws.notRunning()), out),
    { actions: [prov('probe')] }));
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
