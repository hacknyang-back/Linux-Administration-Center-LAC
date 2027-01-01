(function (root) {
  'use strict';
  const F = typeof module === 'undefined' ? root.Fieldwork : require('./fieldwork.js');
  const rows = [
    {id:'unit',cli:'-u · 유닛 조건',gui:'서비스(유닛)',values:{one:'지정한 유닛',all:'전체'},hint:'서버와 유닛 이름을 다시 맞추세요.'},
    {id:'boot',cli:'-b · 부팅 필터',gui:'현재 부팅',values:{current:'현재로 한정',all:'부팅 제한 없음'},hint:'이전 부팅이 남았는지 확인하세요.'},
    {id:'limit',cli:'-n · 최대 행 수',gui:'줄 수',values:{small:'100',large:'300'},hint:'일치한 전체 수와 표시 한도를 구분하세요.'},
    {id:'visible',cli:'경고 없이 성공한 조회',gui:'저널 표 · 적용 후',values:{some:'행 보임',none:'보이는 행 없음'},hint:'권한·보존 범위·검색 조건을 확인하세요. 오류는 빈 결과가 아닙니다.'}
  ];
  const fields = [
    ['source','자료와 대상',{web:'가 · 웹 유닛 저널',other:'나 · 웹 유닛 저널',audit:'가 · LAC 감사 이력'}],
    ['windowFilter','시간 구간',{kst:'1월 2일 01–02시 KST',utc:'1월 1일 16–17시 UTC',wrong:'1월 2일 01–02시 UTC'}],
    ['access','조회 조건',{full:'보존됨 · 열람 가능',boot:'현재 부팅만',denied:'권한 부족',expired:'보존 기간 밖',priority:'오류 이상만'}]
  ];
  const scenes = [['① 시각 일치','web','kst','full'],['② 시간대 착오','web','wrong','full'],
    ['③ 열람 제한','web','utc','denied'],['④ 다른 출처','audit','kst','full']];
  function evaluate(source, period, access) {
    const args = [source, period, access];
    if (fields.some((f,i)=>!Object.hasOwn(f[2],args[i]))) {
      return {hold:true,steps:['조회 범위 미확인'],lines:[],reason:'판단 보류 · 확인하지 못한 조건이 있습니다.'};
    }
    const lines = [['사건 · 시간대 환산','1월 2일 01시 10분 KST = 1월 1일 16시 10분 UTC'],
      ['선택 구간 · UTC',period === 'wrong' ? '1월 2일 01–02시 · 사건 제외' : '1월 1일 16–17시 · 사건 포함']];
    let result = '경고 1건', reason = '같은 시각의 같은 저널 기록입니다. 시간대 표기를 바꿔도 같은 순간일 수 있습니다.';
    if (source !== 'web') {
      result = source === 'audit' ? '출처 다름' : '대상 다름';
      reason = source === 'audit' ? 'LAC 작업 이력으로 서비스 자체의 경고를 판정할 수 없습니다. 저널 조건은 감사 화면에 적용되지 않습니다.'
        : '서버가 다릅니다. 같은 유닛 이름으로 대상을 대신할 수 없습니다.';
    } else if (access === 'denied' || access === 'expired') {
      result = '판단 보류';
      reason = access === 'denied' ? '권한이 부족합니다. 읽지 못한 결과를 0건으로 세지 마세요.' : '그 시점이 보존 범위 밖입니다. 기록이 없었다고 단정하지 마세요.';
    } else if (period === 'wrong' || access !== 'full') {
      result = '조건에서 제외';
      reason = '시간 구간과 필터를 다시 맞추세요. 현재 보이는 행이 없어도 사건은 발생했습니다.';
    }
    lines.push(['자료와 필터',source === 'audit' ? '감사 이력 · 저널 필터 해당 없음' : fields[2][2][access]]);
    return {result,steps:[fields[0][2][source],period === 'wrong' ? '시간 불일치' : '시간 일치',result],
      lines,reason,hold:result === '판단 보류' || source !== 'web'};
  }
  const practice = [
    ['dateCheck','같은 순간을 UTC로 적으면?',{today:'1월 2일 01시 10분',before:'1월 1일 16시 10분'},'before','KST에서 9시간을 빼고 날짜도 확인하세요.','시간대가 바뀌면서 날짜 경계를 지납니다.'],
    ['historyCheck','감사 이력만으로 서비스의 모든 사건을 알 수 있나요?',{yes:'가능',no:'근거 부족'},'no','LAC를 통하지 않은 사건을 생각하세요.','서비스의 상태와 저널을 별도로 확인합니다.']
  ];
  const quiz = F.build('operations.logs','J',
    {time:'시각과 시간대',unit:'대상 서버와 유닛',filter:'필터와 줄 제한',permission:'열람 권한',retention:'보존 범위',source:'저널과 감사 출처'},
    {time:'두 시각을 같은 시간대로 환산',target:'서버와 유닛 다시 대조',filter:'조회 조건과 표시 한도 확인',permission:'경고와 허용된 열람 범위 확인',boots:'보관된 부팅과 기간 확인',journal:'해당 유닛 저널 확인',audit:'LAC 감사 대상과 작업 확인'},[
      ['J01','같은 순간인가요?', ['같은 날짜 18시 KST와 09시 UTC입니다.'],['yes','time','time'],'KST는 UTC보다 9시간 빠릅니다.'],
      ['J02','사건이 없었나요?', ['권한 때문에 일부 저널이 보이지 않습니다. 현재 표는 비었습니다.'],['hold','permission','permission'],'부분 열람으로 사건 부재를 확정할 수 없습니다.'],
      ['J03','info 행이 이 조건에 포함되나요?', ['저널을 err 이상으로 제한했습니다.'],['no','filter','filter'],'오류보다 심각도가 낮은 info는 제외됩니다.'],
      ['J04','사흘 전 재시작 여부를 알 수 있나요?', ['이틀 전 이후의 저널만 보관돼 있습니다. 다른 증거는 없습니다.'],['hold','retention','boots'],'보존 범위 밖입니다. 사건 여부는 미확인입니다.'],
      ['J05','같은 서버의 기록끼리 비교했나요?', ['두 화면의 유닛 이름은 같고 서버 별칭은 가와 나입니다.'],['no','unit','target'],'같은 서버와 유닛이 모두 필요합니다.'],
      ['J06','이 LAC 작업의 실패 기록이 있나요?', ['해당 대상의 감사 행에서 같은 작업과 시각, failed 상태를 확인했습니다.'],['yes','source','audit'],'감사 행에 남은 해당 작업의 상태까지만 확인됩니다.'],
      ['J07','서비스가 오류를 남겼는지 알 수 있나요?', ['감사 이력에 LAC 실행 기록만 있습니다. 유닛 저널은 읽지 않았습니다.'],['hold','source','journal'],'서비스 동작은 서비스의 로그에서 확인하세요.'],
      ['J08','하루 전체 기록이 100개뿐인가요?', ['최신 100개로 제한하니 100행이 보입니다.'],['hold','filter','filter'],'한도에 걸린 결과는 전체 개수를 말해 주지 않습니다.'],
      ['J09','어제 부팅의 행도 조회 범위에 드나요?', ['오늘 재부팅했고 현재 부팅만 선택했습니다.'],['no','filter','filter'],'부팅 필터에 의해 이전 부팅이 제외됩니다.'],
      ['J10','같은 시각인가요?', ['같은 날짜 오전 08시 KST와 오전 08시 UTC입니다.'],['no','time','time'],'숫자가 같아도 시간대가 다르면 다른 순간입니다.'],
      ['J11','어제 구간이 보관돼 있나요?', ['보관 목록에서 어제에 해당하는 부팅의 저널 행을 직접 확인했습니다.'],['yes','retention','boots'],'확인한 행은 남아 있습니다. 전체 기간의 완전성은 별개입니다.'],
      ['J12','특정 LAC 작업이 실행됐나요?', ['서비스의 상태 전환만 저널에서 확인했습니다. 실행 경로는 모릅니다.'],['hold','source','audit'],'상태 전환의 주체와 요청 경로는 감사 이력에서 따로 대조하세요.']
    ]);
  const api = {...quiz,rows,fields,scenes,practice,evaluate,scope:'같은 서버·유닛·실제 시간 구간을 보고 있나요?'};
  if (typeof module !== 'undefined') module.exports = api;
  else F.start(api);
})(globalThis);
