"""The editor's own highlighting modes (lac/static/js/syntax.js), tokenised by node with CodeMirror's StringStream."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STREAM = ROOT / "tools/codemirror/node_modules/@codemirror/language/dist/index.js"
pytestmark = pytest.mark.skipif(not (shutil.which("node") and STREAM.exists()), reason="node and tools/codemirror (npm ci) needed")

JS = """
import { StringStream } from %(stream)s;
const src = %(src)s;
const S = await import('data:text/javascript,' + encodeURIComponent(src));
const cases = JSON.parse(process.argv[1]);
console.log(JSON.stringify(cases.map(([path, mode, text]) => {
  const id = S.pick(path, mode), spec = S.MODES[id];
  if (!spec) return { id, tokens: [] };
  const state = spec.startState(), tokens = [];
  for (const line of text.split('\\n')) {
    if (!line) { spec.blankLine?.(state); continue; }
    const st = new StringStream(line, 4, 4);
    while (!st.eol()) {
      st.start = st.pos;
      const kind = spec.token(st, state);
      if (st.pos === st.start) throw new Error(`no progress: ${id}: ${line}`);
      if (kind) tokens.push([st.current(), kind]);
    }
  }
  return { id, tokens };
})));
"""


def run(cases):
    js = JS % {"stream": json.dumps(STREAM.as_uri()), "src": json.dumps((ROOT / "lac/static/js/syntax.js").read_text())}
    p = subprocess.run(["node", "--input-type=module", "-e", js, json.dumps(cases)], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-800:]
    return [(r["id"], {(a, b) for a, b in r["tokens"]}) for r in json.loads(p.stdout)]


def test_the_mode_follows_the_file_the_server_side_hint_is_too_coarse():
    cases = [("/etc/apache2/sites-available/a.conf", "apache"), ("/etc/apache2/apache2.conf", "conf"), ("/etc/ssh/sshd_config", "sshd"),
             ("/etc/ssh/sshd_config.d/10-lac.conf", "conf"), ("/etc/systemd/system/a.service", "ini"), ("/etc/systemd/timesyncd.conf", "conf"),
             ("/etc/samba/smb.conf", "ini"), ("/etc/mysql/mariadb.conf.d/50-server.cnf", "ini"), ("/etc/nginx/nginx.conf", "nginx"),
             ("/etc/bind/named.conf.local", "bind"), ("/etc/bind/db.example", "zone"), ("/etc/dhcp/dhcpd.conf", "bind"),
             ("/etc/chrony/chrony.conf", "conf"), ("/etc/exports", "plain"), ("/etc/netplan/01.yaml", "yaml"), ("/srv/a.json", "json"),
             ("/home/u/.bashrc", "shell"), ("/var/lib/tomcat9/conf/server.xml", "xml"), ("/home/u/notes.txt", "plain")]
    got = [i for i, _ in run([[p, m, ""] for p, m in cases])]
    assert got == ["apache", "apache", "sshd", "sshd", "systemd", "ini", "ini", "ini", "nginx", "braces", "zone", "braces",
                   "conf", "conf", "yaml", "json", "shell", "xml", "plain"]


def test_each_own_mode_marks_comments_names_and_values():
    cases = [
        ("/etc/apache2/apache2.conf", "apache", '# c\n<VirtualHost *:80>\n  ServerName "a"\n  DocumentRoot ${ROOT}/x\n  SSLEngine on\n</VirtualHost>'),
        ("/etc/ssh/sshd_config", "sshd", "# c\nPort 2222\nPermitRootLogin no\nMatch Group sftp"),
        ("/etc/systemd/system/a.service", "ini", "[Service]\nExecStart=/usr/bin/a --x %i\nRestartSec=5s\nPrivateTmp=true\n# c"),
        ("/etc/samba/smb.conf", "ini", "[share]\n; c\nread only = no\npath = /srv/a"),
        ("/etc/dhcp/dhcpd.conf", "bind", '/* c\nstill */\nsubnet 10.0.0.0 netmask 255.255.255.0 { // c\n  option domain-name "x";\n}'),
        ("/etc/bind/db.example", "zone", "$TTL 3600\n@ IN SOA ns. admin. ( 1 ; serial\n)\nwww IN A 10.0.0.1"),
        ("/etc/exports", "plain", "# c\n/srv/a 10.0.0.0/24(rw,sync)"),
    ]
    out = dict(run(cases))
    assert {("# c", "comment"), ("<VirtualHost", "heading"), ("ServerName", "keyword"), ('"a"', "string"), ("${ROOT}", "variableName"), ("on", "atom")} <= out["apache"]
    assert {("Port", "keyword"), ("2222", "number"), ("no", "atom"), ("Match", "heading"), ("# c", "comment")} <= out["sshd"]
    assert {("[Service]", "heading"), ("ExecStart", "propertyName"), ("%i", "variableName"), ("5s", "number"), ("true", "atom"), ("# c", "comment")} <= out["systemd"]
    assert {("[share]", "heading"), ("; c", "comment"), ("read only", "propertyName"), ("no", "atom")} <= out["ini"]
    assert {("still */", "comment"), ("subnet", "keyword"), ("10.0.0.0", "number"), ("// c", "comment"), ('"x"', "string"), ("{", "bracket")} <= out["braces"]
    assert {("$TTL", "keyword"), ("SOA", "atom"), ("; serial", "comment"), ("10.0.0.1", "number")} <= out["zone"]
    assert {("/srv/a", "keyword"), ("# c", "comment"), ("rw", "atom"), ("10.0.0.0/24", "number")} <= out["conf"]
