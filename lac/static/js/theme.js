// Look of the page, in one place: two independent choices, stored in this browser under the keys LAC has always used.
//   brightness  localStorage lac.theme  = light|dark                         -> <html data-theme>   (no value: the OS setting, followed live)
//   design      localStorage lac.design = ember|classic|arena|dense|orbit    -> <html data-design data-skin>
// Four designs come from the shared foundation (static/hsf, HSF 1.3.0), which paints them and fetches arena and dense only when they are chosen.
// Orbit is LAC's own: the foundation reads a stored `orbit` as Classic, so this file puts Orbit back on top, with css/orbit.css fetched on demand.
// A stored value is changed by a person's choice only. Unknown ones and files that do not arrive show the nearest design and leave it alone.
// Events: 'lac:design' when the design changed (the frame or the dashboard may be rebuilt), then 'lac:theme' after any change (charts redraw).
import * as HN from '../hsf/dist/hn-foundation.esm.js';

export const DESIGNS = ['ember', 'classic', 'arena', 'dense', 'orbit'];
const SKINS = '/static/hsf/dist/skins/{}.css /static/css/skin-{}.css', ORBIT = '/static/css/orbit.css';      // SKINS: the same words as in index.html
const root = document.documentElement;
const quiet = fn => { try { return fn(); } catch { return null; } };      // storage may be blocked: the choice then holds until the page is closed
const read = k => quiet(() => localStorage.getItem(k));

let orbitHere = false, loading = null, wanted = null, held = null, busy = null, shown;
/** What was chosen, if this version knows it. lac.preset: the key of an earlier experiment, still honoured so that choice is not lost. */
const chosen = () => [held, read('lac.design'), read('lac.preset')].find(v => DESIGNS.includes(v)) || null;
export const getTheme = HN.getTheme;
/** The design on the screen. Orbit counts from the moment its stylesheet is here; a look that could not be read is the layout under it. */
export const getDesign = () => (chosen() === 'orbit' && orbitHere ? 'orbit' : HN.getDesign());

function loadOrbit() {
  return loading ||= new Promise(done => {
    const link = Object.assign(document.createElement('link'), { rel: 'stylesheet', href: ORBIT });
    const end = ok => { clearTimeout(late); orbitHere = ok; if (!ok) { link.remove(); loading = null; } done(ok); };      // asked again at the next choice
    const late = setTimeout(end, 5000, false);
    link.onload = () => end(true); link.onerror = () => end(false);
    document.head.append(link);
  });
}
// every change ends here, whoever made it: a click, another tab, the OS setting, a stylesheet that arrived late
function settle() {
  const d = getDesign(), changed = shown !== undefined && shown !== d;
  if (d === 'orbit') { root.dataset.design = 'orbit'; delete root.dataset.skin; }
  else if (chosen() === 'orbit' && !loading) loadOrbit().then(ok => ok && settle());      // chosen in another tab
  shown = d;
  if (changed) window.dispatchEvent(new Event('lac:design'));
  window.dispatchEvent(new Event('lac:theme'));
}
/** Before the first render. Resolves when the chosen design can be drawn. */
export async function initLook() {
  window.addEventListener('hn:theme', settle);
  const orbit = chosen() === 'orbit' ? loadOrbit() : null;
  HN.initLook({ themeKey: 'lac.theme', designKey: 'lac.design', skins: SKINS, design: chosen() || 'ember' });
  if (await orbit) settle();
}
export const setTheme = v => HN.setTheme(v);
export const toggleTheme = () => HN.toggleTheme();
/** Resolves to false when the design's stylesheet could not be read: the page and the stored choice stay as they were. Of quick choices the last one counts. */
export async function setDesign(v) {
  if (!DESIGNS.includes(v)) return true;
  wanted = v;
  if (v === getDesign() && v === chosen()) return true;
  if (v !== 'orbit') {
    const was = held; held = null;      // the foundation asks the storage, not this file
    const ok = await (busy = HN.setDesign(v));
    if (ok === false) held = was; else if (chosen() === v) quiet(() => localStorage.removeItem('lac.preset'));
    return ok;
  }
  const [ok] = await Promise.all([loadOrbit(), busy]);
  if (!ok || wanted !== v) return ok || wanted !== v;
  quiet(() => { localStorage.setItem('lac.design', v); localStorage.removeItem('lac.preset'); });
  if (read('lac.design') !== v) held = v;
  HN.setTheme(getTheme(), { store: false });      // the foundation puts its own skin away; settle() then draws Orbit
  return true;
}
export const nextDesign = () => DESIGNS[(DESIGNS.indexOf(getDesign()) + 1) % DESIGNS.length];
