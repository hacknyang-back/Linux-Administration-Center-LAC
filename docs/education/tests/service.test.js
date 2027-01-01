const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../rules.js');

// Synthetic test data, independent of systemctl and of the student's browser.
const base = {
  server: '가', target: '가', Id: 'demo.service', unit: 'demo.service', fresh: 'yes', source: 'detail',
  runState: 'current', bootState: 'current', LoadState: 'loaded',
  ActiveState: 'active', SubState: 'running', UnitFileState: 'disabled',
  active: 'active', sub: 'running', enabled: 'disabled'
};
const sample = (active, sub, enabled) => ({...base, active, sub, enabled,
  ActiveState: active, SubState: sub, UnitFileState: enabled});

for (const [name, active, sub, enabled, now, setting] of [
  ['L01', 'active', 'running', 'disabled', /실행 중/, /영구 활성화가 꺼져/],
  ['L02', 'inactive', 'dead', 'enabled', /비활성/, /영구 활성화 링크/],
  ['L03', 'active', 'exited', 'static', /작업이 끝난/, /설치 지시가 없/],
  ['L04a', 'failed', 'failed', 'enabled', /실패 상태/, /시작하거나 실패/],
  ['L04b', 'active', 'running', 'masked', /실행 중/, /새 시작을 막/],
  ['L04c', 'active', 'running', 'enabled-runtime', /실행 중/, /이번 부팅/]
]) {
  test(name + ' · ' + [active, sub, enabled].join(' '), () => {
    const comparison = R.compare(sample(active, sub, enabled));
    assert.equal(comparison.run.kind, 'same');
    assert.equal(comparison.boot.kind, 'same');
    assert.match(comparison.run.text, now);
    assert.match(comparison.boot.text, setting);
  });
}

test('L08 · wrong answer stays practice, next independent success survives review', () => {
  const answer = {now: 'dead', install: 'enabled', reason: 'cause', evidence: 'server'};
  const first = R.assess(R.initial(), 'S01', {...answer, install: 'disabled'});
  assert.deepEqual(first.wrong, ['install']);
  const again = R.assess(first.next, 'S01', answer);
  assert.equal(again.next.passed, null);
  assert.equal(again.practice, true);
  const result = R.assess(again.next, 'S02', {now: 'exited', install: 'static', reason: 'daemon', evidence: 'unit'});
  assert.equal(result.next.passed, 'S02');
  assert.equal(R.assess(result.next, 'S03', answer).next.passed, 'S02');
});

test('L04 · other settings retain their own meaning, unknown is undecided', () => {
  for (const [value, meaning] of Object.entries({
    generated: /생성기/, indirect: /연관/, alias: /별칭/, 'masked-runtime': /임시 마스크/,
    linked: /검색 경로/, transient: /동적/, 'linked-runtime': /이번 부팅/
  })) {
    const item = R.compare(sample('active', 'running', value));
    assert.equal(item.boot.kind, 'same');
    assert.match(item.boot.text, meaning);
  }
  assert.equal(R.compare(sample('active', 'running', 'future-mode')).boot.kind, 'hold');
  assert.equal(R.compare(sample('future-mode', 'running', 'enabled')).run.kind, 'hold');
  assert.equal(R.compare(sample('active', 'unknown', 'enabled')).run.kind, 'hold');
});

for (const [state, why] of [['pending', /읽는 중/], ['unread', /읽지 못/], ['denied', /권한/], ['stale', /이전/]]) {
  test('L05 · ' + state + ' keeps only observed execution', () => {
    for (const enabled of [null, '', 'disabled']) {
      const {run, boot} = R.compare({...base, bootState: state, enabled});
      assert.equal(run.kind, 'same');
      assert.equal(boot.kind, 'hold');
      assert.match(boot.text, why);
    }
  });
}

test('L05 · empty and null never imply disabled, run failure keeps setting', () => {
  for (const value of ['', null, undefined]) {
    assert.equal(R.compare({...base, enabled: value}).boot.kind, 'hold');
    assert.equal(R.compare({...base, sub: value}).run.kind, 'hold');
    assert.equal(R.compare({...base, ActiveState: value}).run.kind, 'hold');
    assert.equal(R.compare({...base, UnitFileState: value}).boot.kind, 'hold');
  }
  const item = R.compare({...base, active: null, sub: null, runState: 'unread'});
  assert.equal(item.boot.kind, 'same');
  assert.equal(item.run.kind, 'hold');
});

test('L06 · missing, different or stale reference suspends comparison', () => {
  for (const patch of [{target: '다'}, {server: ''}, {unit: 'other.service'}, {unit: ''}, {fresh: 'no'},
    {fresh: ''}, {source: 'missing'}, {source: ''}, {LoadState: 'not-found'}]) {
    const item = R.compare({...base, ...patch});
    assert.equal(item.status, 'stop');
    assert.equal(item.run, null);
    assert.equal(item.boot, null);
  }
  const fallback = sample('inactive', 'dead', 'enabled');
  assert.match(R.compare({...fallback, source: 'list'}).run.text, /기본값/);
  assert.equal(R.compare(fallback).run.kind, 'same');
  for (const active of ['activating', 'deactivating', 'reloading']) {
    assert.match(R.compare({...base, active}).run.text, /전환/);
    assert.match(R.compare({...base, ActiveState: active}).run.text, /전환/);
  }
  const mask = R.compare({...base, LoadState: 'masked', enabled: 'masked', UnitFileState: 'masked'});
  assert.equal(mask.run.kind, 'hold');
  assert.equal(mask.boot.kind, 'same');
});

test('L06 · two snapshots allow same, different, disagreement and partial evidence', () => {
  assert.equal(R.change(base, base), '실행 값 그대로 · 설정 값 그대로');
  assert.equal(R.change(base, sample('inactive', 'dead', 'enabled')), '실행 값 달라짐 · 설정 값 달라짐');
  const disagreement = {...base, active: 'failed', sub: 'failed', enabled: 'enabled'};
  assert.equal(R.compare(disagreement).run.kind, 'different');
  assert.equal(R.compare(disagreement).boot.kind, 'different');
  assert.equal(R.change(base, disagreement), '실행 변화 판단 보류 · 설정 변화 판단 보류');
  assert.equal(R.change(base, {...base, bootState: 'pending'}), '실행 값 그대로 · 설정 변화 판단 보류');
  assert.match(R.change(base, {...base, target: '나', server: '나'}), /비교하지/);
  assert.match(R.change(base, {...base, unit: 'other.service', Id: 'other.service'}), /비교하지/);
});

const raw = 'Id=demo.service\nLoadState=loaded\nActiveState=active\nSubState=running\nUnitFileState=disabled';
test('L07 · only five distinct fields, one line each', () => {
  assert.deepEqual(R.parseShow(raw.replaceAll('\n', '\r\n') + '\r\n'), {
    Id: 'demo.service', LoadState: 'loaded', ActiveState: 'active', SubState: 'running', UnitFileState: 'disabled'
  });
  for (const text of ['', null, raw.split('\n').slice(1).join('\n'), raw + '\nId=demo.service',
    raw + '\nActiveState=failed', raw + '\nUser=me', raw + '\n__proto__=bad', raw + '\n\n',
    raw.replace('loaded', 'lo\taded'), raw + '\0', 'x'.repeat(513), raw.replace('disabled', 'a'.repeat(41)),
    raw.replace('running', '<img>'), raw.replace('demo', '../demo'), raw.replace('demo', '-bad'),
    raw.replace('active', 'active=failed'), raw.replace('demo', 'a'.repeat(98))]) {
    assert.throws(() => R.parseShow(text));
  }
  for (const item of [{Id: '<b>.service'}, {active: 'a\nb'}, {unit: 'aa;bb.service'}, {sub: '0'.repeat(60)}]) {
    assert.throws(() => R.compare({...base, ...item}));
  }
});

test('L08 · revealing before answering never earns an independent pass, even after reload', () => {
  const good = {now: 'dead', install: 'enabled', reason: 'cause', evidence: 'server'};
  const seen = R.assess(R.initial(), 'S01', good, true);
  assert.equal(seen.next.passed, null);
  const again = R.assess(R.restore(JSON.parse(JSON.stringify(seen.next))), 'S01', good);
  assert.equal(again.practice, true);
  assert.equal(again.next.passed, null);
  assert.equal(R.assess(R.initial(), 'S01', {...good, evidence: 'agree'}).next.passed, null);
});

test('L08 · independent answer key, all conditions and missing answers', () => {
  const expected = [
    ['S01', 'dead', 'enabled', 'cause', 'server'], ['S02', 'exited', 'static', 'daemon', 'unit'],
    ['S03', 'failed', 'enabled', 'cause', 'time'], ['S04', 'running', 'enabled-runtime', 'health', 'agree'],
    ['S05', 'dead', 'masked', 'cause', 'unit'], ['S06', 'running', 'pending', 'health', 'time'],
    ['S07', 'failed', 'disabled', 'cause', 'agree'], ['S08', 'exited', 'enabled', 'daemon', 'server'],
    ['S09', 'dead', 'static', 'cause', 'time'], ['S10', 'running', 'masked', 'health', 'server'],
    ['S11', 'exited', 'pending', 'daemon', 'unit'], ['S12', 'failed', 'enabled-runtime', 'cause', 'agree']
  ];
  for (const [id, now, install, reason, evidence] of expected) {
    const answer = {now, install, reason, evidence};
    assert.equal(R.assess(R.initial(), id, answer).next.passed, id);
    for (const key of Object.keys(answer)) {
      assert.equal(R.assess(R.initial(), id, {...answer, [key]: undefined}).next.passed, null);
    }
  }
});

test('L08 · incomplete bank, duplicate conditions, invalid record or question fail closed', () => {
  const withFirst = patch => [{...R.bank[0], ...patch}, ...R.bank.slice(1)];
  for (const data of [[], R.bank.slice(1), withFirst({id: 'S02'}), withFirst({source: ''}),
    withFirst({run: 'active/exited', boot: 'static'}), withFirst({check: null}), withFirst({boot: 'invented'})]) {
    assert.throws(() => R.validateBank(data));
  }
  for (const data of [{lesson: 'other'}, {version: -1}, {seen: ['bad']}, {passed: 'S01'}, {seen: ['S02', 'S02']}]) {
    assert.throws(() => R.restore({...R.initial(), ...data}));
  }
  assert.throws(() => R.assess(R.initial(), 'missing', {}));
});
