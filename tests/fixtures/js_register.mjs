// node --import: load lac/static/js/*.js as modules, with app.js (the page shell) replaced by a stub
import { register } from 'node:module';
register('data:text/javascript,' + encodeURIComponent(`
export async function resolve(s, c, n) { return s.endsWith('/app.js') ? { url: 'data:text/javascript,export const selectTarget=()=>{};', shortCircuit: true } : n(s, c); }
export async function load(u, c, n) { return u.startsWith('file:') && u.endsWith('.js') ? { ...await n(u, { ...c, format: 'module' }), format: 'module' } : n(u, c); }`), import.meta.url);
