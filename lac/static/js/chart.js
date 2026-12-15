// Minimal responsive canvas line/area chart (no dependencies). Colors come from CSS variables as the canvas sees them, so a card
// may redefine them for itself. marks: dashed reference lines (the caution/critical limits); tip: a dot on the newest sample.
export function lineChart(canvas, { series, max = null, fmtY = v => v, points = 150, spark = false, xLabels = null, marks = [], tip = false, steps = 4 }) {
  const ctx = canvas.getContext('2d');
  const css = n => getComputedStyle(canvas).getPropertyValue(n).trim();
  const font = px => `${px}px ${css('--font-sans') || 'system-ui'}`;
  let data = series.map(() => []);
  let hover = null, left = 0;
  function draw() {
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth, hgt = canvas.clientHeight;
    if (!w || !hgt) return;
    if (canvas.width !== w * dpr) { canvas.width = w * dpr; canvas.height = hgt * dpr; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, hgt);
    const all = data.flat();
    const top = max ?? Math.max(1, ...all) * 1.15;
    ctx.font = font(11);
    const padL = spark ? 0 : Math.ceil(Math.max(...Array.from({ length: steps + 1 }, (_, g) => ctx.measureText(String(fmtY(top * g / steps))).width))) + 12;
    left = padL;
    const padR = spark ? 0 : 8, padT = spark ? 2 : 10, padB = spark ? 0 : 22;
    const X = i => padL + (w - padL - padR) * (i / Math.max(points - 1, 1));
    const Y = v => padT + (hgt - padT - padB) * (1 - Math.min(v, top) / top);
    if (!spark) {
      ctx.strokeStyle = css('--chart-grid'); ctx.fillStyle = css('--text-3'); ctx.lineWidth = 1; ctx.font = font(11); ctx.textAlign = 'right';
      for (let g = 0; g <= steps; g++) {
        const v = top * g / steps, y = Y(v);
        ctx.beginPath(); ctx.moveTo(padL, y + .5); ctx.lineTo(w - padR, y + .5); ctx.stroke();
        ctx.fillText(fmtY(v), padL - 6, y + 4);
      }
    }
    for (const [v, c] of marks) {
      ctx.save(); ctx.setLineDash([3, 5]); ctx.strokeStyle = css(c); ctx.globalAlpha = .75; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(padL, Y(v) + .5); ctx.lineTo(w - padR, Y(v) + .5); ctx.stroke(); ctx.restore();
    }
    if (!spark && xLabels && xLabels.length > 1) {   // time axis: evenly spaced labels, first/last aligned to the plot edges
      ctx.fillStyle = css('--text-3'); ctx.font = font(11); ctx.textBaseline = 'alphabetic';
      xLabels.forEach((l, i) => {
        const x = padL + (w - padL - padR) * (i / (xLabels.length - 1));
        ctx.textAlign = i === 0 ? 'left' : i === xLabels.length - 1 ? 'right' : 'center'; ctx.fillText(l, x, hgt - 3);
      });
    }
    series.forEach((s, si) => {
      const d = data[si];
      if (d.length < 2) return;
      const off = points - d.length;
      const color = css(s.color) || s.color;
      ctx.beginPath();
      d.forEach((v, i) => { const x = X(i + off), y = Y(v); i ? ctx.lineTo(x, y) : ctx.moveTo(x, y); });
      ctx.strokeStyle = color; ctx.lineWidth = spark ? 1.5 : 2; ctx.lineJoin = 'round'; ctx.stroke();
      if (s.fill !== false) {
        ctx.lineTo(X(points - 1), Y(0)); ctx.lineTo(X(off), Y(0)); ctx.closePath();
        const grad = ctx.createLinearGradient(0, padT, 0, hgt);
        grad.addColorStop(0, color + '55'); grad.addColorStop(1, color + '00');
        ctx.fillStyle = grad; ctx.fill();
      }
      if (tip) { ctx.beginPath(); ctx.arc(X(points - 1) - 1, Y(d[d.length - 1]), 3.5, 0, 7); ctx.fillStyle = color; ctx.fill(); }
    });
    if (hover !== null && !spark) {
      const i = hover; const x = X(i);
      ctx.strokeStyle = css('--border-strong'); ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, hgt - padB); ctx.stroke();
      const labels = series.map((s, si) => { const d = data[si]; const v = d[i - (points - d.length)]; return v === undefined ? null : `${s.label}: ${fmtY(v)}`; }).filter(Boolean);
      if (labels.length) {
        ctx.font = font(12); const tw = Math.max(...labels.map(l => ctx.measureText(l).width)) + 16;
        const bx = Math.min(x + 8, w - tw - 4), by = padT + 4;
        ctx.fillStyle = css('--bg-elev'); ctx.strokeStyle = css('--border'); ctx.fillRect(bx, by, tw, labels.length * 17 + 8); ctx.strokeRect(bx, by, tw, labels.length * 17 + 8);
        ctx.fillStyle = css('--text'); ctx.textAlign = 'left'; labels.forEach((l, k) => ctx.fillText(l, bx + 8, by + 17 + k * 17));
      }
    }
  }
  canvas.addEventListener('mousemove', e => { const r = canvas.getBoundingClientRect();
    hover = Math.min(points - 1, Math.max(0, Math.round((e.clientX - r.left - left) / (r.width - left - (spark ? 0 : 8)) * (points - 1)))); draw(); });
  canvas.addEventListener('mouseleave', () => { hover = null; draw(); });
  const ro = new ResizeObserver(() => draw()); ro.observe(canvas);
  return {
    set(arrays) { data = arrays.map(a => a.slice(-points)); draw(); },
    push(values) { values.forEach((v, i) => { data[i].push(v); if (data[i].length > points) data[i].shift(); }); draw(); },
    redraw: draw,
    destroy() { ro.disconnect(); },
  };
}
