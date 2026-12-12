# 토폴로지: 무엇을 뜻하나 (v1.1)

English summary at the end.

토폴로지 화면에는 증거가 섞이지 않는 두 보기가 있습니다.

## 1. 실시간 (자동 발견) — 기본

**선택한 서버 한 대**에서 그 서버 자신의 정보만 읽습니다(로컬이면 이 컴퓨터, 원격이면 SSH 로 그 서버). 원격을 선택하면 원격 상태만 보입니다.

연결 고리: 패키지(`dpkg-query`) → systemd 유닛(`systemctl show`) → 프로세스(유닛 cgroup 의 PID + MainPID) →
LISTEN 소켓(`ss`, 소유 프로세스는 root 로 실행한 `ss -p` 일 때만) → 설정 파일(`stat`) → 동작(서비스 상세, 로그, 설정 편집기).
포트 스캐너는 없습니다 — 서버 자신의 소켓 표만 읽습니다. 실행되는 명령은 모두 읽기 전용이며 화면 아래에 표시됩니다.

| 상태 | 뜻 |
|---|---|
| 실행 중 · 포트 소유 | 유닛 active, 카탈로그 포트를 **그 유닛의 프로세스**가 LISTEN |
| 실행 중 (클라이언트, 포트 없음) | 원래 포트를 열지 않는 서비스(systemd-timesyncd) |
| 실행 중 · LISTEN 없음 | active 지만 그 유닛의 프로세스가 아무 포트도 LISTEN 하지 않음 |
| 실행 중 · 포트 소유자 모름 | 포트는 사용 중이지만 소유자를 알 수 없음(root 헬퍼 거부 → `ss -p` 불가). 서비스 소유로 **단정하지 않음** |
| 포트 충돌 | 서비스가 실행/실패 상태인데 포트를 **다른 프로그램**이 잡고 있음(예: nginx 가 80 을 쥐고 apache 실패) |
| 실패 / 설치됨·중지 | systemd 상태 그대로 |
| 설정만 남음 | 패키지는 제거됐지만 설정 유지(dpkg `rc`) 또는 패키지 없이 주 설정 파일만 있음 |
| 미설치 | 패키지도 설정도 없음 |
| 읽을 수 없음 | SSH 실패 등 — **빈 정상 화면이 아니라 오류**로 표시 |

기본이 아닌 포트: 설정에서 포트를 바꾸면(MariaDB `port = 3307`) 그 소켓은 **유닛 자신의 프로세스**가 연 것이므로 서비스의 포트로
표시하고 "기본 포트 아님"을 붙입니다(root `ss -p` 로 소유자를 알 때만 — 소유자를 모르면 추측하지 않고 "다른 LISTEN" 에 둡니다).

추가 표시: 같은 포트를 원하는 설치된 서비스 쌍(nginx↔apache 80, **누군가 그 포트를 LISTEN 중일 때만**), 카탈로그에 없는 LISTEN 프로그램(루프백 전용 표시,
`mysqld` 같은 이름이면 "≈ mariadb" 힌트), 로컬일 때 **LAC 관리 서버 자신**(PID, 127.0.0.1:포트). 원격일 때 LAC 관리 서버는
대상 서버 밖에 있고 "SSH :<그 서버의 SSH 포트> 관리 연결"로 이어집니다(읽은 시각 + 마지막 연결 테스트 시각. 캐시된 읽기는 "방금" 이라고 하지 않음).

별칭 통합: ssh/sshd, mariadb/mariadbd/mysql/mysqld, apache2/httpd, smbd/nmbd …는 한 서비스로 묶습니다.

**LISTEN ≠ 외부 접속 가능.** LISTEN 은 그 서버에서 프로그램이 기다린다는 뜻일 뿐입니다. 방화벽·바인드 주소·라우팅 때문에
다른 컴퓨터에서 닿지 않을 수 있습니다. 실시간 보기는 그래서 LISTEN 으로부터 초록 **연결선**을 추측해 그리지 않습니다(초록은 서비스 자신의 소켓 배지뿐).

**예외 — 관찰된 연결 (2026-12-13):** "이 서버 안의 서비스 간 연결" 은 `ss -tnH state established` 로 **지금 열려 있는** TCP 연결 중 양 끝이 모두
이 서버인 것(같은 연결이 양쪽 끝에서 한 줄씩, 두 번 나타남)을 받는 쪽 카탈로그 서비스별로 묶어 실선으로 그립니다. 예: "이 서버의 프로그램 →
MariaDB 3306/tcp · 127.0.0.1 에서 연결 3개". 추측이 아니라 관찰이지만 한계가 있습니다: root 없이 읽으므로 **접속한 프로그램 이름은 모르고**,
연결은 열려 있는 동안만 보입니다(연결 풀은 계속 보이고, 한 번의 요청은 이미 끝났을 수 있음). 표를 읽지 못하면 "알 수 없음" 입니다.
`*:80` 처럼 IPv4·IPv6 를 함께 받는 소켓은 서버 쪽이 `[::ffff:127.0.0.1]` 로 보여도 같은 연결로 맞춥니다(개발 VM Apache 로 확인). Apache 의
기본 `AcceptFilter`(TCP_DEFER_ACCEPT) 때문에 데이터를 보내지 않은 연결은 아직 받아들여지지 않은 상태(SYN-RECV)라 나타나지 않습니다.
**이 서버의 관계 (v1.1.0):** 리버스 프록시(`proxy_pass`·`ProxyPass`), 시간 소스, SSH 접속을 실시간 보기 아래에 따로 그립니다. 설정에서 유도한 관계는
**점선**, 지금 열린 연결을 본 것만 **실선**, 대상 포트를 아무도 듣지 않으면 빨간 `×`, 확인할 수 없으면 `?` 입니다. 선의 뜻과 판정 규칙:
[SERVICE_CONSOLES.md](SERVICE_CONSOLES.md) "서비스 구조 그림". 개발 VM 에서 127.0.0.1:22 에 TCP 연결을 연 동안 `ssh 22/tcp 1개` 로
나타나는 것을 확인했습니다(읽기만).

**빈 상태:** 실행 중인 카탈로그 서비스가 하나도 없으면 `sudo apt install apache2` → `sudo systemctl start apache2` → `ss -lntp` → 새로고침
실습을 안내합니다.

**상태 이름:** 위 표의 상태 문구는 인프라 서비스 화면과 각 전문 콘솔 위쪽에서도 똑같이 쓰입니다(`/api/infra` 의 `discovered` = 같은 판정 함수).

캐시: 대상별 20초(`cached`, 경과 초 표시). `지금 다시 읽기` = `?refresh=1`. API: `GET /api/discovery` (원격 대상 허용).

## 2. 역할 기반 (WEB → WAS → DB)

v1.0 과 같은 의미입니다. 서버 화면에서 지정한 역할로 Client → WEB → WAS → DB 를 그립니다.
점선 = 역할로만 구성(네트워크와 무관), 초록 실선 = **방금** 출발 서버에서 실제 TCP 연결 + 애플리케이션 응답(HTTP 코드 / DB 인사 패킷) 성공,
주황 = 포트 열림 + 애플리케이션 실패, 빨강 = 연결 실패. 한 서버에 여러 서비스가 있어도 3계층을 강요하지 않습니다 — 그 경우 실시간 보기를 쓰세요.

## 3. 재현 시나리오와 검증 상태

| 시나리오 | 자동 테스트(`tests/test_discovery.py`, 가짜 실행기) | 실제 서버 (개발 VM, 2026-12-12, v1.1 헬퍼) |
|---|---|---|
| Apache 설치·실행 → 노드 + 80 LISTEN | ✅ | ✅ LAC `package.install apache2` → `apache running`, 80 소유, PID = `MainPID` |
| Apache 중지 반영 | ✅ | ✅ `stopped`, 포트 닫힘 |
| Nginx 와 80 충돌 | ✅ | ✅ Nginx 가 80 사용 중 Apache 시작 → `AH00072 Address already in use`, Apache `포트 충돌` (순차 시험) |
| MariaDB(별칭) | ✅ | ✅ `127.0.0.1:3306` 소유, 루프백 표시 |
| 설정에서 포트 변경(3307) | ✅ | ✅ (수정 후) 서비스 포트 + "기본 포트 아님" |
| 원격 선택 시 원격 상태만 | ✅ 같은 컴퓨터의 임시 sshd 로 실제 SSH | ✅ 등록 서버(임시 sshd) 선택 → `remote`, 모든 명령 ssh, sudo 거부 → 소유자 모름. 별도 원격 서버 NOT VERIFIED |
| 연결 불가 대상 = 오류 | ✅ | — |
| 기존 WEB/WAS/DB 연결 테스트 | 기존 테스트 유지 | ✅ WEB/DB 역할 등록 → Client→WEB:80 HTTP 200, WEB→DB:3306 MariaDB 인사(WEB 서버에서 SSH 로 실행), Apache 중지 → 연결 거부 |
| 로컬 실제 상태(ssh, timesyncd, LAC, 기타 LISTEN) | — | ✅ CLI 와 비교 (VERIFICATION.md v1.1 절) |

---

## English summary

*Live* (default) reads ONE server — the selected target — from its own dpkg, systemd, cgroup and socket tables (no port
scanner), and shows each service as package → unit → PIDs → LISTEN sockets → config → actions with explicit states (running
& owns its port — also on a non-default port opened by the unit's own process, client without port, running but not listening, owner unknown without root, port conflict, failed, stopped,
config only, not installed, unreadable target = error). LISTEN never means reachable from elsewhere, so no green links are
drawn from LISTEN; the one exception is *observed* connections inside the server (`ss -tn state established`, both ends local, grouped by the
listening service; the connecting program is not named without root). An empty server shows the apt install / systemctl start / ss -lntp exercise.
The same state words are used on the services page and in every console. The local view includes the LAC manager process; a remote view shows the manager outside, linked over SSH.
Verified on the dev VM with real apache2 / nginx / mariadb-server packages (run, stop, port-80 conflict, port 3307).
20 s cache per target. *Roles* is the unchanged v1.0 WEB → WAS → DB view whose green links come only from real connection tests.
