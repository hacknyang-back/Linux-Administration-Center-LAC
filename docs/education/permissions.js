(function () {
  'use strict';
  const R = PermissionLesson, W = Workbook;
  const $ = id => document.getElementById(id);
  W.observations($('permissionPairs'), R.rows, '서버·시점·계정과 파일을 맞췄나요?');
  W.practice($('readingCheck'), [
    ['parentCheck', '부모 0500에서 소유자가 새 이름을 만들 때 부족한 비트는?', {r: '읽기 r', w: '쓰기 w', x: '탐색 x'}, 'w',
      '5를 4와 1로 나누고 디렉터리 권한을 읽어 보세요.', 'r과 x가 있어도 항목을 추가하려면 w가 필요합니다.']
  ]);
  const commands = {chmod: 'chmod', chown: 'chown', mask: 'umask', sudo: 'sudo'};
  W.practice($('ownershipChecks'), [
    ['changeOwner', '소유 UID·GID를 지정하는 명령은?', commands, 'chown', '권한 비트와 소유 신원을 분리하세요.', '소유권 변경에는 권한이 필요합니다.'],
    ['changeMode', '이미 있는 파일에 그룹 읽기 비트를 추가하는 명령은?', commands, 'chmod',
      '생성할 때와 생성한 뒤를 구분하세요.', '기호 g+r의 g는 그룹, +는 추가, r은 읽기입니다.'],
    ['restrict', '새 파일을 만들 때 기본으로 비트를 제한하는 셸 설정은?', commands, 'mask',
      '생성 요청에서 어떤 비트를 끌까요?', '기본 ACL이 있으면 생성 규칙도 확인합니다.'],
    ['delegate', '다른 계정으로 실행할 수 있는지 별도 위임 정책을 적용하는 도구는?', commands, 'sudo',
      '파일의 권한 비트를 조정하는 문제일까요?', '대상 사용자와 명령에 대한 허용 여부를 별도로 확인합니다.']
  ]);
  const bits = [];
  const groups = ['특수 비트', '소유자', '소유 그룹', '그 외'];
  groups.forEach((group, index) => {
    const block = W.element('fieldset', null, 'bit-set');
    block.append(W.element('legend', group));
    const labels = index ? ['읽기 r', '쓰기 w', '실행·탐색 x'] : ['SUID', 'SGID', 'Sticky'];
    labels.forEach((title, i) => {
      const label = W.element('label'), check = W.element('input');
      check.type = 'checkbox';
      check.value = String(0o4000 >> (index * 3 + i));
      bits.push(check);
      label.append(check, title);
      block.append(label);
    });
    $('bits').append(block);
  });
  function drawMode() {
    const box = $('readout');
    box.replaceChildren();
    $('specialInfo').replaceChildren();
    try {
      const mode = R.describe($('octal').value, $('kind').value === 'dir');
      const n = parseInt(mode.octal, 8);
      bits.forEach(check => { check.disabled = false; check.checked = Boolean(n & Number(check.value)); });
      const values = [mode.octal[0], ...mode.symbolic.slice(1).match(/.../g)];
      values.forEach((value, i) => {
        const cell = W.element('div');
        cell.append(W.element('code', value), W.element('small', groups[i]));
        box.append(cell);
      });
      const line = W.element('p', null, 'note');
      line.append('계산 결과　', W.element('code', mode.octal + '　' + mode.symbolic));
      $('specialInfo').append(line, ...mode.special.map(s => W.element('p', s)));
    } catch (error) {
      bits.forEach(check => { check.checked = false; check.disabled = true; });
      box.append(W.element('p', error.message, 'attention'));
    }
  }
  $('bits').onchange = () => {
    const n = bits.reduce((sum, check) => sum + (check.checked ? Number(check.value) : 0), 0);
    $('octal').value = n.toString(8).padStart(4, '0');
    drawMode();
  };
  $('octal').oninput = $('kind').onchange = drawMode;
  for (const button of document.querySelectorAll('[data-mode]')) button.onclick = () => {
    $('octal').value = button.dataset.mode;
    $('kind').value = button.hasAttribute('data-dir') ? 'dir' : 'file';
    drawMode();
  };

  function drawCreation() {
    const output = $('creation');
    const acl = $('defaultAcl').value;
    output.className = 'attention';
    try {
      const result = R.creation($('request').value, $('mask').value, acl !== 'none');
      if (result) {
        output.textContent = '계산한 기본 권한　' + result + '　' + R.describe(result, false).symbolic.slice(1);
        output.className = 'note';
      } else output.textContent = acl === 'yes' ? '판단 보류 · 기본 ACL의 상속 항목을 생성 요청과 대조하세요.' : '판단 보류 · 부모의 기본 ACL부터 확인하세요.';
    } catch (error) { output.textContent = error.message; }
  }
  $('mask').oninput = $('request').onchange = $('defaultAcl').onchange = drawCreation;

  const roles = {owner: '소유자', group: '소유자가 아닌 그룹 멤버', other: '그 외 사용자'};
  const fields = [
    ['role', '파일에서 내 위치', roles], ['parentRole', '부모에서 내 위치', roles],
    ['ancestor', '더 위의 경로는 모두 탐색 가능한가요?', {yes: '예', no: '아니요'}],
    ['acl', '확장 접근 ACL', {none: '없음 확인', yes: '있음'}],
    ['action', '시도할 동작', {read: '경로로 내용 읽기', write: '기존 내용에 추가', create: '새 파일 만들기', rename: '같은 폴더에서 이름 바꾸기', list: '이름 목록만 읽기'}]
  ];
  for (const args of fields) $('decision').append(W.field(...args, '미확인'));
  const keys = ['file', 'folder', ...fields.map(([id]) => id)];
  const scenes = {
    save: ['0640', '0500', 'owner', 'owner', 'yes', 'none', 'write'],
    path: ['0640', '0600', 'owner', 'owner', 'yes', 'none', 'list'],
    sticky: ['0666', '1777', 'other', 'other', 'yes', 'none', 'rename'],
    acl: ['0640', '0750', 'group', 'group', 'yes', 'yes', 'read']
  };
  function drawDecision() {
    const action = $('action').value;
    $('file').disabled = ['list', 'create', 'rename'].includes(action);
    $('role').disabled = ['list', 'create'].includes(action);
    const output = $('verdict');
    output.className = 'attention';
    try {
      const result = R.operation(Object.fromEntries(keys.map(id => [id, $(id).value])));
      if (result.state === 'allow') output.className = 'note';
      output.textContent = ({allow: '조건상 가능 · ', deny: '조건상 거부 · ', hold: ''})[result.state] + result.reason;
    } catch (error) { output.textContent = error.message; }
  }
  function scene(name) {
    keys.forEach((id, i) => { $(id).value = scenes[name][i]; });
    drawDecision();
  }
  $('decision').oninput = drawDecision;
  for (const button of document.querySelectorAll('[data-scene]')) button.onclick = () => scene(button.dataset.scene);
  drawMode();
  drawCreation();
  scene('save');
  Cases.start(R);
})();
