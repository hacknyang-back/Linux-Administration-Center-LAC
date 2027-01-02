# HackNyang LAC · Prompt · 프롬프트

**서비스가 재시작됐는지 로그와 실행 ID로 확인합니다.**

[다운로드 v1.4.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.4.0)　·　Ubuntu　·　[English](README.en.md)

**빠른 시작**　압축을 풀고 설치 안내의 권한 조건을 확인한 뒤 install.sh로 설치하고 run.sh status로 확인합니다.

실습 서버에서 변경 전후의 시작 시각과 응답을 비교하세요. 9개 수업에서 같은 active 표시 뒤에 다른 프로세스가 있는 이유를 설명합니다.

<p align="center"><img src="docs/screenshots/v1.4.0/academy.png" width="620" alt="HackNyang LAC · Prompt · 프롬프트 — 서비스가 재시작됐는지 로그와 실행 ID로 확인합니다."></p>

<details>
<summary><strong>설치 파일과 SHA-256</strong></summary>

#### [v1.4.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.4.0) · 2027-01-01 UTC

- [lac-1.4.0.tar.gz](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v1.4.0/lac-1.4.0.tar.gz)  
  SHA-256 `256a22c6a693f51aebb796c665a6712beb4b4b1f244fd56143008f8a290b60b3`

[SHA256SUMS](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v1.4.0/SHA256SUMS)

실행 전 받은 파일의 SHA-256을 위 값과 대조하세요.

</details>

<details>
<summary><strong>검증 결과와 한계 · 개발 기록</strong></summary>

실제 nginx와 같은 호스트의 SSH로 교육 72건·운영 1,522건 통과. 서로 다른 서버의 지연이나 실제 학생 평가는 확인하지 않았습니다.

[설치·사용](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/README.md) · [검증](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/VERIFICATION.md) · [개발 기록](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/CHANGELOG.md) · [계획·남은 검증](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/docs/education/ROADMAP.md)

</details>

---

> **상세 사용법과 개발 기록**

<div align="center">
  <img src="docs/brand/prompt.png" width="132" alt="HackNyang LAC 의 고양이 Prompt(프롬프트): 초록 고글에 &gt;_ 를 켜고 책상에서 노트북을 보는 모습">
  <h1>HackNyang LAC</h1>
  <p><strong>Linux Administration Center</strong></p>
  <p>실제 Linux 서버를 브라우저에서 관리하면서, 모든 작업의 <b>실제 명령 · 결과 · 시스템 구조</b>를 그대로 보여 줍니다.</p>
  <p>한국어 · <a href="README.en.md">English</a></p>
  <p>
    <img src="https://img.shields.io/badge/version-1.4.0-3EC08A" alt="버전 1.4.0">
    <img src="https://img.shields.io/badge/Ubuntu-22.04_LTS-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu 22.04 LTS">
    <img src="https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white" alt="Python 3.10">
    <img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache License 2.0">
  </p>
  <p><a href="#화면">화면</a> · <a href="#어떻게-동작하나">구조</a> · <a href="#개발-여정">개발 여정</a> · <a href="#설치">설치</a> · <a href="#안전-원칙과-보안">보안</a> · <a href="#지원-환경과-알려진-제한">지원·제한</a> · <a href="#문서">문서</a></p>
</div>

![LAC 서버 대시보드(Ember 디자인): CPU·메모리·디스크 사용률, 종합 판정, 실시간 그래프, 상태 점검과 주요 서비스](docs/screenshots/v1.3.1/ember.webp)

## 무엇이 다른가

Cockpit이나 Windows Admin Center처럼 브라우저에서 서버를 관리합니다. 다른 점은 **화면이 터미널과 같은 사실을 말한다**는 것입니다.

| | |
|---|---|
| **실행 전** | 실행할 명령을 argv 그대로 보여 주고, 위험한 작업은 확인·이름 재입력·거부로 막습니다. |
| **실행 후** | 실제 실행된 명령, 출력, 종료 코드, 그리고 `getent`·`stat`·`systemctl`·`ufw status`로 다시 확인한 검증 결과를 남깁니다. |
| **볼 때** | 설정에 적힌 것, 지금 실행 중인 것, 확인하지 못한 것을 구분합니다. 읽지 못한 값은 0이나 "없음"이 아니라 "알 수 없음"입니다. |

터미널에서 `useradd`, `mdadm`, `systemctl`로 바꾼 것은 LAC를 새로 읽으면 그대로 보입니다. 그래서 수업과 실습에 쓸 수 있고, LAC는 시뮬레이터가 아니라 실제 서버를 바꾸는 도구입니다.

## 프롬프트냥 실전 수업 01~09

**재시작 전후 모두 active라면 무엇을 보여 줄까요?** 로그인한 LAC에서 실습 서버를 고른 뒤 **학습과 감사 → 프롬프트냥 수업**으로 갑니다. 서비스 상세에서도 시작할 수 있습니다. 실습용 nginx의 유닛·포트·경로를 맞추고 **변경 전 남기기**를 누릅니다. 학생은 별도 터미널을 씁니다. 강사는 **다시 확인 → 비교 고정**으로 같은 부팅의 실행 ID·시작 시각·프로세스·수신 주소·저널을 나란히 보여 줍니다. 허용된 실습 자원에서만 로컬 GET을 켜고 /와 문제 경로를 비교합니다.

[수업 진행표와 검증 명령](docs/education/CLASSROOM.md) · [오프라인 교재 시작](docs/education/README.md) · [검증 범위](docs/education/VERIFICATION.md) · [성능](docs/education/PERFORMANCE.md)

<details>
<summary>01 수업 화면 보기 · 설명용 표본</summary>

![같은 부팅에서 실행 ID와 시작 시각은 달라졌고 수신 주소와 두 HTTP 응답은 그대로인 예시](docs/screenshots/v1.4.0/academy.png)

</details>

서비스 → 저장소 → 계정·권한 → 프로세스·포트 → 링크·주소 → 경로 → 이름 해석 → 로그·감사 → 종합 장애 설명 순입니다. 강의 모드는 글자를 키우고 해설을 닫습니다. 한영 실시간 화면과 한국어 표본·단원별 A4를 함께 씁니다. 실시간 관찰은 일반 계정으로 읽으며 화면을 숨기면 쉽니다. 터미널 입력과 학생 메모 원문은 수업 진도에 남기지 않습니다. 3분 설명은 강사가 듣고 평가합니다.

## 화면

### 디자인 5종 × 라이트/다크

색만 바꾼 테마가 아니라 **메뉴·머리글·대시보드 배치가 서로 다릅니다.** 데이터, 명령, 권한 검사, 감사 기록은 같은 코드가 처리하므로 어떤 디자인에서도 기능은 같습니다. **Ember, 클래식, 아레나, 한 화면**은 HackNyang 제품이 함께 쓰는 디자인이고 **Orbit**은 LAC에만 있습니다. 열어 둔 화면과 입력 중인 내용을 유지한 채 상단 바의 팔레트 버튼으로 바꿉니다 — [디자인 안내](docs/DESIGNS.md).

| | 라이트 | 다크 |
|---|---|---|
| **Ember (기본)** — 큰 숫자와 종합 판정으로 상태를 한눈에 | ![Ember 라이트 대시보드](docs/screenshots/v1.3.1/ember.webp) | ![Ember 다크 대시보드](docs/screenshots/v1.3.1/ember-dark.webp) |
| **클래식** — 이름이 보이는 메뉴와 카드 | ![클래식 라이트 대시보드](docs/screenshots/v1.3.1/classic.webp) | ![클래식 다크 대시보드](docs/screenshots/v1.3.1/classic-dark.webp) |
| **아레나** — 게임 화면 같은 모습, 발표와 시연용 | ![아레나 라이트 대시보드](docs/screenshots/v1.3.1/arena.webp) | ![아레나 다크 대시보드](docs/screenshots/v1.3.1/arena-dark.webp) |
| **한 화면** — 촘촘한 간격으로 스크롤 없이 많이 | ![한 화면 라이트 대시보드](docs/screenshots/v1.3.1/dense.webp) | ![한 화면 다크 대시보드](docs/screenshots/v1.3.1/dense-dark.webp) |
| **Orbit** — 이름이 보이는 메뉴와 3열 배치, 화면을 오가는 작업용 | ![Orbit 라이트 대시보드](docs/screenshots/v1.3.1/orbit.webp) | ![Orbit 다크 대시보드](docs/screenshots/v1.3.1/orbit-dark.webp) |

### v1.3.0 보안 점검과 공통 디자인

> **v1.2.4 이하를 쓰고 있다면 업데이트하세요.** `./run.sh update` 뒤에 안내되는 `setup-privileged.sh`로 **root 헬퍼를 다시 설치**하고, 열어 둔 LAC 탭은 **새로 고침**(F5)합니다. 웹 API를 직접 부르는 스크립트는 조회에도 토큰을 보내야 합니다 — [달라지는 것](docs/UPGRADE.md).

- 코드를 일곱 분야로 나누어 점검하고 재현된 약점을 고쳤습니다. 무엇이 문제였고 어떻게 고쳤는지는 [고친 약점으로 배우기](docs/SECURITY_LESSONS.md)에 하나씩 적었습니다.
- 최초 관리자를 만들 때 설정 코드를 묻습니다. 화면을 켜 두기만 하면 두 시간 뒤 로그인이 끝납니다.
- 확인하지 않은 방화벽 변경은 전의 상태로 돌아갑니다. 앞의 변경에 답해야 다음 변경을 할 수 있습니다.
- 디자인이 다섯 가지가 됐습니다. 고른 디자인은 그대로 이어지고, 클래식은 새로 다듬은 모양으로 바뀝니다.

### v1.2.4 보안 업데이트

> **v1.2.3 이하를 쓰고 있다면 업데이트하세요.** `./run.sh update` 뒤에 안내되는 `setup-privileged.sh`로 **root 헬퍼를 다시 설치**해야 root 작업이 됩니다.

- 원격 서버의 GPG 암호화·복호화를 root 없이 SSH 계정으로 실행합니다. 결과 파일도 그 계정의 소유가 됩니다.
- 관리 대상 서버가 보내는 응답에 크기 한도를 두었습니다. 넘으면 읽기를 멈추고 "응답이 너무 큼"으로 표시합니다.
- 여러 계정이 쓰는 폴더에 만드는 백업을 다른 계정이 바꿔치기해서 읽을 수 없게 했습니다.
- 다른 계정도 파일을 만들 수 있는 폴더(`/tmp`, `/var/tmp` 포함)에는 스왑 파일을 만들지 않습니다. 자세한 내용은 [변경 이력](CHANGELOG.md)에 있습니다.

### v1.2.3 설치 안내 수정

- 설치 스크립트와 문서가 v1.1.0 이하 사용자에게 v1.2.0으로 올리라고 안내하던 것을 고쳤습니다. 프로그램 기능과 root 헬퍼는 v1.2.2와 같습니다.

### v1.2.2 보안 업데이트

> **v1.2.1 이하를 쓰고 있다면 업데이트하세요.** `./run.sh update`(최신 버전을 받습니다) 뒤에 안내되는 `setup-privileged.sh`로 **root 헬퍼를 다시 설치**해야 root 작업이 됩니다.

- 결함 17건(중간 5, 낮음 12)을 고쳤습니다. 중간 5건은 호스트 키 신뢰, root의 파일 교체, 스왑 파일 권한, 폴더 GPG 암호화의 임시 파일, UFW 자동 롤백입니다. 전체 목록은 [변경 이력](CHANGELOG.md)에 있습니다.
- 등록한 서버의 호스트 키 다시 비교, MariaDB 권한 다시 주기 등 [업데이트 뒤에 할 일](docs/UPGRADE.md)이 있습니다.
- 출시할 때 자동 테스트와 SSH·Ansible 시험은 Ubuntu 24.04 컨테이너에서 했습니다. Ubuntu 22.04 에서 무엇을 확인했는지는 [설치 문서의 표](docs/INSTALLATION.md#ubuntu-2204-에서-확인한-것)에 있습니다.

### v1.2.1에서 달라진 것

- **서비스·타이머 화면이 시스템을 멈추지 않습니다.** 유닛이 많은 서버에서 화면을 처음 열면 약 8초 동안 다른 `systemctl` 명령까지 기다리던 문제를 고쳤습니다. 학원 노드에서 첫 목록 8.0초 → 0.19초, 다른 명령의 최대 대기 7.8초 → 0.04초([원인과 측정](docs/PERFORMANCE.md)).
- 실행 상태와 부팅 설정을 나눠 읽은 시각과 함께 보여 주고, 터미널에서 바꾼 내용도 약 10초 안팎이면 저절로 나타납니다(로컬 서버).
- v1.2.0에서 올릴 때 root 헬퍼를 다시 설치할 필요가 없습니다.

### v1.2.0에서 달라진 것

- **새 디자인 Ember·Orbit**(위). 기존 화면은 Classic으로 그대로 있습니다.
- **기본 포트 8000 → 18710.** v1.1.0 이하에서 올릴 때는 [업그레이드 안내](docs/UPGRADE.md)를 먼저 읽으세요.
- **더 가볍게** — 같은 VM(4 vCPU / 8 GB)에서 전후 측정. 16개 화면 순회 3.95초 → 2.24초, 다시 열 때 전송량 약 137 KB → 10 KB, Classic 대시보드를 켜 둔 동안의 브라우저 CPU 4.7 % → 1.3 %. 방법, 나아지지 않은 항목까지 [성능 보고서](docs/PERFORMANCE.md)에 있습니다.
- 설정 화면을 열 때마다 메모리에 화면이 남던 누수를 고쳤습니다. 전체 목록은 [변경 이력](CHANGELOG.md).

아래 운영 화면 그림은 Ubuntu 22.04(컨테이너)에 설치한 실제 LAC v1.3.1입니다. 아래 기능 화면은 클래식 디자인입니다.

### 저장하기 전에: diff, 실행될 호출, CLI 대응 명령, 검증 방법

![설정 파일 저장 미리보기: 추가된 줄의 diff, 내부 API 호출, 교육용 CLI 대응 명령, 검증 명령](docs/screenshots/v1.3.1/save.webp)

### 서비스 전문 콘솔 10종

SSH/SFTP · DNS · DHCP · 시간 동기화 · NFS · Samba · Nginx · Apache · Tomcat · MariaDB. 유효 설정, 실행 상태, 로그를 나눠 보여 주고, 서비스가 어떻게 맞물리는지 그립니다. **선의 모양이 근거**입니다 — 실선은 지금 관찰한 것, 점선은 설정·기록에서 유도한 것, `?`는 확인하지 못한 것, `×`는 받는 쪽이 없음을 관찰한 것.

![SSH/SFTP 콘솔: 클라이언트에서 sshd, 허용된 인증 방법, 세션까지의 로그인 구조](docs/screenshots/v1.3.1/ssh.webp)

### 실시간 토폴로지

패키지 → 유닛 → PID → LISTEN 포트 → 설정을 그 서버에서 직접 읽습니다. 서비스 사이의 열린 연결, 리버스 프록시 대상, 시간 소스, SSH 접속을 함께 그립니다. LISTEN은 외부 접속 성공이 아니므로 그렇게 표시하지 않습니다.

![실시간 토폴로지: LAC 관리 서버와 OpenSSH, 시간 동기화, Nginx의 유닛·PID·포트·설정 카드](docs/screenshots/v1.3.1/topology.webp)

### 설정 편집기

Apache, Nginx, sshd, systemd 유닛, INI, named·dhcpd, DNS zone, YAML, JSON, Shell 구문 강조. 버전 충돌 검사, 백업, 원자적 교체, 다시 읽기 검증을 거치며 저장만으로 서비스를 다시 읽지 않습니다.

![파일 탐색기 옆에서 nginx 설정 파일을 구문 강조와 함께 편집하는 화면](docs/screenshots/v1.3.1/editor.webp)

## 관리할 수 있는 것

- **계정과 권한** — 사용자·그룹, sudo, SSH 공개키, chmod/chown/ACL, 특수 권한
- **네트워크와 방화벽** — nmcli 프로필, UFW → iptables → nftables 관계, 시간 안에 확인하지 않으면 **자동 롤백**
- **시스템** — 프로세스·포트, systemd 서비스, journalctl, apt 패키지, cron·at·타이머, 커널 파라미터
- **저장소와 데이터** — 파티션, RAID, LVM, fstab, 스왑, 쿼터, LUKS·GPG, AES-256 압축, 백업·복원, 해시·무결성
- **여러 서버** — SSH(조회·검증)와 Ansible(변경)로 원격 서버 관리, 통합 대시보드. 대상 서버에는 LAC를 설치하지 않습니다
- **기록과 학습** — 감사 이력, 명령어 가이드, 웹 터미널, 한국어/영어, 디자인 5종 × 라이트/다크, Textual TUI

## 어떻게 동작하나

```mermaid
flowchart LR
    CLI["터미널 (CLI)"] -->|"직접 변경"| OS
    UI["웹 콘솔 · TUI<br/>일반 사용자"] -->|"127.0.0.1 · 세션 · CSRF"| RUN["Runner<br/>검증 → 보호 규칙 → 계획 → 실행 → 재검증 → 감사"]
    RUN -->|"일반 권한"| OS["실제 Ubuntu 22.04<br/>getent · stat · systemctl · nmcli · ufw · lsblk"]
    RUN -->|"root가 필요한 등록 작업만"| HELPER["root 소유 헬퍼<br/>인수·보호 규칙 재검사"] --> OS
    RUN -->|"SSH 조회·검증 / Ansible 변경"| NODE["원격 Linux 서버<br/>설치할 것 없음"]
    OS -->|"다시 읽기"| UI
```

GUI와 CLI는 **같은 리눅스**를 읽고 바꿉니다. LAC는 상태를 따로 저장해 두고 믿지 않으며, 화면마다 어떤 명령으로 읽었는지 "데이터 출처"를 붙입니다. 자세한 설계는 [ARCHITECTURE.md](ARCHITECTURE.md)에 있습니다.

## 개발 여정

LAC는 2026-12-04, "실제 Linux를 관리하면서 GUI 작업이 어떤 명령인지 배울 수 있는 도구"라는 요청서에서 시작했습니다. 아래는 당시 기록에 남은 흐름이며, 수치는 **각 시점의 결과**입니다.

| 시기 | 한 일 | 그때의 성과·확인 |
|---|---|---|
| **12-04** 최초 Standalone | 18개 관리 영역, GUI↔CLI 연결, Action 레지스트리, root 소유 헬퍼, Web·TUI·터미널 | 작업 74개, root 권한 실측 28/28 + 9/9 |
| **12-07** 배포 검수·첫 공개 | 설치·복구 다듬기, 개발용 sudo 옵션 제거 | 별도 clone 설치 확인, GitHub 첫 커밋 |
| **12-09** Phase 4 · 중앙 관리 | SSH 조회·검증 + Ansible 변경, 호스트 키 신뢰, 대상 서버 안의 자동 롤백 | 원격 노드 82/82. SSH가 끊긴 서버가 스스로 복구 |
| **12-09** Phase 5 · 원격 접속 | Tailscale Serve HTTPS | 실제 휴대폰 로그인 확인 |
| Phase 6 · Docker | 계획만 | **구현하지 않음** |
| **12-09~10** 운영 영역 확장 | RAID·LVM·쿼터·ACL·NFS·Samba·DNS·DHCP·NTP·웹·DB·백업·파티션·스왑·타이머 등 | 영역마다 원격 노드에서 실제 변경 후 재확인 |
| **12-11** 보안 평가 · **v1.0.1** | 10개 영역 검사, 7건 수정, 설치·업데이트·롤백 | [v1.0.1](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.0.1) |
| **12-12~13** **v1.1.0** | 설정 편집기, 탐색기, 실시간 토폴로지, 통합 대시보드, 서비스 콘솔 10종, 제품 감사, 원격 노드 검증, 관계 시각화 | 원격 노드 930 검사(관계 시각화 추가 전 코드), [v1.1.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.1.0) |
| **12-16~17** **v1.2.0** | Ember·Orbit 디자인, 기본 포트 18710, 실행 효율 개선(측정 전후 비교), 화면 누수 수정 | [성능 보고서](docs/PERFORMANCE.md), [v1.2.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.0) |
| **12-17** **v1.2.1** | systemd 병목 해결(서비스·타이머 조회), 실행 상태와 부팅 설정 분리, 2차 성능 개선 | 격리된 실제 systemd 47/47, 브라우저 27/27, [v1.2.1](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.1) |
| **12-23** **v1.2.2** | 보안 업데이트: 결함 17건 수정, root 헬퍼 재설치 필요 | 자동 테스트 629개([결과와 한계](VERIFICATION.md)), 출시 때 22.04 VM 확인 전, [v1.2.2](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.2) |
| **12-23** **v1.2.3** | 설치 스크립트와 문서의 업데이트 안내 수정 | [v1.2.3](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.3) |
| **12-23** **v1.2.4** | AI 보안 점검에서 나온 약점 2건과 같은 종류의 문제 수정: 원격 GPG 를 root 없이 실행, 서버 응답의 크기 한도, root 헬퍼 재설치 필요 ([무엇이 문제였나](docs/DEVELOPMENT_JOURNEY.md#104-보안-점검에서-나온-약점-수정--v124-12-23)) | [검증 기록](VERIFICATION.md), [v1.2.4](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.4) |
| **12-25** **v1.3.0** | 일곱 분야 보안 점검에서 재현된 약점 수정, 공통 디자인 넷과 Orbit, root 헬퍼 재설치 필요 ([무엇이 문제였나](docs/SECURITY_LESSONS.md)) | [검증 기록](VERIFICATION.md), [v1.3.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.3.0) |
| **12-26** **v1.3.1** | 마스코트 프롬프트를 홈페이지와 같은 새 고양이로 바꿈. 기능과 root 헬퍼는 v1.3.0 과 같음 | [검증 기록](VERIFICATION.md), [v1.3.1](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.3.1) |
| **01-02** **v1.4.0** | 서버별 수업 관찰, vi 저장과 편집 충돌 비교, 9개 단원의 독립 확인 | [수업 진행표](docs/education/CLASSROOM.md), [실측](docs/education/PERFORMANCE.md) |

**다음 순서**: 수업에서 나온 문제 수정(계속) → Ubuntu 22.04 두 대와 실제 서비스로 [실사용 확인](docs/TO_VERIFY.md)(2027년 2~3월 예정) → 보안 10개 영역 재평가 → Phase 6 Docker 배포(계획만). 자세한 표는 [로드맵](docs/DEVELOPMENT_JOURNEY.md#11-로드맵-2026-12-26)에 있습니다.

단계별 목표·구현·해결한 문제·검증·근거는 **[개발 역사 문서](docs/DEVELOPMENT_JOURNEY.md)** 에 있습니다. 초기 개발 로드맵의 "Phase" 번호는 원본 기록에 4·5·6만 남아 있어, 1~3과 7~10은 만들지 않았습니다.

## 설치

지원 환경은 **Ubuntu 22.04 LTS (x86_64)**, sudo 가능한 일반 계정입니다.

최신 정식 버전은 **[v1.4.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.4.0)** 입니다. 새 Ubuntu에서는 아래를 위에서부터 그대로 실행합니다.

```bash
# 1. 기본 패키지
sudo apt update && sudo apt install -y wget python3-venv openssh-client

# 2. 릴리스 받기 + 무결성 확인 ("lac-1.4.0.tar.gz: OK" / "성공" 이 나와야 합니다)
mkdir -p ~/lac && cd ~/lac
V=1.4.0
wget https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v$V/lac-$V.tar.gz
wget https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v$V/SHA256SUMS
sha256sum -c SHA256SUMS && tar xzf lac-$V.tar.gz && cd lac-$V

# 3. 설치하고 백그라운드로 시작 (sudo 없이 일반 사용자로. 원격 서버 관리를 안 쓰면 --with-ansible 생략)
./install.sh --with-ansible --service

# 4. 시스템 변경 기능: root 소유 헬퍼와 sudo 규칙 1개
sudo bash scripts/setup-privileged.sh

# 5. 부팅할 때 자동 시작 (선택), 상태 확인
sudo loginctl enable-linger $USER
./run.sh status
```

그다음 **http://127.0.0.1:18710** 에서 관리자 계정을 만듭니다(기본 비밀번호 없음). 화면이 묻는 설정 코드는 LAC 폴더에서 `./run.sh setup-code` 로 봅니다. 같은 서버의 다른 계정이 먼저 관리자가 되지 못하게 하는 코드입니다. 처음 여는 브라우저는 Ember 디자인으로 시작하며, 상단 바의 팔레트 버튼에서 바꿉니다.

**다른 PC에서 접속**: LAC는 `127.0.0.1`에만 열리므로 서버 IP로는 접속되지 않습니다(의도한 동작, 방화벽에서 18710을 열 필요도 없습니다). 서버에 SSH 서버가 있어야 하며(`sudo apt install -y openssh-server`), 내 PC(Windows PowerShell·macOS·Linux)에서 아래를 켜 둔 채 내 브라우저로 `http://127.0.0.1:18710` 을 엽니다. 양쪽 포트를 같게 하세요.

```bash
ssh -N -L 18710:127.0.0.1:18710 사용자이름@서버IP
```

- **v1.2.0 이상에서 올릴 때**: 지금 쓰는 설치 폴더에서 `./run.sh update`를 실행합니다(최신 버전을 받습니다). v1.3.0·v1.3.1에서 올리면 헬퍼는 그대로입니다. 이전 버전은 안내되는 `setup-privileged.sh`로 헬퍼를 맞춥니다. 수업 전 `./run.sh backup`을 하고, 복구할 때는 새 설치 폴더에서 `./run.sh rollback`을 실행하세요. [업데이트와 복구](docs/UPGRADE.md)를 먼저 읽어 주세요.
- **v1.1.0 이하에서 올릴 때**: `LAC_PORT=18710 ./run.sh update` — 기본 포트가 8000에서 18710으로 바뀌어, `LAC_PORT` 없이 실행하면 상태 확인이 실패해 이전 버전으로 자동 롤백됩니다(DB는 복원). 이어서 안내되는 헬퍼 재설치를 실행하고 SSH 터널·Tailscale Serve도 18710으로 바꾸세요 — [업그레이드](docs/UPGRADE.md)
- 원격 서버 등록(호스트 키 지문 비교 → 연결 테스트): [설치 문서 7절](docs/INSTALLATION.md#7-관리-대상-서버-연결-lac-설치-불필요)

## 안전 원칙과 보안

- 웹은 root로 실행되지 않고 `127.0.0.1`에만 열립니다. `shell=True` 없이 argv 목록으로 실행합니다.
- root 작업은 등록된 작업만 받는 root 소유 헬퍼를 거치며, `NOPASSWD:ALL`을 만들지 않습니다.
- 비밀번호·패스프레이즈는 argv·로그·감사 기록에 남기지 않습니다. 편집기는 개인키·비밀번호 DB를 읽지 않습니다.
- 원격 서버는 LAC 전용 키와 지문을 비교해 신뢰한 호스트 키만 사용합니다. 자동 신뢰가 없습니다.

검사 결과, 수용한 위험, **검사하지 못한 항목**은 [Security & Trust](docs/SECURITY_AND_TRUST.md)와 앱의 보안·신뢰 화면에 있습니다. 프로젝트 자체 검사이며 **공식 인증이 아닙니다**. 취약점 신고는 [SECURITY.md](SECURITY.md)를 따라 주세요.

![보안·신뢰 화면: 평가한 커밋, 빌드 일치 표시, 10개 검증 영역 PASS 6·미검사 3·재검사 필요 1](docs/screenshots/v1.3.1/security.webp)

## 지원 환경과 알려진 제한

- 관리 서버와 원격 대상 모두 **Ubuntu 22.04** 기준입니다. 다른 배포판·버전은 지원한다고 표시하지 않습니다.
- Ubuntu 22.04.5 가상 머신에서 새 설치(v1.2.3), v1.2.4 로 업데이트, root 헬퍼 재설치, 롤백, 재부팅 뒤 자동 시작을 확인했고(2026-12-23), v1.3.0 으로 업데이트와 헬퍼 재설치, 브라우저 화면, 방화벽 자동 롤백을 확인했습니다(2026-12-25). 물리 서버와 서로 다른 두 컴퓨터로는 확인하지 못했습니다([무엇을 어느 버전에서 확인했나](docs/INSTALLATION.md#ubuntu-2204-에서-확인한-것)). v1.4.0의 [보안 점검 범위](docs/SECURITY_AND_TRUST.md)에는 미실시 항목이 있습니다.
- 원격 실측은 노드 1대에서 했습니다(v1.1.0)([기록](docs/REMOTE_NODE_VERIFICATION.md)). DNS 보조 서버, NFS/Samba 클라이언트, MariaDB 복제처럼 여러 대가 필요한 구성은 검증하지 않았습니다.
- v1.1.0 검증에서는 SSH를 끊는 방화벽 규칙의 자동 복구(2026-12-09 개발 시점에는 실측), `ens32`·DNS·기본 경로 변경, 전체 패키지 업그레이드를 실측하지 않았습니다. 재부팅 후 서버 설정(fstab, sysctl 등)의 유지와 물리 디스크 작업은 확인한 적이 없습니다.
- 서비스 문법 검사는 저장 **후** 실행합니다(저장 전 검사는 JSON·YAML·systemd 유닛만). Tomcat은 애플리케이션 단위 중지가 없습니다.
- 여러 관리자 계정, 역할 기반 접근 제어, HTTPS 종단은 없습니다. 외부에서는 SSH 터널이나 [Tailscale Serve](docs/PHASE5_TAILSCALE.md)를 쓰세요.

## 문서

[설치](docs/INSTALLATION.md) · [업그레이드·롤백](docs/UPGRADE.md) · [배포·운영](docs/DEPLOYMENT.md) · [화면 디자인](docs/DESIGNS.md) · [성능](docs/PERFORMANCE.md) · [문제 해결](TROUBLESHOOTING.md) · [서비스 콘솔](docs/SERVICE_CONSOLES.md) · [편집기](docs/EDITOR_GUIDE.md) · [토폴로지](docs/TOPOLOGY.md) · [통합 대시보드](docs/FLEET_OVERVIEW.md) · [강사 가이드](docs/INSTRUCTOR_GUIDE.md) · [개발 역사](docs/DEVELOPMENT_JOURNEY.md) · [고친 약점으로 배우기](docs/SECURITY_LESSONS.md) · [검증 기록](VERIFICATION.md) · [변경 이력](CHANGELOG.md)

개발: `./install.sh --with-tests` 뒤 `.venv/bin/python -m pytest -q tests`, `python3 scripts/check_i18n.py`.

## 라이선스와 브랜드

[Apache License 2.0](LICENSE). 포함된 서드파티(xterm.js, CodeMirror, JetBrains Mono, Pretendard)는 각자의 라이선스를 따릅니다 — [NOTICE](NOTICE).

<img src="docs/brand/prompt.png" width="64" align="left" alt="Prompt 마스코트">

**Prompt(프롬프트)** 는 HackNyang LAC의 마스코트입니다. 초록 고글의 `>_` 는 LAC가 모든 작업에서 보여 주는 명령 프롬프트를 뜻합니다 — [출처](docs/brand/PROVENANCE.md).

<br clear="left">
