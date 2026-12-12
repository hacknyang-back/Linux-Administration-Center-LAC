// NFS console. /etc/exports (config) and exportfs -v (what is exported now) are compared per directory and client; when
// either side is not known, nothing is called missing. Connections and mounts are what THIS server can see.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, sourceLine } from '../ui.js';
import { listCard, mono, badge, row, warn, deny, wrap } from './common.js';
import { prov } from './prov.js';
import { flow, serverStage, names } from './flow.js';

addStrings({
  'nfs.mountpoint': ['Mount point', '마운트 지점'],
  'nfs.compare': ['Configuration ↔ exported now', '설정 ↔ 지금 공유 중'], 'nfs.state': ['State', '상태'], 'nfs.client': ['Client', '클라이언트'],
  'nfs.both': ['configured and exported', '설정됨 · 공유 중'], 'nfs.config_only': ['configured, not exported', '설정만 있음 (공유 안 됨)'],
  'nfs.active_only': ['exported, not in the files', '파일에 없이 공유 중'], 'nfs.unknown': ['cannot compare', '비교할 수 없음'],
  'nfs.differs': ['options differ', '옵션이 다름'], 'nfs.config': ['In the file', '파일의 옵션'], 'nfs.active': ['Exported with', '공유 중인 옵션'],
  'nfs.unparsed': ['These lines are not understood by LAC, so directories in them are not compared:', 'LAC 가 해석하지 못한 줄이 있어, 그 디렉터리는 비교하지 않습니다:'],
  'nfs.conf_error': ['An exports file could not be read, so nothing is compared.', 'exports 파일을 읽지 못해 비교하지 않습니다.'],
  'nfs.sessions': ['TCP sessions on port 2049 now', '지금 2049 포트의 TCP 연결'], 'nfs.no_sessions': ['No TCP session on 2049.', '2049 연결이 없습니다.'],
  'nfs.others': ['Whether another server has mounted a share cannot be checked from this server.', '다른 서버가 공유를 마운트했는지는 이 서버에서 확인할 수 없습니다.'],
  'nfs.exports_n': ['Directories in the files', '파일에 적힌 디렉터리'], 'nfs.mounts_n': ['NFS mounts on this server', '이 서버의 NFS 마운트'],
  'nfs.not_shown': ['No export.', '공유가 없습니다.'],
});

addStrings({
  'inf.nfs': ['NFS exports & mounts', 'NFS 공유와 마운트'],
  'inf.nfs_desc': ['Configured exports come from /etc/exports and /etc/exports.d/*.exports (LAC writes only its own blocks in lac.exports); "exported" means exportfs -v (root) lists it right now. Connected clients = established TCP sessions on port 2049.',
    '설정된 공유는 /etc/exports 와 /etc/exports.d/*.exports 에서 읽습니다(LAC 는 lac.exports 의 자기 블록만 씀). "공유 중" 은 exportfs -v(root)에 지금 나타난다는 뜻입니다. 연결된 클라이언트 = 2049 포트의 TCP 연결.'],
  'inf.nfs_add': ['Add export', '공유 추가'],
  'inf.nfs_clients': ['Allowed clients (host, IP, network/prefix, *)', '허용 클라이언트 (호스트, IP, 네트워크/접두어, *)'],
  'inf.nfs_exported': ['exported', '공유 중'],
  'inf.nfs_mounts': ['NFS mounts on this server (client side)', '이 서버의 NFS 마운트 (클라이언트)'],
  'inf.nfs_mount': ['Mount NFS', 'NFS 마운트'],
  'inf.nfs_srv': ['NFS server (host or IP)', 'NFS 서버 (호스트 또는 IP)'],
});

addStrings({
});

export const meta = { id: 'nfs', title: ['NFS', 'NFS'], audit: 'nfs.', client: true,
  desc: ['Exports in the files next to what is exported now, connections and mounts.', '파일의 공유 설정과 지금의 공유 상태, 연결과 마운트를 봅니다.'] };
export const load = api => api.get('/api/infra/nfs');

const STATE = { both: 'ok', config_only: 'warn', active_only: 'warn', unknown: '' };
const opts = o => o ? `${o.access},${o.sync ? 'sync' : 'async'},${o.squash}` : null;

function banners(data) {
  return [data.conf_error ? deny(t('nfs.conf_error'), h('div.small.mono', data.conf_error)) : null,
    data.unparsed.length ? warn(t('nfs.unparsed'), h('ul.mono.small', data.unparsed.map(x => h('li', { style: wrap }, x)))) : null].filter(Boolean);
}

const addExport = ws => ws.action({ action: 'nfs.export_add', title: t('inf.nfs_add'), iconName: 'folder',
  values: { path: '/srv/lac-test-nfs', clients: ['192.168.0.0/16'], access: 'rw', sync: true, squash: 'root_squash' },
  fields: [{ name: 'path', label: t('inf.nfs_path'), required: true, full: true }, { name: 'clients', label: t('inf.nfs_clients'), type: 'list', full: true },
    { name: 'access', label: 'ro / rw', type: 'select', options: ['ro', 'rw'].map(x => ({ value: x, label: x })) }, { name: 'sync', label: 'sync', type: 'checkbox' },
    { name: 'squash', label: 'squash', type: 'select', options: ['root_squash', 'no_root_squash', 'all_squash'].map(x => ({ value: x, label: x })) }] });

const mountShare = ws => ws.action({ action: 'nfs.mount', title: t('inf.nfs_mount'), iconName: 'link',
  values: { server: '', export: '/srv/lac-test-nfs', mountpoint: '/mnt/lac-test-nfs', version: '4', readonly: false },
  fields: [{ name: 'server', label: t('inf.nfs_srv'), required: true }, { name: 'export', label: t('inf.nfs_path'), required: true }, { name: 'mountpoint', label: t('nfs.mountpoint'), required: true },
    { name: 'version', label: 'NFS', type: 'select', options: ['4', '3'].map(x => ({ value: x, label: 'v' + x })) }, { name: 'readonly', label: 'ro', type: 'checkbox' }] });

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    el.append(...banners(data));
    if (data.error) el.append(ws.blocked(data.error));
    const exp = data.conf_error ? null : [...new Set(data.configured.map(c => c.path))];
    const allowed = data.conf_error || !data.compare ? null : [...new Set(data.compare.filter(c => c.config).map(c => c.client))];
    el.append(card(t('flow.title'), flow(ws, [serverStage(ws, 'nfs-server'),
      { label: t('flow.export'), kind: 'config', tab: 'exports', unknown: !exp, value: exp && String(exp.length), sub: exp && names(exp) },
      { label: t('flow.allowed'), kind: 'config', tab: 'exports', unknown: !allowed, value: allowed && String(allowed.length), sub: allowed && names(allowed) },
      { label: t('flow.connected'), kind: 'runtime', tab: 'conns', unknown: !data.peers, value: data.peers && String(data.peers.length), sub: data.peers && names(data.peers) }])));
    el.append(card(t('inf.nfs'), kv([
      [t('nfs.exports_n'), data.conf_error ? t('svc.unknown') : String(new Set(data.configured.map(c => c.path)).size)],
      [t('inf.nfs_exported'), data.active_known ? String(new Set(data.active.map(c => c.path)).size) : t('svc.unknown')],
      [t('nfs.sessions'), data.peers ? String(data.peers.length) : t('svc.unknown')], [t('nfs.mounts_n'), data.mounts ? String(data.mounts.length) : t('svc.unknown')]]), { actions: [prov('runtime')] }),
    h('p.small.muted', t('inf.nfs_desc')));
  } },
  { id: 'exports', label: ['Exports', '공유'], icon: 'folder', render(el, data, ws) {
    el.append(...banners(data));
    if (data.error) el.append(ws.blocked(data.error));
    const rows = data.conf_error && !data.active_known ? null : data.compare;
    el.append(listCard(t('nfs.compare'), [
      { key: 'path', label: t('inf.nfs_path'), sort: true, render: r => h('div', h('b.mono', { style: wrap }, r.path), r.file ? h('div.row', { style: { gap: '4px', alignItems: 'center', flexWrap: 'wrap' } }, h('span.tiny.muted.mono', r.file),
        h('button.btn.sm.ghost', { title: r.file, onclick: () => ws.openFile(r.file) }, icon('eye', 'sm'), t('inf.cfg_open')),
        h('button.btn.sm.ghost', { title: r.file, onclick: () => ws.openFile(r.file, true) }, icon('edit', 'sm'), t('inf.cfg_edit'))) : null) },
      { key: 'client', label: t('nfs.client'), sort: true, render: r => mono(r.client) },
      { key: 'state', label: t('nfs.state'), render: r => row(badge(STATE[r.state], t(`nfs.${r.state}`)), r.differs ? badge('err', t('nfs.differs')) : null) },
      { key: 'config', label: t('nfs.config'), render: r => mono(opts(r.config)) },
      { key: 'active', label: t('nfs.active'), render: r => mono(opts(r.active)) },
      { key: 'ops', label: '', render: r => r.lac ? h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'nfs.export_remove', title: `${t('inf.nfs_remove')}: ${r.path}`, iconName: 'x', fixed: { path: r.path } }) }, t('inf.nfs_remove'))
        : r.file ? h('span.tiny.muted', t('inf.nfs_manual')) : null }],
    rows, { empty: t('nfs.not_shown'), key: 'n', actions: [prov('runtime'),
      h('button.btn.sm.primary', { disabled: !data.installed, onclick: () => addExport(ws) }, icon('plus', 'sm'), t('inf.nfs_add'))] }));
    el.append(sourceLine(['exportfs -v', '/etc/exports']));
  } },
  { id: 'conns', label: ['Connections and mounts', '연결과 마운트'], icon: 'network', render(el, data, ws) {
    el.append(card(t('nfs.sessions'), data.peers === null ? h('div.muted.small', t('svc.unknown')) : data.peers.length ? h('div', data.peers.map(p => h('div.mono.small', p))) : h('div.muted.small', t('nfs.no_sessions')), { actions: [prov('runtime')] }),
      listCard(t('inf.nfs_mounts'), [
        { key: 'target', label: t('nfs.mountpoint'), render: r => h('b.mono', { style: wrap }, r.target) },
        { key: 'source', label: t('inf.nfs_srv'), render: r => mono(r.source) },
        { key: 'fstype', label: 'NFS', render: r => h('span.badge', r.fstype) },
        { key: 'ops', label: '', render: r => h('button.btn.sm', { onclick: () => ws.action({ action: 'storage.umount', title: `umount ${r.target}`, iconName: 'eject', fixed: { mountpoint: r.target } }) }, 'umount') }],
      data.mounts, { empty: '—', kind: 'runtime', actions: [h('button.btn.sm.primary', { onclick: () => mountShare(ws) }, icon('link', 'sm'), t('inf.nfs_mount'))] }),
      h('p.small.muted', t('nfs.others')));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    el.append(h('div', prov('history')));
    ws.logs(el, { unit: 'nfs-server.service' });
    ws.logs(el, { unit: 'rpc-mountd.service' });
  } },
];
