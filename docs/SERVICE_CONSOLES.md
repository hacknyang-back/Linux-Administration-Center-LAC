# 서비스별 전문 관리 콘솔 (v1.2.0 후보, 미게시)

요구사항: [REQUIREMENTS_SERVICE_CONSOLES.md](REQUIREMENTS_SERVICE_CONSOLES.md) · 조사: [SERVICE_CONSOLES_AUDIT.md](SERVICE_CONSOLES_AUDIT.md) ·
계획: [SERVICE_CONSOLES_PLAN.md](SERVICE_CONSOLES_PLAN.md). 이 문서는 **지금 구현된 것만** 적는다.

## 현재 범위

| 구분 | 상태 |
|---|---|
| 공통 콘솔 구조 (`#/svc/<id>/<탭>`) | 구현 |
| DNS (BIND9) 콘솔 | 구현. 실제 BIND 서버에서는 검증하지 않음 |
| DHCP (isc-dhcp-server) 콘솔 | 구현. 실제 DHCP 서버에서는 검증하지 않음 |
| 시간 동기화, NFS, Samba, Nginx, Apache, Tomcat, MariaDB, SSH 콘솔 | 미구현. 인프라 서비스 개요의 기존 패널을 그대로 쓴다 |

## 화면 구조

* 진입: 인프라 서비스 개요의 서비스 카드 → "전문 콘솔", 또는 `#/svc/dns`, `#/svc/dhcp`. 왼쪽 메뉴는 늘지 않는다.
* 위: 패키지 → systemd 유닛 → 포트, 설정 파일 열기·편집(공용 편집기), 설정 검사, 시작·중지·재시작, 미설치면 설치.
* 가운데: 서비스별 탭. 아래: 이 콘솔의 작업 기록(`#/audit?q=…`)과 데이터 출처 명령.
* DNS 탭: 개요 · 영역 · 레코드 · 질의 · 검사 · 로그. DHCP 탭: 개요 · 주소 풀 · 임대 · 예약 · 로그.

## 데이터 출처 표시

| 칩 | 뜻 |
|---|---|
| 설정 파일 (점선) | 파일에 적힌 내용. 서비스가 읽었다는 증거가 아니다 |
| 적용 설정 (점선) | 프로그램 자체 검사기(`named-checkconf -p`)가 디스크에서 읽은 전체 설정. 실행 중인 프로세스가 읽었다는 증거는 아니다 |
| 실행 상태 (실선) | 화면을 불러올 때 실행 중인 시스템에서 읽음 |
| 실제 요청 (실선) | 실제 요청(dig)을 보내 받은 응답 |
| 로그 기록 (점선) | 과거 기록. 지금 상태가 아니다 |

## "읽지 못함" 은 "없음" 이 아니다

* 미설치 · 중지/실패 · 권한 필요 · 서버 연결 불가를 서로 다른 문구로 표시한다.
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

## root 조회와 헬퍼

`lac/core` 가 바뀌었으므로 **설치된 root 헬퍼와 버전이 달라진다**. `sudo bash scripts/setup-privileged.sh` 를 다시 실행하기 전까지 로컬의 root 작업은
(새 조회뿐 아니라 기존 작업도) `permission_required` 로 거부된다.

이번에 추가·확장한 root 조회(모두 읽기 전용): `samba.read`(세션·열린 파일), `db.mariadb_read`(연결 목록 — SQL 문장 제외, 복제 상태),
`tomcat.read`(`server.xml`, 비밀번호·secret 속성은 root 쪽에서 가린 뒤 반환). Samba·MariaDB·Tomcat 의 새 값은 API 에만 있고 화면(콘솔)은 아직 없다.

## API

`GET /api/infra?only=<id>`, `GET /api/infra/dns` (view·방향·SOA 추가), `GET /api/infra/dns/compare`, `GET /api/infra/dhcp`
(유효 기간·사용률·읽기 실패 사유), `GET /api/infra/dhcp/events`. 처리기는 `lac/web/infra_api.py`.

## 검증

* `pytest`: 파서(`tests/test_service_parsers.py`, **손으로 작성한 fixture**), API(`tests/test_infra_api.py`, 일부는 127.0.0.1 임시 sshd 를 거친 실제 호출),
  기존 액션 보존(`tests/test_consoles.py`).
* `scripts/e2e_consoles.py`: 실제 부분(경로, 이 서버의 실제 서비스 상태, 대상 고정)과 fixture 부분(화면 상태·6개 화면 크기). 스크린샷 이름의 `fixture-` 는 실측이 아니다.
* 실제 CLI 비교: 이 서버에 설치된 것(`dpkg-query`·`systemctl`·`ss`)과 "미설치" 판정만 비교했다.
* **하지 않은 것**: BIND·dhcpd·smbd·복제 중인 MariaDB·Tomcat 이 있는 서버에서의 확인, DB-01 원격 확인(서버 등록 정보 없음), 갱신한 root 헬퍼에서의 확인.
