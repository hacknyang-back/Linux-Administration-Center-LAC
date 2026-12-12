// Real file explorer (server-side listing through the executor), the shared resizable workspace (explorer | task panel)
// and the path picker modal. Used by Files & permissions, Compression, Encryption and every path field (backup, integrity…).
import { api, getTarget } from './api.js';
import { t, addStrings } from './i18n.js';
import { h, clear, icon, fmt, modal, toast, copyText } from './ui.js';

addStrings({
  places: ['Places', '위치'], 'pl.root': ['Root (/)', '루트 (/)'],
  'ex.filter': ['Filter this folder', '이 폴더에서 찾기'], 'ex.sort': ['Sort by {c}', '{c} 기준 정렬'], 'ex.selected': ['Selected', '선택'],
  'ex.hscroll': ['More columns → scroll sideways', '열이 더 있음 → 가로로 스크롤'], 'ex.no_match': ['No entry matches “{q}”.', '“{q}” 와 일치하는 항목이 없습니다.'],
  'ex.folder': ['folder', '폴더'], 'ex.link': ['symbolic link', '심볼릭 링크'], 'ex.file': ['file', '파일'],
  'ws.layout': ['Layout', '배치'], 'ws.explorer_full': ['Explorer full width', '탐색기 전체 너비'], 'ws.split': ['Explorer + panel', '탐색기 + 작업 패널'],
  'ws.panel_full': ['Task panel full width', '작업 패널 넓게'], 'ws.resize': ['Resize: drag, or use ← → (Home/End)', '크기 조절: 드래그하거나 ← → (Home/End)'],
});

const ARCH = /\.(zip|7z|tar|tgz|tbz2|txz|tar\.(gz|bz2|xz))$/i;
const ENC = /\.(gpg|asc|pgp)$/i;
const isDir = e => e.type === 'dir' || e.link_is_dir;
export function fileIcon(e) {
  if (isDir(e)) return icon('folder', 'dir');
  if (e.type === 'link') return icon('link', 'link');
  if (ARCH.test(e.name)) return icon('archive', 'arc');
  if (ENC.test(e.name)) return icon('lock', 'enc');
  return icon('file');
}
export function permText(sym) {
  // highlight s/S/t/T special bits
  return h('span.perm', [...sym].map((c, i) => ('sStT'.includes(c) && i > 0) ? h('b', c) : c));
}

// ---------------------------------------------------------------- workspace: explorer | splitter | task panel
// The panel takes little room until something is selected (state "idle"), the split is draggable (pointer or keyboard)
// and remembered per page, and both sides scroll on their own inside a viewport-high frame (no page-in-page scrolling).
export function workspace({ left, right, key = 'ws', def = 460, min = 320 }) {
  const store = `lac.ws.${key}`;
  let width = Number(localStorage.getItem(store)) || def;
  let mode = localStorage.getItem(store + '.mode') || 'split';
  let ctl = null;
  const sep = h('div.ws-sep', { role: 'separator', tabindex: 0, 'aria-orientation': 'vertical', 'aria-label': t('ws.resize'), title: t('ws.resize') }, h('span'));
  const pane = h('div.ws-pane', right);
  const el = h('div.ws', left, sep, pane);
  const maxW = () => Math.max(min, Math.round((el.clientWidth || 1200) * 0.72));
  const apply = () => {
    width = Math.min(Math.max(width, min), maxW());
    el.style.setProperty('--ws-right', `${width}px`);
    el.dataset.mode = mode;
    sep.setAttribute('aria-valuenow', String(width)); sep.setAttribute('aria-valuemin', String(min)); sep.setAttribute('aria-valuemax', String(maxW()));
    if (ctl) ctl.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)));
  };
  const save = () => { localStorage.setItem(store, String(width)); localStorage.setItem(store + '.mode', mode); };
  sep.addEventListener('pointerdown', e => {
    e.preventDefault(); sep.setPointerCapture(e.pointerId); el.classList.add('dragging');
    const right0 = el.getBoundingClientRect().right;
    const move = ev => { width = right0 - ev.clientX; apply(); };
    const up = () => { sep.removeEventListener('pointermove', move); el.classList.remove('dragging'); save(); };
    sep.addEventListener('pointermove', move); sep.addEventListener('pointerup', up, { once: true });
  });
  sep.addEventListener('dblclick', () => { width = def; apply(); save(); });
  sep.addEventListener('keydown', e => {
    const step = e.shiftKey ? 96 : 32;
    if (e.key === 'ArrowLeft') width += step; else if (e.key === 'ArrowRight') width -= step;
    else if (e.key === 'Home') width = maxW(); else if (e.key === 'End') width = min; else return;
    e.preventDefault(); apply(); save();
  });
  const setMode = m => { mode = m; apply(); save(); window.dispatchEvent(new Event('resize')); };
  ctl = h('div.seg.ws-ctl', { role: 'group', 'aria-label': t('ws.layout') },
    [['left', 'sidebar', t('ws.explorer_full')], ['split', 'columns', t('ws.split')], ['right', 'maximize', t('ws.panel_full')]].map(([m, ic, label]) =>
      h('button', { 'data-mode': m, title: label, 'aria-label': label, onclick: () => setMode(m) }, icon(ic, 'sm'))));
  // height = what is left of the scrolling main area below the workspace's top (re-measured on resize)
  const fit = () => {
    const main = el.closest('.main');
    if (!main || !el.isConnected) return;
    if (matchMedia('(max-width: 1100px)').matches) { el.style.height = ''; apply(); return; }
    const top = el.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop;
    el.style.height = `${Math.max(420, main.clientHeight - top - 18)}px`;
    apply();
  };
  const ro = new ResizeObserver(() => fit());
  requestAnimationFrame(() => { const main = el.closest('.main'); if (main) ro.observe(main); fit(); });
  apply();
  return { el, controls: () => ctl, setIdle: on => el.classList.toggle('idle', !!on), setMode, mode: () => mode, fit,
    destroy: () => ro.disconnect() };
}

// ---------------------------------------------------------------- explorer
const COLS = [
  { id: 'name', key: e => e.name.toLowerCase() }, { id: 'perm', key: e => e.mode_octal }, { id: 'owner', key: e => `${e.owner}:${e.group}` },
  { id: 'group', key: e => e.group }, { id: 'size', key: e => (isDir(e) ? -1 : e.size) }, { id: 'mtime', key: e => e.mtime },
];
export function explorer({ path = '', multiple = true, mode = 'any', onSelect = () => {}, onOpen, toolbar = () => [], height = null, compact = false } = {}) {
  const st = { path, data: null, sel: new Set(), hidden: localStorage.getItem('lac.hidden') !== '0', anchor: null, q: '', sort: 'name', dir: 1 };
  const crumbs = h('div.crumbs', { onclick: e => { if (e.target === crumbs) editPath(); } });
  const listBody = h('tbody');
  const info = h('div.table-foot');
  const extra = h('div.row.ex-extra', { style: { gap: '6px' } });
  const serverChip = h('span.ex-server');
  const filter = h('input.ex-filter', { type: 'search', placeholder: t('ex.filter'), 'aria-label': t('ex.filter'), oninput: e => { st.q = e.target.value.trim().toLowerCase(); draw(); } });
  const PLACES = [['', 'home', t('home')], ['/', 'server', t('pl.root')], ['/etc', 'cog', '/etc'], ['/var/log', 'logs', '/var/log'], ['/tmp', 'clock', '/tmp'], ['/srv', 'database', '/srv']];
  let homePath = null;
  const placesEl = h('div.places', h('div.p-label', t('places')));
  const drawPlaces = () => clear(placesEl, h('div.p-label', t('places')), PLACES.map(([p, ic, label]) =>
    h('button', { class: (p === '' ? st.path === homePath : st.path === p) ? 'on' : '', title: p || label, 'aria-label': label, onclick: () => go(p) }, icon(ic), h('span.p-name', label))));
  const th = (id, label, cls = '') => h('th', { class: `c-${id} ${cls}`, 'aria-sort': st.sort === id ? (st.dir > 0 ? 'ascending' : 'descending') : 'none' },
    h('button.th-sort', { title: t('ex.sort', { c: label }), onclick: () => { st.dir = st.sort === id ? -st.dir : 1; st.sort = id; drawHead(); draw(); } }, label,
      st.sort === id ? icon(st.dir > 0 ? 'sortup' : 'sortdown', 'sm') : null));
  const headRow = h('tr');
  const drawHead = () => clear(headRow, multiple ? h('th.cb', '') : null, th('name', t('name')), compact ? null : th('perm', t('permissions')),
    th('owner', t('owner')), compact ? null : th('group', t('group')), th('size', t('size'), 'num'), compact ? null : th('mtime', t('modified')));
  drawHead();
  const wrap = h('div.table-wrap.ex-list', { style: height ? { maxHeight: height } : {}, onscroll: () => hint() }, h('table.t.ex-table', { class: compact ? 'compact' : '' }, h('thead', headRow), listBody));
  const hintEl = h('div.ex-hscroll.hidden', icon('hsplit', 'sm'), t('ex.hscroll'));
  const el = h('div.card.explorer', { class: height ? '' : 'fill' },
    h('div.pathbar',
      h('button.btn.icon.sm', { title: t('up'), 'aria-label': t('up'), onclick: () => st.data && st.data.parent && go(st.data.parent) }, icon('arrowup', 'sm')),
      h('button.btn.icon.sm', { title: t('home'), 'aria-label': t('home'), onclick: () => go('') }, icon('home', 'sm')),
      h('button.btn.icon.sm', { title: t('refresh'), 'aria-label': t('refresh'), onclick: () => go(st.path) }, icon('refresh', 'sm')),
      crumbs, extra),
    h('div.ex-sub', serverChip, filter,
      h('label.row.small.nowrap', { style: { gap: '5px' } }, h('input', { type: 'checkbox', checked: st.hidden, onchange: e => { st.hidden = e.target.checked; localStorage.setItem('lac.hidden', e.target.checked ? '1' : '0'); go(st.path); } }), t('show_hidden'))),
    h('div.ex-body', placesEl, h('div.ex-main', wrap, hintEl)),
    info);

  function hint() { hintEl.classList.toggle('hidden', !(wrap.scrollWidth > wrap.clientWidth + 2 && wrap.scrollLeft + wrap.clientWidth < wrap.scrollWidth - 2)); }
  new ResizeObserver(() => hint()).observe(wrap);

  function editPath() {
    const inp = h('input', { type: 'text', value: st.path, 'aria-label': t('edit_path'), onkeydown: e => { if (e.key === 'Enter') go(inp.value.trim()); if (e.key === 'Escape') drawCrumbs(); }, onblur: () => drawCrumbs() });
    clear(crumbs, inp); inp.focus(); inp.select();
  }
  function drawCrumbs() {
    const parts = st.path.split('/').filter(Boolean);
    const items = [icon('folder', 'sm'), h('button', { onclick: () => go('/') }, '/')];
    parts.forEach((p, i) => { items.push(h('span.sep', '›')); items.push(h('button', { title: '/' + parts.slice(0, i + 1).join('/'), onclick: () => go('/' + parts.slice(0, i + 1).join('/')) }, p)); });
    clear(crumbs, items, h('button', { title: t('edit_path'), 'aria-label': t('edit_path'), style: { marginLeft: 'auto', color: 'var(--text-3)' }, onclick: editPath }, icon('edit', 'sm')));
    crumbs.scrollLeft = crumbs.scrollWidth;
  }
  async function go(p) {
    const same = p === st.path && st.data;
    const keep = same ? new Set(st.sel) : new Set();
    clear(listBody, h('tr', h('td', { colSpan: 7 }, h('div.loading', h('span.spinner')))));
    try {
      const d = await api.get('/api/files', { path: p, hidden: st.hidden });
      st.data = d; st.path = d.path; st.anchor = null;
      if (p === '') homePath = d.path;
      st.sel = new Set(d.entries.map(e => e.path).filter(x => keep.has(x)));
      if (!same) { st.q = ''; filter.value = ''; }
    } catch (e) {
      toast(t('cannot_open'), `${p}: ${t('err.' + e.detail) || e.detail}`, 'error');
      // nothing was read: say so — an unread folder is not an empty one
      if (!st.data) { st.data = { entries: [], path: p, unread: `${t('err.' + e.detail) || e.detail || e.message}` }; }
    }
    const srv = st.data.server;
    clear(serverChip, srv ? [icon(srv.remote ? 'globe' : 'server', 'sm'), h('b', srv.name), h('span', srv.remote ? t('tg.remote_short') : t('tg.local_short'))] : getTarget());
    serverChip.className = `ex-server ${srv && srv.remote ? 'remote' : 'local'}`;
    drawCrumbs(); drawPlaces(); draw(); onSelect(selected(), st.data);
    clear(extra, toolbar(api_));
  }
  function selected() { return (st.data ? st.data.entries : []).filter(e => st.sel.has(e.path)); }
  function visible() {
    const col = COLS.find(c => c.id === st.sort) || COLS[0];
    const rows = st.data.entries.filter(e => !st.q || e.name.toLowerCase().includes(st.q));
    return rows.sort((a, b) => (isDir(b) - isDir(a)) || (col.key(a) < col.key(b) ? -st.dir : col.key(a) > col.key(b) ? st.dir : 0) || a.name.localeCompare(b.name));
  }
  function draw() {
    const d = st.data;
    const rows = d.entries ? visible() : [];
    const span = compact ? 4 : 7;
    if (d.error === 'permission_denied') {
      clear(listBody, h('tr', h('td', { colSpan: span }, h('div.empty', icon('lock'), t('dir_no_permission', { user: '' }), h('div.small', t('dir_no_permission_hint'))))));
    } else if (d.unread) {
      clear(listBody, h('tr', h('td', { colSpan: span }, h('div.empty', icon('alert'), t('cannot_open'), h('div.small.mono', `${d.path || '~'}: ${d.unread}`)))));
    } else if (!d.entries.length) {
      clear(listBody, h('tr', h('td', { colSpan: span }, h('div.empty', icon('folder'), t('empty_folder')))));
    } else if (!rows.length) {
      clear(listBody, h('tr', h('td', { colSpan: span }, h('div.empty', icon('search'), t('ex.no_match', { q: st.q })))));
    } else {
      clear(listBody, rows.map((e, idx) => {
        const sel = st.sel.has(e.path);
        const selectable = mode === 'any' || (mode === 'dir' ? isDir(e) : true);
        const open = () => isDir(e) ? go(e.path) : (onOpen && onOpen(e));
        const pick = ev => {
          if (!selectable) { if (e.type === 'dir') go(e.path); return; }
          if (multiple && (ev.ctrlKey || ev.metaKey)) { sel ? st.sel.delete(e.path) : st.sel.add(e.path); }
          else if (multiple && ev.shiftKey && st.anchor !== null) { const [a, b] = [st.anchor, idx].sort((x, y) => x - y); rows.slice(a, b + 1).forEach(x => st.sel.add(x.path)); }
          else { st.sel.clear(); st.sel.add(e.path); }
          st.anchor = idx; draw(); onSelect(selected(), d);
          listBody.querySelector(`tr[data-i="${idx}"]`)?.focus();
        };
        const kind = isDir(e) ? t('ex.folder') : e.type === 'link' ? t('ex.link') : t('ex.file');
        return h('tr.clickable', { class: [sel ? 'selected' : '', isDir(e) ? 'is-dir' : ''].join(' '), tabindex: 0, 'data-i': idx, 'aria-selected': String(sel), ondblclick: open,
          onkeydown: ev => {
            if (ev.target.closest('input')) return;
            if (ev.key === 'Enter') { ev.preventDefault(); open(); }
            else if (ev.key === ' ') { ev.preventDefault(); pick(ev); }
            else if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); listBody.querySelector(`tr[data-i="${idx + (ev.key === 'ArrowDown' ? 1 : -1)}"]`)?.focus(); }
            else if (ev.key === 'Backspace' && st.data.parent) { ev.preventDefault(); go(st.data.parent); }
          },
          onclick: ev => { if (ev.target.closest('input')) return; pick(ev); } },
          multiple ? h('td.cb', h('input', { type: 'checkbox', checked: sel, disabled: !selectable, 'aria-label': e.name, onchange: ev => { ev.target.checked ? st.sel.add(e.path) : st.sel.delete(e.path); st.anchor = idx; draw(); onSelect(selected(), d); } })) : null,
          h('td.c-name', h('div.fname', { title: `${e.path}${e.type === 'link' ? ' → ' + (e.link_target || '') : ''} (${kind})` }, fileIcon(e), h('span', e.name), e.type === 'link' ? h('span.muted.tiny.lt', '→ ' + (e.link_target || '')) : null,
            e.special && e.special.setuid ? h('span.badge.err', 'SUID') : null, e.special && e.special.setgid ? h('span.badge.warn', 'SGID') : null,
            e.special && e.special.sticky ? h('span.badge.info', 'Sticky') : null,
            !e.readable ? h('span.badge', { title: t('not_readable') }, icon('lock', 'sm')) : null)),
          compact ? null : h('td.c-perm', h('span.row.nowrap', { style: { gap: '6px' } }, permText(e.mode_symbolic), h('span.oct', e.mode_octal))),
          h('td.c-owner', h('span.nowrap', e.owner, h('span.og-group', `:${e.group}`))), compact ? null : h('td.c-group', e.group),
          h('td.num.c-size', isDir(e) ? '' : fmt.bytes(e.size)),
          compact ? null : h('td.c-mtime.muted.small.mono.nowrap', fmt.time(e.mtime)));
      }));
    }
    const sl = selected();
    clear(info, h('span.nowrap', t('n_items', { n: d.entries.length }), sl.length ? ` · ${t('n_selected', { n: sl.length })}` : ''),
      sl.length === 1 ? h('span.ex-selpath', h('span.muted', t('ex.selected') + ':'), h('code', { title: sl[0].path }, h('bdi', { dir: 'ltr' }, sl[0].path)),
        h('button.btn.ghost.icon.sm', { title: t('copy'), 'aria-label': t('copy'), onclick: ev => { ev.stopPropagation(); copyText(sl[0].path); } }, icon('copy', 'sm')))
        : h('span.row.nowrap.ex-self', { style: { gap: '8px' } }, d.self ? [h('span', t('this_folder') + ':'), permText(d.self.mode_symbolic || ''), h('span', `${d.self.owner || ''}:${d.self.group || ''}`),
          d.self.writable ? h('span.badge.ok', t('writable')) : h('span.badge', t('read_only'))] : null));
    requestAnimationFrame(hint);
  }
  const api_ = { el, go, refresh: () => go(st.path), selected, path: () => st.path, data: () => st.data,
    select(paths) { st.sel = new Set(paths); draw(); onSelect(selected(), st.data); } };
  go(path);
  return api_;
}

export function pickPath({ mode = 'any', multiple = false, start = '' } = {}) {
  return new Promise(resolve => {
    let chosen = [];
    let result = null;
    const lbl = h('span.mono.small.muted', '');
    const ex = explorer({ path: start ? (start.endsWith('/') ? start : start.replace(/\/[^/]*$/, '') || '/') : '', multiple, mode, compact: true, height: '52vh',
      onSelect: (sel, d) => { chosen = sel.map(e => e.path); lbl.textContent = chosen.length ? chosen.join(', ') : (mode === 'dir' ? d.path : ''); } });
    const m = modal({ title: mode === 'dir' ? t('choose_folder') : t('choose_files'), iconName: 'folder', size: 'wide', body: ex.el, onClose: () => resolve(result),
      foot: [h('div.left', lbl),
        h('button.btn', { onclick: () => m.close() }, t('cancel')),
        mode === 'dir' ? h('button.btn', { onclick: () => { result = [ex.path()]; m.close(); } }, t('use_this_folder')) : null,
        h('button.btn.primary', { onclick: () => { result = chosen.length ? chosen : (mode === 'dir' ? [ex.path()] : null); m.close(); } }, t('select'))] });
  });
}
