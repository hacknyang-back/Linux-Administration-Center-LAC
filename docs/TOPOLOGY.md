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
| 실행 중 · LISTEN 없음 | active 지만 알려진 포트에서 듣지 않음(설정에서 다른 포트를 썼을 수 있음) |
| 실행 중 · 포트 소유자 모름 | 포트는 사용 중이지만 소유자를 알 수 없음(root 헬퍼 거부 → `ss -p` 불가). 서비스 소유로 **단정하지 않음** |
| 포트 충돌 | 서비스가 실행/실패 상태인데 포트를 **다른 프로그램**이 잡고 있음(예: nginx 가 80 을 쥐고 apache 실패) |
| 실패 / 설치됨·중지 | systemd 상태 그대로 |
| 설정만 남음 | 패키지는 제거됐지만 설정 유지(dpkg `rc`) 또는 패키지 없이 주 설정 파일만 있음 |
| 미설치 | 패키지도 설정도 없음 |
| 읽을 수 없음 | SSH 실패 등 — **빈 정상 화면이 아니라 오류**로 표시 |

추가 표시: 같은 포트를 원하는 설치된 서비스 쌍(nginx↔apache 80/443), 카탈로그에 없는 LISTEN 프로그램(루프백 전용 표시,
`mysqld` 같은 이름이면 "≈ mariadb" 힌트), 로컬일 때 **LAC 관리 서버 자신**(PID, 127.0.0.1:포트). 원격일 때 LAC 관리 서버는
대상 서버 밖에 있고 "SSH :22 관리 연결"로 이어집니다(방금 SSH 로 읽음 + 마지막 연결 테스트 시각).

별칭 통합: ssh/sshd, mariadb/mariadbd/mysql/mysqld, apache2/httpd, smbd/nmbd …는 한 서비스로 묶습니다.

**LISTEN ≠ 외부 접속 가능.** LISTEN 은 그 서버에서 프로그램이 기다린다는 뜻일 뿐입니다. 방화벽·바인드 주소·라우팅 때문에
다른 컴퓨터에서 닿지 않을 수 있습니다. 실시간 보기는 그래서 초록 **연결선**을 그리지 않습니다(초록은 서비스 자신의 소켓 배지뿐).

캐시: 대상별 20초(`cached`, 경과 초 표시). `지금 다시 읽기` = `?refresh=1`. API: `GET /api/discovery` (원격 대상 허용).

## 2. 역할 기반 (WEB → WAS → DB)

v1.0 과 같은 의미입니다. 서버 화면에서 지정한 역할로 Client → WEB → WAS → DB 를 그립니다.
점선 = 역할로만 구성(네트워크와 무관), 초록 실선 = **방금** 출발 서버에서 실제 TCP 연결 + 애플리케이션 응답(HTTP 코드 / DB 인사 패킷) 성공,
주황 = 포트 열림 + 애플리케이션 실패, 빨강 = 연결 실패. 한 서버에 여러 서비스가 있어도 3계층을 강요하지 않습니다 — 그 경우 실시간 보기를 쓰세요.

## 3. 재현 시나리오와 검증 상태

| 시나리오 | 자동 테스트(`tests/test_discovery.py`, 가짜 실행기) | 실제 서버 |
|---|---|---|
| Apache 설치·실행 → 노드 + 80 LISTEN | ✅ | **BLOCKED** — 개발 VM 에 apache2 미설치(설치는 sudo 필요, 사용자 승인 대기) |
| Apache 중지 반영 | ✅ | BLOCKED (위와 같음) |
| Nginx 와 80 충돌 | ✅ | BLOCKED |
| MariaDB(별칭) | ✅ | BLOCKED |
| 원격 선택 시 원격 상태만 | ✅ 같은 컴퓨터의 임시 sshd 로 실제 SSH | 별도 원격 서버 NOT VERIFIED |
| 연결 불가 대상 = 오류 | ✅ | — |
| 기존 WEB/WAS/DB 연결 테스트 | 기존 테스트 유지 | v1.0.1 의 DB-01 결과(VERIFICATION.md) — v1.1 에서 재실행 안 함 |
| 로컬 실제 상태(ssh, timesyncd, LAC, 기타 LISTEN) | — | ✅ CLI 와 비교 (VERIFICATION.md v1.1 절) |

---

## English summary

*Live* (default) reads ONE server — the selected target — from its own dpkg, systemd, cgroup and socket tables (no port
scanner), and shows each service as package → unit → PIDs → LISTEN sockets → config → actions with explicit states (running
& owns its port, client without port, running but not listening, owner unknown without root, port conflict, failed, stopped,
config only, not installed, unreadable target = error). LISTEN never means reachable from elsewhere, so no green links are
drawn there. The local view includes the LAC manager process; a remote view shows the manager outside, linked over SSH.
20 s cache per target. *Roles* is the unchanged v1.0 WEB → WAS → DB view whose green links come only from real connection tests.
