# HackNyang LAC Prompt Academy 인계

2026-12-31 23시 14분 KST · HOME B4-1 · VMware Ubuntu 22.04.5 LTS · 교육 전용 로컬 작업

| 구분 | 값 |
|---|---|
| 제품 | Linux Administration Center (LAC) · Prompt |
| 동결 기준 | v1.3.1 · `2fea3941454dc90d654022511119abbcc6883e56e148bad4e81199602f411d0d` |
| 브랜치 | `edu/lac-prompt-academy` |
| 인수한 SCHOOL A | 사용자 완료 승인 · `245a0fdbb7001e66b57179bed0fc9d5386f57ecded1c08199056962220f12fc4` |
| B3 인계 | `2d3457c44d4d74dc1dd5536fe4a83bc05f9c93655944f2bbb1f582e7739ab635` · 직전 구현 `0cab966`, 검증 기록 `2a66301` |
| HOME 재검증 | `79b27a57c69390df69e928152662a1e9067b15a609f187f58940e6b8a1becf00` · 기존 44건 |
| B4-1 구현 | `e7cc811ba63e6744e04dcda0195669d61132f1a3576a72aca3aae3f5bdf1fbd0` · 인터페이스와 주소, 학생·강사 화면과 검증 도구 |
| 단계 | A·B1·B2·B3 유지, B4-1 구현 및 교재 회귀 완료. B4-2부터 미착수 |
| 최종 HEAD | 이 문서를 포함한 커밋은 구현 뒤에 있다. 현재 교육 브랜치에서 `git rev-parse HEAD`로 확인한다. |

**이번 작업은 로컬 커밋에서 멈췄다.** 기존 폴더에서 `git status --short --branch`, `git log -4 --oneline`, `git merge-base --is-ancestor e7cc811 HEAD`를 확인한다. 마지막 명령이 성공하면 구현 이력이 있다. 없으면 다른 복제본인지 먼저 확인한다. 원격에만 의존해 새로 복제하거나 예전 이동본을 열면 B4-1이 누락될 수 있다. 로컬의 앞선 이력을 덮어쓰지 않는다.

## 다른 PC에서 받는 방법 · 해당 커밋이 있는 원본에 한함

[오늘의 교육 현황](STATUS.md)과 [후속 순서](ROADMAP.md)를 먼저 확인한다. GitHub 원격의 교육 브랜치와 로컬 HEAD가 일치한 경우 다음 경로로 이어 받는다. 운영 main은 병합하지 않는다.

### GitHub에서 새로 복제

빈 경로를 고르고 Linux 터미널에서 실행한다. 아래 경로가 이미 있으면 기존 폴더를 덮어쓰지 않는다.

```bash
mkdir -p "$HOME/workspace"
git clone --single-branch --branch edu/lac-prompt-academy https://github.com/hacknyang-back/Linux-Administration-Center-LAC.git "$HOME/workspace/LAC-Academy-Home"
cd "$HOME/workspace/LAC-Academy-Home"
```

### 기존 교육 복제본 갱신

기존 복제본의 루트에서 실행한다. 대상 저장소, 브랜치와 작업 트리를 먼저 확인한다. 조건이 맞지 않거나 이력이 갈린 경우 강제 변경하지 않는다.

```bash
git status --short --branch
test "$(git remote get-url origin)" = https://github.com/hacknyang-back/Linux-Administration-Center-LAC.git &&
test "$(git branch --show-current)" = edu/lac-prompt-academy &&
test -z "$(git status --porcelain)" &&
git pull --ff-only origin edu/lac-prompt-academy
```

두 방법 모두 다음 명령으로 원격과 로컬의 해시를 확인한다. 브랜치가 나중에 전진했다면 인계본의 해시와 달라질 수 있으므로 이력을 먼저 비교한다.

```bash
git rev-parse HEAD
git ls-remote --heads origin refs/heads/edu/lac-prompt-academy
```

### 개인 이동본으로 복제

원격을 이용할 수 없을 때 사용할 수 있다. 개인용 원문은 GitHub에 포함하지 않는다. 이동 폴더 전체를 복사한다. Linux에서 그 폴더의 터미널을 열고 `sha256sum -c SHA256SUMS`로 확인한다. 모든 파일이 일치하면 HOME.txt의 안내대로 `bash HOME.txt`를 실행한다. 다른 PC의 새 경로에만 복제한다. 기존 폴더가 있으면 HOME.txt에 다른 경로를 지정한다. 이 저장소는 Git 오브젝트 형식이 SHA-256이므로 지원하는 Git이 필요하다. HEAD는 64자리 전체를 비교한다.

## 처음 1분

[학생 첫 화면](index.html)을 브라우저로 열면 된다. 설치, 빌드, 인터넷, 계정, LAC 서버는 필요 없다. 저장소 루트에서는 `xdg-open docs/education/index.html`로도 연다. 복제본에서 원래 폴더 구조를 유지하면 공식 Prompt 이미지도 함께 보인다.

- **기존 서비스 확인**　예상 선택 → 수업 시작 → 두 값을 바꿔 보기 → 새 조건에서 직접 풀기 → 답 확인 → 30초 설명으로. 함께 보기는 위치 도식이다.
- **[02 저장소](storage.html)**　첫 화면 아래 02 저장소 → 예상 선택 → 수업 시작 → 터미널과 LAC의 장치 배지 → 장치부터 경로까지 따라가기. 교재 연습판에서 현재 마운트 선택을 고정하고 fstab 옵션 선택만 바꾼다. 실제 설정 파일은 수정하지 않는다.
- **[03 사용자와 권한](permissions.html)**　예상 선택 → 수업 시작 → 권한 실험실 → 장애 진단. 기존 내용에 추가를 새 파일 만들기로 바꾸고 부모 모드를 확인한다.
- **[04 프로세스·서비스·포트](processes.html)**　예상 선택 → 수업 시작 → 변화 따라가기. 같은 PID의 두 응답과 소켓 종료 뒤 상태를 대조하고 근거 구분에서 로컬 성공을 선택한다.
- **[05 인터페이스와 주소](network.html)**　예상 선택 → 직접 관찰 또는 lo 실측 기록 → 원리 비교. ③과 ④에서 IPv4를 눌러 명령 필드와 카드를 함께 본다. 출처와 시각에서 실시간 토폴로지의 캐시 사례를 푼다.

각 단원에서 독립 퀴즈와 30초 설명을 이어 간다. 해설을 본 문제와 첫 오답은 복습이 된다. 다른 조건에서 첫 시도가 모두 맞아야 해당 단원의 개념 확인을 받는다. 기존 완료는 복습 오답으로 사라지지 않는다. 학생 창의 인쇄는 비어 있는 A4 관찰지이고 [강사용 안내](teacher.html)는 별도 창이다.

## 가장 짧은 개발 회귀

저장소 루트에서 아래를 실행한다. 이번에 확인한 Node.js는 26.15.1이다. 판정 시험은 추가 패키지가 필요 없다.

```bash
git status --short --branch
git rev-parse HEAD
git log -9 --oneline
git diff --name-only 2fea394 HEAD
git diff --check 2fea394 HEAD
git diff --exit-code 2fea394 HEAD -- . ':(exclude)docs/education/**'
git ls-files --stage AGENTS.md
node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js
```

교육 자료 밖의 diff는 비어 있고 AGENTS.md는 120000이어야 한다. 가장 짧게 한 단원만 확인하려면 `node docs/education/tests/network.test.js`를 사용한다. Playwright와 Chromium이 준비된 PC에서는 다음도 실행한다. 결과 파일이 필요하면 세 번 모두 같은 새 임시 폴더를 인수로 준다.

```bash
node docs/education/tests/browser.js
node docs/education/tests/home-browser.js
node docs/education/tests/network-browser.js
```

이번 회귀는 **51건 PASS**다. 서비스 19건, 저장소 10건, 사용자와 권한 9건, 프로세스·서비스·포트 6건, 인터페이스와 주소 7건이다. 브라우저 세 경로와 다섯 가지 A4 출력, 실측, 독립 렌더링은 이 합계와 별개다. 관련 도구, 실행 전제와 실패 후 재시험을 [검증 기록](VERIFICATION.md)에 남겼다. 제품 전체 pytest나 운영판 보안 상태를 이 결과로 갱신하지 않는다.

## 변경 파일과 결정

변경은 모두 `docs/education/`에 있다. 운영판과 root helper, 공유 디자인 시스템과 설치·인증 경로는 그대로 두었다. 교재는 로컬 HTML과 일반 스크립트로 열리며 실측을 자동 실행하지 않는다.

| 구분 | 이번에 이어 볼 파일과 이유 |
|---|---|
| 기존 서비스 | `index.html` 하단에 후속 수업을 연결했다. `lesson.js`, `rules.js`, `reboot.svg`를 유지했다. |
| 저장소 | `storage.html`, `storage.js`, `storage-rules.js`에서 장치 계층과 실측 근거, 여섯 항목 대조와 설정 연습을 확장했다. |
| 사용자와 권한 | `permissions.html`, `permissions.js`, `permission-rules.js`에서 신원, 모드, 생성 제한, 특수 비트, ACL과 실패한 동작을 구분한다. |
| 프로세스·서비스·포트 | `processes.html`, `processes.js`, `process-rules.js`에 네 시점의 실측과 다섯 근거의 독립 판단을 넣었다. |
| 인터페이스와 주소 | `network.html`, `network.js`, `network-rules.js`에 직접 관찰표, 실측과 연습, 대응 값 강조, 출처·시점 확인, 독립 평가와 인쇄를 넣었다. `lac.network.interfaces.v1` 키를 따로 쓴다. |
| 공통 | `academy.js`의 기존 키와 형식을 보존했다. `workbook.js`가 수동 관찰표와 연습을, `cases.js`가 B2·B3·B4-1 수업 흐름과 문항 검사를, `lesson.css`가 화면과 인쇄를 담당한다. |
| 시험 | `tests/*.test.js` 다섯 파일, `browser.js`, `home-browser.js`, `network-browser.js`가 교재 회귀다. `observe_storage.py`, `observe_permissions.py`, `observe_processes.py`, `observe_network.py`와 `render-check.js`는 Ubuntu에서 선택 실행하는 별도 검증이다. |
| 안내 | `teacher.html`, [강사 안내서](INSTRUCTOR_GUIDE.md), [시작 안내](README.md), [교육과정과 연결표](CURRICULUM.md), [검증 기록](VERIFICATION.md), 이 문서에 시작 절차와 한계가 있다. |

구현 이력은 B1 `d79daa3`, B2 `62cac4f`, B3 `9251918`, 조회·표시 대조 `5381747`, 권한 진단 수정 `0cab966`, B4-1 `e7cc811` 순서다. 문서와 시험 기록은 별도 커밋이다. 독립 문제는 A 12개, B1 6개, B2·B3·B4-1 각각 12개다. 학생 입력은 화면에서 비교하고 실제 서버의 증거로 인증하지 않는다.

## 남은 한계와 재현 조건

- 브라우저가 저장을 막거나 다른 버전의 자료가 있으면 경고 후 현재 창에서만 진도를 이어 간다. 다른 PC·경로에서는 기록이 이어지지 않을 수 있다. 같은 프로필과 경로를 공유하는 학생은 이전 익명 기록이 보일 수 있다. 기존 기록을 초기화하지 않는다.
- 처음 보는 조건을 모두 소진하면 이후에는 복습만 가능하다. 오답·해설을 본 문항을 다시 독립 확인으로 쓰지 않는다. 조건을 추가할 때는 근거·판정 규칙·독립 기대값을 함께 점검한다.
- 이번 Ubuntu의 셸과 계정 DB에서 읽은 그룹 집합이 달랐다. 원인은 미확인이다. 교재 경로와 루트의 마운트가 다르게 보일 수 있어 설정을 서로 대신하지 않는다. 임시 HTTP 프로그램과 cron.service 기록도 분리한다.
- 실제 LAC 조회 코드와 장치 탭의 네 배지, 권한 변환 함수를 따로 확인했다. **운영 GUI 로그인 후 동시 대조, 실제 학생·강사 관찰, 물리 프로젝터와 인쇄, 다른 서버와 외부 접근은 NOT RUN**이다. 이 환경에 없거나 변경이 필요한 MBR·LVM·스왑 파티션, 타 계정 권한과 sudo 실행 등도 검증 기록의 미실시 범위를 따른다.
- B4-1에서 명령 네 가지의 실제 관찰 대상은 lo였다. 유선 네 가지 상태와 캐시 문제는 수업용 조건이다. 물리 케이블, 운영 서비스, 설정에 손대지 않는다. `render-check.js --network`는 수업용 값으로 제품 카드 코드만 확인한다.

## 다음 PC에서 먼저 할 세 가지

1. 원격 또는 이동본의 해시, HEAD와 브랜치, 작업 트리를 확인하고 위 판정 회귀와 브라우저 시험을 실행한다. 새로 드러난 실패를 먼저 다룬다.
2. 승인된 실습 환경이 준비되어 있으면 같은 서버·같은 시점에서 실제 터미널과 LAC를 대조하고 현장 관찰 여부를 별도로 남긴다. 없으면 NOT RUN을 유지한다. 계정·주소·경로·원문은 수집하지 않는다.
3. 다섯 수업의 진도를 보호하고 B4-1에서 정지한다. 이후 순서는 [로드맵](ROADMAP.md)에만 기록한다. 경로 선택과 이름 해석은 미구현 상태다.

## 집에서 Codex에 입력할 첫 지시

> HOME 모드로 교육 브랜치만 확인해. 현재 저장소 코드와 최신 인계·현황·로드맵·검증 기록을 기준으로 로컬 B4-1 구현을 확인해. 기존 44건과 B4-1 7건, 가능한 브라우저 세 경로를 검증해. 실측과 수업용 조건을 구분하고 미확인은 NOT RUN으로 남겨. 운영판과 실제 설정, 다섯 단원의 진도를 보호해. 다음 단원 개발은 시작하지 마.

이번 범위는 로컬 커밋까지다. Push, 병합, 이력 재작성, 태그, 릴리스와 배포는 진행하지 않는다. 운영판 통합, 실제 계정·정책·데이터 변경, VMware 설정 변경, 다른 제품 작업과 원격 실행은 승인되지 않았다. 개인 이동본과 비공개 자료를 저장소에 넣지 않는다.
