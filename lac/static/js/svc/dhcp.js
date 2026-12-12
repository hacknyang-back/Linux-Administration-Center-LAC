// DHCP console (isc-dhcp-server).
import { h, card } from '../ui.js';
import { prov } from './prov.js';

export const meta = { id: 'dhcp', title: ['DHCP (isc-dhcp-server)', 'DHCP (isc-dhcp-server)'], audit: 'dhcp.' };
export const load = api => api.get('/api/infra/dhcp');
export const tabs = [
  { id: 'leases', label: ['Leases', '임대'], icon: 'network', render(el, data) {
    el.append(card('Leases', h('div', data.leases.map(l => h('div.mono.small', l.ip))), { actions: [prov('config')] }));
  } },
  { id: 'logs', label: ['Logs', '로그'], icon: 'logs', render(el, data, ws) { ws.logs(el, { unit: 'isc-dhcp-server.service' }); } },
];
