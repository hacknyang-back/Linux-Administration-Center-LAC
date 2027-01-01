"""일반 사용자 전용. 새 임시 폴더만 조작하고 화면의 읽기 모델과 대조한다."""

import os
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from lac.core.executor import LocalExecutor
from lac.core.queries import accounts, files


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def observe():
    require(os.geteuid() != 0, "일반 사용자로만 실행하세요.")
    ex = LocalExecutor()

    def run(*argv):
        result = ex.run(list(map(str, argv)))
        require(result.returncode == 0, f"{argv[0]} 명령을 확인하세요.")
        return result.stdout.strip()

    username = run("id", "-un")
    uid, gid = run("id", "-u"), run("id", "-g")
    db = run("getent", "passwd", uid).split(":")
    user = accounts.user(ex, username)
    require(user and int(db[2]) == user["uid"] and int(db[3]) == user["gid"], "사용자 조회 불일치")
    group = accounts.group_entries(ex, db[3])
    require(group and group[0]["gid"] == user["gid"], "기본 그룹 확인 불가")
    print("계정 조회와 LAC 조회 모델 일치 · 유효 UID 및 기본 GID 대조", [uid, gid] == db[2:4])
    print("셸과 계정 조회의 그룹 집합 일치", set(run("id", "-G").split()) == set(run("id", "-G", username).split()))
    print("기본 그룹의 명시적 멤버 목록에 포함", username in group[0]["members"])

    def inspect(path, mode):
        entry = files.detail(ex, str(path), username, set(run("id", "-Gn").split()))
        symbolic = run("ls", "-ld", "--", path).split()[0][:10]
        require(run("stat", "-c", "%a", "--", path).zfill(4) == mode == entry["mode_octal"], "모드 불일치")
        require(entry["mode_symbolic"] == symbolic, "권한 문자열 불일치")
        print("stat · ls · LAC 파일 상세 모델", mode, symbolic)
        return entry

    with tempfile.TemporaryDirectory(prefix="lac-test-permissions-") as scratch:
        parent = Path(scratch) / "box"
        note = parent / "note"
        old = os.umask(0o027)
        try:
            parent.mkdir(mode=0o777)
            note.touch(mode=0o666, exist_ok=False)
        finally:
            os.umask(old)
        inspect(parent, "0750")
        original = inspect(note, "0640")
        require(original["uid"] == int(uid), "임시 파일의 UID 불일치")
        if original["gid"] == int(gid):
            run("chown", uid + ":" + gid, "--", note)
            require(run("stat", "-c", "%u:%g", "--", note) == uid + ":" + gid, "소유권 확인 불가")
            print("chown 동일 소유자·그룹 재지정 후 값 유지")
        else:
            print("chown NOT RUN · 부모에서 상속한 그룹")
        try:
            run("chmod", "0600", "--", parent)
            inspect(parent, "0600")
            require(note.name in run("ls", "-1", "--", parent).splitlines(), "이름 목록 확인 불가")
            try:
                note.read_bytes()
            except PermissionError:
                print("부모 0600 · 이름 열람 가능, 경로로 내용 읽기 거부")
            else:
                raise RuntimeError("예상과 다른 경로 접근 결과")
            run("chmod", "0500", "--", parent)
            inspect(parent, "0500")
            with note.open("ab") as stream:
                stream.write(b"x")
            try:
                (parent / "new").touch(exist_ok=False)
            except PermissionError:
                print("부모 0500 · 기존 내용 쓰기 가능, 새 항목 추가 거부")
            else:
                raise RuntimeError("예상과 다른 항목 생성 결과")
        finally:
            run("chmod", "0700", "--", parent)
        run("chmod", "0440", "--", note)
        inspect(note, "0440")
        note.rename(parent / "renamed").rename(note)
        print("부모 0700 · 파일 0440의 이름 변경 가능")
        if ex.which("getfacl") and ex.which("setfacl"):
            run("setfacl", "-m", "g::rw-,m::r--", "--", note)
            acl = inspect(note, "0440")["acl"]
            require(acl and all(x in acl for x in ("group::rw-", "mask::r--", "effective:r--")), "ACL 마스크 확인 필요")
            print("그룹 rw- · ACL 마스크 r-- · 유효 r--")
        else:
            print("ACL NOT RUN · 도구 없음")
        run("chmod", "3770", "--", parent)
        inspect(parent, "3770")
        print("공유 디렉터리와 현재 유효 GID 일치", parent.stat().st_gid == int(gid))
        child = parent / "child"
        child.mkdir()
        require(child.stat().st_gid == parent.stat().st_gid and child.stat().st_mode & 0o2000, "SGID 상속 확인 필요")
        print("하위 디렉터리 GID 일치와 SGID 비트 상속 확인")
    require(not os.path.exists(scratch), "임시 디렉터리 정리 확인 필요")


if __name__ == "__main__":
    observe()
