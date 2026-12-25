// API client: session cookie + the session's token + language header.
import { getLang } from './i18n.js';

// The token comes with the answer to the login and stays in this origin's storage. A browser sends LAC's cookie to every program on 127.0.0.1,
// whatever its port, but storage belongs to one port: the token is what another program cannot get. It goes with every call, reading included.
// Read anew for each call: another tab may have signed in or out.
const CKEY = 'lac.csrf';
const csrf = () => localStorage.getItem(CKEY);
export const setCsrf = v => (v ? localStorage.setItem(CKEY, v) : localStorage.removeItem(CKEY));
// Management target: 'local' (this server) or a registered server id. Sent with every API call;
// the server refuses (409) pages that are not available for remote targets.
// The target is pinned PER TAB (sessionStorage keeps it across a reload): switching servers in one tab must never redirect
// the next command of another tab, which still shows the old server's name. localStorage only seeds a new tab.
const TKEY = 'lac.target';
let target = sessionStorage.getItem(TKEY) || localStorage.getItem(TKEY) || 'local';
sessionStorage.setItem(TKEY, target);
export const getTarget = () => target;
export const setTarget = v => { target = String(v || 'local'); sessionStorage.setItem(TKEY, target); localStorage.setItem(TKEY, target); };
export class ApiError extends Error { constructor(status, detail, reason = '') { super(detail); this.status = status; this.detail = detail; this.reason = reason; } }

// Two hours without use end the session, and a page that refreshes itself is not use: every call says how long ago a person did something
// here. Pointer movements do not count, because a browser reports them also when the page moves below a pointer that lies still.
let used = Date.now();
for (const n of ['pointerdown', 'keydown', 'wheel', 'click', 'input']) window.addEventListener(n, e => { if (e.isTrusted) used = Date.now(); }, { capture: true, passive: true });
export const idle = () => Math.max(0, Math.round((Date.now() - used) / 1000));

// A call that is not pinned belongs to the server that was selected when it was sent. If the selection changed before the
// answer came, the answer is dropped (the promise never settles): it must not be painted under another server's name.
const dropped = () => new Promise(() => {});

async function req(method, url, body, pinned) {
  const target = pinned ?? getTarget();
  const token = csrf(), headers = { 'X-LAC-Page': '2', 'X-LAC-Lang': getLang(), 'X-LAC-Target': target, 'X-LAC-Idle': String(idle()) };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers['X-CSRF-Token'] = token;
  const r = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), credentials: 'same-origin' });
  let data = null;
  try { data = await r.json(); } catch { data = null; }
  const refused = r.status === 403 && data?.detail === 'csrf';        // a cookie, but not with this token
  if (refused && csrf() && csrf() !== token) return req(method, url, body, target);     // another tab has just signed in again: nothing was done yet
  if ((r.status === 401 || refused) && !url.startsWith('/api/login')) { if (csrf() === token) setCsrf(null); window.dispatchEvent(new CustomEvent('lac:logout')); }
  if (pinned === undefined && getTarget() !== target) return dropped();     // after the 401 check: an expired session is always seen
  if (r.ok && (url === '/api/logout' || url === '/api/password')) setCsrf(null);        // both end the session
  if (!r.ok) throw new ApiError(r.status, (data && data.detail) || r.statusText, data && data.message);
  return data;
}
export const api = {
  // target (optional): pin one server for this call (the editor keeps reading/saving the server it opened a file on)
  get: (url, params, target) => {
    if (params) { const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')); url += (url.includes('?') ? '&' : '?') + q; }
    return req('GET', url, undefined, target);
  },
  post: (url, body = {}, target) => req('POST', url, body, target),
  preview: (action, args, target) => req('POST', `/api/actions/${action}/preview`, { args }, target),
  run: (action, args, opts = {}, target) => req('POST', `/api/actions/${action}/run`, { args, ...opts }, target),
};
