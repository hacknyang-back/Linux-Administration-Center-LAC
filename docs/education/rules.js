// Pure lesson rules. Classic script for file://, CommonJS for the regression suite.
(function (root) {
  'use strict';
  const lesson = 'lac.services.run-boot';
  const version = 1;
  const fields = ['Id', 'LoadState', 'ActiveState', 'SubState', 'UnitFileState'];
  const fail = message => { throw new Error(message); };
  const validUnit = value => typeof value === 'string' && value.length <= 96 &&
    /^[A-Za-z0-9_][A-Za-z0-9_.@-]*\.service$/.test(value);
  const validWord = value => typeof value === 'string' && /^[a-z][a-z0-9-]{0,39}$/.test(value);
  function checkField(key, value) {
    if (key === 'Id' ? !validUnit(value) : !validWord(value)) {
      fail(key === 'Id' ? '유닛 이름은 .service까지 포함한 단순한 이름만 씁니다. 최대 96자입니다.'
        : key + ' 값은 영문 소문자로 시작하는 소문자·숫자·붙임표 40자 이내로 적으세요.');
    }
  }

  function parseShow(text) {
    if (typeof text !== 'string' || text.length > 512) fail('다섯 줄만 넣으세요. 최대 512자입니다.');
    const data = {};
    for (const line of text.replace(/\r\n/g, '\n').replace(/\n$/, '').split('\n')) {
      const [key, value, extra] = line.split('=');
      if (!fields.includes(key) || extra !== undefined) fail('허용한 다섯 필드의 필드명=값 한 쌍씩만 넣으세요.');
      if (Object.hasOwn(data, key)) fail(key + ' 필드가 두 번 나왔습니다. 한 번의 조회 결과만 쓰세요.');
      checkField(key, value);
      data[key] = value;
    }
    for (const key of fields) if (!data[key]) fail(key + ' 누락. 생략된 값은 직접 입력에서 비워 두세요.');
    return data;
  }

  const runs = {
    'active/running': '실행 중입니다. 애플리케이션이 정상 응답하는지는 별도 확인이 필요합니다.',
    'active/exited': '작업이 끝난 뒤에도 활성으로 남았습니다. 데몬(상주 프로세스)이 계속 돈다는 뜻은 아닙니다.',
    'inactive/dead': '현재 비활성입니다. 중지 원인이나 실패 여부를 이 값으로 추측하지 마세요.',
    'failed/failed': '실패 상태입니다. 원인은 별도 기록에서 확인해야 합니다.'
  };
  const boots = {
    enabled: '영구 활성화 링크가 있습니다. 대상과 조건에 따라 다음 부팅에서 시작하거나 실패할 수 있습니다.',
    disabled: '영구 활성화가 꺼져 있습니다. 의존 관계, 소켓, 타이머, 수동 요청으로 시작할 수 있습니다.',
    static: '직접 활성화할 설치 지시가 없습니다. 다른 유닛이 필요로 하면 시작할 수 있습니다.',
    masked: '마스크로 새 시작을 막습니다. 이미 실행 중인지와는 별개입니다.',
    'masked-runtime': '이번 부팅 동안 새 시작을 막는 임시 마스크입니다.',
    'enabled-runtime': '이번 부팅 동안만 활성화합니다. 이 설정 자체는 재부팅 후 유지되지 않습니다.',
    generated: '생성기가 만든 유닛입니다. 생성 조건을 확인하세요.',
    indirect: '다른 유닛이나 별칭 등과 연관된 설정입니다. 설치 정보와 실제 연결을 확인하세요.',
    alias: '다른 유닛의 별칭입니다. 원래 Id를 다시 확인하세요.',
    linked: '검색 경로에 파일이 연결돼 있습니다. 시작 경로는 따로 확인하세요.',
    'linked-runtime': '이번 부팅 동안 파일을 검색할 수 있도록 연결했습니다.',
    transient: '실행 중 동적으로 만든 유닛입니다. 영구 설정을 추정하지 마세요.'
  };
  const waiting = '판단 보류';
  const transition = active => ['activating', 'deactivating', 'reloading'].includes(active);
  function runText(active, sub) {
    if (transition(active)) return '전환 중입니다. 안정된 뒤 다시 읽으세요.';
    return runs[active + '/' + sub] || waiting + ' · 활성 상태와 세부를 함께 확인하세요.';
  }
  function bootText(value) {
    return Object.hasOwn(boots, value) ? boots[value] : waiting + ' · 부팅 시 값을 원문으로 다시 확인하세요.';
  }

  // An unavailable axis never supplies a fallback for the other one.
  function compare(d) {
    for (const key of [...fields, 'unit', 'active', 'sub', 'enabled']) {
      if (d[key] !== '' && d[key] != null) checkField(key === 'unit' ? 'Id' : key, d[key]);
    }
    const stop = reason => ({status: 'stop', reason, run: null, boot: null});
    if (!['가', '나', '다'].includes(d.server) || d.server !== d.target) return stop('같은 서버인지 확인하세요. 대상이 다르면 비교할 수 없습니다.');
    if (d.LoadState === 'not-found' || d.source === 'missing') return stop('유닛을 찾지 못했습니다. 목록과 Id에서 다른 기존 유닛을 찾으세요.');
    if (!d.Id || d.Id !== d.unit) return stop('유닛이 다르거나 비어 있습니다. 같은 Id인지 상세 제목을 대조하세요.');
    if (d.fresh !== 'yes') return stop('시점이 다르거나 불명확합니다. 양쪽에서 같은 관찰 구간에 다시 읽으세요.');
    if (!['list', 'detail'].includes(d.source)) return stop('목록과 상세 중 값을 읽은 곳을 고르세요.');
    const hold = reason => ({kind: 'hold', text: waiting + ' · ' + reason});
    const result = (same, text) => same ? {kind: 'same', text: '입력한 값이 일치함 · ' + text}
      : {kind: 'different', text: '입력 차이 · 어느 쪽이 틀렸는지 단정하지 말고 같은 시점에 다시 읽으세요.'};
    function reading(state) {
      if (state === 'current') return null;
      const reasons = {pending: '읽는 중입니다. 표시가 바뀐 뒤 보세요.', denied: '읽기 권한이 부족합니다. 강사에게 확인하세요.',
        unread: '읽지 못했습니다. 오류 안내를 확인하세요.', stale: '이전 값입니다. 새로고침하세요.'};
      return hold(Object.hasOwn(reasons, state) ? reasons[state] : '읽은 시점을 확인하세요.');
    }
    function running() {
      if (d.LoadState !== 'loaded') return hold('LoadState에서 유닛 정의를 읽었는지 먼저 확인하세요.');
      if (transition(d.ActiveState) || transition(d.active)) return hold('전환 중입니다. 안정된 뒤 다시 읽으세요.');
      if (d.source === 'list' && d.active === 'inactive' && d.sub === 'dead') {
        return hold('목록이 채운 기본값일 수 있습니다. 행을 열어 상세에서 다시 확인하세요.');
      }
      if (!runs[d.ActiveState + '/' + d.SubState] || !runs[d.active + '/' + d.sub]) return hold('활성 상태와 세부 중 비었거나 낯선 값이 있습니다.');
      return result(d.ActiveState === d.active && d.SubState === d.sub, runText(d.active, d.sub));
    }
    function setting() {
      if (!['loaded', 'masked'].includes(d.LoadState)) return hold('LoadState와 파일 설정을 다시 확인하세요.');
      if (![d.UnitFileState, d.enabled].every(v => Object.hasOwn(boots, v))) return hold('값이 비었거나 낯섭니다. is-enabled의 글자를 확인하세요.');
      if (d.LoadState === 'masked' && !['masked', 'masked-runtime'].includes(d.UnitFileState)) return hold('마스크와 설정이 맞지 않습니다. 다시 조회하세요.');
      return result(d.UnitFileState === d.enabled, bootText(d.enabled));
    }
    const run = reading(d.runState) || running();
    const boot = reading(d.bootState) || setting();
    return {status: 'compared', run, boot};
  }

  function change(a, b) {
    if (!a || !b || a.server !== b.server || a.Id !== b.Id || [a, b].some(d => compare(d).status === 'stop')) {
      return '서버·유닛·시점을 확인하기 전에는 A와 B를 비교하지 않습니다.';
    }
    const first = compare(a), next = compare(b);
    return [['run', '실행', ['ActiveState', 'SubState']], ['boot', '설정', ['UnitFileState']]].map(([axis, label, keys]) => {
      if ([first, next].some(r => r[axis].kind !== 'same')) return label + ' 변화 판단 보류';
      return label + (keys.every(k => a[k] === b[k]) ? ' 값 그대로' : ' 값 달라짐');
    }).join(' · ');
  }

  // Conditions for reasoning, never represented as command output.
  const source = 'concept';
  const choices = {
    now: {running: '실행 중', dead: '비활성', exited: '작업 종료 후 활성 유지', failed: '실패'},
    install: {disabled: '영구 활성화 꺼짐', enabled: '영구 활성화 연결', pending: '읽는 중이라 미확인',
      static: '직접 활성화 지시 없음', 'enabled-runtime': '이번 부팅에만 활성화', masked: '새 시작 차단'},
    evidence: {unit: '상세 제목과 Id를 먼저 대조', server: '선택 서버부터 일치시키기',
      time: '같은 시점에 다시 읽기', agree: '입력한 값이 일치한다고만 말하기'}
  };
  const reasons = {
    dead: {failure: '서비스가 실패했다.', cause: '비활성인 이유는 아직 모른다.', sure: '부팅 후에도 계속 꺼져 있다.'},
    failed: {cause: '실패 원인은 더 확인해야 한다.', ok: '오류 없이 정지했다.', sure: '다음 부팅에도 반드시 실패한다.'},
    exited: {failure: '작업이 실패했다.', sure: '데몬이 계속 실행 중이다.', daemon: '상주 프로세스 유무는 더 확인해야 한다.'},
    running: {sure: '다음 부팅에도 실행된다.', health: '실제 응답은 따로 확인해야 한다.', ok: '응답이 정상임을 확인했다.'}
  };
  const checks = {
    server: '터미널은 교실 가, LAC는 교실 나입니다.',
    unit: '같은 서버에서 터미널 Id와 LAC 상세 제목이 다릅니다.',
    time: '같은 유닛이지만 LAC에는 어제 읽은 값만 있습니다.',
    agree: '같은 서버·유닛·관찰 구간이고 상세와 터미널에서 확인한 두 값이 모두 같습니다.'
  };
  const bank = [
    ['S01', 'inactive/dead', 'enabled', 'server'], ['S02', 'active/exited', 'static', 'unit'],
    ['S03', 'failed/failed', 'enabled', 'time'], ['S04', 'active/running', 'enabled-runtime', 'agree'],
    ['S05', 'inactive/dead', 'masked', 'unit'], ['S06', 'active/running', 'pending', 'time'],
    ['S07', 'failed/failed', 'disabled', 'agree'], ['S08', 'active/exited', 'enabled', 'server'],
    ['S09', 'inactive/dead', 'static', 'time'], ['S10', 'active/running', 'masked', 'server'],
    ['S11', 'active/exited', 'pending', 'unit'], ['S12', 'failed/failed', 'enabled-runtime', 'agree']
  ].map(([id, run, boot, check]) => ({id, run, boot, check, source}));
  const axes = ['now', 'install', 'reason', 'evidence'];
  function validateBank(items) {
    const cases = new Set(), ids = new Set();
    if (!Array.isArray(items) || items.length !== 12) fail('필수 문항이 비었거나 누락되었습니다.');
    for (const q of items) {
      const key = q.run + '|' + q.boot;
      if (!/^S(0[1-9]|1[0-2])$/.test(q.id) || q.source !== source || !Object.hasOwn(checks, q.check)
          || !Object.hasOwn(runs, q.run) || !Object.hasOwn(choices.install, q.boot)
          || cases.has(key) || ids.has(q.id)) fail('수업 자료의 출처·조건·중복을 확인하세요.');
      cases.add(key);
      ids.add(q.id);
    }
  }
  validateBank(bank);
  function initial() { return {lesson, version, seen: [], passed: null}; }
  function restore(data) {
    const known = id => bank.some(q => q.id === id);
    if (data?.lesson !== lesson || data.version !== version || !Array.isArray(data.seen)
        || new Set(data.seen).size !== data.seen.length || !data.seen.every(known)
        || !(data.passed === null || known(data.passed) && data.seen.includes(data.passed))) fail('진도 형식을 확인할 수 없습니다.');
    return {lesson, version, seen: [...data.seen], passed: data.passed};
  }
  function assess(progress, id, answers, reveal = false) {
    const next = restore(progress);
    const q = bank.find(item => item.id === id);
    if (!q) fail('문항 자료를 읽을 수 없습니다.');
    const [active, sub] = q.run.split('/');
    const expected = {now: sub, install: q.boot, reason: ({running: 'health', exited: 'daemon'})[sub] || 'cause', evidence: q.check};
    const wrong = axes.filter(key => answers?.[key] !== expected[key]);
    const practice = reveal || next.seen.includes(id);
    if (!next.seen.includes(id)) next.seen.push(id);
    if (!practice && !wrong.length && !next.passed) next.passed = id;
    const hints = {
      now: '활성 상태 옆 세부를 보세요. ' + runText(active, sub),
      install: '부팅 시 표시를 따로 읽으세요. ' + (q.boot === 'pending' ? '읽는 중에는 설정을 알 수 없습니다.' : bootText(q.boot)),
      reason: reasons[sub][expected.reason],
      evidence: choices.evidence[q.check] + ' · 서버와 유닛, 읽은 시점이 맞아야 두 값의 일치 여부를 말할 수 있어요.'
    };
    return {next, practice, correct: !wrong.length && !reveal, wrong, hints};
  }

  const api = {lesson, version, fields, parseShow, runs, boots, runText, bootText, compare, change,
    choices, reasons, checks, bank, validateBank, initial, restore, assess};
  if (typeof module !== 'undefined') module.exports = api;
  else root.ServiceLesson = api;
})(globalThis);
