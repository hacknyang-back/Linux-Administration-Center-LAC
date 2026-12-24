// Look of the page, in one place: two independent choices.
//   brightness  localStorage lac.theme  = light|dark          -> <html data-theme>   (no value: the OS setting)
//   design      localStorage lac.design = classic|ember|orbit -> <html data-design>  (no attribute = classic, the v1.1 baseline)
// A design is a layout (navigation, dashboard composition, component style), not a palette, and works in light and dark.
// Events: 'lac:theme' after any change (charts redraw, labels update), 'lac:design' when the design changed (the shell is rebuilt).
export const DESIGNS = ['ember', 'orbit', 'classic'];
const FIRST = 'ember';            // what a browser without a choice gets
const root = document.documentElement;
const known = (v, list) => (list.includes(v) ? v : null);

export const getTheme = () => known(localStorage.getItem('lac.theme'), ['light', 'dark']) || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
// lac.preset: the key of the earlier preset experiment, still honoured so that choice is not lost
export const getDesign = () => known(localStorage.getItem('lac.design'), DESIGNS) || known(localStorage.getItem('lac.preset'), DESIGNS) || FIRST;

function paint() {
  const d = getDesign();
  root.dataset.theme = getTheme();
  if (d === 'classic') delete root.dataset.design; else root.dataset.design = d;
}
export function initLook() { paint(); }
export function setTheme(v) {
  localStorage.setItem('lac.theme', v); paint();
  window.dispatchEvent(new Event('lac:theme'));
}
export const toggleTheme = () => setTheme(getTheme() === 'dark' ? 'light' : 'dark');
export function setDesign(v) {
  if (!known(v, DESIGNS) || v === getDesign()) return;
  localStorage.setItem('lac.design', v); localStorage.removeItem('lac.preset'); paint();
  window.dispatchEvent(new Event('lac:design'));
  window.dispatchEvent(new Event('lac:theme'));
}
export const nextDesign = () => DESIGNS[(DESIGNS.indexOf(getDesign()) + 1) % DESIGNS.length];
