(function (root) {
  'use strict';
  const F = typeof module === 'undefined' ? root.Fieldwork : require('./fieldwork.js');
  const rows = [
    {id:'mapping',cli:'/etc/hosts · 비교할 이름',gui:'호스트 이름 탭 · 같은 이름',values:{ipv4:'IPv4 행',ipv6:'IPv6 행',both:'두 계열 모두'},hint:'주석은 제외하고 별칭과 계열을 확인하세요.'},
    {id:'resolver',cli:'/etc/resolv.conf · nameserver',gui:'DNS · 같은 순번의 nameserver',values:{loop:'루프백',other:'그 외 주소'},hint:'루프백은 로컬 스텁일 수 있습니다. 주소를 직접 대조하세요.'},
    {id:'link',cli:'resolvectl dns · 설정 범위',gui:'DNS · 같은 범위의 행',values:{global:'Global',device:'Link'},hint:'전체와 개별 링크 설정을 나누세요.'}
  ];
  const fields = [
    ['file','파일의 IPv4 매핑',{found:'주소 가',absent:'해당 이름 없음'}],
    ['reply','직접 DNS 질의 결과',{a:'NOERROR · A 가',b:'NOERROR · A 나',empty:'NOERROR · A 없음',nx:'NXDOMAIN',timeout:'시간 초과'}]
  ];
  const scenes = [['① 주소 차이','found','b'],['② 파일에 없음','absent','b'],['③ 이름 부재 응답','found','nx'],['④ 시간 초과','absent','timeout']];
  function evaluate(file, reply) {
    if (!Object.hasOwn(fields[0][2],file) || !Object.hasOwn(fields[1][2],reply)) {
      return {hold:true, steps:['자료 미확인'], lines:[], reason:'판단 보류 · 미확인과 파일에 이름 없음, 시간 초과를 구분하세요.'};
    }
    const fromFile = file === 'found';
    const status = {a:'주소 가',b:'주소 나',empty:'A 행 없음',nx:'이름 부재 응답',timeout:'응답 미확인'}[reply];
    const system = fromFile ? '주소 가' : status;
    const reason = {a:'같은 주소도 출처는 다를 수 있습니다.',b:fromFile ? '파일에서 먼저 찾았으므로 직접 물은 DNS와 결과가 다릅니다.' : '파일에서 찾지 못해 DNS 응답을 사용합니다.',
      empty:'NOERROR여도 A 레코드가 없을 수 있습니다. 이름 부재 응답과 구분하세요.',
      nx:'이 DNS가 해당 이름이 없다고 답했습니다. 다른 출처의 매핑까지 부정할 수 없습니다.',
      timeout:'기한 안에 응답을 확인하지 못했습니다. 이름 부재나 특정 장애를 단정할 수 없습니다.'}[reply];
    return {system, steps:['시스템 조회',fromFile ? 'files에서 종료' : 'files 이후 DNS',system],
      lines:[['시스템이 따르는 순서',fromFile ? '파일에서 찾음 · DNS 단계 생략' : '파일에 없음 · DNS 단계로 이동'],
        ['직접 DNS 질의',fields[1][2][reply] + ' · ' + status]], reason};
  }
  const practice = [
    ['pathCheck','①에서 시스템이 얻은 주소의 출처는?',{dns:'직접 DNS 질의',file:'파일 매핑'},'file','어디에서 처음 성공했는지 찾으세요.','files가 먼저 성공해 멈췄습니다.'],
    ['timeoutCheck','④에서 이름이 없다고 답했나요?',{yes:'그렇다',no:'확인할 수 없다'},'no','기한 내 답이 왔나요?','시간 초과는 응답 코드가 아닙니다.']
  ];
  const quiz = F.build('network.names','H',
    {order:'NSS 순서와 반환 조건',record:'레코드 종류와 답변 행',status:'응답 상태와 수신 여부',config:'설정과 실제 응답의 차이',scope:'대상·질문·시각',unique:'고유 주소 수'},
    {order:'hosts: 순서와 파일 매핑 확인',answer:'동일 질문의 응답 상태·답변 확인',scope:'대상과 시점을 맞춰 재조회',count:'getent 첫 열 중복 제거'},[
      ['H01','DNS를 거쳤다고 확정할 수 있나요?', ['getent가 주소를 반환했습니다. 조회 순서는 읽지 않았습니다.'],['hold','order','order'],'시스템 조회는 다른 출처에서 끝날 수 있습니다.'],
      ['H02','IPv4 답변 행이 있나요?', ['완전한 A 응답은 NOERROR입니다. 답변 영역에 행이 없습니다.'],['no','record','answer'],'응답 상태만으로 A 행을 만들 수 없습니다.'],
      ['H03','서버로부터 응답을 받았나요?', ['해당 질의의 응답 코드가 SERVFAIL입니다.'],['yes','status','answer'],'처리 실패도 받은 응답입니다. 이름 부재를 뜻하지 않습니다.'],
      ['H04','두 조회 결과의 차이를 같은 질문의 불일치로 볼 수 있나요?', ['한쪽은 어제 IPv6를, 다른 쪽은 오늘 IPv4를 물었습니다.'],['no','scope','scope'],'계열과 시점을 맞추세요.'],
      ['H05','등록한 DNS 서버가 지금 동작하나요?', ['LAC에 링크별 서버 주소만 표시됐습니다. 질의는 하지 않았습니다.'],['hold','config','answer'],'설정값은 응답 시험 결과가 아닙니다.'],
      ['H06','고유한 IPv4가 두 개인가요?', ['getent의 첫 열이 순서대로 가, 가, 나, 나입니다.'],['yes','unique','count'],'주소를 중복 없이 세면 두 개입니다.'],
      ['H07','이 조건에서 파일 조회까지 진행할까요?', ['이 예시는 DNS가 먼저입니다. 성공 시 반환합니다.','DNS에서 주소를 찾았습니다.'],['no','order','order'],'실제 설정에 지정된 순서와 반환 규칙을 읽습니다.'],
      ['H08','이름이 존재하지 않나요?', ['질의가 기한을 넘겼습니다. 응답 코드는 없습니다.'],['hold','status','answer'],'시간 초과를 NXDOMAIN으로 읽지 마세요.'],
      ['H09','이 질문에 이름 부재 응답이 왔나요?', ['확인한 응답 상태는 NXDOMAIN입니다.'],['yes','status','answer'],'해당 응답의 범위에 한정합니다.'],
      ['H10','IPv4 주소를 받았나요?', ['답변 행 전체에 AAAA 레코드만 있습니다.'],['no','record','answer'],'AAAA는 IPv6입니다. IPv4의 A와 구분하세요.'],
      ['H11','설정 화면만으로 응답을 입증했나요?', ['resolv.conf와 LAC의 nameserver 항목이 같습니다.'],['no','config','answer'],'설정이 맞아도 실제 질문과 답변을 읽어야 합니다.'],
      ['H12','같은 이름을 비교한 것이 확실한가요?', ['한쪽은 짧은 이름이고 다른 쪽은 완전한 이름입니다. 적용한 검색 접미사는 모릅니다.'],['hold','scope','scope'],'최종 질의 이름과 기록 시점을 맞추세요.']
    ]);
  const api = {...quiz,rows,fields,scenes,practice,evaluate,scope:'서버·시점과 비교하는 이름 또는 설정 행이 같나요?'};
  if (typeof module !== 'undefined') module.exports = api;
  else F.start(api);
})(globalThis);
