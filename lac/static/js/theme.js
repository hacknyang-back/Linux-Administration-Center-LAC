// Design mode of the page, in one place: the classic Light / Dark theme plus two light presets (Ember Refined, Orbit Refined).
//   localStorage lac.theme  = light|dark  — the classic choice; a preset never overwrites it, so leaving the preset returns to it
//   localStorage lac.preset = ember|orbit — absent (or anything else) = no preset
//   <html data-theme data-preset>         — a preset always runs with data-theme="light" (its CSS only redefines --hn-* tokens)
// Every change fires the existing 'lac:theme' event: charts redraw, buttons and the Settings page update their labels.
export const PRESETS = { ember: 'Ember Refined', orbit: 'Orbit Refined' };
const root = document.documentElement;
const known = (v, list) => (list.includes(v) ? v : null);

export const getPreset = () => known(root.dataset.preset, Object.keys(PRESETS));
export const getTheme = () => known(localStorage.getItem('lac.theme'), ['light', 'dark']) || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
export const storedMode = () => known(localStorage.getItem('lac.preset'), Object.keys(PRESETS)) || getTheme();
export const nextPreset = () => (getPreset() === 'ember' ? 'orbit' : 'ember');

export function applyMode(mode) {   // light | dark | ember | orbit
  if (mode in PRESETS) {
    root.dataset.theme = 'light'; root.dataset.preset = mode;
    localStorage.setItem('lac.preset', mode);
  } else {
    root.dataset.theme = mode; delete root.dataset.preset;
    localStorage.setItem('lac.theme', mode); localStorage.removeItem('lac.preset');
  }
  window.dispatchEvent(new Event('lac:theme'));
}
export const toggleClassic = () => applyMode(getPreset() ? getTheme() : root.dataset.theme === 'dark' ? 'light' : 'dark');
export const cyclePreset = () => applyMode(nextPreset());
