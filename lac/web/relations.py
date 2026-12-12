"""Relations between services, for the diagrams: what a configuration says, what was observed just now, and what is not
known. Pure text in, data out — the callers read the files and tables. A relation is never stronger than its evidence:
a configured proxy target is not a connection, and a target nobody could look at is "unverified", not "down"."""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443, "h2": 443, "h2c": 80, "ajp": 8009, "fcgi": 9000}


def _strip_comments(text: str) -> str:
    return re.sub(r"(?m)(^|\s)#.*$", r"\1", text)


def _blocks(text: str, keyword: str):
    """(head, body, start) of every `keyword head { … }` block, by brace matching."""
    for m in re.finditer(rf"(?:^|(?<=[\s;{{}}])){keyword}(?=[\s{{])([^{{;]*)\{{", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        yield m.group(1).strip(), text[m.end():i - 1], m.start()


def target(url: str) -> dict | None:
    """{host, port} a proxy URL names. None when the address is only known per request (a variable) or is a socket."""
    if "$" in url or "unix:" in url:
        return None
    try:
        u = urlsplit(url if "://" in url else f"http://{url}")
        port = u.port or PORTS.get(u.scheme)
    except ValueError:
        return None
    return {"host": u.hostname, "port": port} if u.hostname and port else None


def _resolve(url: str, pools: dict[str, list[str]]) -> tuple[str | None, list[dict]]:
    """(name of the upstream group or None, targets)."""
    name = urlsplit(url).netloc if "://" in url and "unix:" not in url else ""
    if name in pools:
        return name, [t for m in pools[name] if (t := target(m))]
    t = target(url)
    return None, [t] if t else []


def nginx_proxies(dump: str) -> list[dict]:
    """proxy_pass of every server block in `nginx -T`, with its location and the upstream group it names."""
    files, cur = {}, None
    for ln in dump.splitlines():
        m = re.match(r"^# configuration file (.+):$", ln)
        if m:
            cur = m.group(1)
            files[cur] = []
        elif cur:
            files[cur].append(ln)
    files = {f: _strip_comments("\n".join(lines)) for f, lines in files.items()}
    pools = {}
    for text in files.values():
        for name, body, _ in _blocks(text, "upstream"):
            pools[name] = [m.split()[0] for m in re.findall(r"(?:^|;|\s)server\s+([^;]+);", body)]
    out = []
    for f, text in files.items():
        for _, body, _ in _blocks(text, "server"):
            listen = [x.strip() for x in re.findall(r"(?:^|;|\s)listen\s+([^;]+);", body)]
            names = " ".join(re.findall(r"(?:^|;|\s)server_name\s+([^;]+);", body)).split()
            if not listen and not names:        # `server host:port;` inside an upstream block, not a virtual server
                continue
            locations = list(_blocks(body, "location"))
            for loc, inner, _ in locations or [("/", body, 0)]:
                for url in re.findall(r"(?:^|;|\{|\s)proxy_pass\s+([^;]+);", inner):
                    name, targets = _resolve(url.strip(), pools)
                    entry = {"server": "nginx", "file": f, "listen": listen, "names": names, "location": loc,
                             "url": url.strip(), "upstream": name, "targets": targets}
                    if entry not in out:
                        out.append(entry)
    return out


def apache_proxies(block: str, pools_from: str = "") -> list[dict]:
    """ProxyPass of one <VirtualHost> block. `pools_from`: more text where <Proxy balancer://…> may be defined."""
    block = re.sub(r"(?m)^\s*#.*$", "", block)
    pools = {}
    for text in (block, re.sub(r"(?m)^\s*#.*$", "", pools_from)):
        for name, body in re.findall(r"(?is)<Proxy\s+\"?balancer://([^>\"/\s]+)/?\"?\s*>(.*?)</Proxy>", text):
            pools[name] = re.findall(r"(?im)^\s*BalancerMember\s+\"?([^\s\"]+)", body)
    found = []
    outside = re.sub(r"(?is)<Location(?:Match)?\s+[^>]*>.*?</Location(?:Match)?>", "", block)
    found += re.findall(r"(?im)^\s*ProxyPass(?:Match)?\s+\"?([^\s\"]+)\"?\s+\"?([^\s\"]+)", outside)
    for loc, body in re.findall(r"(?is)<Location(?:Match)?\s+\"?([^>\"]+)\"?\s*>(.*?)</Location(?:Match)?>", block):
        found += [(loc.strip(), url) for url in re.findall(r"(?im)^\s*ProxyPass\s+\"?([^\s\"=]+)\"?", body)]
    out = []
    for location, url in found:
        if url == "!":                          # an exclusion, not a target
            continue
        name, targets = _resolve(url, pools)
        out.append({"location": location, "url": url, "upstream": name, "targets": targets})
    return out


def _host_port(address: str) -> tuple[str, int] | None:
    host, _, port = address.rpartition(":")
    host = host.strip("[]").split("%")[0]
    if host.startswith("::ffff:") and "." in host:
        host = host[7:]
    return (host, int(port)) if port.isdigit() else None


def _is_local(host: str, own: list[str]) -> bool | None:
    """Is this address this server? None for a name: it is not resolved here."""
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    return ip.is_loopback or host in own


def observe(tg: dict, listen_text: str | None, established_text: str | None, own: list[str]) -> dict:
    """What `ss -Htln` and `ss -Htn state established` show about one target.
    connected: an open connection to it now · listening: it is here and something waits on the port · closed: it is here
    and nothing does · unverified: nothing that was read can tell."""
    host, port = tg["host"], tg["port"]
    local = _is_local(host, own)
    same = {"127.0.0.1", "::1"} if host == "localhost" else {host}
    conns = None
    if established_text is not None and local is not None:
        peers = [_host_port(p[-1]) for p in (ln.split() for ln in established_text.splitlines()) if len(p) >= 4]
        conns = sum(1 for p in peers if p and p[1] == port and p[0] in same)
    state = "unverified"
    if conns:
        state = "connected"
    elif local and listen_text is not None:
        waiting = [_host_port(p[3]) for p in (ln.split() for ln in listen_text.splitlines()) if len(p) >= 5]
        any_addr = {"0.0.0.0", "*", "::"}
        state = "listening" if any(a and a[1] == port and (a[0] in any_addr or a[0] in same) for a in waiting) else "closed"
    return {"state": state, "connections": conns, "local": local}


# ------------------------------------------------------------------ SSH sessions
ACCEPTED = re.compile(r"^(\S+) \S+ sshd\[(\d+)\]: Accepted (\S+) for (.+?) from (\S+) port (\d+) ssh2(?::\s*(.+))?$")


def parse_accepted(journal: str) -> list[dict]:
    """The logins sshd recorded (journalctl -o short-iso): which method, from which address and port, by which process."""
    return [{"time": m[1], "pid": int(m[2]), "method": m[3], "user": m[4], "ip": m[5], "port": int(m[6]), "key": m[7]}
            for ln in journal.splitlines() if (m := ACCEPTED.match(ln.strip()))]


def parse_sshd_ps(ps: str) -> tuple[set[int], list[dict]]:
    """(PIDs of running sshd processes, sessions by their process title) from `ps -eo pid=,args=`."""
    pids, sessions = set(), []
    for ln in ps.splitlines():
        m = re.match(r"^\s*(\d+)\s+sshd: (.*)$", ln)
        if not m:
            continue
        pids.add(int(m[1]))
        s = re.match(r"^([^\s@/]+)@(\S+)\s*$", m[2])
        if s:
            kind = "sftp" if s[2] == "internal-sftp" else "no_terminal" if s[2] == "notty" else "terminal"
            sessions.append({"user": s[1], "kind": kind, "tty": s[2] if kind == "terminal" else None})
    return pids, sessions


def join_logins(tcp: list[dict], records: list[dict] | None, pids: set[int]) -> list[dict]:
    """Each open connection with the login record that belongs to it: same address and port AND the recording sshd still
    runs — an older session can have used the same port, and a connection that has not logged in has no record."""
    by_peer = {(r["ip"], r["port"]): r for r in records or [] if r["pid"] in pids}
    return [{**c, "auth": by_peer.get(_host_port(c["peer"]))} for c in tcp]
