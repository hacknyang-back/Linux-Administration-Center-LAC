// Time synchronisation console, with date and time zone of the selected server. timesyncd and chrony report different
// quantities in different units: each is shown in its own words, never forced into one column.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, sourceLine } from '../ui.js';
import { listCard, mono, badge, row, warn } from './common.js';
import { prov } from './prov.js';
import { diagram } from './flow.js';
import { timeChains } from './relations.js';

addStrings({
  'tm.map': ['Where the time comes from and where it goes', '시간이 오는 곳과 가는 곳'], 'tm.sync_now': ['Synchronise now', '지금 동기화'],
  'tm.allowed': ['Allowed to ask', '요청 허용 대상'], 'tm.clients': ['Clients actually asking', '실제 요청한 클라이언트'],
  'tm.clients_unverified': ['not verified (chronyc clients needs root)', '확인 못 함 (chronyc clients 는 root 필요)'],
  'tm.not_serving': ['serves no one (no allow line)', '아무에게도 제공 안 함 (allow 없음)'],
  'tm.daemon': ['Time daemon running', '실행 중인 시간 데몬'], 'tm.none': ['no time daemon is running', '실행 중인 시간 데몬 없음'], 'tm.synced': ['Clock synchronized (timedatectl)', '시계 동기화됨 (timedatectl)'],
  'tm.yes': ['yes', '예'], 'tm.no': ['no', '아니요'], 'tm.unknown_show': ['timedatectl did not answer.', 'timedatectl 이 응답하지 않았습니다.'],
  'tm.sources': ['Sources (chronyc sources)', '소스 (chronyc sources)'], 'tm.no_sources': ['chrony lists no source.', 'chrony 에 소스가 없습니다.'],
  'tm.chrony_unknown': ['chronyc did not answer, so sources and offsets are unknown.', 'chronyc 가 응답하지 않아 소스와 오프셋을 알 수 없습니다.'],
  'tm.state': ['State', '상태'], 'tm.source': ['Source', '소스'], 'tm.stratum': ['Stratum', 'Stratum'], 'tm.reach': ['Reach (last 8 polls)', '도달 (최근 8회)'], 'tm.offset_s': ['Offset (seconds)', '오프셋 (초)'],
  'tm.tracking': ['Tracking (chronyc tracking)', '추적 (chronyc tracking)'], 'tm.timesync': ['timesyncd (timedatectl timesync-status)', 'timesyncd (timedatectl timesync-status)'],
  'tm.serving': ['Serving other hosts', '다른 호스트에 제공'], 'tm.zone': ['Time zone', '시간대'], 'tm.local': ['Local time', '지역 시간'], 'tm.utc': ['UTC', 'UTC'], 'tm.rtc': ['RTC in local time', 'RTC 지역 시간 사용'],
  'tm.change_zone': ['Change time zone', '시간대 변경'], 'tm.tz_help': ['The system clock runs in UTC; the time zone only changes how local time is shown (and logged).', '시스템 시계는 UTC 로 동작하고, 시간대는 지역 시간 표시(와 로그)만 바꿉니다.'],
});

addStrings({
  'inf.time': ['Time synchronisation', '시간 동기화'],
  'inf.time_desc': ['Read live: timedatectl show, and for chrony chronyc -N sources / tracking (state * = selected, reach = last 8 polls), for systemd-timesyncd timedatectl timesync-status. Upstream sources → this server → clients it serves (chrony allow, 123/udp).',
    '실시간 조회: timedatectl show, chrony 는 chronyc -N sources / tracking (상태 * = 선택됨, reach = 최근 8번 폴링), systemd-timesyncd 는 timedatectl timesync-status. 상위 소스 → 이 서버 → 이 서버가 시간을 주는 클라이언트(chrony allow, 123/udp).'],
  'inf.time_client_only': ['client only (timesyncd cannot serve time)', '클라이언트 전용 (timesyncd 는 시간 제공 불가)'],
  'inf.time_src_add': ['Add NTP source', 'NTP 소스 추가'],
  'inf.time_host': ['NTP server (host or IP)', 'NTP 서버 (호스트 또는 IP)'],
  'inf.time_allow_add': ['Serve a network', '네트워크에 시간 제공'],
  'inf.time_net': ['Network (e.g. 192.168.111.0/24)', '네트워크 (예: 192.168.111.0/24)'],
  'inf.time_install_chrony': ['Install chrony (replaces timesyncd)', 'chrony 설치 (timesyncd 대체)'],
});

export const meta = { id: 'time', title: ['Time synchronisation', '시간 동기화'], audit: 'time', client: true,
  desc: ['Where the clock gets its time, date and time zone of the server.', '서버가 시간을 받아 오는 곳과 날짜·시간대를 봅니다.'] };
export const load = async api => {
  const [sync, clock] = await Promise.all([api.get('/api/infra/time'), api.get('/api/sysconf/time')]);
  return { ...sync, clock, _source: [...(sync._source || []), ...(clock._source || [])] };
};

const act = (ws, action, title, o = {}) => ws.action({ action, title, iconName: 'clock', ...o });
const reach = r => h('span.mono.tiny', { title: `reach ${r.toString(8)} (octal)` }, r.toString(2).padStart(8, '0').replace(/1/g, '●').replace(/0/g, '○'));
const synced = data => data.show.NTPSynchronized === undefined ? t('svc.unknown') : data.show.NTPSynchronized === 'yes' ? t('tm.yes') : t('tm.no');

// who this server gives the time to: the allow lines are configuration; who really asks is not readable without root
function servingChains(data) {
  if (data.daemon !== 'chrony') return [];
  const me = { label: t('rel.server'), value: 'chrony', kind: 'runtime' };
  const open = data.port123 === null ? t('svc.unknown') : data.port123 ? '123/udp open' : '123/udp closed';
  if (data.allow === null) return [[me, { label: t('tm.allowed'), unknown: true, sub: open }]];
  if (!data.allow.length) return [[me, { label: t('tm.allowed'), value: t('tm.not_serving'), sub: open, kind: 'config' }]];
  return data.allow.map(n => [me, { label: t('tm.allowed'), value: n, sub: open, kind: 'config', tab: 'sources' },
    { label: t('tm.clients'), value: t('tm.clients_unverified'), link: 'unv', idle: true }]);
}

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    const known = data.show.NTPSynchronized !== undefined;
    el.append(card(t('inf.time'), kv([[t('tm.daemon'), data.daemon ? mono(data.daemon) : t(data.daemon_unknown ? 'svc.unknown' : 'tm.none')],
      [t('tm.synced'), badge(!known ? '' : data.show.NTPSynchronized === 'yes' ? 'ok' : 'warn', synced(data))], ['NTP', mono(data.show.NTP)], [t('tm.zone'), mono(data.show.Timezone)]]),
    { actions: [prov('runtime')] }));
    if (!known) el.append(warn(t('tm.unknown_show')));
    if (data.daemon) el.append(card(t('tm.map'), diagram(ws, [...timeChains(data), ...servingChains(data)])));
    el.append(row(
      // only a running client can be asked to sync; which one decides the commands (chronyc / restart timesyncd)
      data.daemon && ws.running() ? h('button.btn.sm.primary', { onclick: () => act(ws, 'time.sync_now', t('tm.sync_now')) }, icon('refresh', 'sm'), t('tm.sync_now')) : null,
      data.show.CanNTP === 'yes' ? h('button.btn.sm', { onclick: () => act(ws, 'time.set_ntp', `timedatectl set-ntp ${data.show.NTP === 'yes' ? 'false' : 'true'}`, { fixed: { enabled: data.show.NTP !== 'yes' } }) }, `set-ntp ${data.show.NTP === 'yes' ? 'false' : 'true'}`) : null,
      data.chrony_installed ? null : h('button.btn.sm', { onclick: () => act(ws, 'package.install', 'chrony', { fixed: { packages: ['chrony'] } }) }, icon('package', 'sm'), t('inf.time_install_chrony'))),
    h('p.small.muted', t('inf.time_desc')));
  } },
  { id: 'sources', label: ['Sources', '소스'], icon: 'network', render(el, data, ws) {
    const lacSrc = new Set(data.lac_sources || []), lacAllow = new Set(data.lac_allow || []);
    const remove = (action, title, fixed) => h('button.btn.sm.danger', { onclick: () => act(ws, action, `${t('inf.nfs_remove')}: ${title}`, { fixed }) }, t('inf.nfs_remove'));
    if (data.daemon === 'chrony') {
      if (data.sources === null) el.append(warn(t('tm.chrony_unknown')));
      el.append(listCard(t('tm.sources'), [
        { key: 'state_text', label: t('tm.state'), render: r => badge(r.state === '*' ? 'ok' : r.state === '?' || r.state === 'x' ? 'err' : '', `${r.state} ${r.state_text}`) },
        { key: 'name', label: t('tm.source'), sort: true, render: r => h('b.mono.small', r.name) }, { key: 'stratum', label: t('tm.stratum'), render: r => mono(r.stratum) },
        { key: 'reach', label: t('tm.reach'), render: r => reach(r.reach) }, { key: 'offset', label: t('tm.offset_s'), render: r => mono(r.offset) },
        { key: 'ops', label: '', render: r => lacSrc.has(r.name) ? remove('time.source_remove', r.name, { host: r.name }) : null }],
      data.sources, { empty: t('tm.no_sources'), kind: 'runtime', key: 'n' }));
      if (data.tracking === null && data.sources !== null) el.append(warn(t('tm.chrony_unknown')));
      if (data.tracking) el.append(card(t('tm.tracking'), kv(Object.entries(data.tracking).map(([k, v]) => [k, mono(v)])), { actions: [prov('runtime')] }));
      el.append(card(t('tm.serving'), h('div.stack', { style: { gap: '8px' } }, row(data.port123 === null ? badge('', `123/udp: ${t('svc.unknown')}`) : badge(data.port123 ? 'ok' : '', data.port123 ? '123/udp open' : '123/udp closed')),
        data.allow === null ? h('div.muted.small', `allow: ${t('svc.unknown')}`) : null, ...(data.allow || []).map(n => row(mono(`allow ${n}`), lacAllow.has(n) ? remove('time.allow_remove', `allow ${n}`, { network: n }) : null))), { actions: [prov('config')] }));
    } else if (data.timesync) {
      el.append(card(t('tm.timesync'), kv(Object.entries(data.timesync).map(([k, v]) => [k, mono(v)])), { actions: [prov('runtime')] }), h('p.small.muted', t('inf.time_client_only')));
    } else {
      el.append(h('div.muted.small', t(data.daemon === 'systemd-timesyncd' || data.daemon_unknown ? 'svc.unknown' : 'tm.none')));
    }
    if (data.chrony_installed) el.append(row(
      h('button.btn.sm', { onclick: () => act(ws, 'time.source_add', t('inf.time_src_add'), { values: { host: '', kind: 'server', iburst: true },
        fields: [{ name: 'host', label: t('inf.time_host'), required: true }, { name: 'kind', label: 'server / pool', type: 'select', options: ['server', 'pool'].map(x => ({ value: x, label: x })) }, { name: 'iburst', label: 'iburst', type: 'checkbox' }] }) }, icon('plus', 'sm'), t('inf.time_src_add')),
      h('button.btn.sm', { onclick: () => act(ws, 'time.allow_add', t('inf.time_allow_add'), { values: { network: '' }, fields: [{ name: 'network', label: t('inf.time_net'), required: true }] }) }, icon('plus', 'sm'), t('inf.time_allow_add'))));
    el.append(sourceLine(data._source));
  } },
  { id: 'clock', label: ['Date and time', '날짜와 시간'], icon: 'clock', render(el, data, ws) {
    const c = data.clock;
    const change = () => act(ws, 'timezone.set', t('tm.change_zone'), { values: { timezone: c.timezone },
      fields: [{ name: 'timezone', label: t('tm.zone'), type: 'select', full: true, options: c.zones.map(z => ({ value: z, label: z })) }] });
    el.append(card(t('tm.zone'), kv([[t('tm.zone'), mono(c.timezone)], [t('tm.local'), mono(c.now)], [t('tm.utc'), mono(c.utc)], [t('tm.rtc'), mono(c.local_rtc)]]),
      { iconName: 'clock', actions: [prov('runtime'), h('button.btn.sm.primary', { onclick: change }, t('tm.change_zone'))] }),
    h('p.small.muted', t('tm.tz_help')), sourceLine(c._source));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    el.append(h('div', prov('history')));
    ws.logs(el, { unit: data.daemon === 'chrony' ? 'chrony.service' : 'systemd-timesyncd.service' });
  } },
];
