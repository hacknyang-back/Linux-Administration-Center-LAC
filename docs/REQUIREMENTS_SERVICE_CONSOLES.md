# 요구사항 원문 — 전문 관리 콘솔 (Service Administration & Educational Visualization Upgrade)

> 2026-12-12 사용자 지시 원문 보관본. 해석·조사 결과는 [SERVICE_CONSOLES_AUDIT.md](SERVICE_CONSOLES_AUDIT.md),
> 단계별 설계는 [SERVICE_CONSOLES_PLAN.md](SERVICE_CONSOLES_PLAN.md). 이 파일은 고치지 않는다(기록).

## 이번 세션 지시 (1차 아키텍처 분석 단계)

이번 작업의 기준 브랜치는 `feature/lac-v1.1-experience`이며 최신 커밋은 `bc6e250`입니다.

기존 v1.1 디자인 시스템, 중앙 통합 대시보드, 탭별 서버 선택 대상 고정 수정이 모두 포함되어 있습니다.

이 기준선에서 기존 Linux 관리 기능의 심층 분석과 전문 관리 콘솔 설계를 수행하세요.

현재 알려진 미해결 사항은 Trust Center 검증 상태 불일치, 실제 원격 서버 미검증, 원격 편집 테스트의 간헐 실패입니다.

이번 단계에서는 기존 기능 인벤토리와 상세 구현 계획만 작성하고, 대규모 코드 수정이나 GitHub Push·Release는 수행하지 마세요.

이어서 제공하는 전체 전문 관리 콘솔 개발 지시서를 분석 기준으로 사용하세요.
이번 작업은 HackNyang LAC 전문 관리 콘솔 개발의 1차 아키텍처 분석 단계입니다.

아래 제공하는 전체 개발 지시서를 읽고 현재 `feature/lac-fleet-overview` 브랜치의 실제 구현과 대조하세요.

이번 세션에서는 코드를 수정하거나 모든 기능을 한꺼번에 구현하지 마세요.

기존 Query·Action·API·UI·SSH·Ansible·Root Helper를 분석하고, 서비스별 기존 구현·누락 기능·재사용 계획을 정리하세요.

분석 결과와 Sonnet High가 이어서 개발할 수 있는 단계별 설계 문서를 LAC 저장소의 `docs/`에 작성하세요.

기존 Git 변경 사항을 보호하고 GitHub Push, Tag, Release는 수행하지 마세요.

---

# HackNyang LAC — Service Administration & Educational Visualization Upgrade

## Linux Infrastructure Service Management · Unified Operations UI · CLI ↔ GUI Consistency

### 0. 프로젝트 목표

HackNyang Linux Administration Center(LAC)는 실제 Linux 시스템을 관리하고, Linux CLI 실습에서 발생하는 시스템 변화를 강사가 시각적으로 설명할 수 있도록 개발된 도구다.

현재 LAC에는 이미 상당한 Linux 관리 기능이 구현되어 있다.

- 사용자·그룹·권한·ACL
- 패키지 설치·삭제·업데이트
- systemd 서비스 관리
- 네트워크·방화벽
- 파티션·RAID·LVM·Quota·Swap
- 파일·암호화·압축·백업
- SSH/SFTP
- DNS·DHCP
- NFS·Samba
- Apache·Nginx·Tomcat
- MariaDB
- 시간 동기화 및 sysctl
- 웹 터미널·감사 기록·토폴로지

그러나 실제 UI에서는 서비스별 기능이 여러 화면에 분산되거나, '인프라 서비스'의 설치 상태·systemd 유닛·포트 중심의 요약 카드에 압축되어 있다.

그 결과, 실제 기능이 충분히 구현되어 있음에도 사용자가 해당 기능을 발견하고 이해하며 활용하기 어려운 부분이 있다.

**이번 프로젝트의 핵심은 기존 Linux 관리 엔진을 다시 개발하는 것이 아니라, 구현된 기능을 서비스별 전문 관리 콘솔로 재구성하는 것이다.**

최종 목표:

**Linux 설정 파일 ↔ 실제 서비스 상태 ↔ 운영 데이터 ↔ LAC 관리 GUI ↔ 실제 CLI 검증**

Windows Server의 DNS Manager, DHCP Manager, Server Manager처럼 직관적인 관리 경험을 참고하되, Windows 기능을 모방하거나 Linux의 실제 동작을 가짜 데이터로 표현하지 않는다.

LAC는 어디까지나 실제 Linux 관리 도구이며 교육용 시각화 플랫폼이다.

---

# PART 01 — 기존 v1.1 작업 보호 및 기능 재조사

## 1. 선행 작업과 분리

현재 진행 중인 LAC v1.1.0 개선 프로젝트에는 다음 작업이 포함되어 있다.

- GUI Configuration Editor
- Adaptive File Explorer
- Live Service Topology
- 정식 Prompt 마스코트
- Juice-1 Premium UI/UX

이 작업과 충돌하지 않는다.

**기존 v1.1 작업이 끝나고 기능·보안·UI 검증이 완료된 후, 안정된 결과를 기준으로 이번 프로젝트를 수행한다.**

가능하면 기존 v1.1 개선 결과와 호환되는 별도 브랜치에서 작업한다.

기존 공개 릴리스 및 태그를 변경하지 않는다.

이번 변경은 후속 기능 릴리스 후보로 관리하며, 실제 버전 번호는 현재 프로젝트의 SemVer 정책과 진행 상태를 확인한 후 결정한다.

GitHub Push 및 Release 발행은 별도 승인 전까지 수행하지 않는다.

## 2. 기존 구현의 기능 인벤토리 작성

먼저 실제 LAC 소스를 분석한다.

주요 조사 대상:

- `lac/core/queries/`
- `lac/core/actions/`
- `lac/core/managed.py`
- 웹 API 및 인증·인가
- `lac/static/js/pages/`
- 공통 UI 컴포넌트
- 원격 SSH·Ansible 처리
- Privileged Helper
- 기존 테스트 및 검증 문서

실제 디렉터리 이름은 저장소에서 확인한다.

각 서비스별로 다음 항목을 조사하여 기능 매핑표를 작성한다.

| 분석 항목 | 확인할 내용 |
|---|---|
| 기존 조회 기능 | 현재 어떤 Linux 데이터까지 조회하는가 |
| 기존 관리 기능 | 설치·설정·변경·삭제·재시작 등 |
| 기존 GUI | 어떤 화면과 버튼에서 이용하는가 |
| 실제 CLI | 조회·관리 시 사용하는 명령 |
| 원격 지원 | 로컬·SSH·Ansible 구현 여부 |
| 검증 증거 | 테스트 및 실제 Linux 검증 이력 |
| 누락 요소 | 전문 관리 화면에 필요한 추가 데이터 |
| 재사용 판단 | 기존 코드를 그대로 활용할 수 있는가 |

**이미 구현한 Action·Query·API를 새로 중복 작성하지 않는다.**

같은 기능이 여러 곳에 있다면 공통화하고, 기존 동작을 보존한다.

조회 기능과 실제 변경 기능을 명확히 구분한다.

---

# PART 02 — LAC 전체 메뉴 및 정보 구조 개선

## 3. 현재 인프라 서비스 화면의 역할 재정의

기존 '인프라 서비스' 화면은 여러 Linux 서비스를 한눈에 확인하는 요약 화면으로 유지한다.

여기에는 다음 정보가 계속 나타나야 한다.

- 설치된 패키지
- systemd 유닛
- 실행·활성 상태
- 프로세스 및 PID
- 리스닝 포트
- 설정 파일
- 설치·시작·중지·재시작
- 설정 검사
- 로그
- 서비스별 관리 화면으로 이동

이 화면을 없애지 않는다.

다만 이 화면 하나에서 DNS·DHCP·NFS·Samba의 모든 상세 관리를 수행하도록 만들지 않는다.

**인프라 서비스 요약 → 개별 서비스 관리 콘솔 → 관련 Linux 파일·프로세스·상태 확인** 구조로 발전시킨다.

## 4. 서비스별 전문 관리 화면

다음 서비스들을 논리적으로 구분한다.

- SSH/SFTP
- DNS / BIND9
- DHCP
- NFS
- Samba
- Apache/Nginx
- Tomcat
- MariaDB
- NTP / 시간 동기화

좌측 메뉴를 무조건 늘리지 않는다.

서비스가 많아지면 인프라 서비스 내부 탐색 메뉴, 카테고리, 탭 등을 사용한다.

일반적인 Linux 관리 화면과 인프라 서비스 전용 화면을 구분한다.

전체 메뉴는 강사의 실제 수업 흐름을 기준으로 정리한다.

## 5. 커널과 시간 메뉴 재구성

현재 '커널과 시간'은 sysctl 파라미터와 시간 설정을 같은 최상위 화면에서 제공한다.

그러나 학생 교육 관점에서 모든 커널 파라미터를 하나의 표로 나열하는 방식은 효용이 제한적이다.

특히 다음 기능은 다른 관리 영역과 내용이 겹친다.

| 기능 | 권장 배치 |
|---|---|
| `net.ipv4.ip_forward` | 네트워크 → 라우팅 |
| TCP 관련 sysctl | 네트워크 → 고급 설정 |
| `vm.swappiness` | 스토리지 → 스왑 |
| 시스템 시간대 | 설정 → 날짜와 시간 |
| NTP/Chrony | 인프라 서비스 → 시간 동기화 |
| 전체 sysctl 탐색·설정 | 시스템 → 고급 설정 |

**기존 커널 관리 기능을 삭제하지 않는다.**

기존 sysctl 조회·수정·영속화 기능은 보존하고, 학생이 실제로 사용하는 주제와 연결한다.

최상위 '커널과 시간' 메뉴는 사용성 검토 후 고급 설정으로 이동하거나 재구성한다.

중복되는 기능은 하나의 공통 데이터 계층을 사용한다.

기존 북마크·라우팅 및 관련 링크도 가능하면 호환성을 유지한다.

---

# PART 03 — DHCP 전문 관리 콘솔

## 6. DHCP Manager

Windows Server DHCP 관리 콘솔과 유사한 직관성을 제공하되, 실제 Linux DHCP 서버의 구조를 기준으로 구현한다.

현재 LAC에서 지원하는 DHCP 구현과 실제 설정 경로를 먼저 확인한다.

기존 ISC DHCP 기능을 우선 재사용한다.

다른 DHCP 서버 구현은 탐지 가능 여부와 지원 범위를 구분한다.

### 6.1 대시보드

- DHCP 패키지 및 서비스 상태
- 리스닝 포트
- 설정 파일
- Subnet 및 IP Pool
- 기본·최대 임대 시간
- Router·DNS 등 주요 DHCP Option
- 유효한 임대 수
- 예약 주소
- 사용 가능한 주소
- 오류와 최근 DHCP 이벤트

실제 설정과 임대 기록을 해석해 표시한다.

주소 사용률은 풀·예약·제외 주소·임대 상태를 정확히 해석할 수 있는 경우에만 계산한다.

### 6.2 관리 탭

**주소 풀**

Subnet, Range, Gateway, DNS, Lease Time을 표시한다.

**임대 목록**

IP, MAC, Hostname, 임대 시작·만료, 유효 상태를 표시한다.

**예약 주소**

MAC 주소와 고정 IP 매핑을 확인한다.

**설정**

실제 DHCP 설정 파일과 연결한다.

**로그**

DHCPDISCOVER, DHCPOFFER, DHCPREQUEST, DHCPACK 등 확인 가능한 이벤트를 표시한다.

### 6.3 검증 조건

ISC DHCP의 설정 파일과 실제 Lease 데이터가 GUI와 일치해야 한다.

임대 기록이 있다고 클라이언트가 현재 온라인이라고 표시하지 않는다.

DHCP 서비스를 VMware 관리망에 무단 활성화하지 않는다.

실제 DHCP Discover/Offer/Request/ACK 실험은 격리 네트워크·네임스페이스·전용 테스트 환경에서 수행한다.

기존 DHCP 실측 시나리오를 우선 재사용한다.

---

# PART 04 — DNS 전문 관리 콘솔

## 7. DNS / BIND9 Manager

Windows Server DNS Manager처럼 Zone과 Resource Record를 탐색할 수 있는 화면을 제공한다.

기존 BIND9 설치·설정·검증 기능을 재사용한다.

### 7.1 Zone 탐색

- 정방향 조회 영역
- 역방향 조회 영역
- Primary / Secondary Zone
- Zone 파일 경로
- SOA Serial
- Zone 활성 상태
- Zone 유형 및 주요 옵션

실제 `named.conf` 및 include 구조를 고려한다.

### 7.2 Resource Record

실제 Zone의 다음 레코드를 표시한다.

- SOA
- NS
- A
- AAAA
- CNAME
- MX
- PTR
- TXT
- SRV 등 지원 가능한 유형

레코드 선택 시 이름, 유형, 값, TTL, 출처를 보여준다.

### 7.3 검증

- `named-checkconf`
- `named-checkzone`
- 실제 DNS 질의
- 응답 서버
- 응답 코드
- 실제 반환 레코드

**Zone 파일에 존재하는 데이터와 DNS 서버가 실제 응답하는 데이터를 구분한다.**

systemd-resolved 같은 로컬 Resolver와 BIND9 Authoritative DNS 서버를 혼동하지 않는다.

지원되지 않는 Zone 유형, 동적 업데이트, View, 복제 구조는 잘못 파싱해 임의의 정보를 표시하지 않는다.

기존 DNS 실습 및 검증 기능을 활용해 실제 Linux 결과와 비교한다.

---

# PART 05 — NFS 및 Samba

## 8. NFS Manager

기존 Export·마운트 기능을 통합한다.

관리 화면:

- NFS 서비스 상태
- `/etc/exports` 기반 공유 목록
- 실제 적용된 Export 상태
- 공유 경로
- 허용 클라이언트
- 읽기·쓰기 정책
- root_squash 등 주요 옵션
- 실제 마운트 상태
- NFS 관련 로그

서버의 Export 목록과 클라이언트의 실제 마운트 상태는 다른 데이터임을 명시한다.

관리 서버에서 확인할 수 없는 원격 클라이언트 상태는 확인되지 않았다고 표시한다.

기존 NFS 공유·마운트 Action과 Query를 재사용한다.

## 9. Samba Manager

기존 Samba 공유·계정 관리 기능을 재사용한다.

관리 화면:

- Samba 서비스 상태
- 공유 폴더 목록
- 실제 공유 경로
- 읽기·쓰기 정책
- 유효 사용자·그룹
- Guest 접근 정책
- 접속된 세션
- 열린 파일
- 공유 접근 검증 결과
- 관련 로그

`testparm`, `smbstatus` 등 실제 명령의 적용 가능성과 권한을 확인한다.

설정된 접근 권한과 실제 연결된 사용자는 구분한다.

Samba 설정과 Linux 파일시스템 권한·ACL의 관계도 시각적으로 연결한다.

---

# PART 06 — WEB / WAS / DB 전문 관리

## 10. Apache 및 Nginx

현재 구현된 사이트·VirtualHost·Reverse Proxy 기능을 조사한다.

전문 관리 화면에 다음 정보를 통합한다.

- 패키지와 서비스
- 활성 사이트
- VirtualHost / Server Block
- 도메인 및 리스닝 포트
- DocumentRoot
- Reverse Proxy 대상
- SSL/TLS 설정 상태
- 설정 검사
- Reload / Restart
- 접근·오류 로그

`apachectl -S`, Nginx 설정 및 실제 리스닝 상태 등을 적절하게 활용한다.

**웹서버 설정에 ProxyPass가 있다고 백엔드 연결이 실제 성공했다고 표시하지 않는다.**

실제 HTTP 요청 검증 결과와 설정 정보는 분리해서 표시한다.

## 11. Tomcat Manager

기존 WAR 배포 기능을 재사용한다.

- Tomcat 서비스
- Connector 및 포트
- 배포된 웹 애플리케이션
- WAR 파일과 배포 경로
- 애플리케이션 상태
- 배포·중지·재배포
- 오류 로그
- 실제 HTTP 응답 검사

Tomcat Manager API 등 추가 인증이 필요한 관리 기능은 기존 보안 모델과 호환성을 확인한다.

사용자 자격증명을 저장소나 코드에 하드코딩하지 않는다.

## 12. MariaDB Manager

LAC에 이미 있는 MariaDB 관리 기능을 먼저 조사한다.

새 데이터베이스 오케스트레이션 엔진을 만들지 않는다.

이번 범위는 Linux 운영 관점에서의 MariaDB 서비스 관리다.

- MariaDB 서비스 및 버전
- 리스닝 주소·포트
- 데이터베이스 목록
- 접속 현황
- 주요 자원 상태
- 로그
- 계정 및 권한 정보
- 복제 상태가 존재한다면 해당 상태

필요한 DB 인증·권한과 민감정보 취급을 확인한다.

권한이 없어 조회하지 못한 정보를 정상이라고 가정하지 않는다.

복제 기능이 구성되지 않은 단독 MariaDB에서 복제 상태를 정상 동작 중이라고 표시하지 않는다.

---

# PART 07 — SSH/SFTP 및 시간 동기화

## 13. SSH/SFTP Manager

현재 LAC의 SSH 설정·사용자 권한·키 관리 기능을 최대한 재사용한다.

하나의 화면에서 다음을 확인할 수 있게 한다.

- sshd 서비스 상태
- 리스닝 주소·포트
- 실제 적용된 sshd 설정
- 사용자별 authorized_keys 관리
- SFTP 설정
- Chroot 구성
- 로그인 성공·실패 이력
- 실제 활성 세션
- 설정 검사
- 변경 후 안전한 적용

SSH 설정 파일의 문자값과 실제 유효 설정을 구분한다.

필요한 경우 `sshd -T` 등의 조회 결과를 사용한다.

사용자별 Match 규칙은 실제 적용 조건을 고려한다.

SSH 변경은 접속 장애를 일으킬 수 있으므로 기존 안전장치와 롤백 정책을 유지한다.

## 14. Time Sync / NTP Manager

현재의 '커널과 시간'에서 시간 관련 기능을 분리해 전문 화면으로 구성한다.

- 현재 시스템 시간
- 시간대
- NTP 활성 여부
- timesyncd / chrony 상태
- 동기화 소스
- 마지막 동기화 정보
- 오프셋 및 지연 등 실제 확인 가능한 지표
- 동기화 실패 상태
- 시간 동기화 실행

실제 설치된 시간 동기화 도구에 따라 표시할 정보를 결정한다.

timesyncd, chrony의 데이터 구조가 다르므로 무조건 동일한 값을 제공한다고 가정하지 않는다.

커널 파라미터 설정은 별도의 고급 시스템 설정 화면으로 이동한다.

---

# PART 08 — 공통 서비스 관리 UI

## 15. 모든 전문 관리 화면의 공통 구조

각 서비스 화면에 공통적인 관리 경험을 제공한다.

권장 구조:

**상단 서비스 요약**

- 대상 Linux 서버
- 설치 여부
- 서비스 상태
- 주요 포트
- 버전
- 설정 파일

**중앙 전문 관리 영역**

- 서비스별 실제 운영 객체
- 설정
- 관계
- 주요 데이터
- 상태

**하단 또는 상세 패널**

- 실제 CLI 데이터 출처
- 로그
- 설정 검사
- 변경 작업
- 실행 결과
- 감사 기록

공통 구조는 유지하되 모든 서비스에 억지로 똑같은 탭을 만들지 않는다.

DNS에는 Zone/Record, DHCP에는 Pool/Lease, Samba에는 Share/Session처럼 서비스의 특성에 맞춰 구성한다.

## 16. GUI 설정 편집기 연결

v1.1.0에서 구현하는 GUI Configuration Editor를 재사용한다.

예시:

DNS Zone 선택 → 관련 설정 파일 열기

DHCP Pool 선택 → 관련 dhcpd.conf 설정 확인

Apache VirtualHost 선택 → 사이트 설정 열기

Samba 공유 선택 → smb.conf 관련 설정 확인

NFS Export 선택 → exports 관련 설정 확인

파일을 열거나 수정할 때는 v1.1 편집기의 기존 권한·충돌 감지·백업·검증 정책을 그대로 적용한다.

**서비스 전용 GUI가 편집기의 보안 보호를 우회하는 별도 파일 수정 경로를 만들지 않는다.**

## 17. 공통 시각화

실제 조회 데이터를 이용해 서비스 구조를 표현한다.

예시:

- DHCP Server → Subnet → Pool → Lease
- DNS Server → Zone → Record → 실제 질의 결과
- NFS Server → Export → 허용 클라이언트
- Samba Server → Share → 권한 → 실제 세션
- Apache/Nginx → VirtualHost → Reverse Proxy → 실제 연결
- Tomcat → Connector → Application
- MariaDB → Service → Database → Connection

가상의 연결이나 클라이언트를 실제 운영 상태로 표시하지 않는다.

설정 기반 관계와 실측 연결을 시각적으로 구분한다.

---

# PART 09 — Juice-1 및 UI/UX 설계

## 18. 기존 디자인 방향 유지

현재 LAC는 깨끗한 밝은 배경과 단순한 관리 콘솔 구조를 사용한다.

후속 전문 관리 화면 역시 이 디자인 시스템을 기반으로 한다.

v1.1의 Juice-1 디자인 결과를 우선 재사용한다.

새로운 화면을 추가한다는 이유로 LAC 전체를 다시 디자인하지 않는다.

## 19. Juice-1 활용

Juice-1 연결과 Skill이 실제 사용 가능한 경우 다음 화면의 전문 디자인 시안을 생성한다.

- DNS Manager
- DHCP Manager
- NFS/Samba Manager
- WEB/WAS/DB Manager
- 인프라 서비스 Overview

실제 구현된 기능과 데이터 구조를 기반으로 시안을 생성한다.

Juice-1이 생성한 HTML을 무조건 덮어쓰지 않는다.

Claude Code가 기존 FastAPI·HTML/CSS/Vanilla JavaScript 구조에 맞게 통합한다.

Juice-1이 연결되지 않았다면 연결되지 않았다고 기록하고, 사용 가능한 기존 디자인 시스템으로 작업을 이어간다.

미사용 도구를 사용했다고 보고하지 않는다.

## 20. 가독성

- 1366×768
- 1440×900
- 1920×1080
- 390px 모바일
- 100% 및 110% 브라우저 배율
- 라이트·다크 테마
- 한국어·영어

실제 강의실 프로젝터에서 텍스트를 읽기 쉽도록 구성한다.

데이터를 더 많이 표시하기 위해 무조건 글씨를 작게 만들지 않는다.

정보 계층, 여백, 패널, 탭과 상세보기로 해결한다.

---

# PART 10 — 보안 및 실제 검증

## 21. 기존 Security Assurance 유지

새로운 서비스 관리 화면은 기존 보안 구조를 따라야 한다.

- 웹 인증·세션·CSRF
- 입력값 검증
- 경로 검증
- SSH 호스트 키 검증
- Ansible 실행 경계
- root helper 허용 목록
- 감사 기록
- 민감정보 보호
- 권한 없는 작업 차단

조회 기능 확장과 시스템 변경 작업을 구분한다.

단순한 GUI 개선을 위해 root 권한이나 관리 API 권한을 확대하지 않는다.

## 22. 실제 Linux CLI와 비교

각 전문 관리 화면의 핵심 데이터는 실제 Linux 명령 및 시스템 정보와 비교한다.

예시:

- DNS: 설정 파일·Zone 검사·실제 DNS 질의
- DHCP: 설정 파일·임대 DB·서비스 로그
- NFS: Export 설정·적용 상태·클라이언트 마운트
- Samba: 설정 검증·공유·실제 세션
- Apache/Nginx: VirtualHost·설정 검사·HTTP 요청
- Tomcat: 배포 상태·로그·HTTP 응답
- MariaDB: 서비스·SQL 조회·실제 접속
- SSH: sshd 유효 설정·접속 로그
- NTP: timedatectl·chrony/timesyncd

GUI의 정보와 실제 CLI 결과가 다르면 원인을 분석해 수정한다.

단, CLI 명령마다 시점·권한·데이터 의미가 다를 수 있으므로 단순 문자열 비교만으로 오류를 판단하지 않는다.

## 23. 안전한 테스트

실제 시스템에 영향을 주는 DNS·DHCP·네트워크 실험은 격리 환경에서 진행한다.

기존 관리망의 DNS나 DHCP를 임의로 변경하지 않는다.

실제 원격 서버가 필요한 검증은 사용 가능한 테스트 노드를 확인한다.

운영 데이터와 관리자 설정을 보호한다.

테스트 계정·공유·DB·설정은 별도 이름과 경로를 사용하고 종료 시 정리한다.

서비스가 설치되지 않은 경우 GUI에는 '미설치'를 명확히 표시한다.

없는 운영 데이터를 가짜로 만들어 정상처럼 보여주지 않는다.

## 24. 테스트 범위

변경된 기능의 단위 테스트, API 테스트, 브라우저 테스트를 수행한다.

기존에 검증된 전체 RAID/LVM 등 관련 없는 기능의 실측을 무조건 반복하지 않는다.

공통 컴포넌트나 인증·권한 계층을 변경한 경우 영향 범위를 넓혀 회귀 테스트한다.

Playwright로 전문 관리 화면의 탭, 목록, 선택, 상세보기, 오류 처리, 반응형 레이아웃을 점검한다.

기존 기능을 제거하거나 테스트 조건을 약화시켜 PASS를 만들지 않는다.

---

# PART 11 — 수행 순서와 최종 산출물

## 25. 단계별 진행

**Phase A — Existing Capability Audit**

기존 Query·Action·API·UI 기능을 전수 조사하고 서비스별 재사용 가능 기능과 누락 정보를 확인한다.

**Phase B — Information Architecture**

인프라 서비스 Overview, 전문 관리 화면, 커널과 시간 재배치, 메뉴 구조를 정리한다.

**Phase C — Common Service Workspace**

공통 서비스 상태·설정·검증·로그·데이터 출처 UI를 구현한다.

**Phase D — Service Managers**

서비스별 기능을 기존 구현을 최대한 재활용해 통합한다.

구현 순서는 다음을 우선한다.

DNS/DHCP → NFS/Samba → Apache/Nginx/Tomcat → SSH/SFTP/NTP → MariaDB.

다만 실제 코드 재사용도와 안전한 테스트 환경에 따라 작업 순서를 조정할 수 있다.

**Phase E — Juice-1 Design Integration**

기존 v1.1 디자인 시스템과 통합하고 전문 관리 화면의 시각적 품질을 개선한다.

**Phase F — Real-System Verification**

실제 Linux 상태와 GUI를 비교하고, 변경 기능과 관련된 보안 및 회귀 테스트를 수행한다.

**Phase G — Documentation & Local Git**

검증 결과·기능 변경·제한 사항·향후 과제를 문서화하고 로컬 커밋한다.

GitHub Push 및 Release는 사용자가 승인한 이후에만 수행한다.

## 26. 최종 완료 기준

다음 조건을 충족해야 한다.

1. 기존 인프라 서비스 Overview를 보존했다.
2. 기존 기능을 재사용하고 불필요한 중복 코드를 만들지 않았다.
3. DNS·DHCP 등 서비스별 전문 관리 화면이 존재한다.
4. 실제 서비스 설정과 운영 데이터가 구분되어 표시된다.
5. 실제 Linux CLI와 GUI의 핵심 정보가 일치한다.
6. 사용 가능한 기존 Action이 전문 관리 화면에서 연결된다.
7. 설정 편집은 v1.1 GUI 편집기 보안 정책을 따른다.
8. 커널과 시간 기능이 교육 흐름에 맞게 재배치되었다.
9. 서비스 미설치·비활성·오류·조회 권한 부족 상태를 정확히 표현한다.
10. 실제 시스템 검증과 Playwright 검사를 완료했다.
11. 보안 경계 및 기존 관리 기능의 회귀 검증을 수행했다.
12. 문서와 Git 상태가 정리되었다.

검증할 환경이 없어 수행하지 못한 항목은 미검증으로 명시한다.

## 27. 최종 보고 형식

작업 완료 시 다음 내용을 한국어로 보고한다.

- 기존 기능 인벤토리와 재사용 결과
- 새 메뉴 및 서비스별 관리 화면 구조
- 서비스별 추가·개선 기능
- GUI 설정 편집기 연동 결과
- CLI와 GUI의 실제 비교 증거
- Juice-1 디자인 적용 여부
- Playwright 및 자동 테스트 결과
- 실제 Linux 검증 결과
- 보안 검사 및 수정 사항
- 남은 미검증 항목
- Git 커밋과 변경 파일
- 다음 릴리스 후보 상태

---

# 최종 실행 원칙

**이번 프로젝트는 새로운 Linux 관리 프로그램을 다시 만드는 것이 아니다.**

이미 구현된 LAC의 조회·관리 기능을 서비스별 전문 UI로 연결하고, 강사가 Linux CLI 실습의 실제 결과를 시각적으로 설명할 수 있도록 완성도를 높이는 작업이다.

화면이 아름다운 것도 중요하지만, 모든 데이터는 실제 Linux 상태에 근거해야 한다.

설정 파일에 적힌 값, systemd 실행 상태, 운영 데이터, 실제 네트워크 응답을 혼동하지 않는다.

기존 관리 기능을 훼손하거나 보안 경계를 우회하지 않는다.

현재 진행 중인 v1.1 개발이 완료되기 전에는 기존 작업을 중단하거나 충돌하는 변경을 시작하지 않는다.

v1.1 기준선이 안정화된 후 이 지시서에 따라 후속 개발을 진행한다.

최종 목표는 **Linux 서버에서 실제로 일어나는 일을 누구나 이해할 수 있는 전문 관리 GUI로 보여주는 HackNyang LAC**다.
