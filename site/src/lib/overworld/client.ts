// Browser side of the overworld map (OverworldMap.astro). Fetches the map SVG when its section comes
// near the viewport, inlines it and makes it a map: drag to pan, Ctrl/⌘ + wheel or pinch or the
// buttons to zoom, arrow keys when the map has focus. Landmark sprites keep a readable size as you
// zoom (they grow at about a third of the map's rate) and smaller landmarks appear by tier.
// Clicking a landmark plays its "poke" and opens a popover with its entry from the list below the
// map. Animations pause off screen, in a hidden tab, with the pause button and under
// prefers-reduced-motion.

type Box = { x: number; y: number; w: number; h: number };
const parseBox = (s: string | null): Box => { const [x, y, w, h] = (s ?? '0 0 1 1').split(' ').map(Number); return { x, y, w, h }; };

export function initOverworld(section: HTMLElement): void {
  const stage = section.querySelector<HTMLElement>('[data-ow-stage]')!;
  const src = section.dataset.src!;
  const io = new IntersectionObserver((entries) => {
    if (entries.some((e) => e.isIntersecting)) { io.disconnect(); load(); }
  }, { rootMargin: '400px 0px' });
  io.observe(section);

  async function load() {
    let text: string;
    try {
      const res = await fetch(src);
      if (!res.ok) return;
      text = await res.text();
    } catch { return; }
    const doc = new DOMParser().parseFromString(text, 'image/svg+xml');
    const svg = doc.documentElement as unknown as SVGSVGElement;
    if (svg.nodeName !== 'svg') return;
    const img = stage.querySelector('img');
    stage.insertBefore(document.importNode(svg, true), img);
    img?.remove();
    setup(stage.querySelector('svg') as SVGSVGElement);
  }

  function setup(svg: SVGSVGElement) {
    const frame = parseBox(svg.dataset.frame ?? null);
    const core = parseBox(svg.dataset.core ?? null);
    const pois = [...svg.querySelectorAll<SVGGElement>('.ow-poi')];
    const boats = [...svg.querySelectorAll<SVGGElement>('.ow-ambient')];
    const k = Number(svg.dataset.k);
    const pop = section.querySelector<HTMLElement>('[data-ow-pop]')!;
    const popBody = pop.querySelector<HTMLElement>('[data-ow-pop-body]')!;
    const hint = section.querySelector<HTMLElement>('[data-ow-hint]')!;
    const bar = section.querySelector<HTMLElement>('[data-ow-bar]')!;
    const zoomBox = section.querySelector<HTMLElement>('[data-ow-zoom]')!;
    const reduce = matchMedia('(prefers-reduced-motion: reduce)');
    bar.hidden = false; zoomBox.hidden = false;
    stage.classList.add('ow-live');
    stage.tabIndex = 0;
    svg.removeAttribute('role');
    svg.setAttribute('aria-hidden', 'true'); // the list below the map is the accessible version
    section.querySelectorAll<HTMLButtonElement>('[data-ow-show]').forEach((b) => { b.hidden = false; });

    const routes = new Map<SVGGElement, { pts: number[][]; len: number; t: number }>();

    // ---- view box, zoom and level of detail -------------------------------------------------
    let vb: Box = { ...core };
    const size = () => { const r = stage.getBoundingClientRect(); return { W: r.width || 1, H: r.height || 1 }; };
    function fit(b: Box, cx?: number, cy?: number): Box {
      const { W, H } = size();
      const aspect = W / H;
      let w = Math.max(b.w, b.h * aspect);
      w = Math.min(Math.max(w, core.w / 7), frame.w * 1.05);
      const h = w / aspect;
      const x = (cx ?? b.x + b.w / 2) - w / 2, y = (cy ?? b.y + b.h / 2) - h / 2;
      return clamp({ x, y, w, h });
    }
    function clamp(b: Box): Box {
      const mx = b.w * 0.25, my = b.h * 0.25;
      const x = Math.min(Math.max(b.x, frame.x - mx), frame.x + frame.w - b.w + mx);
      const y = Math.min(Math.max(b.y, frame.y - my), frame.y + frame.h - b.h + my);
      return { x: b.w > frame.w ? frame.x + (frame.w - b.w) / 2 : x, y: b.h > frame.h ? frame.y + (frame.h - b.h) / 2 : y, w: b.w, h: b.h };
    }
    function apply() {
      const { W } = size();
      svg.setAttribute('viewBox', `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
      const z = core.w / vb.w;
      const lod = z < 0.7 ? 0 : z < 1.7 ? 1 : z < 3 ? 2 : 3;
      svg.dataset.lod = String(lod);
      // On a narrow screen the core is cropped, so sprites start relatively bigger.
      const grow = Math.pow(z, -0.6) * Math.min(1.6, Math.max(1, 900 / W));
      for (const p of pois) {
        p.setAttribute('transform', `translate(${p.dataset.x} ${p.dataset.y}) scale(${Number(p.dataset.s) * grow})`);
      }
      for (const b of boats) b.dataset.scale = String(k * grow);
      svg.style.setProperty('--ow-fs', String(Math.round((12.5 * vb.w / W) * 10) / 10));
      for (const b of boats) placeBoat(b);
    }
    let anim = 0;
    function goTo(target: Box, ms = 380) {
      cancelAnimationFrame(anim);
      if (reduce.matches) { vb = target; apply(); return; }
      const from = { ...vb };
      const t0 = performance.now();
      const step = (now: number) => {
        const t = Math.min(1, (now - t0) / ms);
        const e = 1 - Math.pow(1 - t, 3);
        vb = { x: from.x + (target.x - from.x) * e, y: from.y + (target.y - from.y) * e, w: from.w + (target.w - from.w) * e, h: from.h + (target.h - from.h) * e };
        apply();
        if (t < 1) anim = requestAnimationFrame(step);
      };
      anim = requestAnimationFrame(step);
    }
    function zoomAt(f: number, sx?: number, sy?: number) {
      const { W, H } = size();
      const px = sx ?? W / 2, py = sy ?? H / 2;
      const mx = vb.x + (px / W) * vb.w, my = vb.y + (py / H) * vb.h;
      const w = Math.min(Math.max(vb.w / f, core.w / 7), frame.w * 1.05);
      const h = w * (H / W);
      vb = clamp({ x: mx - (px / W) * w, y: my - (py / H) * h, w, h });
      apply();
    }
    function initial(): Box {
      const { W } = size();
      if (W < 700) {
        const hall = pois.find((p) => p.dataset.group === 'civic' && p.dataset.tier === '1');
        const w = core.w * 0.5;
        return fit({ x: 0, y: 0, w, h: w * 0.8 }, hall ? Number(hall.dataset.x) : core.x + core.w / 2, hall ? Number(hall.dataset.y) - core.h * 0.06 : core.y + core.h / 2);
      }
      return fit(core);
    }
    vb = initial();
    apply();
    new ResizeObserver(() => { vb = fit(vb); apply(); }).observe(stage);

    // ---- pointer: drag, pinch, click ------------------------------------------------------------
    const pts = new Map<number, { x: number; y: number }>();
    let moved = 0, pinch0 = 0, downTarget: Element | null = null;
    stage.addEventListener('pointerdown', (e) => {
      if ((e.target as Element).closest('button, a, .ow-pop')) return;
      stage.setPointerCapture(e.pointerId);
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      moved = 0; downTarget = e.target as Element;
      if (pts.size === 2) { const [a, b] = [...pts.values()]; pinch0 = Math.hypot(a.x - b.x, a.y - b.y); }
      stage.classList.add('dragging');
    });
    stage.addEventListener('pointermove', (e) => {
      const p = pts.get(e.pointerId);
      if (!p) return;
      const { W, H } = size();
      if (pts.size === 2) {
        pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
        const [a, b] = [...pts.values()];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        const r = stage.getBoundingClientRect();
        if (pinch0) zoomAt(d / pinch0, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top);
        pinch0 = d; moved += 10;
        return;
      }
      const dx = e.clientX - p.x, dy = e.clientY - p.y;
      moved += Math.abs(dx) + Math.abs(dy);
      pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      vb = clamp({ ...vb, x: vb.x - (dx / W) * vb.w, y: vb.y - (dy / H) * vb.h });
      apply();
    });
    const up = (e: PointerEvent) => {
      if (!pts.has(e.pointerId)) return;
      pts.delete(e.pointerId);
      if (pts.size < 2) pinch0 = 0;
      stage.classList.remove('dragging');
      if (moved < 6 && downTarget) {
        const poi = downTarget.closest<SVGGElement>('.ow-poi');
        if (poi) open(poi); else closePop();
      }
      downTarget = null;
    };
    stage.addEventListener('pointerup', up);
    stage.addEventListener('pointercancel', up);
    stage.addEventListener('dblclick', (e) => { const r = stage.getBoundingClientRect(); zoomAt(1.8, e.clientX - r.left, e.clientY - r.top); });
    let hintTimer = 0;
    stage.addEventListener('wheel', (e) => {
      if (!(e.ctrlKey || e.metaKey)) {
        hint.hidden = false; clearTimeout(hintTimer); hintTimer = window.setTimeout(() => { hint.hidden = true; }, 1400);
        return;
      }
      e.preventDefault();
      const r = stage.getBoundingClientRect();
      zoomAt(Math.exp(-e.deltaY * 0.0022), e.clientX - r.left, e.clientY - r.top);
    }, { passive: false });
    stage.addEventListener('keydown', (e) => {
      if (e.target !== stage) return;
      const s = 0.12;
      const keys: Record<string, () => void> = {
        ArrowLeft: () => { vb = clamp({ ...vb, x: vb.x - vb.w * s }); apply(); },
        ArrowRight: () => { vb = clamp({ ...vb, x: vb.x + vb.w * s }); apply(); },
        ArrowUp: () => { vb = clamp({ ...vb, y: vb.y - vb.h * s }); apply(); },
        ArrowDown: () => { vb = clamp({ ...vb, y: vb.y + vb.h * s }); apply(); },
        '+': () => zoomAt(1.4), '=': () => zoomAt(1.4), '-': () => zoomAt(1 / 1.4),
      };
      if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
    });
    section.querySelector('[data-ow-zoomin]')!.addEventListener('click', () => zoomAt(1.5));
    section.querySelector('[data-ow-zoomout]')!.addEventListener('click', () => zoomAt(1 / 1.5));

    // ---- popover ----------------------------------------------------------------------------------
    let opener: Element | null = null;
    function open(poi: SVGGElement, from?: Element) {
      const id = poi.dataset.id!;
      poi.classList.remove('poke'); void poi.getBoundingClientRect(); poi.classList.add('poke');
      poi.style.setProperty('--glow', '1');
      setTimeout(() => { poi.classList.remove('poke'); poi.style.removeProperty('--glow'); }, 2200);
      const entry = section.querySelector<HTMLElement>(`[data-ow-entry="${CSS.escape(id)}"] .ow-entry`);
      if (!entry) return;
      popBody.innerHTML = entry.innerHTML;
      popBody.querySelector('.ow-name')?.setAttribute('id', 'ow-pop-h');
      pop.hidden = false;
      const { W, H } = size();
      const sx = ((Number(poi.dataset.x) - vb.x) / vb.w) * W, sy = ((Number(poi.dataset.y) - vb.y) / vb.h) * H;
      const pw = pop.offsetWidth, ph = pop.offsetHeight;
      const left = sx + 28 + pw < W ? sx + 28 : Math.max(8, sx - 28 - pw);
      pop.style.left = `${left}px`;
      pop.style.top = `${Math.min(Math.max(8, sy - ph / 2), Math.max(8, H - ph - 8))}px`;
      opener = from ?? stage;
      pop.querySelector<HTMLElement>('[data-ow-close]')!.focus({ preventScroll: true });
    }
    function closePop() {
      if (pop.hidden) return;
      pop.hidden = true;
      (opener as HTMLElement | null)?.focus?.({ preventScroll: true });
    }
    pop.querySelector('[data-ow-close]')!.addEventListener('click', closePop);
    section.addEventListener('keydown', (e) => { if (e.key === 'Escape') closePop(); });
    section.querySelectorAll<HTMLButtonElement>('[data-ow-show]').forEach((b) => b.addEventListener('click', () => {
      const poi = pois.find((p) => p.dataset.id === b.dataset.owShow);
      if (!poi) return;
      if (poi.classList.contains('dim')) setFilter('all');
      stage.scrollIntoView({ behavior: reduce.matches ? 'auto' : 'smooth', block: 'center' });
      const z = Math.max(core.w / vb.w, poi.dataset.tier === '1' ? 1.4 : poi.dataset.tier === '2' ? 1.9 : 3.1);
      const w = core.w / z;
      goTo(fit({ x: 0, y: 0, w, h: w * 0.6 }, Number(poi.dataset.x), Number(poi.dataset.y)));
      setTimeout(() => open(poi, b), reduce.matches ? 0 : 420);
    }));

    // ---- filters and views ----------------------------------------------------------------------
    const chips = [...section.querySelectorAll<HTMLButtonElement>('[data-ow-filter]')];
    function setFilter(g: string) {
      chips.forEach((c) => c.setAttribute('aria-pressed', String(c.dataset.owFilter === g)));
      for (const el of svg.querySelectorAll<SVGGElement>('.ow-poi, .ow-zone')) el.classList.toggle('dim', g !== 'all' && el.dataset.group !== g);
    }
    chips.forEach((c) => c.addEventListener('click', () => setFilter(c.dataset.owFilter!)));
    const views = [...section.querySelectorAll<HTMLButtonElement>('[data-ow-view]')];
    views.forEach((v) => v.addEventListener('click', () => {
      views.forEach((o) => o.setAttribute('aria-pressed', String(o === v)));
      goTo(v.dataset.owView === 'frame' ? fit(frame) : initial());
    }));
    const winter = section.querySelector<HTMLButtonElement>('[data-ow-winter]')!;
    winter.addEventListener('click', () => {
      const on = winter.getAttribute('aria-pressed') !== 'true';
      winter.setAttribute('aria-pressed', String(on));
      svg.classList.toggle('ow-winter', on);
      stage.classList.toggle('ow-winter-on', on);
    });

    // ---- light and dark: follow the site's theme ------------------------------------------------
    const dark = matchMedia('(prefers-color-scheme: dark)');
    const syncTheme = () => {
      const th = document.documentElement.dataset.theme;
      const night = th === 'dark' || ((!th || th === 'koti') && dark.matches);
      svg.classList.toggle('ow-night', night);
      svg.classList.toggle('ow-day', !night);
      stage.style.background = night ? '#2A333C' : '';
    };
    syncTheme();
    dark.addEventListener('change', syncTheme);
    new MutationObserver(syncTheme).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

    // ---- animation: pause button, off screen, hidden tab, reduced motion ------------------------
    const pauseBtn = section.querySelector<HTMLButtonElement>('[data-ow-pause]')!;
    let userPaused = reduce.matches, visible = true;
    pauseBtn.setAttribute('aria-pressed', String(userPaused));
    const running = () => !userPaused && visible && !document.hidden;
    const syncPause = () => {
      const run = running();
      svg.classList.toggle('ow-paused', !run);
      stage.classList.toggle('ow-paused-on', !run);
      if (run) loop(); else cancelAnimationFrame(boatFrame);
    };
    pauseBtn.addEventListener('click', () => { userPaused = !userPaused; pauseBtn.setAttribute('aria-pressed', String(userPaused)); syncPause(); });
    new IntersectionObserver((es) => { visible = es.some((e) => e.isIntersecting); syncPause(); }).observe(stage);
    document.addEventListener('visibilitychange', syncPause);
    reduce.addEventListener('change', () => { userPaused = reduce.matches; pauseBtn.setAttribute('aria-pressed', String(userPaused)); syncPause(); });

    // Boats on ferry routes: moved at ~8 frames a second for a hand-animated feel.
    for (const b of boats) {
      const pts = (b.dataset.path ?? '').split(' ').filter(Boolean).map((p) => p.split(',').map(Number));
      if (pts.length < 2) continue;
      let len = 0;
      for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
      routes.set(b, { pts, len, t: Math.random() });
    }
    function placeBoat(b: SVGGElement) {
      const r = routes.get(b);
      let x: number, y: number, flip = 1;
      if (r) {
        const u = r.t < 0.5 ? r.t * 2 : 2 - r.t * 2; // there and back
        flip = r.t < 0.5 ? 1 : -1;
        let d = u * r.len;
        let i = 1;
        for (; i < r.pts.length; i++) { const s = Math.hypot(r.pts[i][0] - r.pts[i - 1][0], r.pts[i][1] - r.pts[i - 1][1]); if (d <= s || i === r.pts.length - 1) { const f = s ? Math.min(1, d / s) : 0; x = r.pts[i - 1][0] + (r.pts[i][0] - r.pts[i - 1][0]) * f; y = r.pts[i - 1][1] + (r.pts[i][1] - r.pts[i - 1][1]) * f; if (r.pts[i][0] < r.pts[i - 1][0]) flip = -flip; break; } d -= s; }
      } else {
        const m = /translate\(([-\d.]+) ([-\d.]+)\)/.exec(b.getAttribute('transform') ?? '');
        x = Number(m?.[1]); y = Number(m?.[2]);
      }
      const s = Number(b.dataset.scale ?? k);
      b.setAttribute('transform', `translate(${x!} ${y!}) scale(${s * flip} ${s})`);
    }
    let boatFrame = 0, last = 0;
    function loop() {
      cancelAnimationFrame(boatFrame);
      if (!routes.size) return;
      const tick = (now: number) => {
        if (now - last > 125) {
          for (const [b, r] of routes) { r.t = (r.t + (125 / 1000) * (60 / Math.max(r.len, 300)) / 90) % 1; placeBoat(b); }
          last = now;
        }
        boatFrame = requestAnimationFrame(tick);
      };
      boatFrame = requestAnimationFrame(tick);
    }
    // Clicking a boat: a little hop (pure easter egg).
    for (const b of boats) b.addEventListener('click', () => { const g = b.querySelector<SVGGElement>('.ow-bob'); g?.classList.remove('poke'); void b.getBoundingClientRect(); g?.classList.add('poke'); });
    syncPause();
  }
}
