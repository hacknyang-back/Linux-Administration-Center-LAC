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

  const rows = [
    {id: 'tableType', cli: 'lsblk · 디스크 PTTYPE', gui: '장치 · 디스크 배지',
      values: {dos: 'dos', gpt: 'gpt'}, guiValues: {dos: 'MBR', gpt: 'GPT'},
      hint: '부모 디스크의 배지를 다시 보세요. 비어 있어도 초기화를 뜻하지 않아요.'},
    {id: 'deviceType', cli: 'lsblk · 선택한 층의 TYPE', gui: '장치 · 선택한 행의 종류',
      values: {disk: 'disk', part: 'part', lvm: 'lvm', crypt: 'crypt', loop: 'loop'},
      hint: '트리에서 같은 부모와 자식을 따라가세요. 다른 종류는 미확인으로 둡니다.'},
    {id: 'fsType', cli: 'lsblk -f · FSTYPE', gui: '장치 · 같은 행의 파일시스템',
      values: {ext4: 'ext4', xfs: 'xfs', vfat: 'vfat', btrfs: 'btrfs', member: 'LVM2_member', swap: 'swap'},
      hint: '식별값이 없으면 파일시스템 유무를 추측하지 마세요. LVM 구성 표지도 구분하세요.'},
    {id: 'mountType', cli: 'findmnt · 경로의 FSTYPE', gui: '마운트 · 해당 위치의 파일시스템',
      values: {ext4: 'ext4', xfs: 'xfs', vfat: 'vfat', btrfs: 'btrfs', tmpfs: 'tmpfs'},
      hint: '마운트 위치와 장치 별칭, 가상 파일시스템 필터를 확인하세요.'},
    {id: 'bootOption', cli: 'findmnt --fstab · 옵션', gui: '마운트 아래 fstab · 옵션',
      values: {noauto: 'noauto 있음', auto: 'noauto 없음', automount: 'x-systemd.automount 있음'},
      hint: '해당 항목을 읽었는지 확인하세요. 항목이 안 보이면 미확인입니다.'},
    {id: 'swapType', cli: 'swapon --show · TYPE', gui: '스왑 · 사용 중인 항목의 종류',
      values: {file: 'file', partition: 'partition'},
      hint: '활성 스왑과 부팅 설정만 존재하는 행을 구분하세요.'}
  ];

  function mountPlan(current, config) {
    const now = {mounted: '현재 마운트됨', detached: '현재 연결 없음'};
    const plans = {
      defaults: '기본 자동 연결 대상입니다. 다음 부팅의 성공은 조건과 오류에 달려 있어요.',
      noauto: '기본 자동 연결에서 빠집니다. 다른 유닛이 따로 요청할 수 있어요.',
      automount: '경로에 접근할 때 마운트를 요청합니다. 이 경우 noauto가 자동 마운트 유닛 생성을 막지 않습니다.'
    };
    return [Object.hasOwn(now, current) ? now[current] : '현재 연결 판단 보류',
      Object.hasOwn(plans, config) ? plans[config] : '설정을 확인하지 못했습니다. 다른 연결 경로도 확인하세요.'];
  }

  const api = {...common.quiz('lac.storage.df', 1, bank, answerFor), compare, options, prompts, validateBank, rows, mountPlan};
  if (typeof module !== 'undefined') module.exports = api;
  else root.StorageLesson = api;
})(globalThis);
