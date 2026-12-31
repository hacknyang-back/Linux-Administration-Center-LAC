# Prompt Academy 검증 기록

2026-12-31 KST · SCHOOL · 운영판 기준 `2fea394` / v1.3.1. 교육 자료에 한정한다. PASS는 직접 통과, FAIL은 기대와 불일치, NOT RUN은 실행하지 않음, BLOCKED는 시도했으나 차단, N/A는 해당하지 않음을 뜻한다. 기존 제품의 시험 수와 보안 평가를 여기에 더하지 않는다.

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

## 저장소 과제와 최종 회귀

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
