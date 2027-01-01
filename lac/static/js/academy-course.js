// The sample questions are independent of any live readings. Only case IDs and milestones survive.
import { addStrings, t } from './i18n.js';
import { h, clear } from './ui.js';

export const lessons = [
  ['index', 'services.run-boot', 'S', ['Services', '서비스'],
    ['Both readings say active. What evidence would show a new invocation?', '전후 모두 active입니다. 실행 인스턴스가 바뀐 근거는 무엇일까요?'],
    ['Compare InvocationID and ExecMainStartTimestamp with journal times on the same boot. A new PID alone is insufficient. Read is-enabled separately. Static, masked and runtime-only settings differ.', '같은 부팅에서 InvocationID와 ExecMainStartTimestamp, 저널 시각을 맞추세요. PID만으로는 부족합니다. is-enabled의 static, masked, 런타임 한정 설정은 각각 구분하세요.'],
    [['active → active, same port, PID changed. Is restart proven?', 'active → active, 같은 포트에서 PID만 달라졌습니다. 재시작을 확정할 수 있나요?', 'hold'],
     ['Same unit and boot, new invocation and later start. Different execution?', '같은 유닛·부팅에서 새 InvocationID와 늦은 시작 시각을 확인했습니다. 실행이 달라졌나요?', 'yes'],
     ['is-active = active, is-enabled = disabled. Is it enabled?', 'is-active는 active, is-enabled는 disabled입니다. 자동 시작이 설정돼 있나요?', 'no']]],
  ['storage', 'storage.df', 'D', ['Storage', '저장소'],
    ['The disk grew. Did this directory gain space?', '장치를 늘렸는데 이 경로의 여유 공간은 왜 그대로일까요?'],
    ['Match MAJ:MIN and SOURCE in lsblk and findmnt -T. Follow a partition or LV only if present. Compare all MOUNTPOINTS with df, du, fstab and active swap separately.', 'lsblk와 findmnt -T의 MAJ:MIN·SOURCE를 맞추고 파티션과 LV가 있으면 따라가세요. 직접 만든 파일시스템과 복수 MOUNTPOINTS도 봅니다. df는 전체, du는 경로 합계입니다. fstab과 현재 마운트·스왑을 구분하세요.'],
    [['fstab has /data. Is it mounted now?', 'fstab에 /data가 있습니다. 지금 연결됐나요?', 'hold'],
     ['A disk has ext4 and two mount points. Is a partition required?', '디스크 자체에 ext4와 마운트 두 곳이 있습니다. 파티션이 필수인가요?', 'no'],
     ['findmnt -T shows an LV. Should we check the LV and filesystem sizes?', 'findmnt -T의 SOURCE가 LV입니다. LV와 파일시스템 크기도 확인해야 하나요?', 'yes']]],
  ['permissions', 'permissions.diagnosis', 'P', ['Permissions', '계정·권한'],
    ['Can vi replace a writable file?', '파일은 쓸 수 있는데 vi 저장은 왜 실패할까요?'],
    ['Check id groups, every x in namei -l, parent w+x, stat mode and getfacl mask, sticky bit and default ACL. In a disposable directory compare umask and stat on a new file.', 'id의 보조 그룹, namei -l의 상위 x, 부모 w+x, stat 모드와 getfacl mask, sticky와 기본 ACL을 보세요. 임시 폴더에서 umask를 읽고 새로 만든 파일을 stat으로 확인하세요.'],
    [['Ordinary user, parent r-x only. Can they replace the name?', '일반 사용자에게 부모 r-x만 있습니다. 이름을 교체할 수 있나요?', 'no'],
     ['File mode 0660, no identity or ACL. Can the editor write?', '파일은 0660, 신원과 ACL은 미확인입니다. 쓸 수 있나요?', 'hold'],
     ['Named ACL rw-, mask r--. Is write masked out for that entry?', '이름 지정 ACL rw-, mask r--입니다. 이 항목의 쓰기가 제한되나요?', 'yes']]],
  ['processes', 'processes.evidence', 'T', ['Processes & ports', '프로세스·포트'],
    ['Does a listening port prove that a page works?', '포트가 열려 있으면 원하는 페이지도 열릴까요?'],
    ['Match MainPID to ps PID/PPID and ss local address and owner. Workers can listen too. Compare the same URL and expected status from each location.', 'MainPID와 ps의 PID·PPID, ss의 Local Address와 소유자를 연결하세요. 작업자가 수신할 수도 있습니다. 위치별로 같은 URL과 기대 코드를 대조하세요.'],
    [['Local GET 404. Was there an HTTP response?', '로컬 GET이 404입니다. HTTP 응답이 있었나요?', 'yes'],
     ['LISTEN, owner hidden. Is nginx the owner?', 'LISTEN, 소유자는 미표시입니다. nginx가 소유하나요?', 'hold'],
     ['Required 200, received 503. Was the expected result met?', '기대 200, 실제 503입니다. 기대한 결과인가요?', 'no']]],
  ['network', 'network.interfaces', 'N', ['Link & address', '링크·주소'],
    ['Does UP tell us which addresses are usable?', 'UP만으로 사용할 주소를 알 수 있을까요?'],
    ['Read UP and LOWER_UP flags separately from state. Match inet and inet6 prefixes in ip addr on the same link.', 'ip link의 UP·LOWER_UP 플래그와 state를 나눠 읽고 같은 장치의 ip addr에서 inet·inet6 접두부를 확인하세요.'],
    [['Only flag UP is known. Is IPv4 assigned?', 'UP 플래그만 읽었습니다. IPv4가 있나요?', 'hold'],
     ['Only inet6 ::1 on lo. Is this an IPv4 address?', 'lo에서 inet6 ::1만 보입니다. IPv4 주소인가요?', 'no'],
     ['ip addr lists inet 127.0.0.1/8. Was IPv4 observed?', 'ip addr에 inet 127.0.0.1/8이 있습니다. IPv4를 관찰했나요?', 'yes']]],
  ['routes', 'network.routes', 'R', ['Routes', '경로'],
    ['Which interface will carry this destination?', '이 목적지는 어느 장치를 통할까요?'],
    ['Read dev, via and src in ip route get. Within one ordinary table compare prefix lengths before metric. A direct route need not have a gateway.', 'ip route get의 dev·via·src를 읽으세요. 일반적인 한 표에서는 더 긴 접두부를 먼저 고른 뒤 metric을 봅니다. 직접 경로에는 via가 없을 수 있습니다.'],
    [['Same table, matching /24 and /0. Does /24 win?', '한 표에서 같은 목적지에 /24와 /0이 일치합니다. /24가 우선인가요?', 'yes'],
     ['Only a default route was shown. Is dev for this IP known?', '기본 경로만 봤습니다. 이 IP의 실제 dev를 아나요?', 'hold'],
     ['get shows dev lo. Did it select eth0?', 'get 결과가 dev lo입니다. eth0을 골랐나요?', 'no']]],
  ['names', 'network.names', 'H', ['Names', '이름 해석'],
    ['Did the address come from DNS?', '주소를 얻었다면 DNS가 답한 걸까요?'],
    ['Compare hosts: in nsswitch, getent ahostsv4 and dig A for the same name. Check SERVER, status, ANSWER and time. A stub may cache answers.', 'nsswitch의 hosts 순서와 같은 이름의 getent ahostsv4, dig A를 대조하세요. SERVER·status·ANSWER와 시각을 봅니다. 스텁이 캐시로 답할 수 있습니다.'],
    [['Only getent returned an address. Was DNS used?', 'getent에서 주소만 확인했습니다. DNS를 사용했나요?', 'hold'],
     ['NOERROR, zero answers. Was an A record returned?', 'NOERROR, ANSWER 0입니다. A 레코드를 받았나요?', 'no'],
     ['Same name, different IPv4 sets. Do the two readings differ?', '같은 이름에서 IPv4 집합이 다릅니다. 두 관측이 다른가요?', 'yes']]],
  ['logs', 'operations.logs', 'J', ['Logs & audit', '로그·감사'],
    ['Does an empty result rule out an event?', '조회 결과가 비었다면 사건도 없었을까요?'],
    ['Read journalctl exit, -b, --list-boots, unit, UTC window, permissions and retention. The manager audit covers LAC operations only.', 'journalctl 종료 코드, -b, --list-boots, 유닛, UTC 범위, 권한과 보존 구간을 보세요. 관리 서버의 감사 기록은 LAC 작업만 다룹니다.'],
    [['Only this boot remains. Did an error occur yesterday?', '오늘 부팅만 보존됩니다. 어제 오류가 있었나요?', 'hold'],
     ['Permission denied. Is that a successful empty read?', '권한이 거부됐습니다. 성공한 빈 조회인가요?', 'no'],
     ['15:00 KST and 06:00 UTC on the same day. Same time?', '같은 날 15시 KST와 06시 UTC입니다. 같은 시각인가요?', 'yes']]],
  ['incident', 'incident.report', 'C', ['Incident', '종합 장애 설명'],
    ['Yesterday the site worked. Why is it missing today?', '어제 되던 웹 서비스가 오늘 안 보입니다. 무엇부터 확인할까요?'],
    ['Predict two outcomes. Compare listening and the same two GET paths. Refute each hypothesis with evidence, state alternatives and repeat the identical failing request after recovery.', '가설 두 개가 예측하는 결과를 정하세요. 수신과 두 GET 경로를 대조해 각각의 반증, 남는 가능성, 다음 확인, 복구 뒤 같은 요청의 결과를 설명하세요.'],
    [['Same listener, / returns 200 and /docs 404. Did all HTTP stop?', '같은 수신점에서 /는 200, /docs는 404입니다. HTTP가 모두 멈췄나요?', 'no'],
     ['After repair only / was retried. Is /docs restored?', '복구 뒤 /만 다시 확인했습니다. /docs도 복구됐나요?', 'hold'],
     ['Same location and /docs, 404 → expected 200. Was this request restored?', '같은 위치와 /docs에서 404 → 기대한 200입니다. 이 요청은 복구됐나요?', 'yes']]]
];

lessons.forEach(([, , , name, question, hint, cases], i) => {
  addStrings({['ac.name' + i]: name, ['ac.question' + i]: question, ['ac.hint' + i]: hint});
  cases.forEach(([en, ko], j) => addStrings({['ac.case' + i + j]: [en, ko]}));
});

addStrings({
  'ac.hold': ['Insufficient evidence', '정보 부족'],
  'ac.new': ['Another condition', '다른 조건'],
  'ac.check': ['Check reasoning', '판정하기'],
  'ac.sample': ['Independent check · sample only', '독립 확인 · 교재 표본'],
  'ac.show': ['Reveal · practice only', '해설 보기 · 연습 전환'],
  'ac.evidence': ['Choose a relevant source or its equivalent', '대조할 출처나 동등한 근거를 고르세요'],
  'ac.old': ['Workbook v1 · independent checks', '교재 v1 · 독립 확인'],
  'ac.answer': ['Sample conclusion', '표본 결론'],
  'ac.omitted': ['Select an answer first. No attempt recorded.', '답을 먼저 선택하세요. 시도로 기록하지 않았습니다.'],
  'ac.right': ['Supported by the stated evidence.', '주어진 근거에 맞습니다.'],
  'ac.wrong': ['Reconsider the prediction. Read the indicated columns.', '예상을 다시 검토하세요. 다음 명령과 열을 확인합니다.'],
  'ac.practice': ['Practice · previously seen', '연습 · 이미 본 조건'],
  'ac.private': ['Session only. Storage unavailable or record incompatible.', '저장 제한 또는 기록 형식 불일치 · 이 창에서만 유지합니다.'],
  'ac.pass': ['Independent concept check complete', '독립 개념 확인 완료'],
  'ac.explain': ['Explain in 30 seconds. Equivalent CLI evidence is welcome. Oral review is separate.', '30초 동안 설명하세요. 동등한 명령 근거도 인정합니다. 구두 평가는 별도입니다.'],
  'ac.pending': ['Independent check pending', '독립 확인 전'],
});

// These are equivalent paths to inspect the lesson's evidence, not alternate answers about the live machine.
const sources = [
  ['systemctl show · InvocationID / UnitFileState', 'journalctl -u + systemctl is-enabled', 'df · Use%'],
  ['lsblk + findmnt -T', 'df -hT + findmnt · SOURCE', 'systemctl · MainPID'],
  ['id + namei -l + getfacl', 'id + stat + getfacl', 'ip route · src'],
  ['ss -ltnp + curl', 'lsof -iTCP + HTTP status', 'df · Size'],
  ['ip link + ip addr', 'ip -j address show', 'journalctl --list-boots'],
  ['ip route get', 'ip -j route get', 'lsblk · TYPE'],
  ['getent ahostsv4 + dig A', 'getent ahostsv4 + host -t A', 'stat · UID'],
  ['journalctl --list-boots + --utc', 'journalctl -b -o short-iso + id', 'df · Used'],
  ['ss + curl · URL / status', 'LISTEN + HTTP · location / path / status', 'umask']
];

function previous(i) {
  const [, id, prefix] = lessons[i];
  const lesson = 'lac.' + id;
  const raw = localStorage.getItem(lesson + '.v1');
  if (raw === null) return '';
  const p = JSON.parse(raw);
  const valid = Array.from({length: i === 1 ? 6 : 12}, (_, j) => prefix + String(j + 1).padStart(2, '0'));
  if (p.lesson !== lesson || p.version !== 1 || !Array.isArray(p.seen) || new Set(p.seen).size !== p.seen.length ||
      !p.seen.every(n => valid.includes(n)) || !(p.passed === null || p.seen.includes(p.passed))) throw Error();
  return t('ac.old') + ' · ' + (p.passed || '—');
}

const memory = new Map();
export function assessment(i) {
  const [, , , , , , cases] = lessons[i], key = 'lac.classroom.' + i;
  const warning = h('p.small', {role: 'alert'}), badge = h('b'), card = h('div');
  let state = memory.get(key) || {version: 1, seen: [], passed: null}, limited = false;
  function sync(write = false) {
    if (!limited) {
      try {
        const raw = localStorage.getItem(key);
        if (raw !== null) {
          const p = JSON.parse(raw);
          if (p.version !== 1 || !Array.isArray(p.seen) || !p.seen.every(n => Number.isInteger(n) && cases[n])
              || new Set(p.seen).size !== p.seen.length || !(p.passed === null || p.seen.includes(p.passed))) throw Error();
          state.seen = [...new Set([...state.seen, ...p.seen])];
          state.passed ??= p.passed;
        }
        if (write) localStorage.setItem(key, JSON.stringify(state));
      } catch { limited = true; warning.textContent = t('ac.private'); }
    }
    memory.set(key, state);
    badge.textContent = t(state.passed === null ? 'ac.pending' : 'ac.pass');
  }
  sync();
  const legacy = h('span.small');
  try { legacy.textContent = previous(i); } catch { legacy.textContent = t('ac.private'); }
  const next = n => {
    const fresh = cases.findIndex((_, j) => !state.seen.includes(j));
    return fresh < 0 ? (n + 1) % cases.length : fresh;
  };
  function ask(n) {
    const reply = h('div', {role: 'status'});
    const pick = h('select', {'aria-label': t('ac.sample')}, h('option', {value: ''}, '—'),
      ['yes', 'no', 'hold'].map(v => h('option', {value: v}, t(v === 'hold' ? 'ac.hold' : v))));
    const evidence = h('select', {'aria-label': t('ac.evidence')}, h('option', {value: ''}, t('ac.evidence')),
      [0, 1, 2].map(j => (j + n + i) % 3).map(j => h('option', {value: String(j)}, sources[i][j])));
    function grade(reveal) {
      if (!reveal && (!pick.value || !evidence.value)) { clear(reply, t('ac.omitted')); return; }
      sync();
      const correct = pick.value === cases[n][2] && ['0', '1'].includes(evidence.value), practice = state.seen.includes(n) || reveal;
      if (!practice && correct) state.passed ??= n;
      if (!state.seen.includes(n)) state.seen.push(n);
      sync(true);
      clear(reply, practice ? h('p', t('ac.practice')) : null, h('b', t(reveal ? 'ac.show' : correct ? 'ac.right' : 'ac.wrong')),
        h('p', t('ac.answer'), ' · ', t(cases[n][2] === 'hold' ? 'ac.hold' : cases[n][2])),
        h('p', t('ac.hint' + i)), h('p', t('ac.explain')),
        h('button.btn', {onclick: () => ask(next(n))}, t('ac.new')));
    }
    clear(card, h('p', t('ac.case' + i + n)), state.seen.includes(n) ? h('b', t('ac.practice')) : null,
      h('div.ac-tools', pick, evidence, h('button.btn.primary', {onclick: () => grade(false)}, t('ac.check')),
        h('button.btn', {onclick: () => grade(true)}, t('ac.show'))), reply);
  }
  ask(next(-1));
  return h('details.ac-practice', h('summary', t('ac.sample'), ' · ', badge), legacy, warning, card);
}
