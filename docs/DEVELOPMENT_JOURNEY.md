# HackNyang LAC — 개발 역사 (Development Journey)

2026-12-04 최초 요청서에서 2026-12-13 v1.1.0 출시까지의 기록이다. 그 뒤의 v1.2.0~v1.2.3 은 [§3](#3-연대기-한눈에) 의 표에 요약만 있고, 자세한 내용은 [CHANGELOG.md](../CHANGELOG.md) 와 [DEV_LOG.md](../DEV_LOG.md) 에 있다. 각 시기의 **당시 문서·커밋**을 근거로 정리했고, 근거가 없는 내용은 채우지 않았다.

| 표시 | 뜻 |
|---|---|
| (표시 없음) | 저장소의 문서·커밋에 적힌 내용. 각 절 끝의 "근거"에서 확인할 수 있다 |
| **추정** | 기록에서 직접 말하지 않는, 이 문서를 정리하며 붙인 해석 |
| **기록 없음** | 조사한 범위에서 원본을 찾지 못한 것 |

검증 수치는 **그 시점의 코드에 대한 결과**다. v1.1.0 출시 코드의 결과는 [§7](#7-실제-linux-에서-검증한-것과-하지-못한-것)에 따로 적었다.

- [1. 시작점과 목적](#1-시작점과-목적)
- [2. "Phase" 번호에 대하여](#2-phase-번호에-대하여)
- [3. 연대기 한눈에](#3-연대기-한눈에)
- [4. 최초 개발과 첫 공개 (12-04 ~ 12-07)](#4-최초-개발과-첫-공개-12-04--12-07)
- [5. Phase 4 · 5 · 6 과 v1.0.x (12-09 ~ 12-11)](#5-phase-4--5--6-과-v10x-12-09--12-11)
- [6. v1.1.0 (12-12 ~ 12-13)](#6-v110-12-12--12-13)
- [7. 실제 Linux 에서 검증한 것과 하지 못한 것](#7-실제-linux-에서-검증한-것과-하지-못한-것)
- [8. 지금의 LAC 와 활용](#8-지금의-lac-와-활용)
- [9. 남아 있지 않은 기록](#9-남아-있지-않은-기록)

## 1. 시작점과 목적

2026-12-04 의 최초 요청서 [REQUIREMENTS.md](REQUIREMENTS.md) §1 은 LAC 를 이렇게 정의한다.

> Windows Admin Center처럼 Linux를 직관적으로 관리하는 현대적이고 아름다운 Web GUI이며, GUI 작업이 어떤 Linux 명령어와 연결되는지
> 학습할 수 있는 교육용 도구이기도 하다. 가상 데이터 대시보드나 디자인 시뮬레이션이 아니라 실제 Linux 시스템을 관리하는 프로그램이어야 한다.
> 개인 관리 도구이자 클라우드 인프라·정보보안 교육 프로젝트의 레퍼런스 구현으로 사용한다.

같은 요청서가 처음부터 정한 것들이 지금까지 LAC 의 뼈대다.

- **18개 관리 영역**: 대시보드, 사용자, 그룹, 권한, 네트워크, 방화벽, 프로세스·포트, 서비스, 로그, 패키지, 스케줄러, 스토리지, 암호화, 압축, 백업, 무결성, 명령어 가이드, 감사
- **GUI ↔ CLI 연결**: 실행 예정 명령 → 실제 실행 명령 → 출력·종료 코드 → 검증 명령과 결과. 실행하지 않은 명령을 실행한 것처럼 보이지 않는다
- **확장을 위한 설계 규칙**: 단일 실행 계층(argv, `shell=True` 없음), Action 레지스트리, 공통 결과 모델, 설정·데이터 분리, Web·TUI 가 같은 core 사용
- **권한 분리**: 웹은 root 로 돌지 않고, root 작업은 root 소유 헬퍼가 등록된 작업만 받는다

2026-12-09 의 확장 지시서 [REQUIREMENTS_PHASE4_6.md](REQUIREMENTS_PHASE4_6.md) §1 은 정체성을 한 번 더 못 박았다. LAC 는 **교재를 따라 하는 시뮬레이터가 아니라**
실제 서버를 조회·설정·운영하는 범용 관리 프로그램이며, 학생은 교재와 터미널로 명령을 배우고 LAC 는 같은 서버의 실제 상태·구조·검증 결과를 보여 준다.

## 2. "Phase" 번호에 대하여

초기 개발을 "Phase 1~10" 으로 정리할 수 있는지 확인하기 위해 이 저장소의 모든 Git 객체, GitHub 원격 저장소와 Release, 개발 노드의 과거 작업 폴더와
세션 기록을 조사했다(2026-12-13). **원본 기록에 정의된 Phase 번호는 4·5·6 세 개뿐이다.**

| Phase | 원래 명칭·목표 | 실제 구현 | 상태 | 원본 |
|---|---|---|---|---|
| 1 | **기록 없음** | — | — | — |
| 2 | **기록 없음** | — | — | — |
| 3 | **기록 없음** | — | — | — |
| **4** | Ansible 기반 다중 Linux 서버 중앙 관리 | 서버 인벤토리, 호스트 키 신뢰, SSH 조회·검증 + Ansible 변경, 원격 터미널, 대상 서버 내부 롤백, 토폴로지 | **완료** — 원격 노드 1대 실측 | [§5.1](#51-phase-4--다중-서버-중앙-관리-12-09) |
| **5** | Tailscale 외부 스마트폰 접속 | Tailscale Serve HTTPS 접속 경로 | **접속 경로 완료** — 모바일 사용성 점검은 남음 | [§5.2](#52-phase-5--tailscale-원격-접속-12-09) |
| **6** | LAC 를 Docker 이미지·Compose 로 배포 | 없음(호환성만 설계에 반영) | **구현하지 않음(보류)** | [§5.3](#53-phase-6--docker-배포-계획만) |
| 7 | **기록 없음** | — | — | — |
| 8 | **기록 없음** | — | — | — |
| 9 | **기록 없음** | — | — | — |
| 10 | **기록 없음** | — | — | — |

- **추정**: 확장 지시서가 번호를 4 부터 시작하므로 그 전의 Standalone 개발(12-04~07)이 Phase 1~3 에 해당했을 수 있다. 그러나 그것을 셋으로 나눈 기록이 없어
  번호를 배정하지 않는다. 최초 요청서 §12 는 오히려 "Phase를 많이 만들거나 계획만 반복해서 쓰지 않는다" 고 적었다.
- 아래 번호 체계들은 **원래의 Phase 가 아니다.** 섞지 않는다.

| 번호 체계 | 어디서 쓰였나 |
|---|---|
| 우선순위 P0~P6 | 확장 지시서 §7. "Phase 4·5·6 와 혼동하지 않는다" 고 명시 — [§5](#5-phase-4--5--6-과-v10x-12-09--12-11)에 표 |
| 제품 완성도 보강 ①~⑰ | 2026-12-09~10 의 작업 일련번호([PROJECT_STATUS.md](../PROJECT_STATUS.md)) |
| STEP 06 · 07 | 2026-12-11 마무리 단계(v1.0.0 기준선, v1.0.1 패키징) |
| v1.1 지시서의 Phase 0~6 | 2026-12-12 v1.1 작업 계획(편집기·탐색기·토폴로지·브랜드·디자인·통합 검증). 원문은 저장소 밖 |
| 통합 대시보드 문서의 Phase 1·2 | [FLEET_OVERVIEW.md](FLEET_OVERVIEW.md) 안의 "조사·설계" 소제목 |

## 3. 연대기 한눈에

| 날짜 | 시기 | 결과 | 공개 기록 |
|---|---|---|---|
| 12-04 | 최초 요청서, Standalone 18개 영역, 디자인 시스템 | 첫 동작 제품 | [REQUIREMENTS.md](REQUIREMENTS.md) |
| 12-07 | 학생용 설치·배포 검수, GitHub 첫 공개 | 커밋 [`d9cc6ba`](https://github.com/hacknyang-back/linux-administration-center/commit/d9cc6ba) · [`720f65f`](https://github.com/hacknyang-back/linux-administration-center/commit/720f65f) | |
| 12-09 | Phase 4(중앙 관리), Phase 5(Tailscale), 운영 영역 확장 ①~⑪ | 원격 노드 실측 시작 | [REQUIREMENTS_PHASE4_6.md](REQUIREMENTS_PHASE4_6.md) |
| 12-10 | 확장 ⑫~⑰ 와 후속 기능, UI/UX 품질 개선 | | |
| 12-11 | Security Assurance & Trust, v1.0.0 기준선, **v1.0.1 출시** | [Release v1.0.1](https://github.com/hacknyang-back/linux-administration-center/releases/tag/v1.0.1) | |
| 12-12 | 설정 편집기·탐색기·토폴로지·브랜드, 디자인 시스템, 통합 대시보드, 서비스 콘솔 10종, 전체 제품 감사 | | |
| 12-13 | 요구사항 대조, 실제 원격 노드 검증, 관계 시각화, **v1.1.0 출시** | [Release v1.1.0](https://github.com/hacknyang-back/linux-administration-center/releases/tag/v1.1.0) | |
| 12-16~17 | Ember·Orbit 디자인, 기본 포트 18710, 1차 성능·경량화 개선, **v1.2.0 출시** | [Release v1.2.0](https://github.com/hacknyang-back/linux-administration-center/releases/tag/v1.2.0) | [PERFORMANCE.md](PERFORMANCE.md) 1~7장 |
| 12-17 | 학원 노드 실측, 2차 성능 개선, systemd 병목 해결, **v1.2.1 출시** | [Release v1.2.1](https://github.com/hacknyang-back/linux-administration-center/releases/tag/v1.2.1) | [PERFORMANCE.md](PERFORMANCE.md) 8장 |
| 12-23 | 보안 점검, 결함 17건 수정, **v1.2.2 출시** | [Release v1.2.2](https://github.com/hacknyang-back/linux-administration-center/releases/tag/v1.2.2) | [VERIFICATION.md](../VERIFICATION.md) "v1.2.2 release" |
| 12-23 | 업데이트 안내 수정, **v1.2.3 출시** | [Release v1.2.3](https://github.com/hacknyang-back/linux-administration-center/releases/tag/v1.2.3) | [VERIFICATION.md](../VERIFICATION.md) "v1.2.3 release" |

## 4. 최초 개발과 첫 공개 (12-04 ~ 12-07)

### 4.1 Standalone 제품 (2026-12-04)

**목표** — Ubuntu 22.04 한 대를 18개 영역에서 실제로 관리하고 GUI-CLI 연결을 보여 준다. 1순위는 사용자·그룹·멤버십·파일 탐색·권한·압축·명령어 표시.

**구현**
- core: 실행기(argv 전용), 레지스트리, Runner(검증 → 보호 규칙 → 사전 점검 → 계획 → 로컬/헬퍼 → 검증 → 감사), 감사 로그, root 헬퍼 프로토콜, 보호 규칙
- 18개 영역 전부의 작업 74개(헬퍼 허용 62개)와 `setup-privileged.sh`(헬퍼 + 헬퍼 전용 sudo 규칙)
- Web: FastAPI, 인증(scrypt·세션·CSRF·로그인 제한·Host 허용 목록·CSP), 자동 롤백 관리자, PTY↔WebSocket 터미널, 명령어 가이드
- 프런트엔드: 빌드 없는 ES 모듈 SPA 20개 화면, ko/en, 라이트/다크. Textual TUI
- 같은 날 디자인 패스: [DESIGN.md](DESIGN.md) 토큰 체계, 포커스·모션 줄이기, 모바일 서랍

**해결한 문제** — 백업 체크섬을 다른 폴더에서 확인하던 것, cron 수정·삭제에 검증이 없던 것(`crontab -l` 일치로 검증), `df -T` 와 `--output` 충돌로 디스크가
비던 것, 방화벽 규칙 삭제의 `KeyError`(root 권한 실측에서 발견). 함께 확인한 함정: `zip -e` 는 AES 가 아님, `7z -p` 는 `ps` 에 노출, gpg-agent 캐시의 거짓 성공,
기본 그룹 소속은 `/etc/group` 에 없음 — [TROUBLESHOOTING.md](../TROUBLESHOOTING.md) `[AI-PITFALL]`.

**검증(당시)** — pytest 50, 브라우저 e2e(chmod, AES ZIP), 일반 권한 실측 22/22, 설치된 root 헬퍼로 28/28(사용자·그룹·서비스·네트워크·자동 롤백) + 9/9(스토리지·LUKS).
방화벽 변경의 로컬 재실행은 당시 남은 항목이었다.

**근거** — [DEV_LOG.md](../DEV_LOG.md) `2026-12-04`, [VERIFICATION.md](../VERIFICATION.md) 초기 절, 커밋 `d9cc6ba` 안의 같은 문서.

### 4.2 학생용 설치·배포 검수와 첫 공개 (2026-12-07)

**목표** — 수업에 배포할 수 있게 설치·실행·복구를 다듬고 GitHub 에 공개한다.

**구현·해결** — 가상환경 기반 설치와 의존성 버전 고정, 포트 검증·충돌·Ctrl+C 처리, 최초 관리자 생성의 원자화와 복구 시 세션 폐기, 터미널 일회용 티켓을 WebSocket 첫
메시지로 전달, **사용자 권한으로 헬퍼를 다시 설치할 수 있던 개발용 sudo 옵션 제거**, 인수가 바뀌면 새 미리보기 전까지 실행 잠금.

**검증(당시)** — pytest 51, i18n 593 키 누락 0, 별도 clone 에서 설치→관리자 생성→재시작→실제 chmod/AES ZIP/백업 복원, 20개 화면 촬영 JS 오류 0.
깨끗한 OS 의 apt 설치와 공개 커밋에서 시작하는 설치는 남은 항목으로 기록했다.

**공개** — [`d9cc6ba`](https://github.com/hacknyang-back/linux-administration-center/commit/d9cc6ba)(110개 파일, 부모 없는 단일 커밋), 곧이어 실제 화면 20장의 README([`720f65f`](https://github.com/hacknyang-back/linux-administration-center/commit/720f65f)).

**근거** — [DEV_LOG.md](../DEV_LOG.md) `2026-12-07`, [VERIFICATION.md](../VERIFICATION.md) "공개 후보 재검수".

## 5. Phase 4 · 5 · 6 과 v1.0.x (12-09 ~ 12-11)

2026-12-09 확장 지시서는 최종 로드맵을 **Phase 4 → Phase 5 → Phase 6 → Security Assurance & Trust** 로 정하고, 그 안의 작업 순서를 우선순위 표로 나눴다.

| 우선순위 | 내용 | 결과 |
|---|---|---|
| P0 | 기존 LAC 보존, 코드 분석, 확장 기준 확보 | 확장 문서와 설계에 반영 |
| P1 | Phase 4 중앙 관리 기반 | [§5.1](#51-phase-4--다중-서버-중앙-관리-12-09) |
| P2 | 실제 다중 서버 검증 | 원격 노드 **1대**로 실측. 2대 이상은 노드가 없어 미검증 |
| P3 | Web Terminal 과 기존 관리 기능 원격화 | 완료 |
| P4 | RAID·LVM·쿼터·SFTP·BIND9·DHCP·Chrony·NFS·Samba·Nginx/Apache·Tomcat·MariaDB·3-Tier·시각화 | [§5.4](#54-운영-영역-확장--제품-완성도-보강--12-09--12-10) |
| P5 | Tailscale | [§5.2](#52-phase-5--tailscale-원격-접속-12-09) |
| P6 | Docker | 구현하지 않음 |

### 5.1 Phase 4 — 다중 서버 중앙 관리 (12-09)

**목표** — 관리 서버(Manager) 한 곳에서 여러 Linux 서버를 등록·선택해 실제 상태를 조회하고 설정을 바꾼다. 대상 서버에는 LAC 를 설치하지 않는다.

**핵심 설계 결정** — 별도의 AnsibleExecutor 계층을 만드는 대신 로컬 실행기와 **같은 인터페이스의 `SSHExecutor`** 를 추가했다. 조회·검증 코드는 그대로 두고 대상만 바뀌며,
**변경만** Ansible 모듈로 실행한다. 원격 계획이 없는 작업은 `unsupported` 로 거부하고 **로컬로 대신 실행하지 않는다.**

| 단계 | 구현 | 검증(당시) |
|---|---|---|
| P1 | 서버 인벤토리, LAC 전용 SSH 키, **호스트 키 지문 비교 후 신뢰(TOFU 없음)**, 연결 테스트, 대상 전환, 원격 대시보드·서비스·로그·패키지, 일괄 서비스 작업, 원격 웹 터미널, 감사의 대상 기록 | 127.0.0.1 임시 sshd + 실제 Ansible 2.17, pytest 54 |
| P2-1 | 원격 사용자·그룹·파일 권한·프로세스/포트 | 원격 노드 DB-01 에서 조회, pytest 55 |
| P2-2 | 원격 사용자·그룹 변경, `scripts/verify_remote.py` | **DB-01 실제 변경 41/41**, 감사 대조, 잔여물 0 |
| P2-3 | 원격 스케줄러·스토리지·방화벽·네트워크, **대상 서버 내부 자동 롤백**, 토폴로지 화면 | **DB-01 82/82**, pytest 59 |

**끊겨도 스스로 돌아오는 원격 변경.** 방화벽·네트워크 변경 전에 대상 서버에 `systemd-run --on-active` 타이머를 예약한다. 확인하면 타이머를 멈추고, 응답이
없으면 서버가 스스로 되돌린다. DB-01 에서 SSH 규칙 없이 UFW 를 켜 **관리 연결이 끊긴 상태에서 서버가 스스로 UFW 를 끄고 SSH 가 복구되는 것**을 실측했다.

**해결한 문제** — SSH ControlPath 108바이트 제한, 한국어 로캘에서 `stat %F` 파싱 실패(`LC_ALL=C.UTF-8`), 한국어 sudo 오류가 "실패" 로 분류됨, 빈 stdin 으로
`crontab -` 이 10분 멈춤(`crontab -r`), 롤백 마감 시각 오기록, 원격 화면의 데이터 출처가 로컬 명령처럼 보이던 것.

**남은 것** — 2대 이상의 실제 서버에서의 일괄 작업.

**근거** — [DEV_LOG.md](../DEV_LOG.md) `2026-12-09 · Phase 4 …`, [PROJECT_STATUS.md](../PROJECT_STATUS.md) `Phase 4 (P1)…(P2-3)`, [VERIFICATION.md](../VERIFICATION.md) `Phase 4 …`, [ARCHITECTURE.md](../ARCHITECTURE.md) "Phase 4".

### 5.2 Phase 5 — Tailscale 원격 접속 (12-09)

**목표** — 공개 인터넷에 노출하지 않고 스마트폰에서 LAC 에 접속한다(Funnel 미사용, LAC 로그인 유지).

**구현·해결** — Tailscale Serve HTTPS. 처음에는 `host not allowed` 로 막혔고, Host 검사를 풀지 않고 설정의 `allowed_hosts` 에 호스트 이름 하나만 추가해 해결. HTTPS 경유 시
세션 쿠키에 `Secure` 추가. 127.0.0.1 바인딩 유지.

**검증(당시)** — HTTPS 로그인·API·CSRF 403·wss 터미널(PC·휴대폰 크기 브라우저), pytest 61, 사용자의 실제 Galaxy S24 로 로그인·대시보드·프로세스·감사 확인.
**남은 것** — 휴대폰 폭에서의 사용성 점검. 이후 버전에서 Tailscale 접속은 다시 실측하지 않았다.

**근거** — [PHASE5_TAILSCALE.md](PHASE5_TAILSCALE.md), [VERIFICATION.md](../VERIFICATION.md) `Phase 5`.

### 5.3 Phase 6 — Docker 배포 (계획만)

**계획** — LAC Manager 를 컨테이너로 만들고 실제 서버는 SSH/Ansible 로 관리한다. `--privileged` 나 호스트 전체 마운트로 해결하지 않는다(지시서 §6).
**결과** — **구현하지 않았다.** 상태 표에는 "호환성만 반영"(모든 경로를 데이터 폴더 기준으로), 12-09 에 "Phase 6(Docker)은 보류" 로 기록하고 운영 영역 확장을 진행했다.

### 5.4 운영 영역 확장 — 제품 완성도 보강 ①~⑰ (12-09 ~ 12-10)

판단 기준은 당시 기록 그대로 "CLI로 만든 구성이 GUI에 보이는가 / GUI로 실제 변경되는가 / 관계가 시각적으로 이해되는가 / 장애·복구가 화면에 반영되는가 / 로컬과 원격에서 같은가" 였다.
"DB-01" 열은 원격 테스트 노드에서 실제로 바꾸고 다시 읽은 검사 수다.

| # | 영역 | 구현 요점 | DB-01 |
|---|---|---|---|
| ① | Software RAID + LVM | 생성·장애·재동기화 표시, PV→VG→LV 체인, 온라인 확장, OS 디스크 거부 | 49/49 (로컬 헬퍼 71/71) |
| ② | 디스크 쿼터 | 적용 상태, soft/hard 유예, hard 에서 쓰기 차단 확인 | 22/22 |
| ③ | POSIX ACL | 접근·기본 ACL, mask 로 제한된 실효 권한 | 23/23 |
| ④ | 인프라 서비스 + SSH/SFTP | 패키지→유닛→PID→포트 소유자, 설정 검사, `sshd -T` 와 Match 블록 | 24/24 |
| ⑤ | NFS | LAC 표식 블록만 수정(손으로 쓴 줄 보존), 실제 마운트·root_squash | 22/22 |
| ⑥ | Samba | 공유·사용자, 실제 `smbclient` 업로드와 거부 | 18/18 |
| ⑦ | DNS (BIND9) | 영역·레코드, serial, `named-checkzone` 후에만 반영 | 28/28 |
| ⑧ | 시간 동기화 | timesyncd/chrony, 실제 NTP 요청의 응답 변화 | 23/23 |
| ⑨ | DHCP | 네트워크 네임스페이스의 격리된 실제 클라이언트가 임대 | 18/18 |
| ⑩ | WEB → WAS → DB | Nginx → Tomcat → MariaDB, 502→복구, 검사 실패 시 되돌림(`Action.undo`) | 23/23 |
| ⑪ | 원격 데이터 | 백업·무결성·파일 작업·압축, zip-slip 거부 | 37/37 |
| ⑫ | SFTP 전용 그룹 chroot | 실제 ssh/sftp 로 셸 거부·격리 확인, 관리 계정 보호 | 21/21 |
| ⑬ | MariaDB 계정·권한 | 비밀번호를 명령줄·Ansible 인수에 넣지 않는 0600 파일 채널 | 29/29 |
| ⑭ | 원격 사용자 비밀번호 | 같은 채널로 `chpasswd` | 9/9 |
| ⑮ | Tomcat 배포 | .war 배포·재배포, 해제 시각 + HTTP 로 검증 | 19/19 |
| ⑯ | Apache 가상 호스트 | 이름 기반 호스트, Listen 충돌 거부 | 29/29 |
| ⑰ | 원격 LUKS·Samba 비밀번호·sshd 설정 | 잠금 방지 보호 규칙 | 19/19 · 21/21 · 24/24 |

⑰ 이후 같은 날(12-10) 이어진 기능 — 원문에는 번호 없이 ⑰ 절 아래에 기록돼 있다: RAID 를 `mdadm.conf` 에 기록(13/13)·무중단 교체(18/18), Nginx HTTPS(16/16),
`/etc/fstab` 마운트(17/17), renice·chage(22/22), 서비스 mask·기본 부팅 대상·at(23/23), 호스트 이름·hosts(18/18), 저널·logrotate(27/27), 정적 경로(14/14),
패키지 hold·verify(17/17)·업그레이드(13/13), 프로세스 상세(10/10), systemd 타이머(15/15), LVM 스냅숏(11/11), 원격 GPG(13/13), 재귀 chown/chmod(13/13),
증분 백업(19/19), rsync 미러(16/16), 파티션(18/18), 스왑(20/20), 사용자별 sudo(21/21)·SSH 키(15/15), 로그인 기록(6/6), 커널·시간대(21/21), APT 저장소(5/5).

**여기서 드러난 중요한 결함** — root 헬퍼가 설정 파일 블록 편집을 전부 거부하고 있어, NFS·Samba·DNS·chrony·DHCP·웹 사이트·sshd 의 **로컬 변경 경로가 실행된 적이 없었다**
(mdadm.conf 기록 실패 4건으로 발견). 수정 후 로컬 권한 회귀 108/108, 기능이 늘며 128 → 176/176 까지 확장.
다만 이 회귀가 실행한 설정 블록 편집은 `mdadm.conf` 다. NFS·Samba·DNS·DHCP·chrony·웹 사이트·sshd 의 로컬 변경 경로는 같은 메커니즘이지만 **관리 서버에서 실행하지 않았다**(원격 노드에서 검증).

**근거** — [PROJECT_STATUS.md](../PROJECT_STATUS.md) `제품 완성도 보강 ①~⑰`, [VERIFICATION.md](../VERIFICATION.md) 의 영역별 절.

### 5.5 UI/UX 통합 품질 개선 (12-10)

새 기능 없이, 모든 화면·탭·서랍·폼을 5개 화면 조건에서 자동 점검하는 `scripts/ui_audit.py` 를 만들었다. 수정 전 192개 화면 중 53개 지적 → 수정 후 237개 화면 0건.
대상 서버 상시 표시, 1366px 파일 탐색기, 가상 파일시스템이 가득 찬 것처럼 보이던 표시, masked 서비스의 "시작" 버튼, 로딩 중 "항목 없음" 오표시 등을 고쳤다. pytest 116.

### 5.6 Security Assurance & Trust (12-11)

지시서 [SECURITY_ASSURANCE.md](SECURITY_ASSURANCE.md) 의 10개 영역(SAST, SCA, 비밀정보, DAST, 악성코드, 네트워크, 실행 행위, 무결성, 입력 검증, 접근 통제)을 검사했다.
**7건을 발견해 모두 고치고 같은 방법으로 재검사**했다: 심볼릭 링크로 보호 파일 검사 우회(High), NFS 이름·방화벽 설명의 옵션 삽입, 제어문자 허용, 구버전 root 헬퍼가 계속 실행되던 것,
CSP `form-action` 누락, 미사용 HTML 삽입 옵션. 결과를 화면에 보여 주는 Security & Trust Center 를 추가했다.
당시 10개 영역은 정의한 범위에서 모두 PASS(커밋 `55a515a`, 상태 변경 요청의 능동 DAST 는 제외). 외부 기관 평가나 인증이 아니다.

### 5.7 v1.0.0 기준선과 v1.0.1 출시 (12-11)

- **v1.0.0 "Stable Baseline"** — 강사가 수업에 쓸 기준 버전으로 확정. pytest 154, 강사 가이드·수업 피드백 양식. 태그는 게시하지 않았다(이 저장소에 v1.0.0 태그는 없다).
- **v1.0.1** — 배포 제품화: Apache-2.0 라이선스, 설치 스크립트의 환경 확인, `./run.sh` 운영 명령, systemd **사용자** 유닛, SHA-256 확인·백업·자동 롤백이 있는 업데이트, 릴리스 빌드. pytest 157.

**v1.0.1 까지 완성된 것** — 18개 영역과 확장 기능의 Standalone 관리, 인프라 서비스, Phase 4 원격 관리, Phase 5 접속 경로, 보안 검사, 설치·업데이트·롤백.
**남아 있던 것** — 깨끗한 Ubuntu 설치, 게시 후 내려받기 설치, 재부팅 후 설정 유지, 다중 노드, 프로젝터·스크린 리더, Phase 6.

**근거** — [CHANGELOG.md](../CHANGELOG.md) `[1.0.0]` `[1.0.1]`, [VERIFICATION.md](../VERIFICATION.md) `Security Assurance & Trust`, `v1.0.0`, `v1.0.1`,
태그 [`v1.0.1`](https://github.com/hacknyang-back/linux-administration-center/tree/v1.0.1)(커밋 `26a21ba`).

## 6. v1.1.0 (12-12 ~ 12-13)

v1.0.1 이후 80개 커밋([v1.0.1...v1.1.0](https://github.com/hacknyang-back/linux-administration-center/compare/v1.0.1...v1.1.0)).

### 6.1 설정 편집기·탐색기·토폴로지·브랜드 (12-12)

**목표** — 화면에서 설정 파일을 안전하게 읽고 고치고, 서버에 실제로 무엇이 돌고 있는지 자동으로 보여 준다.

- **편집기**: 저장도 레지스트리 액션(`file.save_text`)이라 미리보기·보호 규칙·헬퍼 재검사·감사를 그대로 쓴다. 버전 충돌, 링크 바꿔치기 검사, 백업, 원자적 교체, 다시 읽기 검증. 저장 ≠ reload
- **탐색기·작업 공간**: 크기 조절 분할, 열 우선순위, 키보드
- **실시간 토폴로지**: 패키지 → 유닛 → PID → LISTEN → 설정. LISTEN 은 연결 성공이 아니므로 녹색 연결선을 그리지 않는다
- **브랜드**: 공식 Prompt 참조 원본에서 잘라 낸 마스코트([PROVENANCE](brand/PROVENANCE.md))

**실제 서비스에서 확인** — 개발 VM 의 Apache·Nginx·MariaDB·sshd 설정을 헬퍼로 저장·복원, 80 포트 충돌(`AH00072`) 표시. 결함 3건 발견·수정(바꾼 포트 3307 이 "다른 LISTEN",
듣지 않는 443 의 공유 경고, 백업 경로 표시). pytest 228, 당시 root 권한 회귀 181/181.

### 6.2 디자인 시스템과 통합 대시보드 (12-12)

- 공통 디자인 시스템([DESIGN_SYSTEM.md](DESIGN_SYSTEM.md))과 독립 패키지, 사용률 링 대시보드
- **통합 대시보드**([FLEET_OVERVIEW.md](FLEET_OVERVIEW.md)): 등록한 모든 서버의 상태를 에이전트 없이 SSH 로 읽기 전용 요약
- v1.0.1 에도 있던 **대상 혼동** 수정: 다른 탭에서 서버를 바꾸면 기존 탭의 명령이 새 서버로 갈 수 있었다 → 탭마다 고정

### 6.3 서비스 전문 콘솔 10종 (12-12)

SSH/SFTP·DNS·DHCP·시간·NFS·Samba·Nginx·Apache·Tomcat·MariaDB([SERVICE_CONSOLES.md](SERVICE_CONSOLES.md), 계획 [SERVICE_CONSOLES_PLAN.md](SERVICE_CONSOLES_PLAN.md)).
원칙: **읽지 못한 값은 빈 목록이나 0 이 아니라 "알 수 없음"**, 모든 데이터에 출처(설정/로드됨/실행/검사/기록), 변경은 레지스트리 액션만.
당시 pytest 357, 브라우저 회귀 407/407. 이 시점의 콘솔은 대부분 손으로 만든 fixture 검증이었고 실제 서비스 확인은 6.5 에서 했다.

### 6.4 전체 제품 감사와 요구사항 대조 (12-12 ~ 13)

- 감사에서 **Critical 2건**: 원격 작업 인수가 관리 서버의 Ansible 템플릿으로 해석될 수 있던 것, 서버를 바꾼 뒤 이전 서버의 상세 패널로 새 서버에 작업할 수 있던 것. SSH 키 작업은 root 가 아닌 해당 사용자 권한으로 변경
- 지시서와 코드를 항목별로 대조([REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md)). 하지 않기로 결정한 것: 학생 홈의 root 읽기, 저장 전 서비스 문법 검사, Tomcat 앱별 중지
- 당시 pytest 430, 브라우저 회귀 489/489

### 6.5 실제 원격 노드 검증 (12-13)

관리 서버와 다른 Ubuntu 22.04 VM 에서 `verify_*.py` 44개 **930 검사 실패 0**(건너뛴 2단계는 미검증), 화면↔명령 비교 47/47, 화면 감사 190개 0건([REMOTE_NODE_VERIFICATION.md](REMOTE_NODE_VERIFICATION.md), 커밋 `e1e76f0`).
실측에서 결함 6개를 고쳤다. 가장 큰 것은 **원격 방화벽 화면이 실제 상태와 무관하게 "UFW inactive · 규칙 0"** 으로 보이던 것이다.

### 6.6 관계 시각화·구문 강조와 출시 (12-13)

- 관계 그림(SSH 로그인·세션, 시간 동기화, 리버스 프록시): **선의 모양이 근거** — 실선=관찰, 점선=설정·기록, `?`=확인 못 함, `×`=받는 쪽 없음
- 설정 편집기 구문 강조(Apache, sshd, systemd, INI, named·dhcpd, DNS zone 등)
- 새 그림을 독립 리뷰에 맡겨 8건을 출시 전에 수정(증거보다 확실하게 그린 것, 읽지 못했거나 빠뜨린 것이 "없음" 으로 보인 것 등)
- 런타임 추적 분석기가 두 줄로 나뉜 `execve` 를 세지 않아 셸 실행을 0 으로 셀 수 있던 결함을 고침
- 문서·화면 재정비, 내부 작업 자료를 저장소 최신 상태에서 제거
- 태그 [`v1.1.0`](https://github.com/hacknyang-back/linux-administration-center/tree/v1.1.0)(커밋 `ea3142e`)

**근거** — [CHANGELOG.md](../CHANGELOG.md) `[1.1.0]`, [DEV_LOG.md](../DEV_LOG.md), [PROJECT_STATUS.md](../PROJECT_STATUS.md), [VERIFICATION.md](../VERIFICATION.md).

## 7. 실제 Linux 에서 검증한 것과 하지 못한 것

### v1.1.0 출시 코드(`a24e245`)에서 확인

| 검사 | 결과 |
|---|---|
| 자동 시험 | pytest 469, 콘솔 브라우저 회귀 491/491, 화면 346개(로컬 + 원격 노드 1대) 문제 0 |
| 관리 서버의 root 권한 회귀 | users·acl·services·storage·luks 92/92. network·firewall·raid-lvm·quota·infra·자동 롤백은 **이번에 실행하지 않음** |
| 설치 | 릴리스 압축본으로 설치 → 1.0.1→1.1.0 업데이트 → 롤백 → 새 설치를 격리 인스턴스에서 재현 |
| 보안 10개 영역 | **6 PASS · 1 재검사 필요(root 헬퍼 추적) · 3 미검사(DAST, 악성코드, 네트워크 캡처)** — [SECURITY_AND_TRUST.md](SECURITY_AND_TRUST.md) |

### 이전 시점에만 확인 (v1.1.0 결과가 아님)

- 원격 노드 930 검사 — `e1e76f0` 시점. 이후 추가한 관계 그림·구문 강조는 원격 노드에서 실측하지 않았다
- SSH 를 끊는 방화벽 변경의 자동 복구 — 12-09 Phase 4 코드
- DAST(ZAP)·ClamAV·TShark 통과 — 12-11 v1.0.x 평가
- Tailscale HTTPS·실제 휴대폰 접속 — 12-09

### 검증한 적 없음

- 깨끗한 Ubuntu 22.04 에서의 설치(`install.sh` 의 시스템 패키지 단계와 `setup-privileged.sh` 를 처음부터)
- 재부팅 후 설정 유지(fstab, sysctl.d, mdadm.conf, 부팅 대상)
- **관리 서버 자신에서의** NFS·Samba·DNS·DHCP·chrony·웹 사이트·sshd 설정 변경 작업(원격 노드에서만 검증)
- 2대 이상이 필요한 구성: 일괄 작업, DNS 보조, 다른 컴퓨터의 NFS·Samba 클라이언트, MariaDB 복제
- Windows SMB 클라이언트, 물리 디스크, 실제 프로젝터 가독성, 스크린 리더, 상태를 바꾸는 요청의 능동 DAST

## 8. 지금의 LAC 와 활용

LAC v1.1.0 은 Ubuntu 22.04 서버를 브라우저(와 TUI)에서 실제로 관리하면서 **명령·결과·검증·구조**를 함께 보여 주는 콘솔이다. 기록에 있는 용도는 세 가지다.

- **수업**: 학생이 터미널로 만든 결과를 같은 서버의 화면에서 확인하고 설명한다 — [INSTRUCTOR_GUIDE.md](INSTRUCTOR_GUIDE.md), 문제는 [CLASSROOM_FEEDBACK.md](CLASSROOM_FEEDBACK.md)
- **서버 운영**: 한 대 또는 SSH 로 등록한 여러 대의 관리. 관리자 1종, 127.0.0.1 바인딩 전제
- **레퍼런스 구현**: 권한 분리 헬퍼, Action 레지스트리, "읽지 못한 것은 모른다고 말하기" 원칙 — [ARCHITECTURE.md](../ARCHITECTURE.md)

로드맵의 Phase 가운데 구현하지 않은 것은 Phase 6(Docker 배포)이다. 그 밖의 미구현·제외 항목(DNSSEC, 저장 전 서비스 문법 검사, Tomcat 앱별 중지 등)은
[PROJECT_STATUS.md](../PROJECT_STATUS.md) 와 [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) 에 있다. 새 개발은 사용자의 후속 지시가 있을 때 시작한다.

## 9. 남아 있지 않은 기록

- **12-04~07 의 작업 단위 커밋**: 공개 이력은 단일 커밋 `d9cc6ba` 에서 시작한다.
- **12-07~11 의 세부 커밋**: 공개 이력에는 `720f65f` 다음이 곧바로 `26a21ba`(Release v1.0.1) 한 커밋이다. 당시 문서가 인용하는 `09cd93b`, `293b145`, `55a515a`, `be3062a` 와
  태그 `ui-polish-base`, `sec-base`, `v1.0.0` 은 이 저장소와 GitHub 에 없다. 날짜별 내용은 당시 DEV_LOG·PROJECT_STATUS·VERIFICATION 으로 남아 있다.
- **Phase 1~3, 7~10 의 정의**: [§2](#2-phase-번호에-대하여).
