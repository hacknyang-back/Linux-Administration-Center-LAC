# 원격 테스트 노드 실측 (2026-12-13, 브랜치 `feature/lac-service-consoles`)

처음으로 **관리 서버와 다른 실제 Linux 컴퓨터**에서 LAC 의 원격 기능을 조회·변경·복구까지 확인한 기록이다. 그전의 원격 시험은
127.0.0.1 의 임시 sshd 만 사용했다. 내부 주소와 계정 이름은 이 문서에 적지 않는다.

## 1. 대상과 방법

| 항목 | 내용 |
|---|---|
| 노드 | Ubuntu 22.04.5 (VMware 가상 머신, 2 코어, 메모리 3.8 GB), 다른 용도의 웹 서비스 1개가 8443 에서 실행 중 |
| 등록 | 개발 인스턴스의 서버 목록에 `lac-test-fac`. 호스트 키 3개를 관리자가 이미 신뢰한 값과 대조한 뒤 등록. LAC 키 + `StrictHostKeyChecking=yes` |
| 권한 | SSH 계정에 비밀번호 없는 sudo(소유자가 시험용으로 설정). 권한 없는 경우는 임시 계정 `lac-test-nosudo` 로 따로 확인 |
| 검증 1 | `scripts/verify_*.py <서버 이름>` — GUI 와 같은 HTTP API 로 변경하고, 노드의 명령(`getent`·`stat`·`systemctl`·`ss` 등)으로 확인 |
| 검증 2 | `scripts/compare_consoles.py <서버 이름>` — 화면이 쓰는 값과 노드에서 직접 친 명령의 결과를 항목별 비교 |
| 검증 3 | `scripts/ui_audit.py … --server=lac-test-fac` — 모든 화면·탭을 브라우저로 열어 오류·배치 확인, 화면을 눈으로 확인 |
| 기준선 | 시험 전 패키지 목록·유닛 목록·`/etc` 사본·수신 포트를 저장하고, 끝에 대조 |

## 2. 요구사항 영역별 결과

숫자는 각 스크립트의 **마지막 실행**에서 통과한 검사 수다(44개 스크립트 합계 930, 실패 0). 감사 행(작업·상태·대상)은 모든 스크립트가
끝에서 대조했다.

| 영역 (REQUIREMENTS §3 · Phase 4) | 원격 실측 | 화면 ↔ 노드 명령 | 이 노드에서 확인하지 못한 것 |
|---|---|---|---|
| 01 Dashboard | 지표 표본(2초 간격) 수신 | 호스트 이름 일치, 화면 확인 | 장시간 그래프 |
| 02 Users | `userpw` 9, `renice_chage` 22, `logins` 6, `sshkeys` 15, `sudo` 21, `remote` | 일반 사용자 일치 | — |
| 03 Groups | `remote`, `sftp` 21 | 그룹 일치 | — |
| 04 Permissions | `acl` 23, `tree` 13, `data` 37 | `/etc/ssh` 목록 일치 | — |
| 05 Network | `remote`(dummy 프로필, 자동 롤백), `routes` 14, `hosts` 18 | 인터페이스·IPv4·게이트웨이 일치 | 관리 인터페이스(`ens32`)·DNS 변경은 하지 않음 |
| 06 Firewall | `remote` 82 (UFW 규칙: 유지·즉시 되돌림·시간 만료, nft, **UFW 활성 상태의 화면 = 노드**) | 규칙 6·표 2 일치 | SSH 를 끊는 단계와 그 자동 복구 (`LAC_VERIFY_CUT_SSH=1`, 콘솔 접근이 있는 격리 노드 필요) |
| 07 Processes & Ports | `procs` 10, `renice_chage` | 수신 포트 일치 | — |
| 08 Services | `infra` 24, `svc_at` 23 | 실패한 유닛·부팅 시 유닛 일치 | 재부팅 후 상태 |
| 09 Logs | `logs` 27 | 로그 화면은 브라우저로 열어 확인만 | 로그 목록과 `journalctl` 의 줄 단위 비교 |
| 10 Packages | `pkg` 17, `upgrade` 9, `aptsrc` 5 | 업그레이드 가능 목록 일치 | 전체 업그레이드(대기 49개가 있어 실행하지 않음) |
| 11 Scheduler | `timers` 15, `remote`(cron), `svc_at`(at) | 타이머·cron.daily/weekly 일치 | 재부팅 후 실행 |
| 12 Storage | `volumes` 49, `partition` 18, `raid_replace` 18, `snapshot` 11, `mdadmconf` 12, `fstab` 17, `swap` 20, `quota` 22 | 블록 장치·`/` 장치 일치 | 물리 디스크(모두 loop 이미지) |
| 13 Encryption | `gpg` 13, `luks` 19 (loop) | — | 물리 장치의 LUKS |
| 14 Compression | `data` (`archive.create`/`extract`) | — | 형식 전체(ZIP-AES·7z 암호화 등)의 원격 조합 |
| 15 Backup | `data` 37, `incbackup` 19, `rsync` 16 | — | — |
| 16 Integrity | `data` | — | — |
| 17 Command Guide | 노드와 무관(정적 안내) | — | — |
| 18 Audit | 모든 스크립트가 감사 행 대조, 비밀번호가 감사에 없음(`mariadb`·`samba`·`userpw`) | — | — |
| Web Terminal | 노드에 입력한 명령이 그 계정으로 실행됨(일회용 티켓) | — | 화면 크기 변경, 유휴 종료 |
| 서버 등록·Fleet | 등록·호스트 키·연결 테스트, 실패 유닛이 있으면 `warn` | — | 토폴로지의 계층 간 검사(WEB·WAS·DB 노드가 여러 대 필요) |
| 설정 편집기 | `editor` 27: 내용·소유자·모드, 0600 백업, 충돌, `nginx -t` 실패 → 수정 → reload, 보호·링크·ACL·허용 밖 파일 | 내용 일치 | 대용량·특수 인코딩 |
| 서비스 콘솔 10종 | `sshd` 24, `dns` 29, `dhcp` 20, `nfs` 23, `samba` 21, `time` 23, `tomcat` 19, `apache` 29, `web` 23, `nginx_tls` 18, `mariadb` 29 | 서비스를 올린 상태에서 47 항목 일치 | DHCP 는 노드 안의 veth/네임스페이스와 dummy 에서만(관리망에 응답하지 않음), MariaDB 복제 |
| 시스템 설정 | `sysconf` 21 | — | — |
| 권한 없는 계정 | 임시 계정으로 조회·변경: 변경은 `permission_required`, 조회는 거절 사유 표시 | — | — |

화면 감사: 서비스를 올린 노드를 대상으로 190개 화면에서 JS 오류·실패한 API·가로 넘침 0.

## 3. 실측에서 발견해 고친 결함

| 결함 (사용자가 보는 것) | 원인 | 수정 |
|---|---|---|
| **원격 서버의 방화벽 화면이 항상 "UFW inactive · 규칙 0 · nftables 표 0"** | 명령 결과를 표시 문자열로 찾았는데 원격 표시는 `ssh …` 로 시작 → 아무것도 못 찾음 | 계획 순서로 읽음. 거절·실패한 읽기는 값을 만들지 않고 화면은 `?` |
| 설치에 성공했는데 "확인 실패" | 긴 apt 뒤 공유 SSH 연결이 만료되는 순간 ssh 가 SIGPIPE 로 죽음 | 새 연결로 한 번 더 읽고, 신호로 죽은 ssh 는 결과로 취급하지 않음 |
| 없는 명령이 "비밀번호 없는 sudo 가 없음" 으로 표시 | 직전 수정의 거절 판별이 너무 넓었음 | sudo 자신의 거절 문구만 |
| 다른 프로그램이 쓰는 포트에 웹 사이트를 만들면 reload 는 성공, 검사는 실패, 웹 서버는 다음에 뜨지 못함 | 포트 소유자를 보지 않았음 | `web.site_set`·`apache.site_set` 이 쓰기 전에 거부 |
| 타이머 화면에서 타이머가 빠짐(개발 컴퓨터에서 26개 중 10개) | `systemctl show` 가 템플릿 유닛(`…@.timer`)에서 중단 | 템플릿 제외 |
| 읽지 못한 다른 사용자의 crontab 이 "작업 없음" | 표의 빈 문구가 상태를 보지 않음 | 거절 사유 표시 |

앞의 두 방화벽·타이머 결함은 이전의 모든 자동 시험과 브라우저 확인을 통과하고 있었다. 화면의 값을 **상태가 있는 서버의 명령 결과와
비교**하기 전에는 드러나지 않았다. 그래서 비교 항목을 `compare_consoles.py` 에, UFW 활성 상태 비교를 `verify_remote.py` 에 넣었다.

참고(고치지 않음): LAC 은 원격 명령의 종료 코드 255 와 "Broken pipe"·"Connection closed" 문구를 "연결 불가" 로 본다. 원격 명령 자체가
ssh/sftp 를 다시 호출해 255 로 끝나면 연결 불가로 보일 수 있다. LAC 의 작업은 SSH 안에서 SSH 를 부르지 않는다.

같은 코드의 개발 컴퓨터 회귀: `pytest` 454 passed, i18n 1564 키 누락 0, `e2e_consoles.py` 489/489, `e2e_fleet.py` 34/34,
`verify_unprivileged.py` 22/22(낡은 시험 배치 2곳 수정), `compare_consoles.py` 다름 0(root 조회 10개 항목은 헬퍼가 이전 버전이라
미검증). 정적 분석은 `eda82f9` 와 같은 결과(Bandit 188, Semgrep 6+6, 검증기 퍼징 crash 0) — 코드 기준 `e1e76f0`.

## 4. 시험 후 노드 상태

* 시험이 설치한 패키지 66개를 제거했고(시뮬레이션으로 기준선 패키지가 함께 지워지지 않는지 먼저 확인), 시험이 만든 데이터 폴더·서비스
  계정·UFW 규칙 파일·`default.target` 링크를 기준선으로 되돌렸다. 기준선 패키지의 버전 변화는 없다.
* 방화벽: UFW 비활성, 모든 정책 `accept`, 규칙 0. UFW 를 켰다 끈 흔적인 **빈 체인**이 커널에 남아 있고 재부팅하면 없어진다.
* 원래 있던 웹 서비스(8443)와 SSH 는 정상. `logrotate.service` 실패는 시험 전부터 있었다.
* 기준선 사본(root 전용, `/etc` 와 비밀번호 해시 포함)은 대조 뒤 삭제했다.
* 남은 것: 소유자가 만든 시험용 sudo 규칙과 `authorized_keys` 의 LAC 공개키. 시험이 끝났으면 노드에서
  `sudo rm /etc/sudoers.d/90-lac-test`.

## 5. 여전히 미검증

1. SSH 를 끊는 방화벽 변경과 자동 복구, 관리 인터페이스·DNS·기본 경로 변경 — 콘솔 접근이 있는 격리 노드에서만.
2. 대기 업데이트가 있는 서버의 전체 업그레이드, 재부팅 후의 지속성(마운트·스왑·타이머·방화벽).
3. 물리 디스크, 여러 노드 구성(토폴로지 계층 검사, MariaDB 복제, 노드 간 NFS·Samba).
4. **관리 서버 자신**의 root 작업(`verify_privileged.py`) — `lac/core` 가 바뀌어 설치된 헬퍼가 이전 버전이다. 소유자가 재설치해야 한다.
5. 보안 평가(DAST 등)와 Trust Center 증거 — 갱신하지 않았다.
