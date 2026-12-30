// Site chrome, one cached file for every page (Base.astro, SiteNav.astro): the sidebar menu as a
// drawer on narrow windows, which menu groups the reader shut, the theme buttons, the Ctrl/⌘ K
// search window and the "Oma kunta" picker. Every page works without it: the menu is then an
// ordinary list, the search button goes to /haku/ and the picker stays hidden.
(() => {
  const root = document.documentElement;
  const store = {
    get: (k) => { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) {} },
  };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const lang = new URLSearchParams(location.search).get('lang') || root.lang || 'fi';

  // ---- Sidebar drawer -------------------------------------------------------------------------
  const side = document.querySelector('[data-sidebar]');
  const toggle = document.querySelector('[data-menu-toggle]');
  const backdrop = document.querySelector('.sb-backdrop');
  const wide = matchMedia('(min-width: 75em)');
  if (side && toggle) {
    toggle.hidden = false;
    const set = (open) => {
      root.classList.toggle('nav-open', open);
      toggle.setAttribute('aria-expanded', String(open));
      if (backdrop) backdrop.hidden = !open;
      if (open) (side.querySelector('[aria-current]') || side.querySelector('a, button'))?.focus({ preventScroll: true });
    };
    toggle.addEventListener('click', () => set(!root.classList.contains('nav-open')));
    document.querySelectorAll('[data-menu-close]').forEach((b) => b.addEventListener('click', () => { set(false); toggle.focus(); }));
    addEventListener('keydown', (e) => { if (e.key === 'Escape' && root.classList.contains('nav-open')) { set(false); toggle.focus(); } });
    wide.addEventListener('change', () => set(false));
    // Keep the current page's row in view in a long, scrolled sidebar.
    const cur = side.querySelector('[aria-current="page"]');
    if (cur && wide.matches) {
      const r = cur.getBoundingClientRect(), box = side.getBoundingClientRect();
      if (r.bottom > box.bottom) side.scrollTop += r.bottom - box.bottom + 24;
    }

    // Groups the reader shut stay shut on the next page, except the one holding this page.
    let shut = [];
    try { shut = JSON.parse(store.get('kotihiiri-nav-shut') || '[]'); } catch (e) {}
    side.querySelectorAll('details[data-group]').forEach((d) => {
      if (shut.includes(d.dataset.group) && !d.querySelector('[aria-current]')) d.open = false;
      d.addEventListener('toggle', () => {
        const now = new Set(shut);
        d.open ? now.delete(d.dataset.group) : now.add(d.dataset.group);
        shut = [...now];
        store.set('kotihiiri-nav-shut', JSON.stringify(shut));
      });
    });
  }

  // ---- Theme buttons --------------------------------------------------------------------------
  // Light, dark or soft (low contrast), all in the municipality's own koti colours (src/lib/koti.ts).
  // The pick is remembered in this browser only (localStorage, no cookie); until then the system
  // decides, and its "more contrast" setting gives the high-contrast colours (no button: Base.astro).
  const group = document.querySelector('[data-theme-switch]');
  if (group) {
    const dark = matchMedia('(prefers-color-scheme: dark)');
    const more = matchMedia('(prefers-contrast: more)');
    const less = matchMedia('(prefers-contrast: less)');
    const now = () => root.dataset.theme || (dark.matches ? 'dark' : 'light');
    const system = () => { if (more.matches) root.dataset.theme = 'contrast'; else if (less.matches) root.dataset.theme = 'soft'; else delete root.dataset.theme; };
    const btns = [...group.querySelectorAll('[data-theme-set]')];
    const sync = () => btns.forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.themeSet === now())));
    group.hidden = false;
    sync();
    dark.addEventListener('change', sync);
    const picked = () => ['light', 'dark', 'soft'].includes(store.get('kotihiiri-theme'));
    [more, less].forEach((q) => q.addEventListener('change', () => { if (!picked()) system(); sync(); }));
    btns.forEach((b) => b.addEventListener('click', () => {
      root.dataset.theme = b.dataset.themeSet;
      store.set('kotihiiri-theme', b.dataset.themeSet);
      sync();
    }));
  }

  // ---- Search window (Ctrl K / ⌘ K) ------------------------------------------------------------
  // Pagefind's script and styles load only when the window first opens. On /haku/ itself the
  // shortcut goes to that page's own box.
  const dlg = document.querySelector('[data-omni]');
  const kbd = document.querySelector('[data-kbd]');
  if (kbd && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)) kbd.textContent = '⌘ K';
  let loaded = false;
  const openSearch = async () => {
    if (!dlg || typeof dlg.showModal !== 'function') { location.href = document.querySelector('[data-omni-open]').href; return; }
    dlg.showModal();
    const body = dlg.querySelector('[data-omni-body]');
    if (!loaded) {
      loaded = true;
      const bundle = dlg.dataset.bundle;
      try {
        const css = document.createElement('link');
        css.rel = 'stylesheet'; css.href = `${bundle}pagefind-ui.css`;
        document.head.appendChild(css);
        await import(`${bundle}pagefind-ui.js`);
        const withLang = (u) => (lang === 'fi' ? u : u.replace(/^([^?#]*)(\?[^#]*)?/, (_, p, q) => `${p}${q ? `${q}&` : '?'}lang=${lang}`));
        new window.PagefindUI({
          // No result has an image: showImages only left an empty column that pushed every result right.
          element: body, showSubResults: true, showImages: false, bundlePath: bundle, autofocus: true,
          translations: { placeholder: dlg.dataset.placeholder, zero_results: dlg.dataset.zero },
          processResult: (r) => { r.url = withLang(r.url); for (const s of r.sub_results ?? []) s.url = withLang(s.url); return r; },
        });
        // Pagefind names the filters by their keys in the index (city, body, year): give them the
        // page's language, as /haku/ does.
        let names = {};
        try { names = JSON.parse(dlg.dataset.filters || '{}'); } catch (e) {}
        const relabel = () => {
          for (const el of body.querySelectorAll('.pagefind-ui__filter-name, .pagefind-ui__filter-group-label')) {
            const key = el.dataset.key ?? el.textContent.trim().toLowerCase();
            if (names[key] && el.textContent !== names[key]) { el.dataset.key = key; el.textContent = names[key]; }
          }
        };
        relabel();
        new MutationObserver(relabel).observe(body, { childList: true, subtree: true });
      } catch (e) {
        body.innerHTML = `<p class="empty">${esc(dlg.dataset.missing)}</p>`;
      }
    }
    const box = body.querySelector('.pagefind-ui__search-input');
    if (box) { box.setAttribute('aria-label', dlg.dataset.placeholder); box.focus(); box.select(); }
    else requestAnimationFrame(() => { const b = body.querySelector('.pagefind-ui__search-input'); b?.setAttribute('aria-label', dlg.dataset.placeholder); b?.focus(); });
  };
  document.querySelector('[data-omni-open]')?.addEventListener('click', (e) => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return;
    if (document.querySelector('#search .pagefind-ui__search-input')) return; // already on /haku/
    e.preventDefault();
    openSearch();
  });
  dlg?.querySelector('[data-omni-close]')?.addEventListener('click', () => dlg.close());
  dlg?.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
  addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() !== 'k' || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
    e.preventDefault();
    const own = document.querySelector('#search .pagefind-ui__search-input');
    if (own) { own.focus(); return; }
    if (dlg?.open) dlg.close(); else openSearch();
  });


  // ---- "?" explainers next to council terms (GlossaryTerm.astro) ---------------------------------
  // Hover or focus shows the definition; a click or tap keeps it open until Escape, a click
  // elsewhere or another term. Definitions load from /sanasto.json on first use.
  (() => {
    const qs = [...document.querySelectorAll('a.gt-q[data-gt]')];
    if (!qs.length) return;
    const more = document.querySelector('[data-gt-more]')?.textContent || '→';
    let defs = null, loading = null, pinned = null, timer = 0;
    const pop = document.createElement('div');
    pop.className = 'gt-pop'; pop.id = 'gt-pop'; pop.setAttribute('role', 'tooltip'); pop.hidden = true;
    document.body.appendChild(pop);
    const load = () => loading || (loading = fetch(qs[0].href.replace(/\/(sv\/|en\/)?sanasto\/.*$/, '/sanasto.json'))
      .then((r) => r.json()).then((d) => (defs = d)).catch(() => (defs = {})));
    const place = (a) => {
      const r = a.getBoundingClientRect();
      const w = Math.min(320, innerWidth - 24);
      pop.style.width = `${w}px`;
      pop.style.left = `${Math.max(12, Math.min(r.left + scrollX - 16, scrollX + innerWidth - w - 12))}px`;
      pop.style.top = `${r.bottom + scrollY + 8}px`;
    };
    const show = async (a) => {
      await load();
      const d = defs[a.dataset.gt];
      if (!d) return;
      const l = d.text[lang] ? lang : 'fi';
      pop.innerHTML = `<b>${esc(d.term[l])}</b><span>${esc(d.text[l])}</span><a href="${esc(a.href)}">${esc(more)}</a>`;
      qs.forEach((x) => x.setAttribute('aria-expanded', String(x === a)));
      a.setAttribute('aria-describedby', 'gt-pop');
      pop.hidden = false;
      place(a);
    };
    const hide = () => { pop.hidden = true; pinned = null; qs.forEach((x) => { x.setAttribute('aria-expanded', 'false'); x.removeAttribute('aria-describedby'); }); };
    for (const a of qs) {
      a.setAttribute('role', 'button');
      a.setAttribute('aria-expanded', 'false');
      a.addEventListener('click', (e) => {
        if (e.ctrlKey || e.metaKey || e.shiftKey) return;
        e.preventDefault();
        if (pinned === a) hide(); else { pinned = a; show(a); }
      });
      a.addEventListener('mouseenter', () => { clearTimeout(timer); if (!pinned) timer = setTimeout(() => show(a), 120); });
      a.addEventListener('mouseleave', () => { clearTimeout(timer); if (!pinned) timer = setTimeout(() => { if (!pop.matches(':hover')) hide(); }, 200); });
      a.addEventListener('focus', () => { if (!pinned) show(a); });
      a.addEventListener('blur', (e) => { if (!pinned && !pop.contains(e.relatedTarget)) hide(); });
    }
    pop.addEventListener('mouseleave', () => { if (!pinned) hide(); });
    document.addEventListener('click', (e) => { if (pinned && !pop.contains(e.target) && !e.target.closest('a.gt-q')) hide(); });
    addEventListener('keydown', (e) => { if (e.key === 'Escape' && !pop.hidden) { const a = pinned; hide(); a?.focus(); } });
  })();

  // ---- Search: no near-miss results ----------------------------------------------------------
  // With no word starting with the query, Pagefind falls back to the longest prefix it knows, so
  // "qqqzzz" found every "Q." and "xkcd" every "XX". When no highlighted word in the results
  // shares the query word's first three letters, show the no-results message instead.
  const zeroText = dlg?.dataset.zero || 'Ei tuloksia haulle [SEARCH_TERM]';
  const guard = (root) => {
    const check = () => {
      const term = (root.querySelector('.pagefind-ui__search-input')?.value || '').trim().toLocaleLowerCase('fi');
      const results = root.querySelector('.pagefind-ui__results');
      const marks = [...root.querySelectorAll('.pagefind-ui__result mark')].map((m) => m.textContent.toLocaleLowerCase('fi').replace(/[^\p{L}\p{N}]/gu, ''));
      const words = term.split(/\s+/).map((w) => w.replace(/[^\p{L}\p{N}]/gu, '')).filter((w) => w.length >= 4);
      const miss = words.length > 0 && marks.length > 0 && !marks.some((m) => words.some((w) => m.length >= 3 && m.startsWith(w.slice(0, 3))));
      // Change the page only when something differs: each change wakes this observer again.
      if (root.classList.contains('search-miss') !== miss) root.classList.toggle('search-miss', miss);
      let note = root.querySelector('.search-miss-note');
      if (miss) {
        const want = zeroText.replace('[SEARCH_TERM]', term);
        if (!note && results) { note = document.createElement('p'); note.className = 'pagefind-ui__message search-miss-note'; note.setAttribute('role', 'status'); results.before(note); }
        if (note && note.textContent !== want) note.textContent = want;
      } else if (note) note.remove();
    };
    new MutationObserver(check).observe(root, { childList: true, subtree: true, characterData: true });
  };
  const searchRoot = document.getElementById('search');
  if (searchRoot) guard(searchRoot);
  if (dlg) guard(dlg.querySelector('[data-omni-body]'));

  // ---- Oma kunta ------------------------------------------------------------------------------
  // The pinned municipality (localStorage kotihiiri_pinned_municipality, an id such as "turku")
  // shows in the header and at the top of the menu, and the national list pages open filtered to
  // it (the address is rewritten before they read it, in Base.astro's head; the note below lets
  // the reader show every municipality again for the rest of the visit).
  const KEY = 'kotihiiri_pinned_municipality';
  const pinBox = document.querySelector('[data-pin]');
  const pop = document.querySelector('[data-pin-pop]');
  if (!pinBox || !pop) return;
  const btn = pinBox.querySelector('[data-pin-btn]');
  const list = pop.querySelector('[data-pin-list]');
  const q = pop.querySelector('[data-pin-q]');
  const home = pop.dataset.home;
  const armsDir = pop.dataset.arms;
  const noneLabel = pinBox.querySelector('[data-pin-name]').textContent;
  let munis = null;
  const name = (m) => (lang === 'sv' ? m.sv : m.fi) || m.fi;
  const loadList = async () => {
    if (munis) return munis;
    try { munis = await (await fetch(pop.dataset.list)).json(); } catch (e) { munis = []; }
    return munis;
  };
  const cachedName = () => store.get(`${KEY}:name`);
  const show = () => {
    const id = store.get(KEY);
    const label = id ? cachedName() || id : noneLabel;
    pinBox.querySelector('[data-pin-name]').textContent = label;
    const arms = pinBox.querySelector('[data-pin-arms]');
    arms.querySelector('img')?.remove();
    arms.classList.toggle('has-arms', !!(id && store.get(`${KEY}:arms`)));
    if (id && store.get(`${KEY}:arms`)) {
      const img = new Image(20, 20);
      img.alt = ''; img.src = `${armsDir}${id}-arms.svg`;
      arms.prepend(img);
    }
    const row = document.querySelector('[data-pin-row]');
    if (row) {
      row.hidden = !id;
      if (id) {
        row.querySelector('[data-pin-link]').href = `${home}${id}/`;
        row.querySelector('[data-pin-name]').textContent = label;
      }
    }
  };
  const render = () => {
    const words = q.value.trim().toLowerCase();
    const cur = store.get(KEY);
    const hit = (munis || []).filter((m) => !words || m.fi.toLowerCase().includes(words) || (m.sv || '').toLowerCase().includes(words));
    list.innerHTML = hit.map((m) => `<li><button type="button" data-id="${esc(m.i)}" aria-pressed="${m.i === cur}">`
      + (m.a ? `<img src="${esc(armsDir + m.i)}-arms.svg" alt="" width="20" height="20" loading="lazy">` : '<i></i>')
      + `${esc(name(m))}</button></li>`).join('');
  };
  const setOpen = async (open) => {
    // On phones the box is fixed to the window (global.css): put it just under the header.
    if (open) pop.style.setProperty('--pin-top', `${Math.max(8, Math.round(document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 64) + 6)}px`);
    pop.hidden = !open;
    btn.setAttribute('aria-expanded', String(open));
    if (open) { await loadList(); render(); q.focus(); }
  };
  const choose = (m) => {
    if (m) { store.set(KEY, m.i); store.set(`${KEY}:name`, name(m)); store.set(`${KEY}:arms`, m.a ? '1' : null); }
    else { store.set(KEY, null); store.set(`${KEY}:name`, null); store.set(`${KEY}:arms`, null); }
    try { sessionStorage.removeItem('kotihiiri-pin-off'); } catch (e) {}
    show();
    setOpen(false);
    note.apply(m ? m.i : '');
    jump.draw();
    btn.focus();
  };
  pinBox.hidden = false;
  show();
  btn.addEventListener('click', () => setOpen(pop.hidden));
  q.addEventListener('input', render);
  q.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') { e.preventDefault(); list.querySelector('button')?.click(); }
    if (e.key === 'ArrowDown') { e.preventDefault(); list.querySelector('button')?.focus(); }
  });
  list.addEventListener('keydown', (e) => {
    const all = [...list.querySelectorAll('button')];
    const i = all.indexOf(document.activeElement);
    if (e.key === 'ArrowDown' && i < all.length - 1) { e.preventDefault(); all[i + 1].focus(); }
    if (e.key === 'ArrowUp') { e.preventDefault(); (i > 0 ? all[i - 1] : q).focus(); }
  });
  list.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-id]');
    if (b) choose(munis.find((m) => m.i === b.dataset.id));
  });
  pop.querySelector('[data-pin-clear]').addEventListener('click', () => choose(null));
  document.addEventListener('click', (e) => { if (!pop.hidden && !pinBox.contains(e.target)) setOpen(false); });
  pinBox.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !pop.hidden) { e.stopPropagation(); setOpen(false); btn.focus(); } });

  // The note above a national list's filters: "Showing only X · Show all" or "Show only X".
  const note = (() => {
    const el = document.querySelector('[data-pin-note]');
    // List pages (form[data-filters]) and the notice board's card filter (form[data-row-filter]).
    const form = document.querySelector('form[data-filters], form[data-row-filter]');
    const sel = form?.querySelector('select[name="kunta"]');
    if (!el || !sel) return { apply: () => {} };
    let path = location.pathname.replace(/^.*?(\/(?:kokoukset|aanestykset|aloitteet|valtuutetut|ilmoitustaulu)\/)$/, '$1');
    const fire = () => sel.dispatchEvent(new Event('input', { bubbles: true }));
    const has = (id) => [...sel.options].some((o) => o.value === id);
    const draw = () => {
      const id = store.get(KEY);
      if (!id || !has(id) || form.hidden) { el.hidden = true; return; }
      const nm = esc(cachedName() || id);
      const n = sel.options.length - 1;
      el.innerHTML = sel.value === id
        ? `${esc(el.dataset.only).replace('{name}', `<b>${nm}</b>`)} <button type="button" class="linkish" data-pin-all>${esc(el.dataset.all).replace('{n}', n)}</button>`
        : `<button type="button" class="linkish" data-pin-mine>${esc(el.dataset.mine).replace('{name}', nm)}</button>`;
      el.hidden = false;
    };
    el.addEventListener('click', (e) => {
      const id = store.get(KEY);
      if (e.target.closest('[data-pin-all]')) {
        try { sessionStorage.setItem('kotihiiri-pin-off', path); } catch (x) {}
        sel.value = ''; fire();
      } else if (e.target.closest('[data-pin-mine]') && id) {
        try { sessionStorage.removeItem('kotihiiri-pin-off'); } catch (x) {}
        sel.value = id; fire();
      }
      draw();
    });
    sel.addEventListener('change', () => {
      // The reader picked another municipality by hand: do not pin this list again on this visit.
      if (sel.value !== store.get(KEY)) { try { sessionStorage.setItem('kotihiiri-pin-off', path); } catch (x) {} }
      draw();
    });
    form.addEventListener('input', () => requestAnimationFrame(draw));
    // The page shows its filters (and reads ?kunta=) once its data has loaded.
    new MutationObserver(draw).observe(form, { attributes: true, attributeFilter: ['hidden'] });
    draw();
    return { apply: (id) => { if (has(id) || id === '') { sel.value = id; fire(); } draw(); } };
  })();

  // Pages that are no filterable list (home, budgets, map, search; components/PinJump.astro): name
  // the pinned municipality, link to its own pages, mark it in the page and, on /haku/, offer to
  // narrow the search to it (haku.astro listens for kotihiiri:pin-search).
  const jump = (() => {
    const el = document.querySelector('[data-pin-jump]');
    if (!el) return { draw: () => {} };
    let links = [];
    try { links = JSON.parse(el.dataset.links || '[]'); } catch (e) {}
    const draw = async () => {
      document.querySelectorAll('.is-pinned').forEach((x) => x.classList.remove('is-pinned'));
      const id = store.get(KEY);
      if (!id || !/^[a-z0-9-]+$/.test(id)) { el.hidden = true; return; }
      const nm = cachedName() || id;
      const marked = el.dataset.mark ? [...document.querySelectorAll(el.dataset.mark.replaceAll('{id}', id))] : [];
      marked.forEach((x) => x.classList.add('is-pinned'));
      const parts = links.map((l) => `<a href="${esc(l.h.replace('{id}', id))}">${esc(l.l)}</a>`);
      if (marked.length && el.dataset.markLabel) parts.push(`<button type="button" class="linkish" data-pin-goto>${esc(el.dataset.markLabel)}</button>`);
      if (el.dataset.search) parts.push(`<button type="button" class="linkish" data-pin-search>${esc(el.dataset.search.replace('{name}', nm))}</button>`);
      el.innerHTML = `${esc(el.dataset.tpl).replace('{name}', `<b>${esc(nm)}</b>`)} ${parts.join(' · ')}`;
      el.hidden = false;
    };
    el.addEventListener('click', async (e) => {
      const id = store.get(KEY);
      if (e.target.closest('[data-pin-goto]')) {
        const t = document.querySelector('.is-pinned');
        t?.scrollIntoView({ block: 'center' });
        (t?.querySelector('a') || (t?.matches('a') ? t : null))?.focus({ preventScroll: true });
      }
      if (e.target.closest('[data-pin-search]') && id) {
        // Search filters use the Finnish name ("Kunta: Espoo").
        const m = (await loadList()).find((x) => x.i === id);
        document.dispatchEvent(new CustomEvent('kotihiiri:pin-search', { detail: { name: m ? m.fi : cachedName() } }));
      }
    });
    draw();
    return { draw };
  })();
})();
