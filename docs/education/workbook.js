// Shared observation table. The browser holds only a small set of categorical inputs in memory.
(function (root) {
  'use strict';
  function compareRow(row, scope, left, right) {
    const hold = text => ({kind: 'hold', text});
    if (scope !== 'same') return hold(scope === 'different' ? '비교 중단 · 대상과 시점을 다시 맞추세요.' : '대상·시점을 먼저 확인하세요.');
    if (left === 'denied' || right === 'denied') return hold('권한 부족 · 보이지 않는 값을 추측하지 마세요.');
    if (![left, right].every(v => typeof v === 'string' && Object.hasOwn(row.values, v))) {
      return hold('판단 보류 · ' + row.hint);
    }
    if (left !== right) return {kind: 'different', text: '입력 차이 · ' + row.hint};
    return {kind: 'match', text: '입력한 값이 일치함 · ' + row.values[left]};
  }

  function element(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  function field(name, title, values, placeholder = '선택하세요') {
    const label = element('label', title);
    const select = element('select');
    select.id = select.name = name;
    if (placeholder) select.add(new Option(placeholder, ''));
    for (const [id, caption] of Object.entries(values)) select.add(new Option(caption, id));
    label.append(select);
    return label;
  }
  function observations(container, rows, subject) {
    const scope = field('observationScope', subject, {same: '같은 대상에서 새로 읽음', different: '대상 또는 시점이 다름'});
    container.append(scope, element('small', '내 관찰 · 직접 입력 · 외부 검증 없음 · 새로고침하면 입력이 사라집니다.'));
    const table = element('div', null, 'mapping');
    const header = element('div', null, 'triple head');
    for (const title of ['터미널에서 볼 것', 'LAC에서 확인할 곳', '지금 말할 수 있는 것']) header.append(element('b', title));
    table.append(header);
    const update = [];
    for (const row of rows) {
      const line = element('div', null, 'triple');
      const left = field(row.id + 'Cli', row.cli, {...row.values, denied: '권한 부족'}, '미확인');
      const right = field(row.id + 'Gui', row.gui, {...row.values, ...row.guiValues, denied: '권한 부족'}, '미확인');
      const result = element('div');
      result.setAttribute('role', 'status');
      line.append(left, right, result);
      table.append(line);
      update.push(() => {
        const verdict = compareRow(row, scope.querySelector('select').value, left.querySelector('select').value, right.querySelector('select').value);
        result.textContent = verdict.text;
        result.className = verdict.kind === 'match' ? 'note' : 'attention';
      });
    }
    function draw() { for (const fn of update) fn(); }
    container.addEventListener('change', draw);
    container.append(table);
    draw();
  }

  // Short ungraded prompts. Independent assessment uses Academy.quiz.
  function practice(container, prompts) {
    for (const [id, title, choices, expected, hint, reason] of prompts) {
      const part = element('div', null, 'prompt-row');
      const label = field(id, title, choices);
      const answer = element('p');
      answer.setAttribute('role', 'status');
      label.onchange = event => {
        const value = event.target.value;
        answer.className = value === expected ? 'note' : 'attention';
        answer.textContent = !value ? '' : value === expected ? '맞아요. ' + reason : hint;
      };
      part.append(label, answer);
      container.append(part);
    }
  }
  const api = {compareRow, element, field, observations, practice};
  if (typeof module !== 'undefined') module.exports = api;
  else root.Workbook = api;
})(globalThis);
