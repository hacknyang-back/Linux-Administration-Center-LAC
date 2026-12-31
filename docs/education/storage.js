(() => {
  'use strict';
  const R = StorageLesson, $ = id => document.getElementById(id);
  const journal = Academy.journal(R, $('warning'), $('progress'));
  const el = (tag, text) => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  function field(name, title, options, required = true) {
    const label = el('label', title), select = document.createElement('select');
    select.id = select.name = name;
    select.required = required;
    select.add(new Option(required ? '선택하세요' : '미확인 / 읽기 실패', ''));
    for (const [key, value] of Object.entries(options)) select.add(new Option(value, key));
    label.append(select);
    return label;
  }
  $('print').onclick = () => window.print();
  for (const b of document.querySelectorAll('[data-open]')) b.onclick = () => {
    const target = b.dataset.open;
    if (target !== 'start' && !document.querySelector('[name=guess]:checked')) {
      $('required').textContent = '수업에 들어가기 전에 내 예상을 골라 주세요.';
      document.querySelector('[name=guess]').focus();
      return;
    }
    $('required').textContent = '';
    $('nav').hidden = target === 'start';
    for (const item of document.querySelectorAll('nav button')) {
      if (item.dataset.open === target) item.setAttribute('aria-current', 'step');
      else item.removeAttribute('aria-current');
    }
    for (const step of document.querySelectorAll('main section')) step.hidden = step.id !== target;
    if (target === 'test' && !question) next();
    if (target === 'explain' && question) {
      $('last').replaceChildren(el('small', '수업용 조건 · ' + question.id), flow(question), el('p', finding(question)));
    }
    const heading = $(target).querySelector('h1,h2');
    heading.tabIndex = -1;
    heading.focus({preventScroll: true});
    window.scrollTo(0, 0);
  };
  $('wrong').onclick = () => { $('check').textContent = '필드 이름을 다시 보세요. FSTYPE은 파일시스템입니다. 파티션 테이블은 PTTYPE에서 읽습니다.'; };
  $('right').onclick = () => { $('check').textContent = '맞아요. 파티션 테이블은 lsblk에서 PTTYPE을 따로 확인해요.'; };

  for (const [id, title] of [['terminal', 'findmnt · 같은 파일시스템의 연결'], ['lac', 'LAC 마운트 표 · 같은 장치와 위치'], ['df', 'df · 같은 파일시스템과 위치']]) {
    $('evidenceFields').append(field(id, title, {yes: '확인함', no: '조회 후 찾지 못함'}, false));
  }
  $('observeDisk').onsubmit = event => {
    event.preventDefault();
    $('compareDisk').textContent = R.compare({same: $('same').value, terminal: $('terminal').value, lac: $('lac').value, df: $('df').value});
  };
  $('observeDisk').onchange = () => { $('compareDisk').textContent = ''; };
  Workbook.observations($('diskPairs'), R.rows, '각 행에서 같은 서버와 대상, 관찰 시점을 확인했나요?');
  function updateMount() {
    const values = R.mountPlan($('currentMount').value, $('configMount').value);
    $('mountResult').replaceChildren(...values.map(text => {
      const item = el('div', text);
      item.className = 'note';
      return item;
    }));
  }
  $('currentMount').onchange = $('configMount').onchange = updateMount;
  updateMount();
  Workbook.practice($('diskChecks'), [
    ['ptCheck', '디스크의 dos가 LAC에서 MBR로 보이면?', {same: '같은 테이블 방식', fs: '파일시스템이 변함'}, 'same',
      'FSTYPE과 PTTYPE을 구분해 보세요.', '같은 표 형식을 다르게 표시한 것입니다.'],
    ['lvCheck', 'PV에 LVM2_member가 보이면 어느 쪽을 더 볼까요?', {pv: 'PV에 표시된 종류만 사용', lv: 'LV의 FSTYPE과 경로'}, 'lv',
      '구성원 표시와 파일시스템은 다른 정보예요.', 'VG를 거쳐 실제 파일시스템이 있는 LV를 확인해요.'],
    ['swapCheck', '파일형 스왑이 df에 독립 항목으로 없으면?', {off: '꺼짐', type: 'swapon의 활성 목록 확인'}, 'type',
      'df는 파일 하나의 스왑 사용 상태를 보여 주지 않아요.', '사용 중인 파일은 스왑 탭과 swapon에서 확인합니다.'],
    ['sizeCheck', '폴더의 du보다 파일시스템의 df 사용량이 크면?', {range: '집계 범위를 먼저 비교', fault: '즉시 장애 판정'}, 'range',
      '폴더 밖 파일도 같은 공간을 쓸 수 있어요.', '수치 차이만으로 장애의 원인을 결정할 수 없어요.']
  ]);

  // Values below describe a teaching diagram, never a simulated terminal or an LAC response.
  function flow(data) {
    const steps = document.createElement('ol');
    steps.className = 'flow';
    function add(title, value) {
      const item = document.createElement('li');
      item.append(el('small', title), el('b', value));
      steps.append(item);
    }
    add('장치', 'disk');
    if (data.table) {
      add('파티션 테이블', data.table === 'dos' ? 'dos · MBR' : 'gpt · GPT');
      add('파티션', 'part');
    }
    if (data.layer === 'lv') add('논리 볼륨 관리', 'LVM · 물리 볼륨 → 볼륨 그룹 → 논리 볼륨');
    add('파일시스템', data.fs);
    add('마운트 위치', {yes: '수업 폴더', no: '연결 없음', unknown: '미확인'}[data.mount]);
    return steps;
  }
  const examples = {
    no: {layer: 'part', table: 'gpt', fs: 'ext4', mount: 'no', text: '이 파일시스템이 현재 연결되지 않았다면 df에는 용량이 나오지 않습니다. 데이터의 유무는 알 수 없어요.'},
    yes: {layer: 'part', table: 'gpt', fs: 'ext4', mount: 'yes', text: '상위 디스크 이름이 안 보여도 파티션의 파일시스템과 마운트 위치를 대조할 수 있어요.'},
    mbr: {layer: 'part', table: 'dos', fs: 'xfs', mount: 'yes', text: 'dos는 MBR 형식의 파티션 테이블입니다. 여기서 마운트한 파티션의 파일시스템은 xfs입니다.'},
    whole: {layer: 'whole', fs: 'xfs', mount: 'yes', text: '파티션을 거치지 않고 전체 장치에 파일시스템이 있을 수도 있어요.'},
    lv: {layer: 'lv', table: 'gpt', fs: 'ext4', mount: 'yes', text: 'LVM은 저장 공간을 묶어 나눕니다. 이 구성에서는 논리 볼륨이 파일시스템을 담습니다. 실제 장치 관계는 여러 갈래일 수 있어요.'}
  };
  $('example').onchange = () => {
    const item = examples[$('example').value];
    $('diagram').replaceChildren(flow(item));
    $('meaning').textContent = item.text;
  };
  $('example').onchange();

  function finding(q) {
    return {yes: 'findmnt에서 해당 파일시스템과 수업 폴더를 찾았습니다. df에도 같은 경로가 하위 장치 이름으로 보입니다.',
      no: '같은 시점과 환경에서 전체 마운트를 대조해 해당 파일시스템이 연결되지 않았음을 확인했습니다.',
      unknown: '장치 트리의 위치는 빈칸이고 현재 마운트 표를 읽지 못했습니다.'}[q.mount];
  }
  let question;
  const labels = {layer: '① 파일시스템이 있는 곳은?', mount: '② 현재 마운트는?', reason: '③ 상위 디스크 이름이 안 보이는 이유는?'};
  function next() {
    question = journal.next(question);
    $('diskTitle').textContent = '수업용 조건 · ' + question.id + (journal.seen(question.id) ? ' · 연습' : ' · 독립 확인');
    $('problem').replaceChildren(flow(question));
    $('finding').textContent = finding(question);
    $('questions').replaceChildren();
    for (const [name, choices] of Object.entries(R.options)) {
      $('questions').append(field(name, labels[name] || '④ ' + R.prompts[question.separate], choices));
    }
    $('feedback').replaceChildren();
  }
  function grade(reveal) {
    const result = journal.check(question.id, Object.fromEntries(new FormData($('diskAnswers'))), reveal);
    const pass = result.correct && !result.practice;
    $('diskTitle').textContent = '수업용 조건 · ' + question.id + (pass ? ' · 독립 확인 통과' : ' · 연습');
    const box = document.createElement('div');
    box.className = 'panel';
    box.append(el('small', '수업용 조건 · ' + question.id + ' · 개념 판정'));
    box.append(el('h3', reveal ? '해설을 본 조건은 연습으로 남아요.' : pass ? '개념 확인 완료!' :
      result.correct ? '연습 정답 · 독립 확인에는 새 조건이 필요해요.' : '아래 근거를 다시 찾아보세요. 이 문제는 이제 연습이에요.'));
    for (const [name, text] of Object.entries(result.hints)) {
      if (reveal || result.correct || result.wrong.includes(name)) box.append(el('p', text));
    }
    $('feedback').replaceChildren(box);
    $('feedback').focus();
    if (journal.exhausted()) $('another').textContent = '모든 조건을 봤어요 · 다음 복습';
  }
  $('diskAnswers').onsubmit = event => { event.preventDefault(); grade(false); };
  $('diskAnswers').onchange = () => {
    $('feedback').replaceChildren();
    if (journal.seen(question.id)) $('diskTitle').textContent = '수업용 조건 · ' + question.id + ' · 연습';
  };
  $('hint').onclick = () => grade(true);
  $('another').onclick = () => { next(); $('layer').focus(); };
})();
