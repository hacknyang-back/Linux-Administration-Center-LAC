# 설치 (Installation)

대상: LAC 를 **관리 서버(Manager)** 한 대에 새로 설치하는 사람. 관리 대상 서버에는 LAC 를 설치하지 않습니다(아래 7절).

순서는 [README](../README.md#설치) 와 같습니다: 받기와 확인(2) → 설치(3) → root 헬퍼(4) → 부팅 때 자동 시작과 상태 확인(5) → 관리자 만들기(6). 명령은 위에서부터 그대로 이어서 실행합니다.

## 1. 요구 사항

| 항목 | 조건 |
|---|---|
| 운영체제 | **Ubuntu 22.04 LTS, x86_64** (공식 지원·검증). Desktop/Server 모두 가능. 그 외는 설치 스크립트가 중단하며 `--unsupported-os` 로만 진행(미검증) |
| 계정 | sudo 가 가능한 **일반 사용자**. LAC 는 이 계정으로 실행되며 root 로 실행하면 거부합니다 |
| Python | 3.10 (Ubuntu 22.04 기본). 가상환경 모듈 `python3-venv` 가 없으면 설치 스크립트가 sudo apt 로 설치 |
| 네트워크 | 설치 중 Ubuntu 저장소와 PyPI 접속(HTTPS). 원격 관리 시 관리 대상 서버의 SSH 포트 |
| 디스크 | 400 MB 이하 (가상환경 2개, 업데이트 시 이전 버전 폴더가 하나 더 남음) |
| 브라우저 | 최신 Chrome/Edge/Firefox. 기본 주소 `http://127.0.0.1:18710` (외부 인터페이스에 열지 않음) |

> **기본 포트**: v1.1.0 이하는 8000, v1.2.0 부터 18710 입니다. v1.1.0 이하를 올릴 때는 `LAC_PORT=18710 ./run.sh update` 로, v1.2.0 이상을 올릴 때는 `./run.sh update` 로 실행하세요. 둘 다 최신 릴리스를 받습니다([UPGRADE.md](UPGRADE.md)).
> 설치 스크립트는 기존 데이터를 발견하면 이 안내만 출력하고 설정은 바꾸지 않습니다.

### 수업 전 선택 점검

실습 대상에서 일반 계정으로 `command -v systemctl journalctl ps ss curl ip getent dig namei getfacl lsblk findmnt swapon`을 확인합니다. Ubuntu의 dig는 dnsutils, getfacl은 acl 패키지에서 제공합니다. 일부 명령이나 읽기 권한이 없으면 해당 근거는 미확인입니다. 수업 화면이 패키지를 설치하거나 권한을 올리지 않습니다. HTTP는 반복 조회가 안전한 실습용 루프백 자원에만 켭니다. [강사 진행표](education/CLASSROOM.md)를 참조하세요. 별도 설치 없이 압축을 푼 폴더에서 `docs/education/index.html`을 브라우저로 열어 표본을 쓸 수 있습니다.

## 2. 릴리스 받기와 무결성 확인

```bash
sudo apt update && sudo apt install -y wget python3-venv openssh-client     # 새 Ubuntu 에 없을 수 있는 것
mkdir -p ~/lac && cd ~/lac
V=1.4.0
wget https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v$V/lac-$V.tar.gz
wget https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v$V/SHA256SUMS
sha256sum -c SHA256SUMS && tar xzf lac-$V.tar.gz && cd lac-$V
```

- `lac-1.4.0.tar.gz: OK`(한국어 로캘은 "성공") 가 나와야 합니다. 아니면 거기서 멈추며, 그 파일은 설치하지 마세요.
- `SHA256SUMS` 는 같은 릴리스 페이지에서 받으므로 **전송 중 손상·변조 여부**만 확인합니다. 배포자 신원을 증명하는 서명은 아직 제공하지 않습니다.
- Git 사용 시: `git clone https://github.com/hacknyang-back/Linux-Administration-Center-LAC.git && cd Linux-Administration-Center-LAC && git checkout v1.4.0` (이때 `git` 이 필요합니다). 설치 뒤의 단계는 같습니다.
- 원격 스크립트를 내려받아 바로 실행하는 `curl | bash` 설치는 제공하지 않습니다.

## 3. 설치 스크립트 (일반 사용자)

```bash
./install.sh --with-ansible --service
```

| 옵션 | 의미 |
|---|---|
| (없음) | 로컬 관리만: `.venv` 가상환경과 Python 의존성 |
| `--with-ansible` | 원격 서버 관리용 ansible-core 2.17 을 별도 가상환경 `.venv-ansible` 에 설치 |
| `--service` | systemd **사용자** 유닛 `lac` 를 만들고 백그라운드로 시작 (root 불필요) |
| `--with-tests` | 개발용 테스트 도구와 Playwright Chromium |
| `--unsupported-os` | Ubuntu 22.04 x86_64 가 아닌 환경에서 강제로 진행 (미검증) |

스크립트가 하는 일: ① OS·아키텍처·Python 확인 ② 없는 패키지(`python3-venv`, `openssh-client`)만 sudo apt 설치 ③ 가상환경과 의존성 ④ 데이터 `~/.local/share/lac`·설정 `~/.config/lac` 생성(권한 700, **기존 내용 유지**) ⑤ 모듈 로드 확인과 버전 출력 ⑥ (`--service` 시) 시작.
실패하면 실패한 줄을 알려 주고 멈추며, 데이터·설정 디렉터리의 기존 내용은 건드리지 않습니다. 원인을 해결한 뒤 같은 명령을 다시 실행하면 됩니다.

## 4. root 헬퍼 (시스템 변경 기능)

```bash
sudo bash scripts/setup-privileged.sh
```

사용자·서비스·디스크·네트워크를 바꾸는 데 필요합니다. 이 단계만 root 로 실행하며, 조회만 할 때는 건너뛰어도 됩니다.
관리 도구 패키지(git, p7zip-full, cryptsetup, file), root 소유 헬퍼와 코어 사본(`/usr/local/libexec/lac`, `/usr/local/lib/lac`), 이 계정 전용 sudo 규칙(`/etc/sudoers.d/lac-helper`, 헬퍼 하나만 허용), 테스트용 유닛을 설치합니다. 이 계정은 시스템 변경 권한을 갖게 되므로 신뢰하는 관리자 계정에만 설치하세요.

## 5. 부팅할 때 자동 시작과 상태 확인

```bash
sudo loginctl enable-linger $USER     # 선택: 로그아웃한 뒤에도 실행하고 부팅할 때 시작
./run.sh status
```

`version`, `service … active`, `web … answering`, `database … integrity=ok`, 등록 서버별 마지막 테스트, root 헬퍼의 `'installed': True, 'current': True` 가 나오면 정상입니다. 관리자를 만들기 전에는 `admin set: False` 이고 만든 뒤에는 `True` 입니다.

## 6. 최초 관리자와 접속

1. **관리자 계정** — 브라우저에서 `http://127.0.0.1:18710` 을 열면 최초 설정 화면이 나옵니다(기본 비밀번호 없음). 화면이 **설정 코드**를 물으면 LAC 폴더에서 `./run.sh setup-code` 로 봅니다(`./run.sh start`·`status` 도 보여 줍니다. v1.2.4 까지는 묻지 않습니다). 코드는 데이터 폴더의 0600 파일에 있어 LAC 를 설치한 계정만 읽을 수 있고, 관리자를 만들면 지워집니다. 셸에서 만들려면 `./run.sh set-admin admin`.
2. **주소는 항상 `http://127.0.0.1:18710`** 입니다. `start`·`status` 가 "다른 계정의 프로그램이 쓰고 있습니다" 라고 하면 그 포트에서 답하는 것은 LAC 가 아니므로 로그인하지 마세요.
3. **다른 PC 에서 접속** — 내 PC 에서 SSH 포트 전달을 켜 두고 같은 주소를 엽니다: `ssh -N -L 18710:127.0.0.1:18710 USER@MANAGER`. 관리 서버에 SSH 서버가 있어야 합니다(`sudo apt install -y openssh-server`). 양쪽 포트를 같게 하세요 — 내 PC 쪽을 다른 번호로 열면 Host 검사에 걸려 421 이 납니다. 스마트폰은 선택형 Tailscale Serve: [PHASE5_TAILSCALE.md](PHASE5_TAILSCALE.md).

## 7. 관리 대상 서버 연결 (LAC 설치 불필요)

관리 대상 서버(Ubuntu 22.04)에 필요한 것: SSH 서버, LAC 가 접속할 계정, 그 계정의 **비밀번호 없는 sudo**(변경 작업용, 조회만 할 때는 불필요).

1. LAC **서버** 화면 → **서버 추가** (이름, 주소, 포트, 계정, 역할).
2. 화면의 LAC SSH 공개키를 대상 계정에 등록: 화면에 표시된 `ssh-copy-id -i … -p PORT USER@HOST` 를 관리 서버에서 실행(대상 계정 비밀번호를 한 번 묻습니다).
3. **호스트 키** 를 스캔하고, 대상 서버 콘솔에서 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` 로 본 지문과 같을 때만 신뢰합니다. 지문을 비교하지 않는 자동 신뢰는 없습니다.
4. **연결 테스트** — SSH 인증, sudo 여부, Ansible ping, 실제 OS/CPU/메모리/디스크를 확인합니다.
5. 사이드바 서버 카드에서 대상을 바꾸면 모든 화면이 그 서버를 조회·관리합니다.

대상 서버의 sudo 정책은 그 서버의 것이며 관리 서버의 root 헬퍼와 무관합니다. 서버를 재설치해 호스트 키가 바뀌면 연결이 차단되므로 서버 화면에서 지문을 다시 비교해 신뢰하세요.

## 8. 제거

```bash
./run.sh service remove                 # 사용자 유닛 제거
rm -rf ~/lac/lac-X.Y.Z                  # 프로그램 폴더, X.Y.Z 는 설치한 버전 (데이터는 남음)
# 데이터까지 지우려면(되돌릴 수 없음): ~/.local/share/lac  ~/.config/lac
# root 헬퍼 제거(root): /etc/sudoers.d/lac-helper  /usr/local/libexec/lac  /usr/local/lib/lac  /etc/lac
```

## Ubuntu 22.04 에서 확인한 것

다른 문서는 이 표를 따릅니다. 기록이 있는 것만 "확인"으로 적고, 시험이 통과한 것과 22.04 에서 실제로 해 본 것을 구분합니다. 자세한 내용은 [VERIFICATION.md](../VERIFICATION.md), 남은 일은 [TO_VERIFY.md](TO_VERIFY.md) 에 있습니다.

| 무엇을 | 버전 | 어디서, 언제 | 결과 |
|---|---|---|---|
| 새 설치: 위 2~5절의 명령 전체(`--with-ansible --service` 포함) | v1.2.3 | 22.04.5 가상 머신, 2026-12-23 | 확인 |
| 같은 새 설치 | v1.2.4 | | **NOT RUN** (설치 스크립트와 의존성은 v1.2.3 과 같음) |
| 업데이트 1.2.3 → 1.2.4, 1.1.0 → 1.2.4, root 헬퍼 재설치, 이전 버전으로 롤백 | v1.2.4 | 22.04.5 가상 머신, 2026-12-23. 파일을 `--from` 으로 줌 | 확인 |
| GitHub 에서 직접 내려받는 `./run.sh update` | v1.2.4 | | **NOT RUN** |
| 재부팅 뒤 자동 시작(`enable-linger`), 헬퍼 일치 | v1.2.4 | 22.04.5 가상 머신, 2026-12-23 | 확인 |
| 자동 시험 792개 | v1.2.4 | 22.04.5 가상 머신, 2026-12-23 | 777 통과, 6 실패, 9 건너뜀. 실패한 6개는 시험과 환경의 문제였고, 고친 뒤 그 6개만 다시 돌려 통과 |
| 깨끗한 시스템에 설치(처음에 `python3-venv` 가 없음), 관리자 만들기, 조회 API, 재시작 | v1.2.0 | Canonical 의 22.04.5 루트 파일시스템을 쓴 샌드박스(systemd 와 sudo 없음) | 확인 |
| 브라우저 화면 | v1.3.0 | 22.04 개발 VM 의 Chromium, 2026-12-25. 다섯 디자인, 밝기 둘, 폭 1440·1024·390 | 확인. v1.2.2 ~ v1.2.4 는 22.04 에서 **NOT RUN** |
| 물리 서버, SSH 로만 접속한 서버에서 `--service` | | | **NOT RUN** |
| 새 설치 | v1.3.0 | | 발행 전에는 **NOT RUN**. 공개 파일로 한 결과는 [릴리스 글](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.3.0)에 적음 |
| 업데이트 1.2.4 → 1.3.0(열어 둔 브라우저 탭 5개 포함), root 헬퍼 재설치 | v1.3.0 | 22.04.5 가상 머신, 2026-12-25. 발행 전 파일로 | 확인 |
| 방화벽·네트워크 자동 롤백, LAC 강제 종료 뒤의 롤백 | v1.3.0 | 22.04.5 가상 머신, 2026-12-25. 관리 대상 서버는 같은 머신의 다른 계정 | 확인 |
| 자동 시험 전체 | v1.3.0 | 22.04 개발 VM, 2026-12-25 | 1,517 통과, 실패 0, 1 건너뜀(MariaDB) |
