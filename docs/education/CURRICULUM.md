# LAC Prompt 교육과정과 근거 연결표

## 지금 열리는 수업 01 · 서비스

질문은 “서비스가 지금 실행 중이면 재부팅할 때도 자동으로 시작할까?”이다. 사전 지식은 표에서 같은 이름을 찾고 두 값을 읽는 정도다. 누구나 바로 연다. 터미널은 명령을 글자로 입력하는 곳이고 GUI는 값을 화면에서 찾는 곳이다. systemd는 서비스 등 관리 대상을 유닛 단위로 관리한다.

학생이 예상한 뒤 터미널 기록 또는 자기 관찰을 읽는다. 양쪽 값을 대응시키고 원리를 실험한다. 새로운 조건에서 독립적으로 답한 뒤 근거·한계·다음 확인을 30초로 정리한다. 수업에서 직접 관찰을 하려면 강사가 준비한 같은 대상의 Ubuntu 터미널과 LAC가 있어야 한다.

### 학생 질문과 자료 출처

아래 경로는 저장소 루트 기준이다. **서비스**는 `#/services`다. 서버 대시보드와 인프라 서비스 전문 콘솔은 다른 화면이다. 실측 범위는 이번 교육 작업에서 직접 확인한 부분만 표시한다.

| 학생 질문 | 읽기 명령 | 필드 | LAC 메뉴와 소스 위치 | 실측 여부 | 흔한 오답 | 다음에 볼 곳 |
|---|---|---|---|---|---|---|
| 같은 서비스를 보고 있나? | `systemctl list-units --type=service --all --no-pager` 후 `systemctl show` | UNIT, Id, LoadState | 시스템 → 서비스 → 유닛(Unit), `lac/static/js/pages/services.js`의 table과 details | Ubuntu 명령 확인, LAC는 코드 확인 | 목록에 없으면 중지 | 선택 서버, 상세 제목, 정의가 loaded인지 |
| 지금 실행 중인가? | `systemctl show`, `systemctl is-active` | ActiveState ↔ active, SubState ↔ sub | 활성 상태(Active)와 그 옆 세부 값, `lac/core/queries/ops.py`의 services와 service_detail | 터미널 실측, LAC는 코드 확인 | active면 항상 데몬 상주·정상 응답 | SubState, 상세, 필요하면 별도 응답 확인 |
| 시작 경로에 연결됐나? | `systemctl show`, `systemctl is-enabled` | UnitFileState ↔ enabled | 부팅 시(At boot), `lac/web/app.py`의 services와 service_detail | 터미널 실측, LAC는 코드 확인 | enabled면 현재 실행, disabled면 절대 시작 불가 | 현재 설정과 실행을 따로 확인, 프리셋과 구별 |
| 두 화면이 다르면? | 같은 명령 재조회 | Id와 위 네 필드, 각각의 조회 시점 | 표 위 시각 안내와 새로고침, `lac/web/unitcache.py`, `services.js`의 load/full/draw | 코드·교재 반례 시험 | 읽는 중이면 꺼짐 | 대상·유닛·시점, 읽기 오류, 목록과 상세 차이 |
| 명령과 LAC 작업이 어디서 이어지나? | 명령어 가이드에서 systemctl 검색 | 명령, 옵션, 사용하는 작업 | 학습과 감사 → 명령어 가이드(`#/guide`), `lac/static/js/pages/guide.js`, `lac/core/guide.py` | 코드 확인 | 가이드 예시도 실행해야 함 | 읽기 명령만 사용, 작업 버튼은 누르지 않음 |

### 운영판에서 값이 오는 경로

- `lac/static/js/app.js`의 NAV와 대상 전환, `i18n.js`의 메뉴 번역을 기준으로 한다. **시스템(System) → 서비스(Services)**에서 이름을 검색해 **새로고침(Refresh)**한다. 유닛 이름의 .service는 표에서 생략된다. Sub는 활성 상태와 한 칸에 보인다. LoadState 전용 열은 없다.
- 선택 서버는 탭별로 고정된다. `/api/services`는 `ex_for(request)`로 대상을 고른다. `ops.services`가 실행 목록과 파일 목록을 합친다. 실행 목록에 없고 파일만 있는 행에 load는 빈 문자열, active/sub는 inactive/dead를 넣는다. 이 조합은 상세에서 다시 확인한다. 대시보드의 `lac/core/queries/system.py:services_status`는 별도 show 조회로 미존재와 중복 Id를 거른다.
- 화면은 먼저 `?defer=1`로 조회한다. `d.run.read_at`과 `d.boot.read_at`은 서로 다를 수 있다. 실행 목록은 매번 읽고, 로컬의 설정은 파일 변화가 없으면 앞서 읽은 값을 쓸 수 있다. 로컬 화면이 보이고 상세 창이 닫혀 있으며 설정을 기다리지 않을 때 10초마다 확인한다. 원격은 이 주기 확인을 하지 않는다. 새로고침과 두 번째 응답에서 실행 상태도 다시 읽는다.
- `d.boot.state`가 pending이면 enabled는 null이고 **읽는 중…**, unread이면 null이고 **알 수 없음**이다. current여도 설정이 빈 문자열이면 대시가 나온다. 실행을 못 읽으면 active와 sub는 null이다. 오류·빈칸·권한 부족에서 비활성이나 정상으로 추정하지 않는다. 교재의 ‘권한 부족’과 ‘이전 시점’은 학생이 구분해 기록하는 사유로 API 상태명이 아니다.
- 상세는 `/api/services/{unit}`의 show 속성과 별도로 is-enabled의 현재 파일 조회를 표시한다. show의 UnitFileState는 systemd가 기억한 값과 관련되므로 파일을 바꾼 직후 결과가 다를 수 있다. preset은 권장 정책이다. 어느 쪽이 틀렸다고 단정하지 않는다.
- 이 규칙은 [성능 기록 8.6](../PERFORMANCE.md), [기존 강사용 안내](../INSTRUCTOR_GUIDE.md), [서비스 콘솔 출처 구분](../SERVICE_CONSOLES.md)과 함께 읽는다. 기존 실측과 시험용 가상 데이터는 이번 학생 실측에 합산하지 않는다.

### 독립 확인과 한계

단원 ID는 `lac.services.run-boot`, 규칙 버전은 1, 변형은 S01–S12다. 단원별 필수 문항 자료의 수·ID·조건·출처를 확인한다. 자료가 깨지면 판정을 중단한다. 공식적인 성적이나 과정 수료를 발급하지 않는다.

| 구분 | 인정되는 근거 |
|---|---|
| 둘러보기·함께 보기 | 위치와 용어를 읽는다. 점수는 없다. |
| 기록으로 연습 | 2026-12-31 16시 12분 KST에 Ubuntu 22.04.5에서 확인한 cron.service의 다섯 필드다. 당시의 LAC 관찰은 없다. |
| 연습판·해설·재시도 | 교육용 조건에서 나온 해석이다. 같은 조합을 보고 다시 답하면 연습이다. 실제 환경 성공으로 집계하지 않는다. |
| 독립 개념 확인 | 처음 보는 조건 한 건에서 실행, 설정, 해석의 한계, 별도 대조 상황을 모두 맞힌다. 단일 단원으로 과정 전체 수료는 없다. 복습 오답은 획득한 확인을 지우지 않는다. |
| 내 관찰 | 두 입력값의 일치 여부만 비교한다. 원본이나 실제 서버를 검증하지 않는다. |
| 실제 환경·강사 확인 | 강사가 같은 환경의 실제 화면과 학생의 설명을 보고 별도로 확인한다. 자동 완료 항목이 없다. |

### 근거 문서

2026-12-31에 Ubuntu의 systemd 249에서 `man systemctl`의 list-units, show, is-active, is-enabled 표와 --now, `man systemd.unit`의 [Install], `man systemd.service`의 RemainAfterExit 설명을 읽었다. 웹 공식 문서도 열람 시 표시된 systemd 263의 [systemctl](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html), [systemd.unit](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html), [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html) 해당 절을 확인했다. 최신판의 신규 옵션을 Ubuntu 22.04에 가정하지 않는다. 새 상태 이름은 원문과 판단 보류를 유지한다. 명령 재현은 [검증 기록](VERIFICATION.md)에 있다.

## 지금 열리는 수업 02 · 저장소 한 과제

[디스크는 보이는데 왜 df에 없을까?](storage.html)에서 블록 장치(데이터 블록을 읽고 쓰는 대상)와 파일시스템, 디렉터리 연결을 구분한다. 선수 조건이 없다. 학생은 같은 마운트 위치를 명령과 화면에서 찾고, 장치명 하나가 보이지 않는 이유를 설명한다. 단원 ID는 `lac.storage.df`, 규칙 버전 1, 교육용 변형 D01–D06이다. 첫 독립 시도에서 파일시스템이 있는 층, 마운트 여부, df에 상위 이름이 없는 이유와 별도의 확인 질문까지 네 가지 판단을 맞혀야 한다.

| 학생 질문 | 읽기 명령 | 필드 | LAC 메뉴와 소스 위치 | 실측 여부 | 흔한 오답 | 다음에 볼 곳 |
|---|---|---|---|---|---|---|
| 디스크와 파티션은 어떻게 이어지나? | `lsblk`, `lsblk -o NAME,TYPE,SIZE,PTTYPE,FSTYPE,MOUNTPOINTS` | NAME, TYPE, SIZE, PTTYPE | 저장소와 데이터 → 스토리지 → 장치, `lac/core/actions/storage.py:lsblk`, `lac/static/js/pages/storage.js:node` | 명령과 열 지원 실측, GUI는 코드 | gpt나 dos를 파일시스템으로 읽음 | 자식 장치와 FSTYPE. dos는 화면에서 MBR로 표시 |
| 파일시스템은 어디 있나? | `lsblk -f` | FSTYPE, MOUNTPOINTS | 장치 트리의 종류·경로, 같은 node 함수 | 명령 실행 확인, GUI는 코드 | 디스크 전체에 항상 파티션이 있다 | 디스크 전체에 만든 경우와 LVM 논리 볼륨 확인 |
| 지금 어떤 경로에 연결됐나? | `findmnt`, `df -hT` | SOURCE, TARGET, FSTYPE, df의 Type과 연결 경로 | 마운트 → 장치·마운트 위치·파일시스템·사용량, `lac/core/queries/ops.py:storage`, `storage.js:draw` | 명령 실측, GUI는 코드 | df에 상위 장치가 없으면 데이터가 없다 | 하위 장치의 실제 연결과 가상·중복 항목 생략 여부 |
| 이 폴더만 얼마나 쓰나? | 저장소 루트에서 `du -sh docs/education`, `df -hT docs/education` | 폴더 합계와 파일시스템 전체 공간 | 마운트 표의 사용량은 findmnt에서 옴. 이 탭에는 du 전용 열 없음 | 교재 폴더만 확인 | 두 값이 같아야 한다 | 집계 범위와 읽기 권한 |
| 부팅 설정과 스왑도 같은가? | 현재 연결은 findmnt, 현재 스왑 종류는 `swapon --show=TYPE` | TARGET과 스왑 TYPE | 마운트 표 아래 fstab, 스왑 탭. `storage.js:draw`, `swapView` | 스왑 종류 조회 명령 확인. fstab 실습 미실시 | fstab 항목은 지금 연결됨, 모든 스왑은 파티션 | 설정과 실제 상태, 파일과 파티션 구분 |

`#/storage`에서 새로고침하면 `/api/storage`가 선택 서버의 `ex_for(request)`를 통해 자료를 읽는다. 제품의 lsblk 요청은 단수 MOUNTPOINT를 사용한다. 교재의 복수 MOUNTPOINTS는 여러 연결을 보여 줄 수 있다. 장치 트리의 대시와 필터로 숨긴 행은 미마운트의 증명이 아니다. 마운트 표는 findmnt의 TARGET, SOURCE, FSTYPE, USE% 등을 표시하고 사용률이 숫자 형식이 아닌 행을 기본으로 감춘다. 장치 탭에는 snap 루프 장치 표시 선택도 있다.

2026-12-31에 Ubuntu에 설치된 util-linux 2.37.2의 man lsblk·findmnt·swapon, GNU coreutils 8.32의 man df·du와 [GNU Coreutils 9.10 설명서 14.1–14.2](https://www.gnu.org/s/coreutils/manual/coreutils.pdf#page=163)를 확인했다. 웹에서 열리지 않은 Ubuntu 판본은 설치된 매뉴얼과 명령을 기준으로 했다. 실측 기록은 두 명령의 ext4 종류만 사용한다. 모든 구조 그림은 수업용 조건이며 실제 장치 구성을 옮기지 않았다.

## 이후의 순서

사용자·권한에서는 현재 셸과 계정 DB, 디렉터리 탐색과 ACL을 비교한다. `#/permissions`와 `lac/static/js/pages/permissions.js`에서 파일 상세 조회 경로를 확인했다. 이후 프로세스·포트와 응답, 네트워크·이름 해석, 로그·감사, 종합 장애 설명을 각각 검증한다. 이 항목들은 수업으로 구현하지 않았다.

운영판 메뉴 연결은 별도 승인을 받은 뒤 검토한다. 학습과 감사에서 읽기 전용 교재를 열고, 대상과 조회 시점을 직접 대조하는 교육 흐름을 유지하는 것이 제안이다. 현재 링크, API, 권한 경계, 설치 경로에는 변화가 없다.
