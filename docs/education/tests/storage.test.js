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

test('B1 · different source labels share a meaning only within a row', () => {
  const {compareRow} = require('../workbook.js');
  const table = R.rows.find(r => r.id === 'tableType');
  assert.equal(table.guiValues.dos, 'MBR');
  assert.equal(compareRow(table, 'same', 'dos', 'dos').kind, 'match');
  assert.equal(compareRow(table, 'same', 'gpt', 'dos').kind, 'different');
  assert.equal(compareRow(table, 'same', 'ext4', 'ext4').kind, 'hold');
  assert.match(compareRow(table, 'different', 'dos', 'dos').text, /비교 중단/);
  assert.match(compareRow(table, 'same', 'denied', 'gpt').text, /권한 부족/);
  for (const row of R.rows) {
    for (const v of [null, undefined, '', 'unknown', 'constructor', '__proto__']) {
      assert.equal(compareRow(row, 'same', v, v).kind, 'hold');
    }
  }
});

test('B1 · current mount, fstab and automount do not substitute for each other', () => {
  for (const state of ['mounted', 'detached', '']) {
    const normal = R.mountPlan(state, 'defaults');
    assert.match(normal[1], /기본 자동 연결 대상/);
    assert.match(R.mountPlan(state, 'noauto')[1], /기본 자동 연결에서 빠/);
    assert.match(R.mountPlan(state, 'automount')[1], /접근할 때/);
    assert.match(R.mountPlan(state, '')[1], /확인하지 못/);
    assert.equal(normal[0], R.mountPlan(state, 'noauto')[0]);
  }
  assert.match(R.mountPlan('', 'defaults')[0], /보류/);
  assert.match(R.mountPlan('mounted', 'noauto')[0], /현재 마운트됨/);
  assert.match(R.mountPlan('detached', 'defaults')[0], /연결 없음/);
});
