(() => {
  'use strict';
  const R = ServiceLesson, $ = id => document.getElementById(id);
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const key = R.lesson + '.v' + R.version;
  let progress = R.initial(), memoryOnly = false;
  function warn() {
    memoryOnly = true;
    $('warning').hidden = false;
    $('warning').textContent = '저장소가 제한되었거나 기록 형식이 다릅니다. 이 창에서만 진도를 유지합니다. 새로 열면 독립 확인 이력이 이어지지 않을 수 있어요.';
  }
  function status() {
    $('progress').textContent = '개념 확인 ' + (progress.passed ? '완료 · ' + progress.passed : '미완료')
      + '　|　실제 환경·강사 확인 미실시';
  }
  function save(next) {
    progress = next;
    status();
    if (!memoryOnly) {
      try { localStorage.setItem(key, JSON.stringify(progress)); } catch { warn(); }
    }
  }
  function sync() {
    if (memoryOnly) return;
    try {
      const saved = localStorage.getItem(key);
      if (saved === null) return save(progress);
      const other = R.restore(JSON.parse(saved));
      progress.seen = [...new Set([...other.seen, ...progress.seen])];
      progress.passed ||= other.passed;
    } catch { warn(); }
  }
  $('warning').hidden = true;
  sync();
  status();

  const map = [
    ['Id', '유닛 이름', '유닛 / Unit', 'cron.service'],
    ['LoadState', '정의 로드 여부', '목록에 열 없음', 'loaded'],
    ['ActiveState', '상위 실행 상태', '활성 상태 / Active', 'active'],
    ['SubState', '구체적인 상태', '활성 상태 옆 / Sub', 'running'],
    ['UnitFileState', '활성화 설정', '부팅 시 / At boot', 'enabled']
  ];
  function mapping(record) {
    const grid = el('div', null, 'mapping');
    const head = el('div', null, 'pair head');
    head.append(el('strong', '터미널에서 볼 것'), el('strong', 'LAC에서 확인할 곳'));
    grid.append(head);
    for (const [name, meaning, place, value] of map) {
      const row = el('div', null, 'pair');
      const term = el('div');
      term.append(el('code', name), el('small', meaning));
      if (record) term.append(el('b', value, 'value'));
      row.append(term, el('div', place));
      grid.append(row);
    }
    return grid;
  }
  $('recordMap').append(mapping(true));
  $('projection').append(mapping(false));
  $('print').onclick = () => window.print();
  function open(id) {
    const inside = !['home', 'groupView'].includes(id);
    $('lesson').hidden = !inside;
    for (const section of document.querySelectorAll('#home, #groupView, #lesson section')) section.hidden = section.id !== id;
    for (const button of document.querySelectorAll('nav button')) {
      if (button.dataset.go === id) button.setAttribute('aria-current', 'step');
      else button.removeAttribute('aria-current');
    }
    if (id === 'talk') showRecap();
    if (id === 'practice') explain();
    if (id === 'quiz' && !question) nextQuestion();
    const title = $(id).querySelector('h1,h2');
    title.tabIndex = -1;
    title.focus({preventScroll: true});
    window.scrollTo(0, 0);
  }
  $('group').onclick = () => open('groupView');
  document.querySelectorAll('[data-home]').forEach(b => { b.onclick = () => open('home'); });
  document.querySelectorAll('[data-go]').forEach(b => { b.onclick = () => open(b.dataset.go); });
  document.querySelectorAll('[data-start]').forEach(b => {
    b.onclick = () => {
      const prediction = document.querySelector('[name=prediction]:checked');
      if (!prediction) {
        $('predictNote').textContent = '두 가지 중 하나를 먼저 골라 주세요. 예상은 채점하지 않아요.';
        document.querySelector('[name=prediction]').focus();
        return;
      }
      $('prediction').textContent = '내 예상 “' + prediction.parentElement.textContent + '” · 한쪽만 바꾸면 다른 쪽은 어떻게 되나요?';
      open(b.dataset.start);
    };
  });
  document.querySelectorAll('[name=prediction]').forEach(r => { r.onchange = () => { $('predictNote').textContent = ''; }; });
  document.querySelectorAll('[data-guess]').forEach(b => {
    b.onclick = () => {
      $('recordFeedback').textContent = (b.dataset.guess === 'yes' ? '마지막 줄을 다시 보세요. ' : '맞아요. ')
        + 'enabled는 시작 경로의 설정이에요. 이 기록에는 다음 부팅의 실행 결과가 없어요.';
    };
  });

  function options(select, pairs) {
    for (const [value, caption] of Object.entries(pairs)) select.add(new Option(caption, value));
  }
  function field(id, label, pairs) {
    const container = el('label', label);
    const control = el(pairs ? 'select' : 'input');
    control.name = control.id = id;
    if (pairs) options(control, {'': '선택하세요', ...pairs});
    else {
      control.spellcheck = false;
      control.placeholder = '예) cron.service';
    }
    container.append(control);
    return container;
  }
  const aliases = {가: '교실 가', 나: '교실 나', 다: '교실 다'};
  const read = {current: '현재 값 확인', unread: '읽지 못함', denied: '권한 부족', stale: '이전 시점'};
  const reading = {
    source: ['LAC에서 읽은 곳', {list: '서비스 목록', detail: '행을 연 상세', missing: '목록에서 찾지 못함'}],
    runState: ['실행 상태 안내', read],
    bootState: ['부팅 설정 안내', {...read, pending: '읽는 중…'}],
    fresh: ['대상과 관찰 시점 대조', {yes: '같은 대상에서 새로 읽음', no: '시점이 다름 / 모름'}]
  };
  const makePair = (a, b) => {
    const pair = el('div', null, 'pair');
    pair.append(a, b);
    $('entry').append(pair);
  };
  function word(id, name, values) {
    const entry = field(id, name);
    const list = el('datalist');
    list.id = id + '-options';
    entry.firstElementChild.setAttribute('list', list.id);
    entry.firstElementChild.placeholder = '선택 또는 원문';
    for (const v of values) list.append(new Option(v, v));
    entry.append(list);
    return entry;
  }
  makePair(el('h3', '터미널'), el('h3', 'LAC'));
  makePair(field('server', '터미널 · 서버 별칭', aliases), field('target', 'LAC · 선택 서버', aliases));
  makePair(field('Id', 'Id · 유닛 이름'), field('unit', '유닛 / Unit · .service 포함'));
  makePair(field('LoadState', 'LoadState · 정의 읽기', {loaded: 'loaded', 'not-found': 'not-found', masked: 'masked', error: 'error', 'bad-setting': 'bad-setting'}),
    field('source', ...reading.source));
  for (const [id, other, values] of [
    ['ActiveState', 'active', ['active', 'inactive', 'failed', 'activating', 'deactivating', 'reloading']],
    ['SubState', 'sub', ['running', 'dead', 'failed', 'exited', 'start', 'stop']],
    ['UnitFileState', 'enabled', Object.keys(R.boots)]
  ]) {
    const [, meaning, place] = map.find(row => row[0] === id);
    makePair(word(id, id + ' · ' + meaning, values), word(other, 'LAC · ' + place, values));
  }
  makePair(field('runState', ...reading.runState), field('bootState', ...reading.bootState));
  const timeField = (name, label) => {
    const node = field(name, label);
    node.firstElementChild.type = 'time';
    node.firstElementChild.step = '1';
    return node;
  };
  makePair(timeField('runAt', 'LAC 실행 상태를 읽은 시각 (선택)'), timeField('bootAt', 'LAC 부팅 설정을 읽은 시각 (선택)'));
  makePair(field('fresh', ...reading.fresh), el('p', '표 위 두 시각과 터미널을 직접 대조하세요. 이전 값이 섞이면 해당 안내에서 이전 시점을 고르세요. 시각 숫자만으로 자동 판단하지 않아요.'));
  $('parse').onclick = () => {
    try {
      const data = R.parseShow($('paste').value);
      for (const name of R.fields) {
        if ($(name).value && $(name).value !== data[name]) throw Error(name + ' 기존 입력과 다릅니다. 바꿀 칸을 먼저 지우세요.');
      }
      if (!Array.from($('LoadState').options).some(o => o.value === data.LoadState)) {
        $('LoadState').add(new Option(data.LoadState, data.LoadState));
      }
      for (const name of R.fields) $(name).value = data[name];
      $('parsed').textContent = '다섯 칸에 반영했습니다.';
    } catch (err) { $('parsed').textContent = err.message; }
    $('paste').value = '';
  };

  let a, b, second = false;
  function snapshot(d, letter) {
    const result = R.compare(d);
    const box = el('article', null, 'panel snapshot');
    box.append(el('h3', '관찰 ' + letter + ' · ' + d.at + ' 입력'),
      el('small', '내 관찰 · 외부 검증 없음 · ' + (reading.fresh[1][d.fresh] || '시점 미확인')));
    function line(label, left, right) {
      const row = el('div', null, 'pair');
      row.append(el('strong', label), el('code', left || '미확인'), el('code', right || '미확인'));
      box.append(row);
    }
    line('출처', '터미널', 'LAC · ' + (reading.source[1][d.source] || '미확인'));
    line('서버 별칭', d.server, d.target);
    const keys = ['unit', null, 'active', 'sub', 'enabled'];
    map.forEach(([id, meaning], i) => line(meaning, d[id], keys[i] ? d[keys[i]] : '열 없음'));
    box.append(el('small', 'LAC 실행 · ' + (read[d.runState] || '미확인') + ' ' + d.runAt
      + '　설정 · ' + (reading.bootState[1][d.bootState] || '미확인') + ' ' + d.bootAt),
      el('h3', '지금 말할 수 있는 것'));
    if (result.status === 'stop') box.append(el('p', '비교 중단 · ' + result.reason, 'attention'));
    else for (const [axis, label] of [[result.run, '실행'], [result.boot, '설정']]) {
      box.append(el('p', label + ' · ' + axis.text, axis.kind === 'same' ? 'note' : 'attention'));
    }
    return box;
  }
  $('observation').onsubmit = event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    try {
      R.compare(data);
      data.at = new Date().toLocaleTimeString('ko-KR');
      if (second) b = data;
      else a = data;
      const cards = el('div', null, b ? 'split' : '');
      cards.append(snapshot(a, 'A'));
      if (b) cards.append(snapshot(b, 'B'));
      $('comparison').replaceChildren(cards);
      if (b) $('comparison').append(el('p', R.change(a, b), 'note'));
      $('invalid').textContent = '';
      $('comparison').focus();
      $('reread').hidden = false;
      $('reread').textContent = b ? '다른 관찰 시작' : '새로 읽고 B 입력';
    } catch (err) { $('invalid').textContent = err.message + ' 새 비교 결과는 만들지 않았습니다.'; }
  };
  $('reread').onclick = () => {
    second = !second;
    $('observation').reset();
    $('parsed').textContent = $('invalid').textContent = '';
    $('round').textContent = second ? '관찰 B · 같은 대상을 양쪽에서 다시 읽으세요' : '관찰 A';
    $('compare').textContent = second ? '관찰 B 비교' : '관찰 A 비교';
    $('reread').hidden = true;
    if (second) {
      for (const key of ['server', 'target', 'Id', 'unit']) $(key).value = a[key];
    } else {
      a = b = null;
      $('comparison').replaceChildren();
    }
    $('server').focus();
    $('observation').scrollIntoView();
  };

  function explain() {
    sync();
    const run = $('run').value, boot = $('boot').value;
    $('runMeaning').textContent = R.runText(...run.split('/'));
    $('bootMeaning').textContent = R.bootText(boot);
    const seen = R.bank.find(q => q.run === run && q.boot === boot);
    if (seen && !progress.seen.includes(seen.id)) save(R.assess(progress, seen.id, {}, true).next);
    if (seen && question?.id === seen.id) updateQuizTitle();
  }
  for (const value of [...Object.keys(R.runs), 'activating/start', 'deactivating/stop']) $('run').add(new Option(value, value));
  for (const value of Object.keys(R.boots)) $('boot').add(new Option(value, value));
  $('boot').value = 'disabled';
  $('run').onchange = $('boot').onchange = explain;

  let question;
  const titles = {now: '① 지금 실행 상태는?', install: '② 부팅 시 설정은?', reason: '③ 지금 상태로 말할 수 있는 것은?', evidence: '④ 별도 대조 상황에서 할 일은?'};
  function condition(q) {
    const panel = el('div', null, 'split');
    const [active, sub] = q.run.split('/');
    for (const [label, text] of [['활성 상태 / Active · 세부 / Sub', active + ' · ' + sub],
      ['부팅 시 / At boot', q.boot === 'pending' ? '읽는 중…' : q.boot]]) {
      const item = el('div');
      item.append(el('small', label), el('code', text));
      panel.append(item);
    }
    return panel;
  }
  function updateQuizTitle(passed = false) {
    const reviewed = progress.seen.includes(question.id);
    $('quizTitle').textContent = '수업용 조건 · ' + question.id + (passed ? ' · 독립 확인 통과' : reviewed ? ' · 연습 문제' : ' · 독립 확인');
  }
  function nextQuestion() {
    sync();
    const index = R.bank.indexOf(question);
    const rotated = [...R.bank.slice(index + 1), ...R.bank.slice(0, index + 1)];
    question = rotated.find(q => !progress.seen.includes(q.id)) || rotated[0];
    updateQuizTitle();
    $('case').replaceChildren(condition(question));
    $('questions').replaceChildren();
    for (const [name, label] of Object.entries(titles)) {
      const entry = field(name, label, R.choices[name] || R.reasons[question.run.split('/')[1]]);
      if (name === 'evidence') entry.firstElementChild.before(el('small', R.checks[question.check]));
      entry.querySelector('select').required = true;
      $('questions').append(entry);
    }
    $('feedback').replaceChildren();
    $('next').textContent = progress.seen.length === R.bank.length ? '모든 조건을 봤어요 · 다음 복습' : '다른 조건으로 풀기';
  }
  function check(reveal) {
    sync();
    const answers = Object.fromEntries(new FormData($('answers')));
    const result = R.assess(progress, question.id, answers, reveal);
    save(result.next);
    updateQuizTitle(result.correct && !result.practice);
    const title = reveal ? '해설을 본 조건은 연습으로 남아요.' :
      result.correct ? (result.practice ? '연습 정답 · 독립 확인에는 새 조건이 필요해요.' : '네 판단이 모두 맞아요. 개념 확인 완료!') :
      '다시 볼 근거가 있어요. 이 문제는 이제 연습이에요.';
    const box = el('div', null, 'panel');
    box.append(el('h3', title));
    for (const [name, text] of Object.entries(result.hints)) {
      if (reveal || result.correct || result.wrong.includes(name)) box.append(el('p', titles[name] + '　' + text));
    }
    $('feedback').replaceChildren(box);
    $('feedback').focus();
    if (progress.seen.length === R.bank.length) $('next').textContent = '모든 조건을 봤어요 · 다음 복습';
  }
  $('answers').onsubmit = event => { event.preventDefault(); check(false); };
  $('reveal').onclick = () => check(true);
  $('next').onclick = () => { nextQuestion(); $('now').focus(); };
  function showRecap() {
    $('recap').replaceChildren();
    if (question) $('recap').append(el('small', '수업용 조건 · ' + question.id), condition(question));
    if (a) $('recap').append(snapshot(b || a, b ? 'B' : 'A'));
    if (!question && !a) $('recap').append(mapping(true), el('small', '터미널 실측 기록 · LAC 위치는 도식'));
  }
})();
