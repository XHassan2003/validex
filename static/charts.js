// Small SVG charts drawn by hand: no chart library, works offline.
const Charts = (() => {
  const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const polar = (cx, cy, r, a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];

  function donut(parts, {size = 180, thick = 26, center = "", sub = ""} = {}) {
    const total = parts.reduce((n, p) => n + p.value, 0) || 1, r = (size - thick) / 2, c = size / 2;
    let a = -Math.PI / 2, arcs = "";
    parts.filter(p => p.value > 0).forEach(p => {
      const sweep = (p.value / total) * Math.PI * 2 - 0.0001;
      const [x1, y1] = polar(c, c, r, a), [x2, y2] = polar(c, c, r, a + sweep);
      arcs += `<path d="M${x1} ${y1} A${r} ${r} 0 ${sweep > Math.PI ? 1 : 0} 1 ${x2} ${y2}" fill="none" stroke="${p.color}" stroke-width="${thick}"><title>${p.label}: ${p.value}</title></path>`;
      a += sweep + 0.0001;
    });
    return `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" role="img" aria-label="${parts.map(p => p.label + " " + p.value).join(", ")}">
      <circle cx="${c}" cy="${c}" r="${r}" fill="none" stroke="${css("--sunk")}" stroke-width="${thick}"/>${arcs}
      <text x="${c}" y="${c + 2}" text-anchor="middle" font-size="28" font-weight="800" fill="${css("--ink")}">${center}</text>
      <text x="${c}" y="${c + 22}" text-anchor="middle" font-size="11" fill="${css("--muted")}">${sub}</text></svg>`;
  }

  function gauge(score, grade, size = 120) {
    const r = size / 2 - 10, c = size / 2, frac = Math.max(0, Math.min(100, score || 0)) / 100;
    const col = score >= 90 ? css("--pass") : score >= 70 ? css("--warn") : css("--fail");
    const start = Math.PI * 0.75, span = Math.PI * 1.5;
    const arc = (f, color, w) => { const [x1, y1] = polar(c, c, r, start), [x2, y2] = polar(c, c, r, start + span * f);
      return `<path d="M${x1} ${y1} A${r} ${r} 0 ${span * f > Math.PI ? 1 : 0} 1 ${x2} ${y2}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"/>`; };
    return `<svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" role="img" aria-label="Overall score ${score} of 100, grade ${grade}">
      ${arc(1, css("--sunk"), 11)}${frac > 0 ? arc(frac, col, 11) : ""}
      <text x="${c}" y="${c + 6}" text-anchor="middle" font-size="32" font-weight="800" fill="${css("--ink")}">${score ?? "–"}</text>
      <text x="${c}" y="${c + 28}" text-anchor="middle" font-size="13" font-weight="800" fill="${col}">Grade ${grade}</text></svg>`;
  }

  function radar(cats, labels, size = 260) {
    const keys = Object.keys(cats); if (keys.length < 3) return "";
    const c = size / 2, r = size / 2 - 42, n = keys.length, ang = i => -Math.PI / 2 + (i / n) * Math.PI * 2;
    let grid = "";
    [0.25, 0.5, 0.75, 1].forEach(f => { grid += `<polygon points="${keys.map((_, i) => polar(c, c, r * f, ang(i)).join(",")).join(" ")}" fill="none" stroke="${css("--line")}"/>`; });
    keys.forEach((_, i) => { const [x, y] = polar(c, c, r, ang(i)); grid += `<line x1="${c}" y1="${c}" x2="${x}" y2="${y}" stroke="${css("--line")}"/>`; });
    const pts = keys.map((k, i) => polar(c, c, r * (cats[k] / 100), ang(i)).join(",")).join(" ");
    const lab = keys.map((k, i) => { const [x, y] = polar(c, c, r + 22, ang(i));
      return `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="middle" font-size="11" font-weight="700" fill="${css("--c-" + k)}">${labels[k]}</text>
              <text x="${x}" y="${y + 13}" text-anchor="middle" dominant-baseline="middle" font-size="11" fill="${css("--muted")}">${cats[k]}</text>`; }).join("");
    const dots = keys.map((k, i) => { const [x, y] = polar(c, c, r * (cats[k] / 100), ang(i)); return `<circle cx="${x}" cy="${y}" r="4" fill="${css("--c-" + k)}"/>`; }).join("");
    return `<svg viewBox="-40 0 ${size + 80} ${size}" width="100%" style="max-width:${size + 80}px" role="img" aria-label="Category scores: ${keys.map(k => labels[k] + " " + cats[k]).join(", ")}">
      ${grid}<polygon points="${pts}" fill="${css("--accent")}" fill-opacity=".18" stroke="${css("--accent")}" stroke-width="2"/>${dots}${lab}</svg>`;
  }

  function line(points, {h = 150, label = "Overall score"} = {}) {
    if (points.length < 2) return `<p class="empty">Run another scan of this site to see the trend.</p>`;
    const w = 520, pad = 28, xs = i => pad + (i / (points.length - 1)) * (w - pad * 2), ys = v => h - 22 - (v / 100) * (h - 40);
    const d = points.map((p, i) => `${i ? "L" : "M"}${xs(i)} ${ys(p.v)}`).join(" ");
    const grid = [50, 75, 100].map(v => `<line x1="${pad}" x2="${w - pad}" y1="${ys(v)}" y2="${ys(v)}" stroke="${css("--line")}"/><text x="4" y="${ys(v) + 4}" font-size="10" fill="${css("--muted")}">${v}</text>`).join("");
    const dots = points.map((p, i) => `<circle cx="${xs(i)}" cy="${ys(p.v)}" r="4" fill="${css("--accent")}"><title>${p.label}: ${p.v}</title></circle>
      <text x="${xs(i)}" y="${h - 4}" text-anchor="middle" font-size="10" fill="${css("--muted")}">${p.short}</text>`).join("");
    return `<svg viewBox="0 0 ${w} ${h}" width="100%" role="img" aria-label="${label} over ${points.length} scans">${grid}
      <path d="${d}" fill="none" stroke="${css("--accent")}" stroke-width="2.5" stroke-linejoin="round"/>${dots}</svg>`;
  }

  return {donut, gauge, radar, line, css};
})();
