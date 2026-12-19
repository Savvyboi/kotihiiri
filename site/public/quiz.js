// Quizzes (Quiz.astro): turns the study list into a game. Draws `data-pick` questions per section
// at random, shuffles their options, shows one question at a time, checks the answer, and ends
// with a score per section. Nothing is stored or sent anywhere. Without this file the page is a
// list of every question with its answer folded underneath.
(() => {
  const shuffle = (xs) => {
    const a = [...xs];
    for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  };
  const fill = (s, vars) => s.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? ''));
  const el = (tag, attrs = {}, text) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text != null) e.textContent = text;
    return e;
  };

  for (const root of document.querySelectorAll('[data-quiz]')) {
    const S = JSON.parse(root.dataset.strings);
    const sections = JSON.parse(root.dataset.sections);
    const pick = Number(root.dataset.pick) || 4;
    const list = root.querySelector('.quiz-list');
    const all = [...root.querySelectorAll('.quiz-q')];
    const status = root.querySelector('[data-quiz-status]');
    const result = root.querySelector('[data-quiz-result]');
    const bar = el('progress', { class: 'quiz-progress', value: '0', max: '1', 'aria-hidden': 'true' });
    status.after(bar);
    let round = [];
    let index = 0;
    const answers = new Map();

    // Each question gets its own Check / Next buttons once.
    for (const q of all) {
      const actions = el('div', { class: 'quiz-actions' });
      const check = el('button', { type: 'button', class: 'quiz-btn', 'data-check': '' }, S.check);
      const next = el('button', { type: 'button', class: 'quiz-btn', 'data-next': '', hidden: '' }, S.next);
      const hint = el('span', { class: 'quiz-hint', 'aria-live': 'polite' });
      actions.append(check, next, hint);
      q.querySelector('fieldset').after(actions);
      check.addEventListener('click', () => grade(q));
      next.addEventListener('click', () => advance());
      q.addEventListener('change', () => { hint.textContent = ''; });
    }

    function reset(q) {
      for (const input of q.querySelectorAll('input')) { input.checked = false; input.disabled = false; }
      for (const label of q.querySelectorAll('.quiz-option')) { delete label.dataset.state; delete label.dataset.mark; }
      const details = q.querySelector('.quiz-answer');
      details.open = false;
      const verdict = q.querySelector('[data-quiz-verdict]');
      verdict.textContent = '';
      delete verdict.dataset.right;
      q.querySelector('[data-check]').hidden = false;
      q.querySelector('[data-next]').hidden = true;
      q.querySelector('.quiz-hint').textContent = '';
      // fresh option order, except for numbers, which stay in their order
      const box = q.querySelector('.quiz-options');
      const labels = [...box.children];
      if (!labels.every((l) => /^\s*\d/.test(l.textContent))) for (const label of shuffle(labels)) box.append(label);
    }

    function start() {
      root.classList.add('is-game');
      result.hidden = true;
      result.replaceChildren();
      list.hidden = false;
      answers.clear();
      round = sections.flatMap((s) => shuffle(all.filter((q) => q.dataset.section === s.id)).slice(0, pick));
      // keep the drawn questions in section order on the page
      for (const q of round) list.append(q);
      round.forEach(reset);
      index = 0;
      bar.hidden = false;
      bar.max = round.length;
      show(false);
    }

    function show(focus) {
      all.forEach((q) => q.classList.remove('is-current'));
      const q = round[index];
      q.classList.add('is-current');
      bar.value = index;
      const section = sections.find((s) => s.id === q.dataset.section);
      status.textContent = fill(S.progress, { i: index + 1, n: round.length }) + (section ? ` · ${section.label}` : '');
      q.querySelector('[data-next]').textContent = index === round.length - 1 ? S.finish : S.next;
      if (focus) {
        const legend = q.querySelector('.quiz-prompt');
        legend.setAttribute('tabindex', '-1');
        legend.focus({ preventScroll: true });
        q.scrollIntoView({ block: 'nearest' });
      }
    }

    function grade(q) {
      const chosen = q.querySelector('input:checked');
      if (!chosen) { q.querySelector('.quiz-hint').textContent = S.choose; return; }
      const right = chosen.value === q.dataset.correct;
      answers.set(q, right);
      for (const input of q.querySelectorAll('input')) {
        input.disabled = true;
        const label = input.closest('.quiz-option');
        if (input.value === q.dataset.correct) { label.dataset.state = 'right'; label.dataset.mark = '✓'; }
        else if (input === chosen) { label.dataset.state = 'wrong'; label.dataset.mark = `✗ ${S.yours}`; }
      }
      const verdict = q.querySelector('[data-quiz-verdict]');
      verdict.textContent = right ? S.right : S.wrong;
      verdict.dataset.right = String(right);
      q.querySelector('.quiz-answer').open = true;
      q.querySelector('[data-check]').hidden = true;
      q.querySelector('[data-next]').hidden = false;
      bar.value = index + 1;
      verdict.focus();
    }

    function advance() {
      if (index < round.length - 1) { index++; show(true); return; }
      finish();
    }

    function finish() {
      all.forEach((q) => q.classList.remove('is-current'));
      list.hidden = true;
      bar.hidden = true;
      status.textContent = '';
      const correct = round.filter((q) => answers.get(q)).length;
      const h = el('h2', { tabindex: '-1' }, S.result);
      const score = el('p', { class: 'quiz-score' }, fill(S.score, { n: correct, total: round.length }));
      const per = el('ul', { class: 'quiz-sections' });
      for (const s of sections) {
        const qs = round.filter((q) => q.dataset.section === s.id);
        if (!qs.length) continue;
        const li = el('li');
        li.append(el('strong', {}, s.label), el('span', {}, fill(S.score, { n: qs.filter((q) => answers.get(q)).length, total: qs.length })));
        per.append(li);
      }
      const actions = el('div', { class: 'quiz-actions' });
      const again = el('button', { type: 'button', class: 'quiz-btn' }, S.again);
      again.addEventListener('click', () => { start(); show(true); });
      actions.append(again);
      result.replaceChildren(h, score, per, actions);
      result.hidden = false;
      h.focus();
      result.scrollIntoView({ block: 'nearest' });
    }

    start();
  }
})();
