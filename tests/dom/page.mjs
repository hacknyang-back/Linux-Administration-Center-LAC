// Starts the real app.js of LAC in a DOM (jsdom) without a browser and without a server: index.html, its boot script and every module are
// the files that are served; only the answers of the API come from a file (tests/test_design_dom.py takes them from the real web app).
// A DOM has no layout and no colours: what this can check is which elements are there, where the keyboard is and what is asked and stored.
//   JSDOM=/path/node_modules node page.mjs   is never run alone: a scenario imports open() (scenarios.mjs, bench.mjs)
import { existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const { JSDOM } = createRequire(join(process.env.JSDOM || process.cwd(), 'x.js'))('jsdom');
export const wait = ms => new Promise(r => setTimeout(r, ms));
export async function until(fn, what = String(fn), ms = 4000) {
  for (const end = Date.now() + ms; Date.now() < end; await wait(5)) { const v = fn(); if (v) return v; }
  throw new Error('waited in vain for: ' + what);
}

/** statics: a copy of lac/static whose package.json says "type": "module" · answers: { path: JSON } · store: localStorage before the page opens
 *  · dark: the OS setting · phone: a narrow window · missing: stylesheets that cannot be read · hold: ms until a stylesheet arrives */
export async function open({ statics, answers, store = {}, session = {}, hash = '', dark = false, phone = false, missing = [], hold = 0 }) {
  const html = readFileSync(join(statics, 'index.html'), 'utf8');
  const dom = new JSDOM(html, { url: 'http://127.0.0.1:18710/' + hash, pretendToBeVisual: true }), w = dom.window, d = w.document;
  const asked = [], errors = [], sheets = [], file = href => join(statics, new URL(href, w.location.href).pathname.replace(/^\/static\//, ''));
  const media = new Map();
  w.matchMedia = q => { if (!media.has(q)) { const m = new w.EventTarget(); m.media = q; m.matches = /dark/.test(q) ? dark : /max-width: 860px/.test(q) ? phone : false; media.set(q, m); } return media.get(q); };
  // a stylesheet that a script adds: the file must exist, then `load` comes as in a browser; --hn-skin is read from the files that came
  const computed = w.getComputedStyle.bind(w);
  const skinOf = () => [...d.querySelectorAll('link[data-came]')].map(l => /--hn-skin:\s*(\w+)/.exec(readFileSync(file(l.href), 'utf8'))?.[1]).find(s => s && s === d.documentElement.dataset.skin) || '';
  w.getComputedStyle = (el, p) => { const s = computed(el, p); return el === d.documentElement ? new Proxy(s, { get: (o, k) => k === 'getPropertyValue' ? n => n === '--hn-skin' ? skinOf() : o.getPropertyValue(n) : typeof o[k] === 'function' ? o[k].bind(o) : o[k] }) : s; };
  const came = l => { const ok = existsSync(file(l.href)) && !missing.some(m => l.href.includes(m)); sheets.push(new URL(l.href).pathname); setTimeout(() => { if (!l.isConnected) return; if (ok) l.dataset.came = ''; l.dispatchEvent(new w.Event(ok ? 'load' : 'error')); }, hold); };
  new w.MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.localName === 'link' && n.rel === 'stylesheet' && came(n)))).observe(d.head, { childList: true });
  w.HTMLCanvasElement.prototype.getContext = () => new Proxy({}, { get: (o, k) => k in o ? o[k] : k === 'measureText' ? () => ({ width: 10 }) : () => ({ addColorStop() {} }), set: (o, k, v) => { o[k] = v; return true; } });
  w.Element.prototype.scrollIntoView = () => {};
  w.ResizeObserver = class { observe() {} disconnect() {} unobserve() {} };
  const fetch = async (url, o = {}) => {
    const path = String(url).split('?')[0]; asked.push(`${o.method || 'GET'} ${path}`);
    const body = path in answers ? answers[path] : null;
    if (!body) errors.push('no answer prepared for ' + url);
    return { ok: !!body, status: body ? 200 : 404, statusText: 'x', json: async () => structuredClone(body) };
  };
  w.localStorage.setItem('lac.lang', 'ko'); w.localStorage.setItem('lac.csrf', 'token');       // signed in: the page holds the token of its session
  for (const [k, v] of Object.entries(store)) w.localStorage.setItem(k, v);
  for (const [k, v] of Object.entries(session)) w.sessionStorage.setItem(k, v);
  const names = ['document', 'Node', 'Element', 'HTMLElement', 'Event', 'CustomEvent', 'KeyboardEvent', 'MouseEvent', 'MutationObserver', 'ResizeObserver', 'localStorage', 'sessionStorage', 'location', 'matchMedia', 'getComputedStyle', 'requestAnimationFrame', 'cancelAnimationFrame', 'innerWidth', 'innerHeight', 'devicePixelRatio', 'DOMParser', 'navigator'];
  for (const n of names) Object.defineProperty(globalThis, n, { value: typeof w[n] === 'function' && /^(get|request|cancel)/.test(n) ? w[n].bind(w) : w[n], configurable: true, writable: true });
  Object.assign(globalThis, { window: w, fetch, CSS: { escape: s => String(s).replace(/[^\w-]/g, c => '\\' + c) } });
  w.fetch = fetch; w.CSS = globalThis.CSS;
  const log = console.error; console.error = (...a) => { errors.push(a.map(x => x?.stack || String(x)).join(' ')); };
  process.on('unhandledRejection', e => errors.push('unhandled: ' + (e?.stack || e)));
  w.addEventListener('error', e => errors.push('window error: ' + (e.error?.stack || e.message)));
  for (const s of d.querySelectorAll('script[src]:not([type])')) {                 // classic scripts of <head>, before any module
    Object.defineProperty(d, 'currentScript', { value: s, configurable: true });
    (0, eval)(readFileSync(file(s.src), 'utf8'));
    delete d.currentScript;
  }
  const t0 = performance.now();
  const app = await import(pathToFileURL(join(statics, 'js/app.js')).href), evaluated = performance.now() - t0;
  return { w, d, app, asked, errors, sheets, log, evaluated, t0, $: q => d.querySelector(q), $$: q => [...d.querySelectorAll(q)], html: d.documentElement,
    media: (q, on) => { for (const [k, m] of media) if (k.includes(q)) { m.matches = on; const e = new w.Event('change'); e.matches = on; m.dispatchEvent(e); } },
    key: (key, o = {}) => (d.activeElement || d.body).dispatchEvent(new w.KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...o })) };
}
