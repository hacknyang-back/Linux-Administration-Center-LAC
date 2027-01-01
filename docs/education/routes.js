(function (root) {
  'use strict';
  const F = typeof module === 'undefined' ? root.Fieldwork : require('./fieldwork.js');
  const rows = [
    {id:'dest', cli:'ip route show · 목적지', gui:'IPv4 · 목적지', values:{all:'default', net:'네트워크', host:'단일 호스트'}, hint:'같은 주소 계열과 접두부 길이를 확인하세요.'},
    {id:'device', cli:'dev와 선택한 장치', gui:'장치 열과 선택한 장치', values:{same:'같은 장치', other:'다른 장치'}, hint:'장치만 같으면 다른 경로도 일치할 수 있습니다.'},
    {id:'hop', cli:'via · 다음 홉', gui:'게이트웨이', values:{via:'경유 주소 확인', direct:'직접 연결 확인'}, guiValues:{dash:'—만 보임'}, hint:'직접 연결인지 확인하세요. —만으로 판단하지 마세요.'},
    {id:'cost', cli:'두 후보의 metric', gui:'metric 열', values:{lower:'첫 후보가 낮음', equal:'같은 값', higher:'두 번째가 낮음'}, hint:'두 후보의 목적지와 접두부 길이, 숫자를 확인하세요.'},
    {id:'source', cli:'후보의 src', gui:'src 열', values:{present:'선호 주소 표시', absent:'표시 없음'}, hint:'표시 여부와 get에서 선택한 출발 주소는 별개입니다.'}
  ];
  const fields = [
    ['target','목적지',{inside:'192.0.2.17',outside:'198.51.100.9'}],
    ['entries','구체적 후보',{none:'없음',one:'나 · /24, metric 80',two:'나와 다 · /24, 80과 30'}],
    ['fallback','기본 후보 가',{on:'default · metric 5',off:'없음'}]
  ];
  const scenes = [['① 긴 접두부','inside','one','on'],['② 다른 목적지','outside','one','on'],
    ['③ 같은 길이','inside','two','on'],['④ 일치 없음','outside','two','off']];
  function evaluate(target, entries, fallback) {
    const data = [target, entries, fallback];
    if (fields.some((f,i) => !Object.hasOwn(f[2], data[i]))) return {steps:['후보 미확인'],lines:[],reason:'판단 보류 · 목적지와 두 후보 조건을 모두 확인하세요.',hold:true};
    const candidates = [];
    if (fallback === 'on') candidates.push(['가',0,5]);
    if (entries !== 'none') candidates.push(['나',24,80]);
    if (entries === 'two') candidates.push(['다',24,30]);
    const matches = candidates.filter(([,bits]) => !bits || target === 'inside').sort((a,b) => b[1]-a[1] || a[2]-b[2]);
    const best = matches[0];
    const lines = candidates.map(row => [row[0] + ' · ' + (row[1] ? '192.0.2.0/24' : 'default') + ' · metric ' + row[2],
      row === best ? '선택' : !matches.includes(row) ? '목적지 불일치' : row[1] < best[1] ? '접두부가 짧음' : 'metric이 큼']);
    return {winner:best?.[0] || null, steps:[fields[0][2][target], '일치 ' + matches.length + '개', best ? '장치 ' + best[0] : '후보 없음'], lines,
      reason:!best ? '이 표에서는 일치하는 후보가 없습니다. 실제 서버에서는 정책과 다른 표를 확인해야 합니다.'
        : best[0] === '가' ? '더 구체적인 일치가 없어 기본 경로로 선택합니다. 도달 여부는 미확인입니다.'
        : best[0] === '다' ? '같은 /24 중 metric 30이 80보다 낮습니다.' : '일치하는 /24를 선택합니다. 이보다 접두부가 짧은 후보는 metric이 낮아도 우선하지 않습니다.'};
  }
  const practice = [
    ['first','③에서 다를 선택한 이유는?',{default:'기본 경로라서',metric:'같은 /24 중 metric이 낮아서'},'metric','같은 길이의 후보부터 찾으세요.','긴 접두부를 고른 뒤 metric을 비교합니다.'],
    ['second','경로가 나오면 웹 응답도 확인됐나요?',{yes:'확인됨',no:'미확인'},'no','get이 실제로 요청을 보냈는지 생각하세요.','커널의 선택만 읽었습니다.']
  ];
  const quiz = F.build('network.routes','R',
    {prefix:'일치하는 접두부 길이',metric:'같은 길이에서의 metric',get:'목적지별 선택 결과',via:'직접 연결과 다음 홉',src:'선택한 출발 주소',scope:'대상·시점·조회 범위',reach:'실제 응답의 증거'},
    {table:'동일 표의 후보와 접두부 비교',cost:'같은 목적지의 metric 대조',get:'같은 서버에서 ip route get 재조회',hop:'선택 행의 dev와 via 확인',src:'선택 행의 src 확인',response:'승인된 동일 요청의 응답 기록 확인'},[
      ['R01','가를 선택하나요?', ['같은 표의 일반 경로 두 개가 일치합니다.','가 /16 metric 1, 나 /28 metric 90입니다.'],['no','prefix','table'],'/28이 더 구체적입니다. 길이가 다른 두 경로를 metric부터 비교하지 마세요.'],
      ['R02','두 후보 중 가가 우선인가요?', ['같은 표·같은 /26의 일반 경로이며 가의 metric은 10, 나는 50입니다.'],['yes','metric','cost'],'동일한 길이의 일치 경로라서 낮은 10이 우선입니다.'],
      ['R03','장치 나로 나갈까요?', ['장치 나에 IPv4가 있습니다. 목적지별 조회는 하지 않았습니다.'],['hold','get','get'],'주소 보유만으로 선택 장치를 알 수 없습니다.'],
      ['R04','다음 홉을 명시한 경로인가요?', ['목적지에 대한 직접 연결 행 전체에서 dev만 있고 via가 없습니다.'],['no','via','hop'],'직접 연결에는 별도 경유 주소가 필요하지 않을 수 있습니다.'],
      ['R05','출발 주소가 결정됐나요?', ['대상에 대한 get이 성공했고 src가 표시됐습니다. 표의 src 열은 비었습니다.'],['yes','src','src'],'표의 선호 주소와 이번에 선택된 주소는 다릅니다.'],
      ['R06','서비스가 응답했나요?', ['경유 장치와 게이트웨이가 보였습니다. 요청 결과는 없습니다.'],['hold','reach','response'],'경로 조회는 서비스 응답 시험이 아닙니다.'],
      ['R07','오늘도 같은 경로인가요?', ['어제 관찰한 장치와 오늘 다른 서버의 장치 이름이 같습니다.'],['hold','scope','get'],'같은 서버와 시점, 목적지를 맞추세요.'],
      ['R08','더 긴 /32를 선택하나요?', ['같은 표의 일반 경로 중 /32는 다른 목적지입니다. /20만 일치합니다.'],['no','prefix','table'],'먼저 목적지가 일치해야 합니다.'],
      ['R09','이번 조회에서 장치 다가 선택됐나요?', ['기본 후보는 가입니다. 같은 서버의 목적지별 get에는 dev 다가 표시됐습니다.'],['yes','get','get'],'기본 그림보다 해당 목적지의 선택 결과를 보세요.'],
      ['R10','경유 주소를 확인했나요?', ['완전한 선택 행에 via와 dev가 모두 있습니다.'],['yes','via','hop'],'via는 다음 홉입니다. 응답 여부까지 알려 주지는 않습니다.'],
      ['R11','실제 출발 주소를 확정할 수 있나요?', ['카드에 주소 두 개가 있습니다. get의 src는 읽지 못했습니다.'],['hold','src','src'],'목록 순서로 고르지 않습니다.'],
      ['R12','기본 경로만 사용하나요?', ['동일 표에서 목적지에 일치하는 일반 /12와 default가 있습니다.'],['no','prefix','table'],'일치하는 /12가 /0보다 구체적입니다.']
    ]);
  const api = {...quiz, rows, fields, scenes, practice, evaluate, scope:'같은 서버·시점·주소 계열의 같은 후보인가요?'};
  if (typeof module !== 'undefined') module.exports = api;
  else F.start(api);
})(globalThis);
