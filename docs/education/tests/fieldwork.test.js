const test = require('node:test');
const assert = require('node:assert/strict');
const W = require('../workbook.js');

function verify(name, prefix, keys) {
  const r = require('../' + name + '.js');
  test(name + ' · 12개 독립 기대값과 세 축의 오답, 재시도', () => {
    assert.equal(r.bank.length, 12);
    assert.equal(keys.length, 12);
    keys.forEach((value, i) => {
      const id = prefix + String(i + 1).padStart(2, '0');
      const [conclusion, basis, check] = value.split(' ');
      const answer = {conclusion, basis, check};
      assert.equal(r.assess(r.initial(), id, answer).next.passed, id);
      for (const k of Object.keys(answer)) {
        const other = Object.keys(r.axes[k].choices).find(c => c !== answer[k]);
        for (const v of [other, '']) {
          const result = r.assess(r.initial(), id, {...answer, [k]:v});
          assert.deepEqual(result.wrong, [k]);
          assert.equal(r.assess(result.next, id, answer).next.passed, null);
        }
      }
    });
  });
  test(name + ' · 자료 오류와 다른 단원 차단, 해설 뒤 복습', () => {
    for (const patch of [{source:'actual'}, {facts:[]}, {id:r.bank[1].id}, {answers:[]}]) {
      assert.throws(() => r.validateBank([{...r.bank[0],...patch}, ...r.bank.slice(1)]));
    }
    assert.throws(() => r.restore(require('../network-rules.js').initial()));
    let state = r.initial();
    for (const q of r.bank) state = r.assess(state,q.id,{},true).next;
    assert.equal(state.passed,null);
    assert(r.assess(state,r.nextCase(state).id,{}).practice);
  });
  test(name + ' · CLI·GUI 대조 조건과 결측 보류', () => {
    for (const row of r.rows) {
      const [a,b] = Object.keys(row.values);
      assert.equal(W.compareRow(row,'same',a,a).kind,'match');
      assert.equal(W.compareRow(row,'same',a,b).kind,'different');
      for (const v of ['', 'denied', 'dash', '__proto__',null]) assert.equal(W.compareRow(row,'same',a,v).kind,'hold');
      assert.equal(W.compareRow(row,'different',a,a).kind,'hold');
    }
  });
  test(name + ' · 연습 조건과 읽지 못한 필드', () => {
    for (const [, ...args] of r.scenes) {
      assert.equal(args.length, r.fields.length);
      const result = r.evaluate(...args);
      assert(result.steps.length && result.reason && result.lines.length);
      args.forEach((v,i) => {
        assert(Object.hasOwn(r.fields[i][2],v));
        for (const bad of ['', null, 'constructor', '<img>']) {
          const copy = args.slice();
          copy[i] = bad;
          assert(r.evaluate(...copy).hold);
        }
      });
    }
  });
  return r;
}

const routes = verify('routes','R',[
  'no prefix table','yes metric cost','hold get get','no via hop',
  'yes src src','hold reach response','hold scope get','no prefix table',
  'yes get get','yes via hop','hold src src','no prefix table'
]);
test('B4-2 · 목적지와 후보 12조합에서 최장 일치 우선, 같은 길이만 metric 적용', () => {
  for (const dest of ['inside','outside']) for (const fallback of ['on','off']) {
    const other = fallback === 'on' ? '가' : null;
    const expected = dest === 'inside' ? [other,'나','다'] : [other,other,other];
    assert.deepEqual(['none','one','two'].map(n => routes.evaluate(dest,n,fallback).winner), expected);
  }
});

const names = verify('names','H',[
  'hold order order','no record answer','yes status answer','no scope scope',
  'hold config answer','yes unique count','no order order','hold status answer',
  'yes status answer','no record answer','no config answer','hold scope scope'
]);
test('B4-3 · 파일 우선 성공, DNS 경로의 A 없음·이름 부재·시간 초과 구분', () => {
  const replies = ['a','b','empty','nx','timeout'];
  assert(replies.every(v=>names.evaluate('found',v).system === '주소 가'));
  assert.deepEqual(replies.map(v=>names.evaluate('absent',v).system),
    ['주소 가','주소 나','A 행 없음','이름 부재 응답','응답 미확인']);
});

const logs = verify('logs','J',[
  'yes time time','hold permission permission','no filter filter','hold retention boots',
  'no unit target','yes source audit','hold source journal','hold filter filter',
  'no filter filter','no time time','yes retention boots','hold source audit'
]);
test('B5 · 같은 순간과 다른 시간대, 부팅·심각도·보존·권한 및 감사 출처 구분', () => {
  for(const zone of ['kst','utc']) {
    assert.equal(logs.evaluate('web',zone,'full').result,'경고 1건');
    for(const access of ['denied','expired']) assert.equal(logs.evaluate('web',zone,access).result,'판단 보류');
    for(const access of ['boot','priority']) assert.equal(logs.evaluate('web',zone,access).result,'조건에서 제외');
  }
  assert.equal(logs.evaluate('web','wrong','full').result,'조건에서 제외');
  assert.equal(logs.evaluate('audit','kst','full').result,'출처 다름');
  assert.equal(logs.evaluate('other','kst','full').result,'대상 다름');
});

const incident = verify('incident','C',[
  'hold scope align','no response request','yes socket owner','no state unit',
  'hold name names','hold logs logs','hold route route','no response request',
  'yes scope align','yes state unit','hold socket owner','yes response request'
]);
test('B6 · 가설별 반증과 보류, 충돌·다른 대상, 독립적으로 남은 근거', () => {
  for (const [pid,reply,a,b] of [
    ['yes','split','반박','지지'], ['yes','both','반박','반박'], ['yes','timeout','반박','보류'],
    ['no','timeout','지지','보류'], ['no','split','보류','보류'], ['hidden','missing','보류','보류'],
    ['hidden','both','반박','반박'], ['yes','','반박','보류']
  ]) {
    const result = incident.evaluate('same',pid,reply);
    assert.deepEqual([result.a,result.b],[a,b]);
    const mixed = incident.evaluate('mixed',pid,reply);
    assert.deepEqual([mixed.a,mixed.b],['보류','보류']);
  }
  assert.match(incident.evaluate('same','no','both').reason,/충돌/);
});
test('B6 · 3분 타이머 경계와 종료', () => {
  assert.deepEqual([180000,179999,60000,59000,10,0,-1000].map(incident.clock),
    ['03:00','03:00','01:00','00:59','00:01','00:00','00:00']);
});
