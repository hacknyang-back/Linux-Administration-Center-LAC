(function (root) {
  'use strict';
  const common = typeof module !== 'undefined' ? require('./academy.js') : root.Academy;
  const options = {
    layer: {part: '디스크 파티션', whole: '디스크 전체', lv: 'LVM 논리 볼륨'},
    mount: {yes: '현재 연결을 확인함', no: '현재 마운트가 없음', unknown: '판단 보류'},
    reason: {empty: '데이터가 없어서', source: '실제 파일시스템이 있는 하위 장치를 봐야 해서',
      offline: '마운트되지 않은 파일시스템이어서', unknown: '현재 마운트 조회가 부족해서'},
    separate: {fstab: 'fstab 설정과 옵션을 따로 확인', swap: '스왑 종류와 사용 상태를 따로 확인', df: 'df의 사용률로 판정'}
  };
  const prompts = {fstab: '다음 부팅의 마운트 계획을 확인하려면?', swap: '스왑 파일과 스왑 파티션을 구별하려면?'};
  const bank = [
    ['D01', 'part', 'gpt', 'xfs', 'no', 'fstab'],
    ['D02', 'lv', 'dos', 'ext4', 'yes', 'swap'],
    ['D03', 'whole', null, 'xfs', 'unknown', 'fstab'],
    ['D04', 'part', 'dos', 'ext4', 'yes', 'fstab'],
    ['D05', 'whole', null, 'ext4', 'no', 'swap'],
    ['D06', 'lv', 'gpt', 'xfs', 'unknown', 'swap']
  ].map(([id, layer, table, fs, mount, separate]) => ({id, layer, table, fs, mount, separate, source: 'concept'}));

  function validateBank(items) {
    const ids = new Set(), pairs = new Set();
    if (!Array.isArray(items) || items.length !== 6) throw Error('스토리지 문항이 누락되었습니다.');
    for (const q of items) {
      const pair = [q.layer, q.table, q.fs, q.mount].join('/');
      if (!/^D0[1-6]$/.test(q.id) || ids.has(q.id) || pairs.has(pair) || q.source !== 'concept'
          || !Object.hasOwn(options.layer, q.layer) || !Object.hasOwn(options.mount, q.mount)
          || !Object.hasOwn(prompts, q.separate) || !['ext4', 'xfs'].includes(q.fs)
          || (q.layer === 'whole' ? q.table !== null : !['gpt', 'dos'].includes(q.table))) {
        throw Error('스토리지 문항의 조건과 출처를 확인하세요.');
      }
      ids.add(q.id);
      pairs.add(pair);
    }
  }
  validateBank(bank);

  function answerFor(q) {
    const reason = {yes: 'source', no: 'offline', unknown: 'unknown'}[q.mount];
    const hints = {
      layer: 'FSTYPE이 붙은 위치를 보세요. 여기서는 ' + options.layer[q.layer] + '에 있습니다.',
      mount: {yes: 'findmnt에서 같은 파일시스템의 연결을 확인했습니다.', no: '이 조건에서는 같은 환경의 현재 마운트 전체를 대조해 연결이 없음을 확인했습니다.',
        unknown: '빈 표시만으로 결정하지 마세요. 같은 대상에서 findmnt 조회를 다시 확인하세요.'}[q.mount],
      reason: {yes: 'df에서는 디스크 이름 대신 파일시스템이 있는 하위 장치와 마운트 위치를 대조하세요.',
        no: 'df는 마운트되지 않은 파일시스템의 공간을 보여 주지 않습니다. 데이터 유무는 알 수 없어요.',
        unknown: 'df에서 이름을 찾지 못한 이유는 아직 모릅니다. 장치 트리와 마운트 위치를 다시 따라가세요.'}[q.mount],
      separate: q.separate === 'fstab' ? 'fstab은 마운트 설정입니다. 실제 부팅 결과는 이후 확인해야 합니다.'
        : '스왑은 메모리를 보조하는 공간입니다. 스왑 탭이나 swapon --show로 종류와 현재 사용 상태를 확인하세요.'
    };
    return {expected: {layer: q.layer, mount: q.mount, reason, separate: q.separate}, hints};
  }

  function compare({same, terminal, lac, df}) {
    if (same !== 'yes') return '비교 중단 · 같은 서버, 같은 장치와 경로인지 확인하고 같은 시점에 다시 읽으세요.';
    if (![terminal, lac, df].every(v => ['yes', 'no'].includes(v))) {
      return '판단 보류 · 빈칸과 조회 실패를 구별하세요. findmnt의 SOURCE와 TARGET을 마운트 표와 대조하세요.';
    }
    if (terminal !== lac || terminal !== df) {
      return '입력 차이 · 장치 별칭, 여러 마운트 위치, 표 필터와 조회 시점을 살피세요. df의 생략 가능성도 확인하세요.';
    }
    return '입력한 값이 일치함 · ' + (terminal === 'yes'
      ? '해당 파일시스템의 현재 연결을 가리킵니다. 부팅 때의 연결은 별도 질문입니다.'
      : '현재 연결을 찾지 못했습니다. 데이터가 없거나 새로 포맷해야 한다고 결론 내릴 수 없습니다.');
  }

  const api = {...common.quiz('lac.storage.df', 1, bank, answerFor), compare, options, prompts, validateBank};
  if (typeof module !== 'undefined') module.exports = api;
  else root.StorageLesson = api;
})(globalThis);
