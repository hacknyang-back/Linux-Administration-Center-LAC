// DNS console (BIND9). Zones come from named-checkconf -p, records from named-checkzone -D, answers from dig. A view is
// shown but never edited, a zone this server is not the primary of has no records here, and a zone that could not be read
// is not drawn as an empty one.
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, card, loading, sourceLine, dataTable, kv } from '../ui.js';
import { prov } from './prov.js';
import { flow, serverStage, names } from './flow.js';

addStrings({
  'dns.aa': ['Authoritative answer (aa)', '권한 있는 응답 (aa)'], 'dns.not_aa': ['Not authoritative: recursion / cache', '권한 없는 응답: 재귀 / 캐시'],
  'dns.flags_unread': ['Flags not read (no answer header)', '플래그를 읽지 못함 (응답 헤더 없음)'], 'dns.authority': ['Authority section (not part of the answer)', 'Authority 섹션 (응답 레코드 아님)'],
  'dns.views': ['This server uses views ({v}). They are read-only here: change records by editing the zone file.',
    '이 서버는 view 구성({v})을 씁니다. view 는 읽기만 지원합니다. 레코드 변경은 영역 파일을 직접 편집하세요.'],
  'dns.view_query': ['The server answers from the view that matches the address of the query, which may not be this one.',
    '서버는 질의를 보낸 주소에 맞는 view 로 답하므로, 여기서 고른 view 가 아닐 수 있습니다.'],
  'dns.conf_error': ['The effective configuration could not be read (named-checkconf -p). No zone list is shown.', '적용 설정을 읽지 못했습니다 (named-checkconf -p). 영역 목록을 표시하지 않습니다.'],
  'dns.zone': ['Zone', '영역'], 'dns.view': ['View', 'view'], 'dns.type': ['Type', '유형'], 'dns.kind': ['Direction', '방향'], 'dns.file': ['Zone file', '영역 파일'],
  'dns.records': ['Records', '레코드'], 'dns.serial': ['SOA serial', 'SOA serial'], 'dns.check': ['Zone check', '영역 검사'],
  'dns.forward': ['forward', '정방향'], 'dns.reverse': ['reverse', '역방향'], 'dns.lac': ['made by LAC', 'LAC 생성'],
  'dns.not_primary': ['not read ({type}: not the primary here)', '읽지 않음 ({type}: 이 서버가 원본이 아님)'], 'dns.unread': ['could not be read', '읽지 못함'], 'dns.in_view': ['in-view: the zone of view {view} is used', 'in-view: view {view} 의 영역을 그대로 사용'], 'dns.no_file': ['no file statement', 'file 문 없음'],
  'dns.unread_p': ['LAC could not read this zone file (named itself may be able to), so its records and its check are unknown.', 'LAC 가 이 영역 파일을 읽지 못했습니다(named 는 읽을 수 있을 수 있음). 레코드와 검사 결과를 알 수 없습니다.'],
  'dns.check_ok': ['OK', '정상'], 'dns.unread_n': ['{n} zone file(s) not read', '읽지 못한 영역 파일 {n}개'], 'dns.check_bad': ['failed', '실패'],
  'dns.no_zones': ['No zones of your own (only the built-in ones).', '직접 만든 영역이 없습니다 (기본 영역만 있음).'],
  'dns.zone_add': ['Add zone', '영역 추가'], 'dns.zone_remove': ['Remove zone', '영역 삭제'],
  'dns.zone_name': ['Zone (e.g. example.lan or 111.168.192.in-addr.arpa)', '영역 (예: example.lan 또는 111.168.192.in-addr.arpa)'],
  'dns.ns': ['Name server host', '네임 서버 호스트'], 'dns.ns_ip': ['Its IPv4 (glue A record, optional)', '그 IPv4 (glue A 레코드, 선택)'],
  'dns.rr_add': ['Add record', '레코드 추가'], 'dns.rr_remove': ['Remove', '삭제'], 'dns.name': ['Name', '이름'], 'dns.value': ['Value', '값'],
  'dns.compare': ['Compare', '비교'], 'dns.compare_t': ['Ask the server and compare with the zone file', '서버에 질의해 영역 파일과 비교'],
  'dns.in_file': ['In the zone file', '영역 파일의 값'], 'dns.answered': ['Answer of {server}', '{server} 의 응답'],
  'dns.same': ['Same', '같음'], 'dns.differs': ['Different', '다름'], 'dns.no_answer': ['No answer ({status})', '응답 없음 ({status})'],
  'dns.not_in_file': ['Not in the zone file', '영역 파일에 없음'], 'dns.unreadable': ['Zone file could not be read', '영역 파일을 읽지 못함'],
  'dns.differs_hint': ['A file that changed after the last reload, or a serial that was not raised, gives this.', '마지막으로 다시 읽은 뒤 파일이 바뀌었거나 serial 을 올리지 않으면 이렇게 보입니다.'],
  'dns.dynamic': ['dynamic', '동적'], 'dns.signed': ['signed', '서명'],
  'dns.file_view': ['This is the zone file (plus its journal for a dynamic zone). The server changes such a zone itself, so it may serve more than, or differ from, what is listed.', '여기 보이는 것은 영역 파일(동적 영역은 저널 포함)의 내용입니다. 서버가 스스로 바꾸는 영역이라 실제 응답에는 더 있거나 다를 수 있습니다.'],
  'dns.pick_zone': ['Zone to show', '표시할 영역'], 'dns.zone_gone': ['This server has no readable zone of that name.', '이 서버에는 그 이름의 읽을 수 있는 영역이 없습니다.'],
  'dns.query': ['Ask a DNS server (dig, run on the selected server)', 'DNS 서버에 질의 (dig, 선택한 서버에서 실행)'], 'dns.ask': ['Query', '질의'],
  'dns.server': ['Server to ask', '질의 대상 서버'], 'dns.answers': ['{n} answer record(s) from {server}', '{server} 의 응답 레코드 {n}개'],
  'dns.zones_n': ['{f} forward, {r} reverse', '정방향 {f}, 역방향 {r}'], 'dns.records_n': ['{n} in readable primary zones', '읽을 수 있는 primary 영역에 {n}개'],
  'dns.failed_n': ['{n} zone(s) failed the check', '검사에 실패한 영역 {n}개'], 'dns.state': ['Service now', '지금 서비스'], 'dns.state_on': ['named is running', 'named 실행 중'],
});

export const meta = { id: 'dns', title: ['DNS (BIND9)', 'DNS (BIND9)'], audit: 'dns.',
  desc: ['Zones and records as BIND reads them, compared with what the server answers.', 'BIND 가 읽는 그대로의 영역·레코드를 실제 응답과 비교합니다.'] };
export const load = api => api.get('/api/infra/dns');

const TYPES = ['A', 'AAAA', 'CNAME', 'MX', 'TXT', 'PTR', 'NS'];       // records LAC can add
const QTYPES = [...TYPES, 'SRV', 'SOA'];                               // what can be asked / compared
// header flags of the answer: aa = the server is authoritative for the name (BIND for its own zone); without it the answer
// came from recursion or a cache (systemd-resolved, a forwarder). Unread flags are said, not guessed.
const authBadge = (aa, flags) => aa == null ? h('span.badge.warn', t('dns.flags_unread'))
  : h('span.badge', { class: aa ? 'ok' : 'info', title: `flags: ${(flags || []).join(' ')}` }, aa ? t('dns.aa') : t('dns.not_aa'), h('span.mono.tiny', ` · ${(flags || []).join(' ')}`));
const short = (n, z) => n === z + '.' ? '@' : n.endsWith('.' + z + '.') ? n.slice(0, -(z.length + 2)) : n;
const mine = data => data.zones.filter(z => !(z.system ?? z.type === 'hint'));
const primary = z => z.type === 'master' || z.type === 'primary';
const editable = z => primary(z) && !z.view && !!z.file && !z.dynamic;    // a dynamic zone's file is BIND's to write
const changes = z => z.dynamic || z.signed;
const modeBadges = z => [z.dynamic ? h('span.badge.warn', t('dns.dynamic')) : null, z.signed ? h('span.badge', t('dns.signed')) : null];
const canAddZone = data => !data.views?.length;     // with views, a zone outside them breaks the whole configuration
const key = z => `${z.view || ''}/${z.zone}`;

/** What the whole console must say before any list: the configuration could not be read, or views are read-only. */
function banners(data) {
  return [data.error ? h('div.guard.deny', icon('alert'), h('div', h('b', t('dns.conf_error')), h('pre.mono.small', data.error))) : null,
    data.zones.some(z => z.view) ? h('div.guard.warn', icon('info'), h('div', t('dns.views', { v: [...new Set(data.zones.map(z => z.view).filter(Boolean))].join(', ') }))) : null];
}

const addZone = ws => ws.action({ action: 'dns.zone_add', title: t('dns.zone_add'), iconName: 'plus', values: { zone: 'lac-test.lan', ns: 'ns', ns_ip: '' },
  fields: [{ name: 'zone', label: t('dns.zone_name'), required: true }, { name: 'ns', label: t('dns.ns') }, { name: 'ns_ip', label: t('dns.ns_ip') }] });

const addRecord = (ws, z) => ws.action({ action: 'dns.record_add', title: `${t('dns.rr_add')}: ${z.zone}`, iconName: 'plus', fixed: { zone: z.zone },
  values: { name: 'www', type: 'A', value: '', ttl: 0 },
  fields: [{ name: 'name', label: t('dns.name'), required: true }, { name: 'type', label: t('dns.type'), type: 'select', options: TYPES.map(x => ({ value: x, label: x })) },
    { name: 'value', label: t('dns.value'), required: true, full: true }, { name: 'ttl', label: 'TTL (0 = $TTL)', type: 'number' }] });

function removeRecord(ws, z, r) {
  const value = r.type === 'TXT' ? r.value.replace(/^"|"$/g, '') : r.type === 'MX' ? r.value.replace(/\.$/, '')
    : r.value.replace(new RegExp(`\\.${z.zone.replace(/\./g, '\\.')}\\.$`), '');
  return ws.action({ action: 'dns.record_remove', title: `${t('dns.rr_remove')}: ${short(r.name, z.zone)} ${r.type}`, iconName: 'x',
    fixed: { zone: z.zone, name: short(r.name, z.zone), type: r.type, value, ttl: 0 } });
}

async function compare(ws, z, r) {
  const box = h('div', loading());
  ws.detail(`${r.name} ${r.type}`, box);
  let d;
  try {
    d = await ws.get('/api/infra/dns/compare', { zone: z.zone, name: r.name, type: r.type, view: z.view || '' });
  } catch (e) {
    clear(box, h('div.guard.deny', icon('alert'), h('div', String(e.detail || e))));
    return;
  }
  const list = values => values.length ? h('pre.code.plain.small', values.join('\n')) : h('div.muted.small', '—');
  clear(box, h('div.stack', { style: { gap: '10px' } },
    z.view ? h('div.guard.warn', icon('info'), h('div', t('dns.view_query'))) : null,
    h('div', h('span.badge', { class: d.match === 'same' ? 'ok' : d.match === 'differs' ? 'err' : 'warn' }, t(`dns.${d.match}`, { status: d.answer.status || '?' }))),
    h('div.row', { style: { gap: '8px', alignItems: 'center' } }, h('b.small', t('dns.in_file')), prov('config')), list(d.file),
    h('div.row', { style: { gap: '8px', alignItems: 'center' } }, h('b.small', t('dns.answered', { server: d.answer.answered_by || d.answer.server })), authBadge(d.answer.authoritative, d.answer.flags), prov('probe')), list(d.answer.values),
    d.dynamic || d.signed ? h('p.small.muted', t('dns.file_view')) : d.match === 'differs' ? h('p.small.muted', t('dns.differs_hint')) : null,
    sourceLine(d._source)));
}

const recordsCell = z => z.records ? String(z.records.length)
  : h('span.muted', z.unread || (primary(z) && z.check) ? t('dns.unread') : z.in_view ? t('dns.in_view', { view: z.in_view })
    : primary(z) ? t('dns.no_file') : t('dns.not_primary', { type: z.type || '?' }));

function zoneTable(data, ws) {
  const table = dataTable({ key: 'key', pageSize: 100, empty: t('dns.no_zones'), onRow: z => ws.go('records', { zone: z.zone, view: z.view || '' }),
    columns: [
      { key: 'zone', label: t('dns.zone'), sort: true, render: z => h('div', h('b.mono', { style: { overflowWrap: 'anywhere' } }, z.zone),
        h('div.row', { style: { gap: '4px', flexWrap: 'wrap', alignItems: 'center' } }, h('span.small.muted', t(`dns.${z.kind}`)),
          z.view ? h('span.badge', `${t('dns.view')} ${z.view}`) : null, ...modeBadges(z), z.lac ? h('span.badge.info', t('dns.lac')) : null)) },
      { key: 'type', label: t('dns.type'), render: z => h('span.badge', z.type) },
      { key: 'records', label: t('dns.records'), render: z => h('div.row', { style: { gap: '6px', flexWrap: 'wrap', alignItems: 'center' } }, recordsCell(z),
        z.check ? h('span.badge', { class: z.check.ok ? 'ok' : 'err' }, t(z.check.ok ? 'dns.check_ok' : 'dns.check_bad')) : null) },
      { key: 'serial', label: t('dns.serial'), render: z => h('span.mono.small', z.soa?.serial ?? '—') },
      { key: 'file', label: t('dns.file'), render: z => z.file && !z.system ? h('div', h('div.mono.tiny', { style: { overflowWrap: 'anywhere' } }, z.path || z.file),
        primary(z) ? h('div.row', { style: { gap: '4px', flexWrap: 'wrap' } },
          h('button.btn.sm.ghost', { onclick: () => ws.openFile(z.path || z.file) }, icon('eye', 'sm'), t('inf.cfg_open')),
          h('button.btn.sm.ghost', { onclick: () => ws.openFile(z.path || z.file, true) }, icon('edit', 'sm'), t('inf.cfg_edit')),
          z.lac && !z.view ? h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'dns.zone_remove', title: `${t('dns.zone_remove')}: ${z.zone}`, iconName: 'x', fixed: { zone: z.zone } }) }, t('dns.zone_remove')) : null) : null) : '—' }] });
  table.setRows(mine(data).map(z => ({ ...z, key: key(z) })));
  return table.el;
}

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    const zones = mine(data);
    const failed = zones.filter(z => z.check && !z.check.ok).length;
    const unread = zones.filter(z => z.unread).length;    // not read is not "passed": the overview says so, and the record total is partial
    el.append(...banners(data).filter(Boolean));
    if (data.error) return;
    el.append(card(t('flow.title'), flow(ws, [serverStage(ws, 'named'),
      { label: t('dns.zone'), kind: 'loaded', tab: 'zones', value: String(zones.length), sub: names(zones.map(z => z.view ? `${z.zone} (${z.view})` : z.zone)) },
      { label: t('dns.records'), kind: 'config', tab: 'records', unknown: zones.length > 0 && unread === zones.length,
        value: String(zones.reduce((a, z) => a + (z.records?.length || 0), 0)), sub: unread ? t('dns.unread_n', { n: unread }) : '' },
      { label: t('flow.answer'), kind: 'probe', tab: 'query', idle: true, value: t('flow.not_sent'), sub: 'dig @127.0.0.1' }])));
    el.append(card(t('dns.zone'), kv([
      [t('dns.zone'), t('dns.zones_n', { f: zones.filter(z => z.kind !== 'reverse').length, r: zones.filter(z => z.kind === 'reverse').length })],
      [t('dns.records'), [t('dns.records_n', { n: zones.reduce((a, z) => a + (z.records?.length || 0), 0) }), unread ? h('span.muted.small', ` (${t('dns.unread_n', { n: unread })})`) : null]],
      [t('dns.check'), h('div.row', { style: { gap: '6px' } }, failed ? h('span.badge.err', t('dns.failed_n', { n: failed })) : null,
        unread ? h('span.badge.warn', t('dns.unread_n', { n: unread })) : null, !failed && !unread ? h('span.badge.ok', t('dns.check_ok')) : null)],
      [t('dns.state'), ws.running() ? h('div.row', { style: { gap: '8px' } }, h('span.badge.ok', t('dns.state_on')), prov('runtime')) : ws.notRunning()]]),
    { actions: [prov('loaded'), canAddZone(data) ? h('button.btn.sm.primary', { onclick: () => addZone(ws) }, icon('plus', 'sm'), t('dns.zone_add')) : null] }));
  } },
  { id: 'zones', label: ['Zones', '영역'], icon: 'network', render(el, data, ws) {
    el.append(...banners(data).filter(Boolean));
    if (data.error) return;
    el.append(card(t('dns.zone'), zoneTable(data, ws), { flush: true, cls: 'stack-table', actions: [prov('loaded'), canAddZone(data) ? h('button.btn.sm.primary', { onclick: () => addZone(ws) }, icon('plus', 'sm'), t('dns.zone_add')) : null] }));
  } },
  { id: 'records', label: ['Records', '레코드'], icon: 'database', render(el, data, ws) {
    el.append(...banners(data).filter(Boolean));
    if (data.error) return;
    const readable = mine(data).filter(z => z.records);
    if (!readable.length) return void el.append(h('div.muted.small', mine(data).some(z => primary(z) && z.check && !z.check.ok) ? t('dns.unread') : t('dns.no_zones')));
    const asked = ws.params.zone ? readable.find(z => z.zone === ws.params.zone && (!ws.params.view || z.view === ws.params.view)) : readable[0];
    const select = h('select.input', { 'aria-label': t('dns.pick_zone'), onchange: e => { const z = readable.find(x => key(x) === e.target.value); ws.go('records', { zone: z.zone, view: z.view || '' }); } },
      readable.map(z => h('option', { value: key(z), selected: z === asked ? '' : null }, z.view ? `${z.zone} (${z.view})` : z.zone)));
    if (!asked) return void el.append(h('div.guard.warn', icon('alert'), h('div', t('dns.zone_gone'), ' ', h('b.mono', ws.params.zone))), select);
    const z = asked;
    const lac = new Set((z.lac_records || []).map(k => k.split(' ').slice(0, 2).join(' ')));
    const table = dataTable({ key: 'key', pageSize: 200, columns: [
      { key: 'label', label: t('dns.name'), sort: true, render: r => h('span.mono.small', { style: { overflowWrap: 'anywhere' } }, r.label) },
      { key: 'ttl', label: 'TTL', num: true, render: r => h('span.mono.tiny', r.ttl) },
      { key: 'type', label: t('dns.type'), sort: true, render: r => h('span.badge', r.type) },
      { key: 'value', label: t('dns.value'), render: r => h('span.mono.small', { style: { overflowWrap: 'anywhere' } }, r.value) },
      { key: 'ops', label: '', render: r => h('div.row', { style: { gap: '4px', flexWrap: 'wrap' } },
        QTYPES.includes(r.type) && ws.running() ? h('button.btn.sm.ghost', { title: t('dns.compare_t'), onclick: () => compare(ws, z, r) }, t('dns.compare')) : null,
        editable(z) && lac.has(`${r.label} ${r.type}`) ? h('button.btn.sm.ghost', { onclick: () => removeRecord(ws, z, r) }, t('dns.rr_remove')) : null) }] });
    table.setRows(z.records.map((r, i) => ({ ...r, label: short(r.name, z.zone), key: i })));
    el.append(h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } }, h('span.small.muted', t('dns.pick_zone')), select,
      ...modeBadges(z), ws.running() ? null : ws.notRunning()),
    changes(z) ? h('div.guard.warn', icon('info'), h('div', t('dns.file_view'))) : null,
    card(z.zone, table.el, { flush: true, cls: 'stack-table', actions: [prov('config'), editable(z) ? h('button.btn.sm.primary', { onclick: () => addRecord(ws, z) }, icon('plus', 'sm'), t('dns.rr_add')) : null] }));
  } },
  { id: 'query', label: ['Query', '질의'], icon: 'search', render(el, data, ws) {
    const name = h('input.input', { value: ws.params.name || '', placeholder: 'www.example.lan', 'aria-label': t('dns.name'), style: { width: '240px', maxWidth: '100%' } });
    const type = h('select.input', { 'aria-label': t('dns.type') }, QTYPES.map(x => h('option', { value: x }, x)));
    const server = h('input.input', { value: '127.0.0.1', 'aria-label': t('dns.server'), style: { width: '160px', maxWidth: '100%' } });
    const out = h('div');
    const ask = async () => {
      clear(out, loading());
      try {
        const r = await ws.get('/api/infra/dns/query', { name: name.value.trim(), type: type.value, server: server.value.trim() });
        clear(out, h('div.stack', { style: { gap: '8px' } }, h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } },
          h('span.badge', { class: r.status === 'NOERROR' && r.answer.length ? 'ok' : r.status === 'NOERROR' ? 'warn' : 'err' }, r.status || `exit ${r.returncode}`),
          h('span.small.muted', t('dns.answers', { n: r.answer.length, server: r.server || server.value.trim() })), authBadge(r.authoritative, r.flags), prov('probe')),
        r.answer.length ? h('pre.code.plain.small', r.answer.join('\n')) : null,
        r.authority?.length ? [h('div.tiny.muted', t('dns.authority')), h('pre.code.plain.small', r.authority.join('\n'))] : null, sourceLine(r._source)));
      } catch (e) {
        clear(out, h('div.guard.deny', icon('alert'), h('div', String(e.detail || e))));
      }
    };
    el.append(card(t('dns.query'), h('div.stack', { style: { gap: '10px' } },
      h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } }, h('span.mono.small', 'dig @'), server, name, type, h('button.btn.sm.primary', { onclick: ask }, t('dns.ask'))),
      data.zones.some(z => z.view) ? h('p.small.muted', t('dns.view_query')) : null, out)));
  } },
  { id: 'check', label: ['Checks', '검사'], icon: 'check', render(el, data) {
    el.append(...banners(data).filter(Boolean));
    if (data.error) return;
    const checked = mine(data).filter(z => z.check || z.unread);
    el.append(card(t('dns.check'), checked.length ? h('div.stack', { style: { gap: '8px' } }, checked.map(z => h('div',
      h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } },
        z.unread ? h('span.badge.warn', t('dns.unread')) : h('span.badge', { class: z.check.ok ? 'ok' : 'err' }, t(z.check.ok ? 'dns.check_ok' : 'dns.check_bad')),
        h('b.mono', z.view ? `${z.zone} (${z.view})` : z.zone), h('span.mono.tiny.muted', { style: { overflowWrap: 'anywhere' } }, `named-checkzone ${z.zone} ${z.path || z.file}`)),
      z.unread ? [h('div.small.muted', t('dns.unread_p')), h('pre.code.plain.small', z.unread)] : z.check.ok ? null : h('pre.code.plain.small', z.check.output)))) : h('div.muted.small', t('dns.no_zones')), { actions: [prov('config')] }));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    el.append(h('div', prov('history')));
    ws.logs(el, { unit: 'named.service' });
  } },
];
