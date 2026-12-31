const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../storage-rules.js');
const S = require('../rules.js');

const key = [
  ['D01', 'part', 'no', 'offline', 'fstab'],
  ['D02', 'lv', 'yes', 'source', 'swap'],
  ['D03', 'whole', 'unknown', 'unknown', 'fstab'],
  ['D04', 'part', 'yes', 'source', 'fstab'],
  ['D05', 'whole', 'no', 'offline', 'swap'],
  ['D06', 'lv', 'unknown', 'unknown', 'swap']
];
for (const [id, layer, mount, reason, separate] of key) {
  test(id + ' · ' + layer + ' / ' + mount + ' / ' + separate, () => {
    const correct = {layer, mount, reason, separate};
    assert.equal(R.assess(R.initial(), id, correct).next.passed, id);
    for (const alt of [{layer: 'gpt'}, {reason: 'empty'}, {mount: ''}, {separate: 'df'}]) {
      const failed = R.assess(R.initial(), id, {...correct, ...alt});
      assert.equal(failed.next.passed, null);
      assert.equal(R.assess(failed.next, id, correct).next.passed, null);
    }
    const seen = R.assess(R.initial(), id, {}, true);
    assert.equal(R.assess(seen.next, id, correct).practice, true);
    assert.notEqual(R.nextCase(seen.next).id, id);
  });
}
test('B1 · missing sources, aliases and observations cannot imply an empty disk', () => {
  const same = {same: 'yes', terminal: 'yes', lac: 'yes', df: 'yes'};
  assert.match(R.compare(same), /일치함/);
  assert.match(R.compare({...same, terminal: 'no', lac: 'no', df: 'no'}), /데이터가 없거나.*결론 내릴 수 없/);
  assert.match(R.compare({...same, df: 'no'}), /입력 차이/);
  assert.match(R.compare({...same, same: 'no'}), /비교 중단/);
  for (const name of ['terminal', 'lac', 'df']) assert.match(R.compare({...same, [name]: ''}), /판단 보류/);
});
test('B1 · separate journals, complete bank and valid source required', () => {
  assert.throws(() => R.restore(S.initial()));
  assert.throws(() => S.restore(R.initial()));
  assert.throws(() => R.assess(R.initial(), 'S01', {}));
  assert.throws(() => R.validateBank([]));
  assert.throws(() => R.validateBank([R.bank[1], ...R.bank.slice(1)]));
  assert.throws(() => R.validateBank([{...R.bank[0], source: null}, ...R.bank.slice(1)]));
});
