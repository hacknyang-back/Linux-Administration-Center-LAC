// The frame around every page. app.js owns the data, the router and the actions; this file decides which frame shows them.
//   foundation()  the shared frame of HackNyang Shared Foundation (static/hsf, HSF 1.3.0) for Ember, Classic, Arena and One screen: ONE DOM, so changing
//                 between these four is CSS and nothing on the page is built again or moved
//   orbit()       LAC's own frame: coloured shell with a folding, labelled menu; the work area is one sheet on top of it
// Both answer the same calls: { el, orbit, place(where), mark(state), foldable(), toggle(), close(), scroll(y), destroy() }.
import { createShell, getLayout } from '../hsf/dist/hn-foundation.esm.js';
import { t, addStrings } from './i18n.js';
import { h, clear, icon } from './ui.js';
import { DESIGNS, getDesign, getTheme, setDesign, setTheme } from './theme.js';

addStrings({
  'ds.title': ['Design', '디자인'], 'ds.open': ['Change the design (now: {n})', '디자인 바꾸기 (현재: {n})'],
  'ds.ember': ['Ember', 'Ember'], 'ds.classic': ['Classic', '클래식'], 'ds.arena': ['Arena', '아레나'], 'ds.dense': ['One screen', '한 화면'], 'ds.orbit': ['Orbit', 'Orbit'],
  'ds.ember_p': ['See the state at a glance: icon rail, large numbers', '한눈에 보기: 아이콘 레일과 큰 숫자'],
  'ds.classic_p': ['Labelled menu for working', '이름이 보이는 메뉴로 작업하기'],
  'ds.arena_p': ['The state as a match in play', '게임 화면처럼 전황으로 보기'],
  'ds.dense_p': ['Everything at once, little scrolling', '스크롤을 줄여 한꺼번에 보기'],
  'ds.orbit_p': ['LAC only: labelled menu, three-column workspace', 'LAC 전용: 이름이 보이는 메뉴와 3열 작업 공간'],
  'ds.failed': ['Could not be loaded. The current design stays.', '불러오지 못했습니다. 지금 디자인을 그대로 둡니다.'],
  'ds.brightness': ['Brightness', '밝기'], 'ds.note': ['Applies at once and is stored in this browser only. Data, commands and permissions are the same in every design.',
    '바로 적용되고 이 브라우저에만 저장됩니다. 데이터, 명령, 권한은 어느 디자인에서나 같습니다.'],
  'nav.sections': ['Sections', '메뉴 구역'], 'nav.fold': ['Show or hide the pages of this section', '이 구역의 화면 목록 열기/닫기'],
});

const SECTION_ICON = { 'nav.s.overview': 'dashboard', 'nav.s.identity': 'users', 'nav.s.network': 'globe', 'nav.s.system': 'server', 'nav.s.data': 'disk', 'nav.s.learn': 'book', 'nav.s.tools': 'terminal' };
const phone = () => matchMedia('(max-width: 860px)').matches;
// The menu folded to icons, one choice for every design that can fold. The value is the plain word that every version of LAC has stored.
const isFolded = () => localStorage.getItem('lac.nav') === 'rail';
const keepFolded = on => localStorage.setItem('lac.nav', on ? 'rail' : 'full');

/** p: { mount, main, nav, off(id), server: { name, note, icon, remote }, user, logout, openTargets, openPalette, tools(kind), status }  (shell() in app.js) */
export const buildFrame = p => (getDesign() === 'orbit' ? orbit : foundation)(p);

// ---------------------------------------------------------------- the shared frame
function foundation(p) {
  const pic = name => () => { const s = icon(name); s.setAttribute('class', 'hn-i'); return s; };       // LAC's icons, sized and coloured by the frame
  const PREFIX = 'lac.frame';      // the frame keeps JSON, LAC a plain word: lac.nav stays the one that counts and is handed over here
  localStorage.setItem(`${PREFIX}.nav`, JSON.stringify(isFolded() ? 'rail' : 'full'));
  const shell = createShell(p.mount, {
    brand: { family: 'HackNyang', name: 'LAC', mascot: { src: '/static/img/prompt-64.png', alt: 'Prompt' } },
    nav: p.nav.map(sec => ({ id: sec.section, label: t(sec.section), icon: pic(SECTION_ICON[sec.section] || 'list'),
      items: sec.items.map(([id, ic]) => ({ id, label: t('nav.' + id), href: `#/${id}`, icon: pic(ic) })) })),
    target: { name: p.server.name, note: p.server.note, icon: pic(p.server.icon), onOpen: p.openTargets },
    search: { label: t('pal.trigger'), shortcut: 'k', onOpen: p.openPalette }, user: { name: p.user, onLogout: p.logout },
    actions: p.tools('hn-btn'), status: p.status, main: p.main, storagePrefix: PREFIX, lookPicker: false,
  });
  const $ = q => shell.el.querySelector(q), nav = $('.hn-nav'), pills = $('.hn-pills'), crumb = $('.hn-crumb'), menu = $('.hn-menu-btn');
  const card = $('.hn-server-card'), chip = $('.hn-at .hn-target'), dot = h('span.dot');
  card.classList.toggle('remote', !!p.server.remote); card.querySelector('.ic').append(dot);
  menu.addEventListener('click', () => { if (!phone()) keepFolded(shell.el.classList.contains('folded')); });
  return { el: shell.el, orbit: false,
    place({ nav: id, chip: c, trail, title }) {
      shell.setActive(id);
      for (const a of [...nav.querySelectorAll('a[data-id]'), ...pills.querySelectorAll('a[data-id]')]) a.classList.toggle('off', p.off(a.dataset.id));      // the page then says why; the entry stays a link
      chip.classList.toggle('remote', !!c.remote); chip.classList.toggle('all', !!c.all);
      chip.title = c.title; chip.setAttribute('aria-label', c.title);
      clear(chip, icon(c.icon, 'sm'), h('b', c.name), c.note ? h('span', c.note) : null);
      if (trail) clear(crumb, h('span.sec', t(trail.section), ' /'), h('a.sec', { href: `#/${id}` }, t('nav.' + id)), h('span.sec', '/'), h('b', title));      // a console under its menu entry
      else if (!crumb.textContent) clear(crumb, h('b', title));      // a page that is not in the menu
    },
    mark(state) { dot.className = 'dot ' + state; },
    foldable: () => phone() || getLayout() === 'classic', toggle: () => menu.click(),
    close() { if (shell.el.classList.contains('nav-open')) menu.click(); },
    scroll(y) { if (y === undefined) return nav.scrollTop; nav.scrollTop = y; },
    destroy: shell.destroy };
}

// ---------------------------------------------------------------- Orbit
// `div.nsec > .nsec-h + .nsec-l > a[data-id]`: a section folds; a folded one still shows the page that is open
function sections(nav, off) {
  const folded = new Set(JSON.parse(localStorage.getItem('lac.nav.folded') || '["nav.s.data","nav.s.learn","nav.s.tools"]'));
  return nav.map(sec => {
    const list = h('div.nsec-l', { role: 'group', 'aria-label': t(sec.section) }, h('div.nsec-t', t(sec.section)),
      sec.items.map(([id, ic]) => h('a', { href: `#/${id}`, 'data-id': id, class: off(id) ? 'off' : '' }, icon(ic), h('span.lbl', t('nav.' + id)))));
    const set = () => { const shut = folded.has(sec.section); el.classList.toggle('folded', shut); head.setAttribute('aria-expanded', String(!shut)); };
    const head = h('button.nsec-h', { type: 'button', title: t('nav.fold'), onclick: () => {
      folded.has(sec.section) ? folded.delete(sec.section) : folded.add(sec.section);
      localStorage.setItem('lac.nav.folded', JSON.stringify([...folded])); set(); } }, h('span.lbl', t(sec.section)), icon('down', 'sm'));
    const el = h('div.nsec', { 'data-sec': sec.section }, head, list);
    set();
    return el;
  });
}
function orbit(p) {
  const close = () => app.classList.remove('nav-open'), sv = p.server, dot = h('span.dot'), crumb = h('div.crumb');
  const toggle = () => { if (phone()) app.classList.toggle('nav-open'); else keepFolded(app.classList.toggle('nav-collapsed')); };
  const nav = h('nav.nav', { 'aria-label': t('nav.sections'), onclick: e => { if (e.target.closest('a')) close(); } }, sections(p.nav, p.off));
  const app = h('div.app.shell-orbit', { class: isFolded() ? 'nav-collapsed' : '' },
    h('aside.sidebar',
      h('div.brand', { title: 'HackNyang LAC — Prompt' }, h('img.logo-img', { src: '/static/img/prompt-64.png', width: 30, height: 30, alt: 'Prompt', draggable: 'false' }),
        h('div.wordmark', h('span.wm-a', 'HackNyang '), h('b', 'LAC'))),
      h('button.host-card', { onclick: p.openTargets, title: t('tg.title'), 'aria-label': t('tg.title'), class: sv.remote ? 'remote' : '' },
        h('span.hc-icon', icon(sv.icon, 'sm'), dot), h('span.hc-text', h('b', sv.name), h('small', sv.note)), icon('chevrons', 'sm')),
      nav, h('div.side-foot', h('div.who', h('span.avatar', (p.user || 'a').slice(0, 1)), h('span', p.user || '')),
        h('button.btn.ghost.icon', { title: t('logout'), 'aria-label': t('logout'), onclick: p.logout }, icon('logout')))),
    h('div.frame',
      h('header.topbar', h('button.btn.ghost.icon.sm.menu-btn', { title: t('toggle_nav'), 'aria-label': t('toggle_nav'), onclick: toggle }, icon('sidebar', 'sm')), crumb, h('div.spacer'),
        h('button.search-trigger', { onclick: p.openPalette, title: t('pal.trigger') }, icon('search', 'sm'), h('span.lbl', t('pal.trigger')), h('kbd', 'Ctrl K')), p.tools('btn')),
      p.main, h('footer.statusbar', p.status)),
    h('div.nav-backdrop', { onclick: close }));
  clear(p.mount, app);
  return { el: app, orbit: true, close, toggle, foldable: () => true,
    place({ nav: id, chip: c, trail, title, section }) {
      nav.querySelectorAll('a[data-id]').forEach(a => { const on = a.dataset.id === id; a.classList.toggle('active', on); on ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'); });
      nav.querySelectorAll('.nsec').forEach(e => e.classList.toggle('current', !!e.querySelector('a.active')));
      clear(crumb, h('button.tgt-chip', { class: c.remote ? 'remote' : '', title: c.title, onclick: p.openTargets }, icon(c.icon, 'sm'), h('b', c.name), c.note ? h('span.hide-sm', c.note) : null),
        h('span.sep', '/'), section ? [h('span.hide-sm', t(section)), h('span.sep.hide-sm', '/')] : null,
        trail ? [h('a.hide-sm', { href: `#/${id}` }, t('nav.' + id)), h('span.sep.hide-sm', '/')] : null, h('b', title));
      const on = nav.querySelector('a.active');        // the open page stays visible in a long menu
      if (on && nav.clientHeight) {
        const top = on.getBoundingClientRect().top - nav.getBoundingClientRect().top + nav.scrollTop;
        if (top < nav.scrollTop || top + on.offsetHeight > nav.scrollTop + nav.clientHeight) nav.scrollTop = top - nav.clientHeight / 2;
      }
    },
    mark(state) { dot.className = 'dot ' + state; },
    scroll(y) { if (y === undefined) return nav.scrollTop; nav.scrollTop = y; },
    destroy() { app.remove(); } };
}

// ---------------------------------------------------------------- design picker: every design one click apart, stays open to compare
const thumb = d => h('span.ds-thumb', { class: d, 'aria-hidden': 'true' }, h('i.t-nav'), h('i.t-a'), h('i.t-b'), h('i.t-c'), h('i.t-d'));
export function designPicker(anchor) {
  const open = document.querySelector('.ds-pop');
  if (open) { open.remove(); return; }
  const body = h('div'), note = h('p.ds-err', { role: 'status' });
  const choose = async d => { note.textContent = ''; if (await setDesign(d) === false) note.textContent = t('ds.failed'); };
  const pop = h('div.ds-pop', { role: 'dialog', 'aria-label': t('ds.title') }, h('div.ds-head', h('b', t('ds.title')), h('button.btn.ghost.icon.sm', { 'aria-label': t('close'), onclick: () => close(true) }, icon('x', 'sm'))), body, note);
  const paint = () => {
    const keep = pop.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    clear(body, h('div.ds-list', DESIGNS.map(d => h('button.ds-opt', { class: getDesign() === d ? 'on' : '', 'data-k': d, 'aria-pressed': String(getDesign() === d), onclick: () => choose(d) },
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
