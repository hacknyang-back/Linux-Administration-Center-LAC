// Service consoles: #/svc/<id>/<tab>. Without a console for <id>, the list of services with what exists for each.
import { t, addStrings } from '../i18n.js';
import { h, icon, pageHead, card } from '../ui.js';
import { GROUPS, CONSOLES, serviceName } from '../svc/catalog.js';
import { workspace } from '../svc/workspace.js';

addStrings({
  'svc.list_desc': ['Consoles for the infrastructure services of the selected server. A service without a console yet is managed from the overview.',
    '선택한 서버의 인프라 서비스 전문 콘솔입니다. 아직 콘솔이 없는 서비스는 개요 화면에서 관리합니다.'],
  'svc.in_overview': ['In the overview', '개요에서 관리'],
});

export async function render(root, ctx) {
  const id = ctx.sub[0];
  // not awaited inside: the console loads on its own, so leaving the page is never blocked by a slow server
  if (CONSOLES.includes(id)) return workspace(root, { mod: await import(`../svc/${id}.js`), ctx });
  root.append(pageHead('database', t('nav.infra'), t('svc.list_desc'), [h('a.btn', { href: '#/infra' }, icon('database', 'sm'), t('nav.infra'))]),
    h('div.stack', { style: { gap: '14px' } }, GROUPS.map(([g, ids]) => card(t(g), h('div.row', { style: { gap: '8px', flexWrap: 'wrap' } },
      ids.map(id => h('a.btn', { href: CONSOLES.includes(id) ? `#/svc/${id}` : `#/infra?svc=${id}` }, h('b', serviceName(id)),
        h('span.muted.small', CONSOLES.includes(id) ? t('svc.console') : t('svc.in_overview')))))))));
  return {};
}
