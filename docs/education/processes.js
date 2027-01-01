(function () {
  'use strict';
  const R = ProcessLesson, W = Workbook;
  const $ = id => document.getElementById(id);
  W.observations($('processPairs'), R.rows, '서버·시점·유닛과 소켓 대상을 맞췄나요?');
  W.practice($('httpCheck'), [
    ['webCheck', '파일을 만들기 전 무엇을 확인했나요?',
      {none: '응답이 전혀 없었다', received: '응답은 받았지만 기대한 코드는 달랐다', external: '외부 접근에 성공했다'}, 'received',
      'GET을 보낸 위치와 응답 코드에 주목하세요.', '로컬에서 받은 404는 그 요청의 HTTP 응답입니다.']
  ]);
  W.practice($('socketCheck'), [
    ['closedCheck', '3단계에서 아직 보이는 것은?', {pid: 'PID만', udp: 'PID와 UDP 소켓', both: '두 소켓 모두'}, 'udp',
      '3단계를 눌러 각 프로토콜을 확인하세요.', 'TCP를 닫아도 같은 번호의 UDP 소켓은 남아 있었습니다.'],
    ['pidCheck', '4단계에서 두 소켓이 모두 사라진 뒤 ps에 PID가 있었나요?', {yes: '있었음', no: '없었음'}, 'yes',
      '마지막 관찰의 ps 항목을 보세요.', '프로세스가 계속 존재해도 소켓은 닫을 수 있습니다.']
  ]);

  // Four observations made by tests/observe_processes.py. No response was requested after closure.
  const moments = [
    ['LISTEN', 'UNCONN', '404', '파일이 없는 시점에 요청을 보냈습니다. 서버에서 404를 받았습니다.'],
    ['LISTEN', 'UNCONN', '200', '실습 파일을 만든 뒤 같은 경로로 요청했습니다. 두 소켓의 상태는 이전과 같았습니다.'],
    ['대기 행 없음', 'UNCONN', '요청 미실시', 'TCP 소켓을 닫은 뒤 같은 번호의 UDP 소켓은 남아 있었습니다.'],
    ['대기 행 없음', '해당 행 없음', '요청 미실시', 'UDP도 닫았습니다. 제한한 주소와 번호를 다시 조회했을 때 두 행이 모두 사라졌습니다.']
  ];
  const controls = document.querySelectorAll('[data-moment]');
  function moment(i) {
    const [tcp, udp, status, note] = moments[i];
    const grid = W.element('div', null, 'facts snapshot-grid');
    for (const [key, value] of [['ps · 관찰 프로그램', '같은 PID 확인'], ['ss · TCP', tcp], ['ss · UDP', udp], ['curl · 로컬 GET', status]]) {
      const cell = W.element('div');
      cell.append(W.element('small', key), W.element('b', value));
      grid.append(cell);
    }
    $('reading').replaceChildren(grid, W.element('p', note, 'note'));
    controls.forEach(button => button.setAttribute('aria-pressed', String(Number(button.dataset.moment) === i)));
  }
  controls.forEach(button => { button.onclick = () => moment(Number(button.dataset.moment)); });
  moment(0);

  const fields = Object.keys(R.layers);
  const container = $('evidenceBoard');
  const scope = W.field('scope', '비교할 증거의 범위', {same: '같은 대상에서 가까운 시점에 읽음', different: '다른 서버·대상 또는 오래된 값'}, '미확인');
  container.append(scope);
  const results = fields.map(key => {
    const [title, items] = R.layers[key];
    const line = W.element('div', null, 'pair');
    const choices = Object.fromEntries(Object.entries(items).map(([id, entry]) => [id, entry[0]]));
    const result = W.element('div');
    result.setAttribute('role', 'status');
    line.append(W.field(key, title, {...choices, denied: '권한 부족'}, '미확인'), result);
    container.append(line);
    return result;
  });
  function decide() {
    const data = Object.fromEntries(['scope', ...fields].map(id => [id, $(id).value]));
    const verdicts = R.evaluate(data);
    verdicts.forEach(({state, text}, index) => {
      results[index].textContent = text;
      results[index].className = state === 'hold' ? 'attention' : 'note';
    });
    $('limit').textContent = '조건 해석 · ' + verdicts.filter(v => v.state === 'hold').length + '개 단계는 판단 보류입니다. 성공 여부와 확인 여부를 구분하세요.';
  }
  const presets = {
    listen: ['same', '', '', 'partial', '', ''],
    local: ['same', 'found', 'running', 'any', 'ok', ''],
    timeout: ['same', 'found', 'running', 'any', 'ok', 'timeout'],
    mismatch: ['different', 'found', 'running', 'loop', 'ok', 'success']
  };
  function preset(name) {
    ['scope', ...fields].forEach((id, i) => { $(id).value = presets[name][i]; });
    decide();
  }
  for (const b of document.querySelectorAll('[data-set]')) b.onclick = () => preset(b.dataset.set);
  container.onchange = decide;
  preset('listen');
  Cases.start(R);
})();
