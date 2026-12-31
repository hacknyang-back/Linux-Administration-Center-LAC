// Each question is a set of stated conditions. No command output is synthesized.
(function (root) {
  'use strict';
  const academy = typeof module === 'undefined' ? root.Academy : require('./academy.js');

  function build(lesson, prefix, count, axes, items) {
    const bank = items.map(([id, task, facts, answers, explanation]) =>
      ({id, task, facts, answers, explanation, source: 'concept'}));
    const keys = Object.keys(axes);
    function validateBank(cards) {
      const ids = new Set(), conditions = new Set();
      if (!lesson || !keys.length || !Array.isArray(cards) || !cards.length || cards.length !== count) {
        throw Error('단원 또는 필수 문항 누락');
      }
      for (const q of cards) {
        const key = JSON.stringify(q.facts);
        const validId = Array.from({length: count}, (_, i) => prefix + String(i + 1).padStart(2, '0')).includes(q.id);
        if (!validId || ids.has(q.id) || conditions.has(key) || q.source !== 'concept' || !q.task || !q.explanation
            || !Array.isArray(q.facts) || !q.facts.length || q.facts.some(f => typeof f !== 'string' || !f.trim())
            || !Array.isArray(q.answers) || q.answers.length !== keys.length
            || keys.some((k, i) => !Object.hasOwn(axes[k].choices, q.answers[i]) || !axes[k].hint)) {
          throw Error('문항의 ID·조건·근거·판정 자료를 확인하세요.');
        }
        ids.add(q.id);
        conditions.add(key);
      }
    }
    validateBank(bank);
    function keyFor(q) {
      const expected = {}, hints = {};
      keys.forEach((key, index) => {
        expected[key] = q.answers[index];
        hints[key] = axes[key].hint + ' → ' + axes[key].choices[expected[key]];
      });
      return {expected, hints};
    }
    return {...academy.quiz(lesson, 1, bank, keyFor), axes, validateBank};
  }

  function start(rules) {
    const $ = id => document.getElementById(id);
    const W = root.Workbook;
    const journal = academy.journal(rules, $('warning'), $('progress'));
    let question;
    function summary(q) {
      const box = W.element('div', null, 'case');
      box.append(W.element('small', '수업용 조건 · ' + q.id + ' · 실제 서버 조회 없음'), W.element('h3', q.task));
      const facts = W.element('ul');
      for (const fact of q.facts) facts.append(W.element('li', fact));
      box.append(facts);
      return box;
    }
    function title() {
      $('caseTitle').textContent = journal.seen(question.id) ? '복습 · 독립 확인 제외' : '처음 보는 조건 · 독립 확인';
    }
    function nextCase() {
      question = journal.next(question);
      title();
      $('question').replaceChildren(summary(question));
      $('answers').replaceChildren();
      for (const [key, axis] of Object.entries(rules.axes)) {
        const label = W.field(key, axis.label, axis.choices);
        label.querySelector('select').required = true;
        $('answers').append(label);
      }
      $('feedback').replaceChildren();
      if (journal.exhausted()) $('another').textContent = '모든 조건을 봤어요 · 다음 복습';
    }
    function judge(reveal) {
      const result = journal.check(question.id, Object.fromEntries(new FormData($('testForm'))), reveal);
      const pass = result.correct && !result.practice;
      title();
      if (pass) $('caseTitle').textContent = '독립 확인 통과';
      const box = W.element('div', null, 'panel');
      box.append(W.element('small', '수업용 조건 · ' + question.id + ' · 개념 판정'),
        W.element('h3', reveal ? '해설을 봤어요. 이 문제는 연습으로 남습니다.' : pass ? '세 판단이 일치합니다. 개념 확인 완료!' :
          result.correct ? '연습 정답 · 새 조건으로 독립 확인을 해 보세요.' : '다시 볼 근거가 있습니다. 이 문제는 이제 연습이에요.'));
      for (const [k, hint] of Object.entries(result.hints)) {
        if (reveal || result.correct || result.wrong.includes(k)) box.append(W.element('p', hint));
      }
      box.append(W.element('p', question.explanation, 'note'));
      $('feedback').replaceChildren(box);
      $('feedback').focus();
      if (journal.exhausted()) $('another').textContent = '모든 조건을 봤어요 · 다음 복습';
    }
    $('print').onclick = () => window.print();
    $('testForm').onsubmit = e => { e.preventDefault(); judge(false); };
    $('testForm').onchange = () => { title(); $('feedback').replaceChildren(); };
    $('hint').onclick = () => judge(true);
    $('another').onclick = () => { nextCase(); $('question').focus(); };
    for (const b of document.querySelectorAll('[data-open]')) b.onclick = () => {
      const target = b.dataset.open;
      if (target !== 'start' && !document.querySelector('[name=guess]:checked')) {
        $('required').textContent = '예상을 하나 골라 주세요. 예상은 채점하지 않아요.';
        document.querySelector('[name=guess]').focus();
        return;
      }
      $('required').textContent = '';
      $('nav').hidden = target === 'start';
      for (const btn of $('nav').querySelectorAll('button')) {
        if (btn.dataset.open === target) btn.setAttribute('aria-current', 'step');
        else btn.removeAttribute('aria-current');
      }
      for (const step of document.querySelectorAll('main > section')) step.hidden = step.id !== target;
      if (target === 'test' && !question) nextCase();
      if (target === 'talk') {
        $('recap').replaceChildren(question ? summary(question) : W.element('p', '실측 기록이나 내 관찰에서 한 가지 근거를 골라 보세요.'));
      }
      const heading = $(target).querySelector('h1,h2');
      heading.tabIndex = -1;
      heading.focus({preventScroll: true});
      window.scrollTo(0, 0);
    };
  }
  const api = {build, start};
  if (typeof module !== 'undefined') module.exports = api;
  else root.Cases = api;
})(globalThis);
