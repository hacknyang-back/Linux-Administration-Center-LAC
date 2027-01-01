# Dev log

**작업 단위별 결정과 이유**를 적은 기록이다. 전체 흐름은 [개발 역사](docs/DEVELOPMENT_JOURNEY.md). 순서: 위쪽 v1.1 절들은 최신이 먼저, `2026-12-04` 부터는 시간순이며 맨 끝은 원격 노드 실측(12-13)이다.

## 2027-01-01~02 · v1.4.0 수업과 운영 화면 연결

1. 정식판의 서비스·프로세스·포트·로그는 각각 현재 값을 보여 주었다. 교육 단계는 아홉 단원에 표본과 수동 관찰, 인쇄와 독립 문제를 제공했다. 별도 셸의 변화와 같은 시각대의 서버 관찰을 연결할 비교 기준이 없었다. 웹 조회 계층에서 대상의 부팅과 유닛 실행을 앞뒤로 다시 읽고, 보이는 동안만 표를 갱신한다. 각 명령의 시각과 종료 코드를 분리한다. 수집 중 실행 교체는 다음 읽기까지 보류한다.
2. 읽기 성공 후 파일 이름이 교체되면 예전 내용이 남았다. 기존 권한 정책과 버전 계산을 재사용하고 비동기 응답이 열린 파일과 맞는지 다시 검사한다. 외부 변경과 편집 초안이 동시에 있으면 비교를 제시한다. 재조회 실패 전에 편집 표시를 해제하던 경로도 고쳤다. 저장 작업은 기존 레지스트리로만 보낸다.
3. 첫 화면에서 긴 목록의 행을 전부 만들고 있었다. 서비스와 프로세스의 검색 대상은 유지하고 첫 묶음을 60행으로 줄였다. 같은 VM에서 순서를 바꿔 세 판을 교차 측정한다. [측정 방법과 결과](docs/education/PERFORMANCE.md)에 실패와 재시험을 함께 기록한다.
4. 표본 화면 검토 중 일부 단원에 조건부 텍스트가 그대로 보였다. 공통 렌더러로 빈 항목을 제외하고 브라우저 회귀에 넣었다. 자동 관찰 실패, 노드 교체, 해설 뒤 재풀이와 제한된 저장 공간도 확인한다. [수업 재현 절차](docs/education/CLASSROOM.md)와 [검증서](docs/education/VERIFICATION.md)를 참조한다.

메뉴 전체 순서 시험의 기대 목록에 새 수업을 넣었다. 모의 유닛 시험은 임시 파일 경로로 분리했다. 실제 systemd 대조에서는 검사 중 디렉터리 지문이 달라지면 같은 상태의 비교가 성립하지 않는다. 이 경우에만 세 구간 이내로 다시 측정하고 안정된 상태에서 출력 일치와 조회 횟수를 그대로 요구한다. [초기 실패와 재시험 기록](docs/education/VERIFICATION.md)에 상세 결과를 적었다.

## 2026-12-26 — v1.3.1 새 마스코트

- 홈페이지의 프롬프트가 새 만화 고양이로 바뀌었는데 제품 안에는 옛 얼굴이 남아 있었다. 쓰는 사람에게는 다른 제품처럼 보이므로 같은 고양이로 맞추었다.
- 결정: 고양이는 다시 그리지 않는다. 홈페이지 카드의 그림 `docs/brand/prompt-card.webp` 하나로 `scripts/brand_crop.py` 가 모든 크기를 만들고, 테두리의 굵기와 색도 홈페이지의 값을 쓴다.
- 한 번 되돌린 일: 처음에는 걷는 그림에서 얼굴만 오려 민트색 바탕에 놓았다. 화면을 본 프로젝트 소유자가 머리가 아래로 가라앉아 보이고 홈페이지의 냥이와 다르다고 했다. "같은 고양이"라면 얼굴만이 아니라 구도까지 같아야 했다. 새 그림은 스스로 둥글어서, 디자인마다 네모로 자르거나 선을 두르던 CSS 도 걷어 냈다. 옛 스크립트가 읽던 원본은 저장소에 없어서 다른 사람이 다시 만들 수 없었다.
- 결정: 브라우저 탭은 16~32 px 로 아주 작아서, 같은 그림을 얼굴 쪽으로 가까이 잡아 쓴다. 머리 전체가 가운데 있고 잘리지 않는다.
- README 의 화면 그림도 다시 찍었다. 옛 그림(v1.1.0, v1.2.0)에는 옛 얼굴이 있고 아레나와 한 화면이 없었다.

## 2026-12-25 — v1.3.0 발행 전 확인: 22.04 와 실제 브라우저

- 자동 시험이 모두 통과한 코드에서 네 가지가 더 나왔다. 셋은 다시 읽어서(자동 로그아웃, 방화벽 롤백, SetUID 찾기), 하나는 브라우저에서 써 보아서(업데이트한 날의 열린 탭). 약점별 설명: [docs/SECURITY_LESSONS.md](docs/SECURITY_LESSONS.md) 47~51.
- 결정: "사용"은 요청이 아니라 사람의 입력이다. 화면이 마지막 입력 뒤 몇 초가 지났는지 함께 보낸다(`X-LAC-Idle`). 서버가 요청 주소로 구분하는 방법은 새 화면이 생길 때마다 목록을 고쳐야 해서 쓰지 않았다. 머리글 없이 토큰만 보내는 스크립트는 전처럼 사용으로 친다.
- 결정: 방화벽을 바꾸기 전에 헬퍼의 읽기 전용 작업 `firewall.look` 으로 지금 상태를 읽는다. 읽지 못하면 바꾸지 않는다. 되돌릴 곳을 모르는 변경은 되돌릴 수 없는 변경이기 때문이다.
- 결정: 지운 nft 규칙의 자리는 번호가 아니라 **앞에 있던 규칙들**로 기억한다. 번호는 다른 규칙이 지워지면 다른 자리가 된다.
- 결정: UFW 규칙은 자리를 계산하지 않고 `user.rules`, `user6.rules` 를 통째로 저장했다가 되돌린다. 같은 방법으로 세 번 고쳤는데 검토할 때마다 새 예외가 나왔다. `ufw insert` 의 번호는 목록의 번호와 다를 수 있다. 그사이 다른 곳에서 바뀌었으면 덮어쓰지 않는다. 남의 변경을 지우는 것보다 알리는 편이 낫다.
- 결정: 롤백 시간은 변경이 **끝난 다음**부터 센다. 서버에는 타이머를 둘 건다: 끊긴 변경을 위한 예비(시간 + 600초)와, 변경이 끝나며 스스로 거는 것. LAC 를 설치한 컴퓨터에서는 `python -m lac way-back` 이 LAC 를 지켜본다. 서버로 보내는 스크립트에는 이름 있는 셸 변수를 쓰지 않는다(Ansible 이 값을 바꿔 넣고, 막는 방법은 ansible-core 2.16 부터 있다).
- 결정: 화면 파일의 주소를 `/ui/` 로 옮겼다. 블링크 브라우저의 메모리 캐시는 `Clear-Site-Data` 로도 `no-cache` 로도 비워지지 않는다. 주소가 다르면 섞일 수 없다.
- 시험 6개가 컨테이너에서 실패한 이유를 조건 하나씩만 바꿔 확인했다. 넷은 짐작이 맞았고 둘은 틀렸다. ZIP 은 24.04 의 `zip` 이 아니라 `en_US.UTF-8` 로캘이 없어서였고, 원격 흐름 시험은 재시작이 아니라 서비스 목록에서 멈췄다. **환경 탓이라는 결론도 재현해야 안다.**
- 방화벽 시험은 일회용 가상 머신과 격리한 네트워크 공간에서만 했다. 개발 컴퓨터의 방화벽은 건드리지 않았다.

## 2026-12-25 — v1.3.0 일곱 분야 보안 점검과 공통 디자인

- 분야마다 따로 읽고, 실제 코드를 돌려 재현된 것만 고쳤다. 수정마다 v1.2.4 에서 실패하는 시험을 먼저 두었다. 약점별 설명: [docs/SECURITY_LESSONS.md](docs/SECURITY_LESSONS.md).
- 결정: 최초 설정은 "먼저 온 사람"이 아니라 "LAC 의 파일을 읽을 수 있는 사람"에게 연다. 코드는 0600 파일에만 있고 저널에는 남기지 않는다.
- 결정: 조회에도 토큰을 요구한다. 쿠키는 포트를 가리지 않지만 localStorage 는 가린다. 토큰은 로그인 응답에서 한 번만 준다.
- 결정: 보호 경로 검사는 입력한 이름이 아니라 닿는 곳을 본다. 상위 폴더, 링크를 푼 경로, 서비스의 다른 이름, apt 가 계산한 결과가 모두 해당한다.
- 결정: 확인은 경고마다 번호(`Guard.id`)로 받는다. 보여 주지 않은 경고에는 동의할 수 없다.
- 결정: root 가 설정 파일을 고칠 때는 `managed.Original` 이 한 번 연 파일에서 내용, 소유자, 권한을 모두 얻는다. SetUID 는 옮기지 않는다.
- 결정: 디자인은 HSF 1.3.0 배포본을 고치지 않고 넣고, HSF 에 없는 Orbit 은 LAC 가 계속 그린다. 저장된 값의 뜻은 바꾸지 않는다.
- 결정: 첫 화면에 필요 없는 `palette.js` 와 `files.js` 는 나중에 받는다. HSF 로 늘어난 양의 일부를 되찾는다.
- 고친 코드를 검토자 셋에게 나누어 맡기고, 그 수정을 네 번째 검토자가 다시 봤다. 20건이 나왔다. 고친 것 가운데 가장 큰 것은 업데이트 전에 열어 둔 탭이 로그인하지 못하는 것과, LAC 데이터로 가는 링크를 압축 해제가 바꿀 수 있던 것이다.
- `lac/core` 변경 → 헬퍼 재설치 필요. 실제 22.04 와 브라우저 확인은 위의 절.

## 2026-12-23 — v1.2.4 보안 업데이트

- AI 보안 점검(Claude Duet)이 LAC 의 약점 2건을 알려 왔다: 원격 GPG 가 결과를 root 로 쓴다, 관리 대상 서버의 출력에 한도가 없다. 둘 다 v1.2.3 에서 재현한 뒤 고쳤다. 약점별 설명은 [개발 역사 §10.4](docs/DEVELOPMENT_JOURNEY.md#104-보안-점검에서-나온-약점-수정--v124-12-23).
- 결정: 출력 한도는 프로그램을 실행하는 한 곳(`LocalExecutor.run`)에 둔다. SSH·Ansible·헬퍼가 모두 이곳을 지나므로 새 기능도 저절로 한도를 갖는다.
- 결정: 한도를 넘은 **조회는 실패**로 처리하고(종료 코드 125, `too_much_output`), **변경은 끝까지 실행**한다. 잘린 답을 온전한 답으로 쓰면 "없음"을 잘못 보여 주고, 출력이 많다고 `apt` 나 `mkfs` 를 중간에 죽이면 시스템이 망가진다. 잘린 출력으로는 검증도 통과하지 않는다.
- 결정: Ansible 은 응답을 자기 메모리에 모으고, LAC 가 기다리기를 멈춘 뒤에도 작업 프로세스가 남는다. 그래서 출력 한도와 별도로 메모리 한도를 건다. 보통 실행은 약 50 MB 를 쓴다.
- 결정: 원격 GPG 는 root 가 필요 없는 작업이라 `--become` 을 없앴다. 다른 계정이 바꿀 수 있는 폴더(상위 폴더 포함)에서는 비공개 폴더를 `/var/tmp` 에 만든다.
- 결정: 다른 계정이 끼어들 수 없는 로컬 폴더에서는 전처럼 `gpg -o 결과` 한 줄로 실행한다. 화면이 가르치는 명령을 복잡하게 만들지 않는다.
- 결정: 서버의 응답을 읽는 코드에는 "끝을 찾을 때까지" 되풀이하는 정규식을 쓰지 않는다. 여는 표시와 닫는 표시를 한 번씩만 훑는다(`confblocks.spans`, `values`). 시험은 40만 글자 안팎의 이상한 자료로 처리 시간을 잰다(`tests/security/test_hostile_answers.py`).
- 결정: 항목마다 명령을 하나씩 실행하는 목록은 원격에서 2,000개까지만 본다(`executor.few`).
- 두 번째 검토에서 "응답 하나의 한도로는 부족하다"가 나왔다. 파일 수천 개를 하나씩 가득 채우면 화면 하나가 수 GB 를 쓴다. 결정: 화면(GET 요청) 하나가 서버에서 받는 전체에 한도를 둔다(`remote.Budget`: 64 MiB, 210만 줄, 명령 5,000개, 5분). 작업(POST)에는 쓰지 않는다. 바꾸기 시작한 일은 끝내고 확인해야 한다.
- 세 번째 검토에서 네 가지가 나왔다. (1) 셸의 `set -C` 는 있는 파일은 거부하지만 **파이프는 연다**. 아래 백업 방법을 바꿨다. (2) 화면 하나의 줄 수 한도 30만은 존 8개에 레코드가 4만 개씩 있는 실제 DNS 서버를 막았다. 210만으로 올리고, 메모리를 가장 많이 쓰는 DNS 레코드만 따로 50만 개로 묶었다. (3) Apache 화면이 모든 설정 파일의 줄을 한꺼번에 들고 있었다. 파일 하나씩 처리한다. (4) 백업이 2,500개를 넘는 폴더가 열리지 않았다.
- 결정: 백업은 여러 계정이 쓰는 폴더에서만 `python3 -I -c '… os.open(…, O_CREAT|O_EXCL, 0o600) … tar'` 로 만든다. `O_EXCL` 은 그 이름으로 무엇이 있든(파일, 링크, 파이프) 실패한다. GPG 처럼 `/var/tmp` 에서 만들어 옮기면 큰 백업이 두 배의 공간을 쓰고, 작은 루트 디스크에서는 되던 백업이 실패한다. 혼자 쓰는 폴더에서는 전처럼 `tar -czf` 한 줄이다.
- 네 번째 검토(세 번째 지적을 고친 부분만): 백업 폴더가 혼자 쓰는 폴더여도 **그 위 폴더**를 다른 계정이 바꿀 수 있으면 폴더째 바꿔치기할 수 있었다. 위 폴더까지 확인한다(`changed_by_others`).
- 남는 것: 원격에서 이름에 `$HOME` 처럼 실제 변수가 든 파일의 권한 변경, 삭제, 새 폴더는 Ansible 의 `file` 모듈이 이름을 바꿔 읽어 실패한다. v1.2.3 도 같다. 이 모듈에는 끄는 설정이 없다.
- `lac/core` 변경 → 헬퍼 재설치 필요.

## 2026-12-23 — v1.2.3 업데이트 안내 수정

- v1.2.2 를 발행한 뒤 `install.sh` 가 v1.1.0 이하 사용자에게 아직 `update 1.2.0` 을 안내하는 것을 찾았다. 따라 하면 고친 결함이 있는 버전이 설치된다.
- 결정: 안내 문서에서는 버전 번호를 **뺀다**. 번호 없는 `update` 는 v1.0.1 이후 모든 버전에서 최신 릴리스를 받는다. `install.sh` 는 자기 `VERSION` 을 읽는다. 새 버전의 설치 스크립트가 실행되므로 틀릴 수 없다.
- 설치 명령(`V=X.Y.Z`)에는 번호가 필요하므로 남기고, `VERSION` 과 다르면 시험이 실패하게 했다. 이미 한 검증을 적은 기록의 번호는 고치지 않았다.

## 2026-12-23 — v1.2.2 보안 업데이트

- v1.2.1 코드를 처음부터 다시 읽으며 후보마다 "정말 가능한가"를 시험으로 확인하고, 재현된 17건만 고쳤다. 수정마다 v1.2.1 에서 실패하는 회귀 시험을 먼저 만들었다.
- 결정: 호스트 키는 화면에서 비교한 **한 종류만** 저장한다. 여러 지문을 모두 비교하게 하는 방법은 실수하기 쉬워 쓰지 않았다.
- 결정: UFW 규칙이 이미 있으면 바꾸지 않고 **거부**한다. ufw 는 같은 대상의 규칙을 바꿔치기하므로, 롤백이 원래 규칙을 되살리려면 순서와 주석까지 기억해야 한다.
- 결정: 세션은 프로세스와 함께 끝난다. LAC 가 꺼진 동안 같은 포트를 연 다른 프로그램에 쿠키가 갈 수 있기 때문이다. 대신 재시작 뒤 다시 로그인해야 한다.
- 결정: MariaDB 회수는 새 방식과 예전 방식의 이름을 모두 처리한다. 업데이트 전에 준 권한도 화면에서 회수할 수 있어야 한다.
- `lac/core` 변경 → 헬퍼 재설치 필요. 실제 22.04 VM·브라우저 확인은 하지 않았다([docs/TO_VERIFY.md](docs/TO_VERIFY.md)).

## 2026-12-13 — 개발 역사 복원과 문서 정비

- 조사: 로컬 Git 전체 객체·reflog·태그, GitHub 저장소·Release·push 기록, 개발 노드의 과거 작업 폴더·세션 기록. 원본에 정의된 Phase 는 4·5·6 뿐.
- 추가: [docs/DEVELOPMENT_JOURNEY.md](docs/DEVELOPMENT_JOURNEY.md), README 의 개발 여정 절, 각 기록 문서의 목적 머리말. 기존 기록은 지우거나 고쳐 쓰지 않았고, 출시 전 상태를 적은 절에는 주석만 붙였다.
- 코드 변경 없음. v1.1.0 태그·Release 첨부 파일 변경 없음.

## 2026-12-13 — v1.1.0 마무리와 출시

- 기능 보완: 관계 그림(SSH 로그인·세션, 시간 동기화, 리버스 프록시; 선 = 근거), 설정 구문 강조(`syntax.js`). `lac/core` 는 바꾸지 않아 헬퍼 재설치 불필요(헬퍼는 그 전 `lac/core` 변경 때문에 1.0.x 에서는 재설치 필요).
- 회귀에서 발견: 토폴로지의 두 구역이 같은 CSS 클래스(`.lv-links`) → 관계 구역에 `lv-rel` 추가. `verify_privileged.py` 가 작업 파일을 LAC 보호 폴더 안에 두던 배치 오류 수정.
- 공개 저장소 끝에서 내부 자료 제거: 디자인 시안 원본·도구 사용 기록·UX 검토·이전 스크린샷·세션 메모. 노드 주소·계정 이름을 문서에서 제거. Git 이력은 다시 쓰지 않음.
- 새 관계 그림을 독립 리뷰에 맡겨 8건 수정: 다른 프로그램의 연결을 프록시의 실선으로 그림, 읽지 못함이 "없음"으로 보임, 그리지 못한 프록시 설정(include·stream·RewriteRule)이 알려지지 않음, IPv4/IPv6 와일드카드 혼동, `authenticationmethods`·GSSAPI 누락, `journalctl -n` 이 `--grep` 앞에서 잘라 로그인 기록이 "없음"이 됨.
- 런타임 추적 분석기가 두 줄로 나뉜 `execve` 를 세지 않던 결함 수정(셸 실행 0 으로 셀 수 있었음).
- 평가 증거는 이번에 실행한 영역만 PASS. 관계 그림의 원격 노드 실측(`verify_relations.py`), 깨끗한 OS 설치, DAST·악성코드·네트워크 캡처, root 헬퍼 추적은 하지 않음.

## 2026-12-13 · 요구사항 대조·보완 (브랜치 `feature/lac-service-consoles`)

- 방법: v1.1 지시(저장소 밖 원문)·전문 콘솔 요구사항을 편집기·탐색기 / 토폴로지·브랜드 / 콘솔 세 갈래로 읽기 전용 대조 → 빠진 항목을 하나씩
  "실패하는 시험 먼저 → 구현 → 통과" 로 처리. 결과 표: `docs/REQUIREMENTS_TRACEABILITY.md`.
- 결정: 서비스 구조 그림(S§17)은 **새 조회 없이** 콘솔이 읽은 데이터로만 그림. 실제 응답처럼 보내야 아는 단계는 "아직 요청하지 않음".
- 결정: 토폴로지의 서버 안 관계는 설정에서 유도하지 않고 `ss` 로 **관찰한** 연결만. root 없이 읽으므로 접속한 프로그램 이름은 표시하지 않음.
- 결정: 원격 백업 정리는 개수가 아니라 기간(30일) — Ansible 의 셸 없는 단일 명령으로는 목록 정렬이 안 됨.
- 결정: 학생 홈 root 읽기, 저장 전 서비스 문법 검사(임시 사본), Tomcat 앱별 중지는 하지 않음(보안 조항·새 root 경로·자격증명).
- 발견: `node --check 파일.js` 는 CommonJS 로 읽어 ES 모듈의 괄호 오류를 놓쳤다(브라우저에서만 실패) → `tests/test_js_syntax.py`.
- 발견: Samba 권한 계산에서 `user::` 항목(이름 없음)이 그룹 주체(이름 없음)와 맞아 그룹이 소유자 권한을 받았다 — 라우트 시험이 잡음.
- 발견: 임시 sshd 의 빈 pid 파일로 브라우저 시험이 1회 시작 실패 → 숫자·포트 접속까지 대기(O-4 원인 후보).
- `lac/core` 변경 → 헬퍼 다시 이전 버전. 사용자 재설치 필요.

## 2026-12-12 · v1.1 개발 (브랜치 `feature/lac-v1.1-experience`)

- 시작 상태: 설치본 v1.0.1(포트 8000, 사용자 유닛, 헬퍼 `fa40396c` 일치) = GitHub 태그 v1.0.1 과 동일 → 건드리지 않음. 별도 클론 + 브랜치 + 개발 인스턴스(포트 8041, 별도 데이터/DB/관리자). Apache·Nginx·MariaDB 미설치, `sudo -n` 불가, `gh` 미로그인.
- 편집기: 저장을 새 API 가 아닌 레지스트리 액션(`file.save_text`)으로 → 미리보기·가드·헬퍼 재검사·검증·감사를 그대로 재사용. 내용은 `content` 매개변수 종류로 감사에서 가림. 쓰기 절차는 `lac/core/textfile.py`(stdlib, 헬퍼와 공유). 원격 읽기는 같은 읽기 코드를 `python3 -I -c` 로 실행.
- 결정: 저장 전 검사(편집기 텍스트)와 활성 구성 검사(`infra.check`)를 분리하고 화면에 범위를 표시. 저장 후 reload 는 사용자가 누르는 별도 액션.
- 결정: 원격 xattr/ACL 파일은 읽기 전용(Ansible copy 가 보존 못 함). 원격 사전검사–copy 사이 TOCTOU 는 잔여 위험으로 문서화.
- 탐색기/작업 영역: 공용 `workspace()` 로 세 화면에 동시 적용. 열 우선순위는 컨테이너 쿼리.
- 토폴로지: 인프라 카탈로그 체인을 재사용한 `discovery` 쿼리. 포트 스캐너 없음. LISTEN 은 연결 성공이 아님 → 실시간 보기에는 초록 연결선 없음.
- 브랜드: 공식 참조 카드(740×472)에서 마스코트 176×142 px 를 잘라 냄. 이전 초록 고양이는 공식과 달라 삭제.
- 보안 검토에서 긴 경로 OSError(500) 발견·수정. ansible-core CVE-2026-11332 는 ansible-galaxy 전용이라 도달 불가로 기록.
- BLOCKED(1차): 헬퍼 재설치(운영 설치본 영향), apache2/nginx/mariadb 설치(sudo), Juice OAuth.
- 사용자 결정: 이 VM 을 v1.1 전용 개발 노드로. v1.0.1 사용자 서비스 정상 중지(파일·데이터 보존), 사용자가 v1.1 헬퍼 설치(`b58f3477`).
  `!` 셸은 터미널이 없어 sudo 암호를 못 받음 → 사용자가 별도 터미널에서 실행.
- 실제 시나리오: 패키지는 LAC 자신의 `package.install` 로 설치(제품 경로 검증 겸). 80 포트는 순차(웹 서버 하나씩).
  Apache·Nginx·MariaDB·sshd 설정 저장은 모두 헬퍼 경유로 하고 원본으로 복원(`dpkg -V`, sha256 확인).
- 발견·수정 3건: 설정에서 바꾼 포트(3307)가 "다른 LISTEN" 으로 보임 / 아무도 안 듣는 443 에 공유 경고 / 헬퍼 저장 미리보기의 백업 경로.
- 결정: 시나리오 도중 `lac/core` 를 고치면 헬퍼가 즉시 불일치(설계대로 `permission_required` 확인) → 수정은 패치로 보관하고
  설치된 헬퍼와 같은 코어로 시나리오를 끝낸 뒤 한 번에 반영, 재설치 요청은 한 번만.
- 금지 경로 확인은 실제 쓰기 요청 대신 미리보기(가드)로만 — 보호 파일에 쓰기를 시도하는 시험은 하지 않음.
- 최종 VM 상태: apache2 실행·자동 시작, nginx 설치·중지·자동 시작 끔(부팅 시 80 경합 방지), mariadb 127.0.0.1 실행.

## 2026-12-04
- Saved the spec to `docs/REQUIREMENTS.md`; checked the environment: Ubuntu 22.04.5, Python 3.10, `sudo -n`
  unavailable, no git/pip/venv/p7zip/cryptsetup. Git unpacked user-locally; venv via `--without-pip` + get-pip.
- Core: executor (argv only), registry, runner (validate → guards → precheck → plan → local/helper →
  verify → audit), audit log, root helper protocol, policy guards. Users/groups/files/archive actions.
- All 18 areas' actions (74 actions, 62 helper-allowed) + `scripts/setup-privileged.sh` (helper, helper-only
  sudo rule, test unit, optional dev rule).
- Web: FastAPI app, auth (scrypt, sessions, CSRF, throttling, Host allow-list, CSP), rollback manager,
  terminal PTY↔WebSocket with password ticket, command guide.
- Frontend SPA (vanilla ES modules, i18n ko/en, light/dark), 20 pages; Playwright screenshot loop.
  Fixed: syntax error in permissions page, empty disks (`df -T` + `--output`), clipped chart axis labels,
  snap loops cluttering the storage tree, narrow-screen header/perm wrapping.
- Textual TUI reusing the runner; headless pilot test.
- Tests (49) and browser e2e (chmod, ZIP-AES). Real unprivileged verification found and fixed two bugs:
  backup checksum check ran in the wrong directory; cron update/toggle/delete had no verification
  (now: `crontab -l` must equal the content written).
- Waiting for the user to run the privileged setup to verify root actions.

## 2026-12-04 (UI design pass)
- Plugins added (ponytail, ui-ux-pro-max, rtk); CLAUDE.md now states that REQUIREMENTS/CLAUDE.md win over plugin
  guidance, that the §7 architecture and i18n/theme structure are not "unnecessary abstraction", and that docs and
  on-screen GUI-CLI explanations are not shortened.
- Design system chosen with ui-ux-pro-max and written to `docs/DESIGN.md`: Swiss-minimal dense operations
  console, slate-navy neutrals, one trust-blue accent, violet for "permission required", local font stacks
  (CSP `self`), 4 px grid, radius/shadow/motion tokens, chart palette, component rules, accessibility checklist.
- `app.css` rewritten on those tokens with every existing class kept (pages unchanged structurally). New:
  focus rings, reduced-motion, desktop nav rail (`lac.nav`), mobile drawer + backdrop + Esc, terminal/code tokens.
  Hard-coded colours in JS (stderr, firewall highlight, xterm theme) now read CSS variables; three remaining
  literal strings ("live", "connected", "Server unreachable") became i18n keys.
- Screenshot review fixes: command guide as masonry (no equal-height gaps), explorer permission/date cells no longer
  wrap, empty dataTable toolbars hidden, read-only media get a neutral usage bar instead of red 100 %, audit
  "duration" column was labelled "time", narrow search fields full width, processes numeric cells nowrap.
- The root helper had been installed by the user, so `verify_privileged.py` ran for the first time. It found a
  real bug (`firewall.rule_delete_spec` KeyError) and several script bugs; see VERIFICATION.md.

## 2026-12-07 · 학생용 설치와 배포 검수

- Ubuntu 가상환경 패키지를 사용하도록 설치 절차를 정리하고 기본 런타임 의존성 버전을 이번에 설치·검증한 버전으로 고정했다.
- 포그라운드에서 실제 접속 주소를 안내하고 주소·포트 검증, 포트 충돌 및 Ctrl+C 종료 처리를 추가했다.
- 최초 계정 생성을 원자적으로 처리하고 복구 시 이전 관리자 및 세션을 폐기한다. 터미널의 일회용 티켓은 WebSocket 첫 메시지로 전달한다.
- 코드 변경을 사용자 권한으로 헬퍼에 재설치할 수 있게 하던 개발 전용 sudo 규칙 생성 옵션을 제거했다. 이 스크립트는 기존 머신의 수동 설치 규칙을 삭제하지 않는다. 과거 개발 옵션 사용자는 VERIFICATION.md의 제거 안내를 참고한다.
- 작업 인수가 바뀌면 새 미리보기가 도착할 때까지 실행 버튼을 잠근다. 검증용 파일은 실행마다 고유한 임시 폴더에서 만든다.
- 실제 대시보드, 명령어 가이드 및 Suite 마스코트를 README에 수록했다. 실제 브라우저·Linux 재검수와 이전 특권 작업의 기록은 VERIFICATION.md에 있다.

## 2026-12-09 · Phase 4 P1 — 원격 서버 Inventory, SSH, Ansible

- 확장 요구사항을 `docs/REQUIREMENTS_PHASE4_6.md` 로 정리하고 CLAUDE.md 에 우선순위(시스템 보호 > Phase 4~6 > 최초 요구사항 > 아키텍처 > 플러그인)를 반영했다. 최초 `docs/REQUIREMENTS.md` 는 그대로 둔다.
- 분석 결과: query/validator/verify 코드는 `ex.run`, `read_text`, `stat`, `uname`, `loadavg`, `list_dir` 만 사용한다. 그래서 별도 AnsibleExecutor 계층 대신 **같은 인터페이스의 `SSHExecutor`** 를 추가하고, 변경만 Ansible 모듈로 실행하도록 Runner 에 원격 분기를 넣었다. 기존 LocalExecutor·헬퍼 경로는 바뀌지 않았다.
- `Action.remote` 필드 추가: 서비스 6종, 패키지 3종, `file.mkdir`, `file.chmod` 에 Ansible 계획을 붙였다. 원격 교육용 CLI 는 각 Action 의 로컬 `plan` 에서 자동으로 만든다(로컬 미리보기는 변화 없음).
- 웹: `X-LAC-Target` 헤더 + 미들웨어 허용 목록(REMOTE_OK). 그 밖의 API 는 원격 대상일 때 409 를 돌려 관리 서버 자신의 데이터가 원격 데이터로 보이는 일을 막는다. `RemoteError` → 502.
- GUI: 서버 화면(카드형 상태, 마지막 정상 데이터, 관리 서버 설정, 호스트 키 비교·신뢰, 연결 테스트, 일괄 서비스 작업), 사이드바 호스트 카드를 대상 전환기로 재사용, 미지원 화면 안내, 대시보드/터미널/작업 대화상자의 원격 표시. UI/UX Pro Max 는 새 디자인 시스템을 만들지 않고 기존 DESIGN.md 를 유지한 채 상태 표시(색+아이콘+텍스트), 비동기 버튼 로딩 규칙 확인에만 사용했다.
- ansible-core 2.17.14 를 `.venv-ansible` 에 설치(2.18+ 는 Python 3.11 이상 필요, 이 VM 은 3.10.12). `./install.sh --with-ansible` 추가.
- 검증 중 발견·수정한 문제: ① ControlPath 가 108바이트 제한을 넘음 → 런타임 디렉터리로 이동, ② `ansible -m ping -a '{}'` 가 "extra params" 오류 → 인수가 없으면 `-a` 생략, ③ 원격 실패 메시지가 일반 stderr 로 덮어써짐 → 원격 메시지 유지, ④ 원격 결과의 CLI 설명이 "내부 API" 로 표시됨 → 원격 전용 문구.

## 2026-12-09 · Phase 4 P2-1 원격 사용자·그룹·파일 권한·프로세스/포트

- 기존 query 코드가 이미 executor 만 사용하므로 라우트(`/api/users|groups|files|files/detail|processes|ports`)를 `ex_for()`/`runner_for()` 로 바꾸고 `REMOTE_OK`/`REMOTE_PAGES` 에 추가했다. 원격에서 파일 접근 판정 계정은 SSH 계정이다.
- Runner: 원격 계획이 없는 **읽기 전용** Action 은 같은 argv 를 SSH 로 실행하고 root 가 필요하면 `sudo -n --` 를 붙인다. 변경 Action 은 기존대로 `Action.remote`(Ansible)만.
- 원격 계획 추가: group.create/delete/add_member/remove_member, file.chown/chgrp(비재귀), process.kill. 멱등 모듈이 없는 gpasswd·kill 은 `remote.command_step` (`ansible.builtin.command` argv, 셸 없음).
- 실제 DB-01 에서 조회만 수행하다 한국어 로캘 때문에 `stat %F` 파싱이 깨지는 버그 발견 → SSHExecutor 가 `LC_ALL=C.UTF-8` 로 실행. 원격 `find` 에 `%Y` 를 추가해 링크된 디렉터리도 표시.
- `ansible.builtin.command` 의 `rc=N >>` 출력 파서를 추가하면서 `=> {json}` 오프셋 회귀를 새 테스트로 잡았다.

## 2026-12-09 · Phase 4 P2-2 DB-01 실제 원격 변경 검증

- 원격 계획 추가: user.create(비밀번호 제외)/modify/lock/unlock/delete (`ansible.builtin.user`), group.modify (`groupmod` argv via `ansible.builtin.command` — group 모듈은 이름 변경 불가), user.set_primary_group.
- Runner: 원격 검증 중 `privileged=True` 확인은 대상 서버에서 `sudo -n --` 로 실행 (로컬 헬퍼는 원격에 절대 사용 안 함).
- `scripts/verify_remote.py`: API 경유 실제 변경·재조회 검증·감사 대조·정리. DB-01 41/41.
- 실측으로 발견한 버그: 대상 서버 로캘의 sudo 메시지 → 권한 부족 오분류, MODULE FAILURE 원인 누락, 감사 화면 "helper" 오표시. 모두 수정.
- 지시 반영: 최종 로드맵(Phase 4→5→6→Security Assurance & Trust)과 테스트 VM 원칙을 REQUIREMENTS_PHASE4_6 §12, CLAUDE.md 에 기록.

## 2026-12-09 · Phase 4 P2-3 원격 스케줄러·스토리지·방화벽·네트워크, 대상 서버 내부 롤백, 토폴로지
- 원격 crontab (`command_step` + stdin), 원격 스토리지(`same_argv`: 로컬 계획의 argv 를 `ansible.builtin.command` 로).
- 대상 서버 내부 롤백: Runner `_arm_step` 이 변경 전에 `systemd-run --on-active` 타이머를 서버에 예약, RollbackManager 는
  원격 항목을 기록만 하고(로컬 타이머 없음), 유지/되돌리기는 그 서버에서 `systemctl stop/start`. 실패 결과여도 예약 유지.
- 원격 방화벽(UFW/nft)·네트워크(nmcli) 계획은 이 롤백이 있을 때만. 관리 포트 가드에 원격 서버의 SSH 포트 추가.
- 토폴로지 화면: 역할로 그린 구성 연결과 실제 TCP 연결 결과를 분리 (`lac/core/queries/topology.py`, `pages/topology.js`).
- 실측 버그: 빈 stdin 으로 `crontab -` 무한 대기(DB-01 에서 10분 정지로 발견), 롤백 마감 시각 오기록, 라우트 데코레이터
  위치 오류, 스토리지 데이터 출처 고정 문자열. 모두 수정. DB-01 82/82.

## 2026-12-09 · 제품 완성도 보강 ① RAID + LVM
- 공식 문서(mdadm(8), md(4), lvm(8)/lvcreate/lvextend/pvs, util-linux 등)를 읽고 `docs/REFERENCE_MAPPING.md` 에 기술별 사실·
  LAC 구현·누락·검증 기준을 정리. 읽지 못한 URL은 따로 표시.
- `lvm_raid.py` + 스토리지 RAID·LVM 탭 + `/api/storage/volumes`. 검증 하네스를 `scripts/remote_harness.py` 로 분리해
  `verify_remote.py`(기존)와 `verify_volumes.py`(신규)가 공유.
- 장치 사용 가능 판정을 `device_problem()` 하나로 모아 검증기와 화면 후보 목록이 같은 규칙을 씀.

## 2026-12-09 — topology app checks, remote data areas (WIP), suspend
- Topology: after a successful TCP connect each edge gets an application check run on the same source machine
  (curl status for WEB/WAS, the MariaDB/MySQL greeting for DB without credentials). DB-01 answered
  "Host '<manager>' is not allowed to connect" — now shown amber "port open, application failed", not green.
- Preview said "Ansible" for remote reads that actually run over SSH → `via` field (ssh / ansible) in the preview.
- Remote backup/integrity: local API steps (hashlib/tarfile on the manager) replaced on remote targets by fixed
  `python3 -c` programs run on the node with values as argv; restore check is now `tar --compare` through ctx.executor
  (local too); new-file check lists the node's files with `find`. Restore guard lists members with `tar -tf` on the
  machine that holds the archive.
- Runner bug found by the remote run: `result()` data was dropped when the commands succeeded but verification failed,
  so the baseline check never showed which file FAILED (local as well). Now returned when verified is False.
- Remote compression (WIP): zip/tar formats without password; archive read on the node by LIST_PY. Open bug: encrypted
  zip on a remote target → `_extract_guards` still calls the local `A.is_encrypted` → FileNotFoundError. Not fixed
  tonight on purpose (user asked to stop); next step recorded at the time.
- Cleanup: removed 43 `/tmp/lac-test-*` scratch dirs of the verify harness; manager and DB-01 have no LAC test leftovers.

## 2026-12-10 — resume
- Resume checks OK (route, :8000, DB-01). Restarted :8000 on the new code after a DB backup.
- Fixed the remote encrypted-zip crash: `_extract_guards` now applies the remote format/encryption rules (from the
  node's listing) before any local `archive_api` call. Unit test for `_remote_fmt` / `members()`; DB-01 37/37.
- Tailscale Serve showed "No serve config" after resume (the Serve setup does not survive here); left as is — optional.

## 2026-12-10 — UI/UX integrated quality polish (no new features)
Base tag `ui-polish-base` (09cd93b). Method: `scripts/ui_audit.py` (new, reusable) drives every page and tab of a throwaway
LAC instance (temporary data dir, DB-01 registered with its already-trusted host keys) at 1366/1920/1440-dark/390 for the
local and DB-01 targets, plus `--interact` (drawers and action forms opened, never submitted). It records JS errors, failed
API calls, elements cut off by their card/panel, wide horizontal scroll at desktop widths and text under 12px.
Baseline: 192 views, 53 flagged (most were 390px scroll areas; real ones below). Final: 237 views, 0 flagged.

Fixed (each re-checked in the browser):
- Which server: a target chip (name + local/remote, opens the switcher) in the top bar of every page; server cards say
  "Managing now" instead of a greyed-out "Manage".
- File explorer (Permissions, Encryption, Compression) needed 300+ px sideways scroll at 1366 next to its 400px panel:
  container query → places become icons and the modified column hides when the explorer is narrow; owner/group/mode stay.
- Storage → Mounts: virtual filesystems (sysfs, proc, cgroup…; `df` use% "-") were drawn as a FULL usage bar — now labelled
  "virtual", hidden behind a toggle; mount options wrap. Device tree: "system disk" badge, read-only media (ISO) bar neutral
  instead of red, long labels ellipsised, rows wrap on phones.
- Disabled buttons now say why (RAID needs ≥2 unused devices, PV/VG prerequisites); empty "unused devices" says what that means.
- Services: masked units offered "Start" (systemd refuses) → "Unmask"; the drawer shows the unit's listening ports
  (cgroup PIDs from `systemctl status` joined with `ss -tulpn`) — DB-01 mariadb <DB-01>:3306, ssh :22, equal to
  `sudo ss -ltnp` on DB-01.
- Tables built before their data arrived showed "No items" while loading → spinner until data (dataTable `pending`).
- Action forms flagged untouched required fields red on open → the preview says which field to fill.
- Network: "Outbound path" diagram per default route (device → address → gateway/metric → DNS) from `ip -j addr/route`,
  resolv.conf and `resolvectl dns`; states that reachability is not tested.
- Logs: one-line ISO timestamps (fmt.time, explorer too), wider file list with a placeholder viewer, logrotate full width.
- Readability: no text under 12px except sort arrows/kbd; code 12.5→13px; data-source chips show 4, rest on demand.
- Data bug: server cards/dashboard listed alias units twice (sshd→ssh, mysql→mariadb); deduped by `Id` (unit test).

- End of day: plugins actually used — Playwright (the project's Python package) for every browser check; ponytail lite throughout.
  UI UX Pro Max search was not run this round (existing docs/DESIGN.md tokens followed); Frontend Design, Superpowers and
  Code Review plugins are not installed. Remaining UI limits: wide tables scroll sideways at 390px; users→groups, ACL, sudo,
  DNS/DHCP/NFS visuals unchanged; sort arrows 10px, kbd 11px; no real projector/phone/screen-reader check. Helper left
  outdated (reinstall tomorrow). Next: Security Assurance & Trust master instructions (no scans started).

## 2026-12-11 — Security Assurance & Trust (directive v1.0)
- Saved the directive verbatim (`docs/SECURITY_ASSURANCE.md`); attack surface of 12 components analysed (internal report §4).
- Tools: .venv-sec (Bandit, Semgrep, pip-audit), Gitleaks (release checksum verified), ClamAV/TShark (apt) and ZAP (snap) installed by the user.
- Findings fixed: SEC-01 symlink bypass of protected paths (High) — guards now resolve the real path on the target for every
  action; SEC-02/03 option injection via NFS names and ufw comments; SEC-04 control characters; SEC-05 outdated root helper
  now refused (it had kept running old checks — the earlier claim that root actions were refused while outdated was wrong);
  SEC-06 CSP form-action (ZAP); SEC-07 dead `innerHTML` option.
- Retest: unit tests fail before / pass after, installed helper code evaluated unprivileged (deny), DB-01 remote guard,
  78/78 local privileged regression, rescans (ZAP passive, Bandit/Semgrep/Gitleaks/pip-audit/fuzzer on 55a515a).
- Security & Trust Center: read-only page + `GET /api/security` from `docs/security-evidence/assurance.json`; the reader lives
  in `lac/web/` so it does not change `core_version` (no helper reinstall for a page that reads a docs file).
- Pitfalls: a reused DOM node moves (badge shown once); `h()` drops a numeric 0 child — pass `String(n)`; the ens32 capture also
  sees other VMs' traffic on the shared VMware segment (<another-host> ↔ DB-01:3306 is not LAC) — filter by the manager address.

## 2026-12-11 — STEP 06: v1.0.0 Stable Baseline
- Fixed the DAST tooling leak (`TemporaryDirectory`, env restored) and re-ran passive ZAP; regenerated SHA256SUMS at 293b145.
- Release docs: CHANGELOG (SemVer, first version), INSTRUCTOR_GUIDE, CLASSROOM_FEEDBACK; README remote section and feature table
  brought up to date; stale 🟡 rows in PROJECT_STATUS (firewall rule add/delete, packages, real remote node) corrected with evidence.
- Chose not to add `__version__` to `lac/`: it would change the lac/ fingerprint (Trust Center would show "code changed") for a
  label only; the version lives in CHANGELOG and the `v1.0.0` tag (`git describe`).

## 2026-12-11 — STEP 07 (part 1): v1.0.1 packaging, local only
- Pre-publication check: origin is public and 95 commits behind local; Gitleaks (history) clean apart from the known xterm.js
  false positive; the unpushed history contains the internal security report and the tailnet host name. The user chose: keep
  the repository public, **do not push yet**, license **Apache-2.0**, and will provide a clean Ubuntu 22.04 VM.
- Install/ops/update design: release tarball + `VERSION`, side-by-side install folders, systemd **user** unit (no root, no new
  sudo rule), DB backup via SQLite backup API before every switch, automatic rollback on failed health/data check. All ops logic
  in `scripts/lacctl.py` (outside `lac/`, so the Trust Center fingerprint only changed for the one UI fix).
- Found while capturing README screenshots: the Trust Center showed the hashed release commit as "Assessed commit" since v1.0.0 —
  fixed and covered by a test.
- `#security` (without `/`) in the URL shows a module-load error page — the router expects `#/page`; links in the app are
  correct, so left as is (noted here only).

## 2026-12-13 — 원격 테스트 노드 통합 실측 (`feature/lac-service-consoles`)
- 처음으로 관리 서버와 다른 컴퓨터에서 `verify_*.py` 를 끝까지 실행했다. 실패의 절반은 스크립트의 가정(로컬 데이터 폴더, 미리 설치된
  MariaDB, 노드에 이미 있는 값)이었고 나머지는 LAC 결함이었다 — 목록은 [docs/REMOTE_NODE_VERIFICATION.md](docs/REMOTE_NODE_VERIFICATION.md) §3.
- 교훈: 액션의 "성공 + 사후 확인" 만으로는 **화면의 조회**가 맞는지 알 수 없다. 방화벽 화면은 원격에서 늘 틀렸는데 77/77 이 통과했다.
  새 화면을 만들면 상태가 있는 서버에서 화면의 값을 명령과 비교하는 항목을 함께 넣는다.
- 판단: 공유 SSH 연결의 경합(SIGPIPE)은 새 연결로 한 번만 재시도한다. 이 경로의 명령은 모두 읽기이므로 반복해도 안전하다.
- 판단: 시험 뒤 노드에 남은 빈 nftables 체인은 지우지 않았다. 살아 있는 방화벽을 손으로 고치는 것보다 재부팅에 맡기는 편이 낫다.

## 2026-12-16 — Ember / Orbit 를 색이 아니라 레이아웃으로 다시 만들었다 (`feature/port-18710-ui-presets`)
- 첫 시도(색·테두리·그림자만 바꾼 프리셋)는 같은 화면 구조에 색만 입힌 것이라 사용자의 기대와 달랐다. 디자인(Ember · Orbit · 클래식)과 밝기를
  직교하는 두 설정으로 나누고, 프레임(`shell.js`)과 대시보드 모양(`dashboard-views.js`)을 디자인마다 따로 만들었다. 컨트롤러(요청·타이머·판정)는 하나다.
- 판단: `lac/core` 는 건드리지 않는다(바꾸면 root 헬퍼가 구버전이 된다). 화면은 판정을 스스로 하지 않고 `judge()` 결과만 그린다.
- 측정에서 나온 것: 새 대시보드가 켜 둘 때 v1.1.0 보다 느렸다(60 초 작업 시간 1.8~2.4 s). 원인은 코드가 아니라 2 초마다 값이 바뀔 때 도는 CSS 전환이었다
  (`transition:none` 으로 4배 이상 차이). 값 갱신에는 애니메이션을 쓰지 않는다 → 약 0.45 s.
- 교훈: 감사 도구가 "세션 만료 = 401" 을 화면 결함처럼 기록했다. 시스템 시계가 점프한 것이 원인이어서 그 변형만 다시 돌렸다.
  검사 결과가 이상하면 화면보다 환경(시계, 로그인)을 먼저 본다.
- 기존에 있던 결함: 창 폭 441–860 px 에서 파일 목록이 50 px 칸에 갇히던 것(v1.1.0 에도 있음) — 모든 디자인에서 고쳤다.


## 2026-12-17 — 실행 효율 개선과 v1.2.0 릴리스

- 먼저 쟀다: 새 VM 크기(4 vCPU / 8 GB)에서 기준선을 다시 만들고 v1.1.0 과 번갈아 측정했다. 화면 이동이 느린 이유는 디자인이 아니라 백엔드 대기였다
  (헬퍼 프로세스 2번, `systemctl list-unit-files` 0.9 초, 순차 요청).
- 판단: `lac/core` 를 고치면 설치된 헬퍼가 전부 구버전이 되므로 최적화는 `lac/web` 과 화면에서만 했다. 기억해 두는 값마다 "언제 버리는가"를 먼저 정하고 테스트로 고정했다.
  바꾸는 작업 앞의 헬퍼 확인은 줄이지 않았다.
- 누수는 성능 수치가 아니라 "16개 화면을 여러 바퀴 돌며 DOM 노드 수를 세는" 검사에서 나왔다. v1.1.0 부터 있던 것이다.
- 글꼴(2 MB) 서브셋은 하지 않았다: OFL 의 Reserved Font Name 때문에 이름을 바꾼 수정본이 된다.
- 깨끗한 설치 검증: VM 을 새로 만들 수 없어 Ubuntu 공식 루트 파일시스템을 bubblewrap 에 풀어 문서의 명령을 그대로 실행했다. systemd 가 필요한 부분은 개발 VM 의 격리 유닛으로 나눠 확인했다.
- 교훈: 감사·스크린샷 도구가 페이지 오류를 출력하게 해 둔 덕분에 부팅 중 주소 변경 오류를 릴리스 직전에 찾았다.


## 2026-12-17 — 학원 노드 실측 최적화 (v1.2.1 에 포함)

- 먼저 쟀다: 실행 중인 서비스는 건드리지 않고 임시 데이터 폴더의 별도 인스턴스에서 이전 코드(`git archive`)와 새 코드를 같은 방법으로 번갈아 쟀다. 서비스 CPU 0.37 %, RSS 66 MB 는 이미 충분히 낮았다.
- 이 노드에서만 큰 것: `systemctl list-unit-files` 가 7.8 s(개발 VM 0.9 s)이고 PID 1 이 그동안 CPU 100 %. 개발 VM 에서는 한 번 기억하면 충분했지만 여기서는 5분마다 만료되어 화면이 7.8 s 를 기다렸다.
  → 처음에는 전체 목록 한 번을 나눠 쓰고, 만료되면 지난 답을 보이며 뒤에서 갱신하게 했다. 아래 항목에서 이 방식을 버렸다.
- 판단: root 헬퍼 한 번이 0.27 s 이상이라 root 읽기 화면의 하한인데, 줄이려면 `lac/core`·헬퍼를 고쳐야 하고 root 비밀번호 없이 재설치할 수 없다(고치면 모든 root 작업이 `permission_required`). 하지 않았다.
- 판단: 브라우저 유휴 CPU 4~5 % 는 GPU 없는 VM 에서 Chromium 이 소프트웨어로 합성하는 비용(렌더러 주 스레드는 1.1 %)이어서 코드로 줄일 대상이 아니다. 개선했다고 쓰지 않았다.
- 기존 방식 확인: 캐시마다 "언제 버리는가"를 테스트로 먼저 고정했다(`tests/test_perf_web.py`). 처음 쓴 측정 스크립트는 FCP 와 CPU 를 null/0 으로 기록했다 — 수치가 0 이면 환경이 아니라 측정을 먼저 의심한다.

## 2026-12-17 — `list-unit-files` 7.8 초의 원인과 v1.2.1

- 처음 판단("systemd 자체 비용이라 줄일 수 없다")이 틀렸다. `--root=/` 로 D-Bus 를 뺀 실행과 strace 로 나눠 보니 비용은 systemd 의 유닛 상태 계산이고, **누가 계산하느냐**는 LAC 가 정할 수 있었다. PID 1 이 하면 서버 전체의 `systemctl` 이 8초 멈추고, 일반 프로세스가 하면 멈추지 않는다.
- 지난 답을 먼저 보이는 방식은 버렸다. 빨라 보이지만 틀린 상태를 지금 상태처럼 보일 수 있다. 대신 "읽는 중" 이라고 말하고 실행 상태는 바로 보인다.
- 나눠 읽는 이름 패턴을 "모든 이름이 정확히 한 패턴에 걸린다" 로 테스트했더니 `s.service` 가 빠지는 구멍이 나왔다. 이 노드의 목록 비교만으로는 찾지 못했을 것이다.
- 운영 서비스를 건드리지 않고 시작·중지·마스크·충돌을 시험하려고 bubblewrap 사용자 네임스페이스 안에 **실제 systemd 249 를 PID 1 로** 띄웠다(노드의 유닛 파일 복사본, 설치된 실제 root 헬퍼).
- 측정이 잡아낸 것 둘: `CPUQuota=50%` 로 만든 "느린 환경" 은 수치가 그대로여서 제한이 안 걸린 것을 알았고(사용자 세션에 cpu 컨트롤러가 없음) 코어 1개 + 부하로 다시 했다. 정확성을 위해 파일 확인을 두 번 하게 되어 반복 조회가 110 → 150 ms 로 느려진 것은 한 번으로 줄여 되돌렸다.
