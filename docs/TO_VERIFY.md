# 직접 확인할 항목 — v1.2.3

작성 2026-12-23. 확인 예정: 2027년 2~3월, 한 번에.

v1.2.3 은 v1.2.2 에서 설치 안내만 고친 버전이라 v1.2.2 의 항목이 모두 그대로 남아 있습니다. v1.2.2 의 시험은 systemd 와 브라우저가 없는 Ubuntu 24.04 컨테이너에서 했습니다. 아래는 **실행하지 않았습니다(NOT RUN)**. 결과를 적기 전에는 통과로 보지 않습니다. 실행한 것의 결과는 [VERIFICATION.md](../VERIFICATION.md) "v1.2.2 release" 에 있습니다.

## 준비

- Ubuntu 22.04 VM 2대: LAC 를 설치할 관리 서버, LAC 에 등록할 시험 서버(아래의 `서버이름`). **두 대 모두 스냅샷을 먼저 찍습니다.**
- 관리 서버의 LAC 폴더에서 `./install.sh --with-tests --with-ansible`, 이어서 `sudo bash scripts/setup-privileged.sh`
- `verify_*.py` 는 실제로 설정을 바꿉니다. 시험용 VM 에서만 실행합니다.

## 컨테이너에서 실패한 시험 5개

v1.2.1 과 v1.2.2 에서 똑같이 실패했습니다. 환경 때문으로 보지만 22.04 에서 통과하는 것을 봐야 확정됩니다.

| 시험 | 컨테이너에서 실패한 이유 | 22.04 결과 |
|---|---|---|
| `test_discovery.py::test_api_local_has_manager_and_node` | systemd 없음 | NOT RUN |
| `test_editor.py::test_service_check_is_offered_only_where_it_parses_the_file` | systemd 없음 | NOT RUN |
| `test_fleet.py::test_fleet_over_real_ssh` | systemd 없음 | NOT RUN |
| `test_remote.py::test_remote_flow_over_real_ssh` | 서비스 재시작 단계에서 systemd 없음 | NOT RUN |
| `test_archive.py::test_create_and_roundtrip[zip]` | Ubuntu 24.04 의 `zip` 이 한글 이름을 UTF-8 표시 없이 저장 | NOT RUN |

## 자동 검사

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q` | 실패 0. MariaDB 가 없으면 1개 건너뜀 | NOT RUN |
| 2 | `.venv/bin/python scripts/verify_privileged.py` | `FAIL` 줄이 없음(컨테이너에서는 storage 9개가 `parted`·블록 장치가 없어 실패) | NOT RUN |
| 3 | `.venv/bin/python scripts/verify_remote.py 서버이름` | 실패 없이 끝남 | NOT RUN |
| 4 | `scripts/e2e_ui.py`, `e2e_fleet.py`, `e2e_consoles.py`, `ui_audit.py` (사용법은 각 파일 첫머리) | 실패 없이 끝남 | NOT RUN |

## v1.2.3 설치 안내와 설치·업데이트

v1.2.3 을 만든 컴퓨터에서는 `run.sh update`, `--service`, root 헬퍼 설치를 일부러 실행하지 않았습니다. 버전마다 스냅샷으로 되돌린 VM 에서 합니다.

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| A | v1.1.0 설치본(포트 8000, 관리자 있음)에서 `LAC_PORT=18710 ./run.sh update` | 최신 릴리스가 설치되고, 설치 중 안내의 두 명령이 모두 그 버전을 말함. 18710 에서 응답하고 관리자가 남음 | NOT RUN |
| B | v1.2.0 설치본에서 `./run.sh update` | 같음. 헬퍼 재설치 명령이 나옴 | NOT RUN |
| C | v1.2.2 설치본(헬퍼 설치됨)에서 `./run.sh update` | 새 버전으로 바뀌고 헬퍼 재설치 안내가 **나오지 않음**. root 작업이 바로 됨 | NOT RUN |
| D | 새 VM 에서 README 의 설치 명령 전체(`./install.sh --with-ansible --service` 포함) | 서비스가 시작되고 `./run.sh status` 가 정상. 새 설치에서는 업데이트 안내가 나오지 않음 | NOT RUN |
| E | `sudo bash scripts/setup-privileged.sh` 뒤 `./run.sh status` | `'installed': True, 'current': True` | NOT RUN |

## v1.2.2 에서 바뀐 것

| # | 할 일 | 나와야 하는 것 | 결과 |
|---|---|---|---|
| 5 | v1.2.1 설치본에서 `./run.sh update` | 새 버전으로 바뀌고 헬퍼 재설치 명령이 나옴. 재설치 전에는 root 작업이 거부되고, 재설치 뒤에는 됨 | NOT RUN |
| 6 | 서버 화면에서 호스트 키 다시 스캔 | 지문이 하나만 나오고 대상 서버의 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` 와 같음 | NOT RUN |
| 7 | `.venv/bin/python scripts/verify_dns.py 서버이름` | 실패 없이 끝남 | NOT RUN |
| 8 | `.venv/bin/python scripts/verify_swap.py 서버이름` | 실패 없이 끝나고 스왑 파일 권한이 600 | NOT RUN |
| 9 | `.venv/bin/python scripts/verify_gpg.py 서버이름` | 실패 없이 끝나고 대상 폴더에 `.lac-tmp.tar` 로 끝나는 파일이 없음 | NOT RUN |
| 10 | **VM 콘솔을 열어 둔 채** UFW 를 켜고, `allow 22/tcp` 가 있을 때 LAC 에서 `deny 22/tcp` 추가 | 거부되고 `sudo ufw show added` 에 `allow 22/tcp` 가 남음 | NOT RUN |
| 11 | `.venv/bin/python scripts/verify_mariadb.py 서버이름` 뒤, 이름에 `_` 가 있는 DB 의 권한을 주고 회수 | 목록에 이름이 그대로 보이고 회수됨 | NOT RUN |
| 12 | 링크 파일의 권한 바꾸기 | 실제 경로가 나오고 확인을 한 번 더 받음 | NOT RUN |
| 13 | `.venv/bin/python scripts/verify_data.py 서버이름` | 실패 없이 끝나고 백업 파일 권한이 600 | NOT RUN |
| 14 | 로그 화면과 프로세스 화면 열기 | 오류 없이 나옴 | NOT RUN |
| 15 | `./run.sh restart` 뒤 열어 둔 화면 쓰기 | 다시 로그인해야 함 | NOT RUN |
| 16 | 패키지 설치에 `bc-` 입력 | 거부됨 | NOT RUN |
| 17 | 여러 서버 작업을 미리 본 뒤 값 바꾸기 | 실행 단추가 꺼지고 다시 미리 봐야 함 | NOT RUN |
| 18 | 재부팅 | LAC 가 저절로 시작되고(`enable-linger` 를 한 경우) 헬퍼가 "일치" 로 나옴 | NOT RUN |
