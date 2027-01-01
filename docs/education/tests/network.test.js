const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../network-rules.js');

const keys = {
  N01: ['yes', 'admin', 'link'], N02: ['no', 'family', 'addr'], N03: ['yes', 'carrier', 'link'],
  N04: ['hold', 'time', 'refresh'], N05: ['yes', 'name', 'link'], N06: ['yes', 'state', 'badge'],
  N07: ['hold', 'source', 'card'], N08: ['no', 'admin', 'link'], N09: ['hold', 'carrier', 'link'],
  N10: ['no', 'family', 'addr'], N11: ['hold', 'source', 'card'], N12: ['hold', 'family', 'addr']
};
const answer = ([conclusion, basis, followup]) => ({conclusion, basis, followup});
test('B4-1 · 12개 독립 기대값, 각 축의 오답과 재시도', () => {
  assert.deepEqual(R.bank.map(q => q.id), Object.keys(keys));
  for (const [id, values] of Object.entries(keys)) {
    const right = answer(values);
    assert.equal(R.assess(R.initial(), id, right).next.passed, id);
    for (const field of Object.keys(right)) {
      const other = Object.keys(R.axes[field].choices).find(x => x !== right[field]);
      for (const value of ['', other]) {
        const result = R.assess(R.initial(), id, {...right, [field]: value});
        assert.deepEqual(result.wrong, [field]);
        assert.equal(result.next.passed, null);
        assert.equal(R.assess(result.next, id, right).next.passed, null);
      }
    }
  }
});
test('B4-1 · 해설 후 복습, 첫 통과 유지와 문항 소진', () => {
  let progress = R.initial();
  for (const id of Object.keys(keys)) {
    assert.equal(R.nextCase(progress).id, id);
    progress = R.assess(progress, id, answer(keys[id]), true).next;
    assert.equal(R.assess(progress, id, answer(keys[id])).next.passed, null);
  }
  assert.equal(R.assess(progress, R.nextCase(progress).id, {}).practice, true);
  const done = R.assess(R.initial(), 'N01', answer(keys.N01)).next;
  assert.equal(R.assess(R.restore(done), 'N02', {}).next.passed, 'N01');
});
test('B4-1 · 중복·잘못된 출처·기존 단원 진도 거절', () => {
  for (const patch of [{source: 'actual'}, {facts: []}, {id: 'N02'}, {facts: R.bank[1].facts}, {answers: ['yes']}]) {
    assert.throws(() => R.validateBank([{...R.bank[0], ...patch}, ...R.bank.slice(1)]));
  }
  for (const name of ['rules', 'storage-rules', 'permission-rules', 'process-rules']) {
    const legacy = require('../' + name + '.js');
    assert.throws(() => R.restore(legacy.initial()));
    assert.throws(() => legacy.restore(R.initial()));
  }
});
const base = {target: 'same', period: 'fresh', deviceCli: 'found', deviceGui: 'found',
  adminCli: 'up', carrierCli: 'lost', operCli: 'DOWN', operGui: 'DOWN',
  v4Cli: 'none', v4Gui: 'dash', v6Cli: 'one', v6Gui: 'one'};
const kinds = data => R.compare(data).map(r => r.kind);
test('B4-1 · 관리 활성과 신호, DOWN 배지와 IPv6 할당은 독립', () => {
  assert.deepEqual(kinds(base), ['match', 'cli', 'cli', 'match', 'hold', 'match']);
  const result = R.compare(base);
  assert.match(result[1].text, /켜짐/);
  assert.match(result[2].text, /감지 안 됨/);
  assert.match(result[4].text, /확정하지/);
  assert.match(R.compare({...base, carrierCli: 'virtual'})[2].text, /판단 제외/);
  assert.equal(kinds({...base, operCli: 'UNKNOWN', operGui: 'UNKNOWN'})[3], 'match');
});
test('B4-1 · 다른 서버나 과거 기록의 대조 중단, 터미널 관찰은 유지', () => {
  for (const patch of [{target: ''}, {target: 'other'}, {period: ''}, {period: 'old'}]) {
    assert.deepEqual(kinds({...base, ...patch}), ['hold', 'cli', 'cli', 'hold', 'hold', 'hold']);
  }
  assert.match(R.compare({...base, period: 'old'})[3].text, /시점 차이/);
  assert.match(R.compare({...base, period: ''})[3].text, /시점 미확인/);
});
test('B4-1 · 대상 행 누락 시 다른 행에 남은 주소를 재사용하지 않음', () => {
  assert.deepEqual(kinds({...base, deviceCli: 'absent'}), ['different', 'hold', 'hold', 'hold', 'hold', 'hold']);
  assert.deepEqual(kinds({...base, deviceGui: ''}), ['hold', 'cli', 'cli', 'hold', 'hold', 'hold']);
  assert(kinds({...base, deviceGui: 'absent', deviceCli: 'absent'}).every(x => x === 'hold'));
});
test('B4-1 · 한 계열의 누락이나 차이가 다른 계열에 영향을 주지 않음', () => {
  for (const value of [undefined, '', null, 'none', 'denied', '__proto__', 'constructor', '<img>', {}]) {
    assert.deepEqual(kinds({...base, v4Gui: value}).slice(4), ['hold', 'match']);
  }
  assert.deepEqual(kinds({...base, v4Gui: 'one', v6Gui: 'many'}).slice(4), ['different', 'different']);
  assert.equal(kinds({...base, v4Cli: 'many', v4Gui: 'many'})[4], 'match');
});
