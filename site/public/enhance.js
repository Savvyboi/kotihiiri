// Small progressive enhancements shared by every page. Everything works without it.
(() => {
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  // A link to #something inside a closed <details> opens it (speeches, folded sections).
  const openHash = () => {
    const el = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    if (!el) return;
    for (let d = el.closest('details'); d; d = d.parentElement && d.parentElement.closest('details')) d.open = true;
    if (el.tagName === 'DETAILS') el.open = true;
    el.scrollIntoView();
  };
  addEventListener('hashchange', openHash);

  // "Open all / Close all" over the folded sections of one block.
  for (const btn of $$('[data-toggle-all]')) {
    const scope = btn.closest('section') || document;
    const folds = () => $$('details.fold', scope);
    const sync = () => btn.setAttribute('aria-pressed', String(folds().every((d) => d.open)));
    btn.hidden = false;
    sync();
    btn.addEventListener('click', () => {
      const open = btn.getAttribute('aria-pressed') !== 'true';
      folds().forEach((d) => { d.open = open; });
      sync();
    });
    scope.addEventListener('toggle', sync, true);
  }

  // Meeting agenda: search the items, or show only the ones that were voted on.
  for (const tools of $$('[data-agenda-tools]')) {
    const list = tools.parentElement.querySelector('[data-agenda]');
    if (!list) continue;
    const items = $$('.agenda-item', list);
    if (items.length < 6) continue;
    const q = tools.querySelector('[data-agenda-q]');
    const votes = tools.querySelector('[data-agenda-votes]');
    const status = tools.querySelector('[data-agenda-status]');
    const text = items.map((li) => li.textContent.toLocaleLowerCase('fi'));
    const run = () => {
      const words = q.value.toLocaleLowerCase('fi').split(/\s+/).filter(Boolean);
      let n = 0;
      items.forEach((li, i) => {
        const show = (!votes || !votes.checked || li.dataset.votes) && words.every((w) => text[i].includes(w));
        li.hidden = !show;
        if (show) n++;
      });
      const filtered = words.length || (votes && votes.checked);
      status.textContent = !filtered ? '' : n
        ? status.dataset.tpl.replace('{n}', n).replace('{total}', items.length)
        : status.dataset.none;
    };
    tools.hidden = false;
    q.addEventListener('input', run);
    if (votes) votes.addEventListener('change', run);
  }

  // Tables marked data-sortable: header buttons sort the rows (numbers and dates, then text).
  const collator = new Intl.Collator(document.documentElement.lang || 'fi', { numeric: true, sensitivity: 'base' });
  const key = (cell) => {
    if (!cell) return '';
    const raw = (cell.dataset.sort ?? cell.textContent).trim();
    const date = raw.match(/^(\d{1,2})\.(\d{1,2})\.(\d{4})/);
    if (date) return Number(date[3] + date[2].padStart(2, '0') + date[1].padStart(2, '0'));
    const num = raw.replace(/[\s %€]/g, '').replace(',', '.').replace(/^[−–]/, '-');
    return num !== '' && !Number.isNaN(Number(num)) ? Number(num) : raw;
  };
  for (const table of $$('table[data-sortable]')) {
    const head = table.tHead && table.tHead.rows[table.tHead.rows.length - 1];
    const body = table.tBodies[0];
    if (!head || !body || body.rows.length < 3) continue;
    const label = table.dataset.sortable || 'Sort';
    [...head.cells].forEach((th, col) => {
      if (th.hasAttribute('data-nosort') || th.colSpan > 1 || !th.textContent.trim()) return;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'sort';
      btn.title = label;
      while (th.firstChild) btn.append(th.firstChild);
      th.append(btn);
      btn.addEventListener('click', () => {
        const now = th.getAttribute('aria-sort');
        const dir = now === 'descending' ? 'ascending' : now === 'ascending' ? 'descending'
          : th.classList.contains('num') ? 'descending' : 'ascending';
        [...head.cells].forEach((c) => c.removeAttribute('aria-sort'));
        th.setAttribute('aria-sort', dir);
        const sign = dir === 'ascending' ? 1 : -1;
        const rows = [...body.rows].map((r, i) => ({ r, i, k: key(r.cells[col]) }));
        rows.sort((a, b) => {
          const x = a.k, y = b.k;
          const c = typeof x === 'number' && typeof y === 'number' ? x - y
            : typeof x === 'number' ? -1 : typeof y === 'number' ? 1 : collator.compare(x, y);
          return c * sign || a.i - b.i;
        });
        body.append(...rows.map((x) => x.r));
        table.dispatchEvent(new Event('rows-sorted'));
      });
    });
  }

  // Tables marked data-filterable="placeholder": a search box above that hides unmatched rows.
  for (const table of $$('table[data-filterable]')) {
    const body = table.tBodies[0];
    if (!body || body.rows.length < 8) continue;
    const input = document.createElement('input');
    input.type = 'search';
    input.className = 'table-filter';
    input.placeholder = input.ariaLabel = table.dataset.filterable;
    input.setAttribute('aria-label', table.dataset.filterable);
    (table.closest('.table-scroll') || table).before(input);
    const rows = [...body.rows];
    const text = rows.map((r) => r.textContent.toLocaleLowerCase('fi'));
    input.addEventListener('input', () => {
      const words = input.value.toLocaleLowerCase('fi').split(/\s+/).filter(Boolean);
      rows.forEach((r, i) => { r.hidden = !words.every((w) => text[i].includes(w)); });
      table.classList.toggle('filtering', words.length > 0);
    });
  }

  // Tables marked data-show="N" data-show-all="Näytä kaikki {n}": only the first N rows until the
  // button below is pressed (a councillor's hundreds of votes). Sorting keeps the first N of the
  // new order; a filter searches every row; the CSV download has every row.
  for (const table of $$('table[data-show]')) {
    const body = table.tBodies[0];
    const n = Number(table.dataset.show);
    if (!body || !(n > 0) || body.rows.length <= n + 5) continue;
    const cut = () => { [...body.rows].forEach((r, i) => r.classList.toggle('cut', i >= n)); };
    const p = document.createElement('p');
    p.className = 'show-all';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn-link';
    btn.textContent = (table.dataset.showAll || 'Show all {n}').replace('{n}', String(body.rows.length));
    p.append(btn);
    (table.closest('.table-scroll') || table).after(p);
    const sorted = () => cut();
    table.addEventListener('rows-sorted', sorted);
    btn.addEventListener('click', () => {
      table.removeEventListener('rows-sorted', sorted);
      for (const r of body.rows) r.classList.remove('cut');
      p.remove();
    });
    cut();
  }

  // button[data-csv-for="<table id>"]: downloads the table's visible rows as CSV, file name from
  // the table's data-csv. A cell's data-csv, when set, is written instead of its text.
  for (const btn of $$('button[data-csv-for]')) {
    const table = document.getElementById(btn.dataset.csvFor);
    if (!table) continue;
    const cell = (c) => `"${(c.dataset.csv ?? c.textContent).replace(/\s+/g, ' ').trim().replace(/"/g, '""')}"`;
    btn.addEventListener('click', () => {
      const rows = [...table.rows].filter((r) => !r.hidden);
      const csv = rows.map((r) => [...r.cells].map(cell).join(',')).join('\r\n');
      const url = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = table.dataset.csv || 'taulukko.csv';
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
    btn.closest('[hidden]')?.removeAttribute('hidden');
  }

  // form[data-row-filter="<row selector>"]: selects match the row's data-<name>, a checkbox keeps
  // rows whose data-<name> is set, a search box matches the row's text. Groups with no visible
  // rows (a year's <details>) are hidden too.
  for (const form of $$('form[data-row-filter]')) {
    const rows = $$(form.dataset.rowFilter);
    if (rows.length < 8) continue;
    const text = rows.map((r) => r.textContent.toLocaleLowerCase('fi'));
    const status = form.querySelector('[data-status]');
    const run = () => {
      const words = (form.elements.q ? form.elements.q.value : '').toLocaleLowerCase('fi').split(/\s+/).filter(Boolean);
      const selects = [...form.querySelectorAll('select')].filter((s) => s.value);
      const checks = [...form.querySelectorAll('input[type="checkbox"]')].filter((c) => c.checked);
      let n = 0;
      rows.forEach((r, i) => {
        const show = selects.every((s) => r.dataset[s.name] === s.value)
          && checks.every((c) => r.dataset[c.name])
          && words.every((w) => text[i].includes(w));
        r.hidden = !show;
        if (show) n++;
      });
      const filtered = words.length || selects.length || checks.length;
      for (const d of $$('details', form.nextElementSibling || document)) {
        const any = $$(form.dataset.rowFilter, d).some((r) => !r.hidden);
        d.hidden = !any;
        if (filtered && any) d.open = true;
      }
      // Other groups of rows ([data-row-group], a noticeboard's day) hide when left empty.
      for (const g of $$('[data-row-group]', form.parentElement || document)) {
        g.hidden = !$$(form.dataset.rowFilter, g).some((r) => !r.hidden);
      }
      const none = form.parentElement && form.parentElement.querySelector(':scope > [data-nomatch]');
      if (none) none.hidden = n > 0;
      if (status) status.textContent = filtered ? status.dataset.tpl.replace('{n}', n) : '';
    };
    form.hidden = false;
    form.addEventListener('input', run);
    form.addEventListener('submit', (e) => e.preventDefault());
  }

  // Wide tables and the city tabs scroll sideways on narrow screens. Say so: data-more names the
  // side(s) with more to see, and global.css fades that edge. The city tabs also bring the current
  // tab into view.
  const cue = (el) => {
    const set = () => {
      const max = el.scrollWidth - el.clientWidth;
      const more = max <= 1 ? '' : el.scrollLeft <= 1 ? 'right' : el.scrollLeft >= max - 1 ? 'left' : 'both';
      if (el.dataset.more !== more) el.dataset.more = more;
    };
    el.addEventListener('scroll', set, { passive: true });
    if ('ResizeObserver' in window) new ResizeObserver(set).observe(el);
    set();
  };
  for (const el of $$('.table-scroll, .city-tabs ul')) cue(el);
  for (const ul of $$('.city-tabs ul')) {
    const cur = ul.querySelector('[aria-current="page"]');
    if (cur && ul.scrollWidth > ul.clientWidth) ul.scrollLeft = Math.max(0, cur.offsetLeft - ul.offsetLeft - 24);
  }

  // Wide windows: the sidebar scrolls on its own; bring the current page's entry into view in it
  // (on /data/ it sat below the fold). Only the sidebar scrolls, never the page.
  {
    const sb = document.querySelector('.sidebar');
    const cur = sb && sb.querySelector('a[aria-current="page"], a[aria-current="true"]');
    if (cur && sb.scrollHeight > sb.clientHeight) {
      const top = cur.getBoundingClientRect().top - sb.getBoundingClientRect().top + sb.scrollTop;
      if (top + cur.offsetHeight > sb.scrollTop + sb.clientHeight - 16) sb.scrollTop = top - sb.clientHeight / 3;
    }
  }

  // Back to top, after two screens of scrolling. The arrow is a symbol, so the link carries a
  // spoken name; while it is faded out it is also out of the tab order.
  if (document.documentElement.scrollHeight > innerHeight * 3) {
    const top = document.createElement('a');
    // Item pages switch <html lang> after load (shared-i18n.js), so the name follows it.
    const label = () => { const lang = document.documentElement.lang; return lang === 'en' ? 'Back to top of page' : lang === 'sv' ? 'Tillbaka till början av sidan' : 'Palaa sivun alkuun'; };
    top.href = '#';
    top.className = 'to-top';
    top.innerHTML = '<span aria-hidden="true">↑</span>';
    top.setAttribute('aria-label', label());
    top.addEventListener('click', (e) => {
      e.preventDefault();
      scrollTo({ top: 0 });
      document.getElementById('main')?.focus({ preventScroll: true });
    });
    (document.querySelector('.site-footer') || document.body).append(top);
    const sync = () => {
      const on = scrollY > innerHeight * 2;
      top.classList.toggle('on', on);
      if (on) top.removeAttribute('tabindex'); else top.setAttribute('tabindex', '-1');
      top.toggleAttribute('aria-hidden', !on);
      top.setAttribute('aria-label', label());
    };
    addEventListener('scroll', sync, { passive: true });
    sync();
  }

  openHash();
})();
