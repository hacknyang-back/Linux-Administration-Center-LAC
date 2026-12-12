# 설정 편집기 가이드와 정책 (v1.1)

English summary at the end.

## 1. 어디서 여나

| 진입점 | 동작 |
|---|---|
| **계정과 권한 → 파일과 권한** | 파일을 선택하면 오른쪽 패널에 `내용·편집 / 권한·ACL / 파일 상세 / 변경 비교` 탭. 텍스트 파일 **더블클릭 = 읽기 전용 미리보기**, 폴더 더블클릭 = 이동. |
| **인프라 서비스** | 각 서비스의 설정 파일 경로 옆 `열기`(읽기 전용) / `편집`(편집 모드로 열기). 같은 서버(선택한 대상)에서 공용 편집기가 전체 화면 창으로 열림. |
| **토폴로지 → 실시간** | 서비스 카드의 `설정 열기`. |
| 주소 | `#/permissions?path=<폴더>&file=<파일>&open=1` |

편집기 머리글에는 항상 **대상 서버(로컬/원격, 주소)**, 전체 경로, 소유자:그룹, 모드(rwx + 8진), 크기, 수정 시각,
인코딩·줄바꿈, sha256 앞부분, 편집 가능 여부와 그 이유가 보입니다.

## 2. 기능

줄 번호, 현재 줄 강조, 문법 강조(Nginx, Apache, sshd, systemd 유닛, INI, named·dhcpd, DNS zone, 이름-값 설정, Shell, YAML, JSON,
XML/HTML, TOML — 아래 편집기 바닥줄에 고른 형식이 표시됨), 찾기/바꾸기(Ctrl+F),
실행 취소/다시 실행, 자동 들여쓰기, 들여쓰기 단위(탭 / 2·4·8칸), 긴 줄 줄바꿈, 저장 안 됨 표시(탭의 점),
변경 비교(통합 diff), 저장(Ctrl+S), 디스크에서 다시 불러오기, 읽기 전용 모드, 전체 화면(Esc 로 복귀), 작업 영역 넓히기.
Tab 은 들여쓰기입니다 — 편집기 밖으로 포커스를 옮기려면 Esc 다음 Tab.

CodeMirror 6 을 `lac/static/vendor/codemirror/cm6.js` 로 로컬 번들(CDN 없음, CSP `script-src 'self'`). 번들에 없는 설정 형식의 강조 규칙은
`lac/static/js/syntax.js` 에 있다(`tests/test_syntax.py`). 강조는 보기 편의이며 문법 검사가 아니다.
재빌드: `tools/codemirror` 에서 `npm ci && npm run build` (버전 고정, `npm audit` 0건).

## 3. 무엇을 열 수 있나 (정책)

| 구분 | 예 | 결과 |
|---|---|---|
| **보호(표시 안 함)** | `/etc/shadow`·`gshadow`, sudoers(.d), `/etc/ssl/private`, NetworkManager 연결 비밀, `/root`, `/proc` `/sys` `/dev` `/run`, LAC 데이터·설정·헬퍼, `id_*` 개인키, `.env*`, `.netrc`, `.pgpass`, `*.key/.p12/.kdbx/.db/.sqlite`, `*_history`, 내용에 개인키가 있는 파일 | `protected` / `private_key` — 내용은 서버에서 읽지도 반환하지도 않음 |
| **시스템 편집 허용 목록** | nginx, apache2, sshd(+`sshd_config.d`), samba, bind, dhcpd, exports, chrony/timesyncd, mariadb `conf.d/*.cnf`, tomcat9 `server.xml`, `/etc/systemd/system/*.service|socket|timer`, sysctl, `/var/www/html/*` | root 헬퍼로 저장(헬퍼가 root 로 정책을 **다시** 검사). sshd 는 파일 이름 재입력, 나머지는 확인 |
| **시스템 읽기 전용** | netplan·NetworkManager·`/etc/network`(→ 네트워크 화면, 자동 롤백), ufw(→ 방화벽), fstab·crypttab·`/boot`·grub(부팅 위험 → 저장소), passwd·group(→ 사용자/그룹), PAM·`/etc/security`, hosts·resolv.conf | 읽기만, 이유와 가야 할 화면 표시 |
| 그 밖의 시스템 경로 | `/etc/hostname`, `/usr/...` | 읽기 전용("허용 목록 밖") |
| 일반 파일 | 자기 홈, `/tmp`, `/srv` 의 자기 파일 | LAC 계정 권한으로 직접 저장 (root 아님) |

읽기는 **언제나 LAC 계정(원격은 SSH 계정) 권한**입니다. 편집기 때문에 root 로 읽는 경로나 범용 root 쓰기 API 는 없습니다.

**강사가 학생 홈의 파일을 열 때:** 학생 홈이 `0750`(Ubuntu 22.04 기본: `/etc/login.defs` 의 `HOME_MODE`, `/etc/adduser.conf` 의 `DIR_MODE`, 이 VM 에서 확인)이면 LAC 계정은 그 안의 파일을 읽지 못하고 편집기는
"권한 없음" 을 보여 줍니다. 이것은 의도한 동작입니다 — v1.1 지시(§2.3)가 "권한 없는 파일을 root 로 무조건 읽는 일반 API" 를 금지하므로,
편집기에 root 읽기 우회를 만들지 않았습니다. 수업에서는 (1) 실습 파일을 `/srv`·`/tmp` 처럼 LAC 계정이 읽을 수 있는 곳에 두게 하거나,
(2) 파일과 권한 화면에서 학생이 ACL 로 강사 계정에 읽기를 주게 하는(`setfacl -m u:<강사>:rx ~` 와 파일에 `r`) 실습으로 이어 가세요 —
권한 거부 자체가 Linux 권한 수업의 소재입니다.

## 4. 저장 절차 (`file.save_text` 액션)

1. 열 때의 버전 = `sha256:dev:inode:size:mtime_ns`. 저장 미리보기 시트에 diff(+/− 줄 수)와 실행할 내부 API·교육용 CLI 대응 명령 표시.
2. 가드: 정책, 심볼릭 링크(마지막 구성요소뿐 아니라 **모든 상위 경로**), 하드 링크(nlink≠1 거부), 혼합 줄바꿈, 원격 xattr/ACL, 소유자, 대상 서버 일치(`host`).
3. 사전 검사: 버전이 다르면 **409 성격의 `conflict`** — 아무것도 쓰지 않음. UI 는 `디스크 ↔ 내 편집 비교 / 디스크 버전 불러오기 / 내 텍스트 유지하고 디스크 버전 기준으로 다시 저장`.
4. 쓰기(로컬): 상위 디렉터리를 `O_PATH|O_NOFOLLOW` 로 한 단계씩 열고(경로 바꿔치기 방지), root 일 때는 상위 디렉터리가 root 소유·그룹/기타 쓰기 불가인지 확인 →
   대상 fd 에서 버전 재확인 → 백업(0700 디렉터리, 0600 파일, 최근 10개) → 같은 디렉터리의 `O_EXCL|O_NOFOLLOW` 임시 파일에 쓰고 소유자/그룹/모드/xattr(ACL 포함) 복사, fsync →
   rename 직전 대상이 그대로인지 다시 stat → `rename` + 디렉터리 fsync → 다시 읽어 sha256 비교 → 실패하면 백업으로 복원. 거짓 성공 없음.
5. 인코딩(UTF-8, BOM 유무), 줄바꿈(LF/CRLF), 마지막 줄바꿈 유무를 그대로 유지. UTF-8 이 아닌 파일·바이너리는 열지 않음.
6. 검증 단계: `sha256sum`, `stat -c '%U:%G %a'`, ACL 이 있으면 `getfacl`.
7. 감사 로그: 경로·크기·sha256 만. **내용·diff·비밀번호는 기록하지 않음** (`<N bytes, sha256 … — content not recorded>`).

백업 위치: root 헬퍼 `/var/backups/lac-editor/`, LAC 계정 `<LAC data>/state/editor-backups/`, 원격 `/var/backups/lac-editor`(sudo) 또는 `~/.cache/lac-editor-backups`.

## 5. 저장 ≠ 적용

저장은 파일만 바꿉니다. 서비스는 **reload/restart 하지 않습니다.** 저장 후 편집기에 "다음 단계(자동 아님)" 카드:

* **활성 구성 검사** (`infra.check`: `nginx -t`, `apache2ctl configtest`, `sshd -t`, `named-checkconf -z`, `testparm -s`, `dhcpd -t`) — 범위 표시: *저장 후 서버의 실제 활성 구성 전체*.
  설정 파일을 실제로 해석하는 이 6개 서비스에만 제안합니다. NFS(`exportfs -v`), 시간(`timedatectl show`), MariaDB(`mariadb-admin ping`)의 명령은 편집한 파일을 읽지 않으므로 검사로 제안하지 않습니다.
* **적용** — `service.reload <unit>` 또는 유닛 파일이면 `systemctl daemon-reload` (`service.daemon_reload`). 각각 별도 액션(미리보기·감사).
  검사할 수 있는 서비스(위 6개)는 **검사가 성공할 때까지 적용 버튼이 꺼져 있습니다.** 검사가 실패하거나 실행되지 않으면 버튼은 계속 꺼져 있고
  "검사를 통과하지 못해 적용하지 않음" 이 표시됩니다 — 문법 오류가 있는 설정으로 reload 해 서비스를 멈추는 일을 막습니다.
  reload 를 지원하지 않는 유닛(`systemctl show -p CanReload` 가 `no`, 예: `systemd-timesyncd`)에는 `service.restart` 를 제안합니다.
  reload 결과의 검증은 "유닛이 active" 까지입니다. `nginx -s reload` 처럼 신호만 보내고 끝나는 서비스는 직후 한두 요청이 이전
  설정으로 처리될 수 있으니 실제 요청(`curl`)으로 확인하세요(개발 VM 에서 관찰).
* 저장하면 먼저 **결과 시트**(실행된 내부 API, 헬퍼 경유 여부, 백업 경로, 검증)가 뜨고, 닫으면 편집기에 위 카드가 남습니다.
* `sshd_config` 같은 접속 관련 파일은 저장 전에 파일 이름을 **다시 입력**해야 저장 버튼이 켜집니다.
* **내용 검사(저장 전)** — JSON(`json.loads`), YAML(`yaml.safe_load_all`), systemd 유닛(`systemd-analyze verify`, 로컬만) 을 편집기 텍스트의 임시 사본으로 검사. 범위 표시: *편집기의 텍스트, 저장 전*.

## 6. 원격 서버

* 읽기: 선택한 서버에서 SSH 계정 권한으로 `python3 -I -c <고정 읽기 스크립트> <경로> <최대 크기>` (로컬과 같은 코드).
* 저장: 기존 Ansible 경로 — `file`(백업 디렉터리), `copy remote_src`(백업), `copy`(관리 서버의 0600 임시 파일 → 대상, owner/group/mode 지정). 시스템 파일은 연결 테스트에서 비밀번호 없는 sudo 가 확인된 경우만(`--become`). 실패는 실패로 표시.
* 백업을 만든 뒤, 파일을 바꾸기 직전에 서버의 파일을 **다시 읽어** 연 버전과 다르면 저장하지 않습니다(2026-12-12 감사 후 추가, 127.0.0.1 sshd 로 시험).
* 원격 백업 이름은 로컬과 같은 형식(`<경로 키>-<파일 이름>-<시각>-<임의값>.bak`)이고, 저장할 때마다 그 서버의 백업 폴더에서 **같은 파일의
  30일(`REMOTE_BACKUP_DAYS`) 이상 된 백업**을 지웁니다(`find . -maxdepth 1 -name '<키>-*.bak' ! -name <방금 만든 백업> -mtime +29 -delete`, 셸 없이
  Ansible command). Ansible copy 는 원본의 수정 시각을 백업에 그대로 남기므로, 백업을 만든 직후 그 시각을 지금으로 바꿉니다(`file state=touch`) —
  그렇지 않으면 오래 손대지 않은 설정 파일의 새 백업이 바로 지워집니다(리뷰에서 발견, 오래된 파일로 시험).
  방금 만든 백업과 다른 파일의 백업은 남습니다. 로컬은 파일마다 최신 10개를 남기는 방식 그대로입니다 — 원격은 SSH 로 목록을 정렬할 수 없어
  기간 기준입니다(2026-12-13, 127.0.0.1 sshd + Ansible 로 시험).
* 한계(문서화된 잔여 위험): 그 재확인과 Ansible copy 사이의 마지막 SSH 왕복 하나만큼의 TOCTOU 창은 남습니다(Ansible copy 에는 비교 후 교체 기능이 없음). 원격 xattr/ACL 은 보존할 수 없어 그런 파일은 읽기 전용.
* 검증 범위: 자동 테스트는 **같은 컴퓨터의 임시 비root sshd(127.0.0.1)** 를 원격 대상으로 사용합니다. 별도 원격 서버(DB-01 등)에서의 저장은 v1.1 에서 **NOT VERIFIED** — VERIFICATION.md.

## 7. root 헬퍼

시스템 파일 저장은 helper 의 `file.save_text` 를 거치며 헬퍼는 정책·버전·상위 디렉터리를 root 로 다시 검사합니다.
v1.1 은 `lac/core` 를 바꾸므로 **설치된 헬퍼와 버전이 다르면 root 저장은 `permission_required` 로 거부**되고 화면에
재설치 안내가 나옵니다(`sudo bash scripts/setup-privileged.sh`). LAC 는 헬퍼를 몰래 설치하거나 권한을 넓히지 않습니다.

---

## English summary

The editor (Files & permissions → Content · Edit tab, Open/Edit next to service config paths, live topology cards) always shows
the target server, full path, owner:group, mode, encoding/EOL and why the file is or is not editable. Reads always use the LAC
account's (remotely: the SSH account's) own permission. Protected files (shadow, sudoers, private keys, credentials, LAC's own
data, /proc /sys /dev …) are never read. Root writes only for an allow-list of service configuration files, re-checked by the
root helper. Saving is the `file.save_text` action: version check (409-like `conflict`), symlink/hard-link/parent-swap checks,
backup, O_EXCL temp file + fsync + rename keeping owner/group/mode/xattr/ACL/encoding/newlines, read-back verification, restore
on failure; the audit log never stores the content. Saving never reloads a service: the active-configuration check
(`nginx -t` …) and the reload are separate actions. Remote saves use Ansible `copy` with a backup on the target; remote
xattr/ACL files are read-only. Remote editing was verified on one separate Ubuntu 22.04 server (27 checks, see REMOTE_NODE_VERIFICATION.md).
