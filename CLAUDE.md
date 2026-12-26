# CLAUDE.md — Linux Administration Center (LAC)

제품: LAC / 리눅스 서버 관리 웹 root 헬퍼 다중 서버 / Ubuntu 22.04, 로컬 웹, root 권한
현황: memory/STATUS.md

Guide for AI agents (Claude Code, Codex, …) working on this repository. `AGENTS.md` is a symlink to this file.
**The full original spec is `docs/REQUIREMENTS.md` — re-read it whenever something is unclear.**
**Follow-up scope (multi-server/Ansible, Tailscale, Docker) is `docs/REQUIREMENTS_PHASE4_6.md`.**
Phase 5 setup (Tailscale Serve, `allowed_hosts`): `docs/PHASE5_TAILSCALE.md`.
Performance: `docs/PERFORMANCE.md` (measured bottlenecks, caches and what invalidates them; §8 = academy node; §8.6 = why unit states are read outside PID 1, run vs boot state). Optimise in `lac/web`/`lac/static`; any edit in `lac/core` or the helper makes installed helpers outdated. Polling uses `visible.js` `every()`.
**Service consoles (next scope):** spec `docs/REQUIREMENTS_SERVICE_CONSOLES.md`, audit `docs/SERVICE_CONSOLES_AUDIT.md`,
plan `docs/SERVICE_CONSOLES_PLAN.md`; what is implemented and verified: `docs/SERVICE_CONSOLES.md`.
Console rules: a value that was not read is `None`/"unknown", never an empty list or 0; every data group names its source (config / loaded / runtime / probe / history); consoles add reads only — changes go through registry actions.
Shared design system for all HackNyang Admin Centers (tokens, brand split, components): `docs/DESIGN_SYSTEM.md` (`lac/static/hn/`) — never colour literals in `app.css`. The UI itself runs on the vendored HackNyang Shared Foundation 1.3.0 in `lac/static/hsf/` (tokens, frame): **never edit it**, a test compares every file with the release.
LAC screen designs (Ember, Classic, Arena, One screen from the foundation; Orbit is LAC's own): `docs/DESIGNS.md` — `theme.js` stores the choice, `shell.js` builds the two frames, `css/designs.css` styles components per design; `orbit.css` and `skin-*.css` are fetched on demand and must stay inside their design; views never judge states themselves.
Standalone portable copy: `packages/hacknyang-design-system/` is GENERATED (`python3 scripts/build_design_package.py`, `--check` in pytest) — edit `lac/static/hn/`, never the package.
**Security Assurance & Trust master directive: `docs/SECURITY_ASSURANCE.md`** (10 official areas; never mark an unrun check PASS).
Reports: `docs/SECURITY_ASSURANCE_REPORT.md` (internal — not in the public repository), `docs/SECURITY_AND_TRUST.md` (public); tools/scripts in `scripts/security/`.
Trust Center = `lac/web/assurance.py` + `pages/security.js`, data `docs/security-evidence/assurance.json` (+ `SHA256SUMS`); any change
to `lac/` makes it show "code changed since the assessment" until the affected checks are rerun and the evidence updated.

## Roadmap (fixed)
Phase 4 → Phase 5 → Phase 6 → Security Assurance & Trust, in order, without waiting for new instructions
(REQUIREMENTS_PHASE4_6.md §12). DB-01..03 are disposable LAC test VMs; never change dev-linux-01 (the manager) or the
Docker Administration Center / Mobile Forensics Center nodes. No GitHub push until told.

## Requirement priority
1. Protect the existing system and data (dev VM `dev-linux-01` network/SSH/LAC/helper/audit DB).
2. `docs/REQUIREMENTS_PHASE4_6.md` (Phase 4 multi-server via Ansible → Phase 5 Tailscale → Phase 6 Docker).
3. `docs/REQUIREMENTS.md` (original Standalone spec; kept unchanged as the record — its "no multi-server/VPN/Docker"
   applied to the initial Standalone build only).
4. This file, ARCHITECTURE.md and the verified implementation. 5. Plugin guidance.
Rules not explicitly changed by a higher document stay in force.

## Priority over plugin guidance (ponytail, ui-ux-pro-max, rtk)
1. `docs/REQUIREMENTS*.md` and this file take precedence over any plugin instructions (ponytail: lite level;
   ui-ux-pro-max: for new GUI such as servers/central dashboards, within `docs/DESIGN.md`).
2. The design rules in REQUIREMENTS §7 (single execution layer, Action registry, common result model,
   config/data separation) and the i18n + theme structure are requested architecture — not
   "unnecessary abstraction". Do not remove or collapse them.
3. Keep *chat replies and code* short. Do NOT shorten Markdown docs (docs/, *.md), the GUI-CLI
   explanations shown on screen, or final reports.
4. If compressed output of system verification commands (getent, id, stat, systemctl, …) makes a
   judgement ambiguous, re-check the raw output (`rtk bypass <cmd>`).

## What this is
A Web GUI (plus a Textual TUI) for administering one Ubuntu 22.04 Desktop machine, similar to Cockpit or
Windows Admin Center, with an educational focus: every action shows the planned command, the command
that actually ran, its output and exit code, and verification commands with their results.

## Run / test
```bash
./install.sh --with-tests          # venv + deps (no root)
./install.sh --with-ansible        # ansible-core 2.17 in .venv-ansible (remote servers, Phase 4)
./run.sh                           # http://127.0.0.1:18710 (bind 127.0.0.1 only)
./run.sh tui                       # Textual TUI
.venv/bin/python -m pytest -q tests
python3 scripts/check_i18n.py      # every t('key') must exist in ko+en
LAC_PASS=... .venv/bin/python scripts/screenshots.py OUTDIR [page…]   # NARROW=1 for 390px
LAC_PASS=... .venv/bin/python scripts/e2e_ui.py OUTDIR                # chmod + ZIP-AES via the browser
.venv/bin/python scripts/ui_audit.py OUTDIR [--interact]          # every page/tab/drawer/form, 5 viewports, throwaway instance
sudo bash scripts/setup-privileged.sh   # USER runs this once: helper + sudo rule + test unit
.venv/bin/python scripts/verify_remote.py DB-01   # real changes on a registered LAC test node (lac-test-* only, cleaned up)
```
Dev server for agents: `LAC_DATA_DIR=~/.local/share/lac-dev ./run.sh` (keeps the real admin setup untouched).
Git may be a user-local build: `export PATH=$HOME/.local/bin:$PATH`.

## Layout
```
lac/config.py              settings (env LAC_*, ~/.config/lac/config.json); data in ~/.local/share/lac
lac/core/                  STDLIB ONLY (root helper imports a root-owned copy of it)
  inventory.py             servers table (lac.db) + generated ssh/known_hosts, ansible/inventory.ini, ansible.cfg
  remote.py                SSHExecutor (same interface as LocalExecutor), ansible_step/outcome, connection test
  executor.py              the ONLY place that runs subprocesses / reads files (argv lists, never shell=True)
  registry.py              Action/Param/Step/Check/Guard + REGISTRY
  actions/*.py             one module per area; registering an action = preview + helper allow-list + audit + guide
  runner.py                validate → guards → precheck → plan → (local | helper) → verify → audit
  queries/*.py             read-only data for pages (accounts, system, files, ops)
  audit.py rollback.py guide.py cronexpr.py archive_api.py policy.py validators.py models.py
lac/helper/lac_helper.py   root helper (installed to /usr/local/libexec/lac/lac-helper by setup script)
lac/web/                   FastAPI app, auth (scrypt, sessions, CSRF, throttling), terminal (PTY↔WS)
lac/tui/app.py             Textual UI reusing the core
lac/static/                vanilla-JS ES modules SPA (no build step); vendor/xterm
lac/web/infra_api.py       /api/infra* reads (services and their consoles)
lac/static/js/svc/         service consoles (#/svc/<id>/<tab>): workspace + one module per service (docs/SERVICE_CONSOLES.md)
tests/                     pytest (core, archive, web, helper protocol)
```

## Non-negotiable rules (from the spec)
- Never run the web app as root. Root actions go only through the root-owned helper at
  `/usr/local/libexec/lac/lac-helper`, via the sudo rule `/etc/sudoers.d/lac-helper` (that helper only).
- Never register user-owned project files in sudoers/polkit. No `NOPASSWD:ALL`.
- The helper accepts only registry actions with `helper=True`, re-validates args, re-evaluates guards (deny is final).
- No `shell=True`. Commands are argv lists. Passwords/passphrases go via stdin/fd, never in argv
  (`runner.assert_no_secret_in_argv` enforces this). Secrets are never logged, audited, documented or committed.
- Routes never call subprocess/open() directly: use `lac.core.queries` / the executor / the runner.
- Every result uses the common `ActionResult` (status: success, failed, no_change, permission_required,
  unsupported, confirmation_required, invalid). Never show a command as executed if it wasn't.
  Internal-API steps are labelled as such; the educational CLI equivalent is shown separately.
- Guards: warn < confirm (checkbox) < retype (type the name) < deny. Use stronger levels only for the
  dangerous cases listed in the spec (system accounts, privileged groups, deleting data, network cut,
  firewall locking out management, formatting, critical files).
- Don't restrict features to demo names; use the `lac-test-` prefix for test objects, and clean them up.

## Remote servers (Phase 4)
- Target = header `X-LAC-Target` (`local` or server id; WS: `?target=`). `lac/web/app.py` REMOTE_OK lists the API paths
  that honour it (they must use `ex_for()` / `runner_for()`); every other path answers 409 for a remote target.
- Remote reads/validation/verification run through `SSHExecutor` on that server; remote changes only through
  `Action.remote` (Ansible module steps run on the manager). No remote plan → `unsupported`. Never fall back to local.
- Fleet Overview (`lac/web/fleet.py`, `docs/FLEET_OVERVIEW.md`): read-only summary of all servers; keep it out of `lac/core`
  (no helper), never show stale values as current. The selected target is pinned per tab (`api.js`).
- SSH: LAC key + LAC known_hosts only, StrictHostKeyChecking=yes, BatchMode; host keys are trusted only after the admin
  compares the fingerprint. No password auth, no TOFU. Remote privilege = passwordless sudo of that account (`--become`).
- Network/firewall remote plans exist only together with the on-target rollback (runner `_arm_step`: a
  `systemd-run --on-active` timer on the server, armed before the change; `COUNT` starts the short one at its end). Restore plans must be
  argv-only, no stdin. Scripts for servers use no named shell variables: Ansible would expand them.
- `command_step(stdin=…)` must never get an empty string: Ansible then sends no stdin and e.g. `crontab -` waits forever.
- Tests use a throwaway non-root sshd on 127.0.0.1 (tests/test_remote.py) — same host, not a real remote node.

## Don't cut off the dev VM
Never change the default route, DNS, `ens32` or outbound firewall for tests. Use dummy NM profiles
(`lac-test-dummy0`), UFW rules on test ports (e.g. 9999/tcp), and loop images for storage/LUKS.
Network/firewall actions have a `rollback` spec → auto-revert after N seconds unless confirmed.

## Adding an action (checklist)
1. `register(Action(id="area.verb", area=…, title=T(en, ko), params=[Param(…validate=…)], plan=…, verify=…,
   cli=…, guards=…, privileged=bool|callable, helper=True if root may run it, commands=[…]))`
2. Validators in `validators.py`; dangerous-case guards via `policy.py`.
3. Verification must observe the real system (getent, stat, systemctl is-active, nmcli, ufw status…).
4. UI: call `runAction({action, title, fields, fixed, values})` from a page — preview, guards, result rendering and audit link come for free.
5. Add i18n keys with `addStrings({...})` (both languages) and run `scripts/check_i18n.py`.
6. If the helper may run it, the user must re-run `setup-privileged.sh` (the helper checks `core_version`).
7. Remote support: add `remote=lambda a, ctx: [ansible_step(ctx, "ansible.builtin.MODULE", {...}, become=…)]`.
   Validators/guards/verify must read via `ctx.executor` (it is the SSHExecutor for a remote target); the
   educational CLI for remote runs is derived from the local `plan`. Add the page to `REMOTE_PAGES` (app.js) and its
   API paths to `REMOTE_OK` (app.py) only when every read on that page goes through `ex_for()`.

## UI conventions
`h('div.class', props, ...children)` hyperscript; `t('key')` i18n; light/dark via CSS variables
(`[data-theme=dark]`); pages export `render(root, ctx)` → `{refresh?, destroy?}`; reads return `_source`
(the commands used) shown as "Data source" chips.

## Pitfalls (see TROUBLESHOOTING.md [AI-PITFALL])
`zip -e` is ZipCrypto (use pyzipper AES, verify method 99); `7z -p` leaks into ps (use py7zr);
gpg needs `--no-symkey-cache` + verify a wrong passphrase fails; primary-group members are not in
/etc/group; netplan renders to NetworkManager on Desktop (use nmcli); `df -T` conflicts with `--output`.

## Docs
README (users), ARCHITECTURE, PROJECT_STATUS (status table), DEV_LOG, TROUBLESHOOTING, VERIFICATION, CHANGELOG (SemVer, tags vX.Y.Z),
docs/INSTRUCTOR_GUIDE.md, docs/CLASSROOM_FEEDBACK.md (classroom issues; `[긴급]` = security/data loss/access → fix first).
v1.0.0 = Stable Baseline: after it, do NOT start new development on your own — wait for the user's follow-up instructions.
Docs must not claim more than is implemented and verified.

## 발행 문 (HackNyang Dev Kit)

`memory/gate.sh` 는 버전 태그를 올리기 전에 세 줄 기록, 시험, 보안 점검이 있는지 묻는다([사용법](https://github.com/hacknyang-back/HackNyang-Dev-Kit)). 새로 받은 폴더에서는 한 번만 `git -c alias.gate='!sh memory/gate.sh' gate start` 를 실행한다.

1. `memory/LOG.md` 맨 위에 그 버전의 세 줄(정한 것, 덴 것, 다음 제품에게)을 쓰고 코드를 커밋한다.
2. `git gate test .venv/bin/python -m pytest -q` 와 `git gate review …` 를 실행한다. 시험 줄과 점검 줄은 이 명령만 적는다. 안 했으면 했다고 적지 않는다.
3. 커밋하고 태그를 `git push origin vX.Y.Z` 로 올린 뒤 릴리스를 만든다. `--no-verify` 로 건너뛰거나 `gh release create` 로 태그를 만들지 않는다.

안 고친 약점, 집과 VM 의 주소, 계정은 `memory/private/` 에만 적는다(Git 에 올라가지 않는다).
