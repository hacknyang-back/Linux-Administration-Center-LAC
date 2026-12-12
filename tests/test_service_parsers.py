"""Parsers behind the service consoles. The fixtures are hand-written (see the first line of each file); they test how LAC
reads a format, not that a real server prints it."""
import subprocess
import sys
from pathlib import Path

import pytest

from lac.core import registry as R
from lac.core import validators as V
from lac.core.actions import dhcp as DH
from lac.core.actions import dns as DN
from lac.core.actions import samba as SB
from lac.core.actions import tomcat as TC
from lac.core.actions import web as WB
from lac.core.executor import ExecResult

FX = Path(__file__).parent / "fixtures" / "services"
JAN15_0900 = 1800003600          # 2027-01-15 09:00:00 UTC


def fx(name: str) -> str:
    return "".join((FX / name).read_text().splitlines(True)[1:])      # the first line names the source


def test_dhcp_parse_nested_pool_keeps_options():
    sn = DH.parse_conf(fx("dhcpd.conf"))["subnets"][0]
    assert sn["subnet"] == "192.0.2.0/24" and sn["routers"] == "192.0.2.254" and sn["max_lease_time"] == "900"
    assert sn["ranges"] == [["192.0.2.100", "192.0.2.120"], ["192.0.2.130", "192.0.2.130"]] and sn["range"] == sn["ranges"][0]
    assert sn["pools"][0] == {"ranges": [["192.0.2.100", "192.0.2.120"]], "statements": ['allow members of "lab"']}
    assert sn["lease_time"] is None and sn["shared_network"] is None


def test_dhcp_parse_shared_network_and_globals():
    p = DH.parse_conf(fx("dhcpd.conf"))
    assert p["globals"]["default-lease-time"] == "600" and p["globals"]["max-lease-time"] == "7200"
    assert p["globals"]["option domain-name-servers"] == "192.0.2.1, 192.0.2.2" and p["globals"]["authoritative"] == ""
    second = p["subnets"][1]
    assert second["shared_network"] == "campus" and second["outer"] == ["option routers 198.51.100.1"]
    assert second["routers"] is None and second["range"] == ["198.51.100.10", "198.51.100.20"]
    assert [h["name"] for h in p["hosts"]] == ["inner", "printer"] and p["hosts"][0]["mac"] == "02:aa:00:00:00:05"


def test_dhcp_unparsed_reported():
    assert DH.parse_conf(fx("dhcpd.conf"))["unparsed"] == ['include "/etc/dhcp/extra.conf"', 'failover peer "lab-failover"']
    assert DH.parse_conf("subnet 192.0.2.0 netmask 255.255.255.0 { range 192.0.2.1 192.0.2.9;")["unparsed"] == ["unbalanced braces"]
    assert DH.parse_conf("subnet 192.0.2.0 netmask nonsense { }")["unparsed"] == ["subnet 192.0.2.0 netmask nonsense"]


def test_dhcp_parse_conf_backward_compatible():
    c = "# LAC\nsubnet 10.99.0.0 netmask 255.255.255.0 {\n  range 10.99.0.100 10.99.0.200;\n  option routers 10.99.0.1;\n  default-lease-time 600;\n}\n"
    p = DH.parse_conf(c)
    assert p["subnets"][0]["range"] == ["10.99.0.100", "10.99.0.200"] and p["subnets"][0]["routers"] == "10.99.0.1"
    assert p["subnets"][0]["dns"] is None and p["subnets"][0]["lease_time"] == "600" and p["unparsed"] == []


def test_lease_validity_utc_and_local_format():
    ls = {x["ip"]: x for x in DH.parse_leases(fx("dhcpd.leases"))}
    assert ls["192.0.2.101"]["ends"] == "2027/01/15 09:00:00" and ls["192.0.2.101"]["ends_ts"] == JAN15_0900
    assert ls["192.0.2.101"]["starts_ts"] == JAN15_0900 - 7200 and ls["192.0.2.101"]["hostname"] == "lab-pc"
    assert ls["192.0.2.102"]["ends_ts"] == 1800000600 and ls["192.0.2.102"]["starts_ts"] == 1800000000
    assert ls["192.0.2.103"]["ends"] == "never" and ls["192.0.2.103"]["ends_ts"] is None
    v = lambda ip, now: DH.lease_validity(ls[ip], now)
    assert v("192.0.2.101", JAN15_0900 - 1) == "valid" and v("192.0.2.101", JAN15_0900 + 1) == "expired"
    assert v("192.0.2.103", JAN15_0900 * 2) == "valid" and v("192.0.2.101", None) == "unknown"
    assert DH.lease_validity({"ends": None, "ends_ts": None}, JAN15_0900) == "unknown"
    assert DH.lease_time_basis("default-lease-time 600;") == "UTC"
    assert DH.lease_time_basis("db-time-format local;\n") == "local" and DH.lease_time_basis("# db-time-format local;\n") == "UTC"


def test_dns_parse_zones_with_views():
    z = DN.parse_zones(fx("named-checkconf.txt"))
    assert [(x["zone"], x["view"], x["type"], x["file"]) for x in z] == [
        ("split.test", "internal", "master", "/etc/bind/db.split-in"), ("split.test", "external", "master", "/etc/bind/db.split-out"),
        ("2.0.192.in-addr.arpa", None, "secondary", "db.rev")]
    assert [x["kind"] for x in z] == ["forward", "forward", "reverse"]


class Named:
    """named-checkconf -p answers with the views fixture."""
    def run(self, argv, **kw):
        return ExecResult(kind="exec", argv=argv, display=" ".join(argv), returncode=0, stdout=fx("named-checkconf.txt"), stderr="")

    def which(self, name):
        return f"/usr/sbin/{name}"


def test_dns_actions_refuse_a_zone_defined_in_several_views():
    ctx = R.Context(executor=Named(), app_user="x", lang="en")
    with pytest.raises(V.ValidationError, match="view"):
        DN._existing_zone("split.test", ctx)


def test_dns_parse_soa():
    assert DN.parse_soa("ns.lab.test. admin.lab.test. 2026121201 3600 900 604800 300") == {
        "mname": "ns.lab.test.", "rname": "admin.lab.test.", "serial": 2026121201, "refresh": 3600, "retry": 900,
        "expire": 604800, "minimum": 300}
    assert DN.parse_soa("ns.lab.test. admin.lab.test.") is None


def test_samba_sessions_and_locks_parse():
    s = SB.parse_smbstatus_sessions(fx("smbstatus-b.txt"))
    assert s[0] == {"pid": "1234", "user": "alice", "group": "alice", "machine": "192.0.2.5", "protocol": "SMB3_11",
                    "encryption": "-", "signing": "partial(AES-128-CMAC)"}
    assert list(s[1]) == ["raw"] and s[1]["raw"].startswith("1300")      # not understood: shown as it is, never dropped
    lk = SB.parse_smbstatus_locks(fx("smbstatus-L.txt"))
    assert lk == [{"pid": "1234", "uid": "1001", "deny": "DENY_NONE", "access": "0x100081", "rw": "RDONLY", "oplock": "NONE",
                   "path": "/srv/lab share", "name": "reports/q 1.ods", "time": "Fri Jan 15 09:00:00 2027"}]
    assert SB.parse_smbstatus_locks("\nNo locked files\n") == [] and SB.parse_smbstatus_sessions("") == []
    plan = [st.argv for st in R.REGISTRY["samba.read"].plan({}, None)]
    assert plan == [["pdbedit", "-L"], ["smbstatus", "-S"], ["smbstatus", "-b"], ["smbstatus", "-L"]]


def test_mariadb_replica_none_when_empty():
    assert WB.parse_replica("") is None
    assert WB.parse_replica(fx("replica-status.txt")) == {"io_running": "Connecting", "sql_running": "Yes", "master_host": "192.0.2.11",
                                                          "seconds_behind": None, "last_error": "error connecting to master"}


def test_mariadb_read_adds_connections_without_query_text():
    act = R.REGISTRY["db.mariadb_read"]
    sql = [st.argv[-1] for st in act.plan({}, None)]
    assert act.readonly and sql[-1] == "SHOW REPLICA STATUS" and "-N" not in act.plan({}, None)[-1].argv
    assert "PROCESSLIST" in sql[-2] and "INFO" not in sql[-2].upper().replace("INFORMATION_SCHEMA", "")


def test_mariadb_connections_leave_out_lacs_own_reading():
    """Seen on the dev VM: an idle server listed one client — LAC's own root query ('Filling schema table')."""
    sql = [st.argv[-1] for st in R.REGISTRY["db.mariadb_read"].plan({}, None)]
    assert "ID <> CONNECTION_ID()" in sql[-2]


def _connectors(xml_text, tmp_path):
    """Run the read step of tomcat.read (as the helper would, minus root) on an XML text; returns its parsed output."""
    f = tmp_path / "server.xml"
    f.write_text(xml_text)
    step, = R.REGISTRY["tomcat.read"].plan({}, None)
    out = subprocess.run([sys.executable if a == "python3" else a for a in step.argv[:-1]] + [str(f)], capture_output=True, text=True, check=True).stdout
    return out, TC.connectors(out)


def test_tomcat_connectors_parse(tmp_path):
    _, c = _connectors(fx("server.xml"), tmp_path)
    assert [x["port"] for x in c] == ["8080", "8443"]                  # the commented-out AJP connector is not one
    assert c[0] == {"port": "8080", "protocol": "HTTP/1.1", "address": None, "redirect_port": "8443", "tls": False}
    assert c[1]["address"] == "127.0.0.1" and c[1]["tls"] is True
    with pytest.raises(ValueError):
        _connectors("<Server><Service></Server>", tmp_path)[1]


def test_tomcat_read_is_readonly_helper_action():
    act = R.REGISTRY["tomcat.read"]
    assert act.readonly and act.privileged and act.helper and act.risk == "read" and not act.params
    step, = act.plan({}, None)
    assert step.argv[-1] == "/etc/tomcat9/server.xml"


SECRETS_XML = """<?xml version="1.0"?>
<!-- password=commented-secret -->
<Server port="8005" shutdown="SHUTDOWN-s3cret">
  <GlobalNamingResources>
    <Environment name="dbPassword" value="env-s3cret" type="java.lang.String"/>
    <Resource name="jdbc/x" url="jdbc:postgresql://u:url-s3cret@db/x?user=u&amp;password=q-s3cret" password='sq-s3cret'/>
  </GlobalNamingResources>
  <Service name="Catalina">
    <Connector port="8443" SSLEnabled="true" keystorePass="ks-s3cret" encryptionKey="ek-s3cret" certificateKeystorePassword="ck-s3cret"/>
    <Engine name="Catalina" defaultHost="localhost">
      <Realm className="org.apache.catalina.realm.JDBCRealm" connectionURL="jdbc:mysql://h/a?user=u&amp;password=cu-s3cret"/>
    </Engine>
  </Service>
</Server>"""


def test_tomcat_read_returns_connector_fields_only(tmp_path):
    """Only the fields the console shows leave the privileged side: no attribute that might be a secret, whatever its name."""
    out, c = _connectors(SECRETS_XML, tmp_path)
    assert "s3cret" not in out and "SHUTDOWN" not in out
    assert c == [{"port": "8443", "protocol": "HTTP/1.1", "address": None, "redirect_port": None, "tls": True}]


# ------------------------------------------------------------------ whole-branch review findings
@pytest.mark.parametrize("conf", [
    "subnet 192.0.2.0 netmask 255.255.255.0 { range 192.0.2.1 192.0.2.9 }",
    "subnet 192.0.2.0 netmask 255.255.255.0 { pool { range 192.0.2.1 192.0.2.9 } }",
    "host a { hardware ethernet 02:00:00:00:00:01; fixed-address 192.0.2.5 }"])
def test_dhcp_statement_without_semicolon_is_reported(conf):
    assert any("without ';'" in x for x in DH.parse_conf(conf)["unparsed"])


def _conf_ex(conf):
    class Conf(Named):
        def run(self, argv, **kw):
            return ExecResult(kind="exec", argv=argv, display=" ".join(argv), returncode=0, stdout=conf, stderr="")
    return R.Context(executor=Conf(), app_user="x", lang="en")


def _zone_conf(inside="", options=""):
    return f'options {{\n\tdirectory "/var/cache/bind";\n{options}}};\nzone "lab.test" {{\n\ttype master;\n\tfile "/etc/bind/db.lab";\n{inside}}};\n'


@pytest.mark.parametrize("inside,options,dynamic,signed", [
    ("", "", False, False),
    ('\tallow-update {\n\t\tkey "ddns";\n\t};\n', "", True, False),
    ('\tallow-update {\n\t\t"none";\n\t};\n', "", False, False),
    ('\tupdate-policy local;\n', "", True, False),
    ('\tupdate-policy {\n\t\tgrant ddns zonesub ANY;\n\t};\n', "", True, False),
    ('\tinline-signing yes;\n', "", False, True),
    ("", '\tdnssec-policy "default";\n', False, True),
    ('\tdnssec-policy "none";\n', '\tdnssec-policy "default";\n', False, False)])
def test_dns_parse_zones_marks_dynamic_and_signed(inside, options, dynamic, signed):
    z = DN.parse_zones(_zone_conf(inside, options))[0]
    assert (z["dynamic"], z["signed"]) == (dynamic, signed)


@pytest.mark.parametrize("action", ["dns.record_add", "dns.record_remove"])
def test_dns_record_actions_refuse_a_dynamic_zone(action):
    check = R.REGISTRY[action].params[0].validate
    with pytest.raises(V.ValidationError, match="dynamic"):
        check("lab.test", _conf_ex(_zone_conf('\tupdate-policy local;\n')))
    assert check("lab.test", _conf_ex(_zone_conf())) == "lab.test"


@pytest.mark.parametrize("conf", [fx("named-checkconf.txt"), 'view "only" {\n\trecursion yes;\n};\n'])
def test_dns_zone_add_refused_when_the_server_uses_views(conf):
    with pytest.raises(V.ValidationError, match="view"):
        R.REGISTRY["dns.zone_add"].params[0].validate("lac-test.lan", _conf_ex(conf))
    assert DN.view_names(conf) and DN.view_names(_zone_conf()) == []


def test_lease_with_a_brace_inside_a_quoted_uid_keeps_its_fields():
    text = ('lease 192.0.2.50 {\n  starts 5 2027/01/15 07:00:00;\n  ends 5 2027/01/15 09:00:00;\n  binding state active;\n'
            '  hardware ethernet 02:AA:00:00:00:50;\n  uid "\\001}\\002{x";\n  client-hostname "pc-50";\n}\n'
            'lease 192.0.2.51 {\n  ends never;\n  binding state active;\n  client-hostname "pc-51";\n}\n')
    ls = {x["ip"]: x for x in DH.parse_leases(text)}
    assert ls["192.0.2.50"]["hostname"] == "pc-50" and ls["192.0.2.50"]["mac"] == "02:aa:00:00:00:50" and ls["192.0.2.50"]["state"] == "active"
    assert ls["192.0.2.51"]["hostname"] == "pc-51" and ls["192.0.2.51"]["ends"] == "never"


def test_lease_status_is_the_binding_state_and_the_time():
    st = lambda state, ends_ts, ends="x": DH.lease_status({"state": state, "ends": ends, "ends_ts": ends_ts}, 1000)
    assert st("active", 2000) == "valid" and st("active", 500) == "expired" and st("active", None, "never") == "valid"
    assert st("abandoned", 2000) == "abandoned" and st("free", 500) == "free" and st("backup", 2000) == "free"
    assert st("released", 500) == "free" and st("expired", 500) == "expired"
    assert st(None, 2000) == "unknown" and st("active", None) == "unknown"


def test_smbstatus_byte_range_locks_are_not_open_files():
    """smbstatus -L prints a second table (Byte range locks) after a blank line: it is not more open files."""
    from lac.core.actions import samba as S
    text = ("\nLocked files:\nPid          Uid        DenyMode   Access      R/W        Oplock           SharePath   Name   Time\n"
            "--------------------------------------------------------------------------------------------------\n"
            "1234         1000       DENY_NONE  0x120089    RDONLY     LEASE(RWH)       /srv/lac-test   a.txt   Sat Dec 12 10:00:00 2026\n\n"
            "Byte range locks:\n   Pid        dev:inode       R/W  start     size      SharePath               Name\n"
            "--------------------------------------------------------------------------------------------------------\n"
            "   1234       803:131         R    0         1         /srv/lac-test           a.txt\n")
    rows = S.parse_smbstatus_locks(text)
    assert len(rows) == 1 and rows[0]["name"] == "a.txt", rows
