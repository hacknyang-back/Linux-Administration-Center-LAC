/* HackNyang Admin Design System — usage gauge helpers (v1.0). No dependencies, no product code, no network.
   One rule for "normal / caution / critical" so the ring colour, the status word and the health list always agree.
   Thresholds: caution >= 75 %, critical >= 90 % of the used share (LAC's existing rule: ring 75/90, health checks 90).
   CPU is judged on a sustained average (default 15 samples = 30 s at 2 s sampling) so a short spike is not shown as a fault;
   the ring still FILLS with the current value. Memory = (total - available) / total; disk = used share of the filesystem. */
export const THRESHOLDS = { warn: 75, crit: 90 };
export const CPU_WINDOW = 15;

export function usageState(pct, th = THRESHOLDS) {
  if (!Number.isFinite(pct)) return 'unknown';
  return pct >= th.crit ? 'crit' : pct >= th.warn ? 'warn' : 'ok';
}
export const mean = a => (a.length ? a.reduce((s, v) => s + v, 0) / a.length : NaN);
export const sustained = (values, n = CPU_WINDOW) => mean(values.slice(-n));

const NS = 'http://www.w3.org/2000/svg', R = 32, C = 2 * Math.PI * R;
/** Ring gauge: <div class="hn-gauge" role="meter"> with a big centre number. el.set(pct, state, {text, label, valuetext}) */
export function gauge({ label = '' } = {}) {
  const el = document.createElement('div');
  el.className = 'hn-gauge';
  el.setAttribute('role', 'meter');
  el.setAttribute('aria-valuemin', '0'); el.setAttribute('aria-valuemax', '100');
  if (label) el.setAttribute('aria-label', label);
  const svg = document.createElementNS(NS, 'svg');
  svg.setAttribute('viewBox', '0 0 76 76'); svg.setAttribute('aria-hidden', 'true');
  const track = document.createElementNS(NS, 'circle'), val = document.createElementNS(NS, 'circle');
  track.setAttribute('class', 'track'); val.setAttribute('class', 'val');
  for (const c of [track, val]) { c.setAttribute('cx', 38); c.setAttribute('cy', 38); c.setAttribute('r', R); }
  val.setAttribute('stroke-dasharray', C); val.setAttribute('stroke-dashoffset', C);
  svg.append(track, val);
  const num = document.createElement('span');
  num.className = 'hn-gauge-num';
  el.append(svg, num);
  el.set = (pct, state, { text = String(Math.round(pct)), valuetext = '' } = {}) => {
    const p = Number.isFinite(pct) ? Math.min(100, Math.max(0, pct)) : 0;   // no data -> empty ring (state 'unknown')
    val.setAttribute('stroke-dashoffset', C * (1 - p / 100));   // fill is proportional to the real percentage
    el.dataset.state = state;
    const run = document.createElement('span');   // number + '%' as one inline run: baseline-aligned, centred as a unit
    run.append(text, Object.assign(document.createElement('small'), { textContent: '%' }));
    num.replaceChildren(run);
    if (Number.isFinite(pct)) el.setAttribute('aria-valuenow', String(Math.round(pct))); else el.removeAttribute('aria-valuenow');
    el.setAttribute('aria-valuetext', valuetext || (Number.isFinite(pct) ? `${Math.round(pct)}%` : ''));
  };
  return el;
}
