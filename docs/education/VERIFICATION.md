# Prompt Academy 검증 기록

## 운영 연결판 v1.4.0 · 2027-01-01~02 KST

정식판 `2fea394`와 교육 브랜치의 `5c54c689`에서 `lac/` 차이는 없었다. 전자는 운영 화면, 후자는 한국어 교재 01~09와 수동 판정 자료가 기준이다. 이번 검증은 실행 코드 `043605f`와 시험 보강 `ccb3d4d`, SHA-256 목록을 담은 `6f410a5`를 기준으로 한다. [실시간 화면 사용법](CLASSROOM.md) · [성능과 연속 수업](PERFORMANCE.md) · [이전 버전과 복구](../UPGRADE.md).

### 환경과 재현 순서

Ubuntu 22.04.5 LTS x86_64의 일반 계정, Python 3.10, Chromium 161.0.8219.4, Node 26.15.1. 격리한 데이터와 설정, 임시 포트, 미설치 헬퍼 경로로 로그인하고 확인했다. 설치본·계정·시스템 구성과 기존 nginx를 변경하지 않았다. 아래 명령은 저장소 루트에서 실행한다. 브라우저 시험에는 테스트 환경의 Playwright와 Chromium, 성능 기록에는 psutil이 필요하다. `NGINX`는 Ubuntu nginx-core 패키지에서 별도로 풀어 둔 실행 파일의 절대 경로다. 사용자 systemd와 읽을 수 있는 사용자 저널을 쓴다.

```bash
node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js
.venv/bin/python scripts/academy_ui.py
.venv/bin/python scripts/academy_check.py --nginx "$NGINX" --repeats 9
python3 scripts/check_i18n.py
python3 scripts/build_design_package.py --check
git gate test .venv/bin/python -m pytest -q
```

### 로그인한 화면과 터미널

| 종류 | 직접 확인한 사실 | 해석의 경계 |
|---|---|---|
| 실제 nginx 1.18.0 | 비루트 사용자 시험 유닛과 임시 설정·루프백 포트. systemctl show, ps, ss, curl, journalctl에 해당하는 UI 필드에서 주 PID, 작업자 트리의 주 PID, 주소·포트, 두 GET, 실행 ID·시작 단조 시각과 오류를 확인했다. | 시스템 nginx와 분리했다. 정상 재시작은 별도 프로세스에서 systemctl --user로 실행했다. 무중단·원인·명령 실행자·외부 접근은 판단하지 않았다. |
| 저장만 함 → 재적재 | /는 200, /docs는 404였다. 파일을 바꾼 뒤 /docs는 여전히 404였고 reload 후 같은 요청이 200이 됐다. 실행 ID가 같았다. | 이 유닛의 ExecReload는 master에 HUP을 보낸다. 시그널 전달과 설정 적용 성공은 별개다. |
| 문법 오류 → 기존 응답 | 잘못된 지시문을 저장하고 HUP을 보냈다. 오류를 저널과 화면에서 확인했다. 실행 ID를 유지한 채 /docs 200이 계속됐다. 정상 설정으로 복귀한 뒤 재시작하고 /docs 404를 확인했다. | 기존 master가 재적재를 거절한 사례다. 전체 재시작 실패 뒤에도 이전 인스턴스가 응답한다고 일반화할 수 없다. |
| 실제 운영 조회 | cron.service는 변경 없이 읽었다. 임시 경로의 findmnt 장치 번호와 df 표 머리, 소유권·모드, id, lo의 주소와 선택 경로, localhost NSS와 DNS 서버 표시, 저널의 현재 부팅 ID를 대조했다. | 별도 디스크·실제 LVM 확장·외부 DNS 불일치나 실제 장애 복구를 재현한 범위는 아니다. |
| 임시 파일 | vi로 저장 → 다른 파일로 교체 → 5회 연속 쓰기를 세 번 반복했다. 삭제 중 미확인, 재생성 후 새 내용, 동시 편집에서 디스크와 초안 차이를 확인했다. 재조회 실패를 주입해 초안과 저장 가능 표시를 확인했다. | 저장과 적용은 별도다. 관찰 간격보다 짧은 모든 중간 파일을 보장하지 않는다. |
| 실제 SSH, 동일 호스트 | 일회용 호스트 키를 직접 비교한 루프백 sshd 두 개에 각각 로그인 화면을 연결했다. 같은 cron 유닛의 실제 PID와 실행 ID를 대조했다. A의 전용 SSH 연결과 리스너를 중지해도 B가 새 관찰을 받았다. A는 기준 열을 보존하고 재접속했다. | 실제 서로 다른 노드는 등록되어 있지 않았다. 초기 임시 키 경로에서 SSH가 거부되어 미확인으로 표시됐다. 저장소의 임시 sshd 설정을 적용해 재검증했다. 호스트 SSH 설정 변경은 없다. |
| 모의 응답 | 서버 식별자만 다르고 PID·부팅이 같은 A와 B. A의 응답을 지연시킨 뒤 B를 열고 A를 도착시켰다. B의 연결 종료, 복귀, 같은 대상의 다른 노드 응답 차단을 확인했다. | 브라우저 요청에 합성 응답을 주입했다. 별도 물리 장비 실측에 합산하지 않는다. |

### 학습 흐름과 화면

- 로그인한 수업을 01→09로 두 번 돌았다. 첫 회에 누락, 오답, 해설, 다른 조건에서의 독립 확인을 시험하고 새로고침 후 이어 했다. 두 번째 회에는 다른 근거를 선택했다. 익명 진도 복원, 학생 메모가 로컬 저장소에 남지 않는 점, 09 재진입 때 입력란이 비는 점을 확인했다. 이는 브라우저 조작 시험이다. 실제 학생의 수료·학습 효과는 평가하지 않았다.
- 기존 v1 익명 진도, 깨진 JSON, 다른 버전, 보지 않은 문제의 통과 표시를 넣고 원본 보존과 거짓 완료 방지를 확인했다. 저장 용량 오류는 브라우저 쓰기 실패를 모의했다. 오프라인 교재는 파일 주소, 로그인 화면은 HTTP 주소이므로 서로의 저장소를 자동으로 읽을 수 없다.
- 5개 디자인에 한국어 라이트 1366×768과 영어 다크 1920×1080을 조합하고 각각 CSS 확대 100%와 150%에서 가로 넘침을 측정했다. Enter로 강의 모드와 독립 확인을 열었다. 첫 통합 시험에서 앞 수업의 브라우저 문맥을 이어 쓰다 디자인 전환 대기가 만료됐다. 디자인 시험을 별도 문맥으로 시작해 전체 순서를 다시 통과했다. 모든 언어·밝기·크기의 전수 조합이나 실제 프로젝터 측정은 아니다.
- 오프라인 JS 판정은 72/72, 실패·건너뜀 0. browser, home-browser, network-browser, fieldwork-browser 네 브라우저 시험을 통과했다. PDF 9개는 단원별 A4 한 면이다. 물리 인쇄는 미실시다.
- 번역 검사 사용 키 1,690개에서 누락 0건, 공통 디자인 패키지 12개 일치. HSF 원본과 헬퍼·코어, 의존성에는 v1.3.1 대비 변경이 없다.

### 첫 시험에서 드러난 문제

- 비교판을 같은 작업 폴더 안에 풀어 둔 첫 pytest는 이름이 같은 모듈을 중복 수집했다. 수집 경로 밖으로 옮겼다. 명령 세션 종료로 전체 시험이 두 번 중단됐고, 표본 그림이 아직 추적되지 않은 시도는 발행 문이 실행 전에 막았다. 최종 시험은 시간 제한이 있는 일회성 사용자 시험 유닛에서 수행했다. 중간 실행의 일부 성공은 최종 수에 합산하지 않는다.
- jsdom과 CodeMirror 시험 의존성을 준비하자 메뉴 순서를 확인하는 36개 사례에서 새 수업 항목이 기존 기대 목록에 없었다. 새 항목을 해당 위치에 추가하고 기존 항목·순서·메뉴 링크·디자인 전환 검증은 유지했다.
- 모의 서비스 출력과 실제 시스템 경로를 섞은 회귀 한 건이 캐시 재조회 중 pending을 받았다. 임시 유닛 경로로 격리하고 부팅 설정만 읽은 행에서 현재 상태가 미확인인지도 검사했다. 실시간 systemd service·timer 대조와 이 사례를 함께 재시험해 3건 모두 통과했다. 이후 전체 재시험에서 실제 service의 세 출력은 같았지만 중간 변경으로 읽기 횟수가 2회였다. 실제 대조 시험은 세 번 이내에 디렉터리 지문이 같은 구간을 확보하도록 했다. 지문이 고정된 구간의 값·조회 1회·캐시 적중 1회 검사는 그대로이며 세 구간 모두 변경되면 실패한다. 이 사례와 실제 timer, 임시 파일 변경·캐시 분리 시험 4건을 다시 통과했다. 수정은 테스트 파일에만 적용했다. 애플리케이션과 교재 지문은 그대로다.

### 운영 회귀와 배포 후보

`6f410a5`에서 운영 회귀 1,522건 통과, 1건은 전용 MariaDB가 없어 수행하지 않았다. 테스트용 jsdom을 LAC_JSDOM에 지정하고 tools/codemirror 잠금 파일의 의존성을 설치했다. 공통 HSF와 이전 사용자 설정 전환도 회귀 범위에 포함된다.

점검 근거를 포함한 `f053818`에서 발행 문 전체 시험을 다시 통과했다. 1,522건 통과, 전용 MariaDB 1건 미실시, 경고 2건이다. 193개 커밋의 이력과 해당 커밋의 배포 압축본에서 비밀정보 검사 결과가 평가 시점과 같은지 재확인했다.

기존판의 해시 검사 코드가 새 배포 형식을 읽는지 확인했다. 격리 DB를 사용해 구판에서 임시 파일 하나를 기존 작업 경로로 저장하고, 후보와 구판으로 차례로 다시 로그인해 파일 내용 및 같은 감사 항목 번호를 확인했다. 후보 08의 LAC 행에는 해당 작업 이름이 있었고 파일 본문은 없었다. [운영 검증서](../../VERIFICATION.md)에 배포 검사 범위를 적었다.

실제 사용자 nginx 시험 유닛과 자동 읽기를 유지한 채 100회 수업을 왕복하고 3,624초 동안 연속 시험했다. 수동 재확인 344회와 자동 갱신을 포함한 관찰 응답 1,500건, HTTP 오류 및 미처리 브라우저 예외 0건이다. 재시작 12회를 독립 CLI와 다시 대조했다. [구간별 측정치](PERFORMANCE.md)에 지연, RSS 증가, 파일 디스크립터·연결과 중단된 사전 실행을 포함했다.

### 통합 전의 교육 전용 검증 기록

2026-12-31 KST · SCHOOL 및 HOME B · 운영판 기준 `2fea394` / v1.3.1. 교육 자료에 한정한다. PASS는 직접 통과, FAIL은 기대와 불일치, NOT RUN은 실행하지 않음, BLOCKED는 시도했으나 차단, N/A는 해당하지 않음을 뜻한다. 기존 제품의 시험 수와 보안 평가를 여기에 더하지 않는다.

## HOME B6 · 종합 장애 설명

2026-12-31 KST · Ubuntu 22.04.5 LTS, 일반 사용자. 판정 **72건 PASS** (이전 66건 + 신규 6건, 실패·건너뜀 0). 이전 실행과 중복 합산하지 않는다.

- **실측 PASS**　23시 35분 임시 루프백 HTTP 서버에서 같은 PID와 TCP LISTEN을 확인하며 두 경로를 가→나→가 순으로 요청해 200→404→200을 받았다. 종료 후 수신 소켓 정리도 확인했다. 재현 명령은 `python3 -B docs/education/tests/observe_incident.py`이다.
- **교재 PASS**　12문항의 별도 정답표, 축별 오답, 힌트 후 복습, 다른 단원 차단, 결측과 시점 불일치, 연습 조건을 검사했다. 처음에는 `ss -ltpn`에 프로토콜 열이 없어 LAC 파서로 PID를 확인하지 못했다. `ss -H -tulpn`으로 바꾸고 대상 TCP 행을 골라 실측을 다시 수행했다. 3분 타이머의 종료 경계는 자동 판정에서, 시작·일시 정지·초기화와 평가 항목별 선택 및 새로고침 시 소거는 Chromium에서 확인했다.
- **전체 회귀 PASS**　Node 판정 및 Chromium 오프라인 네 경로. 아래 재현 절차에서 현재 단원까지 실행했다. 320·390·1024·1366px, 기존 모의 기록 보존, 새로고침, 잘못된 버전 보호, 외부 요청·페이지 오류 0건, 관찰지 9종 각각 A4 한 쪽과 입력 메모 미포함을 확인했다. 제품 코드 독립 렌더링 두 경로도 통과했다.
- **NOT RUN**　어제의 운영 장애 재현, 외부 요청, 실제 학생의 3분 발표. 운영 GUI 로그인 후 동시 대조, 실제 학생·강사 평가, 물리 인쇄, 운영판 전체 pytest와 보안 재평가. 네트워크·계정·운영 서비스 설정은 변경하지 않았다.

## HOME B5 · 로그와 운영

2026-12-31 KST · Ubuntu 22.04.5 LTS, 일반 사용자. 판정 **66건 PASS** (이전 61건 + 신규 5건, 실패·건너뜀 0). 이전 실행과 중복 합산하지 않는다.

- **실측 PASS**　23시 33분 현재 권한에서 부팅 목록 9행과 cron.service 메타데이터 15행의 시각·최신순을 확인했다. 별도 임시 감사 DB에 모의 기록 2건을 넣어 대상 필터 1건 및 정리를 확인했다. 재현 명령은 `python3 -B docs/education/tests/observe_logs.py`이다.
- **교재 PASS**　12문항의 별도 정답표, 축별 오답, 힌트 후 복습, 다른 단원 차단, 결측과 시점 불일치, 연습 조건을 검사했다. KST와 UTC가 가리키는 같은 순간, 다른 날짜, 부팅·심각도 필터, 대상·출처 오류와 열람 제한을 구분했다.
- **전체 회귀 PASS**　Node 판정 및 Chromium 오프라인 네 경로. 아래 재현 절차에서 현재 단원까지 실행했다. 320·390·1024·1366px, 기존 모의 기록 보존, 새로고침, 잘못된 버전 보호, 외부 요청·페이지 오류 0건, 관찰지 8종 각각 A4 한 쪽과 입력 메모 미포함을 확인했다. 제품 코드 독립 렌더링 두 경로도 통과했다.
- **NOT RUN**　운영 감사 DB 조회, 다른 계정의 열람 권한, 실제 보존 기간 전환과 로그 순환. 운영 GUI 로그인 후 동시 대조, 실제 학생·강사 평가, 물리 인쇄, 운영판 전체 pytest와 보안 재평가. 네트워크·계정·운영 서비스 설정은 변경하지 않았다.

## HOME B4-3 · 이름 해석

2026-12-31 KST · Ubuntu 22.04.5 LTS, 일반 사용자. 판정 **61건 PASS** (이전 56건 + 신규 5건, 실패·건너뜀 0). 이전 실행과 중복 합산하지 않는다.

- **실측 PASS**　23시 30분 files 우선과 localhost 루프백을 확인하고 getent 3행의 고유 IPv4 한 개를 LAC hosts 조회와 대조했다. 로컬 systemd-resolved 스텁에 dig로 물어 NOERROR와 A 행을 확인했다. 주소 집합이 일치했다. 재현 명령은 `python3 -B docs/education/tests/observe_names.py`이다.
- **교재 PASS**　12문항의 별도 정답표, 축별 오답, 힌트 후 복습, 다른 단원 차단, 결측과 시점 불일치, 연습 조건을 검사했다. 파일 두 조건과 DNS 결과 다섯 종류의 10조합을 대조했다.
- **전체 회귀 PASS**　Node 판정 및 Chromium 오프라인 네 경로. 아래 재현 절차에서 현재 단원까지 실행했다. 320·390·1024·1366px, 기존 모의 기록 보존, 새로고침, 잘못된 버전 보호, 외부 요청·페이지 오류 0건, 관찰지 7종 각각 A4 한 쪽과 입력 메모 미포함을 확인했다. 제품 코드 독립 렌더링 두 경로도 통과했다.
- **NOT RUN**　외부 DNS 직접 질의와 업스트림 응답, 캐시 비우기. 운영 GUI 로그인 후 동시 대조, 실제 학생·강사 평가, 물리 인쇄, 운영판 전체 pytest와 보안 재평가. 네트워크·계정·운영 서비스 설정은 변경하지 않았다.

## HOME B4-2 · 경로 선택

2026-12-31 KST · Ubuntu 22.04.5 LTS, 일반 사용자. 판정 **56건 PASS** (이전 51건 + 신규 5건, 실패·건너뜀 0). 이전 실행과 중복 합산하지 않는다.

- **실측 PASS**　23시 24분 루프백과 문서용 목적지의 dev·via·src를 텍스트와 JSON에서 대조했다. 루프백은 local이고 via가 없었으며 문서용 목적지는 via가 있었다. IPv4 경로 JSON을 LAC 변환 함수에 재생해 일치를 확인했다. 재현 명령은 `python3 -B docs/education/tests/observe_routes.py`이다.
- **교재 PASS**　12문항의 별도 정답표, 축별 오답, 힌트 후 복습, 다른 단원 차단, 결측과 시점 불일치, 연습 조건을 검사했다. 목적지와 경로 후보 12조합의 선택 결과를 대조했다.
- **전체 회귀 PASS**　Node 판정 및 Chromium 오프라인 네 경로. 아래 재현 절차에서 현재 단원까지 실행했다. 320·390·1024·1366px, 기존 모의 기록 보존, 새로고침, 잘못된 버전 보호, 외부 요청·페이지 오류 0건, 관찰지 6종 각각 A4 한 쪽과 입력 메모 미포함을 확인했다. 제품 코드 독립 렌더링 두 경로도 통과했다.
- **NOT RUN**　실제 외부 도달, 정책 라우팅과 다중 경로. 운영 GUI 로그인 후 동시 대조, 실제 학생·강사 평가, 물리 인쇄, 운영판 전체 pytest와 보안 재평가. 네트워크·계정·운영 서비스 설정은 변경하지 않았다.

## HOME 06 이후 · 누적 교재 회귀 재현

Node.js 26.15.1 · Playwright 1.67.0-alpha-2026-12-17 · Chromium Headless Shell 161.0.8219.4. 설치된 모듈 및 실행 파일은 아래 B4-1 절의 환경 지정을 따른다. 브라우저와 netlink가 기본 샌드박스에서 차단되어 일반 사용자로 실행했다. 브라우저별로 독립된 임시 프로필을 사용한다.

```bash
set -eo pipefail
out=$(mktemp -d)
node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js
for script in browser home-browser network-browser fieldwork-browser; do
  node "docs/education/tests/$script.js" "$out"
done
node docs/education/tests/render-check.js --network
python3 -B docs/education/tests/observe_storage.py | node docs/education/tests/render-check.js
for sheet in "$out"/*.pdf; do
  pdfinfo "$sheet" | grep -E '^(Pages|Page size)'
  pdftotext -raw "$sheet" - | tr -d '[:space:]' | grep -q '30초설명'
done
```

신규 단원은 `fieldwork-browser.js`에서 순서대로 연다. 선행 다섯 수업의 기록을 미리 만들고 각 단원의 독립 확인 후 전체 저장 문자열을 검사한다. 실제 학생 저장소에 접근하지 않는다. 실측 도구는 브라우저와 독립적으로 실행한다.

## HOME B4-1 · 인터페이스와 주소 · 2026-12-31 KST

기준 `79b27a5`, 구현 `e7cc811`. **판정 51건 PASS**. 서비스 19, 저장소 10, 사용자와 권한 9, 프로세스·서비스·포트 6, 인터페이스와 주소 7건이다. 실패·취소·건너뜀 0건이다. 브라우저와 실측은 이 합계에 포함하지 않는다. 아래 인계본 재검증의 B4-1 미실시는 구현 전의 기록이다.

### 재현 방법

Ubuntu 22.04.5 LTS의 일반 사용자, Node.js 26.15.1, Python 3.10.12, iproute2 5.15.0, Playwright 1.67.0-alpha-2026-12-17, Chromium Headless Shell 161.0.8219.4를 사용했다. 저장소 루트에서 실행한다. 이번 환경은 캐시한 Playwright의 모듈 경로와 Chromium 실행 파일을 각각 NODE_PATH와 CHROMIUM으로 지정했다. 출력은 Git 밖의 임시 폴더에 둔다.

```bash
node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js
out=$(mktemp -d)
node docs/education/tests/browser.js "$out"
node docs/education/tests/home-browser.js "$out"
node docs/education/tests/network-browser.js "$out"
for name in sheet disk permissions processes network; do
  pdfinfo "$out/$name.pdf" | grep -E '^(Pages|Page size)'
  pdftotext -raw "$out/$name.pdf" - | tr -d '[:space:]' | grep -q '30초설명' || exit 1
done
python3 -B docs/education/tests/observe_network.py
node docs/education/tests/render-check.js --network
git diff --check 79b27a5 HEAD
git diff --exit-code 79b27a5 HEAD -- . ':(exclude)docs/education/**'
git diff --exit-code 79b27a5 HEAD -- docs/education/academy.js docs/education/cases.js docs/education/workbook.js
```

### 실측과 표시를 구분한 결과

| 항목 | 실제 실행과 판정 |
|---|---|
| 명령 관찰 | 23시 02분 일반 사용자로 `ip link`, `ip addr`, `ip -br addr`, `ip -j addr show` 실행. lo의 LOOPBACK·UP·LOWER_UP, state UNKNOWN, inet과 inet6 각각 한 개와 scope host, 요약 주소 두 개를 확인했다. 학생 화면은 해당 필드만 기록했다. |
| 재측정 및 변환 | 23시 08분 `observe_network.py` PASS. lo의 플래그·상태와 상세·요약의 주소 및 접두부를 비교했다. 같은 JSON만 `ops.network`에 재생해 변환한 상태와 주소 목록을 대조했다. 나머지 명령·파일은 재생기에서 비워 두었다. 주소나 출력 전문을 저장하지 않았다. |
| 환경 제한 | 기본 샌드박스에서 netlink를 열지 못해 ip 조회가 BLOCKED였다. 일반 사용자로 같은 읽기를 다시 실행해 확인했다. Chromium도 앞선 통신 제한을 고려해 일반 사용자 임시 프로필을 사용했다. |
| 인터페이스 카드 | `render-check.js --network` PASS. 격리한 브라우저 문서에서 LAC의 `pages/network.js`에 **수업용** 두 장치의 값을 제공했다. 관리 활성과 DOWN 배지가 함께 있는 조건의 빈 주소 표시, UP 배지와 IPv4 두 개·IPv6 한 개의 실제 렌더링을 검사했다. 제품 API에는 접속하지 않았다. |
| 기존 표시 회귀 | 이전 HOME B 절차의 저장소 실측과 `render-check.js` 기본 모드도 재실행했다. disk / GPT / part / ext4 배지 네 개 및 권한 표기 8,192개 PASS. |
| 토폴로지 | [교육과정](CURRICULUM.md)의 출처와 시각은 저장소 코드와 대조했다. 캐시 시각 문제는 수업용 조건이다. 운영 토폴로지를 실제 수집한 기록은 없다. |

### 판정·화면·보존

- **PASS** · `network.test.js` 7건. 12문항의 독립 기대값, 축별 오답과 누락, 재시도와 해설, 최초 완료 유지·문항 소진, 오염된 문항·다른 단원 진도 거절, 관리 활성과 신호·운용 상태·주소의 독립성, 대상 및 시점 차이, 빈칸과 계열별 불일치를 확인했다.
- **PASS** · 기존 `browser.js`, `home-browser.js` 및 신규 `network-browser.js`. 오프라인 file 문서에서 예상을 고른 뒤 직접 입력, 값 차이·시점 차이·초기화, 실측 기록, 네 연습 장면, 필드 강조, 캐시 문제, 강사 창과 면접 화면을 확인했다. 320·390·1024·1366px에서 각 단계의 가로 넘침과 중복 ID를 검사했다. 교재의 외부 요청과 페이지 예외는 0건이었다.
- **PASS** · N01 해설과 N02 오답 후 재시도는 복습에 남았다. N03 최초 통과 후 N04 오답에도 완료가 유지됐다. 재진입 시 N05가 열렸다. 저장 접근 차단과 다른 버전의 기록을 각각 시험했다. 임시 프로필에서 기존 네 수업의 모의 완료 기록 S02·D02·P02·T02와 새 진도를 함께 넣고 단원을 왕복해 저장 문자열을 대조했다. 실제 학생 프로필은 열지 않았다.
- **PASS** · 다섯 PDF 모두 A4 세로 1쪽. 30초 설명란과 입력한 시험 메모·해설의 미포함을 확인했다. B4-1은 렌더링한 관찰지의 표와 빈칸도 확인했다.
- **PASS** · HTML 여섯 파일의 정적 ID 중복과 교육 문서의 로컬 링크·자산 경로 141개를 검사했다. 운영판 동결 기준 대비 교재 밖 차이는 없고 공통 진도·평가·관찰 모듈은 인계 시점과 같은 파일이다.
- **NOT RUN** · 운영 GUI 로그인 후 같은 시각의 CLI 대조, 실제 물리 케이블과 유선 상태 전환, 다른 서버, 실제 학생·강사 평가, 물리 인쇄·프로젝터, 다른 브라우저, 운영판 전체 pytest와 보안 재평가. 실제 네트워크·DNS·기본 경로·방화벽·서비스는 변경하지 않았다.

## HOME 인계본 재검증 · 2026-12-31 22시 26분 KST

시작 시 `edu/lac-prompt-academy`의 작업 트리는 깨끗했다. 인계값, 로컬 HEAD, 원격 추적 브랜치와 `git ls-remote --heads origin refs/heads/edu/lac-prompt-academy`의 SHA-256 값이 모두 `2d3457c44d4d74dc1dd5536fe4a83bc05f9c93655944f2bbb1f582e7739ab635`로 일치했다. 동결 기준 `2fea394` 이후 변경한 35개 파일은 모두 교재 폴더에 있었다. `git diff --check`와 교육 범위 밖의 차이 검사에 통과했고 AGENTS.md는 모드 120000을 유지했다.

Ubuntu 22.04.5 LTS, Node.js 26.15.1, Python 3.10.12에서 [HOME B 재현 절차](#home-b)를 다시 실행했다. Playwright 1.67.0-alpha-2026-12-17과 Chromium Headless Shell 161.0.8219.4를 사용했다. 기본 샌드박스에서 GitHub 이름 조회, Chromium 시작, systemd 버스 접근과 임시 소켓 생성이 차단됐다. 같은 복제본에서 일반 사용자로 해당 작업을 다시 실행해 확인했다. 교재 코드 수정은 없었다.

| 검사 | 결과 |
|---|---|
| 기존 판정 | **44건 PASS** · 서비스 19, 저장소 10, 사용자와 권한 9, 프로세스·서비스·포트 6. 실패·건너뜀·취소 0건. 이전 회차와 합산하지 않는다. |
| 오프라인 브라우저 | `browser.js`, `home-browser.js` 모두 PASS. 첫 오답과 해설 후 복습, 새 조건 통과, 재진입, 저장 제한 및 다른 버전 기록 보호를 확인했다. 외부 요청과 페이지 예외는 0건이었다. |
| 네 진도 동시 보존 | 별도 임시 Chromium 프로필에서 각 단원의 첫 세 문항을 본 것으로 두고 두 번째 문항을 통과한 모의 기록 네 개를 함께 넣었다. 01→04와 04→01 순서로 매번 파일을 열고 새로고침했다. 8회 모두 해당 완료 표시와 네 저장 문자열 전체가 원본과 일치했다. 실제 학생 프로필은 열지 않았다. |
| 관찰지 | 네 PDF 각각 A4 세로 1쪽 PASS. 텍스트와 렌더링에서 빈 관찰표와 30초 설명란을 확인했다. 시험 중 작성한 설명과 강사 해설은 없었다. |
| A·B3 | 기존 cron.service 조회에서 loaded, active/running, enabled를 확인했다. ps의 명령은 cron이고 재조회한 MainPID가 같았다. 이와 별개로 `observe_processes.py`에서 임시 루프백 HTTP 404→200, TCP와 UDP 순차 종료 뒤 소켓과 PID를 대조했다. PASS. |
| B1·B2 | `observe_storage.py`, `observe_permissions.py`, `render-check.js` PASS. 장치 배지 disk / GPT / part / ext4, 루트 설정과 활성 스왑 종류, 임시 폴더 권한·ACL·SGID 및 문자 표기 8,192개를 대조했다. 셸과 계정 DB의 그룹 집합은 이전처럼 달랐다. 원인은 미확인이다. |

**NOT RUN** · 운영 LAC에 로그인한 상태의 동시 대조, 실제 학생·강사 관찰, 물리 출력, 운영판 전체 시험과 보안 재평가, B4-1 구현 및 검증. 이번 결과는 A와 B1–B3의 인계 확인에 한정한다.

## 이전 HOME B 판정

2026-12-31 17시 14분 KST 기준이다. 구현 `0cab966`, 수업 문서 `d2bf074`에서 교육 전용 자동시험 **44건 PASS**를 확인했다. 브라우저 두 경로, 학생용 A4 네 장, Ubuntu 명령과 LAC 일부 조회·표시 코드 대조는 별도 결과다. 이전 SCHOOL 시험 수를 더하지 않았다. 자세한 명령, 수정 사항과 미실시는 [HOME B 검증](#home-b)에서 확인한다.

아래 환경과 서비스·초기 저장소 기록은 SCHOOL 시점의 결과다. 당시 미실시였던 설정 조회와 저장소 배지 대조는 뒤의 HOME 기록에서 범위를 다시 구분했다.

## 환경과 기준선

- VMware Ubuntu 22.04.5 LTS, 일반 사용자. Git의 로컬 main과 교육 브랜치가 시작 시 같은 커밋이었다. 작업 트리는 깨끗했고 `test -f docs/education/index.html`은 종료값 1, `git ls-tree HEAD docs/education`은 항목이 없었다. 기존 제품의 결함으로 세지 않는다.
- 개발 시작 전 gate 스크립트에서 로컬 훅 설치와 조건부 외부 작업을 확인했다. 연동 기록 폴더가 없는 복제본에서 `git -c alias.gate='!sh memory/gate.sh' gate start`를 실행했다. 첫 시도는 읽기 전용 .git 때문에 훅·설정 쓰기 실패, 로컬 쓰기 승인 후 재실행해 이 저장소의 별칭과 pre-push 훅을 확인했다. 버전 발행용 test/review 기록은 갱신하지 않았다.
- Node.js 22.23.5, Playwright 1.67.0-alpha-2026-12-17, Chromium Headless Shell 161.0.8219.4. 캐시된 Playwright의 기본 브라우저 리비전과 설치된 브라우저가 달라 실행 파일을 지정했다. 샌드박스에서 브라우저 통신이 차단되어 승인된 로컬 실행으로 재시험했다. 의존성을 전역 설치하지 않았다.
- systemd 249 (249.11-0ubuntu3.23). 첫 조회는 샌드박스에서 버스 접근이 차단됐다. 일반 사용자 읽기 권한으로 재시도하여 아래 네 명령이 모두 종료값 0이었다. 목록은 내용 없이 읽기 가능 여부만 확인했다.

```bash
systemctl --version
systemctl list-units --type=service --all --no-pager
systemctl show cron.service --no-pager -p Id -p LoadState -p ActiveState -p SubState -p UnitFileState
systemctl is-active cron.service
systemctl is-enabled cron.service
```

16시 12분 실측에서 Id는 cron.service, LoadState는 loaded, 실행은 active/running, UnitFileState는 enabled였다. is-active와 is-enabled의 단어도 각각 일치했다. 학생용 기록에는 이 다섯 값만 썼다. 다른 환경에서 같은 결과를 가정하지 않는다. LAC 운영판과 같은 시점의 비교는 수행하지 않았다. LAC 표와 API 설명은 [연결표의 코드 추적](CURRICULUM.md)이다.

## 재현 명령

저장소 루트에서 실행한다. 판정 시험은 Node 내장 모듈만 쓴다. 이 환경의 기본 `node --test` 출력은 파일 단위로 합쳐져 아래 옵션으로 개별 결과를 확인했다. 짧은 대안은 `node docs/education/tests/service.test.js`다.

```bash
node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js
out=$(mktemp -d)
node docs/education/tests/browser.js "$out"
pdfinfo "$out/sheet.pdf"
pdfinfo "$out/disk.pdf"
pdftotext -layout "$out/sheet.pdf" -
pdftotext -layout "$out/disk.pdf" -
git diff --check 2fea394
git diff --name-only 2fea394
git ls-files --stage AGENTS.md
git status --short --branch
```

브라우저 시험에만 Playwright와 Chromium이 필요하다. 이 환경에서는 캐시에 있는 Playwright 패키지 상위 node_modules를 NODE_PATH로, 설치된 chrome-headless-shell 파일을 CHROMIUM으로 지정했다. 기본 위치에 설치되어 있으면 지정할 필요가 없다. 인수 없이 실행하면 화면과 PDF를 파일로 남기지 않는다. 테스트용 화면과 로컬 경로는 Git에 넣지 않는다.

## 서비스 단원 결과

서비스 판정 시험 19건 PASS. 브라우저는 별도 시나리오로 확인했다. 표의 한 행은 여러 단언을 묶은 검사항목이며 시험 개수에 중복 합산하지 않는다. 테스트의 demo.service 등은 실제 출력과 무관한 시험 입력이다.

| 항목 | 기대 | 이번 관측과 판정 |
|---|---|---|
| L01 | active/running + disabled | 실행 중과 영구 활성화 해제를 각각 해석, PASS |
| L02 | inactive/dead + enabled | 상세에서는 비활성, 목록의 보정 가능성은 재조회, 원인 추정 없음, PASS |
| L03 | active/exited + static | 작업 종료 후 활성 유지, 직접 설치 지시 없음, PASS |
| L04 | 실패·마스크·일시적 설정 등 구분 | failed, masked, enabled-runtime, generated, alias, indirect 등과 낯선 값의 보류 확인, PASS |
| L05 | 누락된 축은 판단 보류 | pending, unread, 권한 부족, 오래된 값, null, 빈칸에서 반대 축 보존, PASS |
| L06 | 대상 오류와 시점 오류, A/B 변화 분리 | 다른 서버·유닛, 시점 불명, 전환 중, 값 유지·변경, 불일치 확인. 브라우저에서 A/B를 재입력해 확인, PASS |
| L07 | 위험하거나 해석할 수 없는 입력 거절 | 미존재, 누락, 중복, 상충, 제어문자, 과다 길이, HTML 조각 확인. 브라우저에서 붙여넣기 거절과 원문 삭제 확인, PASS |
| L08 | 해설·오답은 복습으로만 처리 | 12개 고정 기대값과 누락 답 시험, 해설 후 같은 답 불인정, 새 조건 통과, 복습 오답 후 완료 보존, 저장 제한 안내, 재진입, PASS |
| L09 | 파일에서 시작해 독립 확인과 자기 설명 도달 | Chromium 오프라인으로 키보드와 클릭, 함께 보기, 강사용 별도 창, 390px와 1366×768, 글자 확대 시 가로 넘침 검사, 한글·공백 경로에서 로고·저장 기능 없이 진행, PASS. 처음 쓰는 학생 관찰은 NOT RUN |
| L10 | 운영판 변경과 심볼릭 링크 변환 없음 | 기준과 경로 대조, AGENTS.md 모드 120000 유지, PASS |

브라우저에서 학생 설명을 입력한 상태로 PDF를 생성했다. A4 세로 1쪽을 pdfinfo로 확인하고 렌더링과 텍스트를 검토했다. 빈 관찰표, 명령, 학생 질문만 보였으며 개인 입력·정답·강사용 해설을 싣지 않았다. Chromium 오프라인 컨텍스트에서 외부 요청 시 감지하도록 했고 관찰한 외부 요청은 0건이었다. 정적 소스에서도 학생 화면이 HTTP API나 셸을 실행하는 경로를 찾지 못했다. SVG의 XML 네임스페이스는 요청 주소가 아니다.

## 남은 한계

- NOT RUN · 실제 초보 학생의 무도움 완주, 실제 강사 평가, 물리 프로젝터·프린터·스마트폰, 보조공학 기기. 화면 크기와 PDF는 브라우저 검증 범위다.
- NOT RUN · 운영 LAC 로그인과 같은 대상의 실제 GUI 대조, 다른 서버, 부팅 후 동작. 승인된 실습 대상에서만 수행한다. 운영판 전체 pytest와 보안 재평가도 수행하지 않았다.
- N/A · Linux 환경 지시에 따라 다른 운영체제와 그 셸 절차는 적용하지 않았다. 이 수업에는 서버 업로드, 공식 성적, 기록 가져오기, 배포 과정이 없다.

## SCHOOL 저장소 과제와 당시 최종 회귀

마지막 구현 `3902b52`에 해당하는 두 단원을 함께 검사했다. 판정 시험은 **서비스 19건 + 저장소 8건 = 27건 PASS**다. 먼저 돌린 시험 수를 다시 더하지 않았다. 브라우저 회귀와 실제 명령은 별도다.

- PASS · util-linux 2.37.2와 GNU coreutils 8.32에서 `lsblk`, `lsblk -f`, `lsblk -o NAME,TYPE,SIZE,PTTYPE,FSTYPE,MOUNTPOINTS`, `findmnt`, `df -hT`, `du -sh docs/education` 실행과 출력 유무를 확인했다. 여섯 열이 지원된다. 처음 출력 유무를 집계할 때 awk의 비교식이 리다이렉션으로 처리돼 괄호를 씌워 다시 확인했고 임시 결과는 제거했다. `swapon --show=TYPE`은 종류 조회만 했다.
- PASS · `findmnt -T docs/education -no FSTYPE`과 `df -hT docs/education`의 종류가 모두 ext4였다. 마운트 원본·장치명·계정·주소를 기록하지 않았다.
- PASS · D01–D06의 첫 독립 정답과 대표 오답, 해설 후 복습, 부팅 설정과 스왑 질문, 읽기 실패, 불일치, 잘못된 자료와 다른 단원의 진도 거절을 검사했다.
- PASS · Chromium에서 서비스 → 저장소 이동, 오답 해설, 마운트 입력 누락과 일치, LVM 구조 전환, 해설 후 같은 조건 불인정, 새 조건 통과, 다른 조건 오답 후 완료 보존, 저장소 재진입, 서비스 진도 독립 유지까지 확인했다. 서비스에서 비교 후 입력을 수정하면 이전 비교라는 경고가 나온다.
- PASS · 저장소 화면을 포함해 관찰지 두 장을 각각 별도 PDF로 생성했다. 두 파일 모두 1쪽 A4였고 작성한 설명이나 강사 답안은 들어가지 않았다. 강사용 창은 학생 창에서 별도로 열었다.
- NOT RUN · 실제 장치 구성 변경, 마운트·포맷·스왑 변경, fstab 원문 실습과 부팅 검증. 수업 범위에서 실행하지 않는다.

최종 회귀 당시 미해결 FAIL 및 BLOCKED는 없다. 미실시 항목은 위 범위를 따른다. 화면 시험 스크립트는 Chromium만 대상으로 하며 실제 사용자가 기기에서 보는 결과까지 보장하지 않는다.

문서 검사에서는 HTML의 중복 ID와 저장소 내부 링크를 확인했다. 인계 문서의 커밋을 처음에는 40자리로 줄여 적어 전체 해시 대조가 실패했다. Git 2.34.1에서 이 복제본의 오브젝트 형식이 SHA-256임을 확인하고 기준·마지막 구현 값을 64자리로 바로잡은 뒤 대조와 링크 검사 모두 PASS였다.

## 이동본 복제 시험에서 발견한 시점 문제

처음 만든 번들을 한글·공백 경로에 복제했다. 전체 해시, 작업 트리, 교육 자료 파일 일치와 판정 27건은 PASS였다. 브라우저에서 저장소 수업을 마치고 서비스 수업으로 돌아온 직후 진도 표시가 빈 문자열이라 시험이 한 번 FAIL이었다. 임시 복제본에서 lesson.js 로드를 350ms 지연시켜 재현했다. 문서가 interactive일 때 저장된 통과 ID는 S01이었고 화면만 비었다. complete가 되자 같은 ID가 완료로 표시됐다. 브라우저 시험이 두 단원 간 이동 후 새 문서의 load를 기다리도록 고쳤다. 같은 지연을 준 재시험은 PASS였다. 학생용 진도 규칙은 바꾸지 않았다.

## HOME B

### 환경, 범위와 재현

SCHOOL 인계 커밋 `245a0fd`에서 브랜치와 깨끗한 작업 트리를 확인하고 서비스 및 초기 저장소 회귀를 먼저 재실행했다. 승인된 개발 범위는 B1–B3이다. 운영판 소스와 설치본은 바꾸지 않았다. 기초 환경에 추가로 Python 3.10.12, util-linux 2.37.2, coreutils 8.32, getent glibc 2.35, getfacl 2.3.1, ps procps-ng 3.3.17, ss iproute2 5.15.0, curl 7.81.0을 확인했다.

다음은 저장소 루트에서 실행한다. 첫 명령은 별도 패키지가 필요 없다. 브라우저 시험은 이 문서 위의 Playwright·Chromium 준비 조건을 따른다. 두 브라우저 스크립트는 각자 새 브라우저 환경을 쓴다. 출력 경로를 생략하면 화면과 관찰지를 파일로 저장하지 않는다.

```bash
node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js
out=$(mktemp -d)
node docs/education/tests/browser.js "$out"
node docs/education/tests/home-browser.js "$out"
for name in sheet disk permissions processes; do
  pdfinfo "$out/$name.pdf" | grep -E '^(Pages|Page size)'
  pdftotext -raw "$out/$name.pdf" - | tr -d '[:space:]' | grep -q '30초설명' || exit 1
done
git diff --check 2fea394 HEAD
git diff --exit-code 2fea394 HEAD -- . ':(exclude)docs/education/**'
git diff --exit-code 245a0fd HEAD -- docs/education/academy.js docs/education/rules.js docs/education/lesson.js
git ls-files --stage AGENTS.md
git status --short --branch
```

실측은 별도 승인된 Ubuntu 실습 환경의 일반 사용자 전용이다. 학생이 HTML을 연다고 아래 프로그램이 실행되지는 않는다. 설치, 로그인, 관리자 권한, 실제 설정 변경은 하지 않는다.

```bash
python3 -B docs/education/tests/observe_storage.py
python3 -B docs/education/tests/observe_permissions.py
python3 -B docs/education/tests/observe_processes.py
set -o pipefail
python3 -B docs/education/tests/observe_storage.py | node docs/education/tests/render-check.js
```

- 저장소 확인은 교재 경로가 단일 disk → part에 해당할 때로 한정한다. 대상이 다르면 상태를 변경하지 않고 미실시로 남긴다. 장치명·UUID·경로·fstab 원문을 전달하지 않는다. 스왑과 설정의 단일 항목을 확인하지 못한 경우도 결과 메시지를 따로 읽는다.
- 권한 실습은 임시 디렉터리를 만들고 그 안에서만 생성·모드 변경·동일 소유권 지정·이름 변경·ACL 검사를 수행한다. 프로세스의 umask를 복구하고 임시 폴더 삭제 여부를 검사한다. ACL 도구가 없으면 해당 항목은 NOT RUN이다.
- 소켓 실습은 임시 폴더와 IPv4 루프백의 임의 번호 하나만 사용한다. 외부 프록시와 curl 기본 설정을 건너뛰고 임시 서버의 한 경로에만 GET을 보낸다. 두 소켓 종료와 임시 폴더 정리를 확인한다. 실제 서비스, 방화벽, 외부 위치에 대한 시험을 포함하지 않는다.
- 독립 렌더링은 시험용 브라우저 안에서 정적 모듈을 로컬 파일로만 공급한다. 원래 장치 탭의 읽기 함수를 해당 문서 안에서만 메모리 자료 제공 함수로 교체한다. 실측 분류만 장치 배지에 전달하고 제품 HTTP 요청을 차단한다. 제품 세션의 필터·인증·실시간 조회는 검증하지 않는다.

### 판정 및 브라우저 회귀

| 범위 | 기대와 확인 | 판정 |
|---|---|---|
| 서비스 19건 | L01–L08의 실행·설정 분리, 미확인과 반례, 문항 및 입력 오류, 해설과 복습 | PASS |
| 저장소 10건 | D01–D06, 장치와 파일시스템, 연결 확인 범위, 설정·자동 마운트·스왑, 필드별 대조와 진도 분리 | PASS |
| 사용자와 권한 9건 | P01–P12의 독립 답안표, 오답 재시도, 8진수와 특수 비트, 생성 마스크, 경로·항목·소유권·ACL·Sticky, 관련 없는 입력 제외 | PASS |
| 프로세스·서비스·포트 6건 | T01–T12의 독립 답안표와 오답, 보류, 다섯 근거의 확인·미확인 32조합, 관찰 범위와 응답 의미 | PASS |
| 교재 브라우저 | file 열기, 예상과 키보드, 해설 뒤 연습, 새 조건 통과, 다른 조건 오답 뒤 완료 유지, 재진입과 단원 전환, 외부 요청과 페이지 예외 0건 | PASS |
| HOME 브라우저 | B2·B3 화면 폭 320·390·1024·1366, 세로 스크롤과 가로 넘침 확인, 입력 오류, 상태 전환, 기존 A·B1의 익명 진도 문자열 보존 | PASS |
| 저장 제한 | B2 저장 접근 차단, B3 다른 버전의 기록에서 경고와 창 안 연습, 기존 기록 미덮어쓰기. 설명 입력은 저장 안 함 | PASS |
| 인쇄 | Chromium으로 네 PDF를 각각 A4 한 장으로 생성. 제목과 30초 설명란, 입력한 메모·강사 해설 미포함, 배치 확인 | PASS |
| 범위 점검 | 기준 커밋 대비 변경 경로가 docs/education 안에 한정됨. 기존 서비스 판정·진도 모듈 변화 없음. AGENTS.md는 120000 유지 | PASS |

### 실측과 범위

**B1 · PASS**　16시 43분의 교재 경로에서 findmnt의 장치 번호에 해당하는 파티션을 lsblk로 찾았다. 디스크 PTTYPE은 gpt, 자식의 종류는 part, FSTYPE과 df의 종류는 ext4였다. 당시 du 합계는 184K였으며 문서와 수업이 추가된 17시 14분에는 380K였다. 이 수치를 다른 복제본의 기대값으로 쓰지 않는다. 당시 교재 경로가 속한 마운트의 fstab 대상 조회는 종료값 1로 일치 행을 확인하지 못했다. 별도로 루트(/)를 조회한 결과 ext4 항목에 noauto와 x-systemd.automount가 없었다. 루트 설정의 세 조건과 활성 스왑 한 항목의 종류 file은 LAC 조회 모델과 일치했다.

독립 Chromium 문서에서 `lac/static/js/pages/storage.js`의 장치 행이 표시한 `disk / GPT / part / ext4` 네 배지가 예상과 일치했다. CLI와 제품 조회 모델의 출처는 같은 호스트의 장치 정보이므로 독립 서버 두 곳의 확인으로 해석하지 않는다. 별도 문서의 제한된 렌더링 범위는 앞의 재현 절차와 같다.

**B2 · PASS**　계정 DB와 LAC 사용자 조회의 UID·기본 GID가 일치했다. 이 사용자에 대해 기본 그룹의 명시적 멤버 목록에는 이름이 없었다. 현재 프로세스의 `id -G`와 계정을 지정한 그룹 집합이 달랐다. 이 차이는 관찰 결과이고 원인은 미확인이다. 실제 번호, 계정과 출력 전문은 남기지 않았다.

| 임시 실습 조건 | 확인한 결과 |
|---|---|
| 생성 요청 0777과 0666, umask 027 | 디렉터리 0750, 일반 파일 0640. chown으로 같은 UID와 GID를 지정한 뒤 유지 |
| 부모 0600 | 이름 목록을 읽었고 파일 내용 읽기는 거부됨 |
| 부모 0500, 파일 0640 | 기존 내용 추가 성공, 새 항목 생성 거부 |
| 부모 0700, 파일 0440 | 같은 폴더 안에서 이름 변경과 복귀 성공 |
| 접근 ACL 그룹 rw-, mask r-- | getfacl의 유효 권한은 r--. LAC 상세 모델에서도 확인 |
| 부모 3770 | drwxrws--T. 하위 폴더의 SGID와 부모 GID 일치. 관찰자 유효 GID도 같아 다른 GID의 상속은 검증하지 않음 |

확인한 모드는 stat, ls와 LAC 파일 상세 모델이 일치했다. 0000–7777의 일반 파일과 디렉터리 **8,192개 표기**를 LAC의 문자 변환 함수와 대조했다. 추가로 Python 3 표준 `stat.filemode`에 `S_IFREG` 또는 `S_IFDIR`와 각 모드를 넣어 별도 검산했다. 모두 일치했다. 8,192회 권한 변경이나 실제 접근을 수행한 것으로 세지 않는다.

**B3 · PASS**　16시 58분에 다음 명령으로 기존 유닛 하나를 읽었다. MainPID가 양수일 때만 같은 번호를 ps로 대조했다. 아래의 대상PID는 설명용 자리표시다.

```bash
systemctl show cron.service --no-pager -p Id -p LoadState -p ActiveState -p SubState -p MainPID
ps -p 대상PID -o pid=,stat=,comm=
systemctl show cron.service -p MainPID --value
```

cron.service의 정의는 loaded, 활성 상태는 active/running이었다. ps에서 PID와 명령 cron을 확인했고 STAT는 Ss였다. 재조회한 MainPID가 같았다. 이 유닛에 HTTP 요청을 하지 않았다.

16시 59분과 17시 14분의 **별도 임시 프로그램**에서 ps 대상과 ss 소유 PID, `ops.parse_ss`가 읽은 주소·번호·상태를 비교했다. 같은 번호에 TCP LISTEN과 UDP UNCONN이 있었다. 같은 로컬 GET이 임시 파일 생성 전 404, 생성 후 200을 반환했다. HTTP 서버를 닫은 뒤 UDP만 남았고, UDP도 닫은 뒤에는 두 행 모두 사라졌지만 프로그램의 PID는 계속 확인됐다. 종료 이후 응답 코드는 측정하지 않았다. 실습 종료 시 임시 폴더 삭제를 확인했다.

### 실패와 수정 후 재검증

| 최초 현상 | 처리와 재시험 |
|---|---|
| 0666처럼 앞에 0을 붙인 기본 모드가 세 자리 제한에 걸림 | 3자리와 맨 앞이 0인 4자리 허용. 기본 모드에 특수 비트가 있거나 잘못된 8진수이면 거부. 자동시험과 브라우저 PASS |
| B3 근거 영역과 퀴즈 선택칸의 ID 중복으로 브라우저 FAIL | 영역 ID를 분리하고 실제 퀴즈 생성 후 ID 수 확인. 네 화면 폭과 재진입 PASS |
| 부모 0700인데 기존 파일 신원을 비우면 새 이름 생성과 목록 판단까지 보류 | 동작에 필요한 권한만 평가. Sticky에서 소유자가 필요할 때 판단 보류. 판정·브라우저 회귀 PASS |
| systemd 버스·루프백 소켓·Chromium 통신이 기본 샌드박스에서 BLOCKED | 범위를 제한한 일반 사용자 로컬 실행으로 재시도. 읽기·임시 소켓·브라우저 각각 PASS |
| PDF의 30초 문구 탐색이 레이아웃 공백·줄바꿈으로 한 번 FAIL | 실제 배치를 확인하고 원문 순서와 공백 정리 후 네 장 PASS |

### 남은 한계와 안전 점검

- **PASS**　로컬 비교에서 교재의 사용자 입력은 텍스트나 선택값으로 처리하며 HTML 실행, 외부 전송, LAC API 호출과 셸 실행 경로를 두지 않았다. 오프라인 브라우저 시험에서 교재의 외부 요청은 0건이었다. Git 누적 변경과 민감정보 후보를 검토했다. 로컬 시험용 IPv4 루프백 상수는 고정값이다. 개인 이동 폴더, 원문 프롬프트와 실습 원자료는 추적하지 않는다.
- **NOT RUN**　운영 LAC 로그인과 같은 시점의 실제 GUI 대조, 다른 VM과의 대조, 물리 디스크와 호스트 구성, 실제 MBR·LVM·스왑 파티션, 부팅 후 동작. 현재 실습에서 해당 구성을 확인하지 못했거나 설치·변경이 범위 밖이었다.
- **NOT RUN**　다른 계정에 대한 chown, 사용자·그룹 변경, sudo 실행, SUID·SGID 프로그램 실행, 다른 사용자의 Sticky 삭제·ACL 접근, 실제 외부 접속과 방화벽 통과. 일반 사용자와 임시 실습의 범위를 지켰다.
- **NOT RUN**　학생과 강사의 현장 관찰, 물리 프로젝터·인쇄·스마트폰, 다른 브라우저, 운영판 전체 pytest와 보안 재평가. 이 기록은 교육 자료의 검증이다.
- **N/A**　다른 운영체제의 셸 절차, 제품 버전 발행, 원격 배포와 외부 성적 수집. 위 범위 안에서 해결되지 않은 FAIL 또는 BLOCKED는 없다.
