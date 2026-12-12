// Small pieces every service console uses. Lists stack into row cards on narrow screens (css: .card.stack-table).
import { t, addStrings } from '../i18n.js';
import { h, clear, icon, card, loading, sourceLine, dataTable } from '../ui.js';
import { prov } from './prov.js';

addStrings({
  'inf.nfs_path': ['Directory', '디렉터리'],
  'inf.nfs_manual': ['edit by hand', '직접 편집한 항목'],
  'inf.nfs_remove': ['Remove', '삭제'],
  'svc.unknown': ['unknown', '알 수 없음'], 'svc.url': ['URL', 'URL'],
  'inf.http': ['Request', '요청'], 'inf.http_fail': ['No HTTP answer', 'HTTP 응답 없음'],
});

export const wrap = { overflowWrap: 'anywhere' };
export const mono = v => h('span.mono.small', { style: wrap }, v === null || v === undefined || v === '' ? '—' : String(v));
export const badge = (cls, text) => h('span.badge', { class: cls }, text);
export const row = (...kids) => h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } }, ...kids);
export const warn = (...kids) => h('div.guard.warn', icon('alert'), h('div', ...kids));
export const deny = (...kids) => h('div.guard.deny', icon('alert'), h('div', ...kids));

/** A list with its provenance. rows === null means "could not be read": the caller says why, nothing looks empty. */
export function listCard(title, columns, rows, { empty, kind = 'config', actions = [], key, search, onRow } = {}) {
  if (rows === null || rows === undefined) return card(title, h('div.muted.small', t('svc.unknown')), { actions: [prov(kind)] });
  const table = dataTable({ key: key || columns[0].key, pageSize: 100, empty, columns, searchKeys: search, onRow });
  table.setRows(rows.map((r, n) => ({ n, ...r })));
  return card(title, table.el, { flush: true, cls: 'stack-table', actions: [prov(kind), ...actions] });
}

/** A real request made from the selected server (curl). Its answer is a probe, never part of the configuration. */
export function httpBox(ws, url = 'http://127.0.0.1/', host = '') {
  const u = h('input.input', { value: url, 'aria-label': t('svc.url'), style: { width: '260px', maxWidth: '100%' } });
  const hh = h('input.input', { value: host, placeholder: 'Host:', 'aria-label': 'Host', style: { width: '160px', maxWidth: '100%' } });
  const out = h('div');
  const ask = async () => {
    clear(out, loading());
    try {
      const r = await ws.get('/api/infra/http', { url: u.value.trim(), host: hh.value.trim() });
      clear(out, row(badge(r.ok ? (r.code < 400 ? 'ok' : 'warn') : 'err', r.ok ? `HTTP ${r.code}` : t('inf.http_fail')),
        h('span.tiny.muted.mono', [r.connected, r.seconds !== null ? `${r.seconds}s` : null, r.server].filter(Boolean).join(' · ')), prov('probe')),
      r.ok ? null : h('pre.code.plain.small', r.error), sourceLine(r._source));
    } catch (e) {
      clear(out, deny(String(e.detail || e)));
    }
  };
  return h('div.stack', { style: { gap: '8px' } }, row(h('span.mono.small', 'curl'), u, hh, h('button.btn.sm', { onclick: ask }, t('inf.http'))), out);
}
