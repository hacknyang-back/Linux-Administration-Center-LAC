# Verification log

이 문서는 **날짜별 검증 기록**이다. 각 절의 수치는 그 시점 코드의 결과다. 최신 수업판은 아래 v1.4.0 절, 이전 버전은 각 release 절에 기록했다. 흐름은 [개발 역사](docs/DEVELOPMENT_JOURNEY.md).

## v1.4.0 release · 2027-01-02 KST

- 정식판 `2fea394`, 교육 기준 `5c54c689`, 실행 코드 `043605f`, 운영 회귀·파일 해시 확인 `6f410a5`. Ubuntu 22.04.5 일반 계정에서 `git gate test .venv/bin/python -m pytest -q`로 1,522건 통과, 실패 0, 별도 MariaDB 필요 1건 건너뜀. FastAPI와 Starlette 의존성의 사용 중단 예고 경고 2개가 있었다. 설치된 헬퍼에 대한 root 변경 시험은 수행하지 않았다.
- `node --test --experimental-test-isolation=none --test-reporter=spec docs/education/tests/*.test.js`는 72건 모두 통과했다. Chromium에서 표본 교재·로그인한 두 회차·임시 nginx·vi와 SSH 재접속을 확인했다. 학생 설명 평가, 물리 인쇄·프로젝터, 실제 다른 원격 호스트는 미실시다.
- [수업 시험 상세](docs/education/VERIFICATION.md) · [기준과 교차 측정](docs/education/PERFORMANCE.md) · [보안 검증 범위](docs/SECURITY_AND_TRUST.md). 메뉴와 실제 유닛 디렉터리 변경에 따른 회귀 실패 및 재검증을 상세 기록에 포함했다. 이전 실행의 누적 합계를 쓰지 않는다.
- Trust Center 근거를 갱신한 `f053818`에 대해 같은 전체 명령을 다시 실행했다. 1,522건 통과, 1건 건너뜀, 2개 경고였다. 준비된 두 판의 실행 파일 차이는 없고 보안 공개 근거와 문서만 달라졌다. 이력과 배포본의 비밀정보 검사도 다시 실행했다.
- 최종 실행 코드로 100회 왕복, 60분 24초 연속 관찰, 1,500건 중 HTTP 오류 0, 시험 유닛 재시작 12회 표시를 확인했다. [성능 검증서](docs/education/PERFORMANCE.md)에 기준을 넘긴 첫 표시 중앙값과 압축본 추가 조사, 종료 후 정리를 함께 기록했다.
- 후보 압축본을 풀어 VERSION, 교재 58개 파일과 서비스 자산, 무결성 목록 428개를 검사했다. 구판의 검증 함수로 후보 tar.gz와 SHA256SUMS를 확인했다. 임시 DB에서 1.3.1 → 1.4.0 → 1.3.1을 별도 프로세스로 기동하고 재로그인, 편집 파일과 감사 레코드 유지를 확인했다. 운영 설치 교체·사용자 서비스 업데이트·재부팅 시험은 하지 않았다.

## Default port 18710 (branch `feature/port-18710-ui-presets`, 2026-12-15) — NOT a release

Disposable Ubuntu 22.04 VM. Update tests ran isolated (`LAC_UNIT=lac-uptest`, own data dir and config) with the real `lac.service` stopped, so
no health check could be answered by it. The target was a **test build 1.1.99** made in a separate clone; the real next release has not been tested.

| What | Method | Result |
|---|---|---|
| New install, empty data dir | `./install.sh`, `./run.sh`, `./run.sh start/restart/status/stop` without any option | all on `http://127.0.0.1:18710` |
| Browser on that install | Playwright: create administrator, log out, log in, `/api/users`, Web Terminal | works; `ws://127.0.0.1:18710/ws/terminal` ran a shell command |
| Precedence | live processes: `config.json` 18796; + `LAC_PORT=18795`; + `--port 18798` | 18796 → 18795 → 18798 |
| Busy port | another server on 18797 | exits with the port number and `LAC_PORT=<다른 포트> ./run.sh` |
| Host check on 18710 | `curl -H Host:` `127.0.0.1:18710`, `localhost:18710` / `127.0.0.1:8000`, `evil.example:18710` | 200, 200 / 421, 421 |
| 1.1.0 → 1.1.99 without `LAC_PORT` | `./run.sh update 1.1.99 --from DIR --yes` | health check on 8000 fails → rolled back, 1.1.0 on 8000, admin/servers/audit 1/1/1 kept, login works |
| 1.1.0 → 1.1.99 with `LAC_PORT=18710` | same command | updated; unit has `Environment=LAC_PORT=18710`; status 18710; admin/servers/audit 1/1/1 kept |
| Automatic rollback with `LAC_PORT=18710` | release 1.1.98 broken on purpose | 1.1.0 back on 18710, data kept |
| Manual rollback | `./run.sh rollback` with / without `LAC_PORT=18710` | with: 1.1.0 on 18710, exit 0. Without: 1.1.0 runs on **8000**, the command reports `NOT answering` and exits 1 |
| Port pinned in the unit | `config.json` port 18790, `restart`; then `service install && restart` | still 18710; then 18790 |

Not tested: the privileged helper path with the new core (needs `setup-privileged.sh`), Tailscale Serve on 18710, an SSH tunnel from another computer.

## v1.1.0 (branch `feature/lac-v1.1-experience`, 2026-12-12) — NOT a release yet

> 출시 전 2026-12-12 시점의 기록이다(v1.1.0 은 2026-12-13 출시). 출시 코드의 결과가 아니다.

Environment: the same Ubuntu 22.04.5 VM that runs the installed v1.0.1 (port 8000; files and data untouched — on 2026-12-12 the
owner made the VM a dedicated v1.1 dev node: the v1.0.1 user service was stopped gracefully, the v1.1 root helper installed). v1.1 ran as a **separate dev
instance**: own checkout `~/linux-administration-center`, port 8041, own data dir / SQLite / config / admin account, no copy of
the installed database or SSH credentials. Test files only under `~/lac-dev-play` and pytest temp dirs. The v1.0.1 security
PASS is **not** carried over to v1.1 (the Security & Trust page shows "code changed after the assessment").

| What | Command / method | Result |
|---|---|---|
| Unit/integration tests | `.venv/bin/python -m pytest -q` | **228 passed** (v1.0.1: 157) — editor 57, discovery 14 |
| i18n | `python3 scripts/check_i18n.py` | 1229 keys used, 0 missing |
| Editor in the browser (local, LAC account) | Playwright scripts: double-click preview → Edit → type → Ctrl+S → diff sheet → save | success; file content, mode 0640 and owner kept; backup 0600 in `<data>/state/editor-backups`; audit without content |
| Editor conflict | file changed on disk between open and save | `conflict`, nothing written; compare / take disk / rebase offered |
| Unsaved-changes guard | navigate away with edits | confirmation dialog, route restored on cancel |
| Protected / read-only | `.env`, `/etc/shadow` → protected (not read); `/etc/hosts` → read-only (name_resolution); symlink → "open the real file" | as specified |
| System file via helper | see "Real services and root helper on the dev VM" below | PASS with the v1.1 helper (`b58f3477`) installed by the owner: unit file, Apache vhost, Nginx site, MariaDB cnf, `sshd_config` (browser) |
| Remote editor | pytest over a throwaway non-root sshd on **127.0.0.1** + Ansible 2.17 | read, save with backup on the target, conflict, temp-file cleanup, read-only/protected paths — PASS. **A separate remote server was NOT verified** in v1.1. |
| Live topology vs CLI (local) | `systemctl is-active / show -p MainPID`, `dpkg-query`, `ss -ltnH` vs `/api/discovery?refresh=1` | identical: ssh active MainPID 18408 → `owner_unknown` (no root ss); timesyncd MainPID 607 → `running_client`; apache2 `un` → not installed; LISTEN 22, 53, 631, 8000, 8041 (manager, excluded from "other"), 36765 |
| Topology scenarios (Apache run/stop, Nginx :80 conflict, MariaDB aliases, rc config-only, foreign mysqld) | `tests/test_discovery.py` (fake executor answering the real commands) + **real packages on the dev VM** (below) | PASS |
| Remote discovery | pytest over the 127.0.0.1 sshd | only the remote node, every command over ssh, manager not placed on it; unreachable target = error |
| UX before/after | `scripts/ux_shots.py` 1366×768, 1440×900 (100/110 %), 1920×1080, 390×844; light/dark; ko/en | Before 48 shots, After 96 shots: 0 JS errors, 0 page-level horizontal overflow; screenshots reviewed by eye |
| SAST/SCA/secrets | `scripts/security/run_sast.sh` (Bandit 1.9.4, Semgrep 1.189.0, pip-audit 2.10.1, Gitleaks 8.30.1) | Bandit High 3 / Medium 57 / Low 113 — all High and the new-code Medium items reviewed: no new defect (B108 = `/tmp` strings in the policy list; B102/exec = the constant reader source shared with the remote reader). Semgrep 6 + LAC rules 7: new-code items are the same exec and a chmod that tightens to 0700. Gitleaks: 1 known false positive in vendored xterm.js. pip-audit: LAC venv 0; Ansible venv: ansible-core 2.17.14 CVE-2026-11332 (`ansible-galaxy role install` only — LAC never calls ansible-galaxy; no fixed 2.17 release) |
| Security review finding | test `test_malformed_paths_never_reach_the_filesystem` | a 5000-char path raised OSError (HTTP 500) → fixed (`os_error`), commit 30cab66 |
| Juice-1 design | official MCP `https://api.tryjuice.ai/mcp` registered, official skill installed | **BLOCKED**: OAuth not completed (needs the owner in a browser); no Juice call made |

### Real services and root helper on the dev VM (2026-12-12)

The owner ran `sudo bash scripts/setup-privileged.sh` from the v1.1 checkout. Helper ping `b58f34771b8daafd` = app
`core_version` → `current: True`. Everything below went through the dev instance's HTTP API / browser, i.e. the same Action
registry → root helper path as the UI. Packages were installed with LAC's own `package.install` action. Port 80 was tested
sequentially (one web server at a time); SSH (22) and LAC (8041) stayed reachable throughout.

| Scenario | LAC | CLI comparison | Result |
|---|---|---|---|
| Version mismatch | a `lac/core` change during the run → app `2437b412…` ≠ helper `b58f3477…` | — | privileged action answered `permission_required` with the reinstall command; nothing ran as root ✅ |
| Unit file `/etc/systemd/system/lac-test-sleep.service` | open = `helper`, `system_edit`; save → `service.daemon_reload` | `systemctl show -p Description` | saved via helper, `root:root 644` kept, new inode (rename), backup in `/var/backups/lac-editor` (root 0700); stale version → `conflict`, nothing written; audit row has size + sha only. Restored: sha256 = original |
| `apache2` install | `package.install` (helper → apt) 14.7 s | `systemctl is-active` active, `ss` `*:80`, `curl` 200 | topology `apache running`, 80/tcp owned, PID 46309 = `MainPID` ✅ |
| Apache vhost `sites-available/000-default.conf` | save → `infra.check apache` (`apache2ctl configtest`) → `service.reload apache2` | `curl /lac-v11-check` 404 → 307 | ✅. Broken directive: saved, check **failed** (`AH00526 … Invalid command`), not reloaded → Apache kept serving 200. Restored through the editor: sha256 = original |
| Apache stopped | `service.stop` | inactive, no :80 | topology `stopped`, ports closed ✅ |
| `nginx` install (Apache stopped) | `package.install` | nginx active, `0.0.0.0:80` `[::]:80`, `Server: nginx` | topology `nginx running` 80 owned; Apache `stopped` ✅ |
| **Port 80 conflict** | `service.start apache2` while Nginx holds 80 | apache2 `failed`; journal `AH00072 … Address already in use` | Apache `port_conflict` (80/tcp held by nginx), Nginx `running` ✅ |
| Nginx site `sites-available/default` | save → `nginx -t` → reload; symlink `sites-enabled/default` → refused, real path offered | `curl /lac-v11-check` 204 | ✅; broken directive → `nginx -t` failed, not reloaded, still serving; restored = original. Note: `nginx -s reload` returns before new workers serve — one request right after the reload still got the old answer; LAC's reload check only claims `systemctl is-active`, which is correct |
| `mariadb-server` install | `package.install` 12.2 s | `127.0.0.1:3306`, MainPID 48391 | topology `mariadb running`, 3306 owned, loopback ✅ |
| MariaDB cnf `mariadb.conf.d/50-server.cnf` | save `port = 3307` → `service.restart` → `/api/infra/mariadb` variables | `ss` `127.0.0.1:3307` | port 3307 ✅. **Bug found:** discovery showed `running_noport` and 3307 as an "other listener" → fixed (88ec4dc, own-process socket = service port, marked non-default). Restored = original, port 3306 |
| `sshd_config` (browser) | Infra services → SSH → Edit; retype guard "sshd_config"; save; next-steps card → `sshd -t` | `dpkg -V openssh-server` clean after restore | comment-only line, never reloaded; save button disabled until retyped; `sshd -t` success; restored byte-identical; SSH access never interrupted ✅. **Bug found:** the save preview named `<LAC data>/state/editor-backups` although helper saves back up to `/var/backups/lac-editor` → fixed (88ec4dc) |
| Protected / not allowed, with the helper live | open + action preview (no write attempted) for sudoers, shadow, `/etc/lac/helper.json`, the helper binary, `debian.cnf`, host key, fstab, hostname, `sites-enabled/default`, `/etc/nginx/../shadow` | — | all refused: `protected` / `read_only` / `symlink` at open, `deny` guard in the preview (`..` normalised to `/etc/shadow`) ✅ |
| Shared port noise | Nginx and Apache both flagged "443 also wanted by …" with nothing on 443 | — | **fixed** (88ec4dc): only ports something listens on |
| Role view (WEB → DB) live | two servers registered on a throwaway sshd (own host key / authorized_keys, 127.0.0.1, random port), roles WEB and DB; "Test links" | — | configured links had no state before the test; Client→WEB:80 `HTTP 200`, WEB→DB:3306 run **on the WEB server over SSH**: MariaDB greeting `10.6.23`; Apache stopped → Client→WEB `Connection refused` ✅. Servers and sshd removed afterwards |
| Live view of a registered server | target = that server | every command `ssh -p … ` | `remote: true`; `sudo -n ss` refused there → owners unknown, shown as `owner_unknown` (not guessed) ✅ |

Final VM state: apache2 active + enabled (80), nginx installed, **stopped + disabled** (no boot race on 80), mariadb active
(127.0.0.1:3306), ssh unchanged, all edited files byte-identical to before. Evidence (real host name, kept outside the
repository): `~/lac-v1.1-evidence/scenarios/`.

### Final code, helper reinstalled (2026-12-12, helper `3d45585d11a3c1a4` = app, `current: True`)

The three fixes changed `lac/core`, so the owner reinstalled the helper once more. On the final code (commit `88ec4dc` + docs):

| Check | Result |
|---|---|
| The three fixes on the real system | Apache running + Nginx stopped → "also wanted" only for 80, no 443 warning ✅; MariaDB `port = 3307` → card `running`, 3307/tcp owned, labelled "not the default port", no "other listener" (screenshot `topo-4-mariadb-3307`), restored to 3306 byte-identical ✅; save preview of `/etc/ssh/sshd_config` names `/var/backups/lac-editor`, of an own file the LAC data directory ✅ |
| **Privileged regression** `scripts/verify_privileged.py` (all sections: users, services, network dummy, firewall test port, storage, LUKS, RAID/LVM, ACL, quota, infra, auto-rollback) | **181/181 checks OK**, no leftover lac-test accounts, directories, md/loop devices or NM profiles (`~/lac-v1.1-evidence/regression/verify_privileged-v1.1.txt`) |
| pytest / i18n | 228 passed / 1229 keys, 0 missing |
| Browser regression | editor save, conflict, navigation guard, protected/symlink/read-only/helper badges, Ctrl/Shift selection + bulk chmod on exactly the selected files — PASS, 0 JS errors |
| Screen matrix for the pages changed last (topology, infra, dashboard, permissions) | 96 shots (light/dark × ko/en × 6 viewports): 0 JS errors, 0 page overflow; reviewed by eye |
| SAST/SCA/secrets after the fixes | Bandit High 3 / Medium 58 / Low 113 — the one new Medium is B108 on the `/tmp/lac-demo` display constant in `scripts/readme_shots.py` (nothing written); Semgrep 6 + LAC rules 7 (unchanged); Gitleaks: xterm.js false positive; pip-audit: unchanged (ansible-core CVE-2026-11332, ansible-galaxy only) |

## v1.0.x and earlier

Environment: Ubuntu 22.04.5 (kernel 6.8.0-149), Python 3.10.12, 2026-12-04.
Only `lac-test-*` objects were created; all were removed afterwards (crontab restored to "no crontab").

## Automated
| What | Command | Result |
|---|---|---|
| Unit/integration tests | `.venv/bin/python -m pytest -q tests` | 50 passed |
| i18n completeness | `python3 scripts/check_i18n.py` | 558 keys, 0 missing |
| All pages render, no JS errors | `NARROW=1 scripts/screenshots.py` (20 pages × ko/light, en/dark; 390 px) — re-run after the design-system change | 0 errors |
| Navigation | Playwright: 390 px menu opens the drawer with backdrop, Esc closes it; 1440 px menu collapses to the 64 px rail and persists (`localStorage lac.nav = rail`) | pass |
| Browser e2e: chmod via explorer | `scripts/e2e_ui.py` (now creates and removes its own `/tmp/lac-test-ui` fixture) | success, `stat` shows 0640; repeat run → `no_change` |
| Browser e2e: ZIP-AES via compression page | `scripts/e2e_ui.py` | success; `compress_type == 99` (WinZip AES) for every member |
| Real unprivileged actions | `scripts/verify_unprivileged.py` | 22/22 success + verified (files, archives, gpg, backup, integrity, cron) |
| TUI | Textual pilot (headless) | preview shows `# useradd …`; run → `permission_required`, audit #1 |

## Security checks
- Secrets: `assert_no_secret_in_argv` blocks any step whose argv contains a secret (test); passwords go to `chpasswd`/gpg/cryptsetup via stdin; py7zr/pyzipper in-process. Audit rows contain no secret (web test).
- gpg: `--no-symkey-cache`; verification decrypts with a *wrong* passphrase and requires failure (passes).
- Web: 401 without session; 403 without CSRF; Host allow-list → 421 for foreign Host; CSP/X-Frame-Options; login throttling → 429; terminal ticket requires password (403 on wrong).
- Helper protocol (unprivileged dev mode): unknown action rejected, non-helper action (`archive.create`) rejected, invalid args rejected, `user.delete root` denied even with confirm.
- Bind: 127.0.0.1:8000 only.

## Privileged verification (root helper installed, 2026-12-04)
`sudo bash scripts/setup-privileged.sh` was run by the user (without `--dev`). Then
`.venv/bin/python scripts/verify_privileged.py`:

| Section | Result | Observed |
|---|---|---|
| users & groups | ✅ | getent/id after each change; password **not** visible in `ps axww`; primary-group removal refused; deleting `root` / the app user denied; chown/chmod of a file owned by `lac-test-u1` via helper |
| services | ✅ | `lac-test-sleep.service` start/restart/enable/disable/stop, `systemctl is-active` = inactive at the end |
| network | ✅ | dummy profile `lac-test-dummy0` add/up/down/delete; `ip route show default` unchanged |
| auto-rollback | ✅ | `network.up` with a 6 s rollback, not confirmed → reverted (device inactive again) |
| storage | ✅ | 64 MB loop image: attach, mkfs.ext4, mount, umount, detach |
| LUKS | ✅ | luksFormat on the loop device; wrong passphrase fails; open → `/dev/mapper/lac-test-crypt` exists; close |
| firewall | 🟡 | `firewall.read` via helper ✅. `firewall.rule_delete_spec` crashed with `KeyError: 'comment'` → fixed in `lac/core/actions/firewall.py` + regression test. The fix changes `core_version`, so the helper must be re-installed before the firewall section can be re-run |

Totals: 28/28 (users, services, network, auto-rollback) and 9/9 (storage, LUKS) after fixing script bugs.

Issues the first real run exposed (all fixed):
- `verify_privileged.py` called `network.up/down` and `storage.umount` without the confirmation their guards
  require (→ `confirmation_required`, nothing executed); `rb.history` is a list, not a method.
- The cleanup loop stopped at the first exception, leaving test objects behind; each cleanup now runs in its own
  `try`. The user-private group `lac-test-u1` is orphaned after `user.set_primary_group` and is now deleted too.
- Leftovers from the interrupted run (user, groups, dummy profile, mount, loop device) were removed through the
  helper with the original core restored (so the installed helper still matched); `getent`, `nmcli`, `findmnt`
  and `losetup` show no `lac-test` objects. Possibly remaining: the UFW rule `allow in 9999/tcp` in
  `/etc/ufw/user.rules` (unreadable without root; UFW inactive). Removed by re-running
  `scripts/verify_privileged.py --only firewall` after re-installing the helper.

## Temporary dev sudo rule
`/etc/sudoers.d/90-claude-dev` exists only if the setup script was run with `--dev`. Status at this time:
not present (setup was run without `--dev`; `/etc/sudoers.d` contains only `README` and `lac-helper`). The app itself only needs `/etc/sudoers.d/lac-helper`.
Removal command (if it was created): `sudo rm -f /etc/sudoers.d/90-claude-dev /usr/local/sbin/lac-dev-reinstall-helper`

## 공개 후보 재검수 (2026-12-07)

Ubuntu 22.04.5, Python 3.10에서 운영 DB와 분리한 데이터 디렉터리로 확인했다. GitHub의 대상 저장소를 실제 clone했을 때 브랜치와 파일이 없었다. 아래 설치 검증에는 공개용 파일만 담은 **별도 로컬 Git 저장소에서 clone한 사본**을 사용했다.

| 검수 항목 | 이번에 관찰한 결과 |
|---|---|
| 설치와 기동 | 빈 가상환경에 일반 설치 스크립트로 의존성 설치. pip check 통과. 기본 127.0.0.1:8000에서 최초 설정 화면을 열고 브라우저로 관리자 생성 |
| 충돌과 재시작 | 실행 중 같은 포트로 두 번째 기동 시 오류와 대체 포트 지정법 출력. Ctrl+C 종료 후 설치 스크립트 재실행. config.json에 지정한 별도 포트로 재기동. 계정으로 다시 로그인하고 기존 감사 기록 4건 확인 |
| 인증·터미널 | 브라우저에서 비밀번호를 다시 입력해 PTY 시작 배너 수신. 로그아웃 후 사용자 조회 API의 HTTP 401 확인 |
| 실제 변경 | 브라우저에서 chmod 후 실제 파일 모드 0640 확인. ZIP AES 생성 후 모든 항목에서 압축 방식 필드 99 확인. 임시 원본의 tar 백업·체크섬 검증·복원 후 원본과 바이트 일치. 원본을 바꾸자 기준선 검사 실패 |
| 화면 | 20개 페이지를 한국어 라이트 1440px, 영어 다크 1440px, 한국어 라이트 390px에서 촬영. JS 및 콘솔 오류 0건. README에는 호스트 정보가 보이지 않는 대시보드와 가이드 일부를 수록 |
| 권한 헬퍼 | 기존 설치의 ping 성공, 코어 버전 불일치 확인. 운영 헬퍼 설치와 시스템 계정·방화벽·패키지 변경은 이번 실행에서 제외. 상단의 특권 작업 결과는 이전 개발 VM 기록 |
| 회귀 검사 | pytest 51개 통과. i18n 593개 사용 키 중 누락 0개. 기존 개발 이력의 내부 주소를 확인하고 공개용 트리에서 제거. 테스트용 암호 문자열은 운영 인증 정보와 독립적 |

새 clone 검증은 같은 Ubuntu 호스트에서 진행했다. OS 기본 패키지가 빠진 VM에서의 apt 설치, 공개 원격 커밋에서 시작하는 설치, 다른 Ubuntu 버전은 별도 검증 대상이다.

## Phase 4 P1 — remote servers (2026-12-09)

Environment: dev-linux-01, Ubuntu 22.04.5, kernel 6.8.0-149, Python 3.10.12, OpenSSH client/server 8.9 (Ubuntu),
ansible-core 2.17.14 in `.venv-ansible`. The running LAC on 127.0.0.1:8000, its data dir, the system sshd, `~/.ssh`,
network and the root helper were not changed.

**Target used:** a throwaway, non-root `sshd` on 127.0.0.1 (random port in pytest; 2222 for the browser run) with its
own host key and authorized_keys under a temp/scratch directory. It is real OpenSSH + real Ansible + the real Ubuntu
userland, but **the same machine** — it is not a second server. No real remote node has been registered yet.
That target has no passwordless sudo for `guru`, so privileged remote success paths are not verified.

| What | How | Result |
|---|---|---|
| Regression | `pytest -q tests` | 54 passed (51 existing + 3 new) |
| Validation | `test_validate_server_rejects_injection_and_reserved` | `-oProxyCommand=…` host, `-l` user, reserved name, bad port rejected |
| Fingerprint | `test_fingerprint_matches_ssh_keygen` | equals `ssh-keygen -lf` |
| End-to-end over real SSH | `test_remote_flow_over_real_ssh` | register → status `new`; key created; test before trust → `host_key_unknown` (refused); wrong fingerprint → 409; trust → test `ok`, facts hostname = real hostname, Ansible ping ok |
| Target routing | same test | `/api/users` with remote target → 409; unknown id → 404; `/api/dashboard`, `/api/services` data sources are `ssh -p … user@127.0.0.1 '…'` |
| Remote change + verification | same test | `file.mkdir` via `ansible.builtin.file` → success, verified by `stat` over SSH, directory exists; `file.chmod 0750` → success, mode really 0750; `chmod u+x` again → `no_change` (Ansible changed=false), verified |
| Remote privilege missing | same test | `service.restart cron.service` → `permission_required`, step shows `--become`, message: no passwordless sudo, nothing changed |
| Not remote-capable action | same test | `user.create` preview on remote → refused (never runs locally) |
| Audit | same test | latest row `target = lac-test-loop`, action `file.chmod` |
| Browser e2e (Playwright, dev instance :8010, scratch data dir) | key → add server → host key modal (checkbox required) → trust → test (banner "성공", sudo not available) → select target → remote dashboard (hostname, SSH data sources) → services preview shows `ansible … ansible.builtin.systemd_service … --become` + educational `sudo systemctl restart …` → Users page shows "not available for remote servers" → remote terminal: `echo $SSH_CONNECTION` shows `127.0.0.1 … 2222`, `vi` opened (34 `~` lines) and quit | all steps pass, 0 JS errors |
| Screens | `NARROW=1 scripts/screenshots.py` on the dev instance (now 21 pages incl. Servers) | 63 screenshots, 0 JS errors; servers page checked in ko/light, en/dark, 390 px |
| Local regression | `scripts/verify_unprivileged.py` | 22/22 success + verified |

Not verified (and why): a second physical/virtual machine (no address/account provided); `auth_failed` and
`unreachable` classification on a real network (covered by code paths, not observed); privileged Ansible success paths
(service/package changes) — need a node whose account has passwordless sudo; multi-server bulk run with >1 server;
Tailscale/Docker (not in this phase). The installed root helper is now outdated (core changed) until the user re-runs
`sudo bash scripts/setup-privileged.sh`; `verify_privileged.py` was not re-run.

## Phase 4 P2-1 — remote users/groups/files/processes (2026-12-09)

Two different targets, kept apart:

**1. Real remote node DB-01 (<DB-01>, Ubuntu, the SSH account, passwordless sudo) — read-only.**
Only queries and action *previews* (validation + guards + plan, nothing executed). No MariaDB/Galera, package, user,
network, firewall or disk change was made on DB-01. Run with the core directly (same code as the API routes):

| Check | Command shown (data source) | Result |
|---|---|---|
| hostname | `ssh -p 22 <계정>@<DB-01> hostname` | `db-01` (not the manager) |
| users | `… 'getent passwd'`, `'head -c … /etc/login.defs'` | 51 accounts |
| lock status (root read) | `ssh -p 22 <계정>@<DB-01> 'sudo -n -- passwd -S -a'` | success (`root locked`, …) |
| groups | `… 'getent group'` | 78 groups |
| file listing / detail | `… 'stat -L -c … -- /etc'`, `find … -printf`, `stat`/`ls -ld`/`getfacl` | 230 entries in /etc; `/lib → usr/lib` shown as link-to-dir. **First run failed** (Korean locale: `stat %F` = "디렉터리") → fixed with `LC_ALL=C.UTF-8`, re-run OK |
| processes | `… 'ps -eo … --sort=-pcpu'` | 299 processes, `mariadbd` present |
| ports (root read) | `… 'sudo -n -- ss -H -tulpn'` | 11 listening sockets incl. 3306, with process names |
| preview `group.create lac-test-preview` | `ansible DB-01 … -m ansible.builtin.group … --become` | ok; CLI equivalent `sudo groupadd -- lac-test-preview`; **not run** |
| preview `file.chown /tmp root` | `ansible DB-01 … -m ansible.builtin.file … --become` | ok; **not run** |
| preview `user.create` | — | refused: not available for remote servers (never runs locally) |

**2. Isolated test target — loopback sshd on dev-linux-01 (same machine, non-root sshd, account without NOPASSWD sudo).**
Success paths of *changes* are verified only here, not on DB-01.

| What | Result |
|---|---|
| `pytest -q tests` | 55 passed (adds `test_ansible_outcome_command_form`; `test_remote_flow_over_real_ssh` extended) |
| Remote reads over SSH | `/api/users` (`passwd -S` via `sudo -n` → not permitted here, list still shown), `/api/groups`, `/api/files`, `/api/files/detail`, `/api/processes`, `/api/ports`: every data source starts with `ssh ` |
| `storage.read_ports` preview | planned `ssh … 'sudo -n -- ss -H -tulpn'`, privileged=true |
| `group.create` / `group.remove_member` previews | `ansible.builtin.group … --become` / `ansible.builtin.command`; CLI `sudo groupadd -- …` |
| `file.chgrp` to a group the account belongs to | `ansible.builtin.file` without `--become` → success, verified by `stat` over SSH |
| `process.kill` of an orphaned `sleep` owned by the account | `ansible.builtin.command argv=[kill,-s,TERM,PID]` → success, verified (`/proc/PID` gone) |
| Non-remote page | `/api/network` with remote target → 409; browser shows "not available for remote servers" |
| Browser e2e (Playwright, dev :8010) | Users / Groups / Files & Permissions / Processes on the remote target render rows with `ssh …` data sources; Network page shows the unsupported notice; terminal + `vi` still OK; 0 JS errors |

Not verified: privileged change success paths (group create/delete/members, chown, service/package) on any node — the
loopback account has no passwordless sudo and DB-01 is read-only by instruction. After the core change the installed
root helper is outdated again until `sudo bash scripts/setup-privileged.sh` is re-run; local privileged actions are
refused (not silently run) meanwhile.

## Phase 4 P2-2 — real changes on DB-01 (2026-12-09)

Target: **DB-01** (<DB-01>, Ubuntu 22.04.5, ko_KR locale, the SSH account with passwordless sudo) — a reusable LAC
test VM (REQUIREMENTS_PHASE4_6 §12). Manager: dev-linux-01 (not changed). Command:
`.venv/bin/python scripts/verify_remote.py DB-01` — goes through the HTTP API with a scratch data dir (own admin and
audit DB; the LAC key is symlinked, host keys are trusted only if the scan matches the fingerprints the admin already
trusted). Fixture steps without a LAC action (test unit file, no-sudo account's authorized_keys, a sleep process,
final rm of the test dir) run over the same SSH connection and are printed as `FIXTURE`.

Final run, verbatim summary (`OK` = status as expected and, for success/no_change, verification not failed):

```
connection test: ok become=yes ansible=ok
OK   group.create                                    success              verified=True audit=4
OK   group.create           (exists → validation)    invalid              verified=None audit=None
OK   group.modify           gid 45101                success              verified=True audit=5
OK   group.modify           (again)                  no_change            verified=None audit=6
OK   group.create                                    success              verified=True audit=7
OK   user.create                                     success              verified=True audit=8
OK   user.modify            shell+comment            success              verified=True audit=9
OK   user.modify            (again)                  no_change            verified=None audit=10
OK   user.lock              passwd -S via sudo -n    no_change            verified=True audit=11
OK   group.add_member                                success              verified=True audit=12
OK   group.add_member       (again → precheck)       no_change            verified=None audit=13
OK   group.remove_member                             success              verified=True audit=14
OK   group.modify           rename → g3              success              verified=True audit=15
OK   file.mkdir                                      success              verified=True audit=16
OK   file.chmod                                      success              verified=True audit=17
OK   file.chmod             (again → Ansible changed=false) no_change            verified=None audit=18
OK   file.chgrp             (not a member → --become) success              verified=True audit=19
OK   file.chown                                      success              verified=True audit=20
OK   file.chown             (recursive → refused)    invalid              verified=None audit=None
OK   service.start                                   success              verified=True audit=21
OK   service.start          (again)                  no_change            verified=None audit=22
OK   service.restart                                 success              verified=True audit=23
OK   service.enable                                  success              verified=True audit=24
OK   service.disable                                 success              verified=True audit=25
OK   service.stop                                    success              verified=True audit=26
OK   package.install        hello                    success              verified=True audit=27
OK   package.install        (again)                  no_change            verified=True audit=28
OK   package.remove         hello                    success              verified=True audit=29
OK   package.install        (Ansible FAILED)         failed               verified=None audit=30
OK   process.kill                                    success              verified=True audit=31
connection test (no key yet): auth_failed
connection test (key added): ok become=no
OK   service.restart        (no sudo)                permission_required  verified=None audit=36
OK   group.create           (no sudo)                permission_required  verified=None audit=37
connection test on closed port: unreachable
OK   user.delete                                     success              verified=True audit=40
OK   user.delete                                     success              verified=True audit=41
OK   group.delete                                    success              verified=True audit=42
OK   group.delete                                    success              verified=True audit=43
   leftovers (users, groups, units, dir): ['0', '0', '0', 'nodir']
audit: 34 audited runs, rows match action/status/target: True; targets ['DB-01', 'DB-01-lac-test-ns']
41/41 checks OK  (scratch data dir /tmp/lac-test-remote-ozw4fp6j)
```

History of this run (not hidden): first run 34/41 — script expectations (`user.lock` on a password-less account is
already `L` → `no_change`; missing `confirm` for guarded calls), cleanup blocked by the no-sudo account's SSH
ControlMaster session (`userdel: … currently used by process`), and a **real bug**: the target's sudo error is localized
(`sudo: 암호가 필요합니다`), so missing privilege showed as `failed` instead of `permission_required`. Fixed in the runner
(locale-independent `sudo:` on a `--become` step) and `ansible_outcome` (includes module_stdout/stderr); re-run 41/41.

Browser (Playwright, dev instance :8010 on the scratch data dir, target DB-01): Groups → Create group `lac-test-gui` →
preview → run → result shows the real `ansible DB-01 … -m ansible.builtin.group … --become`, Ansible `CHANGED` output,
check `getent group lac-test-gui` passed, educational `sudo groupadd -- lac-test-gui` marked not executed, audit #44;
Audit page row shows target DB-01 (privilege label fixed from "helper" to `sudo (--become)` for remote rows). The group
was deleted afterwards (`group.delete` → success, verified). 0 JS errors.

After the run: `getent passwd|group` has no `lac-test-*` on DB-01, no lac-test unit, no `/tmp/lac-test-remote`, `hello`
not installed, `mariadb` still active with 3306 listening.

Regression on the manager: `pytest -q tests` 55 passed · i18n 0 missing · `verify_unprivileged.py` 22/22 · TUI import OK.
Local privileged regression after the user re-ran `sudo bash scripts/setup-privileged.sh` (helper `f4229632…`, current):
`verify_privileged.py --only users,services,firewall,storage,luks` → **37/37 OK** (the `failed` lines are the intended
negative cases: deny guards, primary-group removal, wrong LUKS passphrase); no lac-test leftovers, default route on ens32
unchanged. `network` and `auto-rollback` sections were not run (they create dummy NM profiles on the manager).

## Phase 4 P2-3 — remote scheduler, storage, firewall, network with on-target rollback; topology (2026-12-09)

Target: **DB-01** (reusable LAC test VM). Manager dev-linux-01 not changed. Same command as P2-2:
`.venv/bin/python scripts/verify_remote.py DB-01` (scratch data dir, `rollback_seconds = 60`). Result:
**82/82 checks OK**, audit 59 rows match action/status/target, leftovers (users, groups, units, dir, loops, cron lines) all 0.

What the new sections did on DB-01 (excerpt of the run log):
```
== scheduler      cron.add / add (other user → --become) / toggle / update / delete / delete (other user)  success, verified
                  crontab of guru restored exactly: True · cron.add (no such user) → invalid
== storage        image_create, loop_attach, format ext4, mount, umount, loop_detach  success, verified
                  format while mounted → failed (deny) · format /dev/sda (OS disk) → failed (deny)
== firewall       rule_add 9999 → keep: armed on target (unit lac-rollback-…, 60s, timer listed), keep = systemctl stop …timer,
                     after the deadline the rule is still there and the timer is gone
                  rule_add 9998 → revert now (systemctl start …service): rule removed on target
                  rule_add 9997 → no answer: the node's own timer removed the rule
                  nft_rule_add → keep; nft_table_delete
== management cut firewall.enable (default deny, no SSH rule) → failed / verified=False, rollback still armed;
                  verification over SSH right after the change: 'mux_client_request_session: read from master failed:
                  Broken pipe' (the manager's SSH was cut) and it only got an answer after the node's timer ran:
                  'Status: inactive'; after the deadline a new SSH connection works (rc=0), UFW inactive
== network        (dummy profile lac-test-dummy0 only) add, up → keep, modify 10.255.99.1→.2/24 → no answer:
                  the node restored 10.255.99.1/24 by itself; delete; down of the deleted profile → invalid;
                  default route on the node unchanged (via 192.168.111.2 dev ens32)
```
A separate manual probe (Ansible ad-hoc, same arm-then-change order, 40 s timer) showed the cut directly: after
`ufw --force enable` a new SSH connection to DB-01 timed out (exit 124); after 40 s the node's timer had run
`ufw disable` and SSH worked again ("상태: 비활성").

Not verified: rollback on a *real* interface (ens32) — deliberately not attempted, only the dummy profile; remote LUKS
open/format (no remote plan); multi-server runs (DB-02/DB-03 not registered).

Topology (browser, Playwright on a scratch instance :8010 with DB-01 registered twice, as DB and as WEB):
Client→DB-01:80 `Connection refused` (no web server on DB-01) shown red; DB-01→DB-01:3306 reachable, shown green;
untested links dashed. ko/light, en/dark, 390 px; DB-01-targeted firewall/network/scheduler/storage pages show
`ssh -p 22 <계정>@<DB-01> …` data sources; 0 JS errors.

Regression on the manager: pytest 59 passed · i18n 0 missing · `verify_unprivileged.py` 22/22 · TUI import OK.
`lac/core` changed → the root helper is outdated again; `verify_privileged.py` must be re-run after
`sudo bash scripts/setup-privileged.sh`.

## Phase 5 — Tailscale Serve (2026-12-09)

Setup and design: `docs/PHASE5_TAILSCALE.md`. State on dev-linux-01: `tailscale serve status` →
`https://dev-linux-01.TAILNET.ts.net (tailnet only) |-- / proxy http://127.0.0.1:8000`; Funnel not enabled; LAC still
bound to `127.0.0.1:8000`.

Reported error: `{"detail":"host not allowed"}` at the Tailscale URL. Cause: `~/.config/lac/config.json` did not exist,
so only 127.0.0.1/localhost were allowed. Fix: that file with `allowed_hosts: ["dev-linux-01.TAILNET.ts.net"]` (0600).

Real LAC on :8000 after restart (admin, lac.db, SSH key, Ansible inventory, server DB-01 kept; DB backed up first to
`lac.db.bak-20261209-155747`):
```
http://127.0.0.1:8000/api/session                   → 200 {"authenticated":false,"setup_required":false,…}
http://localhost:8000/api/session                   → 200
https://dev-linux-01.TAILNET.ts.net/api/session  → 200
Host: evil.example                                  → 421 host not allowed
Host: x.TAILNET.ts.net (same tailnet, not listed)→ 421 host not allowed
```
Full flow over the real Tailscale HTTPS path (Playwright on the manager, which is in the tailnet). The admin password
of the real LAC is not known to the agent, so for ~2 minutes a scratch LAC (own data dir, own admin) was served on
:8000 behind the same Serve, then the real LAC was started again:
```
                          desktop 1440×900        Galaxy S24 viewport 384×832 (mobile, touch)
login (HTTPS)             ok                      ok
session cookie            HttpOnly, Strict, Secure HttpOnly, Strict, Secure
GET /api/dashboard        200                     200
POST without CSRF header  403                     403
POST with a wrong CSRF    403                     403
web terminal (wss://…)    `echo lac-ts-$((6*7))` → lac-ts-42 (both)
JS errors                 0 (the 4 console lines are the deliberate 403 requests)
```
Before the Secure-cookie change the same run showed `secure=False`. A WebSocket upgrade without a session is refused
(403) for both the allowed and a foreign Origin; the authenticated foreign-Origin case is covered by the code path
(`origin not in (http://host, https://host)`), not by a separate live test.
Automated: pytest 61 passed (new `test_tailscale_host_allowed_only_when_configured_and_secure_cookie`; tests now set
`LAC_CONFIG` to a temp file so the user's real config is never read).

**Physical Galaxy S24 — verified by the user (reported 2026-12-09, not observed by the agent):** HTTPS login at
`https://dev-linux-01.TAILNET.ts.net` with the real admin account, then the Dashboard, Processes and Audit pages
loaded on the phone. Not reported (so not claimed): web terminal and change actions on the physical device.

## Storage: RAID (mdadm) + LVM on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_volumes.py DB-01` — **49/49 checks OK** (re-run after the mdadm fix below; first run 40/40), audit rows match action/status/target (DB-01).
Only `/tmp/lac-test-vol-*.img` loop devices; everything removed afterwards (md90 0, loops 0, mount point gone).

| Criterion | What ran on DB-01 | Result |
|---|---|---|
| 1. CLI → GUI | `mdadm --create /dev/md90 … --run loopA loopB` over plain SSH (FIXTURE) | md90 raid1 `[2/2] [UU]` with both members in `/api/storage/volumes` |
| | `lvcreate -n lac-test-cli -L 12M lac-test-vg` over SSH | listed next to the GUI-made LV |
| 2. GUI changes | `package.install mdadm lvm2`, `raid.fail/remove/add`, `lvm.pv_create` on md90, `vg_create`, `lv_create`, `storage.format`, `storage.mount`, `lvm.lv_extend +24M --resizefs`, all removals | success + verified (`/proc/mdstat`, `sudo -n pvs/vgs/lvs`, `findmnt`, `mdadm --examine`) |
| 3. Relations | API returns md90 members → PV md90 → VG → LV → ext4 at `/mnt/lac-test-vol` | chain present; browser check below |
| 4. Failure / recovery | `raid.fail` | degraded `[2/1] [U_]`, member flagged faulty |
| | `raid.remove` + `raid.add` | `recovery = 43.9%` seen, then `[2/2] [UU]` with the new member |
| | online grow | df 35 094 528 → 60 260 352 bytes, test file intact |
| Guards | `raid.create` with `/dev/sda` | invalid: on the system disk |
| | `raid.add` of an existing member | invalid: in use (/dev/md90) |
| | `lvm.lv_remove` of a mounted LV | refused by the LAC guard before `lvremove` ran (fixed: the guard looked up `/dev/VG/LV`) |

Browser (scratch LAC :8010, Playwright, DB-01 target, CLI-built md91 → VG → LV mounted): RAID · LVM tab shows md91, the
VG, the LV with ext4 → `/mnt/lac-test-ui`, data source `ssh -p 22 …`; after `mdadm --fail` on the CLI it shows
"Degraded" and the faulty member (ko light 1440, en dark 1440, ko 390 px); 0 JS errors. Local view: mdadm/lvm2 not
installed → install buttons; no OS-disk partition offered as a candidate.

| 2b. GUI create | `raid.create /dev/md92` (two loops) through LAC | `[2/2] [UU]`, then `raid.stop` + `zero_superblock` |

**Bug found by the first local run** (`verify_privileged.py --only …,raid-lvm`, helper 3fc9739f): `raid.create` failed with
"mdadm: You haven't given enough devices" — the plan put `--` before the device list and mdadm then ignores the devices. On
DB-01 the array had only been created on the CLI, so this path had not been exercised. Fixed (no `--`; device paths are
already `/dev/`-validated), unit test added, DB-01 re-run 49/49 incl. `raid.create` through LAC.
The rest of that local run: package.install mdadm+lvm2, images, loop attach, OS-disk refusal OK; everything cleaned up
(no md90, no lac-test loops, no lac-test accounts). Local RAID/LVM success path: **pending** — the fix changed
`lac/core`, so the helper must be reinstalled once more.

### Local RAID/LVM through the root helper (2026-12-09, helper 1cff8503)
`verify_privileged.py --only users,services,firewall,storage,luks,raid-lvm` — **70/71**. RAID1 create (fix confirmed),
fail → `[2/1] [U_]` → remove → add → `recovery = 4.3%` → `[2/2] [UU]`, PV/VG/LV on md90, ext4 mount, online grow
(df 35 094 528 → 60 260 352), mounted-LV guard, `lvm.read` via helper, full cleanup (no md90, no loops, no accounts).
The one FAIL: `lvm.lv_extend` reported "verification failed" although the LV grew (lvs 67 108 864). Cause: the helper
built the verify checks *after* running the steps, so the "size before" it compares with was already the new size (the
runner and the remote path build them before). Fixed in `lac_helper.py` (checks built before the change). Also fixed:
the helper version hash did not include the helper file itself, so this kind of change still showed "current"; it now
does.

**Re-run after the reinstall (helper 009ca604, current): 71/71 checks OK** — `lvm.lv_extend` success, verified=True;
rebuild seen at 4.7 %; no leftovers.

## Storage: disk quota on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_quota.py DB-01` — **22/22 checks OK** (64 MiB loop ext4 at /mnt/lac-test-quota, user
lac-test-qu; all removed afterwards).

| Criterion | What ran | Result |
|---|---|---|
| 1. CLI → GUI | `setquota -g lac-test-qu 0 20480 0 0 MNT` over SSH | group hard 20480 KiB shown by `/api/storage/quota` |
| 2. GUI | `quota.enable` (remount usrquota,grpquota + quotacheck -cugm + quotaon -ug), `quota.set` user 2M/4M, 10/20 files, `quota.disable` | success + verified (`findmnt` options, `sudo -n quotaon -p`, `sudo -n repquota -O csv`) |
| 4. Failure | user writes 3 MiB | status "soft", grace end time shown |
| | user writes 3 MiB more | dd: "Disk quota exceeded", usage stops at 4096 KiB (hard) |
| | raise to 20M/30M through LAC | write succeeds, status back to ok |
| Guards | `quota.enable /` | denied (system mount) |
| | `quota.set` on a mount without quota options | invalid |
| | soft 5M > hard 4M | denied |

Bugs found in the first two runs and fixed: `quotaon -p` exits with the number of quota types that are on, so the read
was treated as failed while quota was on (now `ok_codes=(0,1,2,3)`); remote step argv is the ssh command line, so the
report is matched to mounts by plan order; file-count limits had the wrong parameter type.
Not verified yet: local quota (needs the helper reinstall); xfs quota (remount is not supported by xfs — refused).

## Permissions: POSIX ACL on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_acl.py DB-01` — **23/23 checks OK** (root-owned /tmp/lac-test-acl, accounts lac-test-a1/a2;
removed afterwards). Real access is checked by running `cat`/`echo >>` as the test user (`sudo -u`).

| Criterion | What ran | Result |
|---|---|---|
| 1. CLI → GUI | `setfacl -m u:lac-test-a2:r-- FILE` over SSH | entry in `/api/files/detail` → `acl_entries` |
| 2. GUI | `acl.set` user/group/mask/default, `acl.remove`, `acl.clear` (via `--become`, root-owned paths) | success + verified with `getfacl -p -c` |
| 3./4. Real effect | before: a1 cannot read; after `acl.set u:a1:rw`: can read | ✅ |
| | `acl.set m::r` | a1's entry shows `rw-` with effective `r--`; append as a1 really fails |
| | default `g:a2:r-x` on the dir, file created afterwards | new file has `group:lac-test-a2` (effective limited by its mask) |
| | `acl.remove u:a1` | a1 cannot read again |
| | same entry again | `no_change` (precheck reads getfacl) |
| Guards | default ACL on a file / unknown user / perms `rwz` | denied / invalid / invalid |

Fixed while testing: `/api/files/detail` answered 500 for a path the SSH account cannot stat; now 403 `permission_denied`.

## Infrastructure services + SSH/SFTP on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_infra.py DB-01` — **24/24 checks OK**.

| Part | What ran | Result |
|---|---|---|
| A. Status | `GET /api/infra` (dpkg-query, systemctl show, `sudo -n ss -ltnupH`, cgroup.procs) | MariaDB active, 3306 owned by its process; sshd owns 22; BIND not installed and 53/udp shown as **systemd-resolve's** (no false "DNS running") |
| | `infra.check` mariadb (`mariadb-admin ping`), ssh (`sshd -t`) | success |
| B. Nginx | `package.install nginx` | active, 80 owned by nginx, `nginx -t` OK |
| | broken drop-in (FIXTURE) → `infra.check` | failed: `unknown directive … lac-test-broken.conf:1` |
| | `service.restart` | failed; unit shown `failed`, port 80 no longer nginx's |
| | remove the file → check → restart | recovered (active, 80 owned by nginx); nginx removed again |
| C. SFTP (CLI-configured) | group/user/chroot + `sshd_config.d` drop-in (`sshd -t` before reload) | `/api/infra/ssh`: Match block listed; `sshd -T -C user=…`: ChrootDirectory + ForceCommand internal-sftp; chroot OK |
| | real `sftp` upload with a throwaway key | file lands in /srv/lac-test-sftp/upload |
| | chroot made 0775 | reported (group/other-writable) **and** the login really fails |
| | back to 0755 | sftp works again |

Not yet: managing sshd/SFTP settings from the GUI (only read/check/restart today), local run (helper reinstall).

## NFS server + client on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_nfs.py DB-01` — **22/22 checks OK**.

| Part | What ran | Result |
|---|---|---|
| Install | `package.install nfs-kernel-server` | exportfs present (package removed again at cleanup) |
| CLI export discovered | FIXTURE `/etc/exports.d/lac-test-cli.exports` + `exportfs -ra` | `/api/infra/nfs` lists it from its file, not marked LAC, and exported per `exportfs -v` |
| LAC export | `nfs.export_add` (ansible.builtin.blockinfile → `/etc/exports.d/lac.exports`, then `exportfs -ra`) | exported rw; same request again leaves exactly one LAC block; `/etc` denied |
| Client mount | `nfs.mount 127.0.0.1:/srv/lac-test-nfs /mnt/lac-test-nfs` (the node mounts its own export) | findmnt nfs4; root's file lands owned by **nobody** (root_squash really applied); client shown on 2049 |
| Change to ro | `nfs.export_add access=ro` | `exportfs -v` shows ro; a write through the client fails "Read-only file system" |
| Remove | `storage.umount`, `nfs.export_remove` | gone from exportfs -v and the file; the CLI export untouched |

Browser (scratch :8010, DB-01, ko/en, light/dark): NFS panel shows the export → allowed clients (options) → connected client chain and the
client mount with umount. 0 JS errors. Not yet: local run of the managed-file step (internal API inside the root helper) — needs a helper reinstall;
a second machine as NFS client (only DB-01 is connected; the node is its own client).

## Samba shares and users on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_samba.py DB-01` — **18/18 checks OK** (third run; the first two exposed two bugs in the
test script's own cleanup/background session, not in LAC — DB-01 was cleaned by hand and re-checked).

| Part | What ran | Result |
|---|---|---|
| Install | `package.install samba smbclient` | removed again at cleanup, smb.conf restored |
| Hand-written share | FIXTURE appends `[lac-test-cli]` to smb.conf | `/api/infra/samba` (testparm -s) lists it, not marked LAC |
| LAC share | `samba.share_add` (blockinfile, `validate: testparm -s --suppress-prompt %s`, `smbcontrol smbd reload-config`) | shown with valid users; `/etc` denied |
| Remote Samba password | `samba.user_add` | **unsupported** (password would travel in Ansible arguments); set by FIXTURE |
| Real SMB access | `smbclient //127.0.0.1/lac-test-share -A authfile` | allowed user uploads, file owned by that user on disk; open session shown via smbstatus -S; user not in valid users → `NT_STATUS_ACCESS_DENIED` |
| Read-only / user removal | `samba.share_add writable=false`, `samba.user_remove` | upload denied; removed user's login denied |
| Remove share | `samba.share_remove` | gone from testparm; hand-written share untouched |

Not yet: Windows client, local run (helper reinstall), Samba password from the GUI on remote servers.

## DNS (BIND9) zones and records on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_dns.py DB-01` — **28/28 checks OK** (second run; the first found a real bug, below).

| Part | What ran | Result |
|---|---|---|
| Hand-written zone | FIXTURE zone file + declaration + `rndc reconfig` | discovered via `named-checkconf -p` / `named-checkzone -D` with its records; `dig @127.0.0.1` on the node answers |
| LAC zone | `dns.zone_add lac-test.lan` (zone file header block validated by named-checkzone, named.conf.local block validated by named-checkconf, `rndc reconfig`) | authoritative answer (aa); adding again → invalid |
| Records | A, CNAME (resolves through to the A), MX, TXT; bad A value → invalid | each verified with dig; SOA serial +1 per change (1 → 5) |
| Hand zone record | `dns.record_add` into the hand-written zone | serial 7 → 8, answered |
| Broken hand edit | FIXTURE appends `broken IN A 999.1.1.1` | page shows named-checkzone failure; next record_add **failed and the file is unchanged**; server keeps answering; fixing the line → record_add succeeds |
| Remove | `dns.record_remove`, `dns.zone_remove` (retype) | NXDOMAIN; zone file deleted; hand zone still served |

**Bug found and fixed:** the SOA-serial bump ran before the validated record block and had no validation itself, so a refused
record still bumped the serial in a broken file. The bump is now validated with named-checkzone too (Ansible `replace`
`validate`, and locally a checked candidate file), so nothing is written when the zone file is broken.

Browser (scratch :8010, DB-01, ko/en, light/dark, 390px): DNS panel (zone → records table, dig box with NOERROR + answers) and
Samba panel. 0 JS errors. Not yet: secondary zones / zone transfers, DNSSEC, local run (helper reinstall).

## Time synchronisation (timesyncd ↔ chrony) on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_time.py DB-01` — **23/23 checks OK** (second run; the first found a real platform limit, below).

| Part | What ran | Result |
|---|---|---|
| Initial | `/api/infra/time` (timedatectl show, timesync-status) | systemd-timesyncd, synced to ntp.ubuntu.com |
| chrony | `package.install chrony` | apt replaces timesyncd; chrony shown with sources (`chronyc -N -c sources`) and tracking |
| Sources | hand-written sources.d file; `time.source_add` / `time.source_remove` (`chronyc reload sources`) | hand source listed (not LAC's); LAC source added/removed; bad host → invalid |
| Serving time | python3 NTP client (mode 3 packet) on the node → 127.0.0.1:123 | before allow: timeout; after `time.allow_add 127.0.0.1/32`: chronyd answers; after removal: timeout again |
| set-ntp | `time.set_ntp` under chrony → **invalid** (CanNTP=no); under timesyncd off/on | timesyncd stopped/started, verified with timedatectl show |
| Restore | `package.install systemd-timesyncd`, purge chrony | timesyncd active, NTP=yes, chrony gone |

**Finding:** on Ubuntu 22.04 `timedatectl set-ntp` fails with chrony ("NTP not supported", CanNTP=no) — LAC now checks CanNTP and
points to the chrony service instead of failing at run time. Note: right after a restart chronyd answered with stratum 0
(not yet synchronised) — the answer is real, the stratum shows the server's own state.

## DHCP (isc-dhcp-server) with a real client on DB-01 (2026-12-09)
`.venv/bin/python scripts/verify_dhcp.py DB-01` — **18/18 checks OK**. Isolation: server side `lac-test-dh0` (10.199.0.1/24) is one
end of a veth pair; the other end lives in network namespace `lac-test-dhcl`, where `dhclient -sf /bin/true` (lease only, no
address/DNS changes) runs — nothing reaches the VMware LAN or its DHCP server, the node's own network is untouched.

| Part | What ran | Result |
|---|---|---|
| Guards | `dhcp.subnet_set` on the default-route interface (ens32) | **confirmation_required** (retype; not confirmed); range outside the interface network → invalid |
| Serve | `dhcp.subnet_set lac-test-dh0 10.199.0.100-150` | dhcpd.conf block + INTERFACESv4 block, service active |
| Real lease | dhclient in the namespace | got 10.199.0.100; `/api/infra/dhcp` shows the active lease with the client's MAC |
| Reservation | `dhcp.host_set` for that MAC → 10.199.0.50 | next client request gets 10.199.0.50 |
| Broken hand edit | FIXTURE appends a bad line | `dhcpd -t` failure shown; next change refused, dhcpd.conf unchanged; running server still leases |
| Remove | `dhcp.host_remove`, `dhcp.subnet_remove` | service stopped, no LAC blocks / INTERFACESv4 block |

**Bug found and fixed (remote path):** Ubuntu's AppArmor profile lets dhcpd read only `/etc/dhcp/**`, so Ansible blockinfile's
`validate` on its temp file failed even for a valid config. Remote dhcpd.conf changes now use a staged copy
(`managed.remote_staged`: copy → edit `dhcpd.conf.lac-new` → `dhcpd -t` on it → move into place, backup `.lac-bak`), the same
pattern the local path already used. Test-side lessons: dhclient's AppArmor profile only writes `/var/lib/dhcp/dhclient*.leases`;
`pkill -f PATTERN` inside `sh -c` matches the shell itself (use `ip netns pids … | xargs kill`).

## WEB → WAS → DB on DB-01: nginx → Tomcat 9 → MariaDB (2026-12-09)
`.venv/bin/python scripts/verify_web.py DB-01` — **23/23 checks OK** (all three tiers on the one connected node).

| Part | What ran | Result |
|---|---|---|
| DB | `/api/infra/mariadb` (`db.mariadb_read`, root over the unix socket) | MariaDB 11.8.10, 6 databases, accounts, bind <DB-01>:3306, wsrep OFF (Galera not running on DB-01 now) |
| WAS | `package.install nginx tomcat9`; HTTP request made on the node | Tomcat 200 on :8080, ROOT webapp listed |
| Hand site | FIXTURE static site :8082 in sites-available + link | found in `nginx -T` with its root, not LAC's |
| WEB → WAS | `web.site_set lac-test :8081 proxy_pass http://127.0.0.1:8080` | 200 through nginx (Server: nginx) |
| Tier failure | `service.stop tomcat9` / `service.start` | **502** through nginx → 200 again |
| Undo | broken file in sites-enabled, then `web.site_set` | nginx -t fails → 3 `[undo]` steps restore the previous site file (byte-identical) + reload; nginx still serves :8081 |
| Static / remove | static site with its own root; `web.site_remove` ×2 | serves its index; :8081 no longer answers; packages removed again |

New generic mechanism: `Action.undo` (registry) — steps built before the change that put things back when a step fails;
run by the runner (local unprivileged and remote/Ansible) and by the helper (local privileged), labelled `[undo]`.
Not yet: Apache vhost management, Tomcat deployment, MariaDB changes (users/databases), a real second-machine 3-tier.

## Remote data areas on DB-01 (2026-12-09, partly)
`.venv/bin/python scripts/verify_data.py DB-01`
- Sections A–I (backup create/list/verify/corrupt/restore/unsafe member, integrity hash/compare/wrong hash/baseline
  unchanged/modified+new, file touch/rename/delete): **26/26 OK** (full run before section J was added).
- Section J (compression): zip + tar.xz create on the node, listing, extract, zip-slip refused — OK in the last run
  (35/35 up to that point), then the run **aborted** at "encrypted zip" with FileNotFoundError (bug, see
  session notes). "7z: local only" was not reached. **Section J is not passed.**
- 2026-12-10, after the fix (the extract guard no longer reads the archive on the manager for a remote target):
  **37/37 checks OK** for the whole script, incl. "encrypted: no remote password" → invalid and "7z: local only" → invalid.
  Local `verify_unprivileged.py` 22/22, pytest 86.
- Browser (scratch instance, DB-01 selected): Backup (list read from the node's ~/LAC-Backups), Compression (explorer
  on the node, zip listed), Integrity — ko/light, en/dark, 390px, 0 JS errors; data sources are `ssh … <계정>@<DB-01>`.
  The restore form validated the default target on DB-01 ("folder does not exist"); no restore was run from the GUI.
- Local regression after these changes: pytest 85 passed, verify_unprivileged 22/22 (archive/backup/integrity included).

## Browser: topology app checks, time sync, MariaDB, Nginx, DHCP panels on DB-01 (2026-12-10)
Scratch instance, DB-01 selected, nginx + isc-dhcp-server installed temporarily and removed afterwards:
ko/light 1440, en/dark 1440, ko/light 390 — every panel opened with its real data, 0 JS errors.
Topology shows the DB edge amber "port open, application failed" with MariaDB's "Host '<manager>' is not allowed".
DHCP panel shows `isc-dhcp-server failed` + `dhcpd -t OK` + `INTERFACESv4=""` — the real state of a fresh package without
a subnet. Fixed: long data-source chips (MariaDB SQL) overflowed the card → they wrap now.

## Local root-helper regression incl. ACL / quota / infrastructure reads (2026-12-10)
Helper reinstalled (version 4d7ce314…, current). `.venv/bin/python scripts/verify_privileged.py --only
users,services,firewall,storage,luks,raid-lvm,acl,quota,infra` on dev-linux-01 — **103/103 checks OK**.
- New `acl` section: root-owned /srv/lac-test-acl, setfacl user/mask/default entries through the helper, getfacl shown
  by LAC (rw- with effective r-- under the mask), no_change on repeat, default ACL on a file refused, remove, clear.
- New `quota` section: quota tools installed via `package.install` (stays installed; its units are inactive), ext4 on a
  loop image, quota.enable refused on `/`, enabled on the image, limits set, soft > hard refused, repquota through
  the helper shows hard 4096 KiB, disabled.
- New `infra` section: `ss -ltnupH` (root) and `sshd -t` through the helper.
- Cleanup: no lac-test accounts, /srv/lac-test-acl, quota mount, md90, loops or NM profiles left; default route unchanged.

Not run on the manager (deliberately): writes as the test users (ACL access, quota EDQUOT) — they need `sudo -u`,
which the LAC account has no passwordless right to; these were verified on DB-01. NFS, Samba, DNS (BIND), DHCP,
chrony and Nginx local paths — testing them would install and start servers on dev-linux-01 (DHCP could collide with
the VMware network, chrony would replace timesyncd). Their local root path is the same `managed.apply_local` + helper
code; it stays **unverified locally** until a non-manager machine runs LAC itself (e.g. Phase 6 container target).
Network and auto-rollback sections not run (they create test interfaces on the manager).

## SSH/SFTP: SFTP-only chroot for a group on DB-01 (2026-12-10)
`.venv/bin/python scripts/verify_sftp.py DB-01` — **21/21 checks OK**, with real logins from the node to itself:
- before: the test user's key gives a shell (`ssh … id -un` → lac-test-s1).
- guards: admin group `sudo` → deny; `guru` (the group of the account LAC connects with) → deny (ForceCommand would lock
  LAC out); `/srv/../etc` → invalid.
- `ssh.sftp_jail_set` (LAC block at the end of sshd_config, `sshd -t -f` on the candidate, `systemctl reload ssh`) →
  success, verified by `sshd -T -C user=lac-test-s1` (chrootdirectory + forcecommand internal-sftp); repeat → no_change.
- logins: `ssh id` refused with "This service allows sftp connections only."; sftp: `pwd` = `/`, upload into upload/ lands
  in /srv/lac-test-sftp/lac-test-s1/upload on the node; `ls /etc` fails.
- failure: parent made group-writable (chmod 775) → sftp login fails; the panel (user lac-test-s1) names
  "/srv/lac-test-sftp: mode 0775 is group/other-writable" (found+fixed: %u/%h are now expanded for the check); fixed → works.
- `ssh.sftp_jail_remove` → shell login works again; repeat → no_change. Cleanup: no user/group/dir/LAC lines, `sshd -t` OK.
Browser: SSH/SFTP panel with the LAC Match block (badge, remove button, chroot check) ko/en, light/dark, 390px, 0 JS errors
(found+fixed: settings table values were cut off at 390px).
Not verified: local (manager) path — it would change dev-linux-01's sshd_config; the helper path is the same as other managed blocks.

## MariaDB databases / accounts / grants on DB-01 (2026-12-10)
`.venv/bin/python scripts/verify_mariadb.py DB-01` — **29/29 checks OK**, with real logins (`mariadb --defaults-extra-file=/dev/stdin`):
- CLI-made database, account and grant appear in the panel (mysql.db → grants with level read/readwrite/all).
- guards: drop `mysql` → deny, change `root` → deny, bad name → invalid, grant to a missing account → invalid.
- create db (again → failed: ERROR 1007), account 'lac_test_app'@'localhost': login works; without a grant the database is
  denied; grant readwrite → INSERT/SELECT work, DROP refused; password with ' and \ → old refused, new works.
- WAS→DB: account for the manager's IP → the topology DB check from the manager changes from "Host '<manager>' is not
  allowed" to the server greeting; account dropped → "not allowed" again. (Found+fixed: the greeting read used `head -c`,
  which waited for more bytes and lost the greeting when killed by timeout; now `dd bs=512 count=1`.)
- revoke → denied; drop account (again → no_change); drop database (retype).
- secrets: the password is in no step display, result, audit entry; no `lac-secret-*` file left on the node or the manager.
Browser: MariaDB panel with grant rows, remove/revoke buttons and the account form (ko/en, light/dark, 390px), 0 JS errors
(found+fixed: the host help text ran under the preview pane → full-width field).
Remote password channel (`remote.secret_file`): 0600 file on the manager → `ansible.builtin.copy src=` → 0600 root file on the
target → `sh -c 'mariadb < "$0"' FILE` → both removed (plan end + Action.undo). Unit-tested; argv never carries the password.
Not verified: local (manager) path — no MariaDB server on dev-linux-01.
Known cosmetic: MariaDB ≥ 11 prints the failing query between `--------------` lines before `ERROR …`; the option that
suppresses it does not exist in 10.6 clients, so it is kept.

## Remote user passwords on DB-01 (2026-12-10)
`.venv/bin/python scripts/verify_userpw.py DB-01` — **9/9 checks OK**. user.create with a password and user.password now
have remote plans: `chpasswd` on the node reads `user:password` from a 0600 root file sent by `remote.secret_file`
(ansible.builtin.copy src=), removed afterwards (plan end + Action.undo). Checked on the node with `crypt` against
/etc/shadow (password via stdin): the new hash matches, after the change the old password no longer does (password with
`' : \` and a space). The password is in no step display, result or audit entry; no `lac-secret-*` file left on either side.
Regression: `verify_remote.py DB-01` 82/82; pytest 88 (test_remote now expects a remote password plan without the password
in it, instead of a refusal).

## Tomcat .war deployment on DB-01 (2026-12-10)
`.venv/bin/python scripts/verify_tomcat.py DB-01` — **19/19 checks OK**:
- tomcat9 installed through LAC (removed again at the end: it was not installed before).
- a .war copied into webapps by hand (CLI) is unpacked by Tomcat, served, and listed in the panel (.war + unpacked).
- `tomcat.deploy` of a .war that is on the server: `install -o tomcat … NAME.war`; verified with root by
  `find webapps/NAME/WEB-INF -newer NAME.war` (unpacked after the copy, retried while autoDeploy runs) and an HTTP request
  (`curl … :8080/NAME/` not 404); the page body is the deployed one.
- redeploy with a new version: confirm guard, then the new content is served. `tomcat.undeploy` removes NAME.war: Tomcat
  deletes the folder, the panel drops it, the URL answers 404.
- refusals: missing file, not a .war, bad context name, ROOT (an unpacked folder without a .war is left alone; still 200).
Found+fixed: the unpacked folder is not readable by the login account (verification failed after a successful deploy) →
root check; "folder exists" proved nothing on a redeploy → `-newer` the .war; the script took the /var/lib/tomcat9 left by a
removed package for "installed" → dpkg-query.
Browser: Tomcat panel (service state, apps with .war/unpacked badges, deploy form, undeploy) ko/en, light/dark, 390px,
0 JS errors; port badges in the service cards no longer break inside "8080/tcp" (label wraps to a second line instead).
Not verified: local (manager) path — no Tomcat on dev-linux-01; deploying a .war uploaded from the browser (not offered:
the file must already be on the server, e.g. via SFTP).

## Apache virtual hosts on DB-01 (2026-12-10)
`.venv/bin/python scripts/verify_apache.py DB-01` — **29/29 checks OK**:
- apache2 installed through LAC (removed again at the end).
- a site written by hand (own `Listen 8091`, DocumentRoot) appears from `apache2ctl -S` in the panel as a manual entry;
  LAC refuses to remove it (no LAC block in the file).
- LAC static site :8092 (own Listen line added) served; LAC reverse proxy :8093 → an upstream on the node: the plan enables
  mod_proxy + mod_proxy_http (a2enmod), `apache2ctl -M` lists proxy_http_module, the upstream page comes through.
- name-based host on :80 (ports.conf already opens 80 → no Listen line): `Host: lac-test.example` and its alias get the
  site, another Host gets the default site; the panel shows the namevhost with its alias.
- a second LAC site on :8093 is refused (its Listen line belongs to the proxy site: removing that would silently stop the
  second one).
- a broken file dropped into sites-enabled by hand: the next apache.site_set fails at `apache2ctl configtest`, the new
  site file and link are put back (gone), Apache keeps serving the old configuration. Removal of the LAC sites: ports
  closed, panel lists no LAC site.
Found+fixed: the proxy site was served but its verification failed — a proxied answer carries the upstream's Server
header. Proxy sites are now verified by "apache2 owns the port" (root `ss -ltnp`) + "the answer is not 502/503".
LAC sites are recognised by the LAC block in the file, not by the lac- file name.
Browser: Apache panel (vhosts from apache2ctl -S with file:line, client → apache2 → DocumentRoot/ProxyPass chain, LAC
badge + remove, add form) ko/en, light/dark, 390px, 0 JS errors. Found+fixed: the Apache/Nginx forms defaulted to the
name `lac-test`, giving `lac-lac-test` files → default `test`.
Environment note: during this run DB-01 could not resolve host names (systemd-resolved had no DNS server for ens32
although the NetworkManager profile lists 192.168.111.2) — package installs failed with "Failed to fetch". Fixed on the
test VM by restarting systemd-resolved (NetworkManager pushed its DNS again). LAC's network actions were ruled out by
repeating add/up/modify/node rollback/delete on the dummy profile with a DNS check after each step (DNS stayed working).
The journal shows a clock jump on DB-01 at 09:53 (VM resume); the actual cause was not determined.
Not verified: local (manager) path — no Apache on dev-linux-01; HTTPS (443) sites.

## LUKS, Samba passwords and sshd settings on remote servers — DB-01 (2026-12-10)
- `verify_luks.py DB-01` — **19/19**: cryptsetup installed through LAC (removed again; essential package → retype), loop
  image; luks.format (retype) → crypto_LUKS on the storage page, `luksDump` read from the target; wrong passphrase → failed,
  no mapping; open → ext4 + a file → close (raw device has no plaintext) → reopen: file intact; the same passphrase opens it
  with `cryptsetup --key-file=-` (the local LAC way: same key, no newline); passphrase in no step/audit, no secret file left.
  Encryption page now works for a remote target (LUKS tab; GPG says it is local-only: its verification decrypts and
  compares files on the manager).
- `verify_samba.py DB-01` — **21/21**: both Samba passwords now set through LAC (`smbpasswd -a -s` reading a 0600 file);
  the real smbclient logins prove they arrived; not in steps/audit, no file left.
- `verify_sshd.py DB-01` — **24/24**: PubkeyAuthentication no refused (LAC uses a key), bad value / unknown key refused;
  PasswordAuthentication no → a client is offered `publickey` only; same again → no_change; PermitRootLogin
  prohibit-password (sshd -T prints without-password), MaxAuthTries 3; a drop-in read earlier (05-…) wins → warned and the
  verification fails honestly; a broken line in 10-lac.conf → sshd -t fails, file put back, sshd still running; reset →
  password offered again. LAC's own SSH connection kept working.
  Found+fixed: blockinfile backups piled up in sshd_config.d (8 files `10-lac.conf.*~`, ignored by sshd) → no backup for
  the drop-in (undo keeps its own snapshot); the panel compared "4\n" with "4"; removal actions showed the ansible command
  as "CLI equivalent" (plans that pick their own remote steps) → runner never shows ansible steps there + explicit CLI for
  site/setting/jail removals; at 390px the SSH settings table broke words letter by letter → buttons wrap under the value.
- Regression after the runner change: verify_web 23/23 (script updated for the new Tomcat API shape), verify_sftp 21/21.
Browser: SSH panel with LAC badge / change / reset, encryption page (LUKS tab, GPG local-only note) ko/en, light/dark,
1440/390px, 0 JS errors.
Not verified: local (manager) path of sshd settings (would change dev-linux-01's sshd) and of the new remote plans' local
counterparts beyond the existing local LUKS/Samba checks.

## RAID arrays in /etc/mdadm/mdadm.conf — DB-01 (2026-12-10)
`verify_mdadmconf.py DB-01` — **13/13**: RAID1 from two loop images via raid.create; panel shows the array UUID (from
/dev/disk/by-id/md-uuid-*) and "not in mdadm.conf"; raid.persist writes `ARRAY /dev/md91 metadata=1.2 UUID=…` with the same
UUID `mdadm --detail --scan` prints, runs `update-initramfs -u` (checked: initrd newer than mdadm.conf); again → no_change;
stop + `mdadm --assemble --scan` brings it back as /dev/md91; raid.unpersist removes the line. mdadm.conf restored, no
leftovers.
Honest limit: on DB-01 the array also came back as md91 *without* the ARRAY line (its superblock name `db-01:91` matches
the homehost), so this run does not show the md127 renaming the line prevents (that happens for arrays from another host
or without a matching name). A real reboot was not done. Local (manager) path: not run (needs helper reinstall).
Browser: RAID card badge + "Record in mdadm.conf" ko/en, light/dark, 1440/390px, 0 JS errors.

## Local privileged regression after the helper reinstall (2026-12-10) — 104/108
`verify_privileged.py --only users,services,firewall,storage,luks,raid-lvm,acl,quota,infra` with helper 046fa841: everything
passed except the 4 new mdadm.conf checks: raid.persist → `unsupported` "helper only runs argv steps".
Root cause (real bug, older than this feature): every local action that edits a LAC-managed block in a root-owned file
(managed.step — NFS exports, Samba shares, DNS zones/records incl. the SOA serial bump, chrony, DHCP, Nginx/Apache sites,
sshd drop-in, mdadm.conf; 14 plans) is an internal API step, and the helper refused all non-argv steps. These local paths had
never been run (only their DB-01 Ansible paths were verified). Fix: steps built by managed.step / managed.root_api are marked
and the helper runs those (code from its root-owned core copy); any other API step is still refused. Needs a helper
reinstall, then re-run. Cleanup of the failed run: no md90, loops, lac-test accounts; mdadm.conf unchanged; default route intact.

## Local privileged regression after the helper fix (2026-12-10) — 108/108
Helper ed2ddab4. Same scope as above; raid.persist now runs through the helper: ARRAY md90 with its UUID written, initramfs
rebuilt, again → no_change, raid.unpersist → mdadm.conf back to its original content (initrd rebuilt again from it). This is
the first local run of a managed-block file edit through the helper; the other managed-block local paths (NFS, Samba, DNS,
chrony, DHCP, Nginx/Apache, sshd) use the same mechanism but were not run on the manager (would install/alter its servers).
No leftovers; default route unchanged.

## Nginx HTTPS sites (self-signed) — DB-01 (2026-12-10)
`verify_nginx_tls.py DB-01` — **16/16**: nginx installed through LAC (removed again); web.site_set tls=self-signed on 8443 →
openssl req -x509 runs before the site file; key 0600 root; from the manager as a real client: `openssl s_client` shows
CN + subjectAltName, curl without -k refuses (rc 60, untrusted), curl -k gets the page, plain HTTP to the TLS port gets
nginx's 400; second web.site_set keeps the certificate (same fingerprint, no openssl step); panel listen shows "8443 ssl";
web.site_remove deletes site, link, certificate and key; port closed. Regression verify_web 23/23, pytest 94.
Not verified: local (manager) path (no nginx on the manager); the new form field in the browser (nginx not installed on
DB-01 between runs, the panel only shows the form when it is). Limit: if a first web.site_set fails at nginx -t, the new
certificate stays (reused by the next attempt; removed with the site). No HTTP→HTTPS redirect, no ACME/Let's Encrypt.

## RAID 1 hot replace and grow — DB-01 (2026-12-10)
`verify_raid_replace.py DB-01` — **18/18**: md94 RAID1 from loop images with 8 MiB of random data (sha256). Refused: replace a
non-member, grow to fewer devices, grow without a spare, grow a RAID 0. raid.replace (`--add-spare` then `--replace OLD --with
NEW`) → NEW active, OLD faulty, `[2/2] [UU]`, kernel log shows recovery but no "Disk failure"/degraded, checksum unchanged;
raid.remove OLD. raid.add on a healthy array → spare; raid.grow 3 → `[3/3] [UUU]`, checksum unchanged. No leftovers.
Browser: Replace / Add mirror buttons ko/en, 1440/390px, 0 JS errors (member rows now wrap at 390px).
Not verified: local (manager) path; RAID 5/6/10 reshape (not offered).

## /etc/fstab (mount at boot) — DB-01 (2026-12-10)
`verify_fstab.py DB-01` — **17/17**: ext4 loop image mounted through LAC; refused: device without a filesystem, /boot, a mount
point with a hand-written fstab line; storage.fstab_add writes `UUID=… DIR ext4 defaults,nofail 0 2` (candidate checked with
`findmnt --verify`), panel lists it with the LAC badge, again → no_change; systemd generated
`mnt-lac\x2dtest\x2dfstab.mount` from /etc/fstab; after umount, a plain `mount DIR` mounts the same device (the line works);
a hand-made syntax error makes the next change fail at findmnt --verify with fstab unchanged; fstab_remove → line gone, mount
stays. fstab restored, `findmnt --verify` clean, no leftovers. Ansible keeps a timestamped backup (`/etc/fstab.N.DATE~`) per
change; the test runs' backups were removed. Browser: mounts tab with the /etc/fstab card ko/en, 1440/390px, 0 JS errors.
Not verified: a real reboot; the local (manager) path (would edit dev-linux-01's fstab; needs helper reinstall anyway).

## renice and chage — DB-01 (2026-12-10)
`verify_renice_chage.py DB-01` — **22/22**. renice: a sleep owned by the SSH account; raising nice to 10 ran without sudo,
lowering to -5 ran with --become (renice(1): only root lowers); `ps -o ni` and the process list API (new NI column) show -5;
same value → no_change; 25 → invalid. chage: lac-test user; nothing set → invalid; -M 90 -m 1 -W 14 -I 30 -E 2030-06-30 →
/etc/shadow fields `1:90:14:30:22095` and `chage -l` agree; -E -1 -M -1 remove expiry and maximum; a past expiry date needs
confirmation and then really blocks the account (`su` → "Your account has expired"); a system account (daemon) is guarded.
Note: chage has no "no change" state of its own; repeating the same values reports success.
Browser: NI column + Priority / Password aging dialogs ko/en, 1440/390px, 0 JS errors (command column narrowed so the
action buttons fit at 1440px). Local: process list parse (356 processes) and verify_unprivileged 22/22; local renice/chage
not run (needs helper reinstall).

## Local privileged regression with the new actions (2026-12-10) — 128/128
Helper f9d24cdf. Scope users,services,firewall,storage,luks,raid-lvm,acl,quota,infra on dev-linux-01. New local runs, all
through the root helper and verified: user.chage (set + clear on lac-test-u1); process.renice (raise own sleep → no helper,
lower to -3 → helper, ps shows -3); raid.replace (d4 active, old member faulty, never degraded) and raid.grow ([3/3] [UUU]);
storage.fstab_add/remove on the loop image (line written with nofail, /etc/fstab byte-identical afterwards). No leftovers,
default route unchanged. LAC's local backups `/etc/fstab.lac-bak` and `/etc/mdadm/mdadm.conf.lac-bak` remain (written by
design before each local change; they hold the previous content, i.e. the test line; not read by mount/mdadm).

## Service mask/unmask, default boot target, at jobs — DB-01 (2026-12-10)
`verify_svc_at.py DB-01` — **23/23**. mask: a unit whose file is in /etc/systemd/system is refused with the reason (the mask
is a /dev/null link at that same path); moved to /usr/lib/systemd/system → masked, the services list shows "masked",
service.start is refused by systemd ("Unit … is masked."), mask again → no_change, unmask → start works; ssh.service needs
retyping. set-default: graphical → multi-user (get-default + API agree), again → no_change, back (no reboot). at: refused
while not installed, installed through LAC, bad time spec refused, a `now + 1 minute` job really ran (its file appeared) and
left atq, a second job removed with atrm.
Found on DB-01: packages removed by earlier test cleanups (apt remove, not purge) stayed in state `rc` and Debian's
deb-systemd-helper had masked their units (apache2, nginx, tomcat9, smbd, named, nfs-server, isc-dhcp-server, atd …). They
were purged (DB-01 back to its pre-test state; the VM's own masks such as sleep.target remain) and every test cleanup now
uses package.remove purge=true. Browser: default-target card, mask in the drawer, at tab ko/en, 1440/390px, 0 JS errors.
Not verified: a reboot into the other target; the local (manager) path of all three (helper reinstall).

## Host name and /etc/hosts — DB-01 (2026-12-10)
`verify_hosts.py DB-01` — **18/18**. network.hostname: invalid name refused; rename → `hostname`, /etc/hostname and the
127.0.1.1 line agree, sudo prints no "unable to resolve host", the panel shows the new name; same name → no_change; renamed
back. network.hosts_set: name and alias resolve to the address, `ping was-01` uses it, the panel lists it with the LAC badge;
same entry → no_change; a name that already has a hand-written line first → warning naming that line, and verification
fails honestly (the hand-written line wins). hosts_remove → the name no longer resolves; a non-LAC name is refused.
Found on DB-01: `getent hosts NAME` asks for IPv6 first and an mDNS link-local answer (fe80::…) came back before the
/etc/hosts IPv4 line, so checks now use `getent ahostsv4`/`ahostsv6`. Browser: hosts tab ko/en, 1440/390px, 0 JS errors.
Not verified: renaming dev-linux-01 (retype-guarded on purpose; Tailscale/allowed_hosts use its name); the local helper path.

## Local privileged regression — 135/135 (2026-12-10, helper 0e124565)
`verify_privileged.py --only users,services,firewall,storage,luks,raid-lvm,acl,quota,infra` — 135/135. New: service.mask of
lac-test-sleep.service (file in /etc/systemd/system) refused with the reason and nothing run; network.hosts_set through the
helper (getent ahostsv4 resolves it, again → no_change), hosts_remove, /etc/hosts byte-identical afterwards. No leftovers,
default route unchanged. Not run locally: mask success path, set-default, hostname (manager), at (not installed on the manager).

## Logs: logger, journal storage, vacuum, logrotate — DB-01 (2026-12-10)
`verify_logs.py DB-01` — **27/27**. logger: the message appears in `journalctl -t`; bad tag and emerg (wall broadcast) refused.
Storage: volatile → drop-in /etc/systemd/journald.conf.d/10-lac.conf, journald writes /run/log/journal/<machine-id>/system.journal,
a message written then is still readable after switching to persistent (--flush), default removes the block (again → no_change).
Vacuum: no limit refused; --vacuum-time=3650d runs, usage not larger. logrotate: a config without `su` is refused by
logrotate -f ("parent directory has insecure permissions") because a single file is read without logrotate.conf's
`su root adm` — shown as failed; with `su root adm` → -d names the file and changes nothing, -f creates .1 and the status file
records it today; dry run of the whole /etc/logrotate.conf covers lac-test and rsyslog. Browser ko/en 1440/390, 0 JS errors.
Not verified: a reboot with volatile/persistent (boot list); journald changes on the manager (not run on purpose).

## Static routes (nmcli ipv4.routes) — DB-01 (2026-12-10)
`verify_routes.py DB-01` — **14/14** on a dummy profile (lac-test-rt / lacdummy9). Bad next hop and 0.0.0.0/0 refused; two
routes (one with metric 200) → `ip route` shows both on the dummy device, the connection API lists them, the destination
10.50.1.7/16 is saved as 10.50.0.0/16; the same values again → no_change (network.modify now compares with the saved
profile, for every field); dropping one and letting the on-target rollback expire → the node restored both by itself; default
route unchanged. Full remote regression `verify_remote.py DB-01` 82/82 after the precheck change.
Found while checking the dialog: the connection detail used `nmcli -f all`, which omits the runtime IP4.* fields, so
"current values (kernel)" was always empty — now filled; form columns could not shrink below their content (minmax(0,1fr));
MTU "auto" showed an empty field. Browser ko/en 1440/390, 0 JS errors.

## Local privileged regression — 138/138 (2026-12-10, helper 04c7e2e7)
Same scope as before plus logs: log.logger (no helper, journalctl -t shows it), log.vacuum --vacuum-time=3650d through the
helper (usage not larger), logrotate -d /etc/logrotate.conf through the helper. /etc/hosts byte-identical, no leftovers,
default route unchanged. Not run locally on purpose: journald storage mode, static routes, logrotate -f (manager's own logs).

## Packages: hold/unhold, dpkg --verify, dpkg -S, dependencies — DB-01 (2026-12-10)
`verify_pkg.py DB-01` — **17/17**. hello installed through LAC; dpkg -S /usr/bin/hello → hello, an unowned path → none;
detail shows apt-cache depends (libc6) and a clean dpkg --verify; after appending to /usr/share/doc/hello/copyright and
deleting its man page on the node, dpkg --verify reports `??5??????` and `missing` for exactly those files; apt-mark hold →
dpkg --get-selections "hold", the installed list still shows it with a hold badge (it was filtered out before: status `hi`
is not `ii`), again → no_change; unhold → "install"; a not-installed package refused; hello purged. Browser ko/en 1440/390,
0 JS errors (drawer with hold button, verify, depends/rdepends; owner box).
Not verified: hold on the manager (no test package installed there); apt upgrade actually keeping a held package back.

## Process detail: parent chain, children, unit, /proc — DB-01 (2026-12-10)
`verify_procs.py DB-01` — **10/10**. A tree made on the node from the CLI (setsid sh -c 'sleep 900 & sleep 901'): the API lists
exactly `pgrep -P` as sh's children, and sh as each sleep's parent (= `ps -o ppid=`); /proc status (Name, State) and limits
read; mariadbd → mariadb.service (from /proc/PID/cgroup) with systemd(1) as parent; the three test processes ended through
process.kill (verified), an ended PID → exists=false. Locally the chain of the test runner was systemd → systemd →
gnome-terminal → bash → … in its vte-spawn scope. Browser ko/en 1440/390, 0 JS errors.

## systemd timers — DB-01 (2026-12-10)
`verify_timers.py DB-01` — **15/15**. The timers tab is now a table from `systemctl show` on every timer unit (OnCalendar /
OnXxxSec, next run, last run with the service Result — shown only when it has run, because a never-run service also reports
Result=success), plus a `systemd-analyze calendar` checker. timer.add lac-test (OnCalendar=*:*:0/20, User=guru,
ExecStart=/usr/bin/touch …): invalid calendar ("every tuesday") and a relative command refused; enabled + active, next run
computed, `systemd-analyze verify` clean; it really fired (file owned by guru, LastTrigger set, Result=success, journal has the
runs); creating it again refused; timer.run → the job ran now; timer.remove → both unit files gone, LoadState=not-found.
Browser ko/en 1440/390, 0 JS errors. Not verified: Persistent=true catch-up after a reboot; the local helper path.

## Local privileged regression — 146/146 (2026-12-10, helper 6e383858)
New on the manager: timer.add lac-test (OnCalendar=*:*:0/20, User=guru) through the helper → it fired (file owned by guru),
timer.run, timer.remove (unit files gone); package.hold / unhold of zenity (apt-mark showhold empty again). Everything else as
before. /etc/hosts identical, no leftovers (lac-test-sleep.service is the setup script's own test unit), default route unchanged.

## Package upgrade (remote) and held packages — DB-01 (2026-12-10)
`verify_upgrade.py DB-01` — **13/13** (Ansible apt). nano downgraded on the node to 6.2-1ubuntu0.2 (fixture) → listed as
upgradable; held → upgrading it by name: LAC warns first, apt refuses ("Held packages were changed and -y was used without
--allow-change-held-packages"), shown as failed, version unchanged; upgrade all while only the held one is upgradable →
no_change with the reason (it ran apt and reported a failed check before); unhold → upgrade nano → 6.2-1ubuntu0.3, no longer
upgradable; again → no_change; upgrade all after another downgrade → candidate installed. "Upgrade all" now checks that the
not-held upgradable packages became fewer (it always passed before).

## LVM snapshots — DB-01 (2026-12-10)
`verify_snapshot.py DB-01` — **11/11**. Fixture: loop → PV → lac-test-vg → LV data (ext4) with file "v1". lvm.snapshot
(lvcreate -s -L 40M) → API shows origin=data, lv_attr s…; changing the origin (v2 + 8 MB new file) raised Data% 0.03 → 20.25;
the snapshot mounted read-only still had v1 and no new file; snapshot of a snapshot refused; merge refused while either is
mounted (both mount points named); after umount lvconvert --merge → snapshot gone, origin back to v1, new file gone. Storage
page: the snapshot sits indented under its origin with Data%, "Roll back (merge)" button (browser ko/en 1440/390, 0 JS errors).
Not verified: a snapshot that fills up (invalid state), merge of an open origin (deferred to next activation), the local helper path.

## Local privileged regression — 150/150 (2026-12-10, helper b2443db9)
New on the manager: lvm.snapshot of the test LV on md90 through the helper (listed with origin), lvm.snapshot_merge after
umount (snapshot gone). Everything else as before. /etc/hosts identical, no held packages, no leftovers, default route unchanged.

## GPG file encryption on a remote server — DB-01 (2026-12-10)
`verify_gpg.py DB-01` — **13/13**. Passphrase with a space and quotes. gpg.encrypt of a file and a folder in the SSH user's
home: the passphrase goes by secret_file (manager 0600 file → ansible copy → /root 0600 → --passphrase-file), gpg runs as root
on the node, outputs chowned like the destination folder (owned by guru); the checks decrypt ON the node (mktemp -d, gpg -d with
the passphrase on the SSH channel's stdin, sha256sum / diff -r) and a wrong passphrase is rejected; no temporary tar left.
gpg.decrypt of the file and the folder (.tar.gpg, unpacked) → cmp / diff -r identical, owned by guru; wrong passphrase → failed
("Bad session key"), no output. The passphrase appears in no result or audit entry; no lac-secret file remains on the node or
the manager, also after the failure. The local verify now uses the same executor-based checks (sha256sum / diff -r instead of
Python hashing). Browser: the GPG tab browses the selected server (ko/en 1440/390, 0 JS errors).

## Local privileged regression — 150/150 (2026-12-10, helper aef6c79f)
After the GPG remote change (crypto.py in the core): all 150 checks pass again; /etc/hosts identical, no leftovers, default route unchanged.

## Recursive chown / chgrp / chmod — DB-01 (2026-12-10)
`verify_tree.py DB-01` — **13/13**. Remote -R runs the same chown/chgrp/chmod -R through ansible.builtin.command (argv, no
shell; ansible file recurse= only applies to directories); non-recursive still uses ansible.builtin.file. New check for -R,
local and remote: `find PATH ! -type l <differs> -print -quit` must print nothing (before, only the top folder was checked).
Root-owned tree under /srv with a symlink to /etc/hostname: chown -R guru:guru (confirmation required first) → all 6 entries
guru:guru, /etc/hostname still root; chgrp -R adm → all adm; chmod -R 750 → all 750. Locally (own folder in /tmp, no helper)
chmod -R and chgrp -R pass the find check; chown -R through the helper: verify_privileged 153/153.

## Local privileged regression — 153/153 (2026-12-10, helper 55fc922d)
New: file.chown -R through the helper on a tree in a scratch folder (lac-test-u1:lac-test-g1, then back), with the new find check; every entry changed. Everything else as before; no leftovers, /etc/hosts identical, default route unchanged.

## Incremental backups — DB-01 (2026-12-10)
`verify_incbackup.py DB-01` — **19/19**. backup.create incremental=True keeps LABEL.snar next to the backups (tar
--listed-incremental); the manifest records incremental + level. L0 held a and d/b; after adding c, changing d/b and deleting a,
L1 held only c and d/b; with no change L2 held no file. The backups API shows the levels. Restoring L0, L1, L2 in order into an
empty folder (extraction with --listed-incremental=/dev/null; restore warns about the chain order) gave exactly the current tree
— a is gone again (diff -r). new_chain → level 0 with every file; a plain backup has no level. Locally (own folder, no helper):
L0, L1, restore of both → diff -r identical. Browser: L0 · full / L1 · changes only badges (ko/en 1440/390, 0 JS errors).

## rsync folder mirror — DB-01 (2026-12-10)
`verify_rsync.py DB-01` — **16/16**. backup.sync runs rsync -a --itemize-changes [--delete] [--dry-run] -- SRC/ DEST/
(Ansible command, no shell). Dry run listed >f+++++++++ for each file and created nothing; the real run gave an identical mirror
(diff -r, symlink and mode 640 kept); again → no_change (rsync --dry-run lists nothing). After changing a, deleting d/b and
adding c, the dry run listed exactly >f.st a, >f+++ c, *deleting d/b; without --delete the stale d/b stays (that run counts as in
sync, as rsync defines it); with --delete the confirmation names d/b, afterwards the mirror equals the source. Destination inside
the source → denied; /etc as destination → invalid. Locally (no helper): dry run, sync, no_change, --delete → diff -r identical.
UI fix found here: on narrow screens the form and action layout used 1fr columns, which grow to their widest content — path
fields and checkboxes ran past the right edge at 390px; now minmax(0, 1fr) like the wide layout.

## Partitioning (parted) — DB-01 (2026-12-10)
`verify_partition.py DB-01` — **18/18**. storage.loop_attach now uses --partscan. On a 300 MB loop image: part.mklabel gpt
(retype) → lsblk PTTYPE gpt; part.add 1MiB–100MiB and 100MiB–100% (parted -a optimal mkpart, then udevadm settle) → loopNp1,
loopNp2; the storage API shows number 1/2 and start 1 MiB / 100 MiB (from /sys/class/block/NAME/{partition,start}); parted -m
print agrees; p1 formatted ext4, mounted, file written; deleting the mounted p1 refused; mklabel on a disk with partitions
refused; /dev/sda (system disk) refused for mklabel and add; bad positions invalid; part.remove p2 → gone, p1 and its file
untouched. **Safety fix found here:** storage.format of a partition on the system disk (e.g. /dev/sda1, the BIOS boot partition)
needed only retyping — it is now denied (guard), and the device tree shows no format/partition buttons on the system disk; the
partition-table badge shows only on disks. Local helper path added to verify_privileged (pending helper reinstall).

## Swap — DB-01 (2026-12-10)
`verify_swap.py DB-01` — **20/20**. swap.file_create /var/tmp/lac-test-swap 64 MiB with /etc/fstab → dd, chmod 600, mkswap,
swapon (argv, as root), LAC fstab block `FILE none swap sw 0 0`; swapon --show lists it, stat 600 root, the storage API shows
"on + at boot"; same path again invalid; removal while on refused; swap.off → API "off, still at boot"; swap.on → back;
swapoff + file_remove → file and fstab line gone. Swap partition: a loop device formatted fstype=swap (mkswap) → swap.on lists it
as type partition → swap.off. swapoff of the system /swapfile needs retyping (preview only, not run). Size and /tmp refusals.
**Bug found here:** `swapon --show ... -o COLS` fails ("mutually exclusive arguments") because -o is --options for swapon; the
columns go in --show=COLS. Browser: storage → Swap tab on DB-01 (ko/light 1440, en/dark 390): RAM/swap bars from
/proc/meminfo, swappiness, /swapfile "on + at boot", a hand-made swap file "on, not in fstab"; 0 JS errors.
Not verified: reboot with a LAC fstab swap line; local helper path (added to verify_privileged, pending helper reinstall).

## sudo rights per user — DB-01 (2026-12-10)
`verify_sudo.py DB-01` — **21/21**. Fixture user lac-test-sudo. sudo.read (`sudo -l -U`, sudo -n over SSH) → "not allowed";
sudo.grant commands=/usr/bin/id NOPASSWD → /etc/sudoers.d/lac-user-lac-test-sudo (blockinfile, validate `visudo -cf %s`, mode
0440), `visudo -c` passes, `sudo -l -U` lists `(root) NOPASSWD: /usr/bin/id`; **as the user** `sudo -n /usr/bin/id -u` prints 0
and `sudo -n /usr/bin/whoami` is refused; the same rule again → no_change; scope=all needs the user name retyped, then
`(ALL : ALL) ALL` and `sudo -n` asks for a password; NOPASSWD with ALL, relative/missing commands, root, unknown user and an
empty command list → invalid; sudo.revoke → file gone, visudo -c passes; revoke without a LAC file → invalid.
Browser: users → user drawer "sudo rights" on DB-01 shows the real `sudo -l -U` output and the LAC file (ko 1440, en 390;
0 JS errors); long Defaults lines now wrap. Local helper path added to verify_privileged (pending helper reinstall).

## SSH keys per user — DB-01 (2026-12-10)
`verify_sshkeys.py DB-01` — **15/15**. Fresh ed25519 key pair on the manager; fixture user lac-test-key with one hand-written
key line. Before: `ssh -i KEY lac-test-key@DB-01` → Permission denied. sshkey.add → ~/.ssh 700 and authorized_keys 600 owned by
the user (install -d, blockinfile mode 0600, chown); the API lists both keys with fingerprints equal to `ssh-keygen -lf` and the
right LAC/by-hand flag; **a real login with the key then works** (`id -un` = lac-test-key); same key again → no_change; removing
the hand-written key is denied; garbage, a key with options, an unknown user → invalid; sshkey.remove → the login is refused
again and the hand-written key is kept. Cleanup note: the test login leaves a `systemd --user` session, so userdel failed until
the script ends the session first (fixed). Browser: user drawer "SSH keys" (ko 1440, en 390; 0 JS errors).
Local helper path added to verify_privileged (pending helper reinstall).

## Login history (last / lastb) — DB-01 (2026-12-10)
`verify_logins.py DB-01` — **6/6**. Logs → "Logins" tab. lastb (btmp, root) read through `sudo -n`; a failed SSH login as
lac-test-nouser from the manager appears with the manager's address and the per-address count grows; an interactive login
(ssh -tt) is the newest history row; parsed row counts equal the CLI line counts (`sudo lastb` 11/11, `last` 200/200, same -n).
Parser uses -i -w --time-format iso (locale-independent) and handles an empty TTY column, crash/down, reboot lines (unit test).
Browser (ko 1440, en 390): failed logins by address and by user, history table; 0 JS errors. Locally lastb needs the helper
(added to verify via the existing read path; pending reinstall).

## Kernel parameters (sysctl) and time zone — DB-01 (2026-12-10)
New page "Kernel & time" (System). `verify_sysconf.py DB-01` — **21/21**. sysctl.set net.ipv4.ip_forward=1 at boot needs the key
retyped (net.* on a remote server), then /proc/sys shows 1 and /etc/sysctl.d/99-zz-lac.conf has the line; with a hand-written
/etc/sysctl.d/90-lac-test.conf setting 0, the API lists both sources in boot order with LAC last; again → no_change;
`sysctl --system` (what boot runs) keeps 1, i.e. the LAC file really wins; unpersist → line gone, live value unchanged; runtime
set back. vm.swappiness 30 runtime and back, found by the search (sysctl -a -N). Unknown key, a value with ';', unpersist of a
key LAC did not write → invalid. timezone.set UTC → timedatectl and `date` agree, again → no_change, back to Asia/Seoul;
unknown zone invalid. DB-01 ended with its original values. Browser (ko 1440, en 390) both tabs; 0 JS errors.
Not run on the manager: time zone change. Local helper path: sysctl runtime +1/-1 and lastb added to verify_privileged.

## APT sources read view — DB-01 (2026-12-10)
Packages → "Sources" tab. `verify_aptsrc.py DB-01` — **5/5**. The enabled `deb` sources LAC parses (one-line *.list and
deb822 *.sources, sources.list(5)) minus the components it marks "no index" equal `apt-get indextargets` exactly (15 Packages
targets); the 2 marked ones are real: sources.list names restricted/multiverse for jammy-backports, which the archive's Release
file does not publish, so apt drops them silently (`apt-cache policy` hides them too) — same on the manager. A new test .list
(arch, signed-by, a commented line) and a deb822 file with two suites and `Enabled: no` show the right fields; a never-fetched
source is marked "no index". Parser fix found in the browser: the installer's commented `cdrom:[Ubuntu … ]/` URI contains
spaces. Browser ko 1440 / en 390; 0 JS errors. No apt update was run.

## Local privileged regression — 175/176 (2026-12-10, helper f14b22b9)
New on dev-linux-01 through the helper, all passed: parted table/partition/format/remove on a loop image, format of a
system-disk partition denied before running, 64 MiB swap file create/off/remove (/etc/fstab byte-identical), sudo rule for
lac-test-u1 add/remove, lastb read, sysctl fs.inotify.max_user_watches +1 and back. **1 failure:** sshkey.remove — the web
side reads the other user's authorized_keys as the app user, cannot, and treated it as empty (deny). Fixed: outside the helper
an unreadable file is "unknown" (confirm); the helper re-evaluates as root and its deny stays final (unit test). Remote
unchanged (DB-01 15/15 again). Needs a helper reinstall and one more local run.

## Local privileged regression — 176/176 (2026-12-10, helper f7a4877a)
After the authorized_keys guard fix: sshkey.add and sshkey.remove for lac-test-u1 through the helper pass; partitions, swap
file, sudo rule, lastb and sysctl pass again with everything else. /etc/hosts and /etc/fstab byte-identical, no test resources
left, default route unchanged.

## UI/UX polish — browser verification (2026-12-10)
- `scripts/ui_audit.py OUT --interact` (throwaway instance on :8011, DB-01 + local, 1366×768, 1920×1080, 1440 dark/en,
  390×844): **237 views, 0 flagged** (no JS errors, no failed API calls, nothing cut off, no wide sideways scroll on desktop).
  Baseline before the changes: 192 views, 53 flagged.
- `scripts/e2e_ui.py` against the throwaway instance: chmod through the explorer → real mode 0640; ZIP via the compression
  page → member compress_type 99 (AES); 0 page errors.
- Services drawer ports vs CLI on DB-01: GUI mariadb `<DB-01>:3306`, ssh `0.0.0.0:22`, `[::]:22` = `sudo ss -ltnp`.
- Regression: pytest 116 passed; check_i18n 0 missing; verify_unprivileged 22/22.
- Not re-run (no core/action change in this round, evidence kept as recorded above): local privileged 176/176 and the DB-01
  scenario scripts. Only `lac/core/queries/system.py` (alias dedupe, read-only) changed in core; covered by a unit test.
- Not verified: projector output on a real projector; screen readers; touch on a real phone after these changes
  (the Galaxy S24 check in PHASE5 predates them).
- State at end of day: root helper outdated (installed f7a4877a ≠ app 8e23a9d7); local privileged regression not re-run after
  the read-only `services_status` change. Security assurance checks: none run yet.

## Local privileged regression — 173/176 (2026-12-11, helper 8e23a9d7)
After the UI polish. 3 failures, one cause: after raid.zero_superblock (mdadm --examine: superblock gone) the next raid.add
was refused "in use (linux_raid_member)" — lsblk reads the udev database, which had not seen the change event yet; raid.grow and
the [3/3] check failed as a consequence. Timing-dependent (the same steps passed 176/176 on 2026-12-10). Fix: zero_superblock
runs `udevadm trigger --action=change --settle DEV` and verifies `lsblk -dno FSTYPE` no longer says linux_raid_member.
DB-01 RAID/LVM scenario with the fix: 49/49. Everything else passed; /etc/hosts, /etc/fstab identical, no leftovers, route
unchanged. Needs a helper reinstall (allow-list gained udevadm) and one more local run.

## Local privileged regression — 176/176 (2026-12-11, helper 9b3702e0)
With the zero_superblock udev fix: zero → raid.add of the same device → raid.grow [3/3] [UUU] pass; all other areas pass
again. /etc/hosts and /etc/fstab byte-identical, no test resources left, default route unchanged.

## Security Assurance & Trust — 10 areas (2026-12-11, commit 55a515a, helper fa40396c)
Directive: `docs/SECURITY_ASSURANCE.md`. Details, before/after numbers and evidence hashes: `docs/SECURITY_ASSURANCE_REPORT.md`.

| Area | Tool | Result |
|---|---|---|
| 01 SAST | Bandit 1.9.4, Semgrep 1.189.0 (+8 LAC rules) | PASS — every hit reviewed; latent `innerHTML` option removed |
| 02 SCA | pip-audit 2.10.1 | PASS — .venv 0; ansible-core advisory accepted (R-01, ansible-galaxy only) |
| 03 Secrets | Gitleaks 8.30.1 (history + tree) | PASS — 1 false positive in vendored xterm.js |
| 04 DAST | ZAP 2.17.0, throwaway :8013, GET routes active | PASS — CSP form-action fixed; `style-src 'unsafe-inline'` accepted (R-02) |
| 05 Malware | ClamAV 1.5.5 / daily 28207 | PASS — 0 in 238 release + 332 tree + 9,615 venv files; EICAR self-test detected |
| 06 Network | TShark 3.6.2 + strace connect | PASS — manager↔DB-01 only SSH/22; no outbound connection from LAC |
| 07 Runtime | strace 5.16 (app + root helper) | PASS — secrets never in argv/env/files/stored data; temp files removed |
| 08 Integrity | sha256sum 8.32 | PASS — 194 files in `docs/security-evidence/SHA256SUMS`, `--verify` and `sha256sum -c` OK |
| 09 Input | pytest + validator fuzzer (279 params × 28 values) | PASS — SEC-01..04 fixed |
| 10 AuthN/Z | pytest (84 routes), helper probes, real sshd host-key change | PASS — SEC-05 fixed; changed host key blocks remote reads |

Regression after the fixes: pytest **154 passed**; `verify_privileged.py --only users,acl,firewall,quota,infra` **78/78**
(helper fa40396c; no `lac-test-*` left, /etc/hosts identical, default route unchanged); DB-01 connection test + remote
symlink guard (deny); Security page `ui_audit.py --pages=security --interact` 58 views, 0 issues.
Not re-run: the full 176/176 (be3062a) for areas the fixes did not touch (RAID/LVM, LUKS, network, storage).
Not tested / blocked: active DAST of state-changing routes, Tailscale HTTPS capture, runtime trace on DB-01, multi-node
(DB-02/03), live sudo SEC-01 probe by the agent (blocked by its own safety layer — replaced by evaluating the installed
root-owned helper code unprivileged + the 78/78 regression).

## v1.0.0 Stable Baseline (2026-12-11)
Re-run for the release (code changed only in `scripts/security/run_dast.py` since the security assessment at 55a515a):
- `run_dast.py` route seeding: no `/tmp/lac-test-dast-routes-*` left, `LAC_DATA_DIR` not leaked; full passive ZAP run — same
  alerts as before (CSP style-src accepted R-02, private IP / timestamp informational), instance port closed afterwards.
- pytest **154 passed**; `check_i18n.py` 1115 keys, 0 missing.
- `ui_audit.py --variants=local-1366,db-390,db-1440-dark --interact` — all pages, tabs, drawers and forms: **150 views, 0 issues**
  (smallest text: sort arrows 10px, kbd 11px — known).
- `release_hashes.py` at 293b145: 194 files, `--verify` 0 mismatches; `lac/` fingerprint unchanged (1e65e147…), Trust Center
  "running build matches"; root helper fa40396c current (no core change → no reinstall needed).
Reused, not re-run: security areas 01–10 (55a515a), 78/78 and 176/176 privileged runs, DB-01 per-area verifications.

## v1.0.1 packaging (2026-12-11)
- pytest **157 passed** (new: `tests/test_lacctl.py` — SHA-256 tamper refused, archive paths outside `lac-X.Y.Z/` refused and
  never overwrites an install, local release folder; Trust Center assessed-commit check). i18n 1116 keys, 0 missing.
- `ui_audit.py --interact --variants=local-1366,db-390,db-1440-dark,db-1920`: **184 views, 0 issues** (all pages/tabs/drawers/forms).
- **Isolated install/operate/update/rollback run on dev-linux-01** (own data dir, port 8031, user unit `lac-test-upd`, test releases
  built with `scripts/build_release.sh` from the working tree; the real :8000 instance was not touched):
  install.sh → `start` (unit written, answering) → seed admin + server → `update --from` 1.0.1→1.0.2: SHA-256 OK, backup, switch,
  "admin/servers preserved (1/1)" → `rollback` → 1.0.1 → update to a release whose server exits: "NOT answering … rolling back",
  DB restored, 1.0.1 answering → `backup` / delete server / `restore` → server back, backup dirs 700 → `restart`, `stop`,
  `service remove`. Sandbox removed afterwards (no unit, no port 8031).
- Security re-checks for the changed scope: see docs/SECURITY_ASSURANCE_REPORT.md §"v1.0.1".
- **Not yet verified:** install on a **clean Ubuntu 22.04 VM**; download/update from a **published GitHub Release** (nothing pushed).

## Remote test node (2026-12-13, `feature/lac-service-consoles`)

A real second computer (Ubuntu 22.04.5 VM), registered with a trusted host key; details and the per-area table:
[docs/REMOTE_NODE_VERIFICATION.md](docs/REMOTE_NODE_VERIFICATION.md).

| check | result |
|---|---|
| `scripts/verify_*.py <node>` (44 scripts, last run of each) | 930 checks, 0 failed; 2 steps skipped and **not verified** (cutting SSH by firewall; "upgrade all") |
| `scripts/compare_consoles.py <node>`, services up | 47 same, 0 differ |
| `scripts/ui_audit.py --server=<node>` | 190 views, 0 with issues |
| remote account without sudo | changes `permission_required`; refused reads show `?` / the reason |
| web terminal | a typed command ran on the node as the SSH account |
| node afterwards | test packages, accounts and files removed; compared with the saved baseline |

On the development machine with the same code: `pytest` 454 passed, i18n 1564 keys 0 missing, `e2e_consoles.py` 489/489,
`e2e_fleet.py` 34/34, `verify_unprivileged.py` 22/22, `compare_consoles.py` 0 differ (10 root-only items unverified: the installed
helper is outdated). Static analysis: the same findings as on `eda82f9` (Bandit 188, Semgrep 6 + 6, fuzzing 0 crashes).

## v1.1.0 release (2026-12-13, commit `a24e245`)

| Check | Command | Result |
|---|---|---|
| pytest | `.venv/bin/python -m pytest -q tests` | 469 passed |
| i18n / design package | `scripts/check_i18n.py`, `scripts/build_design_package.py --check` | 1611 keys, 0 missing / in sync |
| Console browser regression | `scripts/e2e_consoles.py` | 491/491 |
| Screen audit | `scripts/ui_audit.py --interact --server=<test node>` | 346 views (local + one remote node, 5 viewports), 0 issues |
| Privileged regression on the manager | `scripts/verify_privileged.py --only users,acl,services,storage,luks` (helper `7e1bb686e07974ae`) | 92/92, no leftovers. The first run was 86/92: the script kept its work files inside the folder LAC protects as its own data; script fixed. `network, firewall, raid-lvm, quota, infra, auto-rollback` were not run in this pass |
| Remote node | [docs/REMOTE_NODE_VERIFICATION.md](docs/REMOTE_NODE_VERIFICATION.md) | 930 checks at `e1e76f0`; not repeated after the relation diagrams and highlighting |
| Relation diagrams | `tests/test_relations.py`, `tests/test_infra_api.py`, fixtures in the console regression, local screens | pass; `scripts/verify_relations.py` (lab on a node) **was not run** — it needs sudo on the node |
| Security | [docs/SECURITY_AND_TRUST.md](docs/SECURITY_AND_TRUST.md) | 6 PASS, 1 RETEST REQUIRED, 3 NOT TESTED |

### Install, update, rollback from release archives

Isolated instance on the development VM (own data folder, config, ports 8017/8018, user unit `lac-test-up`; the real `lac`
unit and data untouched): v1.0.1 archive `install.sh --with-ansible --service` → admin created, login 200 → `./run.sh update
--from <release files>` → SHA-256 OK, 1.1.0 running, admin preserved, login 200 → `./run.sh rollback` → 1.0.1 running, login 200
→ fresh install of `lac-1.1.0.tar.gz` → login 200, `backup` and `restart` pass, login after restart 200 → service removed.

**Not done: installation on a clean Ubuntu 22.04.** No clean machine, container runtime or root was available on the
development VM, so the system-package steps of `install.sh` and `setup-privileged.sh` were not exercised from zero.

## Ember / Orbit designs (2026-12-16, branch `feature/port-18710-ui-presets`, helper `81904d4cf0c30f15` = current)

Everything below ran against a throwaway instance (own data folder, port 18799) on the development VM; `lac-test-*` objects only.
Raw output and screenshots: `~/lac-evidence/redesign/` (outside the repository).

| Check | Command | Result |
|---|---|---|
| pytest | `.venv/bin/python -m pytest -q tests` (node on PATH for the design tests) | 486 passed, 6 skipped (ansible-core and the CodeMirror npm packages are not installed) |
| i18n / contrast / package | `check_i18n.py`, `check_designs.py`, `build_design_package.py --check` | 1636 keys, 0 missing / OK for ember and orbit × light and dark / in sync |
| Design behaviour | `designs_e2e.py` (tool kept outside the repository) | 50/50: switching keeps the loaded data, half-filled forms and unsaved editor text; services = `systemctl is-active`, filesystems = `df`, memory = `/proc/meminfo`; "not updated" when polling stops; faults shown in every design |
| Management actions through the dialogs (Ember and Orbit) | `root_e2e.py` (outside the repository), root helper | 25/25: create/delete user, create/delete group, start/stop `lac-test-sleep.service`, each checked with `getent` / `systemctl is-active`; deleting `root` refused; audit page, dashboard and status bar show the actions; nothing left behind |
| File actions in the browser | `e2e_ui.py` with `MODE=ember` and `MODE=orbit` | chmod 0640 and ZIP-AES (method 99) verified on disk, 0 page errors, both designs |
| Remote servers | `e2e_fleet.py` (throwaway sshd on 127.0.0.1) | 34/34. Same host, not a real remote node |
| Screens | `ui_audit.py`, 16 variants (ember, ember-dark, orbit, orbit-dark and classic light × 1440/820/390, classic dark × 1440; 36–71 pages each) | 786 views counted (761 in the first run minus the 46 of the interrupted variant, plus 71 rerun), no page overflow, 0 JS errors. Not clean on its own: `mode-light-1440` lost its login halfway (the system clock jumped ~12 h, journal "Clock change detected", idle limit 2 h) and was rerun alone: 71 views, 0 issues |
| Contrast | `dom_audit.py`, 29 pages, 4 modes × 3 widths | below 4.5:1 only on decorative separators, sort arrows and the topology arrow |
| Special screens | `gallery.py`, 3 widths, ko + en | 210 screenshots, 0 problems |

**Performance** (same machine and data, signed-in dashboard 1440×900, fresh process, v1.1.0 code and the working tree alternating, 3 rounds, medians of 6 runs):

| | v1.1.0 | classic (new code) | Ember | Orbit |
|---|---|---|---|---|
| DOMContentLoaded (ms) | 212.9 | 235.8 | 233.3 | 233.3 |
| first dashboard data (ms) | 914 | 920 | 873 | 917 |
| browser task time while the dashboard stays open, per 60 s (ms) | 1629 | 1704 | 452 | 431 |
| topology page (ms) | 549 | 723 | 733 | 738 |
| CSS / JS (KB) · files | 122 / 153 · 15 | 170 / 185 · 19 | same | same |
| JS heap (MB) · long tasks · console errors | 2.7 · 0 · 0 | 2.8 · 0 · 0 | 2.9 · 0 · 0 | 2.9 · 0 · 0 |

Design switch ≈ 80 ms, brightness toggle 30–40 ms. Cause of the live-dashboard difference: the 2 s refresh re-ran CSS transitions on
bars and gauges; they are off in the new designs (classic is unchanged). The API itself is not slower (`/api/topology` 5–7 ms,
`/api/dashboard` ~55 ms on both). **Slower than v1.1.0:** load +23 ms and +47 KB CSS, +32 KB JS (new designs and the picker are part of the
bundle for classic too); topology +175 ms, cause not investigated.

**Not verified:** a real second machine; `e2e_consoles.py` and the remote node suites (no registered test node here; they were not rerun);
`verify_privileged.py` (only the actions above ran through the helper); a screen reader; Safari and Firefox (Chromium only); the
Trust Center shows "code changed since the assessment" until the affected security checks are rerun — no evidence file was changed.


## v1.2.0 release (2026-12-17, helper `81904d4cf0c30f15` = current)

Environment: Ubuntu 22.04.5 Desktop VM, 4 vCPU / 8 GB. Measurements and method: [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

| What | How | Result |
|---|---|---|
| Automated tests | `pytest` on the final code | 513 passed, 6 skipped |
| Translations, design package, contrast | `check_i18n.py`, `build_design_package.py --check`, `check_designs.py` | 0 missing, in sync, OK |
| Same answers as before the optimisation | 38 read endpoints, old code (`6a2b3e8`) vs new on this machine, field by field (4 live endpoints: structure only) | identical except the intended differences listed in PERFORMANCE.md |
| Six design modes, values shown vs the machine | browser script | 50/50, no JavaScript errors |
| Root actions through the dialogs | installed helper, `lac-test-*` objects only, cleaned up | 25/25 |
| chmod and ZIP-AES in the browser | `e2e_ui.py`: classic light, ember dark, orbit light | mode and AES method read back correctly |
| Remote servers | `e2e_fleet.py` (throwaway sshd on 127.0.0.1) | 34/34. Same host, not a real remote node |
| Unprivileged actions | `verify_unprivileged.py` | 22/22 |
| Screens | `ui_audit.py`, 6 modes × 820 px | 216 views: 0 JS errors, 0 failed API calls, 0 page overflow; 14 wide tables scroll inside their card |
| Clean install | Canonical's Ubuntu 22.04.5 server root filesystem in a bubblewrap sandbox (no file of the dev VM visible, no `python3-venv` at first): the commands of docs/INSTALLATION.md | installed in 23 s as a normal user; started on 127.0.0.1:18710; first admin; 23 read APIs 200; wrong password 401; foreign Host 421; admin kept after a restart; `setup-privileged.sh` installed packages, helper and a sudo rule accepted by `visudo -c`, and stopped at the test unit because the sandbox has no systemd |
| Service, update, rollback | published `lac-1.1.0.tar.gz` on port 8000 → `LAC_PORT=18798 ./run.sh update 1.2.0` in an isolated unit and data folder | admin kept, login on the new version, restart, automatic restart after `kill -9`, rollback to 1.1.0 and login |
| Dependencies | `pip-audit` on the installed environments | web environment: none known. `ansible-core` 2.17.14: CVE-2026-11332 (`ansible-galaxy role install`), no fixed 2.17 release; LAC never runs `ansible-galaxy` |
| Secrets in the published commits | pattern scan of `origin/main..HEAD` | none found |

Found and fixed during this verification: the Settings page stayed in memory after every visit; a JavaScript error when the address changed
before the first screen was ready.

**Not verified:** a physical or fresh virtual machine from start to finish, start at boot after a real reboot; a real second machine
(the remote node suites were not rerun, no registered test node here); the security areas as a whole (the Trust Center shows "code changed
since the assessment"); the tab-by-tab 1440 px and the 390 px audit after the optimisation; Firefox, Safari and a screen reader; time
over a real WAN.


## Academy node performance changes, first round (2026-12-17, on top of tag v1.2.0; included in v1.2.1)

The unit-file part of this round (one shared full list, old answer shown while refreshing) was replaced before the release; see "v1.2.1 release" below.

Environment: Ubuntu 22.04.5 Desktop VM, AMD Ryzen 5 3600 4 vCPU / 8 GB, systemd 249, root helper `81904d4cf0c30f15` (**unchanged**: only `lac/web` and tests were edited, `core_version()` is the same).
What changed and the before/after numbers: [docs/PERFORMANCE.md](docs/PERFORMANCE.md) section 8. Measured on throwaway instances (other port, temporary data folder); the running service's data was not touched.

| What | How | Result |
|---|---|---|
| Automated tests | `pytest` over all of `tests/` (separate venv, the service's `.venv` untouched) | 537 collected: 532 passed, 5 skipped, 0 failed (new: unit-file cache merge/join/stale-while-revalidate/failed-refresh, apt cache invalidation, `core_version` memo, side-by-side reads) |
| Translations, design package | `check_i18n.py`, `build_design_package.py --check` | 0 missing, in sync |
| Same answers as before | 14 read endpoints, frozen v1.2.0 copy vs new code on this machine, field by field | identical, except the clock (`time.show.TimeUSec`) and instance-specific fields of `/api/discovery`; `/api/infra/relations` data-source list is identical in content and order |
| GUI equals CLI | `systemctl list-unit-files`/`list-units`, timers, `apt list --upgradable`, `getent passwd/group`, hostname/os-release, `/proc/meminfo` against the API (cold and cached) | all equal (230 services, 16 timers, 49 users, 76 groups); root reads (firewall, ports, logins, infra, relations) work through the installed helper |
| Cache invalidation | unit tests with temporary directories (add, remove, rewrite, enable, disable, mask, drop-in; install, `apt update`, source, pin) | each change makes the next request read again. **Not exercised on the live system:** changing real units/packages needs root and the work order forbids creating or removing real services for tests |
| Six design modes | `ui_audit.py --interact`, light, dark, ember, ember-dark, orbit, orbit-dark at 820 px, 46 views each | 276 views: 0 JS errors, 0 failed API calls, 0 page overflow (42 views have a wide table that scrolls inside its card) |
| Long run | 640 requests (16 endpoints × 40 rounds) on old and new code | 0 errors; server RSS 72.8→73.5 MB (old), 75.3→75.5 MB (new); threads and file descriptors constant |
| Service after the change | `systemctl --user restart lac.service` | active, no restart loop, no errors in the journal, `./run.sh status`: DB integrity ok, admin kept, helper usable and current; DB tables, audit rows, SSH and ansible files equal to the backup taken before the change |

**Not verified:** logging in to the running service itself (the admin password is not known to the tooling; the same code ran on the throwaway instance with the same helper); the cache behaviour after a real unit or package change; Firefox (the node's browser) — measurements used headless Chromium with software rendering; the other 36 pages at 1440 px/390 px and the remote-server suites (no registered server on this node); the security areas (the Trust Center shows "code changed since the assessment", as for every change under `lac/`).


## v1.2.1 release (2026-12-17)

Cause, design and before/after numbers: [docs/PERFORMANCE.md](docs/PERFORMANCE.md) section 8.6. Root helper `81904d4cf0c30f15`, **unchanged** from v1.2.0.

**Isolated systemd.** Nothing that starts, stops or changes a unit ran on the academy services. The tests ran in user, PID, mount, network and cgroup namespaces
(bubblewrap) with a real systemd 249 as PID 1, copies of this node's unit files, only `lac-test-*` and the test's own units changed, and the installed root helper.
Two things differ from a real installation: `sudo` does not work in a user namespace, so the helper was started directly with `SUDO_USER` set, and the web
server's refusal to run as uid 0 was stubbed (uid 0 there is the normal test account).

| What | How | Result |
|---|---|---|
| Service actions through API, helper and systemd | start, restart (new PID), stop, enable, enable again (`no_change`), disable while running, mask, mask while running, start of a masked unit (refused), unmask, start again; after each one the API is compared with `systemctl is-active` / `is-enabled` | all correct |
| Failures | failing start, a service killed with SIGSEGV outside LAC, `reset-failed` | shown as `failed` / reset, as systemd does |
| Changes made outside LAC | 14 kinds: enable, start, `disable --now`, mask, unmask, `--runtime`, `--no-reload`, link removed / made by hand, `[Install]` removed with the same mtime, unit added, drop-in added, unit removed | the first answer afterwards is right or `pending`, never the old value; the complete answer equals `systemctl` |
| 25 quick external enable/disable flips, read right after each | API against the command just run | 0 wrong |
| Timers | list, enable and start, disable and stop, unit added outside LAC | equal to `systemctl` |
| Total, 4 cores | | 47 of 47 |
| Total, slow machine (one core shared with two busy loops) | same run, on the code before the last change (one look at the files per request instead of two) | 47 of 47 |
| Services page in a real browser (Chromium 1440 px; Ember, Orbit, Classic) | list visible while boot settings are read, "reading…", no enable/disable offered meanwhile, value filled in, external start and enable appear by themselves (7.6 to 11.7 s), detail drawer, stop from the page, no polling after leaving, no JS error, no failed API call | 27 of 27 |

**Real academy node, read-only**

| What | Result |
|---|---|
| API against `systemctl list-unit-files` / `list-units` | 230 boot settings, 137 running states, 16 timers: all equal |
| Changes of the unit files while idle | 0 in 150 s, so the remembered answer stays valid |
| `ui_audit.py --interact` on Services, Scheduler, Logs, Packages, Topology, Dashboard and the interaction views, six design modes at 1440, 820 and 390 px (code before the last change) | 126 views: 0 JS errors, 0 failed API calls, 0 page overflow; 5 views have a wide table that scrolls inside its card |
| `pytest` over all of `tests/` | 540 passed, 5 skipped, 0 failed |
| `check_i18n.py`, `build_design_package.py --check` | 0 missing, in sync |

**Not verified:** logging in to the running service itself (its admin password is not known to the tooling); service actions on a registered remote server (no registered node here; the remote read path is covered by
the tests against a local sshd); Firefox; systemd versions other than 249; a fresh installation of v1.2.1 (installer and dependencies are those of v1.2.0). The security areas were not assessed again:
the Trust Center shows "code changed since the assessment".

### After publishing (2026-12-17)

This section and the document fixes of the same commit were written after the tag: they are on `main`, not in the v1.2.1 release files.

| What | Result |
|---|---|
| Tag and branch | `v1.2.1` is commit `bd74b87`; `main` was moved to it by a fast-forward push; tag and release v1.2.0 unchanged |
| Release files downloaded without signing in | `sha256sum -c` OK (`737e68b9e2ec95a15c709e870e2ea44f8ae8d55bc85364203bf0b2faf8d3721f`), same bytes as built, content equal to the tag |
| Updater of v1.2.0 (`scripts/lacctl.py`) in a temporary folder | finds v1.2.1 by number and as the latest release, downloads, checks and unpacks it. **Not run:** the rest of the update (installation, service switch, rollback) |

## v1.2.2 release (2026-12-23)

Security update. `lac/core` changed: the root helper must be reinstalled. Environment: a **container with Ubuntu 24.04, Python 3.12, no systemd and no browser**, packages of `requirements.txt` and
`requirements-dev.txt`, ansible-core 2.17.14, an ordinary account and the root helper installed from the tested code. This is not the supported Ubuntu 22.04.

| What | v1.2.1 | v1.2.2 |
|---|---|---|
| `pytest` over all of `tests/` | 545: 540 passed, **5 failed** | 629: 623 passed, **the same 5 failed**, 1 skipped |
| New regression tests (84) on that code | 58 failed, 26 passed | 84 passed (the one skipped above was run with a real MariaDB 10.11) |
| `verify_privileged.py`, sections users, firewall, acl | 52 passed, 0 failed | 52 passed, 0 failed |
| `verify_privileged.py`, section storage | 13 passed, 9 failed | 13 passed, the same 9 failed (`parted` and real block devices missing) |
| `check_i18n.py`, `build_design_package.py --check` | 0 missing, in sync | 0 missing, in sync |

**The 5 failures are not counted as passed.** They are the same before and after and come from this container:

- `test_discovery.py::test_api_local_has_manager_and_node`, `test_editor.py::test_service_check_is_offered_only_where_it_parses_the_file`, `test_fleet.py::test_fleet_over_real_ssh`,
  `test_remote.py::test_remote_flow_over_real_ssh`: no systemd.
- `test_archive.py::test_create_and_roundtrip[zip]`: the `zip` of Ubuntu 24.04 stores the Korean file name without the UTF-8 mark.

Also run with real programs, before and after the fixes: the host key case with two real sshd and a proxy between them; the UFW case with ufw 0.36.2 through the installed helper (firewall not switched on);
MariaDB grants on a real server; GPG folder encryption, backup, ZIP, checksum list, permission change and swap file over real SSH and Ansible to a local sshd.

**NOT RUN:** Ubuntu 22.04, a browser (`e2e_*.py`, `ui_audit.py`), service actions on a real systemd, a firewall that is switched on, RAID, LVM, LUKS and quotas, a zone change on a real bind server,
a new installation and the update 1.2.1 → 1.2.2. The security areas were not assessed again: the Trust Center shows "code changed since the assessment". The list to work through: [docs/TO_VERIFY.md](docs/TO_VERIFY.md).

## v1.2.3 release (2026-12-23)

Upgrade instructions only: `install.sh`, the guides, two new tests and one extended test. `lac/`, the helper, `run.sh`, `scripts/` and the dependencies are those of v1.2.2.
Environment: Ubuntu 24.04 with systemd, Python 3.12, ansible-core 2.17.14, an ordinary account **without** the root helper and without passwordless sudo, a separate home folder. This is not the supported Ubuntu 22.04.

| What | v1.2.2 | v1.2.3 |
|---|---|---|
| `pytest` over all of `tests/` | 629: 620 passed, **6 failed**, 3 skipped | 631: 622 passed, **the same 6 failed**, 3 skipped |
| The two of the 6 that need the real home folder, run with it | 2 passed | 2 passed |
| `tests/test_port.py` as changed in v1.2.3 | 4 failed, 9 passed | 13 passed |
| `check_i18n.py`, `build_design_package.py --check` | not run again | 0 missing, in sync |

**The failures are not counted as passed.** They are the same before and after, with the same messages:

- `test_input_guards.py::test_symlink_into_protected_path_is_denied`, the 4 cases for `/usr/local/libexec/lac/lac-helper`: the root helper is not installed on this computer, so the link points to nothing.
- `test_editor.py::test_remote_read_and_ansible_save_over_real_ssh`, `test_remote_save_prunes_old_backups_of_that_file_only`: the SSH login writes to the account's real home, the test looked in the separate one.

These are not the 5 failures of the v1.2.2 record (a container without systemd); that record is unchanged.

Skipped: a throwaway MariaDB (1), Node with `tools/codemirror` installed (2).

What the installer test does: `install.sh` runs with a made-up `VERSION` (9.8.7) and existing data; the note must name 9.8.7 for v1.1.0 or older (with `LAC_PORT=18710`) and for v1.2.0 or newer, and no other version.

**NOT RUN, on purpose:** `./run.sh update`, `./install.sh --service`, `setup-privileged.sh`. **NOT RUN:** Ubuntu 22.04, a browser. The list: [docs/TO_VERIFY.md](docs/TO_VERIFY.md).

## v1.2.4 release (2026-12-23)

Security update. `lac/core` changed, so the root helper must be reinstalled. `run.sh`, `install.sh` and the dependencies are those of v1.2.3.
Two environments: **(C)** a container with Ubuntu 24.04, Python 3.12 and no systemd; **(V)** a virtual machine (QEMU, emulated processor) with the supported **Ubuntu 22.04.5**, systemd and Python 3.10.12, where the "managed server" is a second account of the same machine over SSH.

| What | Where | v1.2.3 | v1.2.4 |
|---|---|---|---|
| `tests/security/test_remote_gpg.py` (60), `test_output_limits.py` (46), `test_hostile_answers.py` (55), each test in a process of its own on v1.2.3 | C | **134 failed**, 27 passed (some fail only because what they call is new) | 161 passed |
| `pytest` over all of `tests/` | C | 631: 622 passed, **6 failed**, 3 skipped | 792: 783 passed, **the same 6 failed**, 3 skipped |
| `pytest` over all of `tests/` | V | not run | 792: 777 passed, **6 failed**, 9 skipped. The 6 were run again after their causes were removed: 6 passed (below) |
| `scripts/verify_gpg.py` | C and V | not run again | 18/18 |
| `scripts/verify_swap.py` | V | not run again | 23/23 |
| `check_i18n.py`, `build_design_package.py --check` | C | not run again | 0 missing, in sync |

**The 6 failures in C are not counted as passed.** They are the same before and after, with the same messages. `test_api_local_has_manager_and_node`, `test_service_check_is_offered_only_where_it_parses_the_file`, `test_fleet_over_real_ssh` and
`test_remote_flow_over_real_ssh` need systemd, `test_create_and_roundtrip[zip]` fails on the `zip` of Ubuntu 24.04, and `test_dns_and_dhcp_routes_over_real_ssh` expects a machine without BIND. All 6 passed in V.

**The 6 failures in V were others, and are not counted as passed in the run above.** What they were:

- `test_hostile_answers.py::test_many_accounts_and_groups` (2 cases) and `test_many_subnets_hosts_and_leases` (new in v1.2.4): stopped by the test's own limit of 10 seconds of processor time. The emulated processor is more than 30 times slower than the one the limit was chosen on. The limit is now 10 seconds times the measured slowness; on an ordinary computer it is still 10 seconds.
- `test_remote_gpg.py::test_swap_file_only_where_nobody_can_replace_it` (new in v1.2.4): the test used a folder below `/tmp`, where LAC refuses swap files for another reason. It now uses `/var/tmp`.
- `test_archive.py::test_create_and_roundtrip[tar.bz2]`: the program `bzip2` was not installed in this small system image. It passed after `apt-get install bzip2`.
- `test_perf_web.py::test_boot_settings_equal_systemd_on_this_machine[service]`: every SSH login makes a unit file in `/run/systemd/transient`, and the progress of the run was watched over SSH. LAC noticed the change and read again, as intended; the test expects one read. Repeated 4 times without logins: passed. The code is that of v1.2.3.

The first two were mistakes of the new tests, not of LAC. After the change the two test files passed in C (55 and 60), and the 6 tests passed in V.

Skipped in C: a throwaway MariaDB (1), Node with `tools/codemirror` installed (2). In V also: Node is not installed (5), and one test needs an account without passwordless sudo (1).

- **Same pages as before** (C): 68 read requests of the web API, once for the local computer and once for a server over SSH, on v1.2.3 and v1.2.4 with real nginx, Apache, BIND, dhcpd, NFS, Samba, cron and nftables configurations. Every difference was a clock, a load, a free size, a process or the version number.
- **Same parsers as before** (C): the rewritten parsers of nginx, Apache, dhcpd, BIND, exports, nftables, timers, cron and LAC blocks read about 40,000 generated texts in both versions. They differ only where v1.2.3 was wrong: a lease state taken from `next binding state` or `rewind binding state`, and the name of a LAC block that begins with an empty line.
- **Unusual answers** (C): each of the 63 read requests with 44 kinds of senseless answers of 100 KB and of 3 MB (2,772 runs each). On v1.2.3, 37 of the 100 KB runs were stopped after 4 seconds. On v1.2.4 none was stopped by the limit of 6 and 20 seconds; the slowest took 1.0 and 9 seconds on a busy computer. A senseless answer can still end in an error page (HTTP 500) for that one request.
- **Answers as large as allowed** (C): each of 62 read requests with well-formed answers that fill the limit. None used more than 500 MiB or 11 seconds of processor time, none asked more than 5,000 questions; 15 end in "Answer too large". On v1.2.3 the page of the kernel parameters alone used 6.5 GB with 190 files of 2 MB.
- **Large but healthy servers** (C): DNS with 8 zones of 40,000 records, 1,000 of 310 and 1,500 of 100, nginx with 1,900 sites, a folder with 150,000 files and one with 6,000 backups are shown. The first version of the page limit refused the DNS servers; the review found that.
- **Browser** (C, Chromium): login, dashboard of all servers, server list and encryption page with one server that never stops printing: shown as "Answer too large", no JavaScript error, the other servers unaffected. Run before the parsers were rewritten; the pages themselves did not change after that.
- **Independent review**: an AI reviewer that had not written the code read the changes and tried to break them, four times, each time after the fixes. Round 1: 17 findings, 16 fixed; one is how `tar` itself works and was left as it is. Round 2: 6 findings, all fixed. Round 3: 8 findings, all fixed; one was a must: a named pipe under the coming name of a backup in a shared folder received the backup. Round 4, only the fixes of round 3: 1 finding (a private backup folder below a folder that others can change), fixed. That last fix has a test and was not reviewed again.

Update on Ubuntu 22.04 (V), from the release archives, with a real root helper:

| Step | Result |
|---|---|
| v1.2.3 installed with `./install.sh --with-ansible --service`, then `./run.sh update` | 1.2.4 runs on the same port; administrator, 1 server and 42 audit entries kept; the command for the root helper is printed |
| v1.1.0 (port 8000), then `LAC_PORT=18710 ./run.sh update` | 1.2.4 runs on 18710; administrator and audit entry kept |
| Root action before the helper is reinstalled | refused with the reason (`permission_required`), both ways |
| Root actions after `sudo bash scripts/setup-privileged.sh` | restart a service, delete an account: done and verified, both ways |
| Rollback to v1.2.3 and to v1.1.0 | the old version runs again with its data. v1.1.0 stays on port 18710, its own `status` still asks port 8000 and says "not answering" |
| Restart of the machine (with `loginctl enable-linger`) | LAC started by itself and answered, the helper matches |
| Backup into an own folder, a folder of several accounts, and a folder below one | archives are private (`0600`) |
| Swap file in a folder everyone, or a group, can write to | refused |

The archive was built from the tree before the release commit and given with `--from`; the download from GitHub was not used. The helper belongs to one account per machine: with two LAC accounts on the test machine, the helper answered only the account that installed it last. This is how it was before.

**NOT RUN:** a second real machine as managed server, a browser on Ubuntu 22.04, the consoles with running services (`e2e_*.py`), `verify_privileged.py`, `verify_remote.py`. The 10 security areas were not assessed again. The list: [docs/TO_VERIFY.md](docs/TO_VERIFY.md).

## v1.3.0 release (2026-12-25)

Security review, the shared designs of HSF 1.3.0, and a new way back for firewall changes. `lac/core` changed, so the root helper must be reinstalled. The dependencies are those of v1.2.4; `install.sh` changed in its closing text only.
Three environments: **(C)** a container with Ubuntu 24.04 and no systemd, where the change was prepared; **(D)** the development VM, Ubuntu 22.04, Python 3.10, systemd, Chromium (Playwright), 2 processors; its own firewall and services were not touched; **(V)** a throw-away virtual machine (QEMU, emulated and slow) with **Ubuntu 22.04.5**, where the "managed server" is a second account of the same machine over SSH.

| What | Where | Result |
|---|---|---|
| `pytest` over all of `tests/`, once at the end | D | 1,518: **1,517 passed, 0 failed, 1 skipped** (needs a throw-away MariaDB). A run before it had 1 failure: a stand-in in `test_port.py` lacked what `serve` now uses; it was corrected and everything was run again |
| Update from v1.2.4 with an administrator and a server, root helper reinstalled (N1), five open tabs (N2), the move from `localhost` (N4), stored designs (N6) | V, browser of D | PASS |
| First administrator in the browser with the set-up code, a wrong code refused (N3) | D | PASS |
| `scripts/ui_audit.py`: every page, five designs, light and dark, 1440, 1024 and 390 px wide (N5) | D | 1,640 views (920 at 1440 px with tabs, drawers and forms opened, 360 at 1024, 360 at 390): no overlap, no cut text, no sideways overflow of the page, no script error. 38 views have a table wider than its frame, which scrolls inside it. Looked at by eye as well: samples of all ten looks |
| First load and idle load against v1.2.4 (N7) | D | no difference beyond the scatter: page shown after 420 to 493 ms (v1.2.4: 450 to 491), browser 1.2 to 1.6 % and server 0.4 % of a processor when idle, as before; 21 to 27 KB more are loaded. Numbers: [docs/PERFORMANCE.md](docs/PERFORMANCE.md) §9 |
| UFW and nft: switch on, delete a rule, nobody answers; the rule files, the kernel's rules and the boot setting afterwards equal those before; rules changed elsewhere are not overwritten; a kept change stays (N8) | V, LAC's own machine | 19 of 19 |
| The same as a managed server through Ansible | V | 14 of 19, then 9 of 9 for the other five (below) |
| 280 random UFW rule sets and changes with the real `ufw`, sometimes with another change meanwhile: listing, files and kernel compared after the way back | D, isolated network namespace | the way back was right in all; in 1 run LAC called a deletion that worked "verification failed", as v1.2.4 does, and put the rule back |
| LAC killed with `SIGKILL` while an answer is awaited: started again by systemd; not started again by anybody | V | the firewall was off again after 146 s and 50 s, as before the change |
| LAC killed after it set the first timer on a server | V | the new LAC knew the change; the timer ended it after its 11 minutes |
| Network settings on a server: kept twice, then not answered (N9) | V, a dummy device | 8 of 8 |
| crontab, at, NFS and Samba shares (N10); mounts carry `nosuid,nodev` unless allowed (N11); the warning before `openssh-client` is removed (N12) | V | PASS |
| `check_i18n.py`, `check_designs.py`, `build_design_package.py --check` | D | 0 missing; contrast of 5 designs in light and dark OK; in sync |
| New tests of the corrections, run on the code before them | C and D | they fail there and pass now |
| `scripts/verify_privileged.py --only users`, `--only acl`, with the real helper | C | 29/29, 18/18 (before the last corrections) |

**The 6 tests that failed in C** pass in D. Their causes were found by changing one condition at a time: three need systemd, one expects a machine without BIND, one needs the locale `en_US.UTF-8` (not, as written before, another `zip`), and `test_remote_flow_over_real_ssh` was an outdated test that failed anywhere; it was corrected.

- **Runs that did not count.** N8 on the managed server first gave 14 of 19. Four of the five were the test's fault: it sent the next change without asking LAC how the last one had ended, which the page does every second, and LAC refuses a second change until then. The fifth counted the entry that systemd keeps of a restore which had refused on purpose. The five were run again with a test that waits like the page. N9 first failed because NetworkManager of the server image manages no such device.
- **Independent review.** AI reviewers that had not written the code read the change and tried to break it, five rounds in all after the correction of the last defects. The second, third and fourth found defects in the way back of firewall rules; the way of doing it was then replaced. The fifth read only that and found nothing that blocks a release and six small points; four were corrected, each with a test.
- **Size of the first load**: [docs/DESIGNS.md](docs/DESIGNS.md) §5.

**NOT RUN:** a physical server; a managed server that is another computer; a server that restarts while its way back waits; Firefox and other browsers; `e2e_*.py`; `verify_remote.py`; the other areas of `verify_privileged.py`; Tomcat; a USB disk. The 10 security areas were not assessed again. The list: [docs/TO_VERIFY.md](docs/TO_VERIFY.md).

## v1.3.1 release (2026-12-26)

Only the mascot changed: pictures, the CSS rules that cut or framed it, its addresses in `index.html`, `app.js` and `shell.js`, documents and the pictures of the README. `lac/core`, the root helper, the dependencies and `install.sh` are those of v1.3.0, so only what can be affected was run.
Environment: a container with Ubuntu 22.04.5, systemd, Python 3.10, LAC installed as the user service of an ordinary account with the root helper; Chromium (Playwright) on the machine around it.

| What | Result |
|---|---|
| Sign-in page and dashboard in five designs, light and dark, 1440 and 390 px wide (40 views), looked at by eye | the picture of the home page card everywhere, whole and round; no script error, no answer of 400 or more |
| Menu, topology, SSH console, editor with its save preview, Security & Trust in the browser (the pictures of the README) | no script error |
| `test_designs`, `test_design_package`, `test_design_dom` (with jsdom), `test_js_syntax`, `test_perf_web`, `test_port`, `test_web_port`, `test_lacctl`, `security/test_ui_scripts` | **163 passed.** In the first run 9 failed because the container's Node did not start, and 1 because the installation guide still named v1.3.0; both were corrected and those tests run again. After the picture was changed once more, all were run again: 162 passed, and `test_boot_settings_equal_systemd_on_this_machine[service]` failed because another group of tests ran beside it and changed the unit files it counts; its file alone: 54 of 54 |
| `check_i18n.py`, `check_designs.py`, `build_design_package.py --check` | PASS |
| `./run.sh status` with the root helper installed | `'current': True`; the helper's version is the one of v1.3.0 (`0351121e00bf4ee3`) |

Before the release, on the Ubuntu 22.04 development VM (tests, Chromium) and in a disposable Ubuntu 22.04.5 virtual machine with the public v1.3.0, an administrator and the root helper:

| What | Result |
|---|---|
| `pytest` over all of `tests/` (commit `754c292`) | 1,466 passed, **0 failed**, 52 skipped. 51 of the skipped need Node parts that were missing (`jsdom` for `test_design_dom`, `tools/codemirror` for `test_syntax`); they were fetched and those files run separately: all passed. The last one needs a throw-away MariaDB |
| `check_i18n.py`, `check_designs.py`, `build_design_package.py --check` | PASS |
| `./run.sh update 1.3.1 --from DIR` from v1.3.0 with the unpublished package, then `./run.sh status` | updated, administrator kept, **`'current': True` without installing the helper again**; the helper's file is the one installed with v1.3.0 (same time and checksum) |
| Sign-in page and dashboard of that updated LAC: five designs, light and dark, 1440 and 390 px (40 views) | the new picture everywhere, loaded and round; no script error, no sideways overflow. Three of them looked at by eye |

The update straight from GitHub and a new installation of the public files are done after publishing; the results are in the release text.

**NOT RUN:** Firefox and other browsers; the tab icon by eye in a browser with a real window; another computer as a managed server. The 10 security areas were not assessed again.
