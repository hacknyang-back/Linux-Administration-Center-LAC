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
  const answer = {now: 'dead', install: 'enabled', reason: 'cause'};
  const first = R.assess(R.initial(), 'S01', {...answer, install: 'disabled'});
  assert.deepEqual(first.wrong, ['install']);
  const again = R.assess(first.next, 'S01', answer);
  assert.equal(again.next.passed, null);
  assert.equal(again.practice, true);
  const result = R.assess(again.next, 'S02', {now: 'exited', install: 'static', reason: 'daemon'});
  assert.equal(result.next.passed, 'S02');
  assert.equal(R.assess(result.next, 'S03', answer).next.passed, 'S02');
});
