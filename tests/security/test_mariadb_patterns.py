"""The database name in GRANT is a LIKE pattern: a grant on shop_1 also opened shopA1, and `mysq_` opened the system database
`mysql` although LAC refuses that one. Set LAC_TEST_MARIADB=1 to run the statements on a local throwaway MariaDB (root, unix socket)."""
import os
import subprocess
from types import SimpleNamespace as N

import pytest

from lac.core import registry as R

R.load_all()
A = {"user": "lac_t", "host": "localhost", "database": "lact_1", "privileges": "readwrite"}
C = N(executor=N())


def test_grant_names_exactly_one_database():
    for db, want in (("shop_1", "`shop\\_1`.*"), ("mysq_", "`mysq\\_`.*"), ("shop", "`shop`.*")):
        assert f"ON {want} TO" in R.get("db.mariadb_grant").plan({**A, "database": db}, C)[0].argv[-1]


def test_check_accepts_only_the_exact_grant():
    ok = R.get("db.mariadb_grant").verify(A, C)[0].expect
    out = lambda name: N(returncode=0, stdout=f"GRANT USAGE ON *.* TO `lac_t`@`localhost`\nGRANT SELECT, INSERT, UPDATE, DELETE ON `{name}`.* TO `lac_t`@`localhost`\n")
    assert ok(out("lact\\\\_1")) and ok(out("lact\\_1")) and not ok(out("lact_1"))
    gone = R.get("db.mariadb_revoke").verify(A, C)[0].expect
    assert not gone(out("lact\\\\_1")) and not gone(out("lact_1")) and gone(out("other"))


def test_a_listed_grant_carries_the_plain_name():
    """The console lists mysql.db and passes the name on to the revoke action."""
    from lac.core.actions.mariadb import _db, listed_db
    for stored in ("shop\\\\_1", "shop\\_1", "shop_1"):
        assert _db(listed_db(stored), None) == "shop_1"
    assert listed_db("shop") == "shop"


def test_the_console_lists_plain_names(tmp_data, monkeypatch):
    from fastapi.testclient import TestClient
    from lac.config import load_settings
    from lac.core.actions import web as WB
    from lac.core.executor import LocalExecutor
    from lac.core.runner import Runner
    from lac.web.app import create_app
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_data))
    real_which = LocalExecutor.which
    monkeypatch.setattr(LocalExecutor, "which", lambda self, n: "/usr/bin/mariadb" if n == "mariadb" else real_which(self, n))
    s = load_settings()
    s.helper_path = "/nonexistent/lac-helper"
    c = TestClient(create_app(s), base_url=f"http://127.0.0.1:{s.port}")
    c.post("/api/setup", json={"username": "admin", "password": "Test-Password-1"})
    n = next(i for i, q in enumerate(WB.MARIADB_SQL) if "FROM mysql.db" in q)
    steps = [N(display="mariadb", returncode=0, stdout="app\tlocalhost\tshop\\\\_1\tread\n" if i == n else "", stderr="") for i in range(len(WB.MARIADB_SQL) + 1)]
    monkeypatch.setattr(Runner, "read", lambda self, *a, **k: N(status="success", steps=steps, message="", to_dict=lambda: {}))
    assert c.get("/api/infra/mariadb").json()["grants"] == [{"user": "app", "host": "localhost", "db": "shop_1", "level": "read"}]


@pytest.mark.skipif(not os.environ.get("LAC_TEST_MARIADB"), reason="needs a throwaway MariaDB")
def test_on_a_real_server():
    q = lambda s, *u: subprocess.run(["mariadb", *u, "-N", "-B", "-e", s], capture_output=True, text=True)
    run = lambda aid: [subprocess.run(s.argv, capture_output=True, text=True) for s in R.get(aid).plan(A, C)]
    clean = "DROP DATABASE IF EXISTS lact_1; DROP DATABASE IF EXISTS lactA1; DROP USER IF EXISTS 'lac_t'@'localhost'"
    q(clean)
    try:
        assert q("CREATE DATABASE lact_1; CREATE DATABASE lactA1; CREATE TABLE lact_1.t(i int); CREATE TABLE lactA1.t(i int); "
                 "CREATE USER 'lac_t'@'localhost' IDENTIFIED BY 'x1'").returncode == 0
        me = ("-ulac_t", "-px1")
        assert all(r.returncode == 0 for r in run("db.mariadb_grant"))
        assert q("SELECT * FROM lact_1.t", *me).returncode == 0
        assert q("SELECT * FROM lactA1.t", *me).returncode != 0, "the neighbour database is open"
        from lac.core.actions.mariadb import listed_db
        assert listed_db(q("SELECT Db FROM mysql.db WHERE User='lac_t'").stdout.strip()) == "lact_1"
        chk = R.get("db.mariadb_grant").verify(A, C)[0]
        assert chk.expect(subprocess.run(chk.argv, capture_output=True, text=True))
        q("GRANT SELECT ON `lact_1`.* TO 'lac_t'@'localhost'")           # as an earlier LAC wrote it
        assert all(r.returncode == 0 for r in run("db.mariadb_revoke"))
        assert q("SELECT * FROM lact_1.t", *me).returncode != 0 and q("SELECT * FROM lactA1.t", *me).returncode != 0
        chk = R.get("db.mariadb_revoke").verify(A, C)[0]
        assert chk.expect(subprocess.run(chk.argv, capture_output=True, text=True))
    finally:
        q(clean)
