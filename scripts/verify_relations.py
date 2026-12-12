#!/usr/bin/env python3
"""The relation diagrams against a real node: reverse-proxy targets, SSH logins and the time source, as the consoles and
the topology read them through the LAC HTTP API, compared with what the node's own commands say.

usage: .venv/bin/python scripts/verify_relations.py SERVER_NAME            set up, check, remove
       KEEP=1 … SERVER_NAME    leave the lab on the node (to look at the screens), then:  … SERVER_NAME --teardown

The lab: nginx and apache2 (installed for the run), one lac-test site in each with targets that are (a) connected right
now, (b) listening, (c) closed, (d) on another machine, plus an nginx upstream group; two throwaway backends as transient
units. Teardown purges exactly the packages this script added (recorded on the node) and removes the lac-test files.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from remote_harness import NAME, RESULTS, add_server, c, do, fixture, srv, summary  # noqa: E402

PKGS_BEFORE = "/var/tmp/lac-test-relations.packages"
NGINX_CONF = "/etc/nginx/conf.d/lac-test-rel.conf"
APACHE_CONF = "/etc/apache2/sites-available/lac-test-rel.conf"
NGINX = """upstream lac_test_pool {
    server 127.0.0.1:18080;
    server 127.0.0.1:18999 backup;
}
server {
    listen 18070;
    server_name lac-test.example;
    location / { proxy_pass http://127.0.0.1:18080; proxy_read_timeout 900s; }
    location /closed { proxy_pass http://127.0.0.1:18999; }
    location /other { proxy_pass http://192.0.2.10:80; }
    location /pool { proxy_pass http://lac_test_pool; }
}
"""
APACHE = """Listen 18060
<VirtualHost *:18060>
    ServerName lac-test.example
    ProxyPass /closed http://127.0.0.1:18999/ retry=0 timeout=5
    ProxyPass / http://127.0.0.1:18081/ retry=0 timeout=5
</VirtualHost>
"""
# two ports: 18080 keeps a request open (so nginx holds a connection to it), 18081 only listens
BACKEND = """
import threading, time, http.server as h
class S(h.BaseHTTPRequestHandler):
    def do_GET(self):
        time.sleep(900); self.send_response(204); self.end_headers()
for p in (18080, 18081):
    threading.Thread(target=h.ThreadingHTTPServer(('127.0.0.1', p), S).serve_forever, daemon=True).start()
time.sleep(1800)
"""


def check(label, ok, extra=""):
    print(f"{'OK  ' if ok else 'FAIL'} {label}  {str(extra)[:220]}")
    RESULTS.append(bool(ok))


def out(argv, sudo=True):
    return fixture(argv, sudo=sudo).stdout


def put(path, text):
    fixture(["python3", "-c", "import sys; open(sys.argv[1], 'w').write(sys.argv[2])", path, text])


def installed():
    return {ln.split()[1] for ln in out(["dpkg", "-l"], sudo=False).splitlines() if ln.startswith("ii ")}


def setup(T):
    if fixture(["test", "-f", PKGS_BEFORE]).returncode:
        put(PKGS_BEFORE, "\n".join(sorted(installed())))
    do(T, "package.install", {"packages": ["nginx", "apache2"]}, ("success", "no_change"), confirm=True, label="nginx apache2")
    fixture(["rm", "-f", "/etc/nginx/sites-enabled/default"])
    put(NGINX_CONF, NGINX)
    put(APACHE_CONF, APACHE)
    fixture(["sed", "-i", "s/^Listen 80$/Listen 18061/; s/^\\(\\s*\\)Listen 443$/\\1Listen 18062/", "/etc/apache2/ports.conf"])
    fixture(["a2enmod", "-q", "proxy", "proxy_http"])
    fixture(["a2ensite", "-q", "lac-test-rel"])
    fixture(["a2dissite", "-q", "000-default"])
    for unit in ("nginx", "apache2"):
        fixture(["systemctl", "restart", unit])
    fixture(["systemd-run", "--unit=lac-test-backend", "--collect", "python3", "-c", BACKEND])
    time.sleep(1)
    fixture(["systemd-run", "--unit=lac-test-client", "--collect", "curl", "-s", "-m", "900", "http://127.0.0.1:18070/"])
    time.sleep(1)


def teardown():
    fixture(["systemctl", "stop", "lac-test-client", "lac-test-backend"])
    before = fixture(["cat", PKGS_BEFORE])
    if before.returncode:
        print("no record of packages before the run: nothing purged")
        return
    added = sorted(installed() - set(before.stdout.split()))
    if added:
        fixture(["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "purge", "-y", "-q", *added])
    fixture(["rm", "-rf", PKGS_BEFORE, "/etc/nginx", "/etc/apache2", "/var/log/nginx", "/var/log/apache2"]
            if {"nginx-common", "apache2"} <= set(added) else ["rm", "-f", PKGS_BEFORE, NGINX_CONF, APACHE_CONF])
    left = sorted(installed() - set(before.stdout.split()))
    check("teardown: no package left that the run added", not left, left)


def main():
    T = add_server(NAME, srv["user"])
    if "--teardown" in sys.argv:
        teardown()
        return summary()
    r = c.post(f"/api/servers/{T}/test").json()
    assert r["data"]["status"] == "ok" and r["data"]["become"] == "yes", r
    get = lambda path: c.get(path, headers={"X-LAC-Target": str(T)}).json()
    try:
        setup(T)
        print("\n== nginx proxy targets")
        nginx = get("/api/infra/nginx")["proxies"] or []
        by = {p["location"]: p for p in nginx}
        states = lambda loc: [(t["host"], t["port"], t["state"]) for t in by.get(loc, {}).get("targets", [])]
        check("every proxy_pass of the loaded configuration", set(by) == {"/", "/closed", "/other", "/pool"}, sorted(by))
        node_est = out(["ss", "-Htn", "state", "established", "( dport = :18080 )"], sudo=False)
        check("/ → connected, as ss shows on the node", states("/") == [("127.0.0.1", 18080, "connected")] and "127.0.0.1:18080" in node_est, states("/"))
        check("/closed → nothing listens", states("/closed") == [("127.0.0.1", 18999, "closed")] and
              ":18999" not in out(["ss", "-Htln"], sudo=False), states("/closed"))
        check("/other (another machine) → not verified", states("/other") == [("192.0.2.10", 80, "unverified")], states("/other"))
        check("/pool → upstream block resolved", by.get("/pool", {}).get("upstream") == "lac_test_pool"
              and [s[2] for s in states("/pool")] == ["connected", "closed"], states("/pool"))

        print("\n== apache proxy targets")
        data = get("/api/infra/apache")
        by = {p["location"]: p for p in data["proxies"] or []}
        check("ProxyPass targets (parameters not taken for a target)",
              {k: v["url"] for k, v in by.items()} == {"/": "http://127.0.0.1:18081/", "/closed": "http://127.0.0.1:18999/"}, by)
        check("/ → a program listens, no connection", [t["state"] for t in by.get("/", {}).get("targets", [])] == ["listening"])
        check("/closed → nothing listens", [t["state"] for t in by.get("/closed", {}).get("targets", [])] == ["closed"])
        vhost = next((v for v in data["vhosts"] or [] if "18060" in v["addr"]), {})
        check("site list shows the same targets", sorted(vhost.get("proxy", [])) == ["http://127.0.0.1:18081/", "http://127.0.0.1:18999/"], vhost.get("proxy"))

        print("\n== SSH connections and how they logged in")
        s = get("/api/infra/ssh/sessions")
        peers = {ln.split()[3] for ln in out(["ss", "-Htn", "state", "established", "( sport = :22 )"], sudo=False).splitlines()}
        shown = {x["peer"] for x in s["tcp"] or []}
        check("the open connections are those ss shows", bool(shown) and shown <= peers | shown and bool(shown & peers), (shown, peers))
        journal = out(["journalctl", "_COMM=sshd", "--grep=^Accepted ", "-n", "200", "-o", "short-iso", "--no-pager"])
        authed = [x["auth"] for x in s["tcp"] or [] if x["auth"]]
        check("login records readable by the account", s["records_read"] is True, s["records_read"])
        check("the LAC connection is matched to its publickey record", any(a["method"] == "publickey" and a["user"] == srv["user"] for a in authed)
              and all(f"port {a['port']} " in journal for a in authed), [(a["user"], a["method"]) for a in authed])

        print("\n== time source")
        tm = get("/api/infra/time")
        node = out(["timedatectl", "timesync-status"], sudo=False)
        server = (tm.get("timesync") or {}).get("Server")
        check("daemon and current source as timedatectl says", tm["daemon"] == "systemd-timesyncd" and server and f"Server: {server}" in node, server)
        fallback = out(["timedatectl", "show-timesync", "--property=FallbackNTPServers", "--value"], sudo=False).split()
        check("configured sources as the daemon reports them",
              set(fallback) <= {x["name"] for x in tm.get("configured_sources") or []}, tm.get("configured_sources"))

        print("\n== topology relations")
        rel = get("/api/infra/relations")
        check("both web servers, the time source and SSH in one answer; nothing unread",
              {p["server"] for p in rel["proxies"]} == {"nginx", "apache"} and rel["time"]["daemon"] and rel["ssh"]["tcp"] and not rel["unread"],
              (rel["unread"], json.dumps(rel["time"])[:80]))
    finally:
        if not os.environ.get("KEEP"):
            teardown()
    summary()


if __name__ == "__main__":
    main()
