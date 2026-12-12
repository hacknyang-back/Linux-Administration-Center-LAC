// Nginx and Apache consoles (one layout, two servers). Sites are what the server itself loaded (nginx -T /
// apache2ctl -S). A proxy target in a configuration says nothing about whether it answers: that is only shown after a
// real request, in its own place.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, clear, loading, sourceLine, fmt } from '../ui.js';
import { listCard, mono, badge, row, warn, deny, wrap, httpBox } from './common.js';
import { prov } from './prov.js';
import { flow, diagram, serverStage, names } from './flow.js';
import { proxyChains } from './relations.js';

addStrings({
  'web.sites': ['Sites the server loaded', '서버가 읽은 사이트'], 'web.no_sites': ['No site.', '사이트가 없습니다.'],
  'web.check_failed': ['The configuration test failed; the list may be incomplete or unknown.', '설정 검사에 실패해 목록이 불완전하거나 알 수 없습니다.'],
  'web.includes': ['This block includes other files, so this is only a part of the site: {f}', '이 블록은 다른 파일을 포함하므로 사이트의 일부만 보입니다: {f}'],
  'web.unread': ['The file of this site could not be read, so its root, proxy targets, certificate and logs are unknown.', '이 사이트의 파일을 읽지 못해 문서 루트, 프록시 대상, 인증서, 로그를 알 수 없습니다.'],
  'web.tls_outer': ['HTTPS — certificate set outside this block', 'HTTPS — 인증서는 상위 블록에 설정'],
  'web.partial': ['partial', '일부'], 'web.tls': ['HTTPS certificate', 'HTTPS 인증서'], 'web.no_tls': ['No certificate in this block', '이 블록에는 인증서 설정 없음'],
  'web.days': ['{n} days left', '{n}일 남음'], 'web.expired': ['expired', '만료됨'], 'web.cert_error': ['certificate could not be read', '인증서를 읽지 못함'],
  'web.logs': ['Log files', '로그 파일'], 'web.default': ['distribution default', '배포판 기본값'],
  'web.targets': ['Proxy targets written in the configuration', '설정에 적힌 프록시 대상'], 'web.not_probed': ['not checked', '확인 안 함'],
  'web.probe_target': ['Request from the server', '서버에서 요청'], 'web.no_targets': ['No proxy target.', '프록시 대상이 없습니다.'],
  'web.root': ['Document root', '문서 루트'],
  'web.proxy_map': ['Reverse proxy relations', '리버스 프록시 관계'],
  'web.open_file': ['Configuration file of this site', '이 사이트의 설정 파일'],
});

const KINDS = {
  nginx: {
    title: ['Nginx', 'Nginx'], audit: 'web.', key: 'servers', unit: 'nginx.service', check: 'nginx -T', intro: 'inf.ngx_desc', add: 'inf.ngx_add',
    remove: 'web.site_remove', lacName: f => (f.match(/\/lac-([a-z0-9-]+)$/) || [])[1],
    names: s => s.server_name.join(' ') || '_', listen: s => s.listen, proxy: s => s.proxy_pass,
    site: ws => ws.action({ action: 'web.site_set', title: t('inf.ngx_add'), iconName: 'server',
      values: { name: 'test', port: 8081, server_names: ['_'], mode: 'proxy', root: '', upstream: 'http://127.0.0.1:8080', tls: 'off' },
      fields: [{ name: 'name', label: t('inf.ngx_name'), required: true }, { name: 'port', label: 'listen', type: 'number' }, { name: 'server_names', label: 'server_name', type: 'list' },
        { name: 'mode', label: t('inf.ngx_mode'), type: 'select', options: [{ value: 'proxy', label: 'reverse proxy (proxy_pass)' }, { value: 'static', label: 'static (root)' }] },
        { name: 'tls', label: 'HTTPS', type: 'select', options: [{ value: 'off', label: t('inf.ngx_tls_off') }, { value: 'self-signed', label: t('inf.ngx_tls_self') }], help: t('inf.ngx_tls_help') },
        { name: 'upstream', label: 'proxy_pass', full: true }, { name: 'root', label: 'root', full: true }] }),
  },
  apache: {
    title: ['Apache', 'Apache'], audit: 'apache.', key: 'vhosts', unit: 'apache2.service', check: 'apache2ctl -S', intro: 'inf.ap_desc', add: 'inf.ap_add',
    remove: 'apache.site_remove', lacName: f => (f.match(/\/lac-([a-z0-9-]+)\.conf$/) || [])[1],
    names: v => [v.name, ...v.aliases].join(' '), listen: v => [v.addr], proxy: v => v.proxy,
    site: ws => ws.action({ action: 'apache.site_set', title: t('inf.ap_add'), iconName: 'server',
      values: { name: 'test', port: 8083, server_names: ['_'], mode: 'proxy', root: '', upstream: 'http://127.0.0.1:8080' },
      fields: [{ name: 'name', label: t('inf.ngx_name'), required: true }, { name: 'port', label: 'Listen / <VirtualHost *:port>', type: 'number' },
        { name: 'server_names', label: 'ServerName / ServerAlias', type: 'list' },
        { name: 'mode', label: t('inf.ngx_mode'), type: 'select', options: [{ value: 'proxy', label: 'reverse proxy (ProxyPass)' }, { value: 'static', label: 'static (DocumentRoot)' }] },
        { name: 'upstream', label: 'ProxyPass', full: true }, { name: 'root', label: 'DocumentRoot', full: true }] }),
  },
};

/** http(s) targets LAC can request with curl; an upstream name or a unix socket is shown but not requested. */
const requestable = url => /^https?:\/\/[A-Za-z0-9.-]+(:\d+)?(\/[A-Za-z0-9._~/-]*)?$/.test(url);

const unknown = () => h('span.muted.small', t('svc.unknown'));

// listens with TLS (nginx 'listen 443 ssl', an Apache host on :443) although this block names no certificate
const https = listen => listen.some(l => /\bssl\b|(^|:)443\b/.test(l));

function tlsBadge(tls) {
  if (!tls) return h('span.muted.small', '—');
  if (tls.error) return badge('warn', t('web.cert_error'));
  if (tls.days_left === null) return badge('', tls.not_after);
  return badge(tls.days_left < 0 ? 'err' : tls.days_left < 30 ? 'warn' : 'ok', tls.days_left < 0 ? t('web.expired') : t('web.days', { n: tls.days_left }));
}

addStrings({
  'inf.nfs_manual': ['edit by hand', '직접 편집한 항목'],
  'inf.ngx_desc': ['Server blocks from nginx -T (root): the whole configuration nginx really loads, with the file each one comes from. LAC sites are sites-available/lac-NAME + a link in sites-enabled; nginx -t checks the whole configuration before the reload and a failed change is undone.',
    'nginx -T(root)의 server 블록 — nginx 가 실제로 읽는 전체 설정과 각 블록의 파일입니다. LAC 사이트는 sites-available/lac-이름 + sites-enabled 링크이며, reload 전에 nginx -t 로 전체 설정을 검사하고 실패한 변경은 되돌립니다.'],
  'inf.ngx_add': ['Add site', '사이트 추가'],
  'inf.ngx_name': ['Site name (file lac-NAME)', '사이트 이름 (파일 lac-이름)'],
  'inf.ngx_mode': ['Type', '종류'],
  'inf.http_fail': ['no HTTP answer', 'HTTP 응답 없음'],
  'inf.ap_add': ['Add Apache site', 'Apache 사이트 추가'],
  'inf.ap_desc': ['Virtual hosts from apache2ctl -S (root): what Apache really loaded, with the file and line each comes from. LAC sites are sites-available/lac-NAME.conf enabled with a2ensite; apache2ctl configtest checks the whole configuration before the reload and a failed change is undone. A port other than 80 gets its own Listen line.',
    'apache2ctl -S(root)로 읽은 가상 호스트: Apache 가 실제로 읽은 설정과 그 파일·줄. LAC 사이트는 sites-available/lac-이름.conf 를 a2ensite 로 활성화하며, reload 전에 apache2ctl configtest 로 전체 설정을 검사하고 실패하면 되돌립니다. 80 이 아닌 포트는 Listen 줄을 따로 추가합니다.'],
  'inf.ngx_tls_off': ['off (HTTP)', '사용 안 함 (HTTP)'],
  'inf.ngx_tls_self': ['self-signed certificate', '자체 서명 인증서'],
  'inf.ngx_tls_help': ['Self-signed: openssl makes /etc/ssl/lac/nginx-NAME.crt/.key (CN = first server_name, 365 days); browsers warn because no CA signed it. Use port 443 or another free port.', '자체 서명: openssl 로 /etc/ssl/lac/nginx-이름.crt/.key 를 만듭니다 (CN = 첫 server_name, 365일). CA 서명이 없어 브라우저가 경고합니다. 443 또는 비어 있는 다른 포트를 쓰세요.'],
});

export function webConsole(kind) {
  const K = KINDS[kind];
  const meta = { id: kind, title: K.title, audit: K.audit,
    desc: ['Sites as the server loaded them, their certificates and logs, and real HTTP requests.', '서버가 읽은 사이트와 인증서·로그, 그리고 실제 HTTP 요청을 봅니다.'] };
  const sites = data => data[K.key];
  const banners = (data, ws) => [data.error ? ws.blocked(data.error) : null,
    data.check && !data.check.ok ? deny(t('web.check_failed'), h('pre.mono.small', data.check.output)) : null].filter(Boolean);

  function detail(ws, s) {
    const name = K.names(s);
    ws.detail(name, h('div.stack', { style: { gap: '10px' } },
      s.unread ? warn(t('web.unread'), h('div.small.mono', s.unread)) : null,
      s.includes?.length ? warn(t('web.includes', { f: s.includes.join(', ') })) : null,
      s.unread ? kv([['listen', mono(K.listen(s).join(', '))], ['server name', mono(name)]]) : kv([['listen', mono(K.listen(s).join(', '))], ['server name', mono(name)], [t('web.root'), mono(s.root)],
        [t('web.targets'), K.proxy(s).length ? h('div', K.proxy(s).map(p => row(mono(p), badge('', t('web.not_probed'))))) : '—'],
        [t('web.tls'), s.tls ? h('div', row(tlsBadge(s.tls), mono(s.tls.cert)), h('div.tiny.muted', { style: wrap }, s.tls.error || `${s.tls.subject || ''} · ${s.tls.not_after}`)) : https(K.listen(s)) ? t('web.tls_outer') : t('web.no_tls')],
        [t('web.logs'), h('div', ['access', 'error'].map(k => row(h('span.tiny.muted', k), mono(s.logs[k]), s.logs.default.includes(k) ? badge('', t('web.default')) : null)))]]),
      h('b.small', t('web.open_file')), row(mono(s.line ? `${s.file}:${s.line}` : s.file),
        h('button.btn.sm', { onclick: () => ws.openFile(s.file) }, icon('eye', 'sm'), t('inf.cfg_open')),
        h('button.btn.sm', { onclick: () => ws.openFile(s.file, true) }, icon('edit', 'sm'), t('inf.cfg_edit')))));
  }

  const tabs = [
    { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
      el.append(...banners(data, ws));
      const ss = sites(data), targets = ss && [...new Set(ss.flatMap(K.proxy))];
      el.append(card(t('flow.title'), flow(ws, [serverStage(ws, kind === 'nginx' ? 'nginx' : 'apache2'),
        { label: t('flow.vhost'), kind: 'loaded', tab: 'sites', unknown: !ss, value: ss && String(ss.length), sub: ss && names(ss.map(K.names)) },
        { label: t('flow.proxy'), kind: 'loaded', tab: 'sites', unknown: !ss, value: targets && String(targets.length), sub: targets && names(targets, 2) },
        { label: t('flow.answer'), kind: 'probe', tab: 'probe', idle: true, value: t('flow.not_sent'), sub: 'HTTP' }])));
      el.append(card(t('web.proxy_map'), data.proxies === null || data.proxies === undefined ? h('div.muted.small', t('svc.unknown'))
        : h('div.stack', { style: { gap: '8px' } },
          data.proxies.length ? diagram(ws, proxyChains(data.proxies)) : h('div.muted.small', t(data.proxies_partial ? 'svc.unknown' : 'web.no_targets')),
          data.proxies_partial ? h('div.muted.small', t('rel.partial')) : null)));
      el.append(card(t('web.sites'), kv([
        [t('web.sites'), sites(data) ? String(sites(data).length) : t('svc.unknown')],
        ['sites-available', mono(data.available.join(', '))], ['sites-enabled', mono(data.enabled.join(', '))],
        [K.check, data.check ? badge(data.check.ok ? 'ok' : 'err', data.check.ok ? 'OK' : '✗') : t('svc.unknown')]]), { actions: [prov('loaded')] }),
      h('p.small.muted', t(K.intro)));
    } },
    { id: 'sites', label: ['Sites', '사이트'], icon: 'server', render(el, data, ws) {
      el.append(...banners(data, ws));
      el.append(listCard(t('web.sites'), [
        { key: 'names', label: 'server name', sort: r => String(K.names(r)), render: r => h('div', h('b.mono', { style: wrap }, K.names(r)), h('div.tiny.muted.mono', { style: wrap }, r.file)) },
        { key: 'listen', label: 'listen', render: r => mono(K.listen(r).join(', ')) },
        { key: 'target', label: 'proxy / root', render: r => r.unread ? unknown() : mono(K.proxy(r).join(', ') || r.root) },
        { key: 'tls', label: 'TLS', render: r => r.unread ? unknown() : !r.tls && https(K.listen(r)) ? badge('', t('web.tls_outer')) : tlsBadge(r.tls) },
        { key: 'ops', label: '', render: r => { const nm = K.lacName(r.file);
          return row(r.includes?.length ? badge('warn', t('web.partial')) : null, nm ? badge('info', 'LAC') : h('span.tiny.muted', t('inf.nfs_manual')),
            nm ? h('button.btn.sm.danger', { onclick: e => { e.stopPropagation(); ws.action({ action: K.remove, title: `${t('inf.nfs_remove')}: lac-${nm}`, iconName: 'x', fixed: { name: nm } }); } }, t('inf.nfs_remove')) : null); } }],
      sites(data), { empty: t('web.no_sites'), kind: 'loaded', key: 'n', onRow: r => detail(ws, r),
        actions: [h('button.btn.sm.primary', { onclick: () => K.site(ws) }, icon('plus', 'sm'), t(K.add))] }));
    } },
    { id: 'probe', label: ['HTTP check', 'HTTP 실측'], icon: 'search', render(el, data, ws) {
      el.append(card('HTTP', httpBox(ws)));
      const targets = [...new Set((sites(data) || []).flatMap(K.proxy))];
      const unread = (sites(data) || []).filter(s => s.unread);
      if (unread.length) el.append(warn(t('web.unread'), h('div.small.mono', unread.map(s => s.file).join(', '))));
      el.append(card(t('web.targets'), sites(data) === null || (unread.length && !targets.length) ? h('div.muted.small', t('svc.unknown'))
        : targets.length ? h('div.stack', { style: { gap: '10px' } }, targets.map(url => {
          const out = h('div', badge('', t('web.not_probed')));
          const ask = async () => {
            clear(out, loading());
            try {
              const r = await ws.get('/api/infra/http', { url });
              clear(out, row(badge(r.ok ? (r.code < 400 ? 'ok' : 'warn') : 'err', r.ok ? `HTTP ${r.code}` : t('inf.http_fail')),
                h('span.tiny.muted.mono', r.ok ? `${r.connected} · ${r.seconds}s` : r.error), prov('probe')), sourceLine(r._source));
            } catch (e) { clear(out, deny(String(e.detail || e))); }
          };
          return h('div', row(mono(url), requestable(url) ? h('button.btn.sm', { onclick: ask }, t('web.probe_target')) : null), out);
        })) : h('div.muted.small', t('web.no_targets')), { actions: [prov('loaded')] }));
    } },
    { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
      el.append(h('div', prov('history')));
      ws.logs(el, { unit: K.unit });
      const files = [...new Set((sites(data) || []).flatMap(s => [s.logs.access, s.logs.error]))].filter(f => f && f.startsWith('/var/log/'));
      ws.logFiles(el, files);
    } },
  ];
  return { meta, tabs, load: api => api.get(`/api/infra/${kind}`) };
}
