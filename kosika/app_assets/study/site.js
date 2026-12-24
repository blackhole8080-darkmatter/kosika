// What every study site does. Plain script, no library, nothing fetched. The
// facts, cards and questions are in data.js, written from the notes.
(function () {
  'use strict';
  const S = window.STUDY, $ = id => document.getElementById(id);
  const kept = {
    get(name, other) { try { const v = localStorage.getItem(S.key + ':' + name); return v === null ? other : JSON.parse(v); } catch (e) { return other; } },
    set(name, value) { try { localStorage.setItem(S.key + ':' + name, JSON.stringify(value)); } catch (e) { /* a private window keeps nothing */ } }
  };
  const mixed = n => {
    const a = Array.from({ length: n }, (_, i) => i);
    for (let i = n - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
    return a;
  };

  const again = order => { // the same things in another order
    let next = order;
    while (order.length > 1 && next.every((v, i) => v === order[i])) next = mixed(order.length).map(i => order[i]);
    return next;
  };

  if ($('dark')) {
    const put = on => { document.documentElement.classList.toggle('dark', on); $('dark').textContent = on ? 'Light' : 'Dark'; };
    put(kept.get('dark', false));
    $('dark').onclick = () => { const on = !document.documentElement.classList.contains('dark'); put(on); kept.set('dark', on); };
  }
  if ($('print')) $('print').onclick = () => window.print();

  if ($('timer')) { // keeps running from page to page
    const LONG = 25 * 60, show = () => {
      const ends = kept.get('timer', 0), left = ends ? Math.max(0, Math.ceil((ends - Date.now()) / 1000)) : LONG;
      $('timer').textContent = ends && !left ? 'Time for a break' : 'Timer ' + Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0');
    };
    $('timer').onclick = () => { kept.set('timer', kept.get('timer', 0) ? 0 : Date.now() + LONG * 1000); show(); };
    show(); setInterval(show, 250);
  }

  if ($('find')) $('find').oninput = () => {
    const words = $('find').value.toLowerCase().split(/\s+/).filter(Boolean), list = $('found');
    list.textContent = '';
    if (!words.length) return;
    const hits = S.facts.filter(f => words.every(w => f.line.toLowerCase().includes(w)));
    for (const f of hits.slice(0, 20)) {
      const li = document.createElement('li'), a = document.createElement('a');
      a.href = f.page + '#' + f.id; a.textContent = f.line; li.append(a); list.append(li);
    }
    if (!hits.length) { const li = document.createElement('li'); li.textContent = 'Nothing in your notes has that.'; list.append(li); }
  };

  if ($('mine')) { $('mine').value = kept.get('mine', ''); $('mine').oninput = () => kept.set('mine', $('mine').value); }

  const known = () => kept.get('known', []);
  for (const box of document.querySelectorAll('[data-tick]')) {
    box.checked = known().includes(box.dataset.tick);
    box.onchange = () => { const rest = known().filter(id => id !== box.dataset.tick); kept.set('known', box.checked ? rest.concat(box.dataset.tick) : rest); };
  }
  if ($('progress')) { $('progress').textContent = 'You know ' + known().length + ' of ' + S.facts.length + ' facts.'; $('progress-bar').value = known().length; }

  if ($('card')) {
    let order = S.cards.map((_, i) => i), at = 0, turned = false;
    const show = () => {
      const c = S.cards[order[at]];
      $('card').textContent = turned ? c.back : c.front;
      $('card').classList.toggle('turned', turned);
      $('card-at').textContent = 'Card ' + (at + 1) + ' of ' + order.length;
    };
    const go = by => { at = (at + by + order.length) % order.length; turned = false; show(); };
    $('card').onclick = () => { turned = !turned; show(); };
    $('next').onclick = () => go(1);
    $('back').onclick = () => go(-1);
    if ($('mix')) $('mix').onclick = () => { order = again(order); at = 0; turned = false; show(); };
    show();
  }

  if ($('review')) {
    let order = S.facts.map((_, i) => i), at = 0;
    const show = () => { $('review').textContent = S.facts[order[at]].line; $('review-at').textContent = 'Fact ' + (at + 1) + ' of ' + order.length; };
    const go = by => { at = (at + by + order.length) % order.length; show(); };
    $('review-next').onclick = () => go(1);
    $('review-back').onclick = () => go(-1);
    if ($('review-mix')) $('review-mix').onclick = () => { order = again(order); at = 0; show(); };
    show();
  }

  if ($('quiz-ask')) {
    let at = 0, score = 0;
    const all = S.quiz;
    const deal = () => { // never the order of last time
      if (!S.shuffle || all.length < 2) return;
      const last = JSON.stringify(kept.get('dealt', []));
      let order;
      do order = mixed(all.length); while (JSON.stringify(order) === last);
      kept.set('dealt', order);
      S.quiz = order.map(i => all[i]);
    };
    deal();
    const show = () => {
      const box = $('quiz-options'), over = at >= S.quiz.length;
      box.textContent = ''; $('quiz-told').textContent = ''; $('quiz-line').textContent = '';
      $('quiz-next').hidden = true;
      $('quiz-at').textContent = over ? 'Finished' : 'Question ' + (at + 1) + ' of ' + S.quiz.length + ' · score ' + score;
      $('quiz-ask').textContent = over ? 'You got ' + score + ' of ' + S.quiz.length + ' right.' : S.quiz[at].ask;
      if (over) return;
      const q = S.quiz[at];
      q.options.forEach((words, i) => {
        const b = document.createElement('button');
        b.type = 'button'; b.textContent = words;
        b.onclick = () => {
          if (i === q.right) score++; else b.classList.add('wrong');
          for (const other of box.children) other.disabled = true;
          box.children[q.right].classList.add('right');
          $('quiz-told').textContent = i === q.right ? 'Right.' : 'Not this time. The right answer is: ' + q.options[q.right];
          $('quiz-line').textContent = 'From your notes: ' + q.line;
          $('quiz-at').textContent = 'Question ' + (at + 1) + ' of ' + S.quiz.length + ' · score ' + score;
          $('quiz-next').hidden = false; $('quiz-next').focus();
        };
        box.append(b);
      });
    };
    $('quiz-next').onclick = () => { at++; show(); };
    $('quiz-again').onclick = () => { at = 0; score = 0; deal(); show(); };
    show();
  }
})();
