(function (root) {
  'use strict';
  const cases = typeof module === 'undefined' ? root.Cases : require('./cases.js');
  const counts = {none: '해당 행 없음', one: '1개', many: '2개 이상'};
  const address = (id, family, label) => ({
    id, cli: 'ip addr · ' + family, gui: label + ' 목록', values: counts,
    guiValues: {dash: '— 표시', one: '1개', many: '2개 이상'},
    hint: '같은 인터페이스에서 ' + family + ' 행을 전부 읽고 주소와 접두부 길이도 직접 대조하세요.'
  });
  const rows = [
    {id: 'device', cli: 'ip link · 이름', gui: '인터페이스 카드 제목',
      values: {found: '해당 이름 확인', absent: '전체 목록에 없음'},
      hint: '대상 서버와 네트워크 네임스페이스, 조회 성공 여부를 확인하세요.'},
    {id: 'admin', cli: 'ip link · 전체 플래그', values: {up: 'UP 포함', down: 'UP 없음'},
      hint: '관리 활성은 꺾쇠 안의 독립된 UP으로 확인합니다. LOWER_UP과 구분하세요.',
      meaning: {up: '관리상 켜짐', down: '관리상 꺼짐'}},
    {id: 'carrier', cli: 'ip link · 유선 링크 신호',
      values: {lower: '물리 유선 · LOWER_UP', lost: '물리 유선 · NO-CARRIER', virtual: '가상 장치 또는 lo'},
      hint: '장치 종류와 플래그를 확인하세요. 상태 배지만으로 케이블 상태를 알 수 없습니다.',
      meaning: {lower: '드라이버가 신호를 감지함', lost: '신호 감지 안 됨 · 원인 미확인', virtual: '물리 케이블 판단 제외'}},
    {id: 'oper', cli: 'ip -br addr · 두 번째 열', gui: '이름 옆 상태 배지',
      values: {UP: 'UP', DOWN: 'DOWN', UNKNOWN: 'UNKNOWN', DORMANT: 'DORMANT', LOWERLAYERDOWN: 'LOWERLAYERDOWN'},
      hint: 'ip link의 state와 배지를 대조하세요. UNKNOWN은 실제로 읽은 상태값입니다.'},
    address('v4', 'inet', 'IPv4'), address('v6', 'inet6', 'IPv6')
  ];

  // The UI dash does not distinguish a missing source from a verified empty family.
  function compare(data) {
    const hold = text => ({kind: 'hold', text});
    const known = (options, value) => typeof value === 'string' && Object.hasOwn(options, value);
    return rows.map(row => {
      const left = data[row.id + 'Cli'], right = data[row.id + 'Gui'];
      if (row.id !== 'device' && data.deviceCli !== 'found') return hold('먼저 명령에서 대상 행을 확인하세요.');
      if (!known(row.values, left)) return hold('판단 보류 · ' + row.hint);
      if (!row.gui) return {kind: 'cli', text: '터미널만 · ' + row.meaning[left]};
      const cli = row.values[left];
      const pending = reason => hold('명령 · ' + cli + ' / ' + reason);
      if (data.target !== 'same') return pending('비교 중단 · 같은 서버와 인터페이스인지 확인하세요.');
      if (data.period !== 'fresh') return pending(data.period === 'old' ? '시점 차이 · 양쪽을 새로 읽으세요.' : '관찰 시점 미확인');
      if (row.id !== 'device' && data.deviceGui !== 'found') return pending('LAC에서 같은 카드를 먼저 찾으세요.');
      if (!known(row.guiValues || row.values, right)) return pending('판단 보류 · ' + row.hint);
      if (right === 'dash') return pending('LAC의 —만으로 주소 부재를 확정하지 마세요. ' + row.hint);
      if (left !== right) return {kind: 'different', text: '입력 차이 · ' + row.hint};
      if (left === 'absent') return hold('양쪽 목록에서 찾지 못했습니다. 조회 범위 밖의 장치까지 판단할 수 없습니다.');
      return {kind: 'match', text: '입력한 범주 일치 · ' + row.values[left]};
    });
  }

  const axes = {
    conclusion: {label: '① 질문에 대한 결론', choices: {yes: '그렇다', no: '그렇지 않다', hold: '근거가 부족하다'},
      hint: '질문에 필요한 값을 실제로 읽었는지 확인하세요.'},
    basis: {label: '② 핵심 근거 또는 부족한 근거', choices: {
      name: '장치 이름과 조회 범위', admin: '관리 플래그 UP', carrier: '장치 종류와 링크 신호',
      state: '운용 상태와 배지', family: '주소 계열별 행', time: '대상과 관찰 시점', source: '화면의 데이터 출처'},
      hint: '다른 상태로 대신할 수 없는 근거를 고르세요.'},
    followup: {label: '③ 같은 판단을 다시 확인할 방법', choices: {
      link: 'ip link 전체 행과 플래그 읽기', addr: 'ip addr에서 같은 이름 아래의 주소 행 읽기',
      badge: 'ip -br addr 두 번째 열과 배지 대조', refresh: '대상과 시점을 맞춰 양쪽 다시 읽기',
      card: '네트워크의 인터페이스 카드와 ip addr 대조'},
      hint: '해당 값을 직접 보여 주는 조회를 선택하세요.'}
  };
  const items = [
    ['N01', '이 장치는 관리상 켜져 있나요?', ['인증을 기다리는 유선 장치에 UP, LOWER_UP, DORMANT 플래그가 있습니다.', '운용 상태는 DORMANT입니다.'],
      ['yes', 'admin', 'link'], 'UP은 사용하도록 켰다는 뜻입니다. 인증을 기다리는 동안 운용 상태가 DORMANT여도 관리상 켜져 있습니다.'],
    ['N02', '이 인터페이스에 IPv4 주소가 할당됐나요?', ['운용 상태는 UP입니다.', 'ip addr에서 대상 전체를 읽었습니다. inet6 두 줄만 있습니다.'],
      ['no', 'family', 'addr'], '두 줄 모두 IPv6입니다. IPv4는 같은 이름 아래의 inet 행으로 확인합니다.'],
    ['N03', '드라이버가 유선 링크 신호를 감지했나요?', ['물리 유선 장치에 UP과 LOWER_UP이 있습니다.', '주소는 조회하지 않았습니다.'],
      ['yes', 'carrier', 'link'], 'LOWER_UP이 하위 링크의 신호를 알려 줍니다. IP 할당이나 통신 성공까지 보장하지 않습니다.'],
    ['N04', '지금도 이 장치의 운용 상태가 UP인가요?', ['어제 저장한 LAC 화면에 UP이 있습니다.', '오늘은 다른 서버에서 같은 이름을 찾았습니다.'],
      ['hold', 'time', 'refresh'], '장치 이름은 서버마다 반복될 수 있습니다. 같은 대상의 최신 두 값을 대조하세요.'],
    ['N05', '이 장치가 현재 목록에 있나요?', ['이 서버에서 ip link 조회에 성공했습니다.', '대상 이름의 행에 state DOWN이 있습니다.'],
      ['yes', 'name', 'link'], '해당 이름의 행을 읽었습니다. DOWN은 존재하는 장치의 운용 상태입니다.'],
    ['N06', '상태 배지와 명령이 같은 운용 상태를 나타내나요?', ['같은 대상에서 방금 읽었습니다.', 'ip -br addr 두 번째 열은 UNKNOWN, LAC의 상태 배지도 UNKNOWN입니다.'],
      ['yes', 'state', 'badge'], 'UNKNOWN이라는 값이 양쪽에서 일치합니다. 장애나 주소 부재를 뜻하지 않습니다.'],
    ['N07', '등록 화면에 나온 주소가 지금 이 장치에 할당됐나요?', ['토폴로지의 역할 기반 보기에서 등록 서버 주소만 봤습니다.', '커널 주소 목록은 아직 읽지 않았습니다.'],
      ['hold', 'source', 'card'], '등록 정보는 현재 인터페이스의 주소 목록을 대신할 수 없습니다.'],
    ['N08', '관리상 활성화된 장치인가요?', ['ip link의 전체 플래그는 BROADCAST, MULTICAST입니다.', '저장된 연결 프로필은 있습니다.'],
      ['no', 'admin', 'link'], '전체 플래그에 UP이 없습니다. 프로필이 남아 있어도 관리 활성은 별도로 확인합니다.'],
    ['N09', '이 서버의 물리 케이블에 신호가 있나요?', ['가상 머신 안에서 가상 어댑터에 LOWER_UP이 보입니다.', '물리 호스트 정보는 없습니다.'],
      ['hold', 'carrier', 'link'], '게스트의 가상 링크만 보입니다. 물리 호스트 확인은 승인된 환경에서 해당 유선 장치를 대상으로 합니다.'],
    ['N10', '이 인터페이스에는 IPv4 주소가 정확히 하나인가요?', ['같은 장치 아래 서로 다른 inet 두 줄과 inet6 한 줄을 읽었습니다.'],
      ['no', 'family', 'addr'], '한 인터페이스가 IPv4 주소를 여러 개 가질 수 있습니다. 이 경우 IPv4는 두 개입니다.'],
    ['N11', '이 서버의 두 번째 유선 장치에 IPv4 주소가 있나요?', ['실시간 토폴로지에서 서비스와 LISTEN 포트만 봤습니다.', '인터페이스 이름과 주소의 대응은 확인하지 않았습니다.'],
      ['hold', 'source', 'card'], '서비스 소켓만으로 장치 주소 목록을 복원할 수 없습니다. 카드와 주소 목록을 대조하고 실제 사용 여부는 별도로 남기세요.'],
    ['N12', '이 장치에 IPv6 주소가 없나요?', ['LAC IPv6 칸에 —가 보입니다.', 'ip addr는 조회에 실패했습니다.'],
      ['hold', 'family', 'addr'], '읽기 실패와 정상 조회한 빈 목록을 구분하세요. 대상 행을 온전히 읽은 뒤 inet6를 확인합니다.']
  ];
  const api = {...cases.build('lac.network.interfaces', 'N', 12, axes, items), rows, compare};
  if (typeof module !== 'undefined') module.exports = api;
  else root.NetworkLesson = api;
})(globalThis);
