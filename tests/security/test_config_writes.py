"""What root writes into configuration files and into Tomcat's folder: from which file, with which permissions, with which names."""
import getpass
import os
import stat
from types import SimpleNamespace as N

import pytest

from lac.core import managed
from lac.core import registry as R
from lac.core import validators as V
from lac.core.actions import dns, tomcat
from lac.core.executor import LocalExecutor
from lac.core.models import ExecResult

R.load_all()
ZONE = "$TTL 60\n@ IN SOA ns. root. ( 5 ; serial\n 60 60 60 60 )\n@ IN NS ns.\n"
def mode(p): return stat.S_IMODE(os.stat(p, follow_symlinks=False).st_mode)


class Validator:
    """Stands for named-checkzone, which gets the name of the candidate. It looks at the candidate and can change the folder meanwhile."""
    def __init__(self, meanwhile=lambda: None): self.seen, self.meanwhile = [], meanwhile
    def run(self, argv, **k):
        self.seen.append((mode(argv[-1]), open(argv[-1], "rb").read()))
        self.meanwhile()
        return ExecResult("exec", " ".join(argv), argv, 0)


def bump(ex, path): return dns.bump_local(ex, path, 5, "lab.test")
def block(ex, path): return managed.apply_local(ex, path, "rr www", "www IN A 192.0.2.1", ["named-checkzone", "lab.test", "%s"], c=";")


@pytest.fixture(params=[bump, block])
def edit(request): return request.param


def test_the_original_is_not_read_through_a_link(tmp_path, edit):
    """/var/lib/bind belongs to the bind group: its account can put a link to /usr/bin/su where the zone file was."""
    tool, zone = tmp_path / "su", tmp_path / "db.lab"
    tool.write_text(ZONE)
    tool.chmod(0o4755)
    zone.symlink_to(tool)
    ex = Validator()
    with pytest.raises(RuntimeError, match="symbolic link"):
        edit(ex, str(zone))
    assert not ex.seen and sorted(p.name for p in tmp_path.iterdir()) == ["db.lab", "su"]


def test_the_new_file_is_never_setuid(tmp_path, edit):
    zone, ex = tmp_path / "db.lab", Validator()
    zone.write_text(ZONE)
    zone.chmod(0o6755)
    edit(ex, str(zone))
    assert ex.seen[0][0] == 0o755 and mode(zone) == 0o755


def test_a_file_that_changes_meanwhile_is_not_replaced(tmp_path, edit):
    zone, other = tmp_path / "db.lab", tmp_path / "other"
    zone.write_text(ZONE)
    other.write_text("somebody else's new version")
    with pytest.raises(RuntimeError, match="changed"):
        edit(Validator(lambda: os.replace(other, zone)), str(zone))
    assert zone.read_text() == "somebody else's new version" and not (tmp_path / "db.lab.lac-new").exists()


@pytest.mark.parametrize("open_to_others", [True, False])
def test_a_link_among_the_folders_counts_only_where_nobody_else_can_make_one(tmp_path, edit, open_to_others):
    real, shared = tmp_path / "real", tmp_path / "shared"
    real.mkdir(), shared.mkdir()
    (real / "db.lab").write_text(ZONE)
    (shared / "zones").symlink_to(real)
    shared.chmod(0o777 if open_to_others else 0o755)
    if open_to_others:
        with pytest.raises(RuntimeError, match="symbolic link"):
            edit(Validator(), str(shared / "zones" / "db.lab"))
        assert (real / "db.lab").read_text() == ZONE
    else:
        edit(Validator(), str(shared / "zones" / "db.lab"))
        assert (real / "db.lab").read_text() != ZONE


def test_line_ends_and_bytes_outside_the_block_stay(tmp_path):
    conf = tmp_path / "x.conf"
    conf.write_bytes(b"a = 1\r\n# caf\xe9\r\n")
    managed.apply_local(None, str(conf), "k", "b = 2")
    assert conf.read_bytes() == b"a = 1\r\n# caf\xe9\r\n# BEGIN LAC k\nb = 2\n# END LAC k\n"


# ------------------------------------------------------------------ folder names
def ctx():
    return N(executor=N(stat=lambda p: {"type": "dir"}, which=lambda n: "/x", run=lambda *a, **k: ExecResult("exec", "", [], 1), read_text=lambda p: "",
                        exists=lambda p: False), in_helper=False, app_user="u", lang="en")


NAMES = [("web.site_set", "root", {"name": "a", "root": 0}), ("apache.site_set", "root", {"name": "a", "root": 0}),
         ("nfs.export_add", "path", {"path": 0, "clients": ["10.0.0.1"]}), ("samba.share_add", "path", {"name": "a", "path": 0})]


@pytest.mark.parametrize("aid,field,args", NAMES)
@pytest.mark.parametrize("bad", ["/srv/a;}server{listen\t81", "/srv/a\t*(rw,no_root_squash)", "/srv/a$x", "/srv/a#b", "/srv/a*", "/srv/a\\", "/srv/a\"", "/srv/a'",
                                 "/srv/[ab]", "/srv/a\u00a0b", "/srv/a\r", "/srv/%U", "/srv/a b"])
def test_a_folder_name_cannot_add_to_the_configuration(aid, field, args, bad):
    with pytest.raises(V.ValidationError) as e:
        R.get(aid).validate({k: bad if v == 0 and v is not False else v for k, v in args.items()}, ctx())
    assert e.value.field == field


@pytest.mark.parametrize("aid,field,args", NAMES)
@pytest.mark.parametrize("good", ["/srv/자료실/3학년_1반", "/srv/자료", "/srv/www.example.org-2", "/srv/a@b+c,d=e~1:x", "/srv/été"])
def test_ordinary_folder_names_stay_allowed(aid, field, args, good):
    assert R.get(aid).validate({k: good if v == 0 and v is not False else v for k, v in args.items()}, ctx())[field] == good


# ------------------------------------------------------------------ Tomcat
@pytest.fixture
def deploy(tmp_path, monkeypatch):
    apps = tmp_path / "webapps"
    apps.mkdir()
    monkeypatch.setattr(tomcat, "WEBAPPS", str(apps))
    me = getpass.getuser()

    def run(war):
        step = tomcat._deploy_plan({"war": str(war), "app": "shop"}, N(executor=N(exists=lambda p: True)))[0]
        return LocalExecutor("/x").run([me if a == "tomcat" else a for a in step.argv])
    return run, apps


def test_a_war_file_is_copied_for_tomcat_only(tmp_path, deploy):
    run, apps = deploy
    war = tmp_path / "a.war"
    war.write_bytes(b"PK\0\xff" * 9999)
    war.chmod(0o600)
    r = run(war)
    assert r.returncode == 0, r.stderr
    assert (apps / "shop.war").read_bytes() == war.read_bytes() and mode(apps / "shop.war") == 0o640 and len(list(apps.iterdir())) == 1


def test_a_link_in_place_of_the_war_file_is_not_followed(tmp_path, deploy):
    run, apps = deploy
    (tmp_path / "shadow").write_text("root only")
    (tmp_path / "a.war").symlink_to(tmp_path / "shadow")
    r = run(tmp_path / "a.war")
    assert r.returncode != 0 and "symbolic link" in r.stderr and not list(apps.iterdir())


@pytest.mark.parametrize("what", ["link", "folder"])
def test_what_is_not_a_file_in_webapps_is_not_replaced(tmp_path, deploy, what):
    run, apps = deploy
    (tmp_path / "a.war").write_text("PK")
    (tmp_path / "victim").mkdir()
    (apps / "shop.war").symlink_to(tmp_path / "victim") if what == "link" else (apps / "shop.war").mkdir()
    r = run(tmp_path / "a.war")
    assert r.returncode != 0 and "Nothing was deployed" in r.stderr and not list((tmp_path / "victim").iterdir()) and len(list(apps.iterdir())) == 1
