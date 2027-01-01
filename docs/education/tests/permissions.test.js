const test = require('node:test');
const assert = require('node:assert/strict');
const R = require('../permission-rules.js');
const W = require('../workbook.js');

const answers = {
  P01: ['deny', 'path', 'parent'], P02: ['deny', 'entry', 'parent'], P03: ['wait', 'session', 'identity'],
  P04: ['deny', 'acl', 'acl'], P05: ['deny', 'sticky', 'parent'], P06: ['wait', 'policy', 'rules'],
  P07: ['deny', 'mask', 'creation'], P08: ['allow', 'inherit', 'parent'], P09: ['deny', 'bits', 'file'],
  P10: ['allow', 'entry', 'parent'], P11: ['allow', 'path', 'parent'], P12: ['wait', 'acl', 'acl']
};
test('B2 · 독립 정답표 12개와 각 축 단독 오답', () => {
  assert.deepEqual(R.bank.map(q => q.id), Object.keys(answers));
  for (const [id, [outcome, basis, proof]] of Object.entries(answers)) {
    const input = {outcome, basis, proof};
    assert.equal(R.assess(R.initial(), id, input).next.passed, id);
    for (const key of Object.keys(input)) {
      const result = R.assess(R.initial(), id, {...input, [key]: null});
      assert.deepEqual(result.wrong, [key]);
      assert.equal(result.next.passed, null);
    }
  }
});

test('B2 · 복습 구분, 완료 유지, 누락·오염된 자료와 다른 단원 거부', () => {
  const view = R.assess(R.initial(), 'P01', {}, true);
  const correct = {outcome: 'deny', basis: 'path', proof: 'parent'};
  assert.equal(R.assess(view.next, 'P01', correct).next.passed, null);
  assert.equal(R.nextCase(view.next).id, 'P02');
  const done = R.assess(R.initial(), 'P01', correct);
  assert.equal(R.assess(done.next, 'P01', {}).next.passed, 'P01');
  assert.throws(() => R.restore({...done.next, lesson: 'lac.storage.df'}));
  assert.throws(() => R.validateBank(R.bank.slice(1)));
  for (const patch of [{source: 'linux'}, {id: 'P02'}, {facts: R.bank[3].facts}, {answers: []}, {explanation: ''}]) {
    assert.throws(() => R.validateBank([{...R.bank[0], ...patch}, ...R.bank.slice(1)]));
  }
});

test('B2 · 0000부터 7777까지 일반 파일과 디렉터리 표기 역산', () => {
  const expected = ['---', '--x', '-w-', '-wx', 'r--', 'r-x', 'rw-', 'rwx'];
  for (let n = 0; n < 4096; n++) {
    const mode = n.toString(8).padStart(4, '0');
    const parts = mode.slice(1).split('').map(digit => expected[digit]);
    let value = parts.join('').split('');
    for (const [flag, pos, lower, upper] of [[4, 2, 's', 'S'], [2, 5, 's', 'S'], [1, 8, 't', 'T']]) {
      if (Number(mode[0]) & flag) value[pos] = value[pos] === 'x' ? lower : upper;
    }
    assert.equal(R.describe(mode, false).symbolic, '-' + value.join(''));
    assert.equal(R.describe(mode, true).symbolic, 'd' + value.join(''));
  }
  assert.equal(R.describe('640', false).octal, '0640');
  assert.equal(R.describe('3770', true).symbolic, 'drwxrws--T');
});

test('B2 · 마스크는 비트 차단, 선행 0 허용, 기본 ACL이 없을 때만 계산', () => {
  for (const [request, mask, result] of [['0666','027','0640'], ['777','0027','0750'], ['0644','022','0644'],
    ['666','077','0600'], ['666','777','0000'], ['600','000','0600']]) {
    assert.equal(R.creation(request, mask, false), result);
  }
  for (const flag of [true, undefined, null]) assert.equal(R.creation('0666', '027', flag), null);
  assert.throws(() => R.creation('4755', '027', false));
  assert.throws(() => R.creation('0666', '1027', false));
});

test('B2 · 숫자 오입력, 긴 문자열, 태그와 제어문자 거부', () => {
  for (const bad of [600, null, {}, '', '77', ' 755', '0644\n', '0755\0', '77777', '678', '<img>', '0'.repeat(50000)]) {
    assert.throws(() => R.describe(bad, false));
    assert.throws(() => R.creation('0666', bad, false));
  }
});

const base = {file: '0640', folder: '0500', role: 'owner', parentRole: 'owner', ancestor: 'yes', acl: 'none', action: 'write'};
const state = patch => R.operation({...base, ...patch}).state;
test('B2 · 파일 내용과 항목 변경, 열람과 탐색, 조상, 적용 권한 묶음', () => {
  assert.equal(state({}), 'allow');
  assert.equal(state({action: 'create'}), 'deny');
  assert.equal(state({action: 'list', folder: '0600'}), 'allow');
  assert.equal(state({action: 'read', folder: '0600'}), 'deny');
  assert.equal(state({action: 'read', folder: '0100'}), 'allow');
  assert.equal(state({action: 'list', folder: '0100'}), 'deny');
  assert.equal(state({action: 'rename', folder: '0700', file: '0440'}), 'allow');
  assert.equal(state({action: 'rename', folder: '0700', ancestor: 'no'}), 'deny');
  assert.equal(state({file: '0466'}), 'deny');
  assert.equal(state({file: '0406', role: 'group'}), 'deny');
  assert.equal(state({file: '0406', role: 'other'}), 'allow');
});
test('B2 · Sticky의 소유자 예외와 ACL·모르는 신원 보류', () => {
  const shared = {action: 'rename', folder: '1777', role: 'group', parentRole: 'other'};
  assert.equal(state(shared), 'deny');
  assert.equal(state({...shared, role: 'owner'}), 'allow');
  assert.equal(state({...shared, parentRole: 'owner'}), 'allow');
  assert.equal(state({...shared, folder: '0777'}), 'allow');
  for (const patch of [{acl: 'yes'}, {role: 'constructor'}, {parentRole: ''}, {action: ''}, {ancestor: null}]) {
    assert.equal(state(patch), 'hold');
  }
});
test('B2 · CLI와 GUI 입력의 일치와 실제 권한 확인을 분리', () => {
  assert.equal(R.rows.length, 7);
  for (const row of R.rows) {
    const [a, b] = Object.keys(row.values);
    assert.equal(W.compareRow(row, 'same', a, a).kind, 'match');
    assert.equal(W.compareRow(row, 'same', a, b).kind, 'different');
    for (const value of ['denied', '', '<b>', '__proto__']) assert.equal(W.compareRow(row, 'same', a, value).kind, 'hold');
    assert.equal(W.compareRow(row, 'different', a, a).kind, 'hold');
  }
});

test('B2 · 이름을 다룰 때 파일 모드 불필요, Sticky에서는 소유자 확인', () => {
  const missing = {file: '', role: '', folder: '0700'};
  for (const action of ['create', 'list', 'rename']) {
    assert.equal(state({...missing, action}), 'allow');
    assert.equal(state({...missing, action, role: 'owner'}), 'allow');
  }
  assert.equal(state({...missing, action: 'read'}), 'hold');
  assert.equal(state({...missing, folder: '1777', parentRole: 'other', action: 'rename'}), 'hold');
  assert.equal(state({...missing, folder: '1777', parentRole: 'owner', action: 'rename'}), 'allow');
  assert.equal(state({...missing, folder: '0500', action: 'create'}), 'deny');
});
