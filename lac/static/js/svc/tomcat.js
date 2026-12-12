// Tomcat console (tomcat9): connectors from server.xml (password and secret values never leave the privileged side),
// deployed applications from the webapps directory, and a real HTTP request per application.
import { t, addStrings } from '../i18n.js';
import { h, icon, card, kv, clear, loading, sourceLine } from '../ui.js';
import { listCard, mono, badge, row, deny, httpBox } from './common.js';
import { prov } from './prov.js';

addStrings({
  'tc.connectors': ['Connectors (server.xml)', '커넥터 (server.xml)'], 'tc.no_connectors': ['No connector is declared.', '선언된 커넥터가 없습니다.'],
  'tc.port': ['Port', '포트'], 'tc.protocol': ['Protocol', '프로토콜'], 'tc.address': ['Address', '주소'], 'tc.tls': ['TLS', 'TLS'],
  'tc.all_addresses': ['all', '전체'], 'tc.apps': ['Applications', '애플리케이션'], 'tc.context': ['Context path', '컨텍스트 경로'],
  'tc.check': ['HTTP check', 'HTTP 확인'], 'tc.no_http': ['No plain HTTP connector is known, so no request can be made.', '평문 HTTP 커넥터를 알 수 없어 요청을 보낼 수 없습니다.'],
  'tc.support': ['This console supports the tomcat9 package (Ubuntu 22.04). The Manager application and tomcat-users.xml are not used.',
    '이 콘솔은 tomcat9 패키지(Ubuntu 22.04)를 지원합니다. Manager 애플리케이션과 tomcat-users.xml 은 사용하지 않습니다.'],
});

addStrings({
  'inf.tc_desc': ['Deployed applications in /var/lib/tomcat9/webapps (ROOT = /). Use the HTTP request to see what Tomcat really answers.', '/var/lib/tomcat9/webapps 에 배포된 앱 (ROOT = /). HTTP 요청으로 Tomcat 의 실제 응답을 확인하세요.'],
  'inf.tc_deploy': ['Deploy .war', '.war 배포'],
  'inf.tc_undeploy': ['Undeploy', '배포 해제'],
  'inf.tc_unpacked': ['unpacked', '압축 해제됨'],
  'inf.tc_pending': ['not unpacked yet', '아직 압축 해제 전'],
  'inf.tc_war': ['.war file on the selected server', '선택한 서버의 .war 파일'],
  'inf.tc_app': ['Context name', '컨텍스트 이름'],
  'inf.tc_war_help': ['Absolute path of a .war already on that server (copy it with SFTP or the file manager first).', '그 서버에 이미 있는 .war 의 절대 경로 (SFTP 나 파일 관리로 먼저 복사).'],
  'inf.tc_app_help': ['NAME → served at /NAME/; ROOT → served at /.', 'NAME → /NAME/ 으로 제공, ROOT → / 로 제공.'],
});

export const meta = { id: 'tomcat', title: ['Tomcat', 'Tomcat'], audit: 'tomcat.',
  desc: ['Connectors, deployed applications and whether they answer.', '커넥터, 배포된 애플리케이션과 실제 응답을 봅니다.'] };
export const load = api => api.get('/api/infra/tomcat');

const path = n => `/${n === 'ROOT' ? '' : n + '/'}`;
const httpPort = data => (data.connectors || []).find(c => !c.tls && /HTTP|Http/.test(c.protocol) && /^\d+$/.test(c.port))?.port;
const banners = (data, ws) => (data.error ? [ws.blocked(data.error)] : []);

const deploy = ws => ws.action({ action: 'tomcat.deploy', title: t('inf.tc_deploy'), iconName: 'server',
  fields: [{ name: 'war', label: t('inf.tc_war'), required: true, full: true, help: t('inf.tc_war_help') }, { name: 'app', label: t('inf.tc_app'), required: true, help: t('inf.tc_app_help') }] });

export const tabs = [
  { id: 'overview', label: ['Overview', '개요'], icon: 'gauge', render(el, data, ws) {
    el.append(...banners(data, ws));
    const n = x => x === null ? t('svc.unknown') : String(x.length);
    el.append(card('Tomcat', kv([[t('tc.connectors'), n(data.connectors)], [t('tc.apps'), n(data.webapps)],
      ['HTTP', data.connectors === null ? t('svc.unknown') : mono(httpPort(data))]]), { actions: [prov('config')] }),
    h('p.small.muted', t('inf.tc_desc')), h('p.small.muted', t('tc.support')));
  } },
  { id: 'connectors', label: ['Connectors', '커넥터'], icon: 'network', render(el, data, ws) {
    el.append(...banners(data, ws));
    el.append(listCard(t('tc.connectors'), [
      { key: 'port', label: t('tc.port'), render: r => h('b.mono', r.port || '—') },
      { key: 'protocol', label: t('tc.protocol'), render: r => mono(r.protocol) },
      { key: 'address', label: t('tc.address'), render: r => mono(r.address || t('tc.all_addresses')) },
      { key: 'tls', label: t('tc.tls'), render: r => badge(r.tls ? 'ok' : '', r.tls ? 'TLS' : '—') },
      { key: 'redirect_port', label: 'redirectPort', render: r => mono(r.redirect_port) }],
    data.connectors, { empty: t('tc.no_connectors'), key: 'n', actions: [h('button.btn.sm', { onclick: () => ws.openFile('/etc/tomcat9/server.xml') }, icon('eye', 'sm'), t('inf.cfg_open'))] }));
  } },
  { id: 'apps', label: ['Applications', '애플리케이션'], icon: 'package', render(el, data, ws) {
    el.append(...banners(data, ws));
    const port = httpPort(data), out = h('div');
    const probe = async url => {
      clear(out, loading());
      try {
        const r = await ws.get('/api/infra/http', { url });
        clear(out, row(mono(url), badge(r.ok ? (r.code < 400 ? 'ok' : 'warn') : 'err', r.ok ? `HTTP ${r.code}` : t('inf.http_fail')), prov('probe')),
          r.ok ? null : h('pre.code.plain.small', r.error), sourceLine(r._source));
      } catch (e) { clear(out, deny(String(e.detail || e))); }
    };
    el.append(listCard(t('tc.apps'), [
      { key: 'name', label: t('tc.context'), sort: true, render: r => h('b.mono', path(r.name)) },
      { key: 'war', label: '.war', render: r => r.war ? mono(`${r.name}.war`) : '—' },
      { key: 'unpacked', label: t('inf.tc_unpacked'), render: r => badge(r.unpacked ? 'ok' : 'warn', t(r.unpacked ? 'inf.tc_unpacked' : 'inf.tc_pending')) },
      { key: 'ops', label: '', render: r => row(port && ws.running() ? h('button.btn.sm', { onclick: () => probe(`http://127.0.0.1:${port}${path(r.name)}`) }, t('tc.check')) : null,
        r.war ? h('button.btn.sm.danger', { onclick: () => ws.action({ action: 'tomcat.undeploy', title: `${t('inf.tc_undeploy')}: ${path(r.name)}`, iconName: 'x', fixed: { app: r.name } }) }, t('inf.tc_undeploy')) : null) }],
    data.webapps, { empty: '—', kind: 'runtime', actions: [h('button.btn.sm.primary', { onclick: () => deploy(ws) }, icon('plus', 'sm'), t('inf.tc_deploy'))] }));
    if (!port) el.append(h('p.small.muted', t('tc.no_http')));
    el.append(out, card('HTTP', httpBox(ws, `http://127.0.0.1:${port || 8080}/`)));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) {
    el.append(h('div', prov('history')));
    ws.logs(el, { unit: 'tomcat9.service' });
  } },
];
