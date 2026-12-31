(function () {
  'use strict';
  const R = NetworkLesson, W = Workbook;
  const $ = id => document.getElementById(id);
  const table = $('networkPairs');
  const results = R.rows.map(row => {
    const line = W.element('div', null, 'triple');
    const cli = W.field(row.id + 'Cli', row.cli, row.values, '미확인');
    const gui = row.gui ? W.field(row.id + 'Gui', row.gui, row.guiValues || row.values, '미확인')
      : W.element('small', '카드에 별도 표시 없음');
    const verdict = W.element('div');
    line.append(cli, gui, verdict);
    table.append(line);
    return verdict;
  });
  function update() {
    const data = Object.fromEntries([...$('mine').querySelectorAll('select')].map(el => [el.id, el.value]));
    R.compare(data).forEach(({kind, text}, i) => {
      results[i].className = kind === 'match' || kind === 'cli' ? 'note' : data[R.rows[i].id + 'Cli'] ? 'attention' : 'muted';
      results[i].textContent = text;
    });
  }
  $('mine').addEventListener('change', update);
  $('clear').onclick = () => {
    for (const select of $('mine').querySelectorAll('select')) select.value = '';
    update();
    $('target').focus();
  };
  update();

  // These are classroom conditions. The example addresses are documentation prefixes.
  const scenes = [
    ['BROADCAST,MULTICAST', 'DOWN', '꺼짐', '판단 보류', [], '이름이 있으므로 장치는 보입니다. UP이 없고 운용 상태는 DOWN입니다. 케이블 상태는 이 기록만으로 판단할 수 없습니다.'],
    ['NO-CARRIER,BROADCAST,MULTICAST,UP', 'DOWN', '켜짐', '신호 없음', [], '관리상 켰지만 신호가 감지되지 않습니다. 케이블이 빠졌다고 원인까지 단정할 수는 없습니다.'],
    ['BROADCAST,MULTICAST,UP,LOWER_UP', 'UP', '켜짐', '신호 감지', [], '신호가 있어도 주소는 별도로 할당됩니다. 이 조건에서는 두 계열의 주소 행이 모두 없습니다.'],
    ['BROADCAST,MULTICAST,UP,LOWER_UP', 'UP', '켜짐', '신호 감지', ['192.0.2.8/24', '192.0.2.9/24', '2001:db8::8/64'], '앞 사례와 같은 플래그와 운용 상태입니다. 한 장치에 IPv4 두 개와 IPv6 한 개가 있습니다. /24와 /64는 네트워크 접두부 길이입니다.']
  ];
  const buttons = document.querySelectorAll('[data-scene]');
  const markers = document.querySelectorAll('[data-mark]');
  let active = 0, focus = 'state';
  function highlight(field, value) {
    return W.element(field === focus ? 'mark' : 'span', value);
  }
  function show(index) {
    active = index;
    const [flags, state, admin, signal, addresses, reason] = scenes[index];
    const v4 = addresses.filter(a => !a.includes(':')), v6 = addresses.filter(a => a.includes(':'));
    const family = a => a.includes(':') ? 'v6' : 'v4';
    const lines = addresses.map(a => highlight(family(a), (a.includes(':') ? 'inet6 ' : 'inet ') + a));
    $('linkLine').replaceChildren('lab0  <' + flags + '>  state ', highlight('state', state));
    $('addrLines').replaceChildren(...(lines.length ? lines.flatMap(line => [line, '\n']) : ['주소 행 없음']));
    $('briefLine').replaceChildren('lab0  ', highlight('state', state),
      ...addresses.flatMap(a => ['  ', highlight(family(a), a)]));
    $('badge').replaceChildren(highlight('state', state));
    $('ipv4').replaceChildren(highlight('v4', v4.join(' · ') || '—'));
    $('ipv6').replaceChildren(highlight('v6', v6.join(' · ') || '—'));
    markers.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mark === focus)));
    $('trace').textContent = focus === 'state' ? 'state와 요약의 두 번째 열이 카드의 상태 배지에 대응합니다.'
      : (focus === 'v4' ? 'inet → IPv4' : 'inet6 → IPv6') + (addresses.length
        ? ' · 주소와 접두부 길이를 함께 보세요.' : ' · 이 예시는 주소 행이 없습니다. 실제 카드의 —만으로는 단정할 수 없습니다.');
    $('summary').textContent = reason;
    const facts = [['장치 이름', 'lab0 있음'], ['관리 상태', admin], ['유선 링크', signal], ['IP 주소', addresses.length + '개']];
    $('facts').replaceChildren(...facts.map(([key, value]) => {
      const cell = W.element('div');
      cell.append(W.element('small', key), W.element('b', value));
      return cell;
    }));
    buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(i === index)));
  }
  buttons.forEach((b, i) => { b.onclick = () => show(i); });
  markers.forEach(b => { b.onclick = () => { focus = b.dataset.mark; show(active); }; });
  show(0);
  W.practice($('principle'), [
    ['flagCheck', '①과 ②는 배지가 모두 DOWN입니다. 무엇을 보면 관리 상태를 구분할까요?',
      {badge: 'DOWN 배지', flag: '꺾쇠 안의 UP', count: '주소 개수'}, 'flag',
      '두 사례 모두 주소가 없고 운용 상태도 같습니다. 플래그 목록에서 독립된 UP을 찾아보세요.', '②에만 UP이 있습니다.'],
    ['addrCheck', '③에서 ④로 옮기면 어떤 값이 달라지나요?',
      {signal: '유선 신호', family: 'inet과 inet6 행', admin: '관리 상태'}, 'family',
      '두 장면에 모두 UP과 LOWER_UP이 있습니다. 각 계열의 줄 수를 세어 보세요.', '같은 장치와 상태에 여러 주소를 연결할 수 있습니다.']
  ]);
  W.practice($('sourceCheck'), [
    ['timeCheck', '10시 00분 12초에 토폴로지를 열었습니다. 화면에는 10시 00분 02초에 읽음, 캐시 10초 전이라고 나옵니다. 발견 결과는 언제 읽었나요?',
      {now: '12초', then: '02초', unknown: '시각 미표시'}, 'then',
      '창을 연 시각과 서버에서 읽은 시각을 구분하세요. 캐시에는 이전 결과가 남습니다.', '그 시각은 서비스 발견 결과에 해당합니다.'],
    ['sourceQuiz', '이때 lab0의 IPv4 할당을 확인할 자료는 무엇인가요?',
      {role: '등록 서버의 주소', live: '실시간 보기의 LISTEN 포트', addr: '같은 시점의 ip addr와 인터페이스 카드'}, 'addr',
      '등록값과 서비스 소켓은 특정 장치의 주소 목록을 보여 주지 않습니다.', '같은 이름 아래의 inet 행과 IPv4 목록을 대조합니다.']
  ]);
  for (const guess of document.querySelectorAll('[name=guess]')) {
    guess.onchange = () => { $('prediction').textContent = '처음 내 예상 · ' + guess.parentElement.textContent; };
  }
  Cases.start(R);
})();
