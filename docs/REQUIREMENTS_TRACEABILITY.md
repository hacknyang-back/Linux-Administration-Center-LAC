# 요구사항 추적표 — v1.1 제품 개선 · 전문 관리 콘솔 (2026-12-13, 브랜치 `feature/lac-service-consoles`)

이 문서는 **처음 작성한 요구사항 원문**과 **지금의 코드·테스트·실측**을 항목별로 대조한다. 구현 설명은 각 기능 문서
(EDITOR_GUIDE, TOPOLOGY, SERVICE_CONSOLES, FLEET_OVERVIEW, DESIGN_SYSTEM)에 있고, 여기에는 판정과 근거만 적는다.
Push·Tag·Release 없음. 이 문서도 다른 문서처럼 **검증한 것보다 많이 주장하지 않는다.**

## 0. 원문과 판정 기준

| 원문 | 위치 | 비고 |
|---|---|---|
| v1.1 Master Directive (편집기·탐색기·토폴로지·브랜드·Juice·검증) | **저장소 밖** — 프로젝트 소유자의 작업 폴더에 있는 `HackNyang_LAC_v1.1_Master_Directive.md` | 내부 호스트명·계정 등이 들어 있어 공개 저장소에 복사하지 않는다. 아래 표의 "D§" 는 그 문서의 절 번호 |
| 전문 관리 콘솔 요구사항 | [REQUIREMENTS_SERVICE_CONSOLES.md](REQUIREMENTS_SERVICE_CONSOLES.md) | 아래 표의 "S§" |
| 콘솔 설계(조사·계획) | [SERVICE_CONSOLES_AUDIT.md](SERVICE_CONSOLES_AUDIT.md), [SERVICE_CONSOLES_PLAN.md](SERVICE_CONSOLES_PLAN.md) | 설계 문서이며 요구사항 원문이 아님 |

**원문이 저장소에 없는 요구사항(임의로 완료 처리하지 않음):**
* 중앙 통합 대시보드(Fleet Overview)와 공통 디자인 시스템(HADS)은 대화로 받은 지시로 구현했고, 그 **지시 원문은 저장소나 작업 폴더에
  요구사항 문서로 남아 있지 않다.** 남아 있는 것은 조사·설계·검증을 기록한 [FLEET_OVERVIEW.md](FLEET_OVERVIEW.md), [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) 뿐이다.
  이 두 영역은 **원문 대조를 할 수 없으므로** 아래 표에서 "원문 없음 — 설계 문서 기준" 으로만 적는다.

판정: **충족** = 코드가 있고 자동 테스트나 브라우저 확인이 있다 · **부분** = 일부만 구현했거나 일부 조건이 빠짐 · **미구현** · **결정(미구현)** = 원문의
다른 조항(보안 등) 때문에 일부러 하지 않음. "실측" 열은 실제 서비스가 있는 서버에서 확인한 범위다. 손으로 쓴 fixture·가짜 실행기는 실측이 아니다.

---

## 1. GUI 설정·텍스트 편집기 (D§2)

| 요구 | 판정 | 코드 | 테스트·확인 | 실측 |
|---|---|---|---|---|
| 진입: 파일과 권한 → 파일 선택 → 보기/편집, 인프라 서비스의 설정 파일 옆 열기/편집, 공통 편집기 하나 | 충족 | `lac/static/js/editor.js`, `files.js`, `svc/summary.js` (`svcConfigs`) | `scripts/svc_fixtures.py` `entry_checks` (NFS·Samba·DHCP 진입), `ui_audit.py --interact` | 개발 VM 브라우저 (VERIFICATION.md v1.1) |
| 줄 번호·강조·검색·Undo/Redo·들여쓰기·줄바꿈·미저장 표시·Diff·읽기 전용 | 충족 | `lac/static/vendor/codemirror` (로컬 번들), `editor.js` | 브라우저 회귀(VERIFICATION.md v1.1 "Browser regression") | — |
| 파일 유형별 구문 강조 | **부분** | `editor.js` 모드 표: nginx(BIND `named.conf` 도 이 모드), shell, YAML, JSON, XML, HTML, TOML, properties(ini·conf·sshd·apache·systemd 유닛) | — | `.vimrc`·Markdown·DNS zone 파일 전용 강조는 없음(일반 텍스트). 추가하려면 CodeMirror 번들을 다시 빌드해야 해 이번에 하지 않음 |
| 텍스트 판별(NUL·인코딩·BOM·CRLF·끝 개행·크기·특수 파일·/proc /sys /dev) | 충족 | `lac/core/textfile.py` | `tests/test_editor.py`: `test_non_text_and_secret_content_is_not_returned`, `test_large_file_refused_without_reading`, `test_fifo_device_and_directory_are_not_opened`, `test_crlf_bom_and_missing_final_newline_are_kept`, `test_mixed_line_endings_are_read_only` | — |
| 선택한 서버의 파일만, 서버 측 대상 검증 | 충족 | `lac/web/app.py` `/api/editor*`, `X-LAC-Target` | `test_wrong_host_is_refused`, `test_forged_version_or_path_change_is_refused` | 원격은 127.0.0.1 임시 sshd |
| 보호 경로(shadow·개인키·자격증명·LAC 데이터), root 로 무조건 읽는 API 금지 | 충족 | `textfile.classify`, `_editor_deny` | `test_protected_paths_are_never_read`, `test_credential_like_names_are_denied`, `test_lac_own_data_dir_is_denied` | — |
| 강사가 학생의 `0750` 홈 안 파일 열기 | **결정(미구현)** | — | — | D§2.3 의 "권한 없는 파일을 root 로 무조건 읽는 일반 API 금지" 때문에 우회를 만들지 않음. 수업 대안은 EDITOR_GUIDE §3 |
| 저장 절차 1–8(버전·Diff·직전 재확인·링크/TOCTOU·원자적 교체·메타데이터 보존·백업·실패 시 원본 유지) | 충족 | `textfile.safe_replace`, `actions/editor.py` | `test_conflict_when_file_changed_after_open`, `test_safe_replace_detects_change_between_check_and_rename`, `test_symlink_swapped_in_after_open_is_refused`, `test_parent_directory_swapped_for_symlink_is_refused`, `test_hardlinked_file_is_refused`, `test_acl_and_xattr_are_preserved`, `test_failed_write_keeps_original` | 개발 VM: 헬퍼로 유닛 파일·`sshd_config` 저장 (VERIFICATION.md v1.1) |
| 감사에 원문·Diff·비밀 없음 | 충족 | `audit.py`, 편집기 액션 | `test_audit_never_contains_the_content`, `test_audit_row_never_holds_content_or_diff` | — |
| 백업 보존 관리 | 충족 | 로컬: 파일마다 최신 10개. 원격: 같은 파일의 30일 지난 백업 삭제 (2026-12-13) | `test_remote_save_prunes_old_backups_of_that_file_only` (실제 Ansible + 임시 sshd) | 별도 원격 서버 없음 |
| 문법 검사와 적용 분리, 적용은 사용자 승인 | 충족 | `editor.js` `nextSteps`: 검사 가능한 서비스는 **검사 성공 전 적용 버튼 꺼짐** (2026-12-13) | `test_service_check_is_offered_only_where_it_parses_the_file`, `editor_apply_checks` | — |
| 저장 전 후보 검사(JSON·YAML·systemd) | 충족 | `/api/editor/check` | `test_candidate_checks_json_yaml`, `test_candidate_check_systemd_unit` | — |
| 저장 전 후보 검사(sshd·smb·named·dhcpd 를 임시 사본으로) | **결정(미구현)** | — | — | 헬퍼에 새 root 실행 경로가 필요해 이번 범위에서 하지 않음. 저장 후 실제 활성 구성 검사 + 적용 차단으로 대신함 |
| 원격 파일(선택한 노드에서 읽기, Ansible 쓰기, 충돌) | 충족 | `actions/editor.py` `_remote` | `test_remote_read_and_ansible_save_over_real_ssh`, `test_remote_save_rechecks_the_file_right_before_replacing_it` | **127.0.0.1 임시 sshd 만.** 별도 원격 서버 NOT VERIFIED |
| 원격 장애·타임아웃·거부된 sudo 경로 | **부분** | 연결 불가 = 오류 표시, 거부된 sudo = `permission_required`·`?`, 신호로 죽은 ssh = 연결 오류 | 연결 불가 서버 브라우저 확인, `tests/test_remote.py` | 테스트 노드의 sudo 없는 계정으로 조회·변경 확인(2026-12-13). 저장 도중의 연결 끊김은 자동 테스트만 |

## 2. 파일 탐색기 · 작업 공간 (D§3)

| 요구 | 판정 | 코드 | 테스트·확인 | 실측 |
|---|---|---|---|---|
| 드래그·키보드 리사이즈, 전체 너비, 패널 접기, 편집기 확대 | 충족 | `lac/static/js/files.js` (`ws-sep`, role=separator) | `ui_audit.py --interact`, V1.1_UX_REVIEW.md "파일 탐색기 사용성" | 개발 VM 브라우저 |
| 이름·권한·소유자 열 우선 보존, 긴 경로 전체 보기, 다중 선택·정렬·breadcrumb | 충족 | `files.js` | `explorer_checks`, `e2e_ui.py` (선택한 파일에만 일괄 chmod) | 개발 VM |
| 실제 rwx·8진수·소유자/그룹, 색만으로 판단하지 않음 | 충족 | `files.js`, `queries/files.py` | `explorer_checks` | 개발 VM `stat` 과 비교 (VERIFICATION.md v1.1) |
| 1366×768·1440×900·1920×1080·390px·110% | 충족 | — | `ui_audit.py --interact` (322개 화면, 2026-12-12 · 2026-12-13 `eda82f9` 다시 0), `e2e_consoles.py` 7개 크기·110% | 실제 프로젝터·스크린 리더는 미검증 |
| 작업 대상 정확성(UI 수정이 삭제·압축 대상을 바꾸지 않음) | 충족 | — | `e2e_ui.py` chmod·ZIP-AES, 감사 후 "일괄 작업" 확인 | — |
| 파일 고르기 대화상자의 권한 열 | **충족(2026-12-13)** | `files.js` `pickPath` → `explorer({compact: true})`: 이름·**권한(rwx + 8진수)**·`소유자:그룹`·크기 (수정 시각은 본 화면에만) | `picker_checks` (390px 에서 페이지 가로 스크롤 없음 포함) | — |

## 3. 실시간 서비스 토폴로지 (D§4)

| 요구 | 판정 | 코드 | 테스트·확인 | 실측 |
|---|---|---|---|---|
| 자동 발견(관리 서버 포함), 패키지·유닛·PID·LISTEN·설정 파일 연결 | 충족 | `lac/core/queries/discovery.py`, `pages/topology.js` | `tests/test_discovery.py` (20) | 개발 VM: apache 설치·실행·중지, nginx 와 80 충돌, mariadb (TOPOLOGY.md §3) |
| 상태 구분(설치·실행·중지·설정만·포트 미확인·접근 불가·미설치·검사 전) | 충족 | `classify` | `test_discovery.py`, `unread_checks` | 2026-12-13: 콘솔·서비스 화면·토폴로지가 **같은 상태 이름**을 씀(`discovered`) — `test_infra_status_carries_the_topology_state`, `state_word_checks` |
| 80 LISTEN 을 외부 접속 성공으로 표시하지 않음 | 충족 | 역할 토폴로지: 포트 열림 + 애플리케이션 미검사 = 파란색 | `topology_checks` | 개발 VM 연결 시험 |
| 카드에서 상세 관리 화면·설정 편집기로 이동, 서버 선택 유지 | 충족 | 카드의 전문 콘솔 링크·설정 열기 (중지된 서비스 포함) | `topology_checks` | — |
| 역할 기반 WEB→WAS→DB 보존, 설정 관계와 시험으로 확인된 관계 구별, 허위 녹색 없음 | 충족 | `/api/topology`, `/api/topology/check` | `topology_checks` (미검사 애플리케이션은 녹색 아님) | 개발 VM: Client→WEB:80 HTTP 200, WEB→DB:3306 |
| 한 서버 안 여러 서비스의 관계 | **부분 → 개선** | 2026-12-13: `ss -tn state established` 로 **양 끝이 이 서버인 연결**을 받는 서비스별로 표시(관찰 = 실선). root 없이 읽어 접속한 프로그램 이름은 모름 | `test_local_links_pair_both_ends_and_name_the_service_that_listens`, `test_discover_reports_local_links_and_unknown_when_ss_fails`, `topology_inside_checks` | 개발 VM: 127.0.0.1:22 에 TCP 연결을 연 동안 `ssh 22/tcp 1개` 로 나타남(읽기만). 설정에서 유도한 관계(프록시 대상 → 백엔드)는 그리지 않음 |
| 데이터가 없으면 빈 상태 설명 | 충족 | 2026-12-13: 실행 중 서비스가 없으면 `apt install` → `systemctl start` → `ss -lntp` 실습 안내 | `topology_inside_checks` | — |
| 원격 선택 시 원격 상태만 | 충족 | `ex_for`, SSHExecutor | `test_discovery.py`, `tests/test_remote.py` | 127.0.0.1 임시 sshd 만 |

## 4. Prompt 브랜드 (D§5) · Juice (D§6)

| 요구 | 판정 | 근거 | 실측 |
|---|---|---|---|
| 정식 마스코트만, 크롭만(가짜 고해상도 없음), FAC 이미지 혼입 없음 | 충족 | `scripts/brand_crop.py` (원본 sha256 확인), [brand/PROVENANCE.md](brand/PROVENANCE.md) | 대시보드 72px(2026-12-13 문서 수정: 56px 로 잘못 적혀 있었음) |
| 사이드바·대시보드·로그인·파비콘·README | 충족 | PROVENANCE.md 표 | — |
| Juice 공식 MCP·Skill, 연결 확인 후 호출, 합성 자료만 전송 | 충족 | [JUICE_USAGE.md](JUICE_USAGE.md) | 시안 3개(호출 2회) |
| 대표 화면 4개 시안(대시보드·탐색기+편집기·토폴로지·서비스 상세) | **부분** | 대시보드 2방향 + 파일 탐색기 1개. 토폴로지·서비스 상세 시안은 크레딧 부족으로 **만들지 않음** (JUICE_USAGE.md). 이번 작업에서도 Juice 를 호출하지 않음 | — |
| Before/After 같은 조건 캡처 | 충족 | V1.1_UX_REVIEW.md | — |

## 5. 전문 관리 콘솔 (S§3–S§17)

| 요구 | 판정 | 코드 | 테스트·확인 | 실측 (관리 서버 dev-linux-01, 읽기만) |
|---|---|---|---|---|
| S§3 인프라 서비스 요약 유지 + 콘솔로 이동 | 충족 | `pages/infra.js`, `svc/summary.js` | `tests/test_consoles.py`, `e2e_consoles.py` 실제 부분 | 서비스 상태가 `systemctl`·`dpkg`·`ss` 와 일치 (`compare_consoles.py`) |
| S§4 서비스 9종 분리, 왼쪽 메뉴 늘리지 않음 | 충족 | `svc/catalog.js`, `#/svc/<id>/<tab>` | `test_consoles.py` | — |
| S§5 커널·시간 재배치, 기존 sysctl 보존, 옛 링크 호환 | 충족 | SERVICE_CONSOLES.md "커널 파라미터의 위치" | `kernel_checks` | — |
| S§6.1 DHCP 대시보드(풀·임대 시간·Router/DNS·유효 임대·예약·남은 주소·최근 이벤트) | 충족 | `svc/dhcp.js` 개요(2026-12-13: 풀 표 + 최근 DHCP 메시지 5개) | `dhcp_overview_checks`, `test_service_parsers.py` | **미설치 — 실측 없음** |
| S§6.2 주소 풀·임대·예약·설정 연결·로그 | 충족 | `svc/dhcp.js`, `/api/infra/dhcp`, `/dhcp/events` | fixture 확인 | 미설치 |
| S§6.3 임대 기록 ≠ 온라인, 관리망에 DHCP 활성화 금지 | 충족 | "만료 전" 표현, abandoned 별도 | fixture | DHCP 서비스를 켜지 않음 |
| S§7.1 영역 탐색(정·역방향, primary/secondary, 파일, SOA, 유형) | 충족 | `svc/dns.js`, `actions/dns.py` | `tests/test_dns.py` | 미설치 |
| S§7.2 레코드(SOA·NS·A·AAAA·CNAME·MX·PTR·TXT·SRV), TTL·출처 | 충족 | 조회·질의 유형에 SRV·SOA (2026-12-13) | `test_dns.py` | 미설치 |
| S§7.3 검사·실제 질의·응답 서버·응답 코드·반환 레코드, 파일 ↔ 응답 구분 | 충족 | 2026-12-13: `aa` 플래그(권한 있는 응답인지), 응답 서버, authority 절 | `dns_flag_checks`, `test_dns.py` | 미설치 |
| S§7.3 view·동적·복제를 잘못 해석하지 않음 | 충족(제한 있음) | view 읽기 전용, 동적·서명 영역 편집 거부 | `test_dns.py` | secondary 영역의 masters 는 표시하지 않음 |
| S§8 NFS(설정 ↔ 실제 공유 대조, 옵션, 마운트, 원격 클라이언트는 미확인 표시) | 충족 | `svc/nfs.js` (2026-12-13: 공유 행에서 설정 파일 열기) | `tests/test_nfs.py`, `nfs_checks`, `entry_checks` | 미설치 |
| S§9 Samba 상태·공유·정책·유효 사용자·Guest·세션·열린 파일·로그 | 충족 | `svc/samba.js` | `samba_checks` | 미설치 |
| S§9 공유 접근 검증 결과 | **충족(2026-12-13)** | `/api/infra/samba/probe`: 이 서버가 자신에게 `smbclient -N -L //127.0.0.1` | `test_samba_probe_lists_announced_shares_or_says_refused`, `samba_access_checks` | 미설치 — 실측 없음 |
| S§9 smb.conf 와 파일시스템 권한·ACL 의 관계 시각화 | **충족(2026-12-13)** | `/api/infra/samba/access`: 계정·그룹마다 smb.conf 허용(read only, read/write list) ↔ 폴더 mode·ACL(소유자→ACL 사용자(mask)→그룹→기타, 디렉터리 x) → 클라이언트가 겪는 결과 | `tests/test_samba_access.py` (그룹 비트 결합, write list 우선, 소유자 항목), 라우트 시험(심볼릭 링크 경로, force user, 읽지 못한 ACL·smb.conf), `samba_access_checks` | 미설치. 상위 폴더·smbpasswd 등록·`%U` 치환·`hosts allow` 는 판단하지 않음 |
| S§10 Apache/Nginx(사이트·listen·root·프록시·TLS·검사·Reload/Restart·로그), ProxyPass ≠ 연결 성공 | 충족 | `svc/web.js` (2026-12-13: 실행 중이면 reload 버튼) | `web_checks`, `unread_checks` | Apache 기본 사이트가 `apache2ctl -S` 와 일치. Nginx 사이트 비교는 미검증(root) |
| S§11 Tomcat(커넥터·앱·WAR 경로·상태·배포·재배포·오류 로그·HTTP 검사) | 충족 | `svc/tomcat.js` (2026-12-13: WAR 경로·시각, 앱별 재배포, Tomcat 로그 파일) | `test_tomcat_war_paths_and_log_files`, `tomcat_ops_checks` | 미설치 |
| S§11 앱별 중지 | **결정(미구현)** | Tomcat Manager(자격증명 필요)를 쓰지 않는다는 결정 — 하드코딩 금지 조항 | — | 해제(undeploy)는 있음 |
| S§12 MariaDB(버전·주소·DB·접속·자원·로그·계정·권한·복제) | 충족 | `svc/mariadb.js` (2026-12-13: 전역 권한, 자원 카운터, DB 별 크기) | `test_mariadb_global_privileges_resources_and_sizes`, `mariadb_rights_checks` | DB 목록을 콘솔에서 읽음. **새 SQL(전역 권한·크기)은 실제 DB 에서 실행해 보지 못함**(헬퍼 재설치 필요) |
| S§13 SSH/SFTP(유효 설정 ↔ 파일 값, Match, 키, 로그인 기록, 세션, 검사) | 충족 | `svc/ssh.js` | `test_infra_api.py`, `review_checks` | `sshd -T` 포트가 실제로 열림, `who` 세션 일치 |
| S§14 시간(시각·시간대·NTP·timesyncd/chrony·소스·오프셋·실패·**동기화 실행**) | 충족 | `svc/time.js`; 2026-12-13 `time.sync_now` (chrony: burst·waitsync·makestep, timesyncd: restart) | `tests/test_time_sync.py`, `time_sync_checks`(미리보기만) | timesyncd 값이 `timedatectl` 과 일치. **동기화 실행은 관리 서버 시계를 바꾸므로 실행하지 않음** |
| S§15 공통 구조(요약·전문 영역·출처·로그·검사·변경·감사) | 충족 | `svc/workspace.js`, `prov.js` | `test_consoles.py` | — |
| S§16 편집기 연결(DNS·DHCP·Apache·Samba·NFS 에서 설정 열기), 우회 경로 없음 | 충족 | 2026-12-13: NFS 공유 행, Samba 공유 상세, DHCP 서브넷에 열기·편집; `named.conf.local/.options`, `exports.d/lac.exports` 추가 | `entry_checks` | — |
| S§17 서비스 구조 시각화, 설정 관계와 실측 연결 구분 | **충족(2026-12-13)** | `svc/flow.js`: 7개 콘솔 개요에 사슬(점선 = 설정·기록, 실선 = 실행 상태·실제 요청, 읽지 못함 = "알 수 없음", 보내지 않은 요청 = "아직 요청하지 않음") | `flow_checks` (15) | fixture 만 |

## 6. 보안·검증 조항 (D§7, S§21–S§24)

| 요구 | 판정 | 근거 |
|---|---|---|
| 기존 v1.0.1 PASS 를 새 코드의 PASS 로 단정하지 않음 | 충족 | Trust Center 는 "평가 후 코드 변경" 표시 유지. 평가 증거(`docs/security-evidence/`)는 **갱신하지 않음** |
| SAST·SCA·비밀정보 재점검 | 충족(부분 재실행) | 2026-12-13 `scripts/security/run_sast.sh` (커밋 `c00ce6c`, `f08cbb5`, `eda82f9` — 결과 같음): Bandit 의 새 항목은 시험 fixture 의 `0.0.0.0` 문자열 2개뿐, Tomcat XML 관련 항목은 사라짐. Semgrep(LAC 규칙 포함) 새 항목 0. Gitleaks: 기존 `xterm.js` 오탐 1건. pip-audit: ansible-core `PYSEC-2026-3458`(기존). DAST·악성코드·트래픽·strace 는 재실행하지 않음 원격 실측 뒤 `e1e76f0` 에서 다시 실행 — 항목 단위로 같음. |
| root helper 변경 시 버전 불일치 차단 + 재설치 요청, 몰래 설치하지 않음 | 충족 | `lac/core` 가 2026-12-13 작업으로 바뀌어 **설치된 헬퍼는 다시 이전 버전** → root 작업은 `permission_required`. 재설치는 사용자가 `sudo bash scripts/setup-privileged.sh` |
| 원격 노드 없으면 BLOCKED 로 기록 | 충족 | 2026-12-13 테스트 노드가 생겨 원격 검증 수행 — [REMOTE_NODE_VERIFICATION.md](REMOTE_NODE_VERIFICATION.md) |
| 관리망 DNS·DHCP 변경 금지, 위험한 서비스·네트워크 변경 금지 | 충족 | 관리 서버는 읽기만. 테스트 노드의 DHCP 는 veth/네임스페이스·dummy 에서만, `ens32`·DNS·기본 경로는 바꾸지 않음, SSH 를 끊는 단계는 실행하지 않음 |

## 7. 아직 남은 것 (요약)

> **원격 실측 (2026-12-13):** 관리 서버와 다른 테스트 노드에서 조회·변경·복구를 확인했다 —
> [REMOTE_NODE_VERIFICATION.md](REMOTE_NODE_VERIFICATION.md). 위 표의 "실측" 열 중 원격 항목은 그 문서가 최신이다.

1. 실제 BIND·dhcpd·NFS·Samba·Tomcat·chrony·MariaDB·TLS 사이트: 테스트 노드에서 확인. 남은 것 — 복제 MariaDB, 여러 노드 구성, 관리망 DHCP(금지).
2. 별도 원격 서버의 편집기 저장·콘솔 조회: 테스트 노드에서 확인 (`verify_editor.py` 27/27, 비교 47/47).
3. 헬퍼 재설치 후에 할 것: 관리 서버에서 `compare_consoles.py`·`verify_privileged.py` 재실행(2026-12-13 마지막 `lac/core` 변경 이후).
4. 결정으로 하지 않은 것: 학생 홈 root 읽기, 저장 전 서비스 문법 검사(임시 사본), Tomcat 앱별 중지, 추가 구문 강조, 토폴로지·서비스 상세 Juice 시안.
5. 설정에서 유도한 서비스 간 관계(Nginx 프록시 → Tomcat 등)는 토폴로지에 그리지 않음 — 관찰된 연결만 그림.
6. 보안 평가 전체(DAST 등) 재실행과 평가 증거 갱신 — 정식 릴리스 전에 필요.
