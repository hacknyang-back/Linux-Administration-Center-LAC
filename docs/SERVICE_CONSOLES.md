# 서비스별 전문 관리 콘솔 (v1.1.0)

요구사항: [REQUIREMENTS_SERVICE_CONSOLES.md](REQUIREMENTS_SERVICE_CONSOLES.md) · 조사: [SERVICE_CONSOLES_AUDIT.md](SERVICE_CONSOLES_AUDIT.md) ·
계획: [SERVICE_CONSOLES_PLAN.md](SERVICE_CONSOLES_PLAN.md). 이 문서는 **지금 구현된 것만** 적는다.

## 현재 범위

인프라 서비스 10종 모두에 전문 콘솔이 있다. "구현" 은 화면과 조회·기존 액션이 동작한다는 뜻이고, **실측** 열은 실제 서비스가 있는 서버에서
확인한 범위만 적는다. 손으로 작성한 fixture 로 본 화면은 실측이 아니다.

아래 표는 **첫 구현 시점**의 로컬 실측 범위다. 그 뒤 10종 모두를 실제 서비스를 올린 원격 노드에서 변경·비교까지 확인했다:
[REMOTE_NODE_VERIFICATION.md](REMOTE_NODE_VERIFICATION.md).

| 콘솔 | 탭 | 첫 구현 시점의 로컬 실측 (2026-12-12, 읽기만) |
|---|---|---|
| DNS (BIND9) | 개요 · 영역 · 레코드 · 질의 · 검사 · 로그 | 없음 (미설치) |
| DHCP (isc-dhcp-server) | 개요 · 주소 풀 · 임대 · 예약 · 로그 | 없음 (미설치) |
| 시간 동기화 | 개요 · 소스 · 날짜와 시간 · 로그 | timesyncd: 동기화 여부·시간대·서버가 `timedatectl` 과 일치. chrony 는 없음 |
| NFS | 개요 · 공유 · 연결과 마운트 · 로그 | 없음 (미설치) |
| Samba | 개요 · 공유 · 사용자 · 세션·열린 파일 · 로그 | 없음 (미설치) |
| Nginx | 개요 · 사이트 · HTTP 실측 · 로그 | 패키지·유닛 상태만 (중지 상태). 사이트 목록 비교는 미검증 |
| Apache | 개요 · 사이트 · HTTP 실측 · 로그 | 패키지·유닛 상태, 사이트 이름이 `apache2ctl -S` 와 일치 (기본 사이트 1개) |
| Tomcat (tomcat9) | 개요 · 커넥터 · 애플리케이션 · 로그 | 없음 (미설치) |
| MariaDB | 개요 · 데이터베이스 · 계정·권한 · 연결 · 복제 · 로그 | 패키지·유닛 상태. 데이터베이스 목록은 콘솔에서 읽었으나 직접 조회(root 필요)와 비교하지 못함. 복제·Galera 는 구성 없음 |
| SSH/SFTP | 개요 · 유효 설정 · Match·SFTP · 키 · 로그인·세션 | `who` 세션, `sshd -T` 포트가 실제로 열려 있음. Match·SFTP 제한 구성은 없음 |

## 화면 구조

* 진입: 인프라 서비스 개요(접속 / 네트워크 서비스 / 파일 공유 / 웹·WAS·DB 로 묶음)의 서비스 카드 → "전문 콘솔", 또는 `#/svc/<id>/<탭>`.
  왼쪽 메뉴는 늘지 않는다. 콘솔 위쪽에서 같은 묶음의 다른 콘솔로 이동한다.
* 위: 패키지 → systemd 유닛 → 포트, 설정 파일 열기·편집(공용 편집기), 설정 검사, 시작·중지·재시작, 미설치면 설치.
* 가운데: 서비스별 탭. 아래: 이 콘솔의 작업 기록(`#/audit?q=…`)과 데이터 출처 명령.
* NFS·시간 동기화는 서버 패키지가 없어도 보여 줄 것이 있으므로(클라이언트 마운트, timesyncd, 시간대) 탭을 유지하고 서버 미설치를 알린다.
* 860px 이하에서는 콘솔 표가 행 단위 블록이 되고 탭이 줄바꿈된다.

## 서비스별로 볼 수 있는 것

* **DNS**: 영역(view·방향·SOA), 레코드(영역 파일을 `named-checkzone` 으로 읽음), dig 질의(SRV·SOA 포함), "파일 ↔ 실제 응답" 비교, `named-checkconf`.
  응답마다 `aa` 플래그(이 서버가 권한 있는 서버로 답했는지), 응답한 서버, authority 절을 보여 준다.
* **DHCP**: 서브넷·pool 사용률, 임대의 유효 기간(대상 서버 시각 기준), 예약, journal 의 DHCP 메시지. 개요에 풀마다 남은 주소·router·DNS·임대 시간 표와
  최근 24시간 DHCP 메시지 5개. 서브넷 카드에서 `dhcpd.conf` 열기·편집.
* **NFS**: `/etc/exports`(+`exports.d`)의 설정과 `exportfs -v` 의 실제 공유를 (경로, 클라이언트) 단위로 대조(설정만·공유만·옵션 다름·알 수 없음),
  2049 연결, 클라이언트 마운트와 마운트/해제. 공유 행마다 그 줄이 있는 설정 파일 열기·편집.
* **Samba**: `testparm` 의 적용 설정, 공유 상세(디렉터리의 리눅스 권한), Samba 사용자, `smbstatus` 의 접속·세션·열린 파일.
  공유 상세에 **"누가 무엇을 할 수 있나"** 표: valid users 의 계정·그룹마다(없으면 소유자·소유 그룹·그 밖의 계정, guest ok 이면 guest 계정)
  smb.conf 가 허용하는 것(read only, read list, write list)과 폴더의 mode·ACL 이 허용하는 것(커널 순서: 소유자 → ACL 이름 있는 사용자(mask 적용) →
  그룹 → 기타, 폴더는 x 가 있어야 들어갈 수 있음)을 나란히 두고, 클라이언트가 겪을 결과를 적는다. 공유 탭의 "서버에 묻기" 는 이 서버가 자신에게
  보내는 실제 SMB 목록 요청(`smbclient -N -L //127.0.0.1 -g`)이다.
* **Nginx / Apache**: 서버가 읽은 사이트, listen·root·proxy, 인증서 만료까지 남은 일수, 사이트별 로그, `nginx -T`/`apache2ctl` 검사,
  선택한 서버에서 보내는 실제 HTTP 요청.
* **Tomcat**: `server.xml` 커넥터(비밀번호·secret 은 root 쪽에서 가림), 배포된 애플리케이션(`.war` 경로·시각), 애플리케이션별 실제 HTTP 확인,
  배포·재배포·해제, Tomcat 로그 파일(`catalina.*.log`, `localhost.*.log`, access log, `catalina.out` 중 종류별 최신).
  Tomcat Manager 와 `tomcat-users.xml` 은 사용하지 않는다.
* **MariaDB**: 데이터베이스(크기 포함)·계정(전역 권한 수준 포함)·DB 권한, 연결 목록(SQL 문장은 읽지 않음), 자원 카운터(최대 동시 연결·느린 쿼리·
  질의 수·접속 실패·버퍼 풀 데이터 — 서버 시작 이후 누적), 복제 상태, Galera. 기존 생성·삭제·권한 액션.
* **SSH/SFTP**: 파일에 적힌 값과 `sshd -T` 유효 값을 나란히(다르면 표시), 사용자 기준 평가(`-C user=`), Match 블록과 chroot 경로 점검,
  `authorized_keys` 키, 지금 로그인(`who`)·SSH TCP 연결(`ss`)·로그인 기록(`last`, `lastb`). `sshd_config` 를 직접 쓰는 버튼은 없다.
* **시간 동기화**: timesyncd 와 chrony 를 각자의 항목·단위 그대로 표시, chrony 소스·허용 네트워크, **대상 서버의 날짜·시간대와 시간대 변경**,
  실행 중인 클라이언트에 맞춘 **지금 동기화**(`time.sync_now`: chrony 는 `chronyc burst 4/4` → `waitsync` → `makestep`, timesyncd 는 재시작).
* 콘솔 위쪽의 상태는 토폴로지와 **같은 판정·같은 문구**다(`/api/infra` 의 `discovered`). Nginx·Apache·BIND·Samba 가 실행 중이면 reload 버튼이 있다.

## 커널 파라미터의 위치

자주 쓰는 `sysctl` 값은 관련 화면에 있고 같은 액션(`sysctl.set`, `sysctl.unpersist`)을 쓴다: 패킷 전달 = 네트워크 → 라우팅,
TCP·ICMP = 네트워크 → 고급, `vm.swappiness`·`vm.dirty_ratio` = 저장소 → 스왑. 전체 목록은 "커널 파라미터 (고급)" (`#/sysconf`) 이다.
이전의 `#/sysconf?tab=time` 링크는 시간 동기화 콘솔의 날짜와 시간 탭으로 간다.

## 데이터 출처 표시

| 칩 | 뜻 |
|---|---|
| 설정 파일 (점선) | 파일에 적힌 내용. 서비스가 읽었다는 증거가 아니다 |
| 적용 설정 (점선) | 프로그램 자체 검사기(`named-checkconf -p`, `testparm`, `nginx -T`, `sshd -T`)가 디스크에서 읽은 전체 설정. 실행 중인 프로세스가 읽었다는 증거는 아니다 |
| 실행 상태 (실선) | 화면을 불러올 때 실행 중인 시스템에서 읽음 |
| 실제 요청 (실선) | 실제 요청(dig, HTTP)을 보내 받은 응답 |
| 로그 기록 (점선) | 과거 기록. 지금 상태가 아니다 |

## 서비스 구조 그림 (S§17)

모든 콘솔 개요의 첫 카드는 그 서비스의 사슬을 그린다(`lac/static/js/svc/flow.js`).

| 콘솔 | 사슬 |
|---|---|
| DHCP | 서비스 → 서브넷(설정) → 주소 풀(설정, 읽은 풀의 남은 주소) → 임대(`dhcpd.leases` 기록) |
| DNS | 서비스 → 영역(적용 설정) → 레코드(설정) → 실제 응답(**아직 요청하지 않음** — 질의 탭에서 dig) |
| NFS | 서비스 → 공유(설정) → 허용 클라이언트(설정) → 연결된 클라이언트(실행 상태) |
| Samba | 서비스 → 공유(적용 설정) → 접속 허용 대상(valid users) → 세션(실행 상태) |
| Apache/Nginx | 서비스 → 가상 호스트(적용 설정) → 리버스 프록시 대상(적용 설정) → 실제 응답(**아직 요청하지 않음** — HTTP 실측 탭) |
| Tomcat | 서비스 → 커넥터(`server.xml`) → 애플리케이션(디스크의 배포) |
| MariaDB | 서비스 → 데이터베이스(실행 상태) → 연결(실행 상태) |
| SSH/SFTP | 클라이언트 → sshd → 허용 인증 방법(적용 설정) → 세션(Match·SFTP 제한 포함) |
| 시간 동기화 | 시간 소스 → 이 서버 → 제공 대상(chrony `allow`) |

**선의 종류가 근거를 뜻한다.**

| 선 | 뜻 |
|---|---|
| 실선 | 지금 실행 중인 시스템에서 관찰 (열린 TCP 연결, 응답한 시간 소스, 상태 명령) |
| 점선 | 설정·기록에서 유도 (`proxy_pass`, `allow`, 인증 로그). LISTEN 만 확인된 대상도 점선 |
| 점선 `?` | 확인 못 함 — 읽지 못했거나, 요청하지 않았거나, 다른 컴퓨터라 볼 수 없음 |
| 빨간 `×` | 이 서버 안의 대상 포트를 아무도 듣고 있지 않음을 관찰 |

읽지 못한 단계는 "알 수 없음 (읽지 못함)", 보내지 않은 요청은 "아직 요청하지 않음" 이며 0 이나 성공으로 그리지 않는다. 단계를 누르면 그 탭이 열린다.

### 관계 그림 (SSH · 시간 동기화 · 리버스 프록시)

`lac/web/relations.py` (판정) + `lac/static/js/svc/relations.js` (그리기). 토폴로지 실시간 탭의 "이 서버의 관계" 가 같은 값을 쓴다(`/api/infra/relations`).

* **리버스 프록시** — Nginx `proxy_pass`(`upstream` 블록 해석), Apache `ProxyPass`·`ProxyPassMatch`·`<Location>`(balancer 풀 해석)을 `ss -Htln`,
  `ss -Htn state established`, `ip -o addr show` 와 맞춘다. 프록시 관계는 설정에서 온 것이므로 **실선으로 그리지 않는다**: 대상 쪽에 *지금 연결 N개*
  (root 없이 읽어 어느 프로그램이 연 것인지는 모름) / *LISTEN* / *아무도 없음*(빨간 ×) / *확인 못 함* 을 적는다. 다른 컴퓨터의 대상은 열린 연결이
  없으면 확인 못 함이다. 그리지 못한 설정(블록 안 `include`, `stream`, Apache `RewriteRule [P]`·`SetHandler proxy:`·`Include`, 읽지 못한 파일)이
  있으면 "일부가 이 그림에 없음" 으로 알린다. Apache 는 가상 호스트 파일만 읽으므로 전역·`conf-enabled` 의 `ProxyPass` 는 보이지 않는다.
* **SSH** — 열린 연결마다, 같은 IP·포트의 `Accepted` 로그 기록이 있고 **그 기록을 남긴 sshd PID 가 아직 실행 중**일 때만 인증 방법·계정을 붙인다.
  로그를 읽을 수 없는 계정이면 "기록 없음" 이 아니라 "읽지 못함" 이다.
* **시간** — chrony 소스는 reach 값으로, timesyncd 서버는 받은 패킷 수로 실선을 정한다. 이 서버에 시간을 실제로 요청한 클라이언트는
  `chronyc clients`(root)가 필요하므로 "확인 못 함" 이다.

한계: 설정 파일 읽기 권한이 없으면 프록시 목록은 "알 수 없음" 이다. 연결은 열려 있는 순간만 보인다. `proxy_pass` 에 변수를 쓰면 대상을 해석하지 않는다.
SSH·시간·프록시 관계 그림은 원격 실측 노드의 sudo 규칙을 회수한 뒤에 추가되어, **서비스를 올린 원격 노드에서의 전체 실측은 하지 않았다**(자동 시험과 로컬 화면으로 확인).

## "읽지 못함" 은 "없음" 이 아니다

* 미설치 · 중지/실패 · 권한 필요 · 서버 연결 불가를 서로 다른 문구로 표시한다. 읽지 못한 목록은 "알 수 없음" 이고, "없습니다" 는 실제로 읽어서
  비어 있을 때만 쓴다(Samba 세션, MariaDB 각 조회, Tomcat 배포 목록, chrony 소스·allow 줄·123/udp, timesyncd 상태, 웹 사이트 목록과 읽지 못한
  Apache 사이트 파일, NFS 연결·마운트, SSH 연결·로그인 기록, 읽지 못한 `sshd_config.d` 파일이 있을 때의 Match 목록).
* 대상 서버는 콘솔을 연 시점에 고정된다. 늦게 온 이전 응답은 버리고, 서버를 바꾸면 화면을 새로 만든다. 다른 브라우저 탭의 선택은 영향을 주지 않는다.
* DNS: view 는 읽기만 한다(여러 view 에 있는 영역은 액션도 거부). 이 서버가 원본이 아닌 영역은 레코드를 만들지 않는다. `named-checkzone` 이 실패한
  영역은 빈 영역이 아니라 "읽지 못함" 이다.
* DNS: 서버에 view 가 하나라도 있으면 영역 추가를 거부한다(view 밖의 영역은 named 가 설정 전체를 거부하게 만든다). 동적 영역
  (`allow-update`·`update-policy`)은 저널까지 읽어 "동적" 으로 표시하고 레코드 추가·삭제를 거부한다. 서명 영역은 "서명" 으로 표시한다. 두 경우 모두
  파일에서 본 내용이 실제 응답과 다를 수 있다고 알린다.
* DHCP: 설정·임대 파일은 32 MB 까지 통째로 읽고, 더 크면 잘라 읽지 않고 "읽지 못함" 으로 표시한다. DHCP 메시지 목록은 기간 안의 최신 로그
  1000줄, 원문 로그는 최신 200줄이며, 잘렸으면 화면에 알린다.
* DHCP: 중괄호 깊이를 따라 `pool`·`shared-network`·`group` 을 읽는다. `include`·`failover`·`class`·`if` 등 이해하지 못한 구성과 `;` 가 빠진 문장은 목록으로 알리고,
  그럴 때는 주소 사용률을 계산하지 않는다. 임대 파일·로그를 읽지 못하면 0 으로 표시하지 않는다. 만료 전 임대를 "접속 중" 이라고 하지 않는다.
  `include` 파일의 내용은 따라가 읽지 않는다. Kea·dnsmasq 는 읽지 않고, 설치돼 있으면 그렇게 알린다.
* 복제(replica)가 구성되지 않은 MariaDB 는 "구성되어 있지 않음" 이며 "정상" 이 아니다.
* SSH 의 "파일의 값" 은 sshd 의 읽기 순서(먼저 나온 값, `Include` 위치, `Match` 이후 제외)를 따른다. `sshd_config.d` 밖을 가리키는 `Include` 는 따라가지 않는다.
  "다름" 은 `sshd -T` 가 스스로 바꿔 쓰는 것(공백, `prohibit-password`↔`without-password`, `2m`↔`120`)을 차이로 보지 않는다. `Match all` 뒤의 값은
  파일 열에서 읽지 않는다.

## root 조회와 헬퍼

root 조회는 설치된 root 헬퍼를 통해서만 한다(모두 읽기 전용으로 추가·확장: `samba.read`, `db.mariadb_read`, `tomcat.read`, 리뷰 후의 DNS·DHCP 해석).
`lac/core` 가 바뀌었으므로 헬퍼를 다시 설치해야 한다(`sudo bash scripts/setup-privileged.sh`). 관리 서버 dev-linux-01 의 헬퍼는 2026-12-12 19:19 에
설치돼 있고 프로젝트의 `lac/core` 와 같은 버전(`c5247071f695a30d`)임을 확인했다. **다른 컴퓨터에 배포할 때는 재설치가 필요**하며, 그 전에는 로컬
root 작업이 `permission_required` 로 거부된다. **2026-12-13 요구사항 대조 작업이 `lac/core` 를 다시 바꿨다**(`time.sync_now` 추가, 표를 읽지 못한
상태, 토폴로지의 서버 안 연결, 원격 백업 정리, Samba 권한 계산) — 관리 서버의 헬퍼도 다시 이전 버전이며 재설치 전까지 root 조회·작업은 거부된다.

## API

`GET /api/infra?only=<id>`, `/api/infra/ssh`, `/api/infra/ssh/sessions`, `/api/infra/nfs`, `/api/infra/samba`, `/api/infra/dns`,
`/api/infra/dns/query`, `/api/infra/dns/compare`, `/api/infra/time`, `/api/infra/dhcp`, `/api/infra/dhcp/events`, `/api/infra/nginx`,
`/api/infra/apache`, `/api/infra/mariadb`, `/api/infra/tomcat`, `/api/infra/http`, `/api/infra/samba/access?share=`, `/api/infra/samba/probe`
(처리기 `lac/web/infra_api.py`), 그리고 `GET /api/sysconf/sysctl?keys=`
(정확한 키 20개까지). 모두 조회이며, 변경은 기존 액션 경로(미리보기 → 실행 → 검증 → 감사)만 쓴다.

## 수업 예시

1. NFS: 터미널에서 `/etc/exports.d/` 에 파일을 만들고 `exportfs -ra` 전후로 "공유" 탭을 새로고침해 "설정만" → "설정됨·공유 중" 을 비교한다.
2. SSH: "유효 설정" 탭에서 파일의 값과 `sshd -T` 값이 다른 항목을 찾고, 사용자 이름을 넣어 Match 블록의 효과를 본다.
3. DNS: 레코드를 추가한 뒤 "파일 ↔ 실제 응답" 비교로 reload 전후를 본다.
4. MariaDB: 계정과 DB 권한을 만든 뒤 "계정·권한" 탭과 `SHOW GRANTS` 를 비교한다.

## 제한 사항

* 실제 서비스 확인은 원격 노드 1대에서 했다. 복제 중인 MariaDB, 노드 사이의 NFS·Samba·DNS 보조 서버처럼 여러 대가 필요한 구성은 확인하지 않았다
  ([REMOTE_NODE_VERIFICATION.md](REMOTE_NODE_VERIFICATION.md) §5).
* Samba 의 byte-range lock 표는 읽지 않는다(`smbstatus -L` 의 두 번째 표는 열린 파일로 세지 않는다). NFSv4 클라이언트별 상태는 연결 주소 수준까지다.
* HTTPS 사이트의 인증서가 `http{}` 수준에 있으면 TLS 열은 "HTTPS — 인증서는 상위 블록에 설정" 으로만 보인다(인증서 내용·만료일은 읽지 않음).
* DHCP 임대 상태는 `binding state` 를 따른다(active 이면서 끝 시각이 지나면 "만료"). abandoned 는 따로 세고 사용 중 수에 넣지 않는다.
  따옴표 안의 `}` 가 있는 임대(`uid "…}…"`)도 필드를 잃지 않는다.
* DNS: 여러 view 에 있는 영역은 편집을 거부하고, `in-view` 영역은 참조하는 view 이름만 보인다. 동적 영역의 레코드 편집은 거부한다.
  LAC 가 읽지 못한 영역 파일(권한)은 "읽지 못함" 이며 검사 실패가 아니다.
* SSH: `Match all` 은 처리하지 않는다. 포함 파일의 Match 는 그 파일에서 끝난다고 본다. 로그인 기록은 `reboot` 줄을 빼고, 콘솔에서의 로그인은
  "서버 본체(콘솔)" 로 보인다. 해석할 수 없는 `who` 줄은 버린다.
* 콘솔 작업 기록 링크(`#/audit?q=…&target=…`)는 그 서버의 기록만 보여 준다. 기록은 서버 **이름**으로 저장되므로 이름을 바꾸기 전의 기록은 걸러지지 않는다.
* 1366×768 에서 콘솔 탭은 화면 위쪽 절반에서 시작한다(헬퍼 안내 띠가 있으면 그 높이만큼 아래).
* Samba "누가 무엇을 할 수 있나" 는 공유 폴더 하나만 본다: 상위 폴더의 x 권한, smbpasswd 등록 여부, `%U` 같은 치환, `hosts allow` 는 판단하지
  않는다. `force user` 가 있으면 폴더 열은 그 계정 기준이고(화면에 표시), `force group` 은 그룹 목록에 더해 계산한다(주 그룹 교체는 근사).
  공유 경로가 심볼릭 링크이면 링크가 가리키는 폴더를 본다. smb.conf 를 읽지 못하면 "없는 공유" 가 아니라 비교 불가로 표시한다. getfacl 로 ACL 을 읽지 못하면 소유자·root 만 판단하고 나머지는 "알 수 없음" 이다. "서버에 묻기" 는 익명 목록
  요청이라 숨긴 공유(`$`, `browseable = no`)는 나오지 않고, 익명 목록을 막은 서버는 "접근 거부" 가 답이다. 둘 다 실제 Samba 서버에서는 확인하지 않았다.
* 서비스 구조 그림의 개수는 콘솔이 읽은 목록의 개수다. MariaDB 연결 수에는 LAC 자신의 조회 연결이 들어갈 수 있다.
* `time.sync_now` 는 관리 서버의 시계를 바꿀 수 있어 **실행하지 않았다**(미리보기만 확인). MariaDB 의 전역 권한·크기 SQL 은 헬퍼 재설치 전이라
  실제 DB 에서 실행해 보지 못했다.

## 검증

* `pytest`: 파서(`tests/test_service_parsers.py`, **손으로 작성한 fixture**), API(`tests/test_infra_api.py`, 일부는 127.0.0.1 임시 sshd 를 거친 실제 호출),
  기존 액션 보존·화면 문자열 로딩(`tests/test_consoles.py`), 비교 도구(`tests/test_compare_consoles.py`).
* `scripts/e2e_consoles.py`: 실제 부분(경로, 이 서버의 실제 서비스 상태, 편집기 열기, 연결 불가 서버, 대상 고정)과 fixture 부분(화면 상태, 새로고침,
  상세 패널, 7개 화면 크기·110%·한/영·밝게/어둡게). 스크린샷 이름의 `fixture-` 는 실측이 아니다.
* `scripts/compare_consoles.py`: 콘솔 API 와 서버의 명령을 값 단위로 비교(읽기 전용). 2026-12-12 결과 24항목: 같음 22, 다름 0, 미검증 2
  (Nginx 사이트 이름, MariaDB 데이터베이스 목록 — 직접 명령에 root 필요).
* `scripts/verify_dns.py`·`verify_dhcp.py`·`verify_nfs.py` 끝에 콘솔 확인 단계를 추가했으나 **테스트 노드가 없어 실행하지 않았다**.
* `scripts/verify_privileged.py --only infra` 는 관리 서버의 서비스를 바꾸므로 실행하지 않았다.
* 최종 결과(2026-12-12, `b480eda`): `pytest` 357 passed, `e2e_consoles.py` 407/407, `e2e_fleet.py` 34/34, `ui_audit.py` 322개 화면 문제 0.
* 전체 제품 감사 후(2026-12-12): `pytest` 397 passed, `e2e_consoles.py` 433/433(감사 확인 26개 추가: 서버 전환, 일괄 작업, 탐색기 소유자, 대시보드 실시간 표시,
  DHCP·DNS·Web·SSH·로그 화면, 1366×768 배치, 12px 미만 글자), `e2e_fleet.py` 34/34, `ui_audit.py --interact` 322개 화면 문제 0,
  `compare_consoles.py` 같음 20·다름 0·미검증 4(헬퍼가 이전 버전이라 root 조회 2건 거부) → 헬퍼 재설치 후 같음 22·다름 0·미검증 2
  (Nginx 사이트 이름, MariaDB 데이터베이스 목록 — 비교용 직접 명령에 root 필요).
* 요구사항 대조·최종 리뷰 수정 후(2026-12-13, `eda82f9`): `pytest` 430 passed, `e2e_consoles.py` 489/489, `e2e_fleet.py` 34/34,
  `ui_audit.py --interact` 322개 화면 문제 0(이 VM 에 DB-01 이 없어 로컬 대상 4개 변형: 1366·1440 어둡게·1920·390), 정적 분석은 이전과 같음.
  `compare_consoles.py` 는 다시 실행하지 않았다(헬퍼가 다시 이전 버전 — 재설치 후 실행해야 root 조회가 비교된다).
* 헬퍼 재설치 후(2026-12-13): `compare_consoles.py` 같음 22·다름 0·미검증 2. 로컬 ↔ 127.0.0.1 SSH(비밀번호 없는 sudo 없음) 조회 비교로
  권한 거절을 실패·없음으로 표시하던 결함을 고친 뒤 `pytest` 432 passed. 별도 원격 노드 실측은 [REMOTE_NODE_VERIFICATION.md](REMOTE_NODE_VERIFICATION.md).
