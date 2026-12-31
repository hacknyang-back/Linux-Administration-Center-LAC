const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../process-rules.js');
const W = require('../workbook.js');

const answers = {
  T01: ['yes', 'process', 'ps'], T02: ['hold', 'http', 'request'], T03: ['no', 'http', 'request'],
  T04: ['hold', 'outside', 'external'], T05: ['hold', 'owner', 'owners'], T06: ['no', 'service', 'unit'],
  T07: ['no', 'protocol', 'listen'], T08: ['hold', 'protocol', 'listen'], T09: ['hold', 'outside', 'external'],
  T10: ['hold', 'scope', 'refresh'], T11: ['yes', 'outside', 'external'], T12: ['hold', 'owner', 'owners']
};
test('B3 · 12가지 조건의 독립 정답표, 축마다 오답과 재시도', () => {
  assert.deepEqual(R.bank.map(q => q.id), Object.keys(answers));
  for (const [id, [conclusion, evidence, followup]] of Object.entries(answers)) {
    const response = {conclusion, evidence, followup};
    assert.equal(R.assess(R.initial(), id, response).next.passed, id);
    for (const key of Object.keys(response)) {
      const result = R.assess(R.initial(), id, {...response, [key]: ''});
      assert.deepEqual(result.wrong, [key]);
      assert.equal(result.next.passed, null);
      assert.equal(R.assess(result.next, id, response).next.passed, null);
    }
  }
});
test('B3 · 자료 누락, 잘못된 출처와 다른 단원 차단, 모든 해설 뒤 독립 통과 없음', () => {
  for (const patch of [{facts: []}, {id: 'T99'}, {answers: [null, 'http', 'ps']}, {source: 'actual'}]) {
    assert.throws(() => R.validateBank([{...R.bank[0], ...patch}, ...R.bank.slice(1)]));
  }
  let progress = R.initial();
  for (const id of Object.keys(answers)) progress = R.assess(progress, id, {}, true).next;
  const repeat = R.assess(progress, R.nextCase(progress).id, {conclusion: 'yes', evidence: 'process', followup: 'ps'});
  assert.equal(repeat.correct, true);
  assert.equal(repeat.next.passed, null);
  assert.throws(() => R.restore({...progress, lesson: 'lac.permissions.diagnosis'}));
  assert.throws(() => R.restore({...progress, seen: ['P01']}));
});
test('B3 · PID·유닛·소켓·HTTP·외부 관찰은 서로 독립', () => {
  const keys = ['process', 'service', 'listener', 'http', 'outside'];
  const values = ['found', 'running', 'any', 'ok', 'success'];
  for (let bits = 0; bits < 32; bits++) {
    const sample = {scope: 'same'};
    keys.forEach((key, i) => { if (bits & 1 << i) sample[key] = values[i]; });
    const verdicts = R.evaluate(sample);
    assert.deepEqual(verdicts.map(x => x.state), keys.map((_, i) => bits & 1 << i ? 'observed' : 'hold'));
    if ((bits & 16) === 0) assert.match(verdicts[4].text, /외부 접근성 미확인/);
  }
});
test('B3 · 관찰 시점·서버 불일치와 읽지 못한 자료 보류', () => {
  const sample = {process: 'found', service: 'running', listener: 'loop', http: 'ok', outside: 'success'};
  for (const scope of [null, 'different', 'yesterday', '', 'same ']) {
    assert(R.evaluate({...sample, scope}).every(x => x.state === 'hold'));
  }
  for (const value of [null, 'denied', 'not-run', 'constructor', '__proto__', '<script>', {}, 'a'.repeat(10000)]) {
    const verdicts = R.evaluate({scope: 'same', ...sample, outside: value});
    assert.equal(verdicts[4].state, 'hold');
    assert.equal(verdicts[3].state, 'observed');
  }
});
test('B3 · 응답을 받음과 성공, 시간 초과와 방화벽 원인의 구별', () => {
  const verdict = R.evaluate({scope: 'same', process: 'absent', service: 'exited', listener: 'partial', http: 'missing', outside: 'timeout'});
  assert.match(verdict[0].text, /범위/);
  assert.match(verdict[1].text, /따로/);
  assert.match(verdict[2].text, /소유한다고 단정할 수 없/);
  assert.match(verdict[3].text, /응답은 받았/);
  assert.match(verdict[4].text, /구분해야/);
  for (const listener of ['udp', 'connected']) {
    const verdicts = R.evaluate({scope: 'same', listener});
    assert.match(verdicts[2].text, /대기/);
    assert.equal(verdicts[3].state, 'hold');
  }
});
test('B3 · CLI와 GUI의 대응, 소유자 누락은 결측, 응답은 메뉴에서 유추하지 않음', () => {
  assert.deepEqual(R.rows.map(row => row.id), ['pid', 'unit', 'main', 'socket', 'bind', 'ownerPid']);
  for (const row of R.rows) {
    const [a, b] = Object.keys(row.values);
    assert.equal(W.compareRow(row, 'same', a, a).kind, 'match');
    assert.equal(W.compareRow(row, 'same', a, b).kind, 'different');
    for (const value of ['denied', '', 'dash', '—']) assert.equal(W.compareRow(row, 'same', a, value).kind, 'hold');
    assert.equal(W.compareRow(row, 'different', a, a).kind, 'hold');
  }
});
