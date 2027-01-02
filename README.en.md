# HackNyang LAC · Prompt

**Trace a service restart through logs and execution IDs.**

[Download v1.4.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.4.0)　·　Ubuntu　·　[한국어](README.md)

**Quick start**　Extract the archive, check the required privileges, run install.sh and verify with run.sh status.

Compare start times and responses in the nine lessons. Explain how a service can stay active while its process changes.

<p align="center"><img src="docs/screenshots/v1.4.0/academy.png" width="620" alt="HackNyang LAC · Prompt — Trace a service restart through logs and execution IDs."></p>

<details>
<summary><strong>Files and SHA-256</strong></summary>

#### [v1.4.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.4.0) · 2027-01-01 UTC

- [lac-1.4.0.tar.gz](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v1.4.0/lac-1.4.0.tar.gz)  
  SHA-256 `256a22c6a693f51aebb796c665a6712beb4b4b1f244fd56143008f8a290b60b3`

[SHA256SUMS](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v1.4.0/SHA256SUMS)

Before launch, compare your file’s SHA-256 with the matching value above.

</details>

<details>
<summary><strong>Test results, limitations and development history</strong></summary>

72 teaching checks and 1,522 operational checks passed with nginx and same-host SSH. Cross-host latency and student outcomes remain untested.

[Setup & usage](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/README.md) · [Tests](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/VERIFICATION.md) · [History](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/CHANGELOG.md) · [Roadmap & gaps](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/blob/90d3e4be37e0f03fa085b58a89450b90b26e73f40e975c58cd78d41e015002df/docs/education/ROADMAP.md)

</details>

---

> **Full guide and project history**

<div align="center">
  <img src="docs/brand/prompt.png" width="132" alt="Prompt, the cat of HackNyang LAC: at a desk with a laptop, green goggles showing &gt;_">
  <h1>HackNyang LAC</h1>
  <p><strong>Linux Administration Center</strong></p>
  <p>Manage real Linux servers from the browser, and see the <b>real command, result and system structure</b> behind every action.</p>
  <p>English · <a href="README.md">한국어</a></p>
  <p>
    <img src="https://img.shields.io/badge/version-1.4.0-3EC08A" alt="version 1.4.0">
    <img src="https://img.shields.io/badge/Ubuntu-22.04_LTS-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu 22.04 LTS">
    <img src="https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white" alt="Python 3.10">
    <img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache License 2.0">
  </p>
  <p><a href="#screens">Screens</a> · <a href="#how-it-works">How it works</a> · <a href="#install">Install</a> · <a href="#safety-and-security">Security</a> · <a href="#supported-environment-and-known-limits">Support & limits</a> · <a href="#documentation">Docs</a></p>
</div>

![LAC server dashboard, Ember design, dark: CPU, memory and disk usage, overall verdict, live charts, health checks and key services](docs/screenshots/v1.3.1/ember-en.webp)

## What is different

Like Cockpit or Windows Admin Center, LAC manages a server from the browser. The difference: **the screen tells the same facts as the terminal**.

| | |
|---|---|
| **Before a change** | The exact argv that will run is shown first. Dangerous actions need a checkbox, a retyped name, or are refused. |
| **After a change** | The command that really ran, its output and exit code, and the verification that re-read the system with `getent`, `stat`, `systemctl`, `ufw status`. |
| **While reading** | What a file says, what is running now and what could not be checked are kept apart. An unread value is "unknown", never 0 or "none". |

Change something in a terminal with `useradd`, `mdadm` or `systemctl` and LAC shows it on the next read. That is why it works in a classroom; LAC is not a simulator — it changes real servers.

## Prompt Academy lessons 01–09

**Both readings say active. What proves a new invocation?** In a signed-in session choose a lab server and open **Prompt Academy** from the navigation or service details. Match the unit, port and path to the lab. Capture the baseline, let the learner work in a separate terminal, then read again and freeze the comparison. Check boot ID, InvocationID, start time, workers, listeners and journal together. Only opt in to repeated loopback GETs on safe lab endpoints. The two samples cannot establish downtime, the actor or external reachability.

The bilingual view links services, storage, permissions, processes, interfaces, routes, name resolution, logs and a three-minute incident report. Projector mode enlarges the view and closes explanations. Keep the Korean [offline workbook and A4 sheets](docs/education/README.md) for practice. The browser retains anonymous quiz milestones. Notes disappear on leaving the lesson. See the [sample screen](docs/screenshots/v1.4.0/academy.png), [instructor guide](docs/education/CLASSROOM.md), [checks](docs/education/VERIFICATION.md) and [timings](docs/education/PERFORMANCE.md).

## Screens

Real pages of LAC v1.3.1 installed on Ubuntu 22.04 (a lab container named `lab-01`). The UI switches between Korean and English with one click; most screens below are in Korean. The feature screens show the Classic design.

### Five designs × light/dark

Not colour themes: **menu, header and dashboard layout differ.** Data, commands, permission checks and audit are the same code, so every design does the same. **Ember, Classic, Arena and One screen** are shared by the HackNyang products, **Orbit** is LAC's own. Switch with the palette button in the top bar; the open page and what you typed stay — [design guide (Korean)](docs/DESIGNS.md).

| | Light | Dark |
|---|---|---|
| **Ember (default)** — large figures and one verdict | ![Ember light dashboard](docs/screenshots/v1.3.1/ember.webp) | ![Ember dark dashboard](docs/screenshots/v1.3.1/ember-dark.webp) |
| **Classic** — a menu with names, and cards | ![Classic light dashboard](docs/screenshots/v1.3.1/classic.webp) | ![Classic dark dashboard](docs/screenshots/v1.3.1/classic-dark.webp) |
| **Arena** — looks like a game, for showing on a big screen | ![Arena light dashboard](docs/screenshots/v1.3.1/arena.webp) | ![Arena dark dashboard](docs/screenshots/v1.3.1/arena-dark.webp) |
| **One screen** — tight spacing, much without scrolling | ![One screen light dashboard](docs/screenshots/v1.3.1/dense.webp) | ![One screen dark dashboard](docs/screenshots/v1.3.1/dense-dark.webp) |
| **Orbit** — labelled menu, three columns, for moving between screens | ![Orbit light dashboard](docs/screenshots/v1.3.1/orbit.webp) | ![Orbit dark dashboard](docs/screenshots/v1.3.1/orbit-dark.webp) |

### v1.3.0 security review and shared designs

> **Update if you run v1.2.4 or older.** After `./run.sh update`, **reinstall the root helper** with the `setup-privileged.sh` command it prints, and **reload** open LAC tabs (F5). Scripts that call the web API must send the token for reading too — [what changes (Korean)](docs/UPGRADE.md).

- The code was reviewed in seven areas and every weakness that could be reproduced was fixed. What was wrong and how it was fixed: [lessons (Korean)](docs/SECURITY_LESSONS.md).
- Creating the first administrator asks for a set-up code. A page that is only left open is signed out after two hours.
- A firewall change that nobody confirms returns to the state from before. The next change waits until the last one is kept or undone.
- There are five designs now. Your choice stays; Classic has a new look.

### v1.2.4 security update

> **Update if you run v1.2.3 or older.** After `./run.sh update`, **reinstall the root helper** with the `setup-privileged.sh` command it prints; root actions are refused until then.

- GPG encryption and decryption on a managed server run as the SSH account, without root. The results belong to that account.
- The answers of managed servers have a size limit. Beyond it LAC stops reading and shows "Answer too large".
- A backup into a shared folder can no longer be swapped and read by another account while it is written.
- No swap file in a folder where other accounts can create files (`/tmp` and `/var/tmp` included). Details: [changelog (Korean)](CHANGELOG.md).

### v1.2.3 upgrade instructions fixed

- The installer and the guides told users of v1.1.0 or older to update to v1.2.0. The program and the root helper are those of v1.2.2.

### v1.2.2 security update

> **Update if you run v1.2.1 or older.** After `./run.sh update` (it installs the latest release), **reinstall the root helper** with the `setup-privileged.sh` command it prints; root actions are refused until then.

- 17 defects fixed (5 medium, 12 low). The medium ones: trusting SSH host keys nobody compared, root replacing files through a planted link, swap file permissions, the temporary tar of folder encryption, and the UFW auto-rollback. Full list: [changelog (Korean)](CHANGELOG.md).
- There are [steps to do after updating (Korean)](docs/UPGRADE.md), such as comparing host keys again and granting MariaDB privileges again.
- At the release, automated tests and the SSH/Ansible tests ran in an Ubuntu 24.04 container. What was checked on Ubuntu 22.04: [table in the installation guide (Korean)](docs/INSTALLATION.md#ubuntu-2204-에서-확인한-것).

### New in v1.2.1

- **The Services and Timers pages no longer stall the system.** On a server with many units, opening them first made every other `systemctl` command wait about 8 seconds too. On the academy node the first list went from 8.0 s to 0.19 s, and the longest wait of another command from 7.8 s to 0.04 s ([cause and measurements, Korean](docs/PERFORMANCE.md)).
- Running state and boot setting are shown apart, each with the time it was read; changes made in a terminal appear within about 10 seconds (local server).
- Updating from v1.2.0 does not need the root helper to be reinstalled.

### New in v1.2.0

- **Ember and Orbit designs** (above); the previous look stays as Classic.
- **Default port 8000 → 18710.** Read the [upgrade guide](docs/UPGRADE.md) before updating from v1.1.0 or older.
- **Lighter**, measured before and after on the same VM (4 vCPU / 8 GB): touring 16 pages 3.95 s → 2.24 s, reopening transfers about 137 KB → 10 KB, browser CPU with the Classic dashboard left open 4.7 % → 1.3 %. Method and what did not improve: [performance report (Korean)](docs/PERFORMANCE.md).
- Fixed a leak that kept the Settings page in memory after every visit. Full list: [changelog](CHANGELOG.md).

### Before saving: diff, the call that will run, the CLI equivalent, the verification

![Save preview of a config file: diff, internal API call, educational CLI equivalent and verification commands](docs/screenshots/v1.3.1/save.webp)

### Ten service consoles

SSH/SFTP · DNS · DHCP · time sync · NFS · Samba · Nginx · Apache · Tomcat · MariaDB. Effective configuration, runtime state and logs are separated, and each service is drawn as a structure. **The line style is the evidence**: solid = observed now, dashed = derived from configuration or records, `?` = could not check, `×` = observed that nothing is there.

![SSH/SFTP console: the login path from client to sshd, allowed authentication methods and session](docs/screenshots/v1.3.1/ssh.webp)

### Live topology

package → unit → PID → LISTEN port → configuration, read on that server, plus open connections between services, reverse-proxy targets, time sources and SSH logins. LISTEN is not reachability, and is not drawn as such.

![Live topology: the LAC manager, OpenSSH, time sync and Nginx with their units, PIDs, ports and config files](docs/screenshots/v1.3.1/topology.webp)

### Configuration editor

Syntax highlighting for Apache, Nginx, sshd, systemd units, INI, named/dhcpd, DNS zones, YAML, JSON and shell. Saves check for version conflicts, back up, replace atomically and read back — and never reload a service by themselves.

![Editing an nginx site file with syntax highlighting next to the file explorer](docs/screenshots/v1.3.1/editor.webp)

## What you can manage

- **Accounts and permissions** — users, groups, sudo, SSH keys, chmod/chown/ACL, special bits
- **Network and firewall** — nmcli profiles, UFW → iptables → nftables, **automatic rollback** unless confirmed
- **System** — processes and ports, systemd units, journalctl, apt, cron/at/timers, kernel parameters
- **Storage and data** — partitions, RAID, LVM, fstab, swap, quota, LUKS/GPG, AES-256 archives, backup/restore, integrity
- **Several servers** — SSH for reads and verification, Ansible for changes, fleet overview. Nothing to install on the managed server
- **Records and learning** — audit history, command guide, web terminal, Korean/English, light/dark, Textual TUI

## How it works

```mermaid
flowchart LR
    CLI["Terminal (CLI)"] -->|"direct change"| OS
    UI["Web console · TUI<br/>normal user"] -->|"127.0.0.1 · session · CSRF"| RUN["Runner<br/>validate → guards → plan → run → verify → audit"]
    RUN -->|"unprivileged"| OS["Real Ubuntu 22.04<br/>getent · stat · systemctl · nmcli · ufw · lsblk"]
    RUN -->|"registered root actions only"| HELPER["root-owned helper<br/>re-checks arguments and guards"] --> OS
    RUN -->|"SSH reads / Ansible changes"| NODE["Remote Linux server<br/>nothing to install"]
    OS -->|"read again"| UI
```

GUI and CLI read and change **the same Linux**. LAC does not trust a copy of the state of its own, and every page lists the commands it read from. Design details: [ARCHITECTURE.md](ARCHITECTURE.md).

## Development journey

LAC began on 2026-12-04 with one brief: manage a real Linux system from the browser while showing which command each action is. This is the path as the records have it; numbers are **results at that time**.

| When | Work | Result then |
|---|---|---|
| **12-04** first standalone build | 18 management areas, GUI↔CLI link, action registry, root-owned helper, Web, TUI, terminal | 74 actions; privileged runs 28/28 + 9/9 |
| **12-07** deployment review, first publication | install and recovery hardening, development sudo option removed | install from a separate clone; first GitHub commit |
| **12-09** Phase 4 · central management | SSH reads and checks, Ansible changes, host-key trust, rollback running on the target | 82/82 on a remote node; a server that lost SSH restored itself |
| **12-09** Phase 5 · remote access | Tailscale Serve over HTTPS | login confirmed on a real phone |
| Phase 6 · Docker | planned only | **not implemented** |
| **12-09–10** operations areas | RAID, LVM, quota, ACL, NFS, Samba, DNS, DHCP, NTP, web, database, backup, partitions, swap, timers and more | each changed on the remote node and read back |
| **12-11** security assessment · **v1.0.1** | 10 areas, 7 findings fixed, install/update/rollback | [v1.0.1](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.0.1) |
| **12-12–13** **v1.1.0** | configuration editor, explorer, live topology, fleet overview, 10 service consoles, product audit, real-node verification, relation diagrams | 930 checks on the remote node (code before the relation diagrams); [v1.1.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.1.0) |
| **12-16–17** **v1.2.0** | Ember and Orbit designs, default port 18710, efficiency work measured before and after, Settings page leak fixed | [performance report](docs/PERFORMANCE.md), [v1.2.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.0) |
| **12-17** **v1.2.1** | systemd bottleneck fixed (service and timer reads), running state apart from boot setting, second round of efficiency work | isolated real systemd 47/47, browser 27/27, [v1.2.1](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.1) |
| **12-23** **v1.2.2** | security update: 17 defects fixed, root helper must be reinstalled | 629 automated tests ([results and limits](VERIFICATION.md)), 22.04 VM not checked at the release, [v1.2.2](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.2) |
| **12-23** **v1.2.3** | upgrade instructions of the installer and the guides fixed | [v1.2.3](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.3) |
| **12-23** **v1.2.4** | security update: GPG on managed servers without root, bounded output of servers, root helper must be reinstalled | [verification record](VERIFICATION.md), [v1.2.4](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.2.4) |
| **12-25** **v1.3.0** | security review of seven areas, four shared designs next to Orbit, root helper must be reinstalled | [verification record](VERIFICATION.md), [v1.3.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.3.0) |
| **12-26** **v1.3.1** | the mascot is the same cat as on the home page; nothing else changed | [verification record](VERIFICATION.md), [v1.3.1](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.3.1) |
| **01-02** **v1.4.0** | Live lessons, external edits and conflict comparison, nine individual checks | [verification](docs/education/VERIFICATION.md) |

**Next**: fixes from the classroom (ongoing), then [use on two real Ubuntu 22.04 machines with real services](docs/TO_VERIFY.md) (planned for February and March 2027), then a new assessment of the 10 security areas, then Phase 6 Docker (planned only). See the [roadmap (Korean)](docs/DEVELOPMENT_JOURNEY.md#11-로드맵-2026-12-26).

Goals, implementation, problems solved, verification and sources for each stage: **[development history](docs/DEVELOPMENT_JOURNEY.md)** (Korean). In the original records the early roadmap has Phases 4, 5 and 6 only; no Phases 1–3 or 7–10 were made up.

## Install

Supported: **Ubuntu 22.04 LTS (x86_64)**, a normal account with sudo.

The current release is **[v1.4.0](https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/tag/v1.4.0)**. On a new Ubuntu, run this from top to bottom.

```bash
# 1. base packages
sudo apt update && sudo apt install -y wget python3-venv openssh-client

# 2. download and check ("lac-1.4.0.tar.gz: OK")
mkdir -p ~/lac && cd ~/lac
V=1.4.0
wget https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v$V/lac-$V.tar.gz
wget https://github.com/hacknyang-back/Linux-Administration-Center-LAC/releases/download/v$V/SHA256SUMS
sha256sum -c SHA256SUMS && tar xzf lac-$V.tar.gz && cd lac-$V

# 3. install and start in the background (as your user; drop --with-ansible if you manage this machine only)
./install.sh --with-ansible --service

# 4. system changes: root-owned helper and one sudo rule
sudo bash scripts/setup-privileged.sh

# 5. start at boot (optional), check
sudo loginctl enable-linger $USER
./run.sh status
```

Then open **http://127.0.0.1:18710** and create the administrator (there is no default password). It asks for a set-up code, which `./run.sh setup-code` in the LAC folder shows; the code keeps other accounts of the server from becoming the administrator first. LAC listens on `127.0.0.1` only, so the server's IP address does not answer (by design; no firewall port to open). From another computer, keep `ssh -N -L 18710:127.0.0.1:18710 USER@HOST` running (same port on both sides; the server needs `openssh-server`) and open the same address there. Up to v1.1.0 the default port is 8000.

- **Upgrading from v1.2.0 or newer**: run `./run.sh update` in the folder you use now (it installs the latest release). The helper stays the same on upgrades from 1.3.0 or 1.3.1. For older versions run the printed `setup-privileged.sh` command. Back up first with `./run.sh backup`. Run `./run.sh rollback` from the new folder to return to the previous install. See [upgrade and recovery](docs/UPGRADE.md).
- **Upgrading from v1.1.0 or older**: `LAC_PORT=18710 ./run.sh update`. The default port moved from 8000 to 18710; without `LAC_PORT` the health check fails and the update rolls itself back (the database is restored). Then reinstall the helper as it tells you, and point SSH tunnels and Tailscale Serve at 18710 — [upgrade guide](docs/UPGRADE.md)
- Registering remote servers (compare the host-key fingerprint, then test): [installation, section 7](docs/INSTALLATION.md#7-관리-대상-서버-연결-lac-설치-불필요)

## Safety and security

- The web app never runs as root and binds to `127.0.0.1`. Commands are argv lists; there is no `shell=True`.
- Root work goes through a root-owned helper that accepts registered actions only. LAC never creates `NOPASSWD:ALL`.
- Passwords and passphrases never go into argv, logs or the audit history. The editor does not read private keys or password databases.
- Remote servers use LAC's own key and only host keys you compared and trusted.

Check results, accepted risks and **what was not tested** are in [Security & Trust](docs/SECURITY_AND_TRUST.md) and on the in-app page. These are the project's own tests, **not a certification**. To report a vulnerability see [SECURITY.md](SECURITY.md).

For v1.1.0: 6 of 10 areas pass, 1 needs a retest and 3 were not run (DAST, malware scan, traffic capture).

![Security & Trust page: assessed commit, build match, areas passed, not tested and needing a retest](docs/screenshots/v1.3.1/security.webp)

## Supported environment and known limits

- Manager and managed servers: **Ubuntu 22.04**. Other releases and distributions are not claimed.
- Real remote verification used one node ([record](docs/REMOTE_NODE_VERIFICATION.md)). Set-ups that need several machines (DNS secondary, NFS/Samba clients, MariaDB replication) are unverified.
- On an Ubuntu 22.04.5 virtual machine a new installation (v1.2.3), the update to v1.2.4, reinstalling the root helper, rollback and the start at boot after a reboot were checked (2026-12-23), and the update to v1.3.0, the helper, the pages in a browser and the automatic rollback of the firewall (2026-12-25). A physical server and two separate machines were not ([what was checked with which version, Korean](docs/INSTALLATION.md#ubuntu-2204-에서-확인한-것)). See the [v1.4.0 security assessment](docs/SECURITY_AND_TRUST.md), including the checks that were not run.
- Not measured for v1.1.0: automatic recovery of a firewall rule that cuts SSH (it was measured during development on 2026-12-09), changes to the management NIC/DNS/default route, full package upgrade. Whether server settings (fstab, sysctl …) persist across a reboot, and physical disks, were never checked.
- Service configuration is syntax-checked **after** saving (before saving: JSON, YAML and systemd units only). Tomcat has no per-application stop.
- One administrator account model, no role-based access control, no built-in HTTPS. Use an SSH tunnel or [Tailscale Serve](docs/PHASE5_TAILSCALE.md).

## Documentation

Most documents are in Korean: [installation](docs/INSTALLATION.md) · [upgrade](docs/UPGRADE.md) · [deployment](docs/DEPLOYMENT.md) · [troubleshooting](TROUBLESHOOTING.md) · [service consoles](docs/SERVICE_CONSOLES.md) · [editor](docs/EDITOR_GUIDE.md) · [topology](docs/TOPOLOGY.md) · [instructor guide](docs/INSTRUCTOR_GUIDE.md) · [development history](docs/DEVELOPMENT_JOURNEY.md) · [learning from fixed weaknesses](docs/SECURITY_LESSONS.md) · [verification](VERIFICATION.md) · [changelog](CHANGELOG.md)

Development: `./install.sh --with-tests`, then `.venv/bin/python -m pytest -q tests` and `python3 scripts/check_i18n.py`.

## License and brand

[Apache License 2.0](LICENSE). Bundled third-party code (xterm.js, CodeMirror, JetBrains Mono, Pretendard) keeps its own license — [NOTICE](NOTICE).

<img src="docs/brand/prompt.png" width="64" align="left" alt="Prompt mascot">

**Prompt** is the HackNyang LAC mascot. The `>_` in the green goggles is the command prompt LAC shows for every action — [provenance](docs/brand/PROVENANCE.md).

<br clear="left">
