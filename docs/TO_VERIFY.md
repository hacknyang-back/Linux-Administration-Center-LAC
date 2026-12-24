# 직접 확인할 항목 — v1.2.4 와 발행 전 변경

작성 2026-12-23, 고침 2026-12-25. 확인 예정: 2027년 2~3월, 한 번에.

v1.2.4 는 Ubuntu 22.04.5 가상 머신 한 대에서 설치와 업데이트, root 헬퍼, GPG, 스왑을 실제로 확인했습니다. 이때 "관리 대상 서버"는 같은 머신의 다른 계정이었습니다. 확인한 항목은 표에 날짜를 적었고, 자세한 결과는 [VERIFICATION.md](../VERIFICATION.md) "v1.2.4 release" 에 있습니다. **NOT RUN** 은 아직 실행하지 않은 것이며, 결과를 적기 전에는 통과로 보지 않습니다.

## 발행하지 않은 변경 (2026-12-25 보안 점검과 새 디자인)

Ubuntu 24.04 컨테이너에서 자동 시험만 했습니다. 아래는 모두 **NOT RUN** 입니다. 발행 전에 N1~N6 을 먼저 하는 것이 좋습니다.

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| N1 | 22.04 에서 v1.2.4 를 이 변경으로 바꾸고 `sudo bash scripts/setup-privileged.sh`, `./run.sh status` | 관리자와 서버가 남고 헬퍼가 `'current': True` | NOT RUN |
| N2 | N1 을 할 때 브라우저에 LAC 탭을 열어 두고, 바꾼 뒤 그 탭에서 로그인 | "서버에 연결할 수 없습니다" → F5 → 로그인됨. 화면이 깨지지 않음 | NOT RUN |
| N3 | 새 데이터 폴더로 시작해 최초 관리자 만들기 | 코드를 묻고, `./run.sh setup-code` 의 코드로 만들어짐 | NOT RUN |
| N4 | `http://localhost:18710` 으로 열기(전에 그 주소로 디자인을 골라 둔 브라우저에서) | `127.0.0.1` 로 옮겨 가고 디자인·밝기·언어가 같음 | NOT RUN |
| N5 | 다섯 디자인 × 밝기 둘 × 폭 1440·1024·390 에서 대시보드, 권한, 서비스 콘솔, 로그인. 자세한 목록은 [DESIGNS.md](DESIGNS.md) §6 | 겹침, 잘린 글자, 가로 넘침이 없음 | NOT RUN |
| N6 | v1.2.4 에서 Ember, Orbit, 클래식을 골라 둔 브라우저로 업데이트 | 고른 디자인이 그대로 | 저장 값마다 DOM 시험은 PASS, 브라우저로는 NOT RUN |
| N7 | 처음 열기 시간과 유휴 CPU 를 v1.2.4 와 비교([PERFORMANCE.md](PERFORMANCE.md) 의 방법) | 눈에 띄게 느려지지 않음 | NOT RUN |
| N8 | **VM 콘솔을 열어 둔 채** `sudo systemctl stop ufw` 뒤 LAC 에서 UFW 켜기, 확인하지 않고 기다리기 | 2분 뒤 다시 꺼짐. 켜져 있는 UFW 를 다시 켜면 롤백이 걸리지 않음 | NOT RUN |
| N9 | 시험 서버에서 네트워크 설정을 바꾸고 "변경 유지"를 두 번 누르기, 다른 변경은 기다리기 | 유지는 유지로, 되돌림은 한 번만 | NOT RUN |
| N10 | 시험 서버의 crontab, at 작업, 설정 파일 편집, Tomcat `.war` 배포, NFS·Samba 공유 추가 | 전과 같은 결과 | 시험용 SSH 서버로 crontab·at 은 PASS, 다른 컴퓨터로는 NOT RUN |
| N11 | USB 디스크나 시험 디스크 마운트, 부팅 때 마운트로 등록 | `findmnt` 에 `nosuid,nodev`. "허용"을 켜면 없음 | NOT RUN |
| N12 | 패키지 제거 화면에서 `openssh-client` | `openssh-server` 가 함께 지워진다고 알리고 이름 입력을 요구(**실행하지 않고 닫기**) | NOT RUN |

## 준비

- Ubuntu 22.04 VM 2대: LAC 를 설치할 관리 서버, LAC 에 등록할 시험 서버(아래의 `서버이름`). **두 대 모두 스냅샷을 먼저 찍습니다.**
- 관리 서버의 LAC 폴더에서 `./install.sh --with-tests --with-ansible`, 이어서 `sudo bash scripts/setup-privileged.sh`
- `verify_*.py` 는 실제로 설정을 바꿉니다. 시험용 VM 에서만 실행합니다.

## 컨테이너에서 실패한 시험 6개

systemd 가 없는 Ubuntu 24.04 컨테이너에서는 v1.2.3 과 v1.2.4 가 똑같이 실패합니다. 22.04 가상 머신에서는 다음과 같습니다.

| 시험 | 컨테이너에서 실패한 이유 | 22.04 결과 (2026-12-23) |
|---|---|---|
| `test_discovery.py::test_api_local_has_manager_and_node` | systemd 없음 | PASS |
| `test_editor.py::test_service_check_is_offered_only_where_it_parses_the_file` | systemd 없음 | PASS |
| `test_fleet.py::test_fleet_over_real_ssh` | systemd 없음 | PASS |
| `test_remote.py::test_remote_flow_over_real_ssh` | 서비스 재시작 단계에서 systemd 없음 | PASS |
| `test_archive.py::test_create_and_roundtrip[zip]` | Ubuntu 24.04 의 `zip` 이 한글 이름을 UTF-8 표시 없이 저장 | PASS |
| `test_infra_api.py::test_dns_and_dhcp_routes_over_real_ssh` | BIND 가 설치되어 있음(없는 컴퓨터를 가정한 시험) | PASS |

## 자동 검사

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q` | 실패 0. MariaDB 가 없으면 1개 건너뜀 | 2026-12-23: 777 통과, 6 실패, 9 건너뜀(MariaDB 1, Node 7, 암호 없는 sudo 계정 1). 6개는 시험 자체의 문제와 환경 때문이었고, 고친 뒤 그 6개만 다시 돌려 PASS. 한 번에 실패 0 으로 끝난 실행은 NOT RUN |
| 2 | `.venv/bin/python scripts/verify_privileged.py` | `FAIL` 줄이 없음(컨테이너에서는 storage 9개가 `parted`·블록 장치가 없어 실패) | NOT RUN |
| 3 | `.venv/bin/python scripts/verify_remote.py 서버이름` | 실패 없이 끝남 | NOT RUN |
| 4 | `scripts/e2e_ui.py`, `e2e_fleet.py`, `e2e_consoles.py`, `ui_audit.py` (사용법은 각 파일 첫머리) | 실패 없이 끝남 | NOT RUN |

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
| D | 새 VM 에서 README 의 설치 명령 전체, 이어서 관리자 만들기(`./install.sh --with-ansible --service` 포함) | 서비스가 시작되고 `./run.sh status` 가 정상. 새 설치에서는 업데이트 안내가 나오지 않음 | 2026-12-23 v1.2.3 으로 PASS. v1.2.4 는 NOT RUN |
| E | `sudo bash scripts/setup-privileged.sh` 뒤 `./run.sh status` | `'installed': True, 'current': True` | 2026-12-23 PASS |
| F | GitHub 에서 직접 받는 `./run.sh update` (`--from` 없이) | C 와 같음 | NOT RUN |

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
