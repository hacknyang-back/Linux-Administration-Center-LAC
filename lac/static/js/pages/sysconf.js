import { api } from '../api.js';
import { t, addStrings } from '../i18n.js';
import { h, clear, pageHead, dataTable, loading, sourceLine } from '../ui.js';
import { runAction } from '../actions.js';

addStrings({
  'sc.desc': ['Every kernel parameter: the live value in /proc/sys and the files that set it at boot. The common ones are also on the screens they belong to.',
    '모든 커널 파라미터: /proc/sys 의 현재 값과 부팅 시 설정하는 파일입니다. 자주 쓰는 값은 관련 화면에서도 볼 수 있습니다.'],
  'sc.related': ['Related screens', '관련 화면'], 'sc.r_routing': ['Forwarding → Network: routes', '패킷 전달 → 네트워크: 라우팅'], 'sc.r_tcp': ['TCP → Network: advanced', 'TCP → 네트워크: 고급'],
  'sc.r_swap': ['Swap and memory → Storage', '스왑·메모리 → 저장소'], 'sc.r_time': ['Time zone → Time synchronisation console', '시간대 → 시간 동기화 콘솔'],
  'sc.sysctl': ['Kernel parameters', '커널 파라미터'], 'sc.key': ['Parameter', '파라미터'], 'sc.live': ['Now (/proc/sys)', '현재 값 (/proc/sys)'],
  'sc.boot': ['At boot (sysctl.d)', '부팅 시 (sysctl.d)'], 'sc.set': ['Set', '설정'], 'sc.persist': ['Also at boot (LAC file in /etc/sysctl.d)', '부팅 시에도 (/etc/sysctl.d 의 LAC 파일)'],
  'sc.unpersist': ['Remove from boot', '부팅 설정 삭제'], 'sc.search': ['Search all parameters (sysctl -a), e.g. ip_forward', '전체 파라미터 검색 (sysctl -a), 예: ip_forward'],
  'sc.differs': ['differs from the boot value', '부팅 값과 다름'], 'sc.winner': ['applied last at boot (wins)', '부팅 시 마지막 적용 (최종 값)'],
  'sc.help': ['Files are applied in file-name order across /usr/lib, /run and /etc/sysctl.d; the last one that sets a key wins. LAC writes /etc/sysctl.d/99-zz-lac.conf, which sorts last. sysctl -w alone is lost at reboot.',
    '파일은 /usr/lib, /run, /etc/sysctl.d 를 통틀어 파일 이름 순서로 적용되고, 같은 키는 마지막 파일이 이깁니다. LAC 는 맨 마지막에 오는 /etc/sysctl.d/99-zz-lac.conf 에 씁니다. sysctl -w 만 하면 재부팅 때 사라집니다.'],
});

export async function render(root, ctx) {
  const body = h('div');
  // the time zone moved to the time console; old links keep working
  if (ctx.params.tab === 'time') { location.replace('#/svc/time/clock'); return {}; }
  let q = '';
  const related = h('div.row', { style: { gap: '6px', flexWrap: 'wrap', marginBottom: '12px' } }, h('span.small.muted', t('sc.related')),
    [['#/network?tab=routes', 'sc.r_routing'], ['#/network?tab=advanced', 'sc.r_tcp'], ['#/storage?tab=swap', 'sc.r_swap'], ['#/svc/time/clock', 'sc.r_time']]
      .map(([href, key]) => h('a.btn.sm', { href }, t(key))));
  root.append(pageHead('sliders', t('nav.sysconf'), t('sc.desc')), related, body);

  const setP = r => runAction({ action: 'sysctl.set', title: `sysctl: ${r.key}`, iconName: 'sliders', fixed: { key: r.key },
    values: { value: r.value ?? '', persist: r.boot.some(b => b.lac) }, fields: [{ name: 'value', label: 'VALUE', required: true }, { name: 'persist', label: t('sc.persist'), type: 'checkbox' }] }).then(load);
  const unP = r => runAction({ action: 'sysctl.unpersist', title: `${t('sc.unpersist')}: ${r.key}`, iconName: 'trash', fixed: { key: r.key } }).then(load);

  async function sysctl() {
    const d = await api.get(`/api/sysconf/sysctl${q ? `?q=${encodeURIComponent(q)}` : ''}`);
    const search = h('input', { type: 'search', placeholder: t('sc.search'), value: q, style: { width: '100%' },
      onkeydown: e => { if (e.key === 'Enter') { q = e.target.value.trim(); load(); } } });
    const boot = r => r.boot.length ? h('div.stack', { style: { gap: '2px' } }, r.boot.map((b, i) => h('div.small', { style: { opacity: i === r.boot.length - 1 ? 1 : 0.55 }, title: i === r.boot.length - 1 ? t('sc.winner') : '' },
        h('span.mono', b.value), ' ', h('span.muted', b.file), b.lac ? h('span.badge.info', { style: { marginLeft: '4px' } }, 'LAC') : null)))
      : h('span.muted', '—');
    clear(body, h('div.stack', { style: { gap: '12px' } }, search,
      h('div.card', dataTable({ key: 'key', rows: d.rows, columns: [
        { key: 'key', label: t('sc.key'), render: r => h('b.mono', { style: { overflowWrap: 'anywhere' } }, r.key) },
        { key: 'value', label: t('sc.live'), render: r => { const last = r.boot[r.boot.length - 1];
            return h('div', h('span.mono', r.value ?? '—'), last && r.value != null && last.value !== r.value ? h('div', h('span.badge.warn', t('sc.differs'))) : null); } },
        { key: 'boot', label: t('sc.boot'), render: boot },
        { key: '', label: '', cls: 'actions', render: r => h('div.row', { style: { gap: '4px', justifyContent: 'flex-end' } },
            h('button.btn.sm', { onclick: () => setP(r) }, t('sc.set')), r.boot.some(b => b.lac) ? h('button.btn.sm.danger', { onclick: () => unP(r) }, t('sc.unpersist')) : null) }] }).el),
      h('div.muted.small', t('sc.help')), sourceLine(d._source)));
  }

  async function load() { clear(body, loading()); await sysctl(); }
  await load();
  return { refresh: load };
}
