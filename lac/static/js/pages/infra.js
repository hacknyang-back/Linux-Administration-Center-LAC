// Infrastructure services: per service the real chain package → systemd unit → processes → listening ports, read on the
// selected server. A port is green only when a process of that unit owns the socket (ss -p as root); a port held by
// another program is shown with that program's name. The config check runs the program's own checker (sshd -t, nginx -t…).
import { api, getTarget } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, pageHead, card, loading, sourceLine } from '../ui.js';
import { runAction } from '../actions.js';
import { svcBadge, svcChain, svcConfigs, svcButtons, loadedUnits } from '../svc/summary.js';
import { CONSOLES, GROUPS } from '../svc/catalog.js';

addStrings({
  'inf.g_other': ['Other', '기타'],
  'inf.desc': ['Network services on the selected server, read live: package (dpkg-query) → systemd unit (systemctl show) → processes → listening ports (ss -p as root). A port counts as the service\'s only when one of the unit\'s processes owns the socket.',
    '선택한 서버의 네트워크 서비스를 실시간으로 읽습니다: 패키지(dpkg-query) → systemd 유닛(systemctl show) → 프로세스 → LISTEN 포트(root 로 ss -p). 유닛의 프로세스가 소켓을 가진 경우에만 그 서비스의 포트로 봅니다.'],
});

export async function render(root, ctx) {
  const body = h('div', loading());
  root.append(pageHead('database', t('nav.infra'), t('inf.desc'), [h('button.btn', { onclick: load }, icon('refresh', 'sm'), t('refresh'))]), body);

  async function load() {
    clear(body, loading());
    const d = await api.get('/api/infra');
    clear(body, h('div.stack', { style: { gap: '14px' } },
      d.owners_known ? null : h('div.guard.warn', icon('alert'), h('div', t('inf.owners_unknown'))),
      d.unread?.length ? h('div.guard.warn', icon('alert'), h('div', t('inf.unread', { e: d.unread.join(' · ') }))) : null,
      // by purpose, not as one long list; a service the catalogue does not group is still shown
      ...[...GROUPS, ['inf.g_other', d.services.map(s => s.id).filter(id => !GROUPS.some(([, ids]) => ids.includes(id)))]]
        .map(([g, ids]) => [g, ids.map(id => d.services.find(s => s.id === id)).filter(Boolean)]).filter(([, list]) => list.length)
        .map(([g, list]) => h('section.stack', { style: { gap: '10px' } }, h('h2.infra-group', t(g)), h('div.infra-grid', list.map(svcCard)))),
      sourceLine(d._source)));
    // deep link from the live topology: #/infra?svc=nginx scrolls to that service and marks it
    const want = ctx.params.svc && body.querySelector(`.svc-${CSS.escape(ctx.params.svc)}`);
    if (want) { want.classList.add('flash'); want.scrollIntoView({ block: 'center' }); ctx.params.svc = null; }
  }

  function svcCard(s) {
    const [cls, key] = svcBadge(s);
    const units = loadedUnits(s);
    const run = opts => runAction(opts).then(load);
    return card(h('span', s.title), h('div.stack', { style: { gap: '8px' } },
      svcChain(s), svcConfigs(s, getTarget()),
      h('div.row', { style: { gap: '6px', flexWrap: 'wrap' } },
        CONSOLES.includes(s.id) ? h('a.btn.sm.primary', { href: `#/svc/${s.id}` }, icon('arrowright', 'sm'), t('svc.console')) : null,
        svcButtons(s, run),
        units.length ? h('a.btn.sm', { href: `#/logs?unit=${units[0].unit}.service` }, icon('logs', 'sm'), t('inf.logs')) : null)),
      { iconName: 'server', actions: [h('span.badge', { class: cls }, t(key))], cls: `svc-${s.id}` });
  }

  await load();
  return { refresh: load };
}
