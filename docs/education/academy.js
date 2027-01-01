// Shared checks for anonymous, local practice. No DOM access in the grading functions.
(function (root) {
  'use strict';
  function quiz(lesson, version, bank, answerFor) {
    const known = id => bank.some(q => q.id === id);
    function initial() { return {lesson, version, seen: [], passed: null}; }
    function restore(data) {
      if (data?.lesson !== lesson || data.version !== version || !Array.isArray(data.seen)
          || new Set(data.seen).size !== data.seen.length || !data.seen.every(known)
          || !(data.passed === null || known(data.passed) && data.seen.includes(data.passed))) {
        throw Error('진도 형식을 확인할 수 없습니다.');
      }
      return {lesson, version, seen: [...data.seen], passed: data.passed};
    }
    function assess(progress, id, answers, reveal = false) {
      const next = restore(progress);
      const q = bank.find(item => item.id === id);
      if (!q) throw Error('문항 자료를 읽을 수 없습니다.');
      const {expected, hints} = answerFor(q);
      const axes = Object.keys(expected);
      if (!axes.length || axes.some(key => !expected[key] || !hints[key])) throw Error('판정 근거가 빠졌습니다.');
      const wrong = axes.filter(key => answers?.[key] !== expected[key]);
      const practice = reveal || next.seen.includes(id);
      if (!next.seen.includes(id)) next.seen.push(id);
      if (!practice && !wrong.length && !next.passed) next.passed = id;
      return {next, practice, correct: !wrong.length && !reveal, wrong, hints};
    }
    function nextCase(progress, previous) {
      const index = bank.indexOf(previous);
      const rotated = [...bank.slice(index + 1), ...bank.slice(0, index + 1)];
      return rotated.find(q => !progress.seen.includes(q.id)) || rotated[0];
    }
    return {lesson, version, bank, initial, restore, assess, nextCase};
  }

  function journal(rules, warning, status) {
    const key = rules.lesson + '.v' + rules.version;
    let progress = rules.initial(), memoryOnly = false;
    function warn() {
      memoryOnly = true;
      warning.hidden = false;
      warning.textContent = '저장소가 제한되었거나 기록 형식이 다릅니다. 이 창에서만 진도를 유지합니다. 새로 열면 독립 확인 이력이 이어지지 않을 수 있어요.';
    }
    function display() {
      status.textContent = '개념 확인 ' + (progress.passed ? '완료 · ' + progress.passed : '미완료')
        + '　|　실제 환경·강사 확인 미실시';
    }
    function sync() {
      if (memoryOnly) return;
      try {
        const saved = localStorage.getItem(key);
        if (saved === null) localStorage.setItem(key, JSON.stringify(progress));
        else {
          const other = rules.restore(JSON.parse(saved));
          progress.seen = [...new Set([...other.seen, ...progress.seen])];
          progress.passed ||= other.passed;
        }
      } catch { warn(); }
      display();
    }
    function check(id, answers, reveal) {
      sync();
      const result = rules.assess(progress, id, answers, reveal);
      progress = result.next;
      display();
      if (!memoryOnly) {
        try { localStorage.setItem(key, JSON.stringify(progress)); } catch { warn(); }
      }
      return result;
    }
    warning.hidden = true;
    sync();
    return {
      check,
      seen: id => progress.seen.includes(id),
      exhausted: () => progress.seen.length === rules.bank.length,
      next(previous) { sync(); return rules.nextCase(progress, previous); }
    };
  }
  const api = {quiz, journal};
  if (typeof module !== 'undefined') module.exports = api;
  else root.Academy = api;
})(globalThis);
