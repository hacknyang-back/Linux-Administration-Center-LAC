# 직접 확인할 항목 — v1.3.0 과 그 전 버전

작성 2026-12-23, 고침 2026-12-25. 확인 예정: 2027년 2~3월, 한 번에.

v1.3.0 은 Ubuntu 22.04.5 가상 머신 한 대와 Ubuntu 22.04 개발 VM 의 실제 브라우저(Chromium)에서 확인했습니다. 이때 "관리 대상 서버"는 같은 가상 머신의 다른 계정이었습니다. 확인한 항목은 표에 날짜를 적었고, 자세한 결과는 [VERIFICATION.md](../VERIFICATION.md) "v1.3.0 release" 에 있습니다. **NOT RUN** 은 아직 실행하지 않은 것이며, 결과를 적기 전에는 통과로 보지 않습니다.

## v1.3.1 에서 바뀐 것

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| M1 | v1.3.0 을 v1.3.1 로 업데이트하고 `./run.sh status` | 관리자와 설정이 남고, 헬퍼를 다시 설치하지 않아도 `'current': True` | PASS (2026-12-26, 22.04.5 가상 머신, 발행 전 파일을 `--from` 으로 받음). GitHub 에서 바로 받은 결과는 릴리스 글에 적음 |
| M2 | 브라우저에서 로그인 화면, 대시보드, 메뉴, 탭 아이콘 보기 | 초록 고글의 새 고양이. 옛 얼굴이 없음 | PASS (컨테이너의 LAC, 그리고 업데이트한 가상 머신의 LAC: 다섯 디자인 × 밝기 둘 × 폭 1440·390, Chromium). Firefox 와 창이 있는 브라우저의 탭 아이콘은 NOT RUN |

## v1.3.0 에서 바뀐 것

| # | 할 일 | 나와야 하는 것 | 결과 (2026-12-25) |
|---|---|---|---|
| N1 | 22.04 에서 v1.2.4 를 v1.3.0 으로 바꾸고 `sudo bash scripts/setup-privileged.sh`, `./run.sh status` | 관리자와 서버가 남고 헬퍼가 `'current': True` | PASS (22.04.5 가상 머신) |
| N2 | N1 을 할 때 브라우저에 LAC 탭을 열어 두고, 바꾼 뒤 그 탭에서 로그인 | "서버에 연결할 수 없습니다" → F5 → 로그인됨. 화면이 깨지지 않음 | PASS (탭 5개) |
| N3 | 새 데이터 폴더로 시작해 최초 관리자 만들기 | 코드를 묻고, `./run.sh setup-code` 의 코드로 만들어짐 | PASS (틀린 코드는 거부) |
| N4 | `http://localhost:18710` 으로 열기(전에 그 주소로 디자인을 골라 둔 브라우저에서) | `127.0.0.1` 로 옮겨 가고 디자인·밝기·언어가 같음 | PASS |
| N5 | 다섯 디자인 × 밝기 둘 × 폭 1440·1024·390 에서 모든 화면과 로그인. 자세한 목록은 [DESIGNS.md](DESIGNS.md) §6 | 겹침, 잘린 글자, 가로 넘침이 없음 | PASS: 화면 1,640개에서 겹침, 잘린 글자, 가로 넘침, 스크립트 오류 0. 열이 많은 표는 자기 틀 안에서 옆으로 밀어 봄. 로그인은 따로 확인. Chromium 만, Firefox 는 NOT RUN |
| N6 | v1.2.4 에서 Ember, Orbit, 클래식을 골라 둔 브라우저로 업데이트 | 고른 디자인이 그대로 | PASS |
| N7 | 처음 열기 시간과 유휴 CPU 를 v1.2.4 와 비교([PERFORMANCE.md](PERFORMANCE.md) 의 방법) | 눈에 띄게 느려지지 않음 | PASS: 차이가 오차 안. 받는 양만 21~27 KB 늘어남([PERFORMANCE.md](PERFORMANCE.md) §9) |
| N8 | **VM 콘솔을 열어 둔 채** UFW 켜기, UFW·nft 규칙 지우기를 하고 확인하지 않고 기다리기. 기다리는 동안 터미널에서 다른 규칙 바꾸기 | 60초 뒤 전의 상태로 돌아옴(규칙 파일, 커널의 규칙, 부팅 설정). 켜져 있는 UFW 를 다시 켜면 롤백이 걸리지 않음. 다른 곳에서 바뀌었으면 덮어쓰지 않고 알림 | PASS (22.04.5 가상 머신: LAC 를 설치한 컴퓨터, 같은 머신의 다른 계정을 서버로). 다른 컴퓨터로는 NOT RUN |
| N9 | 시험 서버에서 네트워크 설정을 바꾸고 "변경 유지"를 두 번 누르기, 다른 변경은 기다리기 | 유지는 유지로, 되돌림은 한 번만 | PASS (시험용 dummy 장치). 다른 컴퓨터로는 NOT RUN |
| N10 | 시험 서버의 crontab, at 작업, 설정 파일 편집, Tomcat `.war` 배포, NFS·Samba 공유 추가 | 전과 같은 결과 | crontab, at, NFS·Samba 공유는 PASS(같은 머신의 다른 계정). 편집기는 열기만 확인. Tomcat 과 다른 컴퓨터로는 NOT RUN |
| N11 | USB 디스크나 시험 디스크 마운트, 부팅 때 마운트로 등록 | `findmnt` 에 `nosuid,nodev`. "허용"을 켜면 없음 | PASS (가상 디스크). USB 디스크로는 NOT RUN |
| N12 | 패키지 제거 화면에서 `openssh-client` | `openssh-server` 가 함께 지워진다고 알리고 이름 입력을 요구(**실행하지 않고 닫기**) | PASS |
| N13 | 롤백을 기다리는 동안 LAC 강제 종료(`kill -9`) | 그래도 전의 상태로 돌아옴 | PASS: 서비스가 LAC 를 다시 띄운 경우, 아무도 다시 띄우지 않은 경우, 서버의 변경을 막 시작한 때 |
| N14 | 서버의 롤백 타이머가 기다리는 동안 그 서버 재부팅 | LAC 가 "되돌림"이 아니라 "알 수 없음"이라고 함 | 자동 시험만 PASS. 실제 재부팅은 NOT RUN |

## 준비

- Ubuntu 22.04 VM 2대: LAC 를 설치할 관리 서버, LAC 에 등록할 시험 서버(아래의 `서버이름`). **두 대 모두 스냅샷을 먼저 찍습니다.**
- 관리 서버의 LAC 폴더에서 `./install.sh --with-tests --with-ansible`, 이어서 `sudo bash scripts/setup-privileged.sh`
- `verify_*.py` 는 실제로 설정을 바꿉니다. 시험용 VM 에서만 실행합니다.

## 컨테이너에서 실패한 시험 6개

v1.2.3, v1.2.4 와 v1.3.0 을 준비하던 컨테이너(Ubuntu 24.04, systemd 없음)에서 똑같이 실패했습니다. 2026-12-25 에 조건을 하나씩만 바꿔 원인을 확인했습니다. 짐작이 틀린 것이 둘 있었습니다.

| 시험 | 실패한 까닭 | 22.04 결과 (2026-12-25) |
|---|---|---|
| `test_discovery.py::test_api_local_has_manager_and_node` | systemd 없음(systemd 만 가리면 22.04 에서도 실패) | PASS |
| `test_editor.py::test_service_check_is_offered_only_where_it_parses_the_file` | 같음 | PASS |
| `test_fleet.py::test_fleet_over_real_ssh` | 같음 | PASS |
| `test_infra_api.py::test_dns_and_dhcp_routes_over_real_ssh` | BIND 가 설치되어 있음(없는 컴퓨터를 가정한 시험) | PASS |
| `test_archive.py::test_create_and_roundtrip[zip]` | `en_US.UTF-8` 로캘이 없음. 24.04 의 `zip` 때문이라고 적었던 것은 틀렸음 | PASS |
| `test_remote.py::test_remote_flow_over_real_ssh` | **환경 문제가 아니었음.** 실행 요청에 본 경고(`seen`)를 보내지 않는 옛 시험이라 systemd 가 있어도 실패. 시험을 고침 | 고친 뒤 PASS |

## 자동 검사

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q` | 실패 0. MariaDB 가 없으면 1개 건너뜀 | 2026-12-23: 777 통과, 6 실패, 9 건너뜀(MariaDB 1, Node 7, 암호 없는 sudo 계정 1). 6개는 시험 자체의 문제와 환경 때문이었고, 고친 뒤 그 6개만 다시 돌려 PASS. 2026-12-25 v1.3.0, 22.04 개발 VM: 한 번에 1,517 통과, **실패 0**, 1 건너뜀(MariaDB). 2026-12-26 v1.3.1, 같은 VM: 1,466 통과, 실패 0, 52 건너뜀. 그 가운데 51개는 Node 부품(`jsdom`, `tools/codemirror`)이 없어서였고, 받은 뒤 따로 돌려 모두 PASS |
| 2 | `.venv/bin/python scripts/verify_privileged.py` | `FAIL` 줄이 없음(컨테이너에서는 storage 9개가 `parted`·블록 장치가 없어 실패) | NOT RUN |
| 3 | `.venv/bin/python scripts/verify_remote.py 서버이름` | 실패 없이 끝남 | NOT RUN |
| 4 | `scripts/e2e_ui.py`, `e2e_fleet.py`, `e2e_consoles.py`, `ui_audit.py` (사용법은 각 파일 첫머리) | 실패 없이 끝남 | `ui_audit.py` 는 2026-12-25 에 실행(N5). `e2e_*.py` 는 NOT RUN |

## v1.2.4 에서 바뀐 것

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| 19 | 다른 컴퓨터(시험 서버)를 등록하고 `.venv/bin/python scripts/verify_gpg.py 서버이름` | 18/18, 만든 파일의 소유자가 SSH 계정 | 2026-12-23 같은 머신의 다른 계정으로 PASS(18/18). 다른 컴퓨터로는 NOT RUN |
| 20 | 브라우저에서 원격 서버의 폴더를 암호화하고 복호화 | 결과가 전과 같고, 결과 폴더에 `.lac-` 로 시작하는 폴더가 남지 않음 | NOT RUN |
| 21 | `/var/tmp` 에 스왑 파일 만들기, 이어서 `/lac-test-swap` 만들기 | 앞은 이유와 함께 거부, 뒤는 만들어짐. 시험 뒤 끄고 지움 | 2026-12-23 API 로 PASS(누구나 쓰는 폴더와 그룹 폴더는 거부). 화면으로는 NOT RUN |
| 22 | 실제 서비스가 있는 서버에서 nginx, Apache, DHCP, DNS, NFS, 방화벽, 타이머, cron, 서비스 관계도 화면 열기 | v1.2.3 과 같은 내용 | 2026-12-23 컨테이너에서 실제 설정 파일로 자료 비교 PASS. 화면으로는 NOT RUN |
| 23 | 로그 화면에서 5,000줄 보기, `/usr/bin` 폴더 열기, 큰 백업(파일 10만 개 이상)의 목록 보기 | 전처럼 나옴. "응답이 너무 큼"이 나오면 안 됨 | NOT RUN |

## 설치와 업데이트

버전마다 스냅샷으로 되돌린 VM 에서 합니다.

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| A | v1.1.0 설치본(포트 8000, 관리자 있음)에서 `LAC_PORT=18710 ./run.sh update` | 최신 릴리스가 설치되고 18710 에서 응답하며 관리자가 남음. 헬퍼 재설치 명령이 나옴 | 2026-12-23 PASS (발행 전 파일을 `--from` 으로 받음) |
| B | v1.2.0 설치본에서 `./run.sh update` | 같음(포트는 그대로) | NOT RUN |
| C | v1.2.3 설치본(헬퍼 설치됨)에서 `./run.sh update` | 새 버전으로 바뀌고 헬퍼 재설치 명령이 나옴. 재설치 전에는 root 작업이 거부되고, 재설치 뒤에는 됨 | 2026-12-23 PASS (발행 전 파일을 `--from` 으로 받음) |
| D | 새 VM 에서 README 의 설치 명령 전체, 이어서 관리자 만들기(`./install.sh --with-ansible --service` 포함) | 서비스가 시작되고 `./run.sh status` 가 정상. 새 설치에서는 업데이트 안내가 나오지 않음 | 2026-12-23 v1.2.3 으로 PASS. v1.3.0 은 NOT RUN(발행 전). 공개 파일로 한 결과는 릴리스 글에 적음 |
| E | `sudo bash scripts/setup-privileged.sh` 뒤 `./run.sh status` | `'installed': True, 'current': True` | 2026-12-23 PASS, v1.3.0 은 2026-12-25 PASS |
| F | GitHub 에서 직접 받는 `./run.sh update` (`--from` 없이) | C 와 같음 | NOT RUN(발행 전). 결과는 릴리스 글에 적음 |

## v1.2.2 에서 바뀐 것

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| 5 | v1.2.1 설치본에서 `./run.sh update` | 새 버전으로 바뀌고 헬퍼 재설치 명령이 나옴. 재설치 전에는 root 작업이 거부되고, 재설치 뒤에는 됨 | NOT RUN |
| 6 | 서버 화면에서 호스트 키 다시 스캔 | 지문이 하나만 나오고 대상 서버의 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` 와 같음 | NOT RUN |
| 7 | `.venv/bin/python scripts/verify_dns.py 서버이름` | 실패 없이 끝남 | NOT RUN |
| 8 | `.venv/bin/python scripts/verify_swap.py 서버이름` | 실패 없이 끝나고 스왑 파일 권한이 600 | 2026-12-23 PASS(23/23, 같은 머신의 다른 계정) |
| 9 | `.venv/bin/python scripts/verify_gpg.py 서버이름` | 실패 없이 끝나고 대상 폴더에 `.lac-tmp.tar` 로 끝나는 파일이 없음 | 2026-12-23 PASS (같은 머신의 다른 계정) |
| 10 | **VM 콘솔을 열어 둔 채** UFW 를 켜고, `allow 22/tcp` 가 있을 때 LAC 에서 `deny 22/tcp` 추가 | 거부되고 `sudo ufw show added` 에 `allow 22/tcp` 가 남음 | NOT RUN |
| 11 | `.venv/bin/python scripts/verify_mariadb.py 서버이름` 뒤, 이름에 `_` 가 있는 DB 의 권한을 주고 회수 | 목록에 이름이 그대로 보이고 회수됨 | NOT RUN |
| 12 | 링크 파일의 권한 바꾸기 | 실제 경로가 나오고 확인을 한 번 더 받음 | NOT RUN |
| 13 | `.venv/bin/python scripts/verify_data.py 서버이름` | 실패 없이 끝나고 백업 파일 권한이 600 | NOT RUN |
| 14 | 로그 화면과 프로세스 화면 열기 | 오류 없이 나옴 | NOT RUN |
| 15 | `./run.sh restart` 뒤 열어 둔 화면 쓰기 | 다시 로그인해야 함 | NOT RUN |
| 16 | 패키지 설치에 `bc-` 입력 | 거부됨 | NOT RUN |
| 17 | 여러 서버 작업을 미리 본 뒤 값 바꾸기 | 실행 단추가 꺼지고 다시 미리 봐야 함 | NOT RUN |
| 18 | 재부팅 | LAC 가 저절로 시작되고(`enable-linger` 를 한 경우) 헬퍼가 "일치" 로 나옴 | 2026-12-23 PASS |
