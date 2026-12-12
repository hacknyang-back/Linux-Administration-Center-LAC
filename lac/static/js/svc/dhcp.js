// DHCP console (isc-dhcp-server). Configuration, the lease file and the journal are three different things and are shown
// as such: a lease that has not expired does not say the device is connected, and a configuration LAC does not fully
// understand is announced as partial (no usage numbers are computed from it).
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, card, loading, sourceLine, dataTable, kv, fmt } from '../ui.js';
import { prov } from './prov.js';
import { flow, serverStage, names } from './flow.js';

addStrings({
  'dhcp.pools_glance': ['Pools at a glance', '주소 풀 한눈에 보기'], 'dhcp.subnet': ['Subnet', '서브넷'], 'dhcp.free': ['Free', '남은 주소'],
  'dhcp.free_of': ['{f} of {n}', '{n} 중 {f}'], 'dhcp.lease_times': ['Lease default / max', '임대 기본 / 최대'],
  'dhcp.recent': ['Latest DHCP messages (24 h)', '최근 DHCP 메시지 (24시간)'], 'dhcp.all_logs': ['All logs', '전체 로그'],
  'dhcp.conf_open': ['Open dhcpd.conf', 'dhcpd.conf 열기'],
  'dhcp.partial': ['Some of the configuration is not understood by LAC, so what is shown here may be only a part of it:', '해석하지 못한 구성이 있습니다. 아래에 보이는 것은 설정의 일부일 수 있습니다:'],
  'dhcp.conf_error': ['dhcpd.conf could not be read, so subnets and reservations are unknown (not empty).', 'dhcpd.conf 를 읽지 못해 서브넷과 예약을 알 수 없습니다 (없는 것이 아닙니다).'],
  'dhcp.leases_error': ['The lease file could not be read, so leases are unknown (not zero).', '임대 파일을 읽지 못해 임대를 알 수 없습니다 (0개가 아닙니다).'],
  'dhcp.leases_missing': ['There is no lease file yet.', '임대 파일이 아직 없습니다.'],
  'dhcp.others': ['{p} is also installed. This console reads isc-dhcp-server only.', '{p} 도 설치되어 있습니다. 이 콘솔은 isc-dhcp-server 만 읽습니다.'],
  'dhcp.subnets': ['Subnets', '서브넷'], 'dhcp.no_subnets': ['No subnet is declared.', '선언된 서브넷이 없습니다.'], 'dhcp.reservations': ['Reservations', '예약'],
  'dhcp.no_reservations': ['No reservations.', '예약이 없습니다.'], 'dhcp.valid_n': ['{n} lease(s) not expired', '만료 전 임대 {n}개'], 'dhcp.unknown': ['unknown', '알 수 없음'],
  'dhcp.state': ['Service now', '지금 서비스'], 'dhcp.state_on': ['isc-dhcp-server is running', 'isc-dhcp-server 실행 중'], 'dhcp.listen': ['Listening interfaces (INTERFACESv4)', '응답 인터페이스 (INTERFACESv4)'],
  'dhcp.check': ['dhcpd -t', 'dhcpd -t'], 'dhcp.ok': ['OK', '정상'], 'dhcp.bad': ['failed', '실패'], 'dhcp.globals': ['Global settings', '전역 설정'],
  'dhcp.iface': ['Interface', '인터페이스'], 'dhcp.no_iface': ['no interface in this network', '이 네트워크의 인터페이스 없음'], 'dhcp.listening': ['in INTERFACESv4', 'INTERFACESv4 에 있음'],
  'dhcp.not_listening': ['not in INTERFACESv4', 'INTERFACESv4 에 없음'], 'dhcp.lac': ['made by LAC', 'LAC 생성'], 'dhcp.manual': ['edit by hand', '직접 편집한 항목'],
  'dhcp.ranges': ['Address ranges', '주소 범위'], 'dhcp.pool': ['pool', 'pool'], 'dhcp.options': ['Settings in this block', '이 블록의 설정'],
  'dhcp.inherit': ['— = not set here; an outer block or the global setting applies', '— = 여기에 없음. 바깥 블록이나 전역 설정을 따름'],
  'dhcp.outer': ['From the surrounding block ({n})', '상위 블록 설정 ({n})'],
  'dhcp.usage': ['Addresses', '주소 사용'], 'dhcp.usage_v': ['{u} of {size} leased or reserved · {free} free', '{size}개 중 {u}개 임대·예약 · 남은 {free}개'],
  'dhcp.no_usage': ['Usage is not computed: {why}', '사용률을 계산하지 않습니다: {why}'], 'dhcp.why.unparsed': ['the configuration is only partly understood', '설정을 일부만 해석했습니다'],
  'dhcp.why.leases': ['the lease file could not be read', '임대 파일을 읽지 못했습니다'], 'dhcp.why.no_range': ['this subnet has no address range', '이 서브넷에는 주소 범위가 없습니다'],
  'dhcp.add_subnet': ['Serve DHCP on an interface', '인터페이스에 DHCP 제공'], 'dhcp.remove': ['Remove', '삭제'], 'dhcp.start': ['Range start', '시작 주소'], 'dhcp.end': ['Range end', '끝 주소'],
  'dhcp.add_host': ['Add reservation', '예약 추가'], 'dhcp.host_name': ['Name', '이름'],
  'dhcp.basis': ['Times are written in the lease file as {basis}; the columns show them in your browser\'s time zone.', '임대 파일의 시각 기준은 {basis} 이고, 표에는 브라우저의 시간대로 바꿔 보여 줍니다.'],
  'dhcp.not_online': ['A lease that has not expired does not mean the device is connected now.', '임대가 만료 전이라고 그 기기가 지금 연결되어 있다는 뜻은 아닙니다.'],
  'dhcp.lease_state': ['State in the lease file', '임대 파일의 상태'], 'dhcp.validity': ['Validity', '유효 기간'], 'dhcp.valid': ['not expired', '만료 전'], 'dhcp.expired': ['expired', '만료됨'], 'dhcp.abandoned': ['abandoned', 'abandoned (충돌 감지)'], 'dhcp.free': ['free (returned)', 'free (반납됨)'],
  'dhcp.abandoned_n': ['abandoned {n} — dhcpd saw these addresses in use by someone else and does not hand them out', 'abandoned {n} — 다른 장비가 쓰는 것으로 감지되어 dhcpd 가 나눠 주지 않는 주소'],
  'dhcp.all': ['All', '전체'], 'dhcp.host': ['Host name', '호스트 이름'], 'dhcp.starts': ['Starts', '시작'], 'dhcp.ends': ['Ends', '끝'], 'dhcp.never': ['never', '만료 없음'],
  'dhcp.no_leases': ['No leases in the file.', '파일에 임대가 없습니다.'],
  'dhcp.events': ['DHCP messages in the journal', '로그에 기록된 DHCP 메시지'], 'dhcp.since': ['Period', '기간'], 'dhcp.message': ['Message', '메시지'], 'dhcp.time': ['Time', '시각'],
  'dhcp.cut': ['Only the newest {n} log lines of the period were read: nothing before {from} is listed.', '이 기간의 로그 중 최신 {n}줄만 읽었습니다. {from} 이전의 메시지는 목록에 없습니다.'],
  'dhcp.event_type': ['Kind', '종류'], 'dhcp.no_events': ['No DHCP messages in this period.', '이 기간의 DHCP 메시지가 없습니다.'],
});

export const meta = { id: 'dhcp', title: ['DHCP (isc-dhcp-server)', 'DHCP (isc-dhcp-server)'], audit: 'dhcp.',
  desc: ['Address pools, leases and reservations, and the DHCP messages in the journal.', '주소 풀, 임대, 예약과 로그에 남은 DHCP 메시지를 봅니다.'] };
export const load = api => api.get('/api/infra/dhcp');

const wrap = { overflowWrap: 'anywhere' };

function banners(data) {
  return [data.conf_error ? h('div.guard.deny', icon('alert'), h('div', h('b', t('dhcp.conf_error')), h('div.small.mono', data.conf_error))) : null,
    data.unparsed?.length ? h('div.guard.warn', icon('alert'), h('div', h('b', t('dhcp.partial')), h('ul.mono.small', data.unparsed.map(x => h('li', { style: wrap }, x))))) : null,
    data.others?.length ? h('div.guard.warn', icon('info'), h('div', t('dhcp.others', { p: data.others.join(', ') }))) : null].filter(Boolean);
}
const leaseError = data => data.leases_error ? h('div.guard.deny', icon('lock'), h('div', h('b', t('dhcp.leases_error')), h('div.small.mono', data.leases_error))) : null;

const setSubnet = (data, ws) => ws.action({ action: 'dhcp.subnet_set', title: t('dhcp.add_subnet'), iconName: 'network',
  values: { interface: '', range_start: '', range_end: '', routers: '', dns: [], lease_time: 600 },
  fields: [{ name: 'interface', label: t('dhcp.iface'), type: 'select', options: data.ifaces.filter(i => i.name !== 'lo').map(i => ({ value: i.name, label: `${i.name} ${i.cidr}${data.default_ifaces.includes(i.name) ? ' (default route)' : ''}` })) },
    { name: 'range_start', label: t('dhcp.start'), required: true }, { name: 'range_end', label: t('dhcp.end'), required: true },
    { name: 'routers', label: 'option routers' }, { name: 'dns', label: 'option domain-name-servers', type: 'list' }, { name: 'lease_time', label: 'default-lease-time (s)', type: 'number' }] });
const addHost = ws => ws.action({ action: 'dhcp.host_set', title: t('dhcp.add_host'), iconName: 'plus', values: { name: '', mac: '', ip: '' },
  fields: [{ name: 'name', label: t('dhcp.host_name'), required: true }, { name: 'mac', label: 'MAC', required: true }, { name: 'ip', label: 'fixed-address', required: true }] });

function usage(sn) {
  if (!sn.stats) return h('div.small.muted', t('dhcp.no_usage', { why: t(`dhcp.why.${sn.stats_reason}`) }));
  const used = sn.stats.size - sn.stats.free;
  return h('div', h('div.bar', { title: `${used}/${sn.stats.size}` }, h('span', { style: { width: `${Math.min(100, used / sn.stats.size * 100)}%` } })),
    h('div.small', t('dhcp.usage_v', { u: used, size: sn.stats.size, free: sn.stats.free })));
}

const DHCPD_CONF = '/etc/dhcp/dhcpd.conf';
function subnetCard(sn, data, ws) {
  return card(h('span.mono', sn.subnet), h('div.stack', { style: { gap: '10px' } },
    h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } },
      sn.iface ? h('span.badge', sn.iface) : h('span.badge.warn', t('dhcp.no_iface')),
      sn.iface ? (data.interfaces.includes(sn.iface) ? h('span.badge.ok', t('dhcp.listening')) : h('span.badge.warn', t('dhcp.not_listening'))) : null,
      sn.shared_network ? h('span.badge', `shared-network ${sn.shared_network}`) : null,
      sn.lac ? h('span.badge.info', t('dhcp.lac')) : h('span.tiny.muted', t('dhcp.manual'))),
    kv([
      [t('dhcp.ranges'), h('div', sn.ranges.length ? sn.ranges.map(([a, b]) => h('div.mono.small', a === b ? a : `${a} – ${b}`)) : '—',
        sn.pools.map(p => h('div.tiny.muted.mono', { style: wrap }, `${t('dhcp.pool')} { ${[...p.statements, ...p.ranges.map(r => `range ${r.join(' ')}`)].join('; ')} }`)))],
      [t('dhcp.options'), h('div.mono.small', { style: wrap },
        h('div', `routers ${sn.routers || '—'}`), h('div', `domain-name-servers ${sn.dns || '—'}`),
        h('div', `default-lease-time ${sn.lease_time || '—'} · max-lease-time ${sn.max_lease_time || '—'}`), h('div.tiny.muted', t('dhcp.inherit')))],
      sn.outer?.length ? [t('dhcp.outer', { n: sn.outer.length }), h('div.mono.small', { style: wrap }, sn.outer.map(x => h('div', x)))] : null,
      [t('dhcp.usage'), usage(sn)]])),
  { actions: [prov('config'),
    h('button.btn.sm', { title: DHCPD_CONF, onclick: () => ws.openFile(DHCPD_CONF) }, icon('eye', 'sm'), t('dhcp.conf_open')),
    sn.lac ? h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'dhcp.subnet_remove', title: `${t('dhcp.remove')}: ${sn.iface}`, iconName: 'x', fixed: { interface: sn.iface } }) }, t('dhcp.remove')) : null] });
}

const when = (ts, raw) => raw === 'never' ? t('dhcp.never') : ts ? h('span.small', { title: raw }, fmt.time(ts)) : h('span.small.muted', raw || '—');

const status = x => x.status || x.validity;

function leaseTable(data) {
  // status = the state written in the lease file together with the time: only an 'active' lease that has not ended is in use
  const badge = v => h('span.badge', { class: v === 'valid' ? 'ok' : v === 'expired' || v === 'free' ? '' : 'warn' }, t(`dhcp.${v}`));
  const table = dataTable({ key: 'ip', pageSize: 100, empty: t('dhcp.no_leases'), searchKeys: ['ip', 'mac', 'hostname'],
    filters: [{ key: 'validity', test: (x, v) => status(x) === v, options: [{ value: 'all', label: `${t('dhcp.validity')}: ${t('dhcp.all')}` }, ...['valid', 'expired', 'abandoned', 'free', 'unknown'].map(v => ({ value: v, label: t(`dhcp.${v}`) }))] }],
    columns: [
      { key: 'ip', label: 'IP', sort: true, render: r => h('b.mono.small', r.ip) },
      { key: 'mac', label: 'MAC', sort: true, render: r => h('span.mono.small', r.mac || '—') },
      { key: 'hostname', label: t('dhcp.host'), sort: true, render: r => h('span.small', { style: wrap }, r.hostname || '—') },
      { key: 'validity', label: t('dhcp.validity'), sort: status, render: r => badge(status(r)) },
      { key: 'state', label: t('dhcp.lease_state'), render: r => h('span.mono.small', r.state || '—') },
      { key: 'starts_ts', label: t('dhcp.starts'), sort: r => r.starts_ts ?? -1, render: r => when(r.starts_ts, r.starts) },
      { key: 'ends_ts', label: t('dhcp.ends'), sort: r => r.ends === 'never' ? Infinity : r.ends_ts ?? -1, render: r => when(r.ends_ts, r.ends) }] });
  table.setRows(data.leases);
  return table.el;
}

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    el.append(...banners(data));
    const known = !data.conf_error;
    el.append(card(t('flow.title'), flow(ws, [serverStage(ws, 'isc-dhcp-server'),
      { label: t('dhcp.subnet'), kind: 'config', tab: 'pools', unknown: !known, value: known && String(data.subnets.length), sub: known && names(data.subnets.map(s => s.subnet)) },
      { label: t('flow.pool'), kind: 'config', tab: 'pools', unknown: !known, value: known && t('flow.pools_n', { n: data.subnets.reduce((a, s) => a + s.ranges.length, 0) }),
        sub: known && data.subnets.some(s => s.stats) ? t('flow.free_total', { n: data.subnets.reduce((a, s) => a + (s.stats?.free || 0), 0) }) : '' },
      { label: t('flow.lease'), kind: 'history', tab: 'leases', unknown: !data.leases, value: data.leases && t('dhcp.valid_n', { n: data.leases.filter(l => status(l) === 'valid').length }) }])));
    el.append(card(t('dhcp.subnets'), kv([
      [t('dhcp.subnets'), known ? String(data.subnets.length) : t('dhcp.unknown')],
      [t('dhcp.reservations'), known ? String(data.hosts.length) : t('dhcp.unknown')],
      [t('dhcp.validity'), data.leases ? h('div', h('div', t('dhcp.valid_n', { n: data.leases.filter(l => status(l) === 'valid').length })),
        data.leases.some(l => status(l) === 'abandoned') ? h('div.small', h('span.badge.warn', t('dhcp.abandoned_n', { n: data.leases.filter(l => status(l) === 'abandoned').length }))) : null) : t('dhcp.unknown')],
      [t('dhcp.listen'), h('span.mono', data.interfaces.join(' ') || '—')],
      [t('dhcp.check'), data.check ? h('span.badge', { class: data.check.ok ? 'ok' : 'err' }, t(data.check.ok ? 'dhcp.ok' : 'dhcp.bad')) : '—'],
      [t('dhcp.state'), ws.running() ? h('div.row', { style: { gap: '8px' } }, h('span.badge.ok', t('dhcp.state_on')), prov('runtime')) : ws.notRunning()]]),
    { actions: [prov('config')] }));
    if (data.check && !data.check.ok) el.append(h('pre.code.plain.small', data.check.output));
    // each pool at a glance: what clients get (router, DNS, lease time) and how many addresses are left
    if (known && data.subnets.length) {
      const free = sn => sn.stats ? t('dhcp.free_of', { f: sn.stats.free, n: sn.stats.size }) : h('span.muted', t('dhcp.unknown'));
      el.append(card(t('dhcp.pools_glance'), h('div.table-wrap', h('table.t', h('thead', h('tr', [t('dhcp.subnet'), t('dhcp.ranges'), t('dhcp.free'), 'routers', 'DNS', t('dhcp.lease_times')].map(x => h('th', x)))),
        h('tbody', data.subnets.map(sn => h('tr', h('td.mono', sn.subnet), h('td.mono.small', sn.ranges.map(([a, b]) => a === b ? a : `${a} – ${b}`).join(', ') || '—'), h('td', free(sn)),
          h('td.mono.small', sn.routers || '—'), h('td.mono.small', sn.dns || '—'),
          h('td.mono.small', `${sn.lease_time || data.globals?.['default-lease-time'] || '—'} / ${sn.max_lease_time || data.globals?.['max-lease-time'] || '—'} s`)))))),
      { flush: true, actions: [prov('config')] }));
    }
    // the newest DHCP messages from the journal (same read as the Logs tab)
    const recent = h('div', loading());
    el.append(card(t('dhcp.recent'), recent, { actions: [prov('history'), h('button.btn.sm', { onclick: () => ws.go('logs') }, icon('logs', 'sm'), t('dhcp.all_logs'))] }));
    ws.get('/api/infra/dhcp/events', { since: '-24h' }).then(d => {
      if (d.error) return void clear(recent, ws.blocked(d.error));
      const last = d.items.slice(-5).reverse();
      clear(recent, last.length ? h('div.stack', { style: { gap: '4px' } }, last.map(e => h('div.row', { style: { gap: '8px', flexWrap: 'wrap' } },
        h('span.small.muted', fmt.time(e.ts)), h('span.badge', e.type), h('span.mono.small', [e.ip, e.mac].filter(Boolean).join(' · '))))) : h('div.muted.small', t('dhcp.no_events')));
    }, e => clear(recent, h('div.guard.deny', icon('alert'), h('div', String(e.detail || e)))));
    const globals = Object.entries(data.globals || {});
    if (globals.length) el.append(card(t('dhcp.globals'), h('div.mono.small', { style: wrap }, globals.map(([k, v]) => h('div', `${k} ${v}`.trim()))), { actions: [prov('config')] }));
  } },
  { id: 'pools', label: ['Pools', '주소 풀'], icon: 'network', render(el, data, ws) {
    el.append(...banners(data));
    if (data.conf_error) return;
    el.append(h('div.row', { style: { gap: '8px' } }, h('button.btn.sm.primary', { onclick: () => setSubnet(data, ws) }, icon('plus', 'sm'), t('dhcp.add_subnet'))),
      ...(data.subnets.length ? data.subnets.map(sn => subnetCard(sn, data, ws)) : [h('div.muted.small', t('dhcp.no_subnets'))]));
  } },
  { id: 'leases', label: ['Leases', '임대'], icon: 'history', render(el, data) {
    el.append(...banners(data));
    if (data.leases_error) return void el.append(leaseError(data));
    el.append(h('p.small.muted', t('dhcp.basis', { basis: data.time_basis }), ' ', t('dhcp.not_online')),
      data.leases_missing ? h('div.muted.small', t('dhcp.leases_missing')) : card('dhcpd.leases', leaseTable(data), { flush: true, cls: 'stack-table', actions: [prov('history')] }));
  } },
  { id: 'reservations', label: ['Reservations', '예약'], icon: 'key', render(el, data, ws) {
    el.append(...banners(data));
    if (data.conf_error) return;
    const table = dataTable({ key: 'name', pageSize: 100, empty: t('dhcp.no_reservations'), columns: [
      { key: 'name', label: t('dhcp.host_name'), sort: true, render: r => h('span.mono.small', { style: wrap }, r.name) },
      { key: 'mac', label: 'MAC', render: r => h('span.mono.small', r.mac || '—') },
      { key: 'ip', label: 'fixed-address', sort: true, render: r => h('span.mono.small', { style: wrap }, r.ip || '—') },
      { key: 'ops', label: '', render: r => r.lac ? h('button.btn.sm.ghost', { onclick: () => ws.action({ action: 'dhcp.host_remove', title: `${t('dhcp.remove')}: ${r.name}`, iconName: 'x', fixed: { name: r.name } }) }, t('dhcp.remove')) : h('span.tiny.muted', t('dhcp.manual')) }] });
    table.setRows(data.hosts);
    el.append(card(t('dhcp.reservations'), table.el, { flush: true, cls: 'stack-table', actions: [prov('config'), h('button.btn.sm.primary', { onclick: () => addHost(ws) }, icon('plus', 'sm'), t('dhcp.add_host'))] }));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    const out = h('div.stack', { style: { gap: '10px' } });
    const since = h('select.input', { 'aria-label': t('dhcp.since'), onchange: () => show() }, ['-1h', '-24h', '-7d'].map(v => h('option', { value: v }, v)));
    let asked = 0;
    async function show() {
      const my = ++asked;
      clear(out, loading());
      let d;
      try {
        d = await ws.get('/api/infra/dhcp/events', { since: since.value });
      } catch (e) {
        if (my === asked) clear(out, h('div.guard.deny', icon('alert'), h('div', String(e.detail || e))));
        return;
      }
      if (my !== asked) return;
      if (d.error) return void clear(out, ws.blocked(d.error), sourceLine(d._source));
      const table = dataTable({ key: 'n', pageSize: 100, empty: t('dhcp.no_events'), searchKeys: ['ip', 'mac', 'message'], columns: [
        { key: 'ts', label: t('dhcp.time'), render: r => h('span.small', fmt.time(r.ts)) },
        { key: 'type', label: t('dhcp.event_type'), render: r => h('span.badge', r.type) },
        { key: 'ip', label: 'IP', render: r => h('span.mono.small', r.ip || '—') },
        { key: 'mac', label: 'MAC', render: r => h('span.mono.small', r.mac || '—') },
        { key: 'message', label: t('dhcp.message'), render: r => h('span.mono.tiny', { style: wrap }, r.message) }] });
      table.setRows(d.items.map((x, n) => ({ ...x, n })));
      const raw = h('div');
      clear(out, d.partial ? ws.blocked({ status: 'permission_required', message: t('svc.perm_partial') }) : null,
        d.truncated ? h('div.guard.warn', icon('alert'), h('div', t('dhcp.cut', { n: d.lines, from: fmt.time(d.oldest_ts) }))) : null,
        card(t('dhcp.events'), table.el, { flush: true, cls: 'stack-table', actions: [prov('history')] }), sourceLine(d._source), raw);
      ws.logs(raw, { unit: 'isc-dhcp-server.service', since: since.value });
    }
    el.append(h('div.row', { style: { gap: '8px', alignItems: 'center' } }, h('span.small.muted', t('dhcp.since')), since), out);
    show();
  } },
];
