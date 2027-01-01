# LAC Prompt 교육과정과 근거 연결표

v1.4.0 로그인 화면의 단원 번호는 아래 교재와 같다. [강사용 진행표](CLASSROOM.md)의 **단원 순서와 반례**에서 각 관찰에 쓸 명령·출력 열과 바꿔 볼 조건을 찾는다. 01은 부팅 설정을 확인한 뒤 같은 서비스의 실행 교체를 대조한다. 09에서는 복구 전후에 동일한 요청을 확인하고 기대 코드와 실제 코드를 설명한다. 강사는 30초 설명과 마지막 3분 설명을 별도로 듣는다.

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

## 지금 열리는 수업 02 · 저장소

[디스크는 보이는데 왜 df에 없을까?](storage.html)에서 블록 장치(데이터 블록을 읽고 쓰는 대상)와 파일시스템, 디렉터리 연결을 구분한다. 선수 조건이 없다. 학생은 같은 마운트 위치를 명령과 화면에서 찾고, 장치명 하나가 보이지 않는 이유를 설명한다. 단원 ID는 `lac.storage.df`, 규칙 버전 1, 교육용 변형 D01–D06이다. 첫 독립 시도에서 파일시스템이 있는 층, 마운트 여부, df에 상위 이름이 없는 이유와 별도의 확인 질문까지 네 가지 판단을 맞혀야 한다.

| 학생 질문 | 읽기 명령 | 필드 | LAC 메뉴와 소스 위치 | 실측 여부 | 흔한 오답 | 다음에 볼 곳 |
|---|---|---|---|---|---|---|
| 디스크와 파티션은 어떻게 이어지나? | `lsblk`, `lsblk -o NAME,TYPE,SIZE,PTTYPE,FSTYPE,MOUNTPOINTS` | NAME, TYPE, SIZE, PTTYPE | 저장소와 데이터 → 스토리지 → 장치, `lac/core/actions/storage.py:lsblk`, `lac/static/js/pages/storage.js:node` | 실측 후 장치 탭 표시 코드로 disk·GPT·part 배지 대조 | gpt나 dos를 파일시스템으로 읽음 | 자식 장치와 FSTYPE. dos는 화면에서 MBR로 표시 |
| 파일시스템은 어디 있나? | `lsblk -f` | FSTYPE, MOUNTPOINTS | 장치 트리의 종류·경로, 같은 node 함수 | 실측 후 ext4 배지 확인, 전체 장치·LV는 개념도 | 디스크 전체에 항상 파티션이 있다 | 디스크 전체에 만든 경우와 LVM 논리 볼륨 확인 |
| 지금 어떤 경로에 연결됐나? | `findmnt`, `df -hT` | SOURCE, TARGET, FSTYPE, df의 Type과 연결 경로 | 마운트 → 장치·마운트 위치·파일시스템·사용량, `lac/core/queries/ops.py:storage`, `storage.js:draw` | 명령 실측, GUI는 코드 | df에 상위 장치가 없으면 데이터가 없다 | 하위 장치의 실제 연결과 가상·중복 항목 생략 여부 |
| 이 폴더만 얼마나 쓰나? | 저장소 루트에서 `du -sh docs/education`, `df -hT docs/education` | 폴더 합계와 파일시스템 전체 공간 | 마운트 표의 사용량은 findmnt에서 옴. 이 탭에는 du 전용 열 없음 | 교재 폴더만 확인 | 두 값이 같아야 한다 | 집계 범위와 읽기 권한 |
| 부팅 설정과 스왑도 같은가? | 현재 연결은 findmnt, 현재 스왑 종류는 `swapon --show=TYPE` | TARGET과 스왑 TYPE | 마운트 표 아래 fstab, 스왑 탭. `storage.js:draw`, `swapView` | 활성 file과 fstab의 루트 설정 조회·모델 대조, 부팅 결과 미실시 | fstab 항목은 지금 연결됨, 모든 스왑은 파티션 | 설정과 실제 상태, 파일과 파티션 구분 |

`#/storage`에서 새로고침하면 `/api/storage`가 선택 서버의 `ex_for(request)`를 통해 자료를 읽는다. 제품의 lsblk 요청은 단수 MOUNTPOINT를 사용한다. 교재의 복수 MOUNTPOINTS는 여러 연결을 보여 줄 수 있다. 장치 트리의 대시와 필터로 숨긴 행은 미마운트의 증명이 아니다. 마운트 표는 findmnt의 TARGET, SOURCE, FSTYPE, USE% 등을 표시하고 사용률이 숫자 형식이 아닌 행을 기본으로 감춘다. 장치 탭에는 snap 루프 장치 표시 선택도 있다.

2026-12-31에 Ubuntu에 설치된 util-linux 2.37.2의 man lsblk·findmnt·swapon, GNU coreutils 8.32의 man df·du와 [GNU Coreutils 9.10 설명서 14.1–14.2](https://www.gnu.org/s/coreutils/manual/coreutils.pdf#page=163)를 확인했다. 웹에서 열리지 않은 Ubuntu 판본은 설치된 매뉴얼과 명령을 기준으로 했다. 첫 실측 기록은 두 명령의 ext4를 사용했다. HOME에서 한 장치의 상하 관계, 교재 폴더의 합계, 루트 설정과 활성 스왑 종류를 추가 확인했다. 구조를 선택해 보는 그림은 개념도다.

### HOME B1의 추가 근거

| 학생 질문 | 읽기 명령 | 필드 | LAC 메뉴와 소스 위치 | 실측 여부 | 흔한 오답 | 다음에 볼 곳 |
|---|---|---|---|---|---|---|
| 내 폴더와 장치가 어떻게 연결되나? | `findmnt -T docs/education -o FSTYPE,MAJ:MIN`, lsblk의 같은 장치 번호 | MAJ:MIN, TYPE, PTTYPE, FSTYPE | 장치와 마운트 탭, `storage.js:node`와 `draw` | disk → gpt → part → ext4, 네 배지만 브라우저 독립 렌더링 | ext4가 같으면 같은 장치 | 소스와 대상 경로를 확인하고 계층을 다시 추적 |
| VMware의 disk가 물리 매체 한 개를 뜻할까? | `lsblk`, `lsblk -f` | TYPE, 계층과 FSTYPE | 장치와 RAID · LVM, `storage.js:volumes` | VM 장치 확인. 물리 매체, dos, LVM은 NOT RUN | LVM2_member가 마운트할 파일시스템 | 하위 LV, 파일시스템과 연결 위치 |
| 설정이 현재 마운트와 같을까? | `findmnt --mountpoint / -n -o FSTYPE`, `findmnt --fstab --mountpoint / -n -o FSTYPE,OPTIONS` | FSTYPE, noauto와 x-systemd.automount의 유무 | 마운트 아래 fstab, `lac/core/actions/storage.py:fstab_entries` | 루트의 설정 확인. 교재 경로가 속한 별도 마운트는 일치 항목 미확인 | 설정만 있으면 항상 연결 | 조회 범위, 조건과 실제 현재 연결. 목록 읽기 실패도 빈 목록으로 보일 수 있음 |
| 스왑 파일은 어디서 보나? | `swapon --show=TYPE` | TYPE | 스왑 탭, `lac/core/actions/swap.py:active`, `storage.js:swapView` | 활성 file을 모델과 대조. 파티션은 NOT RUN | 부팅 시 켜짐이 현재 사용 중 | 사용 중 표시와 설정 배지를 분리 |

처음 두 표의 화면 대조는 운영판 세션에 접속하지 않고 진행했다. 실측한 장치 두 행에서 네 분류만 가져와 LAC의 실제 `pages/storage.js`가 배지를 만들도록 했다. 스왑과 fstab은 조회 코드까지만 확인했다. 부팅 설정의 이름과 옵션은 비식별 분류로만 비교한다.

설치된 fdisk·fstab·systemd.mount 매뉴얼과 [fdisk의 파티션 테이블 설명](https://man7.org/linux/man-pages/man8/fdisk.8.html), [fstab 필드](https://man7.org/linux/man-pages/man5/fstab.5.html), [systemd.mount의 자동 마운트 옵션](https://www.freedesktop.org/software/systemd/man/latest/systemd.mount.html), [Red Hat Enterprise Linux 9의 LVM 개요](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/configuring_and_managing_logical_volumes/overview-of-logical-volume-management_configuring-and-managing-logical-volumes)를 대조했다. LVM은 구조 설명에만 활용했다.

## 지금 열리는 수업 03 · 사용자와 권한

[파일에 쓰기 권한이 있는데 저장이 거부될 수 있을까?](permissions.html)에서 파일 내용과 부모 디렉터리의 항목을 구별한다. 선행 지식은 폴더와 파일의 관계다. 단원 ID는 `lac.permissions.diagnosis`, 규칙 버전 1, 조건 P01–P12다. 동작 가능 여부, 근거, 다음에 볼 자료를 첫 독립 시도에서 모두 맞히고 한계를 설명한다.

| 학생 질문 | 읽기 명령 | 필드 | LAC 메뉴와 소스 위치 | 실측 여부 | 흔한 오답 | 다음에 볼 곳 |
|---|---|---|---|---|---|---|
| 누구의 권한을 보나? | id, getent passwd | 유효 UID·GID, passwd의 세 번째·네 번째 값 | 계정과 권한 → 사용자 → 상세, `lac/static/js/pages/users.js`, `lac/core/queries/accounts.py:user` | 본인만 실측, 조회 모델 대조 | 이름만 같으면 동일 | 같은 서버에서 UID·GID 대조 |
| 어느 그룹이 적용되나? | id -G, 계정을 지정한 id -G, getent group | 현재 그룹과 계정의 기본 GID·명시적 구성원 | 그룹 → 멤버, `pages/groups.js`, `accounts.py`의 primary_members와 all_members | 두 집합의 차이와 명시적 목록 확인 | 표시된 그룹이 기존 셸에 즉시 적용 | 현재 프로세스 신원. 차이의 원인은 보류 |
| 저장은 어디에 쓰나? | ls -ld, stat | 파일과 부모 각각의 숫자·문자 모드, 소유자 | 파일과 권한 → 권한·ACL, `pages/permissions.js:symbolic`, `lac/core/queries/files.py:detail` | 새 임시 폴더에서 내용 추가·새 항목 생성·이름 변경, 표시 함수 대조 | 파일 w면 항상 저장 | 상위 x, 부모 w와 x, 작업 방식 |
| 누가 파일을 읽거나 바꿀 수 있나? | getfacl -p, stat | user, group, mask, 유효 권한 | 파일 상세 → getfacl, `files.py:detail` | 접근 ACL과 mask 교집합 실측, 다른 사용자 동작 미실시 | 그룹 표시만으로 모든 멤버의 권한 확정 | 일치한 ACL 항목, 상위 경로, 추가 제한 |
| 생성과 변경이 같은가? | umask, stat, id | 생성 요청·제한·소유권·특수 비트 | 권한·ACL의 모드와 소유권, `pages/permissions.js`. 셸의 생성 마스크는 이 화면에 없음 | 임시 항목에서 chmod, 같은 신원으로 chown, SGID 상속, Sticky 표기 | umask가 기존 항목도 바꿈 | 생성 당시 요청과 부모의 기본 ACL |
| 관리 명령을 실행할 수 있나? | id와 허용된 정책 자료 | 현재 신원, 대상 사용자, 허용 명령 | 사용자 상세, `pages/users.js:sudoBox` | 그룹에 따른 판정 한계만 연습. sudo 실행 NOT RUN | 그룹명만 보고 실행 가능 확정 | 강사가 승인한 정책 근거 |

일반 사용자와 로컬 파일시스템을 기본 조건으로 정했다. 실험실은 디렉터리의 이름 열람·경로 탐색, 파일 내용 읽기·추가, 새 이름 생성과 같은 디렉터리 내 이름 변경을 계산한다. 확장 ACL이 개입하거나 적용할 신원을 모르면 보류한다. 기본 ACL이 있으면 umask만으로 결과를 산출하지 않는다. LAC의 읽기·쓰기 가능 표시는 조회 계정 기준이다. 상세 조회가 실패해 목록만 남거나 ACL을 읽지 못할 수 있다.

Ubuntu에서 id·getent·chmod·sudo·umask·path_resolution의 매뉴얼을 확인했다. [경로 탐색](https://man7.org/linux/man-pages/man7/path_resolution.7.html), [inode의 모드 비트](https://man7.org/linux/man-pages/man7/inode.7.html), [umask와 기본 ACL](https://man7.org/linux/man-pages/man2/umask.2.html), [ACL 검사 순서](https://man7.org/linux/man-pages/man5/acl.5.html), [소유권 변경](https://man7.org/linux/man-pages/man2/chown.2.html), [실행 시 신원과 예외](https://man7.org/linux/man-pages/man2/execve.2.html), [sudo 정책](https://www.sudo.ws/docs/man/sudo.man/)도 참조했다. 실제 유효 권한 전체를 계산하는 도구로 사용하지 않는다.

## 지금 열리는 수업 04 · 프로세스·서비스·포트

[포트가 수신 대기 중이면 웹 페이지도 열릴까?](processes.html)에서 누가 실행 중인지, 유닛이 어떤 상태인지, 어디에서 통신을 기다리는지, 애플리케이션이 무엇을 돌려줬는지, 외부에서 도달하는지를 구분한다. 서비스 수업의 두 상태를 먼저 떠올리면 도움이 된다. 단원 ID는 `lac.processes.evidence`, 규칙 버전 1, 조건 T01–T12다. 새 조건에서 결론, 근거, 보완 자료 세 가지를 맞히고 관찰한 범위를 설명한다.

| 학생 질문 | 읽기 명령 | 필드 | LAC 메뉴와 소스 위치 | 실측 여부 | 흔한 오답 | 다음에 볼 곳 |
|---|---|---|---|---|---|---|
| 이 프로세스가 있었나? | ps -p와 지정한 PID | PID, PPID, STAT, 명령 | 시스템 → 프로세스와 포트 → 프로세스, `lac/core/queries/ops.py:processes`, `lac/static/js/pages/processes.js:procTable` | cron의 PID·STAT·명령과 임시 프로그램의 PID 확인 | PID가 같으면 언제나 같은 프로그램 | 서버·시점과 명령, 상세의 부모와 유닛. 목록에 STAT 전용 열은 없음 |
| 유닛이 어떤 상태인가? | systemctl show | Id, LoadState, ActiveState, SubState, MainPID | 시스템 → 서비스 → 상세, `ops.py:service_detail`, `pages/services.js` | cron.service에서 양수 주 PID와 ps 대조 | active면 항상 프로세스가 상주 | 두 상태와 주 PID, 0이면 현재 주 PID 없음 |
| 대기하는 소켓이 있나? | ss -H -tulpn, 실습 주소와 번호로 한정 | 프로토콜, 상태, 로컬 주소, 포트, 소유 PID | 프로세스와 포트 → 수신 대기 포트, `ops.py:ports`, `parse_ss`, `pages/processes.js:listenTable` | 일반 사용자 루프백 TCP와 UDP, 소켓 해석 모델 대조 | 소유 PID가 없으면 소유자가 없다 | 소유 정보 제한, cgroup과 작업자 PID |
| 기존 연결은 새 연결도 받는가? | ss의 established 상태 | 로컬·상대 주소와 프로토콜 | 연결 탭, `pages/processes.js:estTable` | 화면 코드 확인, 연결 탭 실측 NOT RUN | 연결이 있으면 계속 수신 대기 | 같은 조건의 LISTEN을 별도 확인 |
| 웹 요청에 응답했나? | 허용한 로컬 GET의 curl 상태 코드 | 요청 위치·경로·기대 코드·실제 코드 | 위 두 메뉴에 일반 HTTP 성공 판정 열은 없음 | 임시 경로 404와 200 실측 | 404는 응답 없음 | 같은 요청의 조건과 예상 응답 |
| 다른 위치에서도 되는가? | 승인된 다른 위치의 해당 요청 기록만 사용 | 위치·시점·예상 결과 | 로컬 유닛·프로세스·포트만으로는 확인 불가 | 외부 접근과 방화벽 검증 NOT RUN | 로컬에서 응답하면 모두 접속 가능 | 특정 위치와 경로에서 얻은 증거만 사용 |

`#/processes`의 프로세스 탭은 화면이 보이고 자동 새로고침을 켠 경우 등에 한해 주기적으로 목록을 다시 읽는다. 수신 대기와 연결 탭은 직접 새로고침한다. 포트 조회가 보통 사용자 범위이면 소유 정보가 제한될 수 있다. 서비스 상세는 MainPID와 상태 트리에서 찾은 PID를 소켓 소유 PID와 연결한다. 서비스 상세의 포트 누락은 대기가 없다는 증명이 아니다. 임시 프로그램 관찰과 cron.service 관찰은 서로 독립이다.

설치된 ps·ss·systemd.socket·curl 매뉴얼을 검토했다. [ps 상태 문자](https://man7.org/linux/man-pages/man1/ps.1.html), [ss 대기 소켓과 프로세스 표시](https://man7.org/linux/man-pages/man8/ss.8.html), [systemd의 MainPID](https://www.freedesktop.org/software/systemd/man/latest/org.freedesktop.systemd1.html), [소켓 활성화](https://www.freedesktop.org/software/systemd/man/latest/systemd.socket.html), [HTTP 상태 코드 의미](https://www.rfc-editor.org/rfc/rfc9110.html#section-15), [curl의 프록시 제외와 출력 옵션](https://curl.se/docs/manpage.html)을 함께 확인했다. B1–B3의 매뉴얼과 웹 근거를 확인한 날짜는 2026-12-31이다. 실제 시험 버전과 재현 명령은 [검증 기록](VERIFICATION.md)에 있다.

## 지금 열리는 수업 05 · 인터페이스와 주소

[학생 화면](network.html)과 [강사용 카드](teacher.html#network)에서 “인터페이스가 UP이면 IP 주소도 있을까?”로 시작한다. 하나의 이름에 플래그, 운용 상태와 여러 주소가 연결된다. 각 질문에 필요한 필드가 무엇인지 짚고 그 필드로 알 수 없는 사실을 나눈다.

| 학생 질문 | 터미널에서 볼 근거 | LAC의 대응 위치와 판정 범위 |
|---|---|---|
| 장치가 보이나? | `ip link`의 번호 뒤 이름과 목록 범위 | 네트워크 → 인터페이스의 카드 제목. 다른 서버나 다른 네트워크 네임스페이스에 같은 이름이 있을 수 있다. |
| 관리상 켜졌나? | 꺾쇠 안의 독립된 `UP` | 카드 상태 배지는 운용 상태다. 관리 플래그는 터미널에서 따로 확인한다. |
| 물리 유선 링크의 신호가 있나? | 장치 종류와 `LOWER_UP` 또는 `NO-CARRIER` | 전용 표시가 없다. 신호 미감지의 원인은 미확인이다. 가상 장치에서 호스트의 물리 상태를 추정하지 않는다. |
| 커널이 보고한 운용 상태는? | `ip link`의 state와 `ip -br addr` 두 번째 열 | `operstate`가 배지로 표시된다. UNKNOWN과 조회 실패를 분리한다. |
| 각 계열에 주소가 몇 개인가? | `ip addr`의 같은 이름 아래 inet·inet6, 요약 행의 각 주소와 접두부 길이 | `addr_info`의 family별 local과 prefixlen이 IPv4·IPv6 목록에 대응한다. 표의 입력은 개수 범주에 한정한다. 주소와 접두부의 일치는 직접 확인한다. |
| 토폴로지가 현재 할당을 증명하나? | 같은 대상에서 주소 목록을 따로 읽는다. | 실시간은 서비스 발견 결과다. 역할 기반은 등록 정보다. 상단에서 읽은 시각과 캐시 여부를 확인하고 네트워크 화면의 관찰 시각과 구분한다. |

관리 활성, 드라이버 신호, 운용 상태의 관계는 [Linux 커널의 Operational States](https://docs.kernel.org/networking/operstates.html)를 따른다. 한 인터페이스에 여러 주소가 붙는 구조와 주소 조회는 [ip-address(8)](https://man7.org/linux/man-pages/man8/ip-address.8.html)를 참고한다.

### 운영판의 조회 경로

- `lac/web/app.py`의 `GET /api/network` → `lac/core/queries/ops.py`의 `network` → `lac/static/js/pages/network.js`의 인터페이스 카드. `ip -j addr show`에서 읽은 이름·상태·주소를 사용한다. 명령과 화면은 같은 커널 정보에 의존한다. 상단의 경로 그림은 전체 장치 목록을 대신하지 않는다. 카드별 수집 시각은 없으므로 관찰자가 새로고침한 시각을 적는다.
- [토폴로지](../TOPOLOGY.md)의 실시간 보기 → `GET /api/discovery` → `lac/core/queries/discovery.py` → `lac/static/js/pages/topology.js`. 패키지, 유닛, PID와 소켓을 연결한다. 수집을 마치며 기록한 `checked_at`과 대상별 캐시의 `age`를 표시한다. 캐시 유효 시간은 20초다. ‘지금 다시 읽기’는 새 조회를 요청한다. 관계 그림은 별도 `/api/infra/relations` 요청이다.
- 역할 기반 보기의 `GET /api/topology`는 등록 서버의 역할 구성을 사용한다. 마지막 연결 성공 시각은 인터페이스 조회 시각과 구분한다. 이 수업은 연결 테스트를 실행하지 않는다.

루프백 실측과 네 가지 유선 연습 조건, 12개 독립 문항을 분리했다. 입력한 범주와 구두 설명은 저장하지 않는다. 최초 독립 통과와 실습·강사 확인은 별개다. [검증 기록](VERIFICATION.md)에 CLI, 모델 재생, 표시 코드와 미실시 범위를 구분했다.

## 지금 열리는 수업 06 · 경로 선택

[06 경로 선택](routes.html) · 같은 서버에서 목적지를 바꾸면 선택 장치도 바뀔까?

`ip -br addr`는 주소 보유, `ip route show`는 표의 후보, `ip route get`은 주어진 목적지의 커널 선택을 보여 준다. `ops.network`의 `ip -j route show`가 `routes4`로 전달되고 `pages/network.js`의 라우팅 탭이 dst·gateway·dev·metric·prefsrc를 표시한다. 표에 지정된 prefsrc가 비어 있어도 get의 src는 선택될 수 있다. 정책 규칙·동률 다중 경로는 연습에서 제외한다. [ip-route(8)](https://man7.org/linux/man-pages/man8/ip-route.8.html)

23시 24분 루프백과 문서용 목적지의 dev·via·src를 텍스트와 JSON에서 대조했다. 루프백은 local이고 via가 없었으며 문서용 목적지는 via가 있었다. IPv4 경로 JSON을 LAC 변환 함수에 재생해 일치를 확인했다. 실제 결과와 수업용 조건은 서로 대체하지 않는다.

## 지금 열리는 수업 07 · 이름 해석

[07 이름 해석](names.html) · 이름으로 주소를 얻었다면 DNS가 응답했을까?

`getent ahostsv4`는 시스템의 IPv4 조회를 사용한다. [nsswitch.conf(5)](https://man7.org/linux/man-pages/man5/nsswitch.conf.5.html)의 hosts 순서와 반환 조건을 먼저 확인한다. [getent(1)](https://man7.org/linux/man-pages/man1/getent.1.html)의 조회와 지정한 로컬 스텁의 DNS 답변을 구분한다. `ops.network`가 읽은 `hosts_entries`, `resolvectl dns`, `/etc/resolv.conf`가 `pages/network.js`의 호스트 이름과 DNS 탭에 연결된다. 매핑·서버 설정으로 응답을 대신하지 않는다. 스텁은 캐시나 로컬 출처로 답할 수 있고 실제 NSS에는 추가 모듈도 있다.

23시 30분 files 우선과 localhost 루프백을 확인하고 getent 3행의 고유 IPv4 한 개를 LAC hosts 조회와 대조했다. 로컬 systemd-resolved 스텁에 dig로 물어 NOERROR와 A 행을 확인했다. 주소 집합이 일치했다. 실제 결과와 수업용 조건은 서로 대체하지 않는다.

## 지금 열리는 수업 08 · 로그와 운영

[08 로그와 운영](logs.html) · 표가 비어 있으면 사건도 없었을까?

`lac/core/queries/ops.py`의 `journal`은 journalctl JSON의 시각을 초로 변환하고 역순으로 반환한다. `GET /api/logs`와 `pages/logs.js` 저널의 유닛·시작·현재 부팅·심각도·줄 수·검색을 대조한다. 브라우저가 시각을 로컬 시간대로 표시하므로 서버의 필터 기준과 구분한다. 표의 검색과 조회 필터는 범위가 다르다. `journalctl --list-boots`는 보이는 부팅의 단서일 뿐 특정 유닛 보존 기간 전체를 입증하지 않는다. `GET /api/audit`와 `pages/audit.js`는 관리 서버의 LAC 감사 DB를 읽는다. 상단 선택만 믿지 말고 각 행의 대상·시각·작업·상태를 대조한다.

23시 33분 현재 권한에서 부팅 목록 9행과 cron.service 메타데이터 15행의 시각·최신순을 확인했다. 별도 임시 감사 DB에 모의 기록 2건을 넣어 대상 필터 1건 및 정리를 확인했다. 실제 결과와 수업용 조건은 서로 대체하지 않는다.

## 지금 열리는 수업 09 · 종합 장애 설명

[09 종합 장애 설명](incident.html) · 어제 열리던 웹 페이지가 오늘은 왜 안 보일까요?

`systemctl show`의 MainPID, `ps`의 PID와 `ss -H -tulpn`의 소켓 소유자를 LAC 서비스 상세, 프로세스와 포트에 대응시킨다. 작업자 프로세스와 주 PID는 다를 수 있다. `parse_ss`로 확인한 소켓 정보에 HTTP 결과는 없다. 어제와 오늘의 기존 요청 기록은 같은 관찰 위치·이름·주소 계열·경로인지 먼저 확인한다. 네트워크 화면에서 장치와 DNS 설정을, 저널에서 부팅과 시각을 대조한다. 요청을 확인하지 못했으면 응답은 미확인으로 둔다.

23시 35분 임시 루프백 HTTP 서버에서 같은 PID와 TCP LISTEN을 확인하며 두 경로를 가→나→가 순으로 요청해 200→404→200을 받았다. 종료 후 수신 소켓 정리도 확인했다. 실제 결과와 수업용 조건은 서로 대체하지 않는다.

## 교육 범위

01부터 09까지는 저장소에서 바로 여는 교재다. 각 단원의 실측 범위와 NOT RUN 항목은 [검증 기록](VERIFICATION.md)에서 확인한다.

운영판 메뉴 연결은 별도 승인을 받은 뒤 검토한다. 학습과 감사에서 읽기 전용 교재를 열고, 대상과 조회 시점을 직접 대조하는 교육 흐름을 유지하는 것이 제안이다. 현재 운영판의 링크, API, 권한 경계와 설치 경로에는 변화가 없다.
