// DNS console (BIND9).
import { h, card, sourceLine } from '../ui.js';
import { prov } from './prov.js';

export const meta = { id: 'dns', title: ['DNS (BIND9)', 'DNS (BIND9)'], audit: 'dns.' };
export const load = api => api.get('/api/infra/dns');
export const tabs = [{ id: 'zones', label: ['Zones', '영역'], icon: 'network', render(el, data, ws) {
  el.append(card('Zones', h('div', data.zones.filter(z => !z.builtin).map(z => h('div.mono.small', z.zone))), { actions: [prov('loaded')] }), ws.blocked(data.error) || '', sourceLine(data._source));
} }];
