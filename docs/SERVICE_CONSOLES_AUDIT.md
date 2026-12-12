# 전문 관리 콘솔 — Phase A 기존 기능 인벤토리

- 조사 기준: 브랜치 `feature/lac-service-consoles` = `bc6e250`(`feature/lac-v1.1-experience`, `feature/lac-fleet-overview` 와 같은 커밋), 2026-12-12
- 요구사항 원문: [REQUIREMENTS_SERVICE_CONSOLES.md](REQUIREMENTS_SERVICE_CONSOLES.md) · 다음 단계 설계: [SERVICE_CONSOLES_PLAN.md](SERVICE_CONSOLES_PLAN.md)
- 방법: 소스 직접 조사(액션 레지스트리를 import 해 목록 추출, API 처리기·화면 코드·파서·시험·검증 스크립트·상태 문서 대조). **코드는 바꾸지 않았다.**
- 이 문서의 "검증 증거"는 과거 기록(`PROJECT_STATUS.md`, `scripts/verify_*.py`)을 옮긴 것이다. 그 실측을 이번 세션에 다시 실행하지 않았다.

## 1. 요약

1. **엔진은 거의 다 있다.** 9개 서비스 모두 조회 API, 변경 Action, 원격(SSH 조회 + Ansible 변경) 경로, 테스트 노드 실측 스크립트가 있다. 새로 만들 것은 엔진이 아니라 **화면 구조**와 **몇 가지 조회 데이터**다.
2. **화면은 한 장의 카드 격자에 압축되어 있다.** `#/infra` 는 서비스 10개를 카드로 보여 주고, 각 서비스의 상세 관리(DNS 영역·DHCP 임대·Samba 공유 등)는 카드 버튼을 누르면 격자 **아래의 공용 상자 하나**(`sshBox`)에 그려진다. 주소(URL)가 없어 새로고침·북마크·뒤로 가기가 안 되고, 한 번에 한 서비스만 보이며, 탭이 없다.
3. **설정·적용·운영·실측 데이터가 이미 따로 수집되지만 화면에서 종류 표시가 없다.** 예: DNS 는 영역 파일 내용(`named-checkzone -D`)과 실제 응답(`dig`)을 둘 다 읽지만, 두 결과를 나란히 비교하는 화면은 없다.
4. **설정 편집은 v1.1 편집기 한 경로뿐이다**(`openEditorModal` → `/api/editor/*` → `file.save_text`). 서비스 화면이 파일을 직접 쓰는 다른 경로는 없다. 이 원칙은 콘솔에서도 지킨다.
5. **새 root 권한은 거의 필요 없다.** 누락 데이터 대부분은 일반 권한(파일 읽기, `ss`, `who`, `dig`, `journalctl`)으로 얻을 수 있다. root 가 필요한 추가 조회는 Samba 세션·열린 파일, MariaDB 연결·복제 상태, Tomcat `server.xml`(권한 640) 세 가지뿐이고, 모두 **기존 읽기 액션을 넓히거나 읽기 전용 액션 1개를 추가**하면 된다.
6. **파서에 한계가 있다**(§5). DHCP 설정 파서는 중첩 블록(`pool`, `shared-network`)을 만나면 서브넷 본문을 잘라 읽고, DNS 영역 파서는 `view` 를 구분하지 못한다. 지금 화면에서는 일부가 빠진 데이터가 경고 없이 완전한 것처럼 보일 수 있다.

## 2. 공통 기반 (모든 콘솔이 재사용)

| 구성 요소 | 위치 | 콘솔에서의 쓰임 |
|---|---|---|
| Action 레지스트리 | `lac/core/registry.py`, `lac/core/actions/*.py` (188개, 그중 `risk="read"` 읽기 액션 포함) | 모든 변경·root 조회. 미리보기 → 가드 → 실행 → 검증 → 감사가 자동 |
| Runner | `lac/core/runner.py` | 로컬은 root helper, 원격은 Ansible(`Action.remote`), root 조회는 `runner.read()` |
| 원격 실행 | `lac/core/remote.py` `SSHExecutor`, `ansible_step` | 원격 조회는 SSH, root 조회는 `sudo -n`, 변경은 Ansible `--become` |
| 대상 선택 | 헤더 `X-LAC-Target`, `REMOTE_OK` 에 `/api/infra` 접두어 포함, 탭별 고정(`api.js`) | 콘솔 API 는 `/api/infra/*` 아래에 두면 원격 지원이 자동 |
| 서비스 카탈로그 | `lac/core/actions/infra.py` `SERVICES` (ssh, time, dns, dhcp, nfs, samba, nginx, apache, tomcat, mariadb) | 패키지·유닛·설정 파일·검사 명령·포트 정의 → 콘솔 상단 요약 |
| 상태 조회 | `GET /api/infra` = `IN.status()` + `infra.sockets`(root `ss -ltnupH`) | 패키지 버전, 유닛 상태, cgroup PID, 포트 소유자 |
| 설정 검사 | 액션 `infra.check` (카탈로그의 검사 명령, root) | 콘솔의 "설정 검사" |
| 서비스 제어 | `service.start/stop/restart/reload/enable/disable/mask/unmask` | 콘솔 상단 버튼 |
| 패키지 | `package.install/remove/...` | "미설치" 상태에서 설치 |
| 로그 | `GET /api/logs?unit=&q=&since=` (journalctl, 앱 계정 권한), `/api/logs/file?path=/var/log/...` (`tail`), `#/logs?unit=` | 콘솔 로그 탭 |
| 편집기 | `lac/static/js/editor.js` `openEditorModal(path, {target, edit})`, 정책 `lac/core/textfile.py` `EDITABLE_SYSTEM` | 설정 열기·편집 (권한·충돌·백업·검증 포함) |
| 실시간 토폴로지 | `lac/core/queries/discovery.py` (상태 10종: running, port_conflict, owner_unknown …) | 콘솔 상단 상태 문구와 같은 판정 재사용 |
| 관리 블록 | `lac/core/managed.py` `blocks()` | "LAC 가 쓴 항목 / 직접 쓴 항목" 구분 |
| UI 도구 | `ui.js` `dataTable`, `tabs`, `drawer`, `card`, `kv`, `sourceLine`, `statusBadge`; `actions.js` `runAction` | 표·탭·상세 패널·데이터 출처 칩·액션 실행 |
| 감사 | `/api/audit`, 실행 결과의 감사 링크 | 변경 작업 이력 |

## 3. 서비스별 기능 매핑

표기: **R** = 원격 지원(조회는 SSH, 변경은 Ansible), **root** = 로컬은 helper·원격은 `sudo -n` 필요.

### 3.1 SSH / SFTP

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/ssh`: `sshd_config` + `sshd_config.d/*.conf` 원문, `Match` 블록 해석, **`sshd -T` 유효 설정**(root, 사용자 지정 시 `-C user=…`), ChrootDirectory 소유권 검사, SFTP subsystem 여부, LAC 드롭인 값. `GET /api/users/{name}/keys`(`sshkey.read`, root). `GET /api/logs/logins`: `last`(성공) + `lastb`(실패, root), 주소·사용자별 실패 집계 |
| 기존 관리 | `ssh.setting_set/reset`(드롭인 `10-lac.conf`, `sshd -t`, 잠금 방지 가드), `ssh.sftp_jail_set/remove`(그룹 SFTP 전용 chroot), `sshkey.add/remove`, `service.*`(ssh) |
| 기존 GUI | 인프라 카드 → "SSH" 버튼 → 아래 상자에 설정·Match·chroot. 키는 **사용자 화면** 상세 패널. 로그인 이력은 **로그 화면 → 로그인 탭**. 세 화면에 흩어져 있다 |
| 실제 CLI | `sshd -T [-C user=U]`, `sshd -t`, `cat sshd_config*`, `stat`(chroot), `last`, `lastb`, `ssh-keygen -lf` |
| 원격 | 조회·변경 모두 R |
| 검증 증거 | 테스트 노드 DB-01: `verify_sshd.py` 24/24, `verify_sftp.py` 21/21(실제 sftp 로그인), `verify_sshkeys.py`, `verify_logins.py`. 로컬 helper 회귀(`verify_privileged.py` infra) |
| 누락 | **현재 활성 세션**(조회 없음), 파일 값 ↔ 유효 값 나란히 보기(데이터는 둘 다 있음, 화면 없음), 리스닝 주소·포트를 `sshd -T` 와 `ss` 로 대조 |
| 재사용 | 높음. 새 조회는 활성 세션(`who`, `ss -Htn state established '( sport = :22 )'`, 일반 권한) 하나 |

### 3.2 DNS / BIND9

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/dns`: `named-checkconf -p` → 영역(zone, type, file), 주 영역마다 `named-checkzone -D` → 레코드(name, ttl, type, value) + 검사 결과, LAC 영역·레코드 표시. `GET /api/infra/dns/query`: `dig @SERVER NAME TYPE` (응답 코드, 응답 줄) |
| 기존 관리 | `dns.zone_add/remove`(`named.conf.local` 블록 + 영역 파일), `dns.record_add/remove`(A AAAA CNAME MX TXT PTR NS, SOA serial 자동 증가, `named-checkzone` 검증, `dig` 확인) |
| 기존 GUI | 인프라 카드 → "DNS" → 영역별 레코드 표, 영역·레코드 추가/삭제, 질의 상자 |
| 실제 CLI | `named-checkconf -p`, `named-checkzone -D -o - ZONE FILE`, `dig`, `rndc reload` |
| 원격 | R (영역 조회는 일반 권한) |
| 검증 증거 | `tests/test_dns.py` 38개, DB-01 `verify_dns.py` 28/28(버그 1건 발견·수정 기록). 관리 서버에는 bind9 미설치 |
| 누락 | 정방향/역방향 구분(영역 이름으로 판별 가능), SOA 필드 분해(serial·refresh 등, SOA 값에 있음), **파일 serial ↔ 실제 응답 serial 비교**(`dig SOA`), 선택 레코드의 "파일 ↔ 응답" 자동 비교, 영역 옵션(allow-transfer, also-notify, allow-update), 보조 영역 레코드(지금은 표시 안 함 — 이유 표시 필요), `view` 구조, SRV 추가(조회는 됨) |
| 재사용 | 높음. 파서 보완 필요(§5 F-3) |

### 3.3 DHCP (isc-dhcp-server)

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/dhcp`: `dhcpd.conf` 해석(서브넷, 첫 range, routers, domain-name-servers, default-lease-time; host 이름·MAC·fixed-address), `INTERFACESv4`, **임대 DB** `/var/lib/dhcp/dhcpd.leases`(IP별 마지막 기록: starts, ends, binding state, MAC, hostname), IPv4 인터페이스, 기본 경로 인터페이스, `systemctl is-active`, `dhcpd -t` |
| 기존 관리 | `dhcp.subnet_set/remove`(인터페이스 단위, 관리망·기본 경로 인터페이스 보호 가드), `dhcp.host_set/remove`(고정 할당) |
| 기존 GUI | 인프라 카드 → "DHCP" → 서브넷 줄(옵션·임대 요약), 고정 할당 표 |
| 실제 CLI | `dhcpd -t -4 -cf`, `cat dhcpd.conf`, `cat dhcpd.leases`, `ip -j addr`, `ip -j route show default` |
| 원격 | R (임대 DB·설정은 일반 권한으로 읽힘) |
| 검증 증거 | `tests` 1개, DB-01 `verify_dhcp.py` 18/18 — **veth + 네트워크 네임스페이스로 격리**된 실제 DHCP 클라이언트로 임대·고정 할당 확인. 관리 서버 미설치 |
| 누락 | 전역 옵션·임대 시간, max-lease-time, 여러 range, `pool`·`shared-network`·`group` 중첩, **임대 만료를 대상 서버 현재 시각과 비교**(지금은 `ends` 문자열 그대로, UTC 표기 없음), 풀별 임대 수·남은 주소, DHCP 이벤트 로그(`journalctl -u isc-dhcp-server` 의 DHCPDISCOVER/OFFER/REQUEST/ACK/NAK/RELEASE), Kea·dnsmasq 탐지("미지원" 표시) |
| 재사용 | 높음. 파서 보완 필요(§5 F-1, F-2) |

### 3.4 NFS

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/nfs`: `/etc/exports` + `/etc/exports.d/*.exports`(경로, 클라이언트 문자열, LAC 여부), **`exportfs -v` 적용 상태**(root, 경로·클라이언트·옵션), 2049/tcp 연결 상대(`ss`), 이 서버의 NFS 마운트(`findmnt`) |
| 기존 관리 | `nfs.export_add/remove`(`exports.d/lac.exports`, `exportfs -ra`), `nfs.mount`(클라이언트), `storage.umount` |
| 기존 GUI | 인프라 카드 → "NFS" → 설정된 공유, 적용 상태, 연결, 마운트 |
| 실제 CLI | `exportfs -v`, `exportfs -ra`, `ss -Htn state established '( sport = :2049 )'`, `findmnt -J -t nfs,nfs4`, `mount -t nfs` |
| 원격 | R |
| 검증 증거 | `tests/test_nfs.py` 4개, DB-01 `verify_nfs.py` 22/22(root_squash 실제 적용, ro 전환 후 쓰기 실패). **다른 서버를 클라이언트로 쓰는 경우는 미검증**(자기 자신이 클라이언트) |
| 누락 | 설정 ↔ 적용 비교(설정만 있음 / 적용만 있음 / 일치), 옵션 분해(rw/ro, root_squash, sync), NFS 로그(`nfs-server`, `rpc-mountd` 유닛), "원격 클라이언트의 마운트 상태는 이 서버에서 확인할 수 없음" 표기 |
| 재사용 | 매우 높음. 새 조회 없음(화면 재구성 + 로그) |

### 3.5 Samba

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/samba`: `testparm -s` 유효 공유(모든 매개변수) + global, LAC 블록, `pdbedit -L` 사용자(root), `smbstatus -S` 공유 연결(공유·PID·접속 주소, root) |
| 기존 관리 | `samba.share_add/remove`(`testparm` 사전 검사, `smbcontrol reload-config`), `samba.user_add/remove`(비밀번호는 stdin) |
| 기존 GUI | 인프라 카드 → "Samba" → 공유(read only / guest ok 배지), 사용자, 현재 연결 |
| 실제 CLI | `testparm -s`, `pdbedit -L`, `smbstatus -S`, `smbpasswd -a -s`, `smbcontrol smbd reload-config` |
| 원격 | R |
| 검증 증거 | DB-01 `verify_samba.py` 18/18(실제 smbclient 업로드), 원격 비밀번호 21/21 |
| 누락 | **세션**(`smbstatus -b`: 사용자·그룹·주소·프로토콜·암호화), **열린 파일**(`smbstatus -L`), 공유 경로의 Linux 권한·ACL 연결(기존 `/api/files/detail`·ACL 화면 재사용), 로그(`/var/log/samba/log.smbd`, 유닛 smbd) |
| 재사용 | 높음. `samba.read` 액션에 `smbstatus -b`, `-L` 단계 추가(root, core 변경) |

### 3.6 Nginx

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/nginx`: `web.nginx_dump`(root `nginx -T`) → server 블록(파일, listen, server_name, root, proxy_pass), sites-available/enabled, 설정 검사 결과. `GET /api/infra/http`: **대상 서버에서 실행한 실제 `curl`**(상태 코드, 시간, 연결 주소, Server 헤더) |
| 기존 관리 | `web.site_set`(정적 또는 리버스 프록시, 자체 서명 TLS 선택, `nginx -t` 실패 시 복원), `web.site_remove` |
| 기존 GUI | 인프라 카드 → "Nginx" → 사이트 목록, 추가·삭제, HTTP 요청 시험 |
| 실제 CLI | `nginx -T`, `nginx -t`, `systemctl reload nginx`, `curl`, `openssl req`(TLS) |
| 원격 | R |
| 검증 증거 | DB-01 `verify_web.py` 23/23(nginx → Tomcat 프록시, Tomcat 중지 시 502), `verify_nginx_tls.py` 16/16. 관리 서버에 설치됨(비활성), `637fccb` 에 관리 서버 실측 기록 |
| 누락 | TLS 인증서 경로·만료(`ssl_certificate` 는 덤프에 있음, 만료는 `openssl x509 -enddate` — 공개 인증서는 일반 권한), upstream 블록, 사이트별 접근·오류 로그 경로와 꼬리 보기, 프록시 대상별 "실측" 버튼 |
| 재사용 | 높음 |

### 3.7 Apache

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/apache`: `apache.vhosts`(root `apache2ctl -S`) → 주소·이름·파일·줄·별칭, 사이트 파일의 DocumentRoot·ProxyPass·Listen, available/enabled, 검사 결과 |
| 기존 관리 | `apache.site_set`(이름 기반 가상 호스트, Listen 충돌 거부, 실패 시 복원), `apache.site_remove` |
| 기존 GUI | 인프라 카드 → "Apache" |
| 실제 CLI | `apache2ctl -S`, `apache2ctl configtest`, `a2ensite`/`a2dissite`, `systemctl reload apache2` |
| 원격 | R |
| 검증 증거 | DB-01 `verify_apache.py` 29/29. 관리 서버에 설치·실행 중(`637fccb` 실측). **HTTPS 사이트 미검증** |
| 누락 | SSL(`SSLEngine`, `SSLCertificateFile`) 상태, 모듈 목록(`apache2ctl -M`), 로그 |
| 재사용 | 높음 |

### 3.8 Tomcat 9

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/tomcat`: `/var/lib/tomcat9/webapps` 목록(.war 여부, 압축 해제 여부), `systemctl is-active tomcat9` |
| 기존 관리 | `tomcat.deploy`(.war 복사, 압축 해제 시각 검증 + HTTP), `tomcat.undeploy` |
| 기존 GUI | 인프라 카드 → "Tomcat" |
| 실제 CLI | `ls webapps`, `cp`, `curl` |
| 원격 | R |
| 검증 증거 | DB-01 `verify_tomcat.py` 19/19. 관리 서버 미설치 |
| 누락 | **Connector·포트**(`/etc/tomcat9/server.xml`, 권한 640 → root 조회 필요), 버전, 앱별 실제 HTTP 응답(기존 `/api/infra/http` 재사용), 로그(`journalctl -u tomcat9`, `/var/log/tomcat9/`). Tomcat Manager API 는 쓰지 않는다(자격 증명 필요 — 기존 방식 유지) |
| 재사용 | 중간. 카탈로그가 `tomcat9` 고정(Ubuntu 22.04 기준) — 다른 배포판은 "미지원" 표시 필요 |

### 3.9 MariaDB

| 항목 | 내용 |
|---|---|
| 기존 조회 | `db.mariadb_read`(root, unix 소켓): 버전, 데이터베이스, 계정(user, host), bind_address·port·wsrep 변수, Uptime·Threads_connected·wsrep 상태, DB 단위 권한 |
| 기존 관리 | `db.mariadb_db_create/drop`, `db.mariadb_user_set/drop`(비밀번호 stdin), `db.mariadb_grant/revoke` |
| 기존 GUI | 인프라 카드 → "MariaDB" |
| 실제 CLI | `mariadb -N -B -e "…"`(root 소켓), `mariadb-admin ping` |
| 원격 | R |
| 검증 증거 | DB-01 `verify_mariadb.py` 29/29(실제 로그인으로 권한 확인, 비밀번호 비노출), `verify_web.py`. 관리 서버에 설치·실행 중(`637fccb` 실측) |
| 누락 | **연결 목록**(`information_schema.PROCESSLIST` 의 user·host·db·command·time — 질의 본문 `INFO` 는 민감할 수 있어 제외), **일반 복제 상태**(`SHOW REPLICA STATUS`; 지금은 Galera wsrep 만), 데이터베이스 크기, 오류 로그 |
| 재사용 | 높음. `MARIADB_SQL` 에 질의 추가(core 변경) |

### 3.10 시간 동기화 · 커널 파라미터

| 항목 | 내용 |
|---|---|
| 기존 조회 | `GET /api/infra/time`: `timedatectl show`, 활성 데몬(chrony / systemd-timesyncd), timesyncd 는 `timedatectl timesync-status`(서버·오프셋·지연·폴링), chrony 는 `chronyc -c sources`·`tracking`, allow 줄, 123/udp 열림. `GET /api/sysconf/time`: 시간대·현재 시각·시간대 목록. `GET /api/sysconf/sysctl`: 자주 쓰는 키(`COMMON`: ip_forward, tcp_syncookies, rp_filter, somaxconn, swappiness, dirty_ratio …) 또는 검색, 실제 값 ↔ 부팅 파일 값 |
| 기존 관리 | `time.set_ntp`, `time.source_add/remove`, `time.allow_add/remove`(chrony), `timezone.set`, `sysctl.set`(즉시 + 선택적 영속 `/etc/sysctl.d/` LAC 파일), `sysctl.unpersist` |
| 기존 GUI | 인프라 카드 → "시간 동기화". **커널과 시간**(`#/sysconf`) 화면의 탭 2개: sysctl 표, 시간대 |
| 실제 CLI | `timedatectl`, `chronyc`, `sysctl -w`, `sysctl -a -N` |
| 원격 | R |
| 검증 증거 | DB-01 `verify_time.py` 23/23(실제 NTP 요청 응답 확인), `verify_sysconf.py` |
| 누락 | 데이터는 충분. 문제는 배치: 시간대가 sysctl 과 같은 화면에, NTP 는 인프라 카드에 나뉘어 있다. ip_forward·swappiness 는 관련 화면(네트워크·스토리지)에서 보이지 않는다 |
| 재사용 | 매우 높음. 조회·액션 변경 없이 화면 재배치 |

## 4. 설정 편집기 연결 현황

편집 가능 경로(`textfile.EDITABLE_SYSTEM`)는 서비스 콘솔이 열어야 할 파일을 대부분 덮는다.

| 서비스 | 편집 가능 | 읽기 전용 또는 거부(의도) |
|---|---|---|
| SSH | `sshd_config`, `sshd_config.d/*.conf` | — |
| DNS | `named.conf.local`, `named.conf.options`, `db.*`, `/etc/bind/zones/*` | `named.conf` 본체(읽기 전용). `rndc.key` 같은 키 파일 |
| DHCP | `dhcpd.conf` | `/etc/default/isc-dhcp-server`(인터페이스는 액션으로만 바꿈) |
| NFS | `/etc/exports`, `exports.d/*.exports` | — |
| Samba | `smb.conf` | `/var/lib/samba/private`(거부) |
| Nginx / Apache | `nginx.conf`, `conf.d`, `sites-available`, `snippets` / `apache2.conf`, `ports.conf`, `sites-available`, `conf-available` | `sites-enabled` 링크(실제 파일을 편집) |
| Tomcat | `server.xml` | `tomcat-users.xml`(자격 증명 — 열지 않음, 유지) |
| MariaDB | `mariadb.conf.d/*.cnf` | `/etc/mysql/debian.cnf`(거부) |
| 시간 | `chrony.conf`, `chrony/conf.d`, `timesyncd.conf` | — |
| sysctl | `sysctl.conf`, `sysctl.d/*.conf` | — |

콘솔에서 "이 영역의 파일 열기" 같은 연결은 `openEditorModal(path, { target })` 호출 하나로 된다. 편집 가능 목록을 넓힐 필요는 없다.

## 5. 발견한 결함·위험 (이번 단계에서 고치지 않음)

| # | 내용 | 영향 | 계획 |
|---|---|---|---|
| F-1 | `dhcp.parse_conf` 는 `subnet … { (.*?) }` 처럼 가장 가까운 `}` 에서 끊는다. 서브넷 안에 `pool { }` 가 있으면 그 뒤의 옵션을 잃고, `shared-network` 는 해석하지 않는다. 전역 옵션·`max-lease-time` 도 읽지 않는다 | 직접 쓴 설정에서 일부만 보이는데 완전해 보임 | Task D0 에서 중괄호 깊이를 세는 파서로 교체, 해석 못한 구성은 "해석하지 못함" 으로 표시 |
| F-2 | 임대 `starts/ends` 를 문자열 그대로 보여 준다. dhcpd 는 기본으로 UTC 로 쓴다(`db-time-format local` 이 아니면). 만료 여부를 계산하지 않는다 | 학생이 지역 시각으로 오해, 만료된 임대를 유효로 오해 | D0: 대상 서버 시각과 비교해 "기록상 유효 / 만료" 계산, UTC 명시 |
| F-3 | `dns.parse_zones` 는 `view` 블록을 구분하지 못한다. 같은 영역이 view 마다 있으면 구분 없이 나열된다 | 잘못된 영역 정보 | D0: view 를 인식하고, view 가 있으면 view 이름을 함께 표시하거나 "view 구성은 읽기만 지원" 으로 표시 |
| F-4 | 서비스 상세가 격자 아래 공용 상자 하나에 그려진다(주소 없음) | 새로고침·북마크·뒤로 가기 불가, 강의 중 화면 전환 불편 | Phase B·C: `#/svc/<id>/<tab>` 콘솔 |
| F-5 | 인프라 읽기 처리기 약 300줄이 `lac/web/app.py` 안에 있다 | 콘솔 API 를 더하면 파일이 더 커짐 | Task C1: 동작 변경 없이 `lac/web/infra_api.py` 로 옮김 |
| F-6 | 카탈로그가 `tomcat9` 고정 | Ubuntu 24.04(tomcat10)에서 "미설치" 로 잘못 보일 수 있음 | 콘솔에서 "지원 범위: tomcat9" 명시. 지원 확대는 범위 밖 |
| F-7 | Samba 연결이 `smbstatus -S`(공유 연결)뿐 | 세션·열린 파일 없음 | D0 |
| O-4 | 원격 편집 시험 간헐 실패(`PROJECT_STATUS.md` O-4) | 콘솔 작업 중 회귀를 가릴 수 있음 | Task C0 에서 먼저 원인 조사 |

## 6. 검증 환경 현황 (2026-12-12, 읽기만 확인)

| 서비스 | 관리 서버 dev-linux-01 | 비고 |
|---|---|---|
| openssh-server | 설치·실행 | 읽기 비교 가능 |
| apache2 | 설치·실행 | 읽기 비교 가능 |
| nginx | 설치·비활성 | 설정 덤프 비교 가능 |
| mariadb-server | 설치·실행 | 읽기 비교 가능 |
| systemd-timesyncd | 실행 | 읽기 비교 가능 |
| bind9, isc-dhcp-server, nfs-kernel-server, samba, tomcat9, chrony | 미설치 | 관리 서버에는 설치하지 않는다(CLAUDE.md). **테스트 노드 필요** |

- 등록된 원격 서버가 없다. DB-01 기록은 과거 실측이다. DNS·DHCP·NFS·Samba·Tomcat·chrony 의 실측은 테스트 노드를 다시 등록해야 가능하다.
- DHCP 실험은 기존 `verify_dhcp.py` 처럼 veth + 네트워크 네임스페이스 격리만 쓴다. 관리망(ens32)에 DHCP·DNS 를 켜지 않는다.

## 7. 재사용 판단 요약

| 서비스 | 조회 | 변경 Action | 원격 | 새로 필요한 것 | core 변경 |
|---|---|---|---|---|---|
| SSH/SFTP | ✅ | ✅ | ✅ | 활성 세션 조회, 파일 ↔ 유효 비교 화면 | 없음 |
| DNS | ✅ | ✅ | ✅ | view·SOA·정/역방향 해석, 파일 ↔ 응답 비교 | 파서 보완 |
| DHCP | ✅ | ✅ | ✅ | 중첩 블록·전역 옵션 파서, 만료 계산, 이벤트 로그 | 파서 보완 |
| NFS | ✅ | ✅ | ✅ | 설정 ↔ 적용 비교 화면, 로그 | 없음 |
| Samba | 부분 | ✅ | ✅ | 세션·열린 파일, 권한·ACL 연결 | `samba.read` 확장 |
| Nginx / Apache | ✅ | ✅ | ✅ | TLS 상태·만료, 로그 | 없음 |
| Tomcat | 부분 | ✅ | ✅ | Connector(root), 앱별 HTTP | 읽기 액션 1개 추가 |
| MariaDB | ✅ | ✅ | ✅ | 연결 목록, 일반 복제 상태 | `MARIADB_SQL` 확장 |
| 시간 / sysctl | ✅ | ✅ | ✅ | 화면 재배치만 | 없음 |

core 변경(파서 3개, 읽기 액션 2개 확장, 1개 추가)은 **한 번에 묶는다.** `core_version()` 이 `lac/core` 전체를 해시하므로, core 를 바꿀 때마다 사용자가 `setup-privileged.sh` 를 다시 실행해야 하고 Trust Center 증거도 다시 맞춰야 한다.
