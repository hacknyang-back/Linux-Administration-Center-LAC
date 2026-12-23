"""Relations between services, for the diagrams: what a configuration says, what was observed just now, and what is not
known. Pure text in, data out — the callers read the files and tables. A relation is never stronger than its evidence:
a configured proxy target is not a connection, and a target nobody could look at is "unverified", not "down"."""
from __future__ import annotations

import ipaddress
import re
from collections import Counter
from urllib.parse import urlsplit

from ..core import confblocks
from ..core.models import TooMuch

PORTS = {"http": 80, "https": 443, "ws": 80, "wss": 443, "h2": 443, "h2c": 80, "ajp": 8009, "fcgi": 9000}


MAX_RELATIONS = 500_000


def grown(size: int, new: list[dict]) -> int:
    """`size` and the proxies `new`. Every proxy carries the addresses, names and targets it belongs to, so what the page gets can be far
    more than the configuration. TooMuch where that is no longer a configuration anybody wrote."""
    size += sum(1 + len(p["listen"]) + len(p["names"]) + len(p["targets"]) for p in new)
    if size > MAX_RELATIONS:
        raise TooMuch("too many proxies, names and targets to show")
    return size


def _strip_comments(text: str) -> str:
    return re.sub(r"(?m)(^|\s)#.*$", r"\1", text)


QUOTED = re.compile(r"""\\.|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""")       # an escaped quote does not begin a string


def _mask(text: str) -> str:
    """Same length, without braces and semicolons inside quoted strings (`location ~ "^/u/[0-9]{3}"`)."""
    return QUOTED.sub(lambda m: m[0] if m[0][0] == "\\" else re.sub(r"[{};]", "_", m[0]), text)


def _spans(text: str, keyword: str) -> list[tuple[int, int, int, int]]:
    return confblocks.spans(_mask(text), re.compile(rf"(?:^|(?<=[\s;{{}}])){keyword}(?=[\s{{])"))


def _blocks(text: str, keyword: str) -> list[tuple[str, str]]:
    """(head, body) of every `keyword head { … }` block, by brace matching."""
    found = _spans(text, keyword)
    return [(text[word:body - 1].strip(), inner) for (_, word, body, _), inner in zip(found, confblocks.bodies(text, found))]


def _without(text: str, keyword: str) -> str:
    """The text with every outermost `keyword { … }` block removed."""
    out, last = [], 0
    for start, _, _, end in _spans(text, keyword):
        if start >= last:
            out.append(text[last:start])
            last = end
    return "".join(out) + text[last:]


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


def _proxy_pass(text: str) -> list[str]:
    return confblocks.values(text, "proxy_pass", before=r"(?<![\w-])")


def _nginx(dump: str) -> tuple[list[dict], bool]:
    """(proxies per server block and innermost location, True when some proxy_pass of the dump is not among them)."""
    files, cur = {}, None
    for ln in dump.splitlines():
        m = re.match(r"^# configuration file (.+):$", ln)
        if m:
            cur = m.group(1)
            files[cur] = []
        elif cur:
            files[cur].append(ln)
    files = {f: _strip_comments("\n".join(lines)) for f, lines in files.items()}
    total = sum(len(_proxy_pass(text)) for text in files.values())
    files = {f: _without(_without(text, "stream"), "mail") for f, text in files.items()}      # not HTTP: never drawn as it
    pools = {}
    for text in files.values():
        for name, body in _blocks(text, "upstream"):
            pools[name] = [m.split()[0] for m in confblocks.values(body, "server")]
    out, seen, sites, drawn, size = [], set(), {}, 0, 0
    for f, text in files.items():
        for _, body in _blocks(text, "server"):
            listen = confblocks.values(body, "listen")
            names = " ".join(confblocks.values(body, "server_name")).split()
            if not listen and not names:        # `server host:port;` inside an upstream block, not a virtual server
                continue
            site = sites.setdefault((f, tuple(listen), tuple(names)), len(sites))
            locations = [(loc, _without(inner, "location")) for loc, inner in _blocks(body, "location")]
            for loc, own in locations or [("/", body)]:
                for url in _proxy_pass(own):
                    drawn += 1
                    if (site, loc, url) not in seen:
                        seen.add((site, loc, url))
                        name, targets = _resolve(url, pools)
                        out.append({"server": "nginx", "file": f, "listen": listen, "names": names, "location": loc,
                                    "url": url, "upstream": name, "targets": targets})
                        size = grown(size, out[-1:])
    return out, drawn < total


def nginx_proxies(dump: str) -> list[dict]:
    """proxy_pass of every server block in `nginx -T`, with its location and the upstream group it names."""
    return _nginx(dump)[0]


def nginx_missed(dump: str) -> bool:
    """Some proxy_pass is in the configuration but not in nginx_proxies (include inside a block, stream, …)."""
    return _nginx(dump)[1]


def without_comments(text: str) -> str:
    """Apache: a line that begins with '#'."""
    return re.sub(r"(?m)^[ \t]*#.*$", "", text)


def _sections(text: str, name: str) -> list[tuple[str, str, int, int]]:
    """(argument, body, start, end) of every `<name argument> … </name>`, each up to the next closing tag."""
    closing = [m.span() for m in re.finditer(rf"(?i)</{name}>", text)]
    opening, out, pos, i = re.compile(rf"(?i)<{name}\s+(?=[^\s>])([^>\n]{{1,1000}})>"), [], 0, 0
    while m := opening.search(text, pos):
        while i < len(closing) and closing[i][0] < m.end():
            i += 1
        if i == len(closing):
            break
        pos = closing[i][1]
        out.append((m[1].rstrip(), text[m.end():closing[i][0]], m.start(), pos))
    return out


def _unquoted(arg: str) -> str | None:
    """"/a" → /a. None when more than one word is quoted (`~ "^/a"`): that is not a plain path."""
    arg = arg[arg.startswith('"'):len(arg) - arg.endswith('"')]
    return arg if arg and '"' not in arg else None


def _proxy_rule(line: str) -> bool:
    """RewriteRule … [P,L]: the flag P sends the request to another server."""
    flags = line.rstrip()
    return flags.endswith("]") and "P" in [f.strip().upper() for f in re.split(r"[\[,]", flags[:-1].rpartition("]")[2])[1:]]


def apache_missed(block: str, drawn: list[dict]) -> bool:
    """The <VirtualHost> block forwards requests in a way apache_proxies does not draw (or includes more files)."""
    bare = without_comments(block)
    passes = [ln for ln in re.findall(r"(?im)^[ \t]*ProxyPass(?:Match)?\s+(.*)$", bare) if "!" not in ln.split()]
    return len(passes) > len(drawn) or any(map(_proxy_rule, re.findall(r"(?im)^[ \t]*RewriteRule\s.*$", bare))) or bool(
        re.search(r"(?im)^[ \t]*(?:SetHandler\s+\"?proxy:|Include(?:Optional)?\s)", bare))


def balancers(text: str) -> dict[str, list[str]]:
    """{name: members} of every <Proxy balancer://name> section."""
    return {m[1]: re.findall(r"(?im)^[ \t]*BalancerMember\s+\"?([^\s\"]+)", body) for arg, body, *_ in _sections(without_comments(text), "Proxy")
            if (m := re.fullmatch(r'(?i)"?balancer://([^>"/\s]+)/?"?', arg))}


def apache_proxies(block: str, pools_from: str | dict = "") -> list[dict]:
    """ProxyPass of one <VirtualHost> block. `pools_from`: more text where <Proxy balancer://…> may be defined, or its balancers()."""
    block = without_comments(block)
    pools = {**balancers(block), **(pools_from if isinstance(pools_from, dict) else balancers(pools_from))}
    locations = _sections(block, "Location(?:Match)?")
    outside, last = [], 0
    for _, _, start, end in locations:
        outside.append(block[last:start])
        last = end
    found = re.findall(r"(?im)^[ \t]*ProxyPass(?:Match)?\s+\"?([^\s\"]+)\"?\s+\"?([^\s\"]+)", "".join(outside) + block[last:])
    for arg, body, *_ in locations:
        if loc := _unquoted(arg):
            found += [(loc.strip(), url) for url in re.findall(r"(?im)^[ \t]*ProxyPass\s+\"?([^\s\"=]+)\"?", body)]
    out = []
    for location, url in found:
        if url == "!":                          # an exclusion, not a target
            continue
        name, targets = _resolve(url, pools)
        out.append({"location": location, "url": url, "upstream": name, "targets": targets})
    return out


def _address(host: str) -> str:
    """One spelling per address (0:0:…:1 = ::1, ::ffff:10.0.0.1 = 10.0.0.1). Names stay as they are."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host
    return str(getattr(ip, "ipv4_mapped", None) or ip)


def _host_port(address: str) -> tuple[str, int] | None:
    host, _, port = address.rpartition(":")
    host = re.sub(r"%[\w.-]+", "", host).strip("[]")
    return (_address(host), int(port)) if port.isdigit() else None


def addresses(own) -> frozenset[str]:
    return own if isinstance(own, frozenset) else frozenset(_address(a) for a in own)


def _is_local(host: str, own) -> bool | None:
    """Is this address this server? None for a name: it is not resolved here."""
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return None
    return ip.is_loopback or str(ip) in addresses(own)


def waiting(ss: str) -> set:
    """(address, port) of every socket in `ss -Htln`."""
    return {_host_port(p[3]) for p in (ln.split() for ln in ss.splitlines()) if len(p) >= 5}


def peers(ss: str) -> Counter:
    """(address, port) of the other side → number of connections, from `ss -Htn state established`."""
    return Counter(_host_port(p[-1]) for p in (ln.split() for ln in ss.splitlines()) if len(p) >= 4)


def observe(tg: dict, listening: str | set | None, established: str | Counter | None, own) -> dict:
    """What `ss -Htln` and `ss -Htn state established` (their text, or waiting() and peers() of it) show about one target.
    connected: an open connection to it now · listening: it is here and something waits on the port · closed: it is here
    and nothing does · unverified: nothing that was read can tell."""
    host, port = _address(tg["host"]), tg["port"]
    local = _is_local(host, own)
    same = {"127.0.0.1", "::1"} if host == "localhost" else {host}
    conns = None
    if established is not None and local is not None:
        found = peers(established) if isinstance(established, str) else established
        conns = sum(found[(h, port)] for h in same)
    state = "unverified"
    if conns:
        state = "connected"
    elif local and listening is not None:
        open_ = waiting(listening) if isinstance(listening, str) else listening
        # ss: * takes both families (dual stack), 0.0.0.0 only IPv4, [::] only IPv6
        any_addr = {"*"} | {"::" if ":" in h else "0.0.0.0" for h in same}
        state = "listening" if any((h, port) in open_ for h in any_addr | same) else "closed"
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
