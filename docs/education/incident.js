(function (root) {
  'use strict';
  const F = typeof module === 'undefined' ? root.Fieldwork : require('./fieldwork.js');
  const rows = [
    {id:'unit',cli:'ActiveState / SubState',gui:'서비스 상세 · 활성 상태',values:{running:'active/running',exited:'active/exited',dead:'inactive/dead',failed:'failed/failed'},hint:'같은 유닛과 시각을 확인하세요.'},
    {id:'main',cli:'MainPID와 ps',gui:'서비스 상세와 프로세스 목록',values:{match:'같은 양수 PID',other:'다른 PID'},hint:'다시 읽고 주 프로세스와 작업자를 구분하세요.'},
    {id:'listen',cli:'ss · 해당 TCP 소켓',gui:'수신 대기 포트',values:{yes:'LISTEN 행',no:'전체 조회에 해당 행 없음'},hint:'주소 계열, 바인드 주소, 포트와 시점을 맞추세요.'},
    {id:'owner',cli:'ss -p · 소유 프로세스',gui:'수신 대기 포트 · 프로세스',values:{same:'대상 PID 포함',other:'확인한 소유자가 다름'},guiValues:{dash:'소유자 미표시'},hint:'권한과 작업자 PID를 확인하세요. 미표시는 소유자 부재와 다릅니다.'}
  ];
  const fields = [
    ['scope','대상·위치·시점',{same:'같은 조건',mixed:'대상 또는 시각이 다름'}],
    ['listener','대상 프로세스의 수신',{yes:'같은 PID의 LISTEN',no:'완전한 조회에 소켓 없음',hidden:'소유 PID 미표시'}],
    ['http','기준 경로 / 문제 경로',{split:'200 / 404',both:'200 / 200',timeout:'두 요청 모두 시간 초과',missing:'요청 기록 없음'}]
  ];
  const scenes = [['① 경로 차이','same','yes','split'],['② 수신 없음','same','no','timeout'],
    ['③ 둘 다 응답','same','yes','both'],['④ 다른 시점','mixed','yes','both']];
  function evaluate(scope, listener, http) {
    const same = scope === 'same';
    const replied = ['split','both'].includes(http);
    const conflict = same && listener === 'no' && replied;
    const usable = same && !conflict;
    const a = !usable ? '보류' : listener === 'yes' || replied ? '반박' : listener === 'no' ? '지지' : '보류';
    const b = !usable || !replied ? '보류' : http === 'split' ? '지지' : '반박';
    const next = !same ? '대상과 시점부터 다시 맞추세요. 다른 조건을 한 사건으로 합치지 않습니다.'
      : conflict ? '수신 없음과 같은 대상의 직접 응답이 충돌합니다. 포트·시점·중계 여부를 다시 확인하세요.'
      : listener === 'no' ? '같은 유닛의 상태, PID와 바인드 범위를 읽으세요. 시간 초과만으로 중단 이유를 단정하지 않습니다.'
      : !replied ? '동일 위치에서 같은 두 경로를 요청한 승인된 기록을 찾으세요. 요청 결과가 없으면 경로 차이를 알 수 없습니다.'
      : http === 'split' ? '경로와 시각을 맞춰 접근 기록을 확인하세요. 404의 구체적인 원인은 아직 모릅니다.'
      : '이 두 관찰은 두 가설 모두와 맞지 않습니다. 신고 위치의 이름 해석과 요청 조건을 대조하세요.';
    const incomplete = fields.some((f,i)=>!Object.hasOwn(f[2],[scope,listener,http][i]));
    const hold = incomplete || a === '보류' || b === '보류';
    return {a,b,hold,steps:[conflict ? '근거 충돌' : same ? '같은 조건' : '비교 중단','A '+a,'B '+b],
      lines:[['A · 수신 중단',!usable ? '비교 보류' : a === '반박' ? '수신 행 또는 직접 응답이 있습니다.' : a === '지지' ? '완전한 조회에서 소켓을 찾지 못했습니다.' : '수신 근거가 부족합니다.'],
        ['B · 경로별 차이',b === '보류' ? '비교할 두 응답이 필요합니다.' : b === '지지' ? '200과 404가 예측과 같습니다.' : '두 경로 모두 200입니다.']],
      reason:(hold ? '미확인 판단은 보류합니다. ' : '') + next};
  }
  const practice = [
    ['responseCheck','①에서 404가 반박하는 가설은?',{a:'A · 모든 수신 중단',b:'B · 경로별 차이'},'a','응답을 보낸 쪽이 수신했는지 생각하세요.','지정한 프로그램의 직접 응답이므로 모든 수신이 멈춘 상황과 다릅니다.'],
    ['proofCheck','③이면 외부 신고도 해결됐나요?',{yes:'해결됨',no:'신고 위치는 미확인'},'no','어느 위치의 요청이었나요?','외부 신고와 같은 조건인지 확인해야 합니다.']
  ];
  const quiz = F.build('incident.report','C',
    {scope:'대상·시점·위치',socket:'소켓과 소유 관계',response:'실제 응답과 경로',name:'이름 해석의 출처',logs:'기록의 권한·보존·범위',state:'유닛과 프로세스',route:'목적지별 경로'},
    {align:'신고와 관찰 조건을 맞추기',owner:'소유 PID와 유닛 관계 다시 읽기',request:'같은 위치의 두 요청 기록 대조',names:'같은 위치의 시스템 이름 조회 대조',logs:'허용된 저널 구간과 필터 확인',unit:'유닛 상태와 ps 대조',route:'해당 목적지의 경로 선택 확인'},[
      ['C01','재시작 전에 원인을 서버 중단으로 확정할 수 있나요?', ['어제는 교실에서, 오늘은 다른 위치에서 봤습니다. 오늘의 요청 시각과 대상은 불명입니다.'],['hold','scope','align'],'위치와 시각, 실제 대상을 맞추기 전에는 원인을 결정할 수 없습니다.'],
      ['C02','문제 경로만 404라는 가설이 관찰과 일치하나요?', ['같은 서버와 시점의 직접 요청에서 기준과 문제 경로가 모두 404입니다.'],['no','response','request'],'기준 경로까지 404입니다. 두 경로의 차이를 설명하지 못합니다.'],
      ['C03','예상한 프로세스가 이 소켓을 소유하나요?', ['대상 PID를 확인했습니다. 같은 시점 ss의 해당 TCP LISTEN 소유 목록에 그 PID가 있습니다.'],['yes','socket','owner'],'소유 관계는 확인했지만 응답 내용은 별도입니다.'],
      ['C04','유닛이 active이므로 주 프로세스가 살아 있나요?', ['하위 상태는 exited이고 MainPID는 0입니다.'],['no','state','unit'],'활성 상태가 남아 있어도 현재 주 PID가 없습니다.'],
      ['C05','사용자도 같은 주소로 이름을 해석했나요?', ['관리 서버의 DNS 설정만 확인했습니다. 사용자 측 조회는 없습니다.'],['hold','name','names'],'다른 위치의 이름 조회를 대신할 수 없습니다.'],
      ['C06','어제 오류가 없었나요?', ['현재 부팅의 저널만 남아 있습니다. 오늘 부팅했습니다.'],['hold','logs','logs'],'어제의 기록은 현재 보존 범위 밖입니다.'],
      ['C07','신고 대상에 선택한 장치를 알 수 있나요?', ['두 장치에 주소가 있고 기본 경로 그림만 보았습니다. 목적지별 선택은 모릅니다.'],['hold','route','route'],'더 구체적인 경로가 있을 수 있습니다.'],
      ['C08','지정 프로그램이 전혀 응답하지 않았나요?', ['해당 프로그램에 직접 보낸 요청에서 HTTP 503을 받았습니다.'],['no','response','request'],'503도 HTTP 응답입니다. 기대한 성공과 구분하세요.'],
      ['C09','두 자료가 같은 순간을 가리키나요?', ['같은 날 15시 KST와 06시 UTC입니다.'],['yes','scope','align'],'9시간 차이를 보정하면 같은 시각입니다.'],
      ['C10','유닛의 주 프로세스가 관찰됐나요?', ['같은 서버에서 양수 MainPID 전후 값과 중간 ps의 PID와 명령이 일치했습니다.'],['yes','state','unit'],'프로세스는 보였습니다. 소켓과 HTTP 결과는 미확인입니다.'],
      ['C11','서비스가 해당 포트를 소유한다고 결론 내릴 수 있나요?', ['TCP LISTEN은 보입니다. 소유 PID는 권한 때문에 안 보입니다.'],['hold','socket','owner'],'대기 사실과 소유자는 서로 다른 근거입니다.'],
      ['C12','이 기록은 두 요청의 결과가 다르다는 가설을 지지하나요?', ['같은 위치와 시점, 같은 서버에서 기준 경로는 200이고 문제 경로는 403입니다.'],['yes','response','request'],'응답 차이는 관찰했습니다. 권한 설정이 유일한 원인이라고 확정하지 않습니다.']
    ]);
  function clock(ms) {
    const seconds = Math.max(0, Math.ceil(ms / 1000));
    return [Math.floor(seconds / 60),seconds % 60].map(n=>String(n).padStart(2,'0')).join(':');
  }
  function briefing() {
    const $ = id => document.getElementById(id);
    let timer = null, left = 180000, deadline;
    function stop() {
      clearInterval(timer);
      timer = null;
      $('timerToggle').textContent = left ? '계속하기' : '시간 종료';
      $('timerToggle').disabled = !left;
    }
    function tick() {
      left = Math.max(0, deadline - performance.now());
      $('clock').textContent = clock(left);
      if (!left) stop();
    }
    $('timerToggle').onclick = () => {
      if (timer !== null) { tick(); stop(); return; }
      deadline = performance.now()+left;
      $('timerToggle').textContent = '잠시 멈춤';
      timer = setInterval(tick, 200);
    };
    $('timerReset').onclick = () => {
      left = 180000;
      stop();
      $('timerToggle').textContent = '설명 시작';
      $('clock').textContent = clock(left);
    };
    document.querySelectorAll('[data-open]').forEach(b => b.addEventListener('click', () => {
      if (timer !== null && b.dataset.open !== 'talk') { tick(); stop(); }
    }));
    const labels = ['관찰표 · 대상과 시각 일치','반증 · 두 가설별 예측과 대조','다음 확인 · 읽기와 결과별 판단','3분 설명 · 근거와 한계 전달'];
    const choices = {yes:'충족',retry:'다시 설명'};
    labels.forEach((label,i) => $('rubric').append(root.Workbook.field('criterion'+i,label,choices,'미평가')));
    function update() {
      $('assessment').textContent = labels.map((label,i) => label.split(' · ')[0] + ' ' + (choices[$('criterion'+i).value] || '미평가')).join(' / ');
    }
    $('rubric').onchange = update;
    update();
  }
  const api = {...quiz,rows,fields,scenes,practice,evaluate,clock,scope:'서버·요청 위치·관찰 시각과 비교 대상이 같나요?'};
  if (typeof module !== 'undefined') module.exports = api;
  else { F.start(api); briefing(); }
})(globalThis);
