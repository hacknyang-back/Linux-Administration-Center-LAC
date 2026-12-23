// API client: session cookie + CSRF header + language header.
import { getLang } from './i18n.js';

let csrf = null;
export const setCsrf = v => { csrf = v; };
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

// A call that is not pinned belongs to the server that was selected when it was sent. If the selection changed before the
// answer came, the answer is dropped (the promise never settles): it must not be painted under another server's name.
const dropped = () => new Promise(() => {});

async function req(method, url, body, pinned) {
  const target = pinned ?? getTarget();
  const headers = { 'X-LAC-Lang': getLang(), 'X-LAC-Target': target };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET' && csrf) headers['X-CSRF-Token'] = csrf;
  const r = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), credentials: 'same-origin' });
  let data = null;
  try { data = await r.json(); } catch { data = null; }
  if (r.status === 401 && !url.startsWith('/api/login')) { window.dispatchEvent(new CustomEvent('lac:logout')); }
  if (pinned === undefined && getTarget() !== target) return dropped();     // after the 401 check: an expired session is always seen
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
