# Troubleshooting

## Usage
- **"권한 필요 / Permission required" everywhere** — the root helper is not installed or the sudo rule is missing:
  `sudo bash scripts/setup-privileged.sh`, then `./run.sh status`.
- **"Helper outdated"** — the core code changed after installing the helper; re-run the setup script.
- **Forgot the LAC password** — in the LAC folder on the server: `./run.sh set-admin admin`.
- **The first set-up asks for a code** — in the LAC folder on the server: `./run.sh setup-code` (`./run.sh start` and `status` show it
  too). Only the account that installed LAC can read it, so nobody else on the machine can become the administrator first.
- **Locked out after failed logins** — wait 5 minutes (5 failures / 15 min).
- **"다른 계정의 프로그램이 쓰고 있습니다" (another account holds the port)** — what answers on the port is not LAC: do not sign in there. Find out what
  it is with that account's owner, or run LAC on another port: `LAC_PORT=18720 ./run.sh start`.
- **"Too many sign-ins at this moment"** — only a few passwords are checked at the same time; try again after some seconds.
- **The page says "Server unreachable" right after an update** — the tab still runs the page of the older version: load it anew (F5; Ctrl+Shift+R if
  that is not enough).
- **Signed out after an update, a restart or a restore** — by design: sessions do not outlive the process that made them.
- **"host not allowed" (421)** — open LAC as `http://127.0.0.1:18710`. `http://localhost:18710` only leads there and takes the
  chosen design, brightness and language along; sign in at the address with the numbers (other Host headers are rejected against DNS rebinding). From another PC use an SSH tunnel with **the same port on both
  sides**: `ssh -N -L 18710:127.0.0.1:18710 USER@HOST`. With another local port (`-L 9000:127.0.0.1:18710`) the browser sends
  `Host: 127.0.0.1:9000`, which is refused with 421.
- **A network/firewall change reverted itself** — that's the auto-rollback: click *Keep changes* within the countdown.

- **Remote server: "Host key not trusted"** — open Servers → *Host key*, compare the fingerprint with
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` run on the server's own console, then trust it.
- **Remote server: "Host key CHANGED"** — LAC refuses to connect. If the server was really reinstalled, re-scan and
  trust the new key; otherwise treat it as a possible man-in-the-middle.
- **Remote server: "Key rejected"** — install LAC's public key for the configured account from the local Web Terminal:
  `ssh-copy-id -i ~/.local/share/lac/ssh/id_ed25519.pub -p PORT USER@HOST` (the server asks that password once).
- **Remote change → "permission required … no passwordless sudo"** — Ansible `--become` needs `sudo` without a password
  for that account on the target (prefer a dedicated account). Nothing was changed. Read-only pages still work.
- **"not available for remote servers yet"** — that page reads local-only data; switch the target back to this server
  (sidebar server card) or use a remote-capable page (Dashboard, Services, Logs, Packages, Terminal).
- **"Ansible not installed"** — `./install.sh --with-ansible` (creates `.venv-ansible`; set `LAC_ANSIBLE` for another path).

## Install / service / update (v1.0.1)
| Symptom | Cause → fix |
|---|---|
| `공식 지원 환경은 Ubuntu 22.04 LTS (x86_64)` and install stops | other OS/arch is unverified. Use Ubuntu 22.04 x86_64, or `--unsupported-os` at your own risk (not supported) |
| `설치 실패 (line N)` during pip | no PyPI/HTTPS access or proxy. Fix network, re-run the same `./install.sh` (data/config untouched) |
| `./run.sh start` → `NOT answering` | `./run.sh logs -n 50`. Usual: port in use by a foreground `./run.sh` (stop it) or another program (`{"port": N}` in `~/.config/lac/config.json`) |
| `systemctl --user` fails: `Failed to connect to bus` | no user session (e.g. `su` / plain sudo shell). Log in as the LAC user over SSH or the desktop; for boot start run `sudo loginctl enable-linger $USER` |
| service stops after logout | linger off → `sudo loginctl enable-linger $USER` |
| `SHA-256 mismatch … not installed` | download corrupted or tampered: delete `~/.cache/lac/releases/X.Y.Z` and retry; never install a mismatching file |
| `… already exists — remove it first` on update | a previous attempt left `../lac-X.Y.Z`: inspect, delete it, retry |
| update says `rolled back` | new version did not answer or data counts changed; previous version and pre-update DB are back. Check `../lac-X.Y.Z` with `./run.sh logs` |
| update from v1.1.0 or older: `NOT answering on http://127.0.0.1:8000`, then `rolled back` | the default port moved to 18710 and the old updater still checks 8000. Delete `../lac-X.Y.Z` and run `LAC_PORT=18710 ./run.sh update` ([UPGRADE.md](docs/UPGRADE.md)) |
| after upgrading nothing answers on 8000 / through the tunnel / Tailscale | the new address is `http://127.0.0.1:18710`: change the SSH tunnel, bookmarks and `tailscale serve` |
| `port` in `config.json` has no effect | the unit carries `Environment=LAC_PORT=…` (written by an update run with `LAC_PORT`), which wins. `./run.sh service install && ./run.sh restart` without `LAC_PORT` rewrites the unit |
| after update: `권한 필요`, helper `current: False` | helper core changed: `sudo bash <new folder>/scripts/setup-privileged.sh` (root actions are refused until then) |
| restore an older DB | `./run.sh restore ~/.local/share/lac/backups/<dir>` (current state is saved as `before-restore` first) |
| remote server: `host key changed` / connection blocked | server reinstalled or MITM. Compare the fingerprint on the server console, then re-trust on the Servers page; never disable checking |
| remote server: `Permission denied (publickey)` | LAC key not in that account: run the `ssh-copy-id` line shown on the Servers page |

## [AI-PITFALL] entries (mistakes an AI agent is likely to make here)
- [AI-PITFALL] Filtering pytest output with `grep -E "passed|failed"` keeps source context lines that contain those words (e.g.
  `c["passed"]`) and drops the failing `>` / `E ` lines, so the wrong line gets recorded as the failure (O-4). Keep
  `^>|^E |^FAILED|py:[0-9]+` or the whole log.
- [AI-PITFALL] `zip -e` / `zip -P` create **ZipCrypto**, not AES. Use pyzipper (`WZ_AES`, 256-bit) and verify
  each member has `compress_type == 99` and the AE-x extra field 0x9901.
- [AI-PITFALL] `7z a -pPASSWORD` puts the password in argv → visible in `ps`. Use py7zr in-process.
- [AI-PITFALL] py7zr with header encryption raises `PasswordRequired` already on *open* without a password —
  treat that as "encrypted", not as an error. A wrong password with header encryption surfaces as an
  obscure `TypeError`/"Unknown field" — translate it to "wrong password or corrupted archive".
- [AI-PITFALL] gpg-agent caches symmetric passphrases: without `--no-symkey-cache` a "wrong passphrase"
  test can pass by accident. Always verify that decrypting with a wrong passphrase fails.
- [AI-PITFALL] Primary-group members are not listed in `/etc/group`; compute them from the passwd GID.
  `gpasswd -d user group` fails for a user's primary group — explain instead of failing silently.
- [AI-PITFALL] Ubuntu Desktop: netplan only renders to NetworkManager. Edit with `nmcli`, not by writing netplan YAML.
- [AI-PITFALL] Ubuntu 22.04 package for the `7z` CLI is `p7zip-full`.
- [AI-PITFALL] `df -T` and `df --output=…` are mutually exclusive (df exits with an error → empty disk list).
- [AI-PITFALL] `crontab -l -u SELF` fails for non-root users; use plain `crontab -l` for your own crontab.
- [AI-PITFALL] `sha256sum -c FILE.sha256` resolves the names inside relative to the *current directory*;
  run the check with `cwd` set to the archive's folder.
- [AI-PITFALL] Verification checks of privileged actions must run inside the helper when they read
  root-only data (`passwd -S`, `ufw status`), otherwise they "fail" for permission reasons.
- [AI-PITFALL] `pkill -f "lac serve"` from a shell whose own command line contains that text kills the shell itself.
- [AI-PITFALL] Never test firewall/network changes on `ens32`, the default route or outbound rules of the
  dev VM; use `lac-test-dummy0` and port 9999 — and never *enable* UFW on a remote VM without an SSH allow rule.
- [AI-PITFALL] `sudo -n` without a configured rule fails: don't try to bypass it. Collect root steps in
  `scripts/setup-privileged.sh` for the user to run once.

## Development
- No system git/pip at first: git was unpacked user-locally (`~/.local/bin/git`), venv created with
  `--without-pip` + get-pip.py (`install.sh` handles this).
- Port 18710 busy: `ss -ltnp 'sport = :18710'`; stop the old server.
- [AI-PITFALL] `ssh -o ControlPath=…` fails with "ControlPath too long" when the path is ≥ 108 bytes (unix socket
  limit) — deep data dirs (pytest tmp, Docker volumes) hit it. Keep sockets in `$XDG_RUNTIME_DIR/lac-ssh` or `/tmp/lac-ssh-UID`.
- [AI-PITFALL] Ansible ad-hoc `-a '{}'` (empty JSON args) fails with "has extra params" — omit `-a` when there are no args.
- [AI-PITFALL] `ansible <pattern>` with an unknown host exits **0** ("No hosts matched") — never treat rc 0 alone as
  success; LAC requires a parsed `host | SUCCESS/CHANGED =>` line.
- [AI-PITFALL] `ssh` exit 255 means the *connection* failed; don't let it read as "empty output" (e.g. "unit not found").
  `SSHExecutor` raises `RemoteError` for it.
- [AI-PITFALL] Remote servers may use a non-English locale (DB-01: ko_KR) — `stat %F`, `ls`, `ss` output gets translated and
  parsers break. SSHExecutor runs every command with `LC_ALL=C.UTF-8 LANG=C.UTF-8` like the local BASE_ENV; keep it.
- [AI-PITFALL] `ansible.builtin.command` prints `host | CHANGED | rc=0 >>` + raw output (no JSON), unlike `=> {json}` modules.
- [AI-PITFALL] The target's **sudo** messages are localized too (`sudo: 암호가 필요합니다`), and Ansible wraps them in
  `MODULE FAILURE` with the text in `module_stdout`. Don't match English "password"; a `sudo:` error on a `--become` step = no privilege.
- [AI-PITFALL] SSH/Ansible ControlMaster sessions (ControlPersist 60s) keep a process of the remote account alive, so
  `userdel` of an account LAC just logged in as fails ("currently used by process"). Kill that account's processes first.
- [AI-PITFALL] `pkill -f PATTERN` also matches the shell whose command line contains PATTERN; stop dev servers by PID.
- [AI-PITFALL] `ansible.builtin.command` with `stdin: ""` sends **no** stdin and leaves it open: `crontab -u USER -` then
  waits forever (found on DB-01: the last cron line deleted → empty crontab). An empty crontab is written as `crontab -r`;
  `command_step` asserts a non-empty stdin.
- [AI-PITFALL] Remote firewall/network changes can cut the manager's SSH (DB-01: `ufw --force enable` with default deny
  and no SSH rule → new SSH connections time out, so the verification after the change fails too). A manager-side
  timer could never send the revert; the restore must be armed on the target (`systemd-run --on-active`) before the
  change, and kept armed when the run reports a failure. Its time must not be the answer time: a change through Ansible took 123 s on a
  slow VM, longer than the 60 s, and the restore ran in the middle of it. The change itself starts the short timer when it is done.
- **"Not put back: the firewall rules were changed elsewhere meanwhile"** — another program or a terminal changed UFW while LAC waited for
  the answer. LAC overwrote nothing. Look at `sudo ufw status numbered` and correct the rules by hand.
- [AI-PITFALL] `"10.255.99.2" in ip_output` also matches the broadcast `10.255.99.255` — compare full `ADDR/PREFIX`.
- [AI-PITFALL] One `pkill -u USER; sleep 1` was not always enough on DB-01 (userdel still saw a process of that user):
  loop `pkill -KILL -u USER` until it finds nothing before `userdel`.
