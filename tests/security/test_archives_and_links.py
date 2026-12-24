"""Archives, decrypted folders, backups, mirrors and checksum lists: nothing is replaced without a question, a link never decides what is
stored or where something is written, and LAC's own data stays out of reach. With the real tar, zip, 7z, unzip, rsync and gpg."""
import getpass
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import tarfile
import zipfile

import pytest

from lac.core import registry as R
from lac.core.executor import LocalExecutor
from lac.core.runner import Runner

from test_remote_gpg import client, real_ssh, remote, sshd, umask  # noqa: F401  (fixtures; umask applies to every test here)

R.load_all()
ME = getpass.getuser()
PW = "abc 12345"
needs_gpg = pytest.mark.skipif(not shutil.which("gpg"), reason="gpg not installed")
needs_7z = pytest.mark.skipif(not shutil.which("7z"), reason="7z not installed")
needs_rsync = pytest.mark.skipif(not shutil.which("rsync"), reason="rsync not installed")


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A home folder with LAC's own data in it, like on a real machine."""
    home = tmp_path / "home"
    own = home / ".local" / "share" / "lac"
    (own / "state").mkdir(parents=True)
    (own / "lac.db").write_text("ACCOUNTS")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("LAC_DATA_DIR", str(own))
    return Runner(LocalExecutor("/nonexistent"), None, ME, str(own / "state")), tmp_path, home, own


def levels(r):
    return [g["level"] for g in r.guards]


def said(r):
    return r.message + " ".join(g["message"] for g in r.guards) + " ".join(s.stdout + s.stderr for s in r.steps)


def make_tar(path, files, links=()):
    with tarfile.open(path, "w") as t:
        for name, to in links:
            i = tarfile.TarInfo(name)
            i.type, i.linkname = tarfile.SYMTYPE, to
            t.addfile(i)
        for name, text in files.items():
            i = tarfile.TarInfo(name)
            i.size = len(text)
            t.addfile(i, io.BytesIO(text.encode()))
    return path


def gpg(src, out):
    subprocess.run(["gpg", "--batch", "--yes", "--quiet", "--pinentry-mode", "loopback", "--passphrase", PW, "-o", out, "-c", src], check=True)
    return out


# ------------------------------------------------------------------ decrypting a folder
@needs_gpg
def test_decrypting_never_replaces_files_silently(box):
    run, d, _, _ = box
    (d / "work").mkdir()
    (d / "work" / "report.txt").write_text("OLD")
    (d / "work" / "z.txt").write_text("Z")
    (d / "out").mkdir()
    assert run.run("gpg.encrypt", {"sources": [str(d / "work")], "dest_dir": str(d / "out"), "passphrase": PW}).status == "success"
    args = {"source": str(d / "out" / "work.tar.gpg"), "dest_dir": str(d), "passphrase": PW}
    (d / "work" / "report.txt").write_text("NEW, a week of work")
    (d / "work" / "z.txt").unlink()
    r = run.run("gpg.decrypt", args)
    assert r.status == "confirmation_required" and str(d) in said(r)                  # says into which folder it will unpack
    r = run.run("gpg.decrypt", args, confirm=True)
    assert r.status == "failed" and "work/report.txt" in r.message and str(d) in r.message
    assert (d / "work" / "report.txt").read_text() == "NEW, a week of work" and not (d / "work" / "z.txt").exists()      # all or nothing
    assert not [n for n in os.listdir(d) if n.startswith(".lac-tmp")]
    (d / "work" / "report.txt").unlink()                      # an existing folder is no obstacle
    r = run.run("gpg.decrypt", args, confirm=True)
    assert r.status == "success" and (d / "work" / "report.txt").read_text() == "OLD", said(r)


@needs_gpg
def test_decrypted_tar_cannot_reach_lac_data(box):
    run, d, home, own = box
    for n, (files, links) in enumerate([({".local/share/lac/new.db": "EVIL"}, ()), ({"x/new.db": "EVIL"}, [("x", ".local/share/lac")])]):
        src = gpg(make_tar(d / f"e{n}.tar", files, links), d / f"e{n}.tar.gpg")
        r = run.run("gpg.decrypt", {"source": str(src), "dest_dir": str(home), "passphrase": PW}, confirm=True)
        assert r.status == "failed" and "LAC" in r.message, said(r)
        assert not (own / "new.db").exists() and not (home / "x").exists()


@real_ssh
def test_decrypting_twice_on_a_server(remote, tmp_path):  # noqa: F811
    run, manager, src, dest = remote
    assert run.run("gpg.encrypt", {"sources": [str(src / "folder")], "dest_dir": str(dest), "passphrase": PW}).status == "success"
    args = {"source": str(dest / "folder.tar.gpg"), "dest_dir": str(dest), "passphrase": PW}
    assert run.run("gpg.decrypt", args).status == "confirmation_required"
    r = run.run("gpg.decrypt", args, confirm=True)
    assert r.status == "success", said(r)
    (dest / "folder" / "deep" / "x").write_text("NEW")
    r = run.run("gpg.decrypt", args, confirm=True)
    assert r.status == "failed" and "already exist" in said(r) and "folder/deep/x" in said(r)
    assert (dest / "folder" / "deep" / "x").read_text() == "NEW"
    assert sorted(os.listdir(dest)) == ["folder", "folder.tar.gpg"]


# ------------------------------------------------------------------ links and names when an archive is made
FORMATS = ["zip", "tar", "tar.gz", "tar.xz", pytest.param("7z", marks=needs_7z), "zip-aes", "7z-aes"]


def names_in(path, pw=None):
    from lac.core import archive_api as A
    return sorted(m["name"].rstrip("/") for m in A.list_members(str(path), pw))


def copies(path, pw, what):
    """Names of the entries whose content has `what` in it."""
    if path.endswith(".zip"):
        import pyzipper
        with pyzipper.AESZipFile(path) as z:
            z.setpassword((pw or "").encode())
            return [n for n in z.namelist() if what in z.read(n)]
    if path.endswith(".7z"):
        import py7zr
        with py7zr.SevenZipFile(path, password=pw) as z:       # a copy is a regular file of that size
            return [i.filename for i in z.files if i.filename.endswith(".png") and not i.is_symlink]
    with tarfile.open(path) as t:
        return [m.name for m in t if m.isfile() and what in t.extractfile(m).read()]


@pytest.mark.parametrize("mode", [0o755, 0o777])
@pytest.mark.parametrize("fmt", FORMATS)
def test_archive_is_private_and_holds_no_content_from_behind_a_link(box, fmt, mode, monkeypatch):
    """zip and 7z followed a link in the folder and stored a copy of the file it pointed to; the archive was readable by everybody."""
    from lac.core.actions import archive as AR
    run, d, _, _ = box
    (d / "work").mkdir()
    monkeypatch.setattr(AR, "WORK", str(d / "work"))
    (d / "id_key").write_text("SECRET-KEY-" * 50)
    src, out = d / "proj", d / "out"
    src.mkdir()
    out.mkdir()
    out.chmod(mode)
    (src / "a.txt").write_text("text")
    (src / "pic.png").symlink_to("../id_key")
    (src / "abs.png").symlink_to(d / "id_key")
    args = {"sources": [str(src)], "dest_dir": str(out), "name": "x", "format": fmt, "level": 1 if fmt == "tar.gz" else 0}
    if fmt.endswith("aes"):
        args["password"] = PW
    r = run.run("archive.create", args)
    assert r.status == "success", (said(r), [c.output for c in r.checks])
    arc = r.data["output"]
    assert stat.S_IMODE(os.stat(arc).st_mode) == 0o600 and len(os.listdir(out)) == 1
    assert not copies(arc, args.get("password"), b"SECRET-KEY")
    assert "proj/a.txt" in names_in(arc, args.get("password"))
    assert os.listdir(d / "work") == []


@pytest.mark.parametrize("fmt", FORMATS)
def test_archive_never_opens_a_name_that_somebody_took(box, fmt):
    run, d, _, _ = box
    (d / "a.txt").write_text("SECRET")
    (d / "theirs").write_text("")
    out = d / "out"
    out.mkdir()
    out.chmod(0o777)
    ext = {"zip-aes": "zip", "7z-aes": "7z"}.get(fmt, fmt)
    ex, checked = run.executor, []
    exists = LocalExecutor.exists

    def late(path):                     # the name is free when LAC looks, and taken a moment later
        if path == str(out / f"x.{ext}") and not checked:
            checked.append(1)
            os.symlink(d / "theirs", path)
            return False
        return exists(ex, path)
    ex.exists = late
    r = run.run("archive.create", {"sources": [str(d / "a.txt")], "dest_dir": str(out), "name": "x", "format": fmt,
                                   **({"password": PW} if fmt.endswith("aes") else {})})
    assert checked and r.status == "failed" and (d / "theirs").read_text() == "", said(r)


@pytest.mark.parametrize("aid,extra", [("archive.create", {"name": "x", "format": "tar"}), ("archive.create", {"name": "x", "format": "zip"}),
                                       ("backup.create", {"label": "x", "compression": "none"})])
def test_a_link_on_the_way_that_changes_during_the_run(box, aid, extra):
    """The folder is private, but the link that leads there belongs to somebody else, who lets it point to a folder of theirs."""
    run, d, _, _ = box
    (d / "f").write_text("SECRET")
    for n in ("mine", "theirs"):
        (d / n).mkdir()
    link, real = d / "link", LocalExecutor.run
    link.symlink_to(d / "mine")

    def swap(argv, **k):
        if argv[0] in ("tar", "sh", "python3"):
            for n in os.listdir(d / "mine"):
                (d / "theirs" / n).touch()
            link.unlink()
            link.symlink_to(d / "theirs")
        return real(run.executor, argv, **k)
    run.executor.run = swap
    r = run.run(aid, {"sources": [str(d / "f")], "dest_dir": str(link), **extra})
    assert not any(p.stat().st_size for p in (d / "theirs").iterdir()) and r.status == "success", said(r)


@needs_7z
def test_7z_takes_names_as_names(box):
    run, d, _, _ = box
    work = d / "w"
    work.mkdir()
    for n in ("f?", "fB", "@list", "r?.7z", "a*"):
        (work / n).write_text(n)
    r = run.run("archive.create", {"sources": [str(work / n) for n in ("f?", "@list", "a*")], "dest_dir": str(d), "name": "n?", "format": "7z"})
    assert r.status == "success", said(r)
    assert [n.removeprefix("./") for n in names_in(d / "n?.7z")] == ["@list", "a*", "f?"]                 # not fB
    (d / "evil").write_text("EVIL")
    subprocess.run(["7z", "a", "-bd", str(d / "nX.7z"), str(d / "evil")], check=True, capture_output=True)
    (d / "to").mkdir()
    r = run.run("archive.extract", {"archive": str(d / "n?.7z"), "dest_dir": str(d / "to")})
    assert r.status == "success" and sorted(os.listdir(d / "to")) == ["@list", "a*", "f?"], said(r)        # the archive that was checked


@real_ssh
def test_archives_on_a_server(remote, tmp_path):  # noqa: F811
    run, manager, src, dest = remote
    (src / "folder" / "$HOME").write_text("x")
    (src / "folder" / "link").symlink_to("../a.txt")
    for fmt in ("zip", "tar.gz"):
        for mode in (0o755, 0o777):
            dest.chmod(mode)
            r = run.run("archive.create", {"sources": [str(src / "folder")], "dest_dir": str(dest), "name": f"{fmt}-{mode}", "format": fmt})
            assert r.status == "success", said(r)
            assert stat.S_IMODE(os.stat(r.data["output"]).st_mode) == 0o600
            assert "folder/$HOME" in names_in(r.data["output"]) and not copies(r.data["output"], None, b"TOP-SECRET a")


# ------------------------------------------------------------------ LAC's own data
def test_a_link_to_lac_data_is_lac_data(box):
    run, d, home, own = box
    link = d / "link"
    link.symlink_to(own)
    (d / "s").mkdir()
    (d / "s" / "f").write_text("x")
    arc = make_tar(d / "a.tar", {"lac.db": "EVIL"})
    cases = [("archive.create", {"sources": [str(d / "s")], "name": "x", "format": "tar", "dest_dir": str(link)}),
             ("archive.extract", {"archive": str(arc), "dest_dir": str(link)}),
             ("backup.create", {"sources": [str(d / "s")], "label": "x", "dest_dir": str(link / "state")}),
             ("backup.restore", {"archive": str(arc), "target": str(link)})]
    if shutil.which("rsync"):
        cases += [("backup.sync", {"source": str(d / "s"), "dest": str(link), "dry_run": False, "delete": True})]
        (d / "share").symlink_to(home / ".local" / "share")          # holds it
        cases += [("backup.sync", {"source": str(d / "s"), "dest": str(d / "share"), "dry_run": False, "delete": True})]
    for aid, args in cases:
        r = run.run(aid, args, confirm=True)
        assert r.status == "invalid" and "LAC" in r.message, (aid, args, r.status, said(r))
    assert (own / "lac.db").read_text() == "ACCOUNTS" and sorted(os.listdir(own)) == ["lac.db", "state"]


@pytest.mark.parametrize("kind", ["zip", "tar", "link that is there", "link in the archive"])
def test_extracting_above_lac_data(box, kind):
    run, d, home, own = box
    files, links = {"notes.txt": "fine", ".local/share/lac/lac.db": "EVIL"}, ()
    if kind == "link that is there":
        files = {"notes.txt": "fine", "x/lac.db": "EVIL"}
        (home / "x").symlink_to(own)
    if kind == "link in the archive":
        files, links = {"notes.txt": "fine", "x/lac.db": "EVIL"}, [("x", ".local/share/lac")]
    arc = d / ("a.zip" if kind == "zip" else "a.tar")
    if kind == "zip":
        with zipfile.ZipFile(arc, "w") as z:
            for n, t in files.items():
                z.writestr(n, t)
    else:
        make_tar(arc, files, links)
    r = run.run("archive.extract", {"archive": str(arc), "dest_dir": str(home)}, confirm=True)
    assert r.status == "failed" and "deny" in levels(r) and ("itself: x." if "link" in kind else ".local/share/lac") in r.message, said(r)
    assert (own / "lac.db").read_text() == "ACCOUNTS" and not (home / "notes.txt").exists()


def test_a_link_that_leads_out_of_the_folder_is_named(box):
    run, d, _, _ = box
    (d / "to").mkdir()
    (d / "elsewhere").mkdir()
    (d / "to" / "l").symlink_to(d / "elsewhere")
    r = run.run("archive.extract", {"archive": str(make_tar(d / "a.tar", {"l/f": "x"})), "dest_dir": str(d / "to")})
    assert r.status == "confirmation_required" and str(d / "elsewhere") in said(r)


@pytest.mark.parametrize("incremental", [False, True])
def test_a_backup_of_the_whole_home_restores_all_but_lac(box, incremental):
    run, d, home, own = box
    (home / "docs").mkdir()
    (home / "docs" / "a\\b [1] 가.txt").write_text("mine")
    (d / "bk").mkdir()
    r = run.run("backup.create", {"sources": [str(home)], "dest_dir": str(d / "bk"), "label": "h", "incremental": incremental})
    assert r.status == "success", said(r)
    (own / "lac.db").write_text("ACCOUNTS of today")
    (own / "audit.db").write_text("today")
    shutil.rmtree(home / "docs")
    r = run.run("backup.restore", {"archive": r.data["archive"], "target": "/"}, confirm=True, confirm_text="restore")
    assert r.status == "success", (said(r), [c.output for c in r.checks])
    assert (home / "docs" / "a\\b [1] 가.txt").read_text() == "mine"
    assert (own / "lac.db").read_text() == "ACCOUNTS of today" and (own / "audit.db").read_text() == "today"
    assert any(str(own).lstrip("/") in g["message"] for g in r.guards)                # says what it leaves out


def test_an_old_incremental_backup_does_not_delete_lac(box):
    """Incremental tar removes what a folder did not hold when it was saved: LAC's data, if the backup is older than LAC."""
    run, d, home, own = box
    (home / "docs").mkdir()
    (home / "docs" / "a").write_text("mine")
    (d / "bk").mkdir()
    shutil.move(own, d / "aside")
    r = run.run("backup.create", {"sources": [str(home)], "dest_dir": str(d / "bk"), "label": "h", "incremental": True})
    assert r.status == "success"
    shutil.move(d / "aside", own)
    (d / "empty").mkdir()
    args = {"archive": r.data["archive"], "target": "/"}
    r = run.run("backup.restore", args, confirm=True, confirm_text="restore")
    assert (own / "lac.db").exists() and (own / "lac.db").read_text() == "ACCOUNTS"
    assert r.status == "failed" and str(own) in r.message
    assert run.run("backup.restore", {**args, "target": str(d / "empty")}, confirm=True).status == "success"


# ------------------------------------------------------------------ checksum lists
ODD = ["plain", "line\nbreak", "back\\slash", "both\\\n", "a\u2028b", "tab\tb", " lead", "back\\nslash"]


def sums(text):
    from lac.core.actions import backup as B
    return {e["path"]: e["hash"] for e in B._parse_sums(text)}


@pytest.mark.parametrize("where", ["here", "on a server"])
def test_a_file_name_cannot_forge_a_line_of_the_list(box, where):
    from lac.core.actions import backup as B
    run, d, _, _ = box
    tree, lst = d / "tree", d / "list"
    (tree / f"x\n{'0' * 64}  ").mkdir(parents=True)
    forged = tree / f"x\n{'0' * 64}  " / "passwd"
    forged.write_text("evil")
    for n in ODD:
        (tree / n).write_text(n)
    if where == "here":
        r = run.run("integrity.baseline_create", {"directory": str(tree), "baseline": str(lst)})
        assert r.status == "success", (said(r), [c.output for c in r.checks])
        r = run.run("integrity.baseline_check", {"baseline": str(lst)})
        assert r.status == "success" and {x["path"] for x in r.data["lines"]} == {str(forged), *(str(tree / n) for n in ODD)}, said(r)
    else:
        subprocess.run(["python3", "-c", B.SUMS_PY, "sha256", str(lst), "tree", str(tree)], check=True)
    assert subprocess.run(["sha256sum", "-c", "--strict", "--quiet", str(lst)]).returncode == 0
    assert sums(lst.read_text()) == {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in [forged, *(tree / n for n in ODD)]}


def test_lists_made_by_sha256sum_are_read(tmp_path):
    files = [str(tmp_path / n) for n in ODD]
    for f in files:
        open(f, "w").close()
    for opt in ("--text", "--binary"):
        assert set(sums(subprocess.run(["sha256sum", opt, "--", *files], capture_output=True, text=True, check=True).stdout)) == set(files)


@pytest.mark.parametrize("aid,args,field", [("integrity.hash", {}, "save_to"), ("integrity.baseline_create", {}, "baseline")])
def test_a_list_is_never_written_through_a_link(box, aid, args, field):
    run, d, _, _ = box
    (d / "t").mkdir()
    (d / "t" / "f").write_text("x")
    args = {"paths": [str(d / "t" / "f")]} if aid == "integrity.hash" else {"directory": str(d / "t")}
    (d / "thesis").write_text("KEEP")
    lst = d / "SUMS"
    lst.symlink_to(d / "thesis")
    r = run.run(aid, {**args, field: str(lst)})
    assert r.status == "confirmation_required" and str(d / "thesis") in said(r)                # the question names the real file
    r = run.run(aid, {**args, field: str(lst)}, confirm=True)
    assert r.status == "success" and (d / "thesis").read_text() == "KEEP" and not lst.is_symlink(), said(r)
    lst.chmod(0o640)
    assert run.run(aid, {**args, field: str(lst)}, confirm=True).status == "success"
    assert stat.S_IMODE(lst.stat().st_mode) == 0o640 and sorted(os.listdir(d)) == ["SUMS", "home", "t", "thesis"]


def test_a_list_on_a_server_is_never_written_through_a_link(tmp_path):
    from lac.core.actions import backup as B
    (tmp_path / "f").write_text("x")
    (tmp_path / "thesis").write_text("KEEP")
    (tmp_path / "SUMS").symlink_to(tmp_path / "thesis")
    subprocess.run(["python3", "-c", B.SUMS_PY, "sha256", str(tmp_path / "SUMS"), "files", str(tmp_path / "f")], check=True)
    assert (tmp_path / "thesis").read_text() == "KEEP" and (tmp_path / "SUMS").read_text().endswith(f"  {tmp_path / 'f'}\n")
    assert sorted(os.listdir(tmp_path)) == ["SUMS", "f", "thesis"]


# ------------------------------------------------------------------ rsync --delete
@needs_rsync
@pytest.mark.skipif(os.getuid() == 0, reason="root can read everything")
def test_deletions_are_named_even_when_rsync_cannot_read_everything(box):
    run, d, _, _ = box
    for p in ("src/a", "src/z/locked/f", "dst/a", "dst/only-copy"):
        (d / p).parent.mkdir(exist_ok=True, parents=True)
        (d / p).write_text(p)
    (d / "src" / "z" / "locked").chmod(0)
    args = {"source": str(d / "src"), "dest": str(d / "dst"), "delete": True, "dry_run": False}
    r = run.run("backup.sync", args)
    assert r.status == "confirmation_required" and "only-copy" in said(r) and "locked" in said(r)
    assert (d / "dst" / "only-copy").exists()
    (d / "dst" / "only-copy").unlink()
    r = run.run("backup.sync", args)               # nothing to delete, but the list cannot be trusted
    assert r.status == "confirmation_required" and "locked" in said(r)
    (d / "src" / "z" / "locked").chmod(0o700)
    r = run.run("backup.sync", args)
    assert r.status == "success" and run.run("backup.sync", args).status == "no_change"


def test_manifest_and_list_formats_did_not_change(box):
    run, d, _, _ = box
    (d / "s").mkdir()
    (d / "s" / "f").write_text("x")
    r = run.run("backup.create", {"sources": [str(d / "s")], "dest_dir": str(d), "label": "x"})
    assert json.load(open(r.data["manifest"]))["entries"] == 2
    assert open(r.data["sha"]).read().split("  ")[1].strip() == os.path.basename(r.data["archive"])


# ------------------------------------------------------------------ found when the corrections above were reviewed
def test_a_zip_written_into_the_folder_it_packs_comes_to_an_end(box):
    r, tmp, *_ = box
    d = tmp / "share"
    d.mkdir()
    d.chmod(0o1777)
    for i in range(8):
        (d / f"f{i}").write_bytes(os.urandom(200_000))
    a = {"sources": [str(d)], "dest_dir": str(d), "name": "o", "format": "zip"}
    planned = [s.argv for s in R.get("archive.create").plan(R.get("archive.create").validate(a, r.ctx()), r.ctx())]
    assert not any(str(d / "o.zip") in s and "zip" in s for s in planned), "zip must not see its own output"
    r.run("archive.create", a, confirm=True)
    assert 1_600_000 < (d / "o.zip").stat().st_size < 1_700_000 and stat.S_IMODE((d / "o.zip").stat().st_mode) == 0o600
    assert len(zipfile.ZipFile(d / "o.zip").namelist()) == 9 and not [x for x in os.listdir("/var/tmp") if x.startswith(".lac-tmp-")]


@pytest.mark.parametrize("fmt", ["zip", "tar.gz", pytest.param("7z", marks=needs_7z)])
def test_links_whose_content_is_not_stored_are_named(box, fmt):
    r, tmp, *_ = box
    (tmp / "disk").mkdir()
    (tmp / "disk" / "report").write_text("x")
    (tmp / "docs").symlink_to("disk")
    d = tmp / "site"
    d.mkdir()
    (d / "a").write_text("a")
    (d / "in").symlink_to("a")
    p = lambda *names: r.preview("archive.create", {"sources": [str(tmp / n) for n in names], "dest_dir": str(tmp), "name": "o", "format": fmt})
    assert p("site")["guards"] == []
    (d / "style").symlink_to("../disk/report")
    g = p("site")["guards"]
    assert [x["level"] for x in g] == ["warn"] and "style" in g[0]["message"] and "/in" not in g[0]["message"]
    g = p("docs")["guards"]
    assert [x["level"] for x in g] == ["confirm"] and str(tmp / "docs") in g[0]["message"]


def test_a_link_to_lac_in_a_home_does_not_stop_its_restore(box):
    r, tmp, home, own = box
    (home / "note").write_text("old")
    (home / "lac-data").symlink_to(own)
    (home / "db").symlink_to(own / "lac.db")
    t = tmp / "b.tar"
    subprocess.run(["tar", "-cf", t, "-C", tmp, "--exclude=home/.local", "home"], check=True)
    (tmp / "b.tar.sha256").write_text(f"{hashlib.sha256(t.read_bytes()).hexdigest()}  b.tar\n")
    (home / "note").write_text("new")
    res = r.run("backup.restore", {"archive": str(t), "target": str(tmp)}, confirm=True)
    assert res.status == "success", said(res)
    assert (home / "note").read_text() == "old" and (own / "lac.db").read_text() == "ACCOUNTS" and os.readlink(home / "lac-data") == str(own)


def test_a_link_that_gives_way_to_a_folder_is_called_so(box):
    r, tmp, *_ = box
    d, disk = tmp / "d", tmp / "disk"
    d.mkdir(), disk.mkdir()
    (d / "docs").symlink_to(disk)
    src = tmp / "src" / "docs"
    src.mkdir(parents=True)
    (src / "new").write_text("n")
    t = tmp / "a.tar"
    subprocess.run(["tar", "-cf", t, "-C", tmp / "src", "docs"], check=True)
    for action, a in (("archive.extract", {"archive": str(t), "dest_dir": str(d)}), ("backup.restore", {"archive": str(t), "target": str(d)})):
        text = " ".join(g["message"] for g in r.preview(action, a)["guards"])
        assert "puts a real folder in the place" in text and "leads out of it" not in text, action
    r.run("archive.extract", {"archive": str(t), "dest_dir": str(d)}, confirm=True)
    assert not (d / "docs").is_symlink() and (d / "docs" / "new").exists() and not list(disk.iterdir())          # as it was said


def test_only_a_folder_that_comes_first_takes_the_place_of_a_link(box):
    """A crafted archive can name the file before its folder: tar then writes through the link."""
    from lac.core.actions.archive import made_first
    assert made_first([("a/", True), ("a/b/", True), ("a/b/c", False)]) == {"a", "a/b"}
    assert made_first([("a/b", False), ("a/", True)]) == set()
    r, tmp, home, own = box
    d = tmp / "d"
    d.mkdir()
    (d / "x").symlink_to(own)
    t = tmp / "evil.tar"
    with tarfile.open(t, "w") as f:
        i = tarfile.TarInfo("x/lac.db")
        i.size = 1
        f.addfile(i, io.BytesIO(b"!"))
        i = tarfile.TarInfo("x")
        i.type = tarfile.DIRTYPE
        f.addfile(i)
    res = r.run("archive.extract", {"archive": str(t), "dest_dir": str(d)}, confirm=True)
    assert "deny" in levels(res) and (own / "lac.db").read_text() == "ACCOUNTS"


@pytest.mark.parametrize("which", ["lac", "local"])
@pytest.mark.parametrize("action", ["archive.extract", "backup.restore"])
def test_the_link_that_leads_to_lacs_data_never_gives_way(box, which, action):
    """LAC's data was moved to another disk; the archive is from the time when it was a real folder."""
    r, tmp, home, own = box
    t = tmp / "home.tar"
    (own / "lac.db").write_text("OLD")
    (home / "note").write_text("old")
    subprocess.run(["tar", "-cf", t, "-C", tmp, "home"], check=True)
    (tmp / "home.tar.sha256").write_text(f"{hashlib.sha256(t.read_bytes()).hexdigest()}  home.tar\n")
    (own / "lac.db").write_text("LIVE")
    (home / "note").write_text("new")
    moved = own if which == "lac" else home / ".local"
    shutil.move(moved, tmp / "disk")
    moved.symlink_to(tmp / "disk")
    r.run(action, {"archive": str(t), "target" if "restore" in action else "dest_dir": str(tmp)}, confirm=True)
    assert (own / "lac.db").read_text() == "LIVE" and moved.is_symlink()
    assert (home / "note").read_text() == ("old" if "restore" in action else "new")                    # the rest is restored; unpacking is refused as a whole


@pytest.mark.parametrize("make", [
    lambda t, f: (t(".//y/", tarfile.SYMTYPE, ".local/share"), f("y/./lac/lac.db")), lambda t, f: (t("y", tarfile.SYMTYPE, ".local/share/lac"), f("./y//lac.db")),
    lambda t, f: (t("h", tarfile.LNKTYPE, "there"), f("h/lac.db")), lambda t, f: f("./there/./lac.db")])
def test_other_spellings_and_hard_links_do_not_reach_lacs_data(box, make):
    r, tmp, home, own = box
    (home / "there").symlink_to(own)
    p = tmp / "evil.tar"
    with tarfile.open(p, "w") as f:
        def entry(name, kind, to=""):
            i = tarfile.TarInfo(name)
            i.type, i.linkname, i.size = kind, to, 0 if to else 4
            f.addfile(i, None if to else io.BytesIO(b"EVIL"))
        make(entry, lambda n: entry(n, tarfile.REGTYPE))
    (tmp / "evil.tar.sha256").write_text(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  evil.tar\n")
    for action, key in (("archive.extract", "dest_dir"), ("backup.restore", "target")):
        res = r.run(action, {"archive": str(p), key: str(home)}, confirm=True)
        assert (own / "lac.db").read_text() == "ACCOUNTS" and ("deny" in levels(res) or "restore" in action), action
