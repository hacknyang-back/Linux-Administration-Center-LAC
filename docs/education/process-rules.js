(function (root) {
  'use strict';
  const cases = typeof module === 'undefined' ? root.Cases : require('./cases.js');

  const rows = [
    {id: 'pid', cli: 'ps · PID와 명령', gui: '프로세스 · PID와 명령',
      values: {present: '대상 행 확인', missing: '목록에서 못 찾음'},
      hint: '서버·시점·명령을 맞추고 종료 또는 PID 재사용 가능성을 확인하세요.'},
    {id: 'unit', cli: 'systemctl show · ActiveState/SubState', gui: '서비스 상세 · 활성 상태',
      values: {running: 'active/running', exited: 'active/exited', dead: 'inactive/dead', failed: 'failed/failed'},
      hint: '같은 유닛의 상세를 다시 열고 두 필드를 보세요. 전환 중에는 다시 확인하세요.'},
    {id: 'main', cli: 'MainPID ↔ 방금 본 PID', gui: '서비스 상세 · 주 PID ↔ 같은 PID',
      values: {same: '같은 양수', different: '다른 양수'}, guiValues: {dash: '— 표시'},
      hint: '주 PID가 0이거나 화면이 비면 일치를 단정할 수 없습니다. 자식과 cgroup도 보세요.'},
    {id: 'socket', cli: 'ss · 프로토콜과 상태', gui: '수신 대기 포트 · Proto와 상태',
      values: {tcp: 'TCP · LISTEN', udp: 'UDP · UNCONN'},
      hint: '같은 번호여도 TCP와 UDP를 나눠 보세요. 연결 탭과도 구분하세요.'},
    {id: 'bind', cli: 'ss · 로컬 주소의 범위', gui: '수신 대기 포트 · 로컬 주소 범위',
      values: {loop: '루프백', any: '와일드카드', local: '특정 비루프백 주소'},
      hint: '주소 계열과 주소를 직접 대조하세요. 범주 일치만으로 외부 도달은 모릅니다.'},
    {id: 'ownerPid', cli: 'ss -p · 소유 PID ↔ 대상 PID', gui: '수신 대기 포트 · 프로세스 ↔ 대상 PID',
      values: {same: '해당 PID 포함', different: '보이는 PID는 다름'}, guiValues: {dash: '— 표시'},
      hint: '소유 정보가 일부만 보이거나 작업자 프로세스가 담당할 수 있습니다.'}
  ];
  const layers = {
    process: ['① 프로세스 · ps', {
      found: ['PID와 명령 확인', '그 시점에 해당 프로세스가 보였습니다. 요청에 응답하는지는 따로 확인하세요.'],
      absent: ['행을 찾지 못함', '현재 목록에서는 찾지 못했습니다. PID, 조회 범위, 종료 시점을 확인하세요.']
    }],
    service: ['② 서비스 · systemctl show', {
      running: ['active/running', '유닛은 실행 중입니다. 예상 포트와 응답까지 확인한 것은 아닙니다.'],
      exited: ['active/exited', '활성으로 남은 유닛입니다. 계속 실행 중인 주 프로세스가 있는지 따로 보세요.'],
      failed: ['failed', '유닛이 실패 상태입니다. 실패 원인과 소켓 소유자는 별도 근거가 필요합니다.'],
      inactive: ['inactive/dead', '현재 비활성입니다. 중지 이유와 다른 유닛의 소켓은 확인되지 않았습니다.']
    }],
    listener: ['③ 소켓 · ss', {
      loop: ['루프백 TCP LISTEN', '이 호스트 안에서만 해당 소켓에 직접 연결할 수 있습니다. 중계 경로는 별도입니다.'],
      any: ['와일드카드 TCP LISTEN', '해당 주소 계열에서 폭넓게 대기합니다. 경로와 방화벽 통과는 미확인입니다.'],
      udp: ['UDP UNCONN만 관찰', 'UDP 소켓을 관찰했습니다. TCP 수신 대기와 애플리케이션 응답의 근거는 부족합니다.'],
      partial: ['TCP LISTEN · 소유자 미표시', '대기는 확인했습니다. 이 프로세스가 소유한다고 단정할 수 없습니다.'],
      connected: ['ESTAB 연결 행만 확인', '이미 맺어진 연결입니다. 새 연결을 받을 소켓은 수신 대기 포트에서 보세요.']
    }],
    http: ['④ 로컬 · 같은 경로에 GET', {
      ok: ['예상한 HTTP 200', '해당 로컬 요청에서 예상 코드를 받았습니다. 본문과 다른 경로는 별도입니다.'],
      missing: ['예상 200 · 실제 404', 'HTTP 응답은 받았지만 기대한 200은 아닙니다. 요청 경로와 제공 대상을 확인하세요.'],
      timeout: ['제한 시간 내 응답 없음', '제한 시간 내 응답을 확인하지 못했습니다. 원인을 하나로 정할 수 없습니다.']
    }],
    outside: ['⑤ 외부 · 승인된 별도 위치의 관찰', {
      success: ['해당 위치에서 예상 응답 확인', '이 위치·경로·시점에서는 예상한 응답을 받았습니다. 다른 사용자의 접근은 별도입니다.'],
      timeout: ['해당 위치에서 시간 초과', '그 요청은 시간 안에 끝나지 않았습니다. 경로, 정책, 응답 지연 등을 구분해야 합니다.']
    }]
  };
  function evaluate(data) {
    const hold = text => ({state: 'hold', text});
    return Object.keys(layers).map(key => {
      if (data?.scope !== 'same') return hold('대상이나 시점이 다르거나 불분명합니다. 같은 조건으로 다시 관찰하세요.');
      const value = data[key], options = layers[key][1];
      if (value === 'denied') return hold('권한 부족 · 보이지 않는 값을 추정하지 마세요.');
      if (typeof value !== 'string' || !Object.hasOwn(options, value)) {
        return hold(key === 'outside' ? '외부 접근성 미확인 · 로컬 결과로 방화벽이나 외부 접속을 판정하지 않습니다.' : '미확인 · 이 단계의 직접 근거가 필요합니다.');
      }
      return {state: 'observed', text: options[value][1]};
    });
  }
  const axes = {
    conclusion: {label: '① 질문에 대한 판단은?', hint: '직접 관찰한 범위만 선택하세요.',
      choices: {yes: '예 · 관찰로 확인됨', no: '아니요 · 관찰과 다름', hold: '판단 보류 · 근거 부족'}},
    evidence: {label: '② 판단을 가르는 근거는?', hint: '서로 다른 관찰이 무엇을 말하는지 구별하세요.',
      choices: {process: 'PID와 명령', service: '유닛의 두 상태와 주 PID', owner: '소켓 소유자와 유닛의 관계',
        protocol: '프로토콜과 소켓 상태', http: 'HTTP 응답과 예상 코드', outside: '외부 관찰의 위치와 범위', scope: '대상 또는 시점 불일치'}},
    followup: {label: '③ 이 판단을 뒷받침하거나 보완할 자료는?', hint: '묻는 대상에 가장 가까운 자료를 찾으세요.',
      choices: {ps: '해당 시점의 ps와 명령', unit: '같은 유닛의 systemctl show', owners: 'ss -p의 소유 PID와 cgroup',
        listen: '해당 프로토콜의 수신 대기 표', request: '동일한 로컬 요청의 HTTP 상태 코드',
        external: '승인된 외부 위치에서 해당 경로로 요청한 기록', refresh: '동일 서버에서 같은 시점에 다시 읽은 자료'}}
  };
  const items = [
    ['T01', '이 시점에 대상 프로세스가 보였나요?', ['ps에 지정한 PID와 명령이 함께 나타났습니다.', '유닛 상태와 포트는 확인하지 않았습니다.'], ['yes', 'process', 'ps'],
      '프로세스 목록으로 관찰 당시의 존재를 확인할 수 있습니다. 서비스와 포트는 별도로 봅니다.'],
    ['T02', '로컬 GET이 기대한 HTTP 200을 돌려줬나요?', ['대상 TCP 포트는 LISTEN입니다.', '아직 요청을 보낸 적이 없습니다.'], ['hold', 'http', 'request'],
      '연결을 받는 단계와 HTTP 요청을 처리하는 단계는 다릅니다.'],
    ['T03', '이 상태 확인 경로에서 기대한 HTTP 204를 받았나요?', ['이 경로는 성공 시 HTTP 204를 돌려주기로 정했습니다.', '이번 로컬 요청의 응답 코드는 200이었습니다.'], ['no', 'http', 'request'],
      'HTTP 200을 받았어도 이 경로가 약속한 204와 다릅니다. 어떤 코드를 예상했는지 먼저 확인하세요.'],
    ['T04', '다른 PC에서도 같은 웹 경로를 사용할 수 있다고 확인됐나요?', ['와일드카드 TCP 대기와 로컬 HTTP 200을 확인했습니다.', '다른 위치에서 시도한 기록은 없습니다.'], ['hold', 'outside', 'external'],
      '로컬 요청은 외부 경로를 거치지 않습니다. 다른 위치의 접근 기록이 필요합니다.'],
    ['T05', '지정한 서비스가 이 소켓을 소유했나요?', ['TCP LISTEN 행은 보입니다.', '소유 PID는 표시되지 않았고 프로세스 정보가 일부만 보인다는 안내가 있습니다.'], ['hold', 'owner', 'owners'],
      '표시되지 않은 소유자를 추측할 수 없습니다. 허용된 범위에서 소유 PID와 유닛 소속을 대조하세요.'],
    ['T06', '이 유닛에 현재 주 PID가 지정되어 있나요?', ['상세에서 active/exited를 확인했습니다.', '같은 시점의 MainPID 값은 0입니다.'], ['no', 'service', 'unit'],
      'MainPID가 0이면 현재 주 PID가 없습니다. 이것만으로 작업 실패를 뜻하지 않습니다.'],
    ['T07', '표시된 이 행 자체가 TCP 수신 대기 행인가요?', ['연결 탭의 한 행을 확인했습니다.', '그 행의 상태는 ESTAB입니다.'], ['no', 'protocol', 'listen'],
      '이미 맺어진 연결과 수신 대기는 구분합니다. LISTEN이 따로 있는지 보세요.'],
    ['T08', '같은 포트 번호에 TCP 대기도 있나요?', ['UDP UNCONN 행을 한 개 읽었습니다.', 'TCP 표는 아직 읽지 못했습니다.'], ['hold', 'protocol', 'listen'],
      'UDP와 TCP는 포트 번호가 같아도 별개의 소켓입니다.'],
    ['T09', '외부 사용자가 지금 같은 요청을 하면 반드시 시간 초과가 날까요?', ['서버 안의 로컬 GET 한 번이 시간 초과였습니다.', '외부 요청 기록은 없습니다.'], ['hold', 'outside', 'external'],
      '실패한 한 번의 로컬 관찰로 다른 경로의 결과나 방화벽 상태를 확정할 수 없습니다.'],
    ['T10', '두 기록으로 지금 같은 서비스와 소켓을 보고 있다고 판단할 수 있나요?', ['어제 서버 가에서 유닛의 PID를 읽었습니다.', '오늘 서버 나에서 같은 번호의 소켓 소유 PID를 봤습니다.'], ['hold', 'scope', 'refresh'],
      '서버가 다르고 시점도 다릅니다. PID는 다시 쓰일 수 있습니다.'],
    ['T11', '승인된 그 PC에서 그 시점에 요청한 경로의 예상 응답을 받았나요?', ['해당 PC의 관찰 기록에서 요청 대상과 경로가 일치합니다.', '예상한 상태 코드와 본문을 모두 확인했습니다.'], ['yes', 'outside', 'external'],
      '결론을 이 위치와 경로, 관찰 시점에 한정하면 됩니다. 다른 위치로 확대하지 않습니다.'],
    ['T12', '이 소켓이 같은 서비스의 작업자 프로세스 소유인가요?', ['소켓 소유 PID가 주 PID와 다릅니다.', '해당 프로세스의 유닛 소속은 아직 읽지 않았습니다.'], ['hold', 'owner', 'owners'],
      '주 PID만 비교하면 자식이나 작업자를 놓칠 수 있습니다. 소유 프로세스의 cgroup과 유닛을 대조하세요.']
  ];
  const api = {...cases.build('lac.processes.evidence', 'T', 12, axes, items), rows, layers, evaluate};
  if (typeof module !== 'undefined') module.exports = api;
  else root.ProcessLesson = api;
})(globalThis);
