(function (root) {
  'use strict';
  const cases = typeof module === 'undefined' ? root.Cases : require('./cases.js');

  function octal(value, basic = false) {
    if (typeof value !== 'string' || !/^[0-7]{3,4}$/.test(value) || basic && value.length === 4 && value[0] !== '0') {
      throw Error(basic ? '0부터 7까지 세 자리로 적으세요. 맨 앞에 0을 하나 더 붙일 수 있습니다.' : '0부터 7까지의 숫자로 세 자리 또는 네 자리를 입력하세요.');
    }
    return parseInt(value, 8);
  }
  const digits = n => n.toString(8).padStart(4, '0');
  const rwx = bits => ['r', 'w', 'x'].map((char, i) => bits & (4 >> i) ? char : '-').join('');
  function describe(value, dir) {
    const n = octal(value);
    const parts = [6, 3, 0].map(shift => rwx((n >> shift) & 7));
    const symbolic = parts.map((chars, i) => {
      if (!(n & (0o4000 >> i))) return chars;
      const letter = i === 2 ? 't' : 's';
      return chars.slice(0, 2) + (chars[2] === 'x' ? letter : letter.toUpperCase());
    });
    const special = [];
    if (n & 0o4000) special.push(dir ? 'SUID · Linux에서 디렉터리에 실행 파일의 SUID 효과를 적용하지 않습니다.'
      : 'SUID · 적용 가능한 실행 파일에서는 실행 프로세스의 유효 UID가 파일 소유자의 UID로 바뀔 수 있습니다.');
    if (n & 0o2000) special.push(dir ? 'SGID · 새 항목은 부모의 그룹을 물려받고 하위 디렉터리에는 SGID도 이어집니다.'
      : 'SGID · 적용 가능한 실행 파일에서 유효 GID가 파일 그룹의 GID로 바뀔 수 있습니다.');
    if (n & 0o1000) special.push(dir ? 'Sticky · 쓰기와 탐색이 가능해도 다른 사람 항목의 삭제·이름 변경이 제한됩니다. 항목 소유자, 디렉터리 소유자, 적절한 특권 보유자가 예외입니다.'
      : 'Sticky · 여기서는 일반 파일에 디렉터리의 삭제 제한을 적용하지 않습니다.');
    return {octal: digits(n), symbolic: (dir ? 'd' : '-') + symbolic.join(''), parts, special};
  }
  function creation(requested, mask, defaultAcl) {
    const request = octal(requested, true);
    const blocked = octal(mask, true);
    if (defaultAcl !== false) return null;
    return digits(request & ~blocked);
  }

  // Only compare ordinary DAC mode bits in a stated local, non-privileged context.
  function operation({file, folder, role, parentRole, acl, action, ancestor}) {
    const roles = {owner: 6, group: 3, other: 0};
    const hold = {state: 'hold', reason: '판단 보류 · 신원, 경로 또는 ACL을 먼저 확인하세요.'};
    if (acl !== 'none' || !Object.hasOwn(roles, parentRole)
        || !['yes', 'no'].includes(ancestor) || !['read', 'write', 'create', 'rename', 'list'].includes(action)) return hold;
    const parent = octal(folder);
    const path = (parent >> roles[parentRole]) & 7;
    const deny = reason => ({state: 'deny', reason});
    const permit = reason => ({state: 'allow', reason});
    if (ancestor === 'no') return deny('더 위의 디렉터리에서 x가 빠져 경로를 통과할 수 없습니다.');
    if (action === 'list') return path & 4 ? permit('부모에 r이 있어 이름 목록을 읽을 수 있습니다. 개별 항목을 찾으려면 x도 필요합니다.')
      : deny('디렉터리 이름 목록을 읽는 r이 없습니다.');
    if (!(path & 1)) return deny('부모 디렉터리의 x가 없어 이름으로 항목에 접근할 수 없습니다.');
    if (action === 'create' || action === 'rename') {
      if (!(path & 2)) return deny('부모 디렉터리의 w가 없어 항목을 변경할 수 없습니다.');
      if (action === 'rename' && (parent & 0o1000) && parentRole !== 'owner') {
        if (!Object.hasOwn(roles, role)) return {state: 'hold', reason: '판단 보류 · Sticky 디렉터리에서는 파일 소유자도 확인하세요.'};
        if (role !== 'owner') return deny('Sticky 디렉터리에서 파일과 부모 어느 쪽의 소유자도 아닙니다.');
      }
      return permit('부모의 w와 x로 디렉터리 항목을 바꿀 수 있습니다. 파일의 내용 쓰기 권한은 따로 봅니다.');
    }
    if (!Object.hasOwn(roles, role)) return hold;
    const access = (octal(file) >> roles[role]) & 7;
    const [bit, label] = action === 'read' ? [4, 'r'] : [2, 'w'];
    return access & bit ? permit('부모를 통과하고 선택한 파일 권한에 ' + label + '이 있습니다.')
      : deny('적용되는 파일 권한에 ' + label + '이 없습니다. 더 넓은 다른 열로 넘어가지 않습니다.');
  }

  const rows = [
    {id: 'userId', cli: 'id -u ↔ passwd의 UID', gui: '사용자 상세 UID ↔ 셸 UID', values: {equal: '같음', different: '다름'},
      hint: '실행 중인 계정과 조회한 계정이 같은지 확인하세요.'},
    {id: 'primary', cli: 'id -g ↔ passwd의 GID', gui: '사용자 상세 GID ↔ 셸 GID', values: {equal: '같음', different: '다름'},
      hint: '기본 그룹과 현재 프로세스의 유효 그룹을 나눠 보세요.'},
    {id: 'member', cli: 'id -G · 특정 그룹이 있는가?', gui: '그룹 · 멤버에 있는가?', values: {yes: '목록에 있음', no: '목록에서 못 찾음'},
      hint: '셸의 그룹과 계정 DB의 기본·보조 그룹을 따로 확인하세요.'},
    {id: 'owner', cli: 'stat · 소유 UID와 내 UID', gui: '소유권 · 소유자와 내 계정', values: {yes: '같음', no: '다름'},
      hint: '이름을 UID로 대응시키고 같은 경로인지 확인하세요.'},
    {id: 'mode', cli: 'stat · 모드', gui: '권한 (chmod) · 모드',
      values: Object.fromEntries(['0440', '0600', '0640', '0644', '0700', '0750', '0755', '0770', '1777', '2770', '3770'].map(mode => [mode, mode])),
      hint: '상세에서 다시 읽고 목록에 없는 모드는 종이에 적으세요.'},
    {id: 'parentX', cli: 'ls -ld · 부모의 해당 x', gui: '부모 선택 → 권한·ACL · x', values: {yes: '있음', no: '없음'},
      hint: '상위 디렉터리에도 x가 있어야 경로를 통과합니다.'},
    {id: 'accessList', cli: 'getfacl · 접근 ACL의 mask', gui: '파일 상세 → getfacl · mask',
      values: {yes: '있음', no: '조회했으나 없음'}, hint: '부분 조회나 기본 ACL과의 혼동에 주의하세요.'}
  ];

  const axes = {
    outcome: {label: '① 요청한 동작은?', hint: '주어진 정보로 말할 수 있는 한계를 확인하세요.',
      choices: {allow: '예 · 조건 충족', deny: '아니요 · 조건 불충족', wait: '결정할 근거 부족'}},
    basis: {label: '② 핵심 근거는?', hint: '어디에서 판단이 갈리는지 찾으세요.',
      choices: {path: '부모의 경로 탐색 x', entry: '부모의 항목 변경 w와 x', bits: '파일에 적용되는 권한 한 묶음',
        session: '현재 셸과 계정 DB의 차이', acl: 'ACL과 마스크', sticky: 'Sticky와 소유자', policy: 'sudo 정책',
        mask: '생성 요청과 umask', inherit: '부모 디렉터리의 SGID'}},
    proof: {label: '③ 우선 대조할 자료는?', hint: '해당 근거를 확인할 수 있는 자료를 선택하세요.',
      choices: {parent: '부모 디렉터리의 모드와 소유권', file: '파일의 소유권과 모드', identity: 'id와 getent의 그룹 정보',
        acl: 'getfacl의 접근 항목과 mask', rules: '강사가 확인한 사용자·대상·명령별 정책',
        creation: '생성한 셸의 umask와 생성 요청 모드'}}
  };
  const items = [
    ['P01', '지정한 경로로 파일 내용을 읽을 수 있을까요?', ['파일 소유자이며 파일은 0600입니다.', '부모도 내 소유이며 0644입니다.'], ['deny', 'path', 'parent'],
      '부모 0644에서 소유자 칸은 rw-입니다. 이름 목록은 읽어도 x가 없어 그 안의 파일을 경로로 열 수 없습니다.'],
    ['P02', '편집기가 같은 폴더에 새 임시 파일을 만들 수 있을까요?', ['기존 파일은 내 소유이며 0660입니다.', '부모는 내 소유이며 0550입니다.'], ['deny', 'entry', 'parent'],
      '기존 내용에 쓰는 동작과 새 이름을 만드는 동작은 다릅니다. 부모의 소유자 칸에 w가 없습니다.'],
    ['P03', '현재 셸이 그룹 권한으로 파일을 읽을 수 있을까요?', ['파일은 0640이고 다른 사람 소유입니다.', '계정 DB에는 해당 그룹이 있지만 현재 셸의 그룹은 아직 읽지 못했습니다.'], ['wait', 'session', 'identity'],
      '계정 정보만으로 이미 실행 중인 셸의 보조 그룹을 확정할 수 없습니다. id와 계정을 지정한 조회를 비교하세요.'],
    ['P04', '그룹 멤버가 파일에 쓸 수 있을까요?', ['소유자가 아니며 소유 그룹만 일치합니다.', '접근 ACL의 그룹은 rw-, 마스크는 r--입니다. 다른 일치 항목은 없습니다.'], ['deny', 'acl', 'acl'],
      '그룹 항목은 mask를 넘지 못합니다. 교집합은 r--이므로 쓰기 비트가 빠집니다.'],
    ['P05', '다른 사람의 파일 이름을 바꿀 수 있을까요?', ['부모는 1777이고 파일은 0666입니다.', '부모와 파일 모두 다른 사람 소유입니다.'], ['deny', 'sticky', 'parent'],
      '부모의 w와 x만으로는 부족합니다. Sticky가 있어 일반 사용자는 해당 항목이나 디렉터리의 소유자인지 확인해야 합니다.'],
    ['P06', '다른 계정으로 지정한 관리 명령을 실행할 수 있을까요?', ['셸에 sudo 그룹이 보입니다.', '해당 사용자와 명령에 관한 정책은 읽지 못했습니다.'], ['wait', 'policy', 'rules'],
      '그룹명은 특정 명령을 위임받았다는 증거가 아닙니다. sudo의 대상 계정과 명령별 규칙을 확인해야 합니다.'],
    ['P07', '새 파일을 소유 그룹의 다른 멤버가 읽을 수 있을까요?', ['생성 요청은 0666, 생성한 프로세스의 umask는 0077입니다.', '기본 ACL이 없고 생성 뒤 모드를 바꾸지 않았습니다.'], ['deny', 'mask', 'creation'],
      '0666에서 0077에 해당하는 비트를 끄면 0600입니다. 그룹 읽기 비트가 없습니다.'],
    ['P08', '새 파일이 부모 디렉터리의 그룹을 물려받을까요?', ['일반적인 Linux 파일시스템에서 부모는 2770입니다.', '현재 셸의 유효 GID와 다른 부모 그룹에 속하고 새 파일 생성은 성공했습니다.'], ['allow', 'inherit', 'parent'],
      '디렉터리 SGID는 새 항목의 그룹 선택에 영향을 줍니다. 그룹 쓰기 권한까지 자동으로 더하지 않습니다.'],
    ['P09', '소유자가 직접 파일에 쓸 수 있을까요?', ['파일은 0466입니다.', '사용자는 파일 소유자이면서 소유 그룹에도 속합니다.'], ['deny', 'bits', 'file'],
      '소유자는 첫 칸 r--의 적용을 받습니다. 그룹과 기타에 w가 있어도 합쳐 쓰지 않습니다.'],
    ['P10', '기존 파일의 이름을 같은 폴더 안에서 바꿀 수 있을까요?', ['파일은 다른 사람 소유의 0400입니다.', '부모는 0770이고 현재 셸이 그 그룹에 속합니다. Sticky는 없습니다.'], ['allow', 'entry', 'parent'],
      '이름은 부모 디렉터리의 항목입니다. 이 조건에서는 파일에 대한 읽기나 쓰기 권한까지 요구하지 않습니다.'],
    ['P11', '이름을 아는 파일을 열어 읽을 수 있을까요?', ['파일은 0644입니다.', '부모는 내 소유이고 0111입니다.'], ['allow', 'path', 'parent'],
      '목록을 읽는 r이 없어도 경로를 탐색하는 x와 파일 읽기 권한은 있습니다.'],
    ['P12', '이 파일의 이름 있는 사용자 항목으로 쓸 수 있을까요?', ['확장 ACL이 있고 소유자는 다릅니다.', '일치하는 사용자 항목과 mask를 조회하지 못했습니다.'], ['wait', 'acl', 'acl'],
      '모드의 그룹 자리가 ACL 마스크일 수 있습니다. 사용자 항목과 마스크를 모두 읽기 전에는 보류합니다.']
  ];
  const api = {...cases.build('lac.permissions.diagnosis', 'P', 12, axes, items), rows, describe, creation, operation, rwx};
  if (typeof module !== 'undefined') module.exports = api;
  else root.PermissionLesson = api;
})(globalThis);
