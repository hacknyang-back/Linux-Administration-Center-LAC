# Changelog

이 문서는 **버전별 변경 내용**이다. 초기 개발(2026-12-04~)부터의 과정과 근거는 [개발 역사](docs/DEVELOPMENT_JOURNEY.md), 날짜별 작업 기록은 [DEV_LOG.md](DEV_LOG.md),
영역별 상태는 [PROJECT_STATUS.md](PROJECT_STATUS.md), 검증 결과는 [VERIFICATION.md](VERIFICATION.md) 에 있다.

버전 규칙: [SemVer](https://semver.org/lang/ko/). 태그는 `vMAJOR.MINOR.PATCH`. v1.0.0 이전에는 버전 번호 없이
작업 기준점 태그(`ui-polish-base`, `sec-base`)만 있었다. 이후 수업 피드백 수정은 `1.0.x`(버그·긴급 수정) 또는
`1.x.0`(누적 개선) 으로 올린다.

## [Unreleased]

(없음)

## [1.2.1] — 2026-12-17 — 서비스·타이머 조회가 시스템을 멈추지 않게

학원 노드(4 vCPU / 8 GB, systemd 249, 유닛 파일 374개)에서 v1.2.0 설치본을 실측해 고친 것. **`lac/web`·`lac/static`·TUI 만 바뀌었다. `lac/core`·root 헬퍼는 v1.2.0 과 같으므로 v1.2.0 에서 올릴 때 헬퍼를 다시 설치할 필요가 없다.** 데이터 형식과 기본 포트도 같다.
측정·방법·남은 것: [docs/PERFORMANCE.md](docs/PERFORMANCE.md) 8장. 검증: [VERIFICATION.md](VERIFICATION.md) "v1.2.1 release".

### 수정
- **서비스·타이머 화면을 처음 열면 약 8초 동안 화면뿐 아니라 그 서버의 모든 `systemctl` 이 멈추던 문제.** systemd 249 는 유닛마다 모든 유닛 디렉터리를 다시 훑는데, LAC 가 그 일을 PID 1 에 시켰다. 이제 LAC 계정의 일반 프로세스가 같은 systemd 코드로 읽는다.
  첫 목록 8.0 s → 0.19 s, 부팅 설정까지 8.1 s → 2.6~2.8 s, 그동안 다른 `systemctl` 의 최대 대기 7.8 s → 0.04 s, 타이머 첫 조회 8.2 s → 0.5 s.
- 유닛 파일을 크기·수정 시각까지 같게 바꾸거나 유닛 경로 밖의 링크 대상을 고치면 부팅 설정이 최대 5분 늦게 보이던 것(ctime 과 링크 대상도 확인).
- `systemctl` 조회가 실패하면 빈 목록으로 보이던 것: "읽지 못함" 과 이유를 표시한다.

### 변경
- 서비스 화면: **실행 상태**(요청마다 새로 읽음)와 **부팅 설정**(유닛 파일이 그대로인 동안만 기억)을 나누고 각각 읽은 시각을 보인다. 부팅 설정을 읽는 동안에는 "읽는 중…" 으로 표시하고 오래된 값을 대신 보이지 않는다. 로컬 서버에서는 보이는 동안 10초마다 확인해 LAC 밖의 변경이 저절로 나타난다.
- `/api/services`: `run`, `boot`(상태·읽은 시각·오류)가 추가되고 `?defer=1` 이 생겼다. 매개변수 없는 호출은 이전처럼 완전한 답을 준다. 읽지 못한 값은 `null` 이다. `/api/services/{unit}` 에 `enabled`(`systemctl is-enabled`)가 추가됐다.
- 패키지 화면: `apt list --upgradable` 을 dpkg status·apt lists·`/etc/apt` 가 그대로인 동안 기억한다(0.79 s → 14 ms). 바뀌면 바로 다시 읽고, 데이터 출처 줄에 `[cached: …]` 가 붙는다.
- `/api/meta`(첫 화면의 부팅 경로) 59 ms → 11 ms, 서버 시작 직후 첫 호출 329 ms → 12 ms. 첫 콘텐츠 페인트 720~740 ms → 550~630 ms.
- 토폴로지: `/api/infra/relations` 의 독립 읽기 4묶음을 동시에 실행(973 → 531 ms). 결과와 데이터 출처 순서는 같다. 원격 서버는 이전처럼 차례로 읽는다.

## [1.2.0] — 2026-12-17 — Ember · Orbit 디자인 · 실행 효율 · 기본 포트 18710

> **⚠ 업그레이드 주의 — 기본 포트가 8000 에서 18710 으로 바뀌었다.** v1.1.0 이하에서 올릴 때는 **`LAC_PORT=18710 ./run.sh update 1.2.0`** 으로 실행한다.
> `LAC_PORT` 없이 실행하면 구버전이 8000 에서 상태를 확인하다 실패해 **자동 롤백**된다(DB 는 복원). 업데이트 뒤 SSH 터널·Tailscale Serve 도 18710 으로 바꾼다.
> 유닛에 고정되는 포트와 롤백 방법: [docs/UPGRADE.md](docs/UPGRADE.md). **`lac/core` 변경 → root 헬퍼 재설치 필요**(`sudo bash scripts/setup-privileged.sh`).

### 변경
- 기본 주소 `http://127.0.0.1:18710`. 바인딩은 그대로 127.0.0.1 뿐이고, 우선순위(기본값 < `config.json` < `LAC_PORT` < `--port`)와 설치·실행 명령도 그대로다.
- 방화벽에서 수신 차단 시 이름을 다시 입력해야 하는 관리 포트에 18710 을 추가했다(22, 이전 기본값 8000 도 유지).
- `install.sh` 는 기존 데이터를 발견하면 포트 변경 안내 한 줄을 출력한다. 설정 파일은 바꾸지 않는다.

### 추가
- **새 화면 디자인 2개: Ember, Orbit.** 색만 바꾼 테마가 아니라 메뉴, 머리글, 서버 대시보드, 카드·표·버튼이 다르다. 두 디자인 모두 라이트/다크를 지원한다.
  기존 화면은 **클래식**으로 남아 있고, 상단 바의 팔레트 버튼에서 언제든 바꾼다. 저장된 선택이 없는 브라우저는 Ember 로 시작한다. [docs/DESIGNS.md](docs/DESIGNS.md)
- 디자인을 바꿔도 열린 화면, 입력 중인 양식, 저장하지 않은 편집 내용이 유지된다.
- 그래프: 주의(75 %)·위험(90 %) 기준선(새 디자인).
- `scripts/check_designs.py`(대비 계산), `tests/test_designs.py`. `scripts/screenshots.py`·`scripts/ui_audit.py` 는 디자인 × 밝기 6가지를 지원한다.

### 수정
- 창 폭 441–860 px 에서 파일 화면의 목록이 50 px 칸에 갇혀 읽을 수 없던 문제(v1.1.0 에도 있음).
- 그래프에 마우스를 올렸을 때 세로선이 포인터와 어긋나던 문제.
- 설정 화면을 열 때마다 화면 한 장분의 DOM 과 이벤트 리스너가 메모리에 남던 누수(v1.1.0 에도 있음).
- 첫 화면이 준비되기 전에 주소가 바뀌면 콘솔에 JavaScript 오류가 나던 문제(화면 표시에는 영향 없음).

### 성능
- 첫 화면의 JS 모듈을 단계별이 아니라 한 번에 요청한다(`modulepreload`).
- **실행 효율 개선** (4 vCPU / 8 GB 에서 전후 측정, 방법·수치·한계: [docs/PERFORMANCE.md](docs/PERFORMANCE.md)). `lac/core`·root 헬퍼는 그대로라
  **헬퍼 재설치가 필요 없다**.
  - 화면 이동(16개 순회) 3.95 s → 2.24 s. 서비스 1113 → 145 ms(유닛 파일이 그대로일 때), 토폴로지 758 → 377 ms, 인프라 592 → 291 ms.
  - `/api/meta` 는 기본 응답에서 쓰이지 않는 `actions`(≈106 KB)를 뺐다(111 KB → 353 B, 필요하면 `?actions=1`).
  - 읽기 전용 root 액션은 헬퍼 핑을 60 초 동안 기억한다(헬퍼 파일이 교체되면 즉시 버린다). **바꾸는 액션은 매번 새로 확인**하고, 구버전 헬퍼는 여전히 거부한다.
  - `systemctl list-unit-files` 결과는 유닛 파일이 그대로인 동안 최대 5 분 기억한다. 사용했을 때 데이터 출처 줄에 `[cached: …]` 로 보인다. 원격 서버는 항상 실시간.
  - gzip 압축(1 KB 이상). 처음 열 때 글꼴을 뺀 전송량 531 → 159 KB, 다시 열 때 129–137 KB → 약 10 KB. 세션 토큰을 담은 응답은 압축하지 않는다(BREACH).
  - 숨은 브라우저 탭에서는 대시보드·프로세스·로그가 갱신 요청을 보내지 않고, 다시 보이면 바로 읽는다.
  - Classic 대시보드의 유휴 브라우저 CPU 4.7 % → 1.3 %(2 초마다 갱신되는 게이지의 0.35 s 보간을 없앴다. v1.1.0 에도 있던 비용).
  - 토폴로지는 두 조회를 동시에 시작한다. 화면에 그리는 값과 순서는 같다.
  - **더 느려진 것**: 처음 열 때 DOMContentLoaded 가 약 10 ms 늘었다(원인 미분리). **하지 않은 것**: 글꼴(2.06 MB, 서브셋은 OFL Reserved Font Name 때문에 수정본이 됨),
    헬퍼 프로세스 비용, Fleet/원격 수집 측정(실제 원격 노드 없음).

## [1.1.0] — 2026-12-13 — 서비스 콘솔 · 편집기 · 관계 시각화 · 통합 대시보드

v1.0.1 이후의 모든 변경이다. DB 는 테이블 `fleet_last` 하나가 추가된다. **`lac/core` 변경 → 업데이트 후 root 헬퍼를 다시 설치해야 한다**
(`sudo bash scripts/setup-privileged.sh`; 다르면 root 작업은 `permission_required` 로 거부되고 화면에 안내). 아래 소제목의 검증 수치는 **그 작업 시점의
기록**이며, 출시 코드의 검증 결과는 [VERIFICATION.md](VERIFICATION.md) "v1.1.0 release" 절과 [Security & Trust](docs/SECURITY_AND_TRUST.md) 에 있다.

### 관계 시각화와 설정 구문 강조 (출시 마무리)
- **선의 종류가 근거를 뜻한다**(모든 서비스 구조 그림): 실선 = 지금 관찰, 점선 = 설정·기록에서 유도, 점선 `?` = 확인 못 함, 빨간 `×` = 받는 쪽이 없음을 관찰.
- **SSH/SFTP**: 로그인 구조(sshd → 허용 인증 방법 → 세션, Match·SFTP 제한)와 지금 열린 연결. 연결의 인증 방법은 **아직 실행 중인 그 sshd 프로세스의 로그 기록**이 있을 때만 붙인다. 세션 프로세스(터미널·SFTP·터미널 없음) 목록.
- **시간 동기화**: 소스 → 이 서버 → 제공 대상. 응답을 받은 소스만 실선, 실제로 요청한 클라이언트는 root 없이는 확인 못 함으로 표시.
- **Apache·Nginx 리버스 프록시**: `proxy_pass`(upstream 블록 해석)·`ProxyPass`(balancer 해석)를 대상별로 그리고, 대상의 상태(열린 연결 / LISTEN / 아무도 없음 / 확인 못 함)를 적는다. 그리지 못한 설정이 있으면 알린다. 토폴로지 실시간 탭의 "이 서버의 관계" 에도 표시.
- **구문 강조**: Apache, sshd, systemd 유닛, INI, named·dhcpd, DNS zone, 이름-값 설정 전용 모드 추가(`lac/static/js/syntax.js`, 번들 재빌드 없음).
- 수정: Apache `ProxyPass … retry=0` 처럼 인자가 있으면 인자를 프록시 대상으로 보여 주던 것.

### 서비스별 전문 관리 콘솔

**`lac/core` 변경 → root 헬퍼 재설치 필요**(이 브랜치를 배포하는 컴퓨터마다 `sudo bash scripts/setup-privileged.sh`). 설명·한계·검증 범위:
[docs/SERVICE_CONSOLES.md](docs/SERVICE_CONSOLES.md). BIND·dhcpd·NFS·Samba·Tomcat·chrony 를 포함한 실제 서비스는 원격 테스트 노드에서 확인했다(남은 한계는 위 문서).

#### 원격 테스트 노드 실측에서 고침 (2026-12-13, [docs/REMOTE_NODE_VERIFICATION.md](docs/REMOTE_NODE_VERIFICATION.md))
- **원격 서버의 방화벽 화면이 실제 상태와 무관하게 "UFW inactive · 규칙 0 · nftables 표 0" 이던 결함.** 읽지 못한 값은 `?` 로 표시.
- 긴 설치 뒤 SSH 공유 연결이 만료되며 확인 명령이 죽어 "확인 실패" 가 되던 결함.
- 다른 프로그램이 쓰는 포트에 Nginx/Apache 사이트를 만들던 것 → 쓰기 전에 거부.
- 타이머 화면이 첫 템플릿 유닛 뒤의 타이머를 모두 빠뜨리던 결함.
- 읽지 못한 crontab 을 "작업 없음" 으로, sudo 거절이 아닌 실패를 "sudo 없음" 으로 표시하던 것.

#### 추가
- 서비스 콘솔 `#/svc/<id>/<탭>` 10종: SSH/SFTP, DNS, DHCP, 시간 동기화, NFS, Samba, Nginx, Apache, Tomcat, MariaDB. 공통 작업 공간
  (상태·설정 파일·조작·데이터 출처 칩·작업 기록).
- `GET /api/infra?only=`, `/api/infra/dns/compare`, `/api/infra/dhcp/events`, `/api/infra/ssh/sessions`, `GET /api/sysconf/sysctl?keys=`.
  읽기 전용 액션 `tomcat.read`, `samba.read`·`db.mariadb_read` 확장.
- 네트워크(라우팅·고급)와 저장소(스왑)의 커널 파라미터 카드, `#/network?tab=`·`#/storage?tab=` 링크.
- `#/audit?q=` 검색어 링크. 좁은 화면에서 콘솔 표는 행 단위 블록.
- HADS 컴포넌트 `.hn-prov`, `.hn-tabs.wrap`, `.hn-table.stack`.
- `scripts/e2e_consoles.py`, `scripts/compare_consoles.py`.

#### 변경
- 인프라 개요의 인라인 패널 전부 → 전문 콘솔. 개요는 용도별로 묶은 서비스 카드만 남는다. `/api/infra*` 처리기를 `lac/web/infra_api.py` 로 이동.
- "커널과 시간" → "커널 파라미터 (고급)". 시간대 설정은 시간 동기화 콘솔로 이동(`#/sysconf?tab=time` 은 넘겨 준다).
- DHCP·BIND 설정을 중괄호 깊이로 해석. 해석하지 못한 구성은 알리고 사용률을 계산하지 않음. view 는 읽기 전용.

#### 수정
- DHCP 서브넷의 `pool` 블록 뒤 설정이 사라지던 것, 임대 시각(UTC)을 그대로 보여 주던 것, 여러 view 의 같은 영역 중 첫 번째를 조용히 고치던 것.
- (리뷰 후) 2 MB 를 넘는 임대 파일의 끝(최신 상태)이 잘려 옛 상태를 현재처럼 보이던 것, view 를 쓰는 서버에 영역 추가를 허용하던 것,
  동적·서명 영역을 파일 내용만으로 완전한 것처럼 보이던 것(동적 영역의 레코드 편집은 이제 거부), 잘린 로그를 기간 전체처럼 보이던 것,
  `;` 가 빠진 DHCP 문장을 조용히 버리던 것.
- MariaDB 조회 실패가 "데이터베이스·계정 없음" 으로, Tomcat `webapps` 를 읽지 못한 것이 "배포 없음" 으로, `chronyc` 무응답이 "소스 없음" 으로 보이던 것.
- (최종 리뷰 후) SSH "파일 ↔ 유효 값" 의 거짓 "다름"(기본 `Subsystem` 탭 공백, `prohibit-password`, `2m`), 읽지 못한 `sshd_config.d` 파일의
  Match 블록이 "없음" 으로 보이던 것, 읽지 못한 Apache 사이트 파일·NFS 연결/마운트·시간 데몬 상태·`last` 실패가 "없음" 으로 보이던 것, 거부된
  로그 파일에서 로딩 표시가 끝나지 않던 것.
- 시험 `test_remote_read_and_ansible_save_over_real_ssh` 가 동시 실행에서 서로의 백업을 세던 것.

#### 전체 제품 감사 후 수정 (2026-12-12, `5023ca9` 이후)
보안·관리 명령
- **원격 작업의 Ansible 템플릿 해석**: 원격 서버에서 읽은 이름(파일·계정 등)과 stdin 에 `{{ … }}`·`{% … %}` 가 있으면 관리 서버의 Ansible 이
  그것을 템플릿으로 해석했다(관리 서버에서 lookup 실행 가능). 이제 모든 문자열 인자를 `__ansible_unsafe` 로 넘긴다(실제 sshd + ansible 로 시험).
- **SSH 키(`authorized_keys`) 작업이 root 로 사용자 디렉터리를 다룸**: 사용자가 `~/.ssh` 를 다른 파일로 향하는 링크로 바꿔 두면 root 가 그 파일을
  바꿀 수 있었다. 이제 읽기·쓰기 모두 `runuser -u 사용자` 로 그 사용자 권한에서 실행한다(로컬 root 경로는 헬퍼 재설치 후에만 동작, 아래 참고).
- `tomcat.read` 가 `server.xml` 전체를 돌려주던 것 → 대상 서버에서 커넥터 필드(포트·프로토콜·주소·redirectPort·TLS)만 JSON 으로 돌려준다.
- `chmod`·`chown`·`setfacl` 가드·이미 같은지 검사·검증이 심볼릭 링크 자체를 보던 것 → 명령이 실제로 바꾸는 대상(링크가 가리키는 파일)을 본다.
  SetGID 숫자 모드(2xxx/3xxx/6xxx)도 SetUID 처럼 가드한다. 이름 바꾸기·이동은 목적지도 검사한다.
- **LAC 자신의 데이터**(`~/.local/share/lac`, `~/.config/lac`, `LAC_DATA_DIR`, `LAC_CONFIG`, 설치 폴더)를 파일 작업(삭제·권한·이동·ACL), 편집기 저장,
  압축·백업의 대상 폴더, 백업 복원 위치, 사용자 홈 폴더에서 거부한다. 폴더 미러링(`rsync --delete`)은 LAC 데이터를 **포함하는** 상위 폴더도 거부한다.
  탐색기도 그 경로를 "보호됨" 으로 표시한다.
- 링크 대상이 없는 심볼릭 링크에 chmod·chown·chgrp·ACL 을 하면 HTTP 500 이던 것 → 입력 오류. 사용자 홈이 없거나 `~/.ssh` 를 그 사용자가 소유하지
  않으면 키 작업이 한 줄 이유로 실패한다.
- 폴더에 숫자 모드(`chmod 0755`)를 주면 GNU chmod 가 SetUID/SetGID 를 남겨 결과가 화면과 달랐다 → 5자리(`00755`)로 보내 정확히 그 모드가 된다.
  공유 그룹 폴더(SetGID)의 비트가 지워지는 경우에는 미리보기에서 경고하고 유지하는 모드(예: `2775`)를 알려 준다.
- 여러 항목 일괄 작업이 미리보기 없이 `confirm` 을 대신 승인하던 것 → 항목마다 명령·가드를 먼저 보여 주고, 거부·이름 입력 항목은 실행하지 않으며,
  확인 가드는 관리자가 직접 체크해야 실행한다.
- 원격 편집기 저장: 백업 직후, 파일을 바꾸기 직전에 서버의 파일을 다시 읽어 연 뒤 바뀌었으면 저장하지 않는다(남은 틈은 마지막 SSH 왕복 하나).
- MariaDB 계정 비밀번호 SQL 이 `sql_mode`(NO_BACKSLASH_ESCAPES)에 따라 달라지던 것 → 세션 `sql_mode` 를 정하고 작은따옴표를 SQL 표준대로 두 번 쓴다.
- 한 줄 입력 검증(`safe_text`·`gecos`·연결 이름)이 끝의 줄바꿈을 받아들이던 것, 감사 기록의 비밀값 지우기가 JSON 으로 이스케이프된 형태를 놓치던 것,
  백업 목록이 manifest 파일의 값을 형식 확인 없이 화면에 넘기던 것.

여러 서버
- 서버를 바꿔도 열린 상세 패널이 남아 새 서버에 작업할 수 있던 것(Critical) → 서버 전환·페이지 이동 때 닫는다.
- 대상이 화면보다 먼저 바뀌던 것, 이전 서버의 늦은 응답이 새 서버 이름 아래 그려지던 것, 작업 창이 열린 뒤 대상이 바뀌면 다른 서버에서 실행될 수 있던 것
  → 다음 서버 정보를 먼저 읽고 대상·머리글·화면을 함께 바꾼다. 고정하지 않은 응답은 대상이 바뀌었으면 버린다. 작업 창은 열 때의 서버로 고정하고
  미리보기에 서버 이름(관리 서버 포함)을 표시한다. `/api/servers` 를 읽지 못하면 조용히 로컬로 바꾸지 않고 연결 불가로 표시한다.
- 명령 팔레트 검색 결과(사용자·그룹·서비스)가 다른 서버의 것일 수 있던 것, 서버 대시보드 최근 작업이 모든 서버의 것이던 것, 자동 롤백 막대에
  어느 컴퓨터가 되돌리는지 없던 것, 선택한 서버를 수정해도 머리글이 옛 이름이던 것, 주소를 바꾼 서버에 옛 컴퓨터의 정보가 남던 것.
- 원격 서버 대시보드가 수집이 끊겨도 "실시간" 으로 옛 값을 보이던 것 → "… 이후 갱신 안 됨".
- SSH 연결이 끊긴 경우(`Timeout, server not responding`, `closed by remote host`, `Broken pipe`)를 명령의 빈 결과로 읽던 것("연결 불가"),
  관리 서버의 시간 제한에 걸린 경우("응답 시간 초과").

탐색기·편집기
- 원격 탐색기에서 링크 폴더(`/bin`, `/lib`)가 빈 폴더로 보이던 것, 항목마다 SSH 를 3번씩 호출하던 것(이제 폴더당 몇 번), 처음 폴더를 읽지 못하면
  "빈 폴더" 로 보이던 것, 소유자 계정이 없는 파일(UID 만)의 소유자 선택이 목록 첫 이름(root)으로 바뀌던 것과 계정 목록을 못 읽으면 끝없이 기다리던 것.
- 편집 후 "설정 검사" 를 파일을 실제로 해석하는 서비스(SSH·DNS·DHCP·Samba·Nginx·Apache)에만 제안한다(`exportfs -v`·`timedatectl show`·
  `mariadb-admin ping` 은 편집한 파일을 읽지 않는다). reload 를 지원하지 않는 유닛(`CanReload=no`)에는 restart 를 제안한다.

전문 콘솔
- DHCP: abandoned·free 임대가 "만료 전" 으로 세어지던 것(이제 `binding state` 기준, abandoned 따로 표시), 따옴표 속 `}` 가 있는 임대의 필드 누락,
  끝 시각 정렬에서 "만료 없음" 이 앞에 오던 것.
- DNS: 권한 때문에 못 읽은 영역 파일이 "검사 실패" 로(개요에는 "읽지 못한 영역 파일 n개", 레코드 합계는 일부임을 표시), `in-view` 영역과 파일 없는 primary 가 "이 서버가 원본이 아님" 으로 보이던 것.
- Samba: `smbstatus -L` 의 byte-range lock 표가 열린 파일로 세어지던 것. Nginx: 이름 열 정렬이 동작하지 않던 것, `http{}` 수준 인증서를 쓰는
  HTTPS 사이트의 TLS 열이 "—" 이던 것. SSH: 로그인 기록의 `reboot` 줄. 로그 화면: `last` 실패가 "기록 없음" 으로 보이던 것.
- 콘솔의 작업 기록 링크가 모든 서버의 기록을 보여 주던 것 → `#/audit?target=` 로 그 서버만(모두 보기 단추 있음).
- 1366×768 에서 요약 카드가 커서 탭이 화면 아래쪽에 있던 것, 12px 미만 글자, `type` 속성이 없는 입력칸의 기본 모양.

#### 요구사항 대조 후 보완 (2026-12-13, `3bd01ba` 이후)
v1.1 지시와 전문 콘솔 요구사항을 코드·테스트와 항목별로 대조했다: [docs/REQUIREMENTS_TRACEABILITY.md](docs/REQUIREMENTS_TRACEABILITY.md).
**`lac/core` 가 다시 바뀌어 root 헬퍼 재설치가 필요하다.**

추가
- 모든 콘솔 개요에 **서비스 구조 그림**(S§17): DHCP 서버 → 서브넷 → 풀 → 임대, DNS named → 영역 → 레코드 → 실제 응답, NFS → 공유 → 허용
  클라이언트 → 연결된 클라이언트, Samba → 공유 → 접속 허용 대상 → 세션, Apache/Nginx → 가상 호스트 → 프록시 대상 → 실제 응답, Tomcat → 커넥터
  → 애플리케이션, MariaDB → 데이터베이스 → 연결. 설정·기록으로 들어가는 연결은 점선, 실행 상태·실제 요청은 실선, 읽지 못한 단계는 "알 수 없음".
- Samba: 공유마다 **smb.conf 의 허용과 폴더의 mode·ACL 을 계정·그룹별로 나란히** 놓고 클라이언트가 겪을 결과("smb.conf 는 쓰기 허용, 폴더가 막음:
  쓰기 실패")를 보여 준다(`/api/infra/samba/access`). 이 서버가 자신에게 보내는 실제 SMB 목록 요청(`smbclient -N -L //127.0.0.1`, `/api/infra/samba/probe`).
- DHCP 개요: 풀마다 남은 주소·router·DNS·임대 시간 표, 최근 24시간 DHCP 메시지 5개.
- DNS: `dig` 응답의 `aa` 플래그(권한 있는 응답인지), 응답 서버, authority 절. 질의 유형에 SRV·SOA.
- 시간 동기화: **지금 동기화** 액션 `time.sync_now` (chrony: `burst`·`waitsync`·`makestep`, timesyncd: 재시작). 시계가 바로 바뀔 수 있다는 경고.
- MariaDB: 계정별 전역 권한 수준, 자원 카운터(최대 동시 연결·느린 쿼리·질의 수·접속 실패·버퍼 풀 데이터), 데이터베이스별 크기.
- Tomcat: `.war` 경로와 시각, 애플리케이션별 재배포, Tomcat 로그 파일(catalina·localhost·access log) 보기.
- Nginx·Apache·BIND(named)·Samba(smbd) 가 실행 중이면 콘솔 위쪽에 reload 버튼. NFS 공유·Samba 공유·DHCP 서브넷에서 설정 파일 열기·편집. 서비스 설정 목록에
  `named.conf.local`·`named.conf.options`, `/etc/exports.d/lac.exports`.
- 토폴로지: **한 서버 안의 서비스 간 연결**(`ss -tn state established`, 양 끝이 이 서버인 연결을 받는 서비스별로, 관찰 = 실선). 실행 중인 서비스가
  없으면 `apt install` → `systemctl start` → `ss -lntp` 실습 안내. 카드에서 전문 콘솔로 이동, 중지된 서비스도 설정 열기·부팅 시 상태 표시.
- 파일 고르기 대화상자에 권한(rwx·8진수) 열.
- `tests/test_js_syntax.py`: 모든 화면 모듈을 ES 모듈로 문법 검사(`node --check 파일.js` 는 CommonJS 로 읽어 실제 오류를 놓쳤다).

변경
- 서비스 상태 이름을 콘솔·서비스 화면·토폴로지에서 하나로: `/api/infra` 가 토폴로지와 같은 판정(`discovered`)을 돌려주고 같은 문구를 쓴다
  ("실행 중 · LISTEN 없음", "포트 충돌", "설정만 남음" 등).
- 편집기: 검사할 수 있는 서비스는 **설정 검사가 성공해야 적용(reload/restart) 버튼이 켜진다.**
- 원격 편집기 백업: 로컬과 같은 이름 형식, 저장할 때마다 같은 파일의 30일 지난 백업을 그 서버에서 지운다.

수정
- 패키지·유닛·소켓 표를 읽지 못하면 "미설치"·"중지"·"닫힘" 으로 보이던 것 → "확인 안 됨".
- 토폴로지 역할 연결: 포트만 열리고 애플리케이션을 검사하지 않은 연결을 녹색(성공)으로 그리던 것 → 파란색 "애플리케이션 미검사". 관리 연결의 SSH 포트가
  항상 22 로 보이던 것, 캐시된 읽기를 "방금" 이라고 하던 것.
- 편집기의 "파일과 권한에서 보기" 가 저장하지 않은 편집을 묻지 않고 버리던 것.
- Samba 권한 계산에서 소유자 ACL 항목(`user::`)을 그룹·기타의 "이름 있는 사용자" 로 잘못 맞추던 것, ACL 을 읽지 못하면 mode 만으로 계산하던 것.
- 시험 도구가 임시 sshd 의 pid 파일만 보고 접속을 시작하던 것(가끔 실패하던 원격 시험의 원인 후보) → 포트가 접속을 받을 때까지 기다린다.
- 최종 리뷰(새 맥락의 리뷰어)에서 찾은 것:
  - **원격 저장이 방금 만든 백업을 지울 수 있던 것(치명).** Ansible copy 가 원본의 수정 시각을 백업에 남겨, 30일 넘게 손대지 않은 설정 파일의
    새 백업이 같은 실행의 정리 단계에서 지워졌다 → 백업 시각을 지금으로 바꾸고, 방금 만든 백업은 이름으로 제외, "30일 이상" 을 `-mtime +29` 로.
  - 서비스 구조 그림이 요청하지 않았거나 읽지 못한 단계로 실선(관찰)을 그리던 것 → 점선.
  - Samba: 그룹 ACL 항목을 "가장 좋은 하나" 로 골라 커널과 다르게 판단하던 것(권한 비트별로 결합), `read list` 가 `write list` 를 이기던 것,
    심볼릭 링크 공유 경로를 링크 자신의 0777 로 판단하던 것, `force user`/`force group` 무시, 알 수 없는 행을 "이 계정 없음" 이라고 하던 것,
    smb.conf 를 읽지 못하면 "없는 공유"(404) 라고 하던 것, 공유 설명에 "failed" 가 있으면 자기 요청을 오류로 표시하던 것.
  - 토폴로지: IPv4·IPv6 를 함께 받는 소켓(`*:80`)의 서버 안 연결을 놓치던 것(`[::ffff:…]` 표기).
  - 390px 화면에서 DHCP 서브넷 카드 머리의 버튼이 카드 밖으로 나가던 것 → 좁은 화면에서 줄바꿈.
- 헬퍼 갱신 후 로컬 ↔ SSH 비교에서 찾은 것:
  - 원격 서버에 비밀번호 없는 sudo 가 없을 때 그 거절을 Nginx·Apache "설정 검사 실패", SFTP "없음", SSH 포트 "없음", MariaDB "실패" 로
    표시하던 것 → "권한 필요", 값은 알 수 없음.
  - MariaDB 연결 목록·사슬 그림에 LAC 자신의 조회가 손님으로 보이던 것(쉬는 서버에 "1개"). `Threads_connected` 옆에는 "이 조회 자신 포함".
  - 토폴로지 데이터가 소유자를 모르는 포트의 충돌을 빈 목록으로 답하던 것 → `None`.

### 중앙 통합 대시보드

`lac/core`·root 헬퍼 변경 없음(헬퍼 재설치 불필요). `lac.db` 에 테이블 `fleet_last` 하나 추가. 설계·검증: [docs/FLEET_OVERVIEW.md](docs/FLEET_OVERVIEW.md).

#### 추가
- **통합 대시보드**(개요 메뉴): 등록된 모든 서버의 상태(정상·주의·위험·연결 불가·확인 불가), OS, 연결, CPU(30초 평균)·메모리·가장 찬 파일시스템, 실패 서비스, 마지막 정상 수집 시각. 에이전트 없이 기존 SSH 경로로 읽기 전용, 화면이 열려 있을 때만, 동시 4대·시간 제한·마지막 정상 요약 캐시. 행에서 서버 대시보드·기존 관리 화면으로 이동.
- 선택한 원격 서버에 연결할 수 없으면 오류 스택 대신 안내 카드(다시 시도·연결 테스트·로컬 전환).
- `scripts/e2e_fleet.py`, `tests/test_fleet.py` (24).

#### 수정
- **대상 혼동 수정**: 선택한 서버가 브라우저의 모든 탭에 공유되어, 다른 탭에서 서버를 바꾸면 기존 탭의 다음 명령이 새 서버로 갈 수 있었다. 이제 탭마다 고정(새로고침해도 유지). v1.0.1 에도 있는 동작이다.
- 원격 대상 선택 시 사이드바 상태 점이 로컬 root 헬퍼 상태를 표시하던 것 → 중립색.
- 메뉴 이름 `대시보드` → `서버 대시보드`.

### 편집기 · 탐색기 · 토폴로지 · 공식 브랜드

DB 스키마 변경 없음. **`lac/core` 변경 → root 헬퍼 재설치 필요** (설치된 헬퍼가 다르면 root 작업은 `permission_required` 로 거부되고 화면에 안내).

#### 디자인 (Juice-1 → 공통 디자인 시스템 HADS)
- **최종 다듬기** (화면 재검토): 원형 **사용률 링 76 px**(큰 중앙 숫자, 정상·주의·위험 색 + 글자 + `role=meter`; 75/90 기준, CPU 는 30초 평균, 네트워크는 % 없음), 공식 **Prompt 마스코트·서버 정보 히어로 카드·프레임 셸 복원**, 차트 시간축·간격 표기(면 채우기 없음), 상단 바 **테마 스위치**(달/해, 설정과 동기화, 사이드바 버튼은 제거), 파일 탐색기 이름 열 복원(1440 에서 282 → 346 px)·선택 항목 이름 전체 표시, 110 % 확대 시 대시보드 오른쪽 넘침 수정, 상태 점검 `<= 90` → `≥ 90 = 위험`.
- **`hacknyang-design-system` v1.0.0** (`packages/hacknyang-design-system/`, 로컬 전용 — 별도 저장소·공개 없음): `lac/static/hn/` 에서 `scripts/build_design_package.py` 로 생성한 독립형 CSS/JS/예시/이식 문서·라이선스 기록, `--tarball` 은 글꼴 포함 아카이브. `tests/test_design_package.py` (6개).
- Juice-1 방향 B 기준으로 LAC 화면을 **더 세련된 상용 콘솔**로: 어두운 mono 대상 칩(중간 단계의 평평한 셸은 최종 다듬기에서 기존 프레임 셸로 복원), 헤어라인 패널, 대시보드 헤더·점검 실측 칩·서비스 글자 버튼, 하단 바 `exit N` 칩(실제 종료 코드만), 파일 탐색기 mono 이름·8진수 칩·선택 행 막대. 글로우·반복·진입 애니메이션 제거, 비활성 메뉴 대비 9.5 → 10.0.
- **공통 디자인 시스템** [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md): `lac/static/hn/` (`hn-tokens.css` 제품 중립 토큰, `brands/lac.css` + `_template.css` 브랜드·마스코트 분리, `hn-components.css` 참조 컴포넌트), 참조 화면 `docs/design-system/reference/`. 다른 HackNyang Admin Center 가 재사용할 수 있다. LAC 는 로드 파일 +2(약 7 KB), 프레임워크·이미지·폰트·외부 의존 추가 없음.
- `lac/core` 변경 없음 → 헬퍼 재설치 추가 불필요. `lac/static` 변경이므로 Trust Center 는 보안 평가 증거 재확인 전까지 "코드 변경" 으로 표시될 수 있다.

#### 추가
- **GUI 설정 편집기** ([docs/EDITOR_GUIDE.md](docs/EDITOR_GUIDE.md)) — CodeMirror 6 로컬 번들. 파일과 권한의 `내용·편집 / 권한·ACL / 파일 상세 / 변경 비교` 탭, 텍스트 파일 더블클릭 = 읽기 전용 미리보기, 인프라 서비스 설정 경로의 `열기/편집`, 토폴로지 카드의 `설정 열기`.
  저장은 `file.save_text` 액션: 버전 충돌(409 성격 `conflict` 상태 신설), 심볼릭·하드 링크·상위 경로 바꿔치기 검사, 백업, O_EXCL 임시 파일 + fsync + rename, 소유자·모드·xattr/ACL·인코딩·줄바꿈 보존, 다시 읽어 검증, 실패 시 복원.
  보호 파일은 읽지 않음, root 쓰기는 서비스 설정 허용 목록만(헬퍼가 다시 검사), 감사 로그에 내용 미기록, 저장 ≠ reload(검사·적용은 별도 액션), 저장 전 JSON/YAML/systemd 검사, 원격은 Ansible copy + 대상 서버 백업.
- **`service.daemon_reload`** 액션 (유닛 파일 편집 후).
- **실시간 자동 발견 토폴로지** ([docs/TOPOLOGY.md](docs/TOPOLOGY.md)) — `/api/discovery`: 패키지 → 유닛 → PID → LISTEN(소유자) → 설정 → 동작, 상태 9종, 포트 공유·충돌, 기타 LISTEN 프로그램, LAC 관리 서버 자신, 대상별 20초 캐시, 원격 대상 지원, 연결 불가 = 오류. 기존 역할 기반 WEB → WAS → DB 보기는 탭으로 유지.
- **공용 작업 영역** — 드래그·키보드(←/→, Home/End) 분할선, 탐색기 전체 / 분할 / 패널 넓게, 선택 전 패널 최소화, 화면 높이 맞춤, 1100px 이하 세로 배치. 파일과 권한·압축·암호화(GPG)에 적용.
- **탐색기** — 대상 서버 표시, 폴더 내 찾기, 열 정렬, 열 우선순위(수정 시각 → 그룹(소유자:그룹으로 합침) → 크기 순으로 숨김, 이름·권한·소유자 유지), 전체 경로 툴팁, 가로 스크롤 안내, 키보드(↑↓ Enter Space Backspace).
- **공식 Prompt 브랜드** ([docs/brand/PROVENANCE.md](docs/brand/PROVENANCE.md)) — 공식 참조 카드에서 잘라 낸 실제 픽셀(다시 그리기·확대 없음, `scripts/brand_crop.py` 로 재현): 사이드바 HackNyang LAC, 로그인·초기 설정, 대시보드 강조, 파비콘, README.

#### 변경
- 이전 README 마스코트(초록 고양이 `docs/screenshots/prompt.webp`)는 공식 정체성과 달라 삭제.
- 장식용 광택 그라데이션(로그인·대시보드) 제거.

#### 수정
- 편집기 읽기에서 매우 긴 경로(ENAMETOOLONG) 등 OS 오류가 500 이 되던 문제 → `os_error` 로 보고 (v1.1 보안 검토에서 발견).
- 실제 시나리오에서 발견: 설정에서 바꾼 포트(MariaDB 3307)를 "다른 LISTEN" 으로 보이던 문제 → 유닛 자신의 프로세스 소켓은 서비스 포트("기본 포트 아님"); 아무도 듣지 않는 443 에도 "포트 공유" 경고 → 제거; 헬퍼 저장 미리보기의 백업 경로 표시 오류 → `/var/backups/lac-editor`.

#### 검증 — [VERIFICATION.md](VERIFICATION.md) "v1.1" 절
| 항목 | 결과 |
|---|---|
| pytest | 228 passed (v1.0.1: 157) |
| i18n | 누락 0 |
| 실제 서비스 (개발 VM, v1.1 헬퍼) | Apache 설치·실행·중지, Nginx 80 충돌(순차), MariaDB, 설정 포트 변경 — 토폴로지 = CLI. 헬퍼 경유 저장: 유닛 파일, Apache·Nginx·MariaDB 설정, `sshd_config`(브라우저) — 검사 실패는 reload 안 함, 모두 원본으로 복원. 역할 기반 연결 테스트 HTTP 200 / MariaDB 인사 |
| 브라우저 | 96장 — 0 JS 오류, 0 페이지 가로 넘침 (light/dark, ko/en, 1366·1440·1920 @100/110%, 390) + Before/After 비교 |
| SAST·SCA·비밀정보 | Bandit/Semgrep/Gitleaks/pip-audit 재실행 — 신규 코드의 실제 결함 0, ansible-core CVE-2026-11332(ansible-galaxy 전용, LAC 미사용) 기록 |
| root 권한 회귀 | 최종 코드·헬퍼 `3d45585d` 로 `verify_privileged.py` **181/181** (잔여물 없음) |
| **BLOCKED / NOT VERIFIED** | 별도 원격 서버, Juice-1 디자인(OAuth 대기), DAST·트래픽·strace 재평가(게시 전) |

## [1.0.1] — 2026-12-11 — 배포·설치 패키징

기능 추가가 아닌 **배포 제품화** 패치. DB 변경 없음(1.0.0 ↔ 1.0.1 롤백에 DB 복원 불필요). root 헬퍼 코어 변경 없음(재설치 불필요, `fa40396c`).

### 추가
- **라이선스** Apache-2.0 (`LICENSE`, `NOTICE` — 번들된 xterm.js·글꼴 라이선스 안내).
- **버전 정보** `VERSION` 파일 → `.git` 없는 릴리스 설치에서도 `./run.sh version`.
- **설치 스크립트** OS·아키텍처·Python 확인(Ubuntu 22.04 x86_64 외에는 `--unsupported-os` 필요), 없는 패키지만 설치, 데이터·설정 디렉터리 700, `--service` 로 백그라운드 시작, 실패 시 데이터 보존 안내.
- **운영 명령** `./run.sh start | stop | restart | status | logs | version | set-admin | backup | restore | update | rollback | service`.
  백그라운드 실행은 systemd **사용자** 유닛(root·sudo 규칙 추가 없음). `status` 는 버전·서비스·웹 응답·DB 무결성·서버별 마지막 연결 테스트·헬퍼 일치를 표시.
- **릴리스 기반 업데이트** 게시된 GitHub Release 만 대상, SHA-256 확인, 옆 폴더 설치, 사전 백업, 전환 후 상태 확인, 실패 시 자동 롤백(이전 폴더 + 업데이트 직전 DB), 수동 롤백, 오프라인 `--from`.
- **릴리스 빌드** `scripts/build_release.sh X.Y.Z OUTDIR` → `lac-X.Y.Z.tar.gz` + `SHA256SUMS`.
- **문서** README 재구성(한국어) + `README.en.md`, `docs/INSTALLATION.md`, `docs/UPGRADE.md`, `docs/DEPLOYMENT.md`, `SECURITY.md`, 이슈 템플릿, TROUBLESHOOTING 설치·업데이트 항목, 보안·신뢰 화면 스크린샷.

### 수정
- **보안·신뢰 화면의 "평가 커밋" 표시 오류**(1.0.0 에서 발생): 해시 기준 커밋(293b145)을 평가 커밋으로 보여 주던 것을 실제 평가 커밋(55a515a)으로 고치고, 무결성 칸은 "해시 기준 커밋"으로 구분. `lac/static/js/pages/security.js` 만 변경 — 영향받는 검사 재실행 내역은 [SECURITY_AND_TRUST.md](docs/SECURITY_AND_TRUST.md) §7.

### 검증
| 항목 | 결과 |
|---|---|
| pytest | 전체 통과(업데이트 검증·압축 해제 안전성 테스트 3개, 평가 커밋 표시 검사 추가) — 수치는 VERIFICATION.md |
| 설치·운영·업데이트·롤백 | 개발 VM 의 격리 환경(별도 데이터·포트 8031·유닛 `lac-test-upd`)에서 install → start → 1.0.1→1.0.2 업데이트(관리자·서버 보존) → 롤백 → 시작 실패 릴리스 자동 롤백 → backup/restore → restart/stop → 유닛 제거 |
| 보안 재검사(변경 범위) | Bandit·Semgrep·Gitleaks(이력 포함)·pip-audit 전체 재실행, 보안 화면 UI 점검 |
| **미검증** | **깨끗한 Ubuntu 22.04 VM 설치**, **GitHub Release 에서 내려받는 설치·업데이트**(릴리스 미게시) — 새 VM 과 게시 결정 후 |

## [1.0.0] — 2026-12-11 — Stable Baseline

강사가 실제 Linux 수업에서 사용할 **기준 버전**. 지금까지 구현·검증한 기능을 그대로 확정한 것이며, 정식 운영 환경의
모든 위험을 제거했다는 뜻도, 아래 "미검증" 항목까지 완료했다는 뜻도 아니다.

### 포함 범위
- **Standalone 관리(18개 영역 + 확장)**: 대시보드, 사용자·그룹(sudo 권한·SSH 키·chage), 파일과 권한(ACL·재귀 변경),
  네트워크(nmcli·경로·호스트 이름, 자동 롤백), 방화벽(UFW·nft, 자동 롤백), 프로세스와 포트(renice·시그널),
  서비스(mask·기본 부팅 대상·at), 로그(logger·저널 보관·logrotate), 패키지(hold·dpkg 검증), 작업 스케줄러(cron·systemd 타이머),
  커널과 시간(sysctl·시간대), 스토리지(파티션·fstab·스왑·쿼터·RAID·LVM·스냅숏), 암호화(GPG·LUKS), 압축(AES ZIP/7z 포함 8형식),
  백업(증분·rsync 미러), 무결성, 명령어 가이드, 감사 이력, 웹 터미널, Textual TUI.
- **인프라 서비스**: SSH/SFTP chroot, DNS(BIND9), DHCP, 시간 동기화, NFS, Samba, Nginx(HTTPS 포함)·Apache 가상 호스트,
  Tomcat .war 배포, MariaDB(DB·계정·권한), WEB → WAS → DB 토폴로지(설정상 관계와 실제 통신 확인 구분).
- **Phase 4 중앙 관리**: 서버 인벤토리, 호스트 키 지문 비교 신뢰, SSH 조회·검증 + Ansible 모듈 변경, 원격 웹 터미널,
  대상 서버 안에서 동작하는 네트워크·방화벽 롤백. 모든 관리 화면이 선택한 서버를 대상으로 동작.
- **Phase 5 원격 접속(선택)**: Tailscale Serve HTTPS, Host·Origin·CSRF 검사 유지, Funnel 미사용.
- **UI·UX 통합 개선**: 강의용 가독성·시각화, ko/en, 라이트/다크, 1366~1920 및 390px.
- **Security Assurance & Trust**: 10개 영역 검사, 발견 7건 수정, 보안·신뢰 화면과 보고서.

### 이번 마무리에서 바뀐 것
- 보안 검사 도구 `scripts/security/run_dast.py` 가 라우트 목록용 임시 데이터 폴더(`/tmp/lac-test-dast-routes-*`)를 남기던 문제
  수정(`293b145`). 수동 ZAP 재실행 결과는 이전과 동일(수용 위험·정보 항목만), 잔여 폴더 0.
- 문서: 강사용 가이드, 수업 피드백 양식, README 원격 관리·기능 목록 갱신, PROJECT_STATUS 의 오래된 🟡 표기 정정.
- 제품 코드(`lac/`)는 보안 평가 커밋 `55a515a` 와 **바이트 단위로 동일**(지문 `1e65e147…`). root 헬퍼 변경 없음(`fa40396c`).

### 검증 결과 (재사용한 기존 증거와 이번 실행 구분)
| 항목 | 결과 | 시점·대상 |
|---|---|---|
| 자동 테스트 | pytest **154 passed**, i18n 1115 키 누락 0 | 이번 실행 (`293b145` 이후 코드) |
| 브라우저 회귀 | 전체 화면·탭·서랍·폼 **150 뷰 문제 0건** (local 1366 ko light, DB-01 1440 en dark, DB-01 390 en) | 이번 실행 |
| 보안 화면 | 58 뷰 문제 0건 (ko/en, light/dark, 1366/1440/1920/390) | 2026-12-11, `55a515a` |
| 보안 10개 영역 | 정의된 범위에서 모두 PASS, 발견 7건 수정·재검사 | 2026-12-11, `55a515a` — [보고서](docs/SECURITY_AND_TRUST.md) |
| root 권한 회귀 | 78/78 (보안 수정 영향 영역) | 2026-12-11, 헬퍼 `fa40396c` |
| root 권한 전체 실측 | 176/176 | 2026-12-11, `be3062a`, 헬퍼 `9b3702e0` (이후 미재실행) |
| DB-01 실제 원격 검증 | 영역별 기록 | 2026-12-09~11 — [VERIFICATION.md](VERIFICATION.md) |
| 릴리스 무결성 | `docs/security-evidence/SHA256SUMS` 재생성·검증 | 이번 실행 (태그 커밋) |

### 미검증 항목과 다음 검증 조건
| 항목 | 상태 | 검증 조건 |
|---|---|---|
| 재부팅 후 설정 유지(fstab·sysctl.d·mdadm.conf·기본 부팅 대상·저널 보관) | 미검증 | 테스트 VM(DB-01 등) 재부팅에 대한 사용자 승인 |
| 다중 노드: DNS 보조 서버, NFS/Samba 클라이언트, 여러 서버 일괄 작업 | 미검증(BLOCKED) | DB-02·DB-03 IP·계정 제공 후 서버 등록 |
| 실제 프로젝터 가독성 | 미검증 | 강의실 리허설 — 결과는 [CLASSROOM_FEEDBACK](docs/CLASSROOM_FEEDBACK.md) |
| 실기기 스마트폰 | 일부(사용자 보고: Galaxy S24 HTTPS 로그인·대시보드·프로세스·감사, 2026-12-09) | 수업 중 사용 시 피드백 기록 |
| 스크린 리더 | 미검증 | 실제 보조기기 사용자 확인 |
| 보안: 상태 변경 엔드포인트 능동 DAST, Tailscale HTTPS 캡처, DB-01 내부 실행 추적 | NOT TESTED | 별도 격리 환경·일정 |
| 보안: 다중 노드 | BLOCKED | 위 다중 노드와 동일 |
| 보안: 다중 역할 인가 | N/A | 관리자 단일 역할 |
| 관리 서버 자신에서 의도적으로 실행하지 않은 변경(시간대·호스트 이름·저널 보관·경로·인프라 서버, 패키지 제거) | 로컬 미실행 | DB-01 에서 검증됨. 관리 서버 보호를 위해 유지 |

### 남은 위험 (보안 평가)
R-01 ansible-core 권고(수용), R-02 CSP style-src 인라인(수용), R-03 감사 DB 변조 탐지 없음(수용),
R-04 경로 검사·사용 사이 경쟁 조건(완화), R-05 루프백 평문 HTTP(수용) — 상세는 [SECURITY_AND_TRUST.md](docs/SECURITY_AND_TRUST.md).

### 알려진 UI 제한
넓은 표는 390px 에서 가로 스크롤, 정렬 화살표 10px·kbd 11px, 일부 관계 시각화(사용자→그룹, ACL, sudo, DNS, DHCP, NFS)는
이전 라운드와 동일한 표현.
