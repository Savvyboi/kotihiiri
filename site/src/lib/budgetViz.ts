// Layouts for the budget page's pictures, computed at build time so the page ships plain SVG:
// a two-sided flow (income on the left, running costs and what is left on the right) and a
// squarified treemap of net costs by service, coloured by the change from the year before.

export interface FlowNode { label: string; v: number; y: number; h: number; tone?: 'rest' | 'gap' }
export interface FlowLink { path: string; from: number; to: number; v: number }
export interface Flow { left: FlowNode[]; right: FlowNode[]; links: FlowLink[]; height: number }

/**
 * Left and right columns of boxes whose heights are proportional to euros, and a band from every
 * left box to every right box in proportion to both shares (money is fungible: each income source
 * pays for each cost in the same mix). The side with less money gets a balancing box.
 */
export function flow(left: { label: string; v: number }[], right: { label: string; v: number }[],
  rest: { surplus: string; gap: string }, o = { width: 640, height: 360, gap: 6, node: 14 }): Flow {
  const L = left.filter((x) => x.v > 0).map((x) => ({ ...x }));
  const R = right.filter((x) => x.v > 0).map((x) => ({ ...x }));
  const sl = L.reduce((s, x) => s + x.v, 0), sr = R.reduce((s, x) => s + x.v, 0);
  const diff = sl - sr;
  const tones = new Map<object, 'rest' | 'gap'>();
  if (diff > sl * 0.002) { const n = { label: rest.surplus, v: diff }; tones.set(n, 'rest'); R.push(n); }
  if (-diff > sr * 0.002) { const n = { label: rest.gap, v: -diff }; tones.set(n, 'gap'); L.push(n); }
  const total = Math.max(sl, sr);
  const place = (list: typeof L): FlowNode[] => {
    const usable = o.height - o.gap * (list.length - 1);
    let y = 0;
    return list.map((x) => { const h = Math.max(1.5, (x.v / total) * usable); const n = { ...x, y, h, tone: tones.get(x) }; y += h + o.gap; return n; });
  };
  const left2 = place(L), right2 = place(R);
  const height = Math.max(...[...left2, ...right2].map((n) => n.y + n.h));
  const x0 = o.node, x1 = o.width - o.node, mid = (x0 + x1) / 2;
  const outY = left2.map((n) => n.y), inY = right2.map((n) => n.y);
  const links: FlowLink[] = [];
  left2.forEach((a, i) => right2.forEach((b, j) => {
    const v = (a.v * b.v) / total;
    const ha = (v / a.v) * a.h, hb = (v / b.v) * b.h;
    const ya = outY[i], yb = inY[j];
    outY[i] += ha; inY[j] += hb;
    if (ha < 0.15 && hb < 0.15) return;
    links.push({ from: i, to: j, v, path: `M${x0},${ya}C${mid},${ya} ${mid},${yb} ${x1},${yb}L${x1},${yb + hb}C${mid},${yb + hb} ${mid},${ya + ha} ${x0},${ya + ha}Z` });
  }));
  return { left: left2, right: right2, links, height };
}

export interface Tile<T> { item: T; x: number; y: number; w: number; h: number }

/** Squarified treemap (Bruls, Huizing & van Wijk 2000) of positive values into a w × h box. */
export function treemap<T>(items: T[], val: (t: T) => number, w: number, h: number): Tile<T>[] {
  const list = items.map((item) => ({ item, v: val(item) })).filter((x) => x.v > 0).sort((a, b) => b.v - a.v);
  const sum = list.reduce((s, x) => s + x.v, 0);
  if (!sum) return [];
  const scale = (w * h) / sum;
  const out: Tile<T>[] = [];
  let x = 0, y = 0, W = w, H = h, row: typeof list = [];
  const worst = (r: typeof list, side: number) => {
    const s = r.reduce((a, b) => a + b.v * scale, 0);
    const mx = Math.max(...r.map((q) => q.v * scale)), mn = Math.min(...r.map((q) => q.v * scale));
    return Math.max((side * side * mx) / (s * s), (s * s) / (side * side * mn));
  };
  const lay = (r: typeof list) => {
    const s = r.reduce((a, b) => a + b.v * scale, 0);
    if (W >= H) { const cw = s / H; let yy = y; for (const q of r) { const ch = (q.v * scale) / cw; out.push({ item: q.item, x, y: yy, w: cw, h: ch }); yy += ch; } x += cw; W -= cw; }
    else { const ch = s / W; let xx = x; for (const q of r) { const cw = (q.v * scale) / ch; out.push({ item: q.item, x: xx, y, w: cw, h: ch }); xx += cw; } y += ch; H -= ch; }
  };
  for (const q of list) {
    const side = Math.min(W, H);
    if (!row.length || worst([...row, q], side) <= worst(row, side)) row.push(q);
    else { lay(row); row = [q]; }
  }
  if (row.length) lay(row);
  return out;
}
