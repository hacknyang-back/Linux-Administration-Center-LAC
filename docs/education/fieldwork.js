// Offline observation, conditional examples and independent assessment share the existing journal.
(function (root) {
  'use strict';
  const cases = typeof module === 'undefined' ? root.Cases : require('./cases.js');

  function build(id, prefix, basis, check, items) {
    const axes = {
      conclusion: {label: '① 이 결론을 지지할 수 있나요?', choices: {yes: '그렇다', no: '그렇지 않다', hold: '판단 보류'},
        hint: '확인한 범위에서만 판단하세요.'},
      basis: {label: '② 판단을 가르는 근거', choices: basis, hint: '문장의 핵심 조건과 빠진 값을 찾으세요.'},
      check: {label: '③ 다시 확인할 방법', choices: check, hint: '같은 대상을 직접 확인할 방법을 고르세요.'}
    };
    return cases.build('lac.' + id, prefix, 12, axes, items);
  }

  function start(rules) {
    const W = root.Workbook, $ = id => document.getElementById(id);
    W.observations($('pairs'), rules.rows, rules.scope);
    W.practice($('practice'), rules.practice);
    const selects = rules.fields.map(([key, title, choices]) => {
      const field = W.field(key, title, choices, '미확인');
      $('controls').append(field);
      return field.querySelector('select');
    });
    function draw() {
      const values = selects.map(s => s.value);
      const scene = rules.scenes.findIndex(([, ...v]) => v.every((x, i) => x === values[i]));
      Array.from($('scenes').children).forEach((b, i) => b.setAttribute('aria-pressed', String(i === scene)));
      const result = rules.evaluate(...values);
      $('flow').replaceChildren(...result.steps.map(text => W.element('li', text)));
      $('reason').textContent = result.reason;
      $('reason').className = result.hold ? 'attention' : 'note';
      $('proof').replaceChildren(...result.lines.map(([title, value]) => {
        const row = W.element('div', null, 'pair');
        row.append(W.element('b', title), W.element('span', value));
        return row;
      }));
    }
    for (const [label, ...values] of rules.scenes) {
      const button = W.element('button', label);
      button.onclick = () => {
        selects.forEach((s, i) => { s.value = values[i]; });
        draw();
      };
      $('scenes').append(button);
    }
    $('controls').onchange = draw;
    $('scenes').firstChild.click();
    for (const radio of document.querySelectorAll('[name=guess]')) {
      radio.onchange = () => { $('prediction').textContent = '내 예상 · ' + radio.parentElement.textContent; };
    }
    cases.start(rules);
  }
  const api = {build, start};
  if (typeof module !== 'undefined') module.exports = api;
  else root.Fieldwork = api;
})(globalThis);
