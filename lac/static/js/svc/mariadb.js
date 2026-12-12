// MariaDB console. Everything comes from db.mariadb_read (root over the unix socket, no statement text). A statement
// that did not answer is "unknown", never an empty list; "no replica configured" is not the same as "replication is fine".
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, sourceLine } from '../ui.js';
import { listCard, mono, badge, row, warn, wrap } from './common.js';
import { prov } from './prov.js';

addStrings({
  'db.version': ['Version', '버전'], 'db.bind': ['bind-address : port', 'bind-address : 포트'], 'db.uptime': ['Uptime (s)', '가동 시간(초)'],
  'db.conns': ['Connections', '연결'], 'db.no_conns': ['No connection is listed.', '표시할 연결이 없습니다.'],
  'db.no_sql': ['SQL statement text is not read.', 'SQL 문장 내용은 읽지 않습니다.'], 'db.command': ['Command', '명령'], 'db.seconds': ['Seconds', '초'],
  'db.state': ['State', '상태'], 'db.host': ['From', '접속 위치'], 'db.replication': ['Replication', '복제'],
  'db.not_configured': ['No replica is configured on this server (SHOW REPLICA STATUS is empty).', '이 서버에는 복제(replica)가 구성되어 있지 않습니다 (SHOW REPLICA STATUS 결과 없음).'],
  'db.replica_unknown': ['The replica status could not be read.', '복제 상태를 읽지 못했습니다.'], 'db.io': ['IO thread', 'IO 스레드'], 'db.sql': ['SQL thread', 'SQL 스레드'],
  'db.master': ['Source server', '원본 서버'], 'db.behind': ['Seconds behind', '지연(초)'], 'db.last_error': ['Last error', '마지막 오류'],
  'db.databases': ['Databases', '데이터베이스'], 'db.system': ['system', '시스템'], 'db.accounts': ['Accounts', '계정'], 'db.grants': ['Database grants', '데이터베이스 권한'],
});

addStrings({
  'inf.mdb_desc': ['As root over the unix socket: version, bind address/port, connections, databases, accounts and — when wsrep is on — the Galera cluster state (Primary, size, local state).',
    'root 로 unix 소켓 접속: 버전, bind 주소/포트, 연결 수, 데이터베이스, 계정, 그리고 wsrep 가 켜져 있으면 Galera 클러스터 상태(Primary, 노드 수, 로컬 상태).'],
  'inf.mdb_conns': ['connections', '연결'],
  'inf.mdb_nodes': ['nodes', '노드'],
  'inf.mdb_dbs': ['Databases', '데이터베이스'],
  'inf.mdb_revoke': ['Revoke', '회수'],
  'inf.mdb_db_add': ['Create database', '데이터베이스 생성'],
  'inf.mdb_user_add': ['Account / password', '계정 / 비밀번호'],
  'inf.mdb_grant': ['Grant', '권한 부여'],
  'inf.mdb_user': ['Account (user)', '계정 (사용자)'],
  'inf.mdb_host': ['From host', '접속 허용 호스트'],
  'inf.mdb_privs': ['Privileges', '권한'],
  'inf.mdb_host_help': ["localhost = this server only; an IP or a pattern like 192.168.111.% = the WAS server(s) that connect over the network. The account is 'user'@'host': the same user name from another host is a different account.",
    "localhost = 이 서버에서만, IP 나 192.168.111.% 같은 패턴 = 네트워크로 접속하는 WAS 서버. 계정은 '사용자'@'호스트' 이며, 같은 이름이라도 호스트가 다르면 다른 계정입니다."],
});

export const meta = { id: 'mariadb', title: ['MariaDB', 'MariaDB'], audit: 'db.',
  desc: ['Databases, accounts, connections and replication state.', '데이터베이스, 계정, 연결과 복제 상태를 봅니다.'] };
export const load = api => api.get('/api/infra/mariadb');

const SYS_DB = new Set(['mysql', 'information_schema', 'performance_schema', 'sys']), SYS_USER = new Set(['root', 'mariadb.sys', 'mysql', 'debian-sys-maint']);
const banners = (data, ws) => (data.error ? [ws.blocked(data.error)] : []);
const known = x => x === null || x === undefined ? t('svc.unknown') : String(Array.isArray(x) ? x.length : x);
const act = (ws, action, title, o) => ws.action({ action, title, iconName: 'database', ...o });
const remove = (ws, action, label, fixed) => h('button.btn.sm.danger', { onclick: () => act(ws, action, `${t('inf.nfs_remove')}: ${label}`, { fixed }) }, t('inf.nfs_remove'));

function replication(data) {
  const v = data.variables || {}, st = data.status || {}, r = data.replica;
  const galera = v.wsrep_on === 'ON' ? card('Galera (wsrep)', h('div.stack', { style: { gap: '8px' } },
    row(mono(v.wsrep_cluster_name), badge(st.wsrep_cluster_status === 'Primary' ? 'ok' : 'err', st.wsrep_cluster_status || '?'), badge(st.wsrep_ready === 'ON' ? 'ok' : 'warn', `ready ${st.wsrep_ready || '?'}`),
      badge('', `${t('inf.mdb_nodes')} ${st.wsrep_cluster_size || '?'}`), badge('', st.wsrep_local_state_comment || '?')),
    h('div.tiny.muted.mono', { style: wrap }, `wsrep_cluster_address ${v.wsrep_cluster_address || ''} · incoming ${st.wsrep_incoming_addresses || ''}`)), { actions: [prov('runtime')] }) : null;
  const replica = data.replica_error ? warn(t('db.replica_unknown'), h('div.small.mono', data.replica_error))
    : !r ? h('div.muted.small', t('db.not_configured'))
      : kv([[t('db.master'), mono(r.master_host)], [t('db.io'), badge(r.io_running === 'Yes' ? 'ok' : 'err', r.io_running || '?')], [t('db.sql'), badge(r.sql_running === 'Yes' ? 'ok' : 'err', r.sql_running || '?')],
        [t('db.behind'), mono(r.seconds_behind)], [t('db.last_error'), mono(r.last_error)]]);
  return [galera, card(t('db.replication'), replica, { actions: [prov('runtime')] })].filter(Boolean);
}

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    el.append(...banners(data, ws));
    const v = data.variables, st = data.status;
    el.append(card('MariaDB', kv([[t('db.version'), mono(data.version)], [t('db.bind'), v ? mono(`${v.bind_address || '?'} : ${v.port || '?'}`) : t('svc.unknown')],
      [t('db.uptime'), mono(st?.Uptime)], [t('inf.mdb_conns'), mono(st?.Threads_connected)], [t('db.databases'), known(data.databases)], [t('db.accounts'), known(data.users)]]),
    { actions: [prov('runtime')] }), h('p.small.muted', t('inf.mdb_desc')));
  } },
  { id: 'databases', label: ['Databases', '데이터베이스'], icon: 'database', render(el, data, ws) {
    el.append(...banners(data, ws));
    el.append(listCard(t('db.databases'), [
      { key: 'name', label: t('inf.mdb_dbs'), sort: true, render: r => h('b.mono', { style: wrap }, r.name) },
      { key: 'ops', label: '', render: r => SYS_DB.has(r.name) ? badge('', t('db.system')) : remove(ws, 'db.mariadb_db_drop', r.name, { database: r.name }) }],
    data.databases && data.databases.map(name => ({ name })), { empty: '—', kind: 'runtime',
      actions: [h('button.btn.sm.primary', { onclick: () => act(ws, 'db.mariadb_db_create', t('inf.mdb_db_add'), { values: { database: 'lac_test_app' }, fields: [{ name: 'database', label: t('inf.mdb_dbs'), required: true }] }) }, icon('plus', 'sm'), t('inf.mdb_db_add'))] }));
  } },
  { id: 'accounts', label: ['Accounts and grants', '계정·권한'], icon: 'key', render(el, data, ws) {
    el.append(...banners(data, ws));
    el.append(listCard(t('db.accounts'), [
      { key: 'user', label: t('inf.mdb_user'), sort: true, render: r => mono(`'${r.user}'@'${r.host}'`) },
      { key: 'ops', label: '', render: r => SYS_USER.has(r.user) ? badge('', t('db.system')) : remove(ws, 'db.mariadb_user_drop', `'${r.user}'@'${r.host}'`, { user: r.user, host: r.host }) }],
    data.users, { empty: '—', kind: 'runtime', key: 'n', actions: [h('button.btn.sm.primary', { onclick: () => act(ws, 'db.mariadb_user_set', t('inf.mdb_user_add'), { values: { user: 'lac_test_app', host: 'localhost' },
      fields: [{ name: 'user', label: t('inf.mdb_user'), required: true }, { name: 'host', label: t('inf.mdb_host'), help: t('inf.mdb_host_help'), full: true }, { name: 'password', label: t('password'), type: 'password', required: true }] }) }, icon('plus', 'sm'), t('inf.mdb_user_add'))] }),
    listCard(t('db.grants'), [
      { key: 'user', label: t('inf.mdb_user'), render: r => mono(`'${r.user}'@'${r.host}'`) }, { key: 'db', label: t('inf.mdb_dbs'), render: r => mono(r.db) },
      { key: 'level', label: t('inf.mdb_privs'), render: r => badge(r.level === 'all' ? 'warn' : 'info', r.level) },
      { key: 'ops', label: '', render: r => h('button.btn.sm', { onclick: () => act(ws, 'db.mariadb_revoke', `REVOKE: ${r.db}`, { fixed: { user: r.user, host: r.host, database: r.db } }) }, t('inf.mdb_revoke')) }],
    data.grants, { empty: '—', kind: 'runtime', key: 'n', actions: [h('button.btn.sm.primary', { onclick: () => act(ws, 'db.mariadb_grant', t('inf.mdb_grant'), { values: { host: 'localhost', privileges: 'readwrite' },
      fields: [{ name: 'user', label: t('inf.mdb_user'), required: true }, { name: 'host', label: t('inf.mdb_host') }, { name: 'database', label: t('inf.mdb_dbs'), required: true },
        { name: 'privileges', label: t('inf.mdb_privs'), type: 'select', options: [{ value: 'readwrite', label: 'SELECT, INSERT, UPDATE, DELETE' }, { value: 'read', label: 'SELECT' }, { value: 'all', label: 'ALL PRIVILEGES' }] }] }) }, t('inf.mdb_grant'))] }));
  } },
  { id: 'connections', label: ['Connections', '연결'], icon: 'network', render(el, data, ws) {
    el.append(...banners(data, ws));
    if (!ws.running()) return void el.append(ws.notRunning());
    el.append(listCard(t('db.conns'), [
      { key: 'user', label: t('inf.mdb_user'), sort: true, render: r => mono(r.user) }, { key: 'host', label: t('db.host'), render: r => mono(r.host) },
      { key: 'db', label: t('inf.mdb_dbs'), render: r => mono(r.db) }, { key: 'command', label: t('db.command'), render: r => badge('', r.command || '—') },
      { key: 'time', label: t('db.seconds'), render: r => mono(r.time) }, { key: 'state', label: t('db.state'), render: r => mono(r.state) }],
    data.processlist, { empty: t('db.no_conns'), kind: 'runtime', key: 'n' }), h('p.small.muted', t('db.no_sql')));
  } },
  { id: 'replication', label: ['Replication', '복제'], icon: 'link', render(el, data, ws) {
    el.append(...banners(data, ws));
    if (!ws.running()) return void el.append(ws.notRunning());
    el.append(...replication(data), sourceLine(data._source.slice(-1)));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    el.append(h('div', prov('history')));
    ws.logs(el, { unit: 'mariadb.service' });
  } },
];
