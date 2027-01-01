"""교재가 있는 한 장치의 CLI와 LAC 조회 모델을 대조해 비식별 필드만 반환한다."""

import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from lac.core.actions import storage, swap
from lac.core.executor import LocalExecutor


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def observe():
    require(os.geteuid() != 0, "일반 사용자로만 실행하세요.")
    ex = LocalExecutor()
    folder = str(ROOT / "docs" / "education")

    def run(*argv):
        result = ex.run(list(argv))
        require(result.returncode == 0, f"{argv[0]} 조회를 확인하세요.")
        return result.stdout.strip()

    def one(rows, message):
        require(len(rows) == 1, message)
        return rows[0]

    mounts = json.loads(run("findmnt", "-J", "-T", folder, "-o", "FSTYPE,MAJ:MIN"))["filesystems"]
    mount = one(mounts, "교재 마운트를 한 항목으로 확인할 수 없습니다.")
    tree = json.loads(run("lsblk", "-J", "-o", "NAME,TYPE,SIZE,PTTYPE,FSTYPE,MOUNTPOINTS,MAJ:MIN"))["blockdevices"]
    pairs = [(d, p) for d in tree if d["type"] == "disk" for p in d.get("children", [])
             if p["type"] == "part" and p["maj:min"] == mount["maj:min"]]
    if len(pairs) != 1:
        print("NOT RUN · 이 비교는 교재가 disk 바로 아래의 단일 part에 있을 때만 지원합니다.", file=sys.stderr)
        return None
    disk, part = pairs[0]
    devices = storage.lsblk(ex)
    parent = one([d for d in devices if d["name"] == disk["name"]], "LAC 모델에서 부모를 대조할 수 없습니다.")
    child = one([p for p in parent.get("children", []) if p["name"] == part["name"]], "자식 장치를 확인하세요.")
    require(parent["type"] == disk["type"] and child["type"] == part["type"], "장치 종류 불일치")
    require(parent["pttype"] == disk["pttype"] and disk["pttype"] in {"gpt", "dos"}, "파티션 표 확인 필요")
    df_type = run("df", "--output=fstype", "--", folder).splitlines()[-1].strip()
    require(df_type == mount["fstype"] == part["fstype"] == child["fstype"], "파일시스템 종류 불일치")
    require(df_type in {"ext4", "xfs", "vfat", "btrfs"}, "지원하는 교재 비교 대상이 아닙니다.")
    print("장치와 분류 일치 · lsblk, findmnt, df, LAC 모델", file=sys.stderr)

    # 원본 fstab, 장치 경로, UUID, 이름, 옵션 문자열은 출력·저장하지 않는다.
    root = ex.run(["findmnt", "--fstab", "--mountpoint", "/", "-J", "-o", "FSTYPE,OPTIONS"])
    configured = [x for x in storage.fstab_entries(ex) if x["target"] == "/"]
    if root.returncode == 0 and len(configured) == 1:
        entry = one(json.loads(root.stdout)["filesystems"], "루트 설정 행 수 확인 필요")
        require(entry["fstype"] == configured[0]["fstype"], "설정 종류 확인 필요")
        for option in ("noauto", "x-systemd.automount"):
            require((option in entry["options"].split(",")) == (option in configured[0]["options"].split(",")),
                    "설정 옵션 확인 필요")
        print("루트 설정 · 종류 및 자동 연결 옵션 두 가지의 포함 여부 일치", file=sys.stderr)
    else:
        print("fstab 대조 NOT RUN · 단일 설정 항목 미확인", file=sys.stderr)
    types = run("swapon", "--noheadings", "--show=TYPE").split()
    active = swap.active(ex)
    if len(types) == len(active) == 1:
        require(active[0]["type"] == types[0] and types[0] in {"file", "partition"}, "스왑 종류 불일치")
        print("활성 스왑 종류 일치", types[0], file=sys.stderr)
    else:
        print("스왑 대조 NOT RUN · 단일 활성 항목 미확인", file=sys.stderr)
    return {"cli": [disk["type"], disk["pttype"], part["type"], df_type],
            "model": {"type": parent["type"], "pttype": parent["pttype"],
                      "children": [{"type": child["type"], "fstype": child["fstype"]}]}}


if __name__ == "__main__":
    result = observe()
    if result is None:
        sys.exit(2)
    print(json.dumps(result))
