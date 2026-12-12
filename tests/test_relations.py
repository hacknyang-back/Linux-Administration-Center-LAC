"""Relations drawn by the consoles and the topology: what a configuration says, what was observed, what is not known."""
from lac.web import relations as R

NGINX = """# configuration file /etc/nginx/nginx.conf:
http {
    upstream app { server 127.0.0.1:9001; server 10.0.0.7:9001 backup; }
    include /etc/nginx/sites-enabled/*;
}
# configuration file /etc/nginx/sites-enabled/lac-a:
server {
    listen 8081;
    server_name a.example;
    location / { proxy_pass http://127.0.0.1:8080/; }
    # location /old { proxy_pass http://127.0.0.1:1; }
    location /api { proxy_pass http://app; }
    location ~ \\.php$ { proxy_pass http://$backend; }
}
server {
    listen 80;
    root /var/www/html;
}
"""


def test_nginx_proxy_relations_resolve_upstream_blocks_and_keep_the_location():
    got = R.nginx_proxies(NGINX)
    assert [(p["names"], p["location"], p["url"]) for p in got] == [
        (["a.example"], "/", "http://127.0.0.1:8080/"), (["a.example"], "/api", "http://app"),
        (["a.example"], "~ \\.php$", "http://$backend")]
    assert got[0]["targets"] == [{"host": "127.0.0.1", "port": 8080}]
    assert got[1]["upstream"] == "app"
    assert got[1]["targets"] == [{"host": "127.0.0.1", "port": 9001}, {"host": "10.0.0.7", "port": 9001}]
    assert got[2]["targets"] == []          # a variable is decided per request: no target is invented
    assert got[0]["listen"] == ["8081"] and got[0]["file"] == "/etc/nginx/sites-enabled/lac-a"


def test_apache_proxy_relations_ignore_parameters_exclusions_and_follow_balancers():
    block = """<VirtualHost *:8083>
    ProxyPass /static !
    ProxyPass /app http://127.0.0.1:8080/app retry=0 timeout=5
    ProxyPass /b balancer://pool/
    <Location /c>
        ProxyPass http://[::1]:9000/
    </Location>
    <Proxy balancer://pool>
        BalancerMember http://10.0.0.8:8000
    </Proxy>
    # ProxyPass /x http://127.0.0.1:1/
    ProxyPassReverse /app http://127.0.0.1:8080/app
"""
    got = R.apache_proxies(block)
    assert [(p["location"], p["url"]) for p in got] == [
        ("/app", "http://127.0.0.1:8080/app"), ("/b", "balancer://pool/"), ("/c", "http://[::1]:9000/")]
    assert got[1]["upstream"] == "pool" and got[1]["targets"] == [{"host": "10.0.0.8", "port": 8000}]
    assert got[2]["targets"] == [{"host": "::1", "port": 9000}]


LISTEN = "LISTEN 0 128 0.0.0.0:8080 0.0.0.0:*\nLISTEN 0 128 127.0.0.1:9001 0.0.0.0:*\nLISTEN 0 128 10.0.0.5:7000 0.0.0.0:*\n"
EST = "0 0 127.0.0.1:50000 127.0.0.1:9001\n0 0 10.0.0.5:50001 10.0.0.7:9001\n"


def test_a_target_is_only_as_known_as_what_was_observed():
    look = lambda host, port, listen=LISTEN, est=EST: R.observe({"host": host, "port": port}, listen, est, ["10.0.0.5"])
    assert look("127.0.0.1", 8080)["state"] == "listening"          # waits locally; no open connection seen
    assert look("127.0.0.1", 9001)["state"] == "connected" and look("127.0.0.1", 9001)["connections"] == 1
    assert look("localhost", 9001)["state"] == "connected"
    assert look("127.0.0.1", 9999)["state"] == "closed"             # local and nothing listens: observed
    assert look("127.0.0.1", 7000)["state"] == "closed"             # bound to another address only
    assert look("10.0.0.5", 7000)["state"] == "listening"
    assert look("10.0.0.7", 9001)["state"] == "connected"
    assert look("10.0.0.9", 80)["state"] == "unverified"            # another machine, no connection open
    assert look("backend.example", 80)["state"] == "unverified"     # a name is not resolved here
    assert look("127.0.0.1", 8080, None, None) == {"state": "unverified", "connections": None, "local": True}


JOURNAL = """2026-12-12T11:39:50+0900 h sshd[100]: Accepted password for bob from 10.0.0.2 port 6000 ssh2
2026-12-12T12:00:00+0900 h sshd[222]: Accepted publickey for amy from 10.0.0.3 port 7000 ssh2: ED25519 SHA256:abc+/def
2026-12-12T12:00:01+0900 h sshd[222]: pam_unix(sshd:session): session opened
"""
PS = """    1 /sbin/init
  222 sshd: amy [priv]
  230 sshd: amy@pts/0
  300 sshd: carl [priv]
  301 sshd: carl@internal-sftp
  400 sshd: dan@notty
  500 sshd: /usr/sbin/sshd -D [listener] 0 of 10-100 startups
"""


def test_a_login_record_is_attached_only_to_the_connection_of_that_still_running_sshd():
    records = R.parse_accepted(JOURNAL)
    assert records[1] == {"time": "2026-12-12T12:00:00+0900", "pid": 222, "method": "publickey", "user": "amy",
                          "ip": "10.0.0.3", "port": 7000, "key": "ED25519 SHA256:abc+/def"}
    pids, sessions = R.parse_sshd_ps(PS)
    assert sessions == [{"user": "amy", "kind": "terminal", "tty": "pts/0"}, {"user": "carl", "kind": "sftp", "tty": None},
                        {"user": "dan", "kind": "no_terminal", "tty": None}]
    tcp = [{"local": "10.0.0.5:22", "peer": "[::ffff:10.0.0.3]:7000"}, {"local": "10.0.0.5:22", "peer": "10.0.0.2:6000"}]
    got = R.join_logins(tcp, records, pids)
    assert got[0]["auth"]["method"] == "publickey" and got[0]["auth"]["user"] == "amy"
    assert got[1]["auth"] is None           # pid 100 is gone: that record is not about this connection
    assert R.join_logins(tcp, None, pids)[0]["auth"] is None


def test_a_listener_answers_only_for_its_own_address_family_however_the_address_is_written():
    look = lambda host, listen: R.observe({"host": host, "port": 3000}, f"LISTEN 0 1 {listen} *:*\n", "", [])["state"]
    assert look("::1", "0.0.0.0:3000") == "closed"                  # IPv4 wildcard does not take IPv6
    assert look("127.0.0.1", "[::]:3000") == "closed"               # ss prints a dual-stack socket as *, not [::]
    assert look("127.0.0.1", "*:3000") == look("::1", "*:3000") == look("::1", "[::]:3000") == "listening"
    assert look("0:0:0:0:0:0:0:1", "[::1]:3000") == "listening"     # the same address, written differently
    assert look("localhost", "0.0.0.0:3000") == "listening"


def test_a_scoped_address_keeps_no_bracket():
    assert R._host_port("[fe80::1]%ens32:22") == ("fe80::1", 22)


HARD = """# configuration file /etc/nginx/nginx.conf:
stream {
    upstream sql { server 10.0.0.5:3306; }
    server { listen 3306; proxy_pass sql; }
}
http { include /etc/nginx/sites-enabled/*; }
# configuration file /etc/nginx/sites-enabled/a:
server {
    listen 80;
    location / { location /api { proxy_pass http://127.0.0.1:1; } }
    location ~ "^/u/[0-9]{3}" { proxy_pass http://127.0.0.1:2; }
}
"""
SNIPPET = """# configuration file /etc/nginx/sites-enabled/b:
server { listen 81; include snippets/app.conf; }
# configuration file /etc/nginx/snippets/app.conf:
location / { proxy_pass http://127.0.0.1:3; }
"""


def test_nginx_proxy_of_the_innermost_location_quoted_braces_and_no_stream_proxy_as_http():
    got = R.nginx_proxies(HARD)
    assert [(p["location"], p["url"]) for p in got] == [("/api", "http://127.0.0.1:1"), ('~ "^/u/[0-9]{3}"', "http://127.0.0.1:2")]
    assert R.nginx_missed(HARD)                 # the stream proxy is not in the picture, and that is said


def test_nginx_proxy_settings_that_belong_to_no_server_block_are_reported_as_missed():
    assert R.nginx_proxies(SNIPPET) == [] and R.nginx_missed(SNIPPET)
    assert not R.nginx_missed(NGINX)


def test_apache_proxy_forms_that_are_not_drawn_are_reported_as_missed():
    missed = lambda body: R.apache_missed(f"<VirtualHost *:80>\n{body}\n", R.apache_proxies(body))
    assert not missed("ProxyPass /a http://127.0.0.1:1/\nProxyPass /s !\nProxyPassReverse /a http://127.0.0.1:1/")
    assert missed("RewriteRule ^/a(.*) http://127.0.0.1:1$1 [P,L]")
    assert missed('<FilesMatch "\\.php$">\nSetHandler "proxy:fcgi://127.0.0.1:9000"\n</FilesMatch>')
    assert missed("Include conf/proxy.conf")
    assert not missed("RewriteRule ^/old /new [R=301,L]")
