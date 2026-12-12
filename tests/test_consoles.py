"""The service consoles replace inline panels of the Infrastructure and sysconf pages; no operation may get lost on the way."""
import re
from pathlib import Path

JS = Path(__file__).resolve().parent.parent / "lac/static/js"

# every action pages/infra.js and pages/sysconf.js offered before the consoles (commit 2e6d701). Do not shorten this list.
ACTIONS = """apache.site_remove apache.site_set db.mariadb_db_create db.mariadb_db_drop db.mariadb_grant db.mariadb_revoke
db.mariadb_user_drop db.mariadb_user_set dhcp.host_remove dhcp.host_set dhcp.subnet_remove dhcp.subnet_set dns.record_add
dns.record_remove dns.zone_add dns.zone_remove infra.check nfs.export_add nfs.export_remove nfs.mount package.install
samba.share_add samba.share_remove samba.user_add samba.user_remove ssh.setting_reset ssh.setting_set ssh.sftp_jail_remove
ssh.sftp_jail_set storage.umount sysctl.set sysctl.unpersist time.allow_add time.allow_remove time.set_ntp time.source_add time.sync_now
time.source_remove timezone.set tomcat.deploy tomcat.undeploy web.site_remove web.site_set""".split()


def test_consoles_keep_actions():
    src = "".join(p.read_text() for d in ("svc", "pages") for p in sorted((JS / d).glob("*.js")))
    missing = [a for a in ACTIONS if f"'{a}'" not in src]
    assert not missing, missing


STATIC_IMPORT = re.compile(r"^import[^\n]*?from\s+'(\.[^']+)'|^import\s+'(\.[^']+)'", re.M)


def _closure(path: Path, seen: set) -> set:
    if path not in seen:
        seen.add(path)
        for a, b in STATIC_IMPORT.findall(path.read_text()):
            _closure((path.parent / (a or b)).resolve(), seen)
    return seen


def test_console_strings_are_loaded_with_the_console():
    """A console module is imported on demand: a key it uses must come from itself, what it imports, or the app shell."""
    shell = _closure(JS / "app.js", set())
    bad = []
    for mod in sorted((JS / "svc").glob("*.js")):
        files = _closure(mod.resolve(), set()) | shell | _closure((JS / "pages/svc.js").resolve(), set())   # svc.js loads them
        defined = set(re.findall(r"'([a-z0-9_]+(?:\.[a-z0-9_]+)+)':\s*\[", "".join(p.read_text() for p in files)))
        used = set(re.findall(r"\bt\('([a-z0-9_]+(?:\.[a-z0-9_]+)+)'", mod.read_text()))
        bad += [f"{mod.name}: {k}" for k in sorted(used - defined)]
    assert not bad, bad
