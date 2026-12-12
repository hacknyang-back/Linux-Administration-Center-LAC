"""scripts/compare_consoles.py: what counts as 'same', 'timing' or 'unverified' when a console is compared with the server."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("compare_consoles", Path(__file__).resolve().parents[1] / "scripts" / "compare_consoles.py")
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


def test_nothing_unread_is_ever_the_same():
    assert C.judge(None, ["a"]) == C.UNVERIFIED and C.judge(["a"], None) == C.UNVERIFIED and C.judge(None, None) == C.UNVERIFIED


def test_values_are_compared_not_their_order():
    assert C.judge({"b", "a"}, {"a", "b"}) == C.SAME and C.judge([], []) == C.SAME
    assert C.judge(["a"], ["b"]) == C.DIFFERS
    assert C.judge(3, 4, volatile=True) == C.TIMING


def test_apache_names_from_both_vhost_layouts():
    single = "VirtualHost configuration:\n*:80                   127.0.1.1 (/etc/apache2/sites-enabled/000-default.conf:1)\n"
    named = ("*:443                  is a NameVirtualHost\n         default server a.lab (/x.conf:1)\n"
             "         port 443 namevhost a.lab (/x.conf:1)\n         port 443 namevhost b.lab (/y.conf:1)\n")
    assert C.apache_names(single) == {"127.0.1.1"} and C.apache_names(named) == {"a.lab", "b.lab"}


def test_console_site_names_use_the_keys_of_each_server():
    nginx = [{"server_name": ["a.lab", "_"], "file": "/x"}, {"server_name": [], "file": "/y"}]
    apache = [{"name": "127.0.1.1", "aliases": [], "addr": "*:80"}]
    assert C.console_names(nginx) == {"a.lab"} and C.console_names(apache) == {"127.0.1.1"}


def test_listening_ports_from_ss_and_names_from_the_config_tools():
    ss = "LISTEN 0 4096 127.0.0.53%lo:53 0.0.0.0:*\nLISTEN 0 511 *:80 *:*\nLISTEN 0 128 [::]:22 [::]:*\n"
    assert C.listening_ports(ss) == {"53", "80", "22"}
    assert C.smb_shares("[global]\n\tworkgroup = X\n[lac-lab]\n\tpath = /srv/x\n[printers]\n") == {"lac-lab", "printers"}
    assert C.export_paths("/srv/nfs/a  192.168.0.0/24(sync,rw)\n/srv/nfs/b  *(ro)\n") == {"/srv/nfs/a", "/srv/nfs/b"}
    assert C.zone_names("lab.test IN master\n127.in-addr.arpa IN master\n. IN hint\n") == {"lab.test", "127.in-addr.arpa", "."}
    assert C.dhcp_subnets("# subnet 1.1.1.0 netmask 255.0.0.0 {\nsubnet 10.199.0.0 netmask 255.255.255.0 {\n}\n") == {"10.199.0.0/24"}


def test_nginx_listen_lines_compare_what_a_name_of_underscore_cannot():
    """Every default site is `server_name _`: names alone gave '(none) == (none)' with two sites on the real node."""
    dump = "server {\n\tlisten 80 default_server;\n\tlisten [::]:80  default_server;\n\tserver_name _;\n}\n#\tlisten 110;\nserver { listen 8083; }\n"
    want = {"80 default_server", "[::]:80 default_server", "8083"}
    assert C.nginx_listens(dump) == want
    assert C.console_listens([{"listen": ["80 default_server", "[::]:80  default_server"]}, {"listen": ["8083"]}]) == want


def test_link_names_addresses_and_listening_ports_from_the_ip_and_ss_tools():
    links = "1: lo: <LOOPBACK,UP> mtu 65536\n2: ens32: <BROADCAST> mtu 1500\n5: veth1@if4: <BROADCAST> mtu 1500\n"
    addr = "1: lo    inet 127.0.0.1/8 scope host lo\n2: ens32    inet 192.168.111.100/24 brd 192.168.111.255 scope global ens32\n"
    ss = "udp   UNCONN 0 0 127.0.0.53%lo:53 0.0.0.0:*\ntcp   LISTEN 0 128 [::]:22 [::]:*\n"
    assert C.link_names(links) == {"lo", "ens32", "veth1"}
    assert C.ipv4_addrs(addr) == {"127.0.0.1/8", "192.168.111.100/24"}
    assert C.proto_ports(ss) == {"udp/53", "tcp/22"}


def test_device_names_include_partitions_nested_under_their_disk():
    devs = [{"name": "sda", "children": [{"name": "sda1"}, {"name": "sda3", "children": [{"name": "dm-0"}]}]}, {"name": "loop0"}]
    assert C.device_names(devs) == {"sda", "sda1", "sda3", "dm-0", "loop0"}
