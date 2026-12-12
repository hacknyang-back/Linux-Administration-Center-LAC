// A few kernel parameters on the screen they belong to (routing, TCP, swap). The full list stays in #/sysconf; both use
// the same actions (sysctl.set / sysctl.unpersist). A value that could not be read is "unknown", not 0.
import { api } from './api.js';
import { t, addStrings } from './i18n.js';
import { h, card, kv, clear, loading, sourceLine } from './ui.js';
import { runAction } from './actions.js';

addStrings({
  'kp.title': ['Kernel parameters', '커널 파라미터'], 'kp.all': ['All kernel parameters', '전체 커널 파라미터'], 'kp.boot': ['at boot', '부팅 시'],
  'kp.set': ['Change', '변경'], 'kp.persist': ['Also at boot (LAC file in /etc/sysctl.d)', '부팅 시에도 (/etc/sysctl.d 의 LAC 파일)'],
  'kp.unpersist': ['Remove from boot', '부팅 설정 삭제'], 'kp.unknown': ['Unknown', '알 수 없음'], 'kp.failed': ['The kernel parameters could not be read.', '커널 파라미터를 읽지 못했습니다.'],
});

export function sysctlCard(keys, title = t('kp.title')) {
  const out = h('div', loading());
  const load = async () => {
    try {
      const d = await api.get(`/api/sysconf/sysctl?keys=${encodeURIComponent(keys.join(','))}`);
      const set = r => runAction({ action: 'sysctl.set', title: `sysctl: ${r.key}`, iconName: 'sliders', fixed: { key: r.key },
        values: { value: r.value ?? '', persist: r.boot.some(b => b.lac) }, fields: [{ name: 'value', label: 'VALUE', required: true }, { name: 'persist', label: t('kp.persist'), type: 'checkbox' }] }).then(load);
      const unset = r => runAction({ action: 'sysctl.unpersist', title: `${t('kp.unpersist')}: ${r.key}`, iconName: 'trash', fixed: { key: r.key } }).then(load);
      clear(out, kv(d.rows.map(r => {
        const last = r.boot[r.boot.length - 1];
        return [h('span.mono.small', { style: { overflowWrap: 'anywhere' } }, r.key), h('div.row', { style: { gap: '8px', flexWrap: 'wrap', alignItems: 'center' } },
          r.value === null ? h('span.muted', t('kp.unknown')) : h('b.mono', r.value),
          last ? h('span.tiny.muted', `${t('kp.boot')}: ${last.value} (${last.file})`) : null,
          r.value === null ? null : h('button.btn.sm', { onclick: () => set(r) }, t('kp.set')),
          r.boot.some(b => b.lac) ? h('button.btn.sm.danger', { onclick: () => unset(r) }, t('kp.unpersist')) : null)];
      })), sourceLine(d._source));
    } catch (e) { clear(out, h('div.guard.warn', h('div', t('kp.failed'), h('div.small.mono', String(e.detail || e))))); }
  };
  load();
  return card(title, out, { iconName: 'sliders', actions: [h('a.btn.sm', { href: '#/sysconf' }, t('kp.all'))] });
}
