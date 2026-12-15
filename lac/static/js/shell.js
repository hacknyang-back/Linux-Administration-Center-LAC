// The frame around every page, one builder per design. app.js owns the data, the router and the parts (which are the same
// objects in every design); a builder only decides where they go. The classic builder is the v1.1 layout, unchanged.
//   classic  labelled sidebar, framed content, breadcrumb
//   ember    floating icon rail of SECTIONS with flyouts; the pages of the current section are pills in the top bar
//   orbit    coloured shell with a folding, labelled menu; the work area is one sheet on top of it
import { t, addStrings } from './i18n.js';
import { h, clear, icon } from './ui.js';
import { DESIGNS, getDesign, getTheme, setDesign, setTheme } from './theme.js';

addStrings({
  'ds.title': ['Design', '디자인'], 'ds.open': ['Change the design (now: {n})', '디자인 바꾸기 (현재: {n})'],
  'ds.ember': ['Ember', 'Ember'], 'ds.orbit': ['Orbit', 'Orbit'], 'ds.classic': ['Classic', '클래식'],
  'ds.ember_p': ['See the state at a glance: icon rail, large numbers', '한눈에 보기: 아이콘 레일과 큰 숫자'],
  'ds.orbit_p': ['Stay in the work: labelled menu, three-column workspace', '작업에 집중: 이름이 보이는 메뉴와 3열 작업 공간'],
  'ds.classic_p': ['The v1.1 layout, unchanged', 'v1.1 화면 그대로'],
  'ds.brightness': ['Brightness', '밝기'], 'ds.note': ['Applies at once and is stored in this browser only. Data, commands and permissions are the same in every design.',
    '바로 적용되고 이 브라우저에만 저장됩니다. 데이터, 명령, 권한은 어느 디자인에서나 같습니다.'],
  'nav.sections': ['Sections', '메뉴 구역'], 'nav.fold': ['Show or hide the pages of this section', '이 구역의 화면 목록 열기/닫기'],
});

const SECTION_ICON = { 'nav.s.overview': 'dashboard', 'nav.s.identity': 'users', 'nav.s.network': 'globe', 'nav.s.system': 'server', 'nav.s.data': 'disk', 'nav.s.learn': 'book', 'nav.s.tools': 'terminal' };
const store = (k, v) => v === undefined ? JSON.parse(sessionStorage.getItem(k) || 'null') : sessionStorage.setItem(k, JSON.stringify(v));

// One link list for both new designs: `div.nsec > .nsec-h + .nsec-l > a[data-id]`. CSS shows the list as a flyout (ember),
// a folding group (orbit) or a plain list (phone).
function sections(NAV, close, design) {
  const folded = new Set(JSON.parse(localStorage.getItem('lac.nav.folded') || '["nav.s.data","nav.s.learn","nav.s.tools"]'));
  return NAV.map(sec => {
    const list = h('div.nsec-l', { role: 'group', 'aria-label': t(sec.section) }, h('div.nsec-t', t(sec.section)),
      sec.items.map(([id, ic]) => h('a', { href: `#/${id}`, 'data-id': id, onclick: close }, icon(ic), h('span.lbl', t('nav.' + id)))));
    const el = h('div.nsec', { 'data-sec': sec.section });
    const ic = icon(SECTION_ICON[sec.section] || 'list');
    if (design === 'ember') {     // the section icon opens the page of this section that was used last
      const go = h('a.nsec-h', { href: `#/${sec.items[0][0]}`, 'aria-label': t(sec.section),
        onclick: e => { const last = (store('lac.nav.last') || {})[sec.section]; if (last) { e.preventDefault(); location.hash = `#/${last}`; } close(); } }, ic, h('span.lbl', t(sec.section)));
      el.append(go, list);
    } else {
      const set = () => { const off = folded.has(sec.section); el.classList.toggle('folded', off); head.setAttribute('aria-expanded', String(!off)); };
      const head = h('button.nsec-h', { type: 'button', title: t('nav.fold'), onclick: () => {
        folded.has(sec.section) ? folded.delete(sec.section) : folded.add(sec.section);
        localStorage.setItem('lac.nav.folded', JSON.stringify([...folded])); set(); } }, h('span.lbl', t(sec.section)), icon('down', 'sm'));
      el.append(head, list); set();
    }
    return el;
  });
}

/** parts: see shell() in app.js. Returns { app, navEl, onRoute(id) }. */
export function buildShell(p) {
  const design = getDesign();
  const build = { ember, orbit, classic }[design];
  const r = build(p);
  r.app.classList.add(`shell-${design}`);
  return r;
}

function classic({ NAV, close, brand, hostCard, search, foot, menuBtn, crumb, tools, activity, lang, main, status, backdrop }) {
  const navEl = h('nav.nav', NAV.map(sec => [h('div.section', t(sec.section)),
    sec.items.map(([id, ic]) => h('a', { href: `#/${id}`, 'data-id': id, title: t('nav.' + id), onclick: close }, icon(ic), h('span.lbl', t('nav.' + id))))]));
  const app = h('div.app', h('aside.sidebar', brand, hostCard, search, navEl, foot),
    h('div.frame', h('header.topbar', menuBtn, h('span.vsep.hide-sm'), crumb, h('div.spacer'), tools, activity, lang), main, status), backdrop);
  app.classList.toggle('nav-collapsed', localStorage.getItem('lac.nav') === 'rail');
  return { app, navEl, onRoute() {} };
}

function ember({ NAV, close, brand, hostCard, search, foot, menuBtn, crumb, tools, activity, lang, main, status, backdrop }) {
  const navEl = h('nav.nav', { 'aria-label': t('nav.sections') }, sections(NAV, close, 'ember'));
  const pills = h('nav.pills');
  const app = h('div.app', h('aside.sidebar', brand, hostCard, navEl, foot),
    h('div.frame', h('header.topbar', menuBtn, crumb, pills, h('div.spacer'), search, tools, activity, lang), main, status), backdrop);
  return { app, navEl, onRoute(id) {
    const sec = NAV.find(s => s.items.some(([x]) => x === id));
    navEl.querySelectorAll('.nsec').forEach(e => e.classList.toggle('current', !!sec && e.dataset.sec === sec.section));
    if (!sec) return clear(pills);
    store('lac.nav.last', { ...store('lac.nav.last'), [sec.section]: id });
    pills.setAttribute('aria-label', t(sec.section));
    clear(pills, sec.items.map(([x]) => h('a', { href: `#/${x}`, class: x === id ? 'on' : '', 'aria-current': x === id ? 'page' : null }, t('nav.' + x))));
    const on = pills.querySelector('.on');
    if (on) pills.scrollLeft = Math.max(0, on.offsetLeft - 40);
  } };
}

function orbit({ NAV, close, brand, hostCard, search, foot, menuBtn, crumb, tools, activity, lang, main, status, backdrop }) {
  const navEl = h('nav.nav', { 'aria-label': t('nav.sections') }, sections(NAV, close, 'orbit'));
  const app = h('div.app', h('aside.sidebar', brand, hostCard, navEl, foot),
    h('div.frame', h('header.topbar', menuBtn, crumb, h('div.spacer'), search, tools, activity, lang), main, status), backdrop);
  app.classList.toggle('nav-collapsed', localStorage.getItem('lac.nav') === 'rail');
  return { app, navEl, onRoute(id) {
    navEl.querySelectorAll('.nsec').forEach(e => e.classList.toggle('current', !!e.querySelector(`a[data-id="${CSS.escape(id)}"]`)));
    const on = navEl.querySelector('a.active');        // the open page stays visible in a long menu
    if (on && navEl.clientHeight) {
      const top = on.getBoundingClientRect().top - navEl.getBoundingClientRect().top + navEl.scrollTop;
      if (top < navEl.scrollTop || top + on.offsetHeight > navEl.scrollTop + navEl.clientHeight) navEl.scrollTop = top - navEl.clientHeight / 2;
    }
  } };
}

// ---------------------------------------------------------------- design picker: every design one click apart, stays open to compare
const thumb = d => h('span.ds-thumb', { class: d, 'aria-hidden': 'true' }, h('i.t-nav'), h('i.t-a'), h('i.t-b'), h('i.t-c'), h('i.t-d'));
export function designPicker(anchor) {
  const open = document.querySelector('.ds-pop');
  if (open) { open.remove(); return; }
  const body = h('div');
  const pop = h('div.ds-pop', { role: 'dialog', 'aria-label': t('ds.title') }, h('div.ds-head', h('b', t('ds.title')), h('button.btn.ghost.icon.sm', { 'aria-label': t('close'), onclick: () => close(true) }, icon('x', 'sm'))), body);
  const paint = () => {
    const keep = pop.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    clear(body, h('div.ds-list', DESIGNS.map(d => h('button.ds-opt', { class: getDesign() === d ? 'on' : '', 'data-k': d, 'aria-pressed': String(getDesign() === d), onclick: () => setDesign(d) },
      thumb(d), h('span', h('b', t('ds.' + d)), h('small', t(`ds.${d}_p`)))))),
    h('div.ds-row', h('span', t('ds.brightness')), h('div.seg', ['light', 'dark'].map(v => h('button', { class: getTheme() === v ? 'on' : '', 'data-k': v, 'aria-pressed': String(getTheme() === v), onclick: () => setTheme(v) },
      t('theme.' + v))))), h('p.tiny.muted', t('ds.note')));
    if (keep) body.querySelector(`[data-k="${keep}"]`)?.focus();
  };
  const away = e => { if (!pop.contains(e.target) && !e.target.closest('.design-btn')) close(false); };
  const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); close(true); } };
  const close = focus => {
    pop.remove(); document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc, true); window.removeEventListener('lac:theme', paint);
    if (focus) document.querySelector('.design-btn')?.focus();       // the shell may have been rebuilt: focus its new button
  };
  paint();
  const b = anchor?.getBoundingClientRect();
  if (b) { pop.style.right = `${Math.max(8, innerWidth - b.right - 8)}px`; pop.style[b.top > innerHeight / 2 ? 'bottom' : 'top'] = `${b.top > innerHeight / 2 ? innerHeight - b.top + 8 : b.bottom + 8}px`; }
  document.body.append(pop);
  document.addEventListener('mousedown', away); document.addEventListener('keydown', esc, true); window.addEventListener('lac:theme', paint);
  pop.querySelector('.ds-opt.on')?.focus({ preventScroll: true });
}
