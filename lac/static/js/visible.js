// Timers that run only while the tab is shown. A hidden tab neither asks the server nor draws; when it is shown again the
// callback runs at once, so what is on screen is current again before the next tick (a plain setInterval keeps asking, and
// repainting, for a tab nobody looks at).
//   every(ms, fn, { onShow })  → stop()   onShow: what to run on return (default fn; false = nothing)
export function every(ms, fn, { onShow = fn } = {}) {
  let id = null;
  const start = () => { if (id === null) id = setInterval(fn, ms); };
  const stop = () => { if (id !== null) { clearInterval(id); id = null; } };
  const changed = () => { if (document.hidden) stop(); else { if (onShow) onShow(); start(); } };
  document.addEventListener('visibilitychange', changed);
  if (!document.hidden) start();
  return () => { stop(); document.removeEventListener('visibilitychange', changed); };
}
