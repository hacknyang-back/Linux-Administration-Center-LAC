"""Who is listening on LAC's port. While LAC is stopped, any account of the machine can listen on 127.0.0.1:18710 and show a page
that looks like LAC's; an answer from the port is therefore no proof that LAC runs. The kernel knows whose socket it is."""
from __future__ import annotations

import os
import socket
import struct
from pathlib import Path

LISTEN = "0A"


def _hex(packed: bytes) -> str:
    """An address as /proc/net/tcp and tcp6 write it: 32-bit words in the byte order of this machine."""
    return "".join(f"{x:08X}" for x in struct.unpack(f"={len(packed) // 4}I", packed))


def _reaches_us(addr: str) -> bool:
    v4 = _hex(socket.inet_aton("127.0.0.1"))
    return addr in (v4, "0" * 8, "0" * 32, _hex(socket.inet_pton(socket.AF_INET6, "::ffff:127.0.0.1")))


def listeners(port: int, proc: str = "/proc/net") -> set[int]:
    """The accounts (uid) whose sockets take connections to 127.0.0.1:port."""
    found = set()
    for name in ("tcp", "tcp6"):
        try:
            lines = Path(proc, name).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            f = line.split()
            addr, _, p = f[1].rpartition(":")
            if f[3] == LISTEN and int(p, 16) == port and _reaches_us(addr):
                found.add(int(f[7]))
    return found


def owner(port: int, proc: str = "/proc/net") -> str:
    """"ours", "foreign" (somebody else holds it, or shares it), or "none" (nobody listens, or the kernel's list cannot be read)."""
    uids = listeners(port, proc)
    return "none" if not uids else "ours" if uids == {os.getuid()} else "foreign"


def warning(port: int, proc: str = "/proc/net") -> str:
    import pwd
    names = []
    for uid in sorted(listeners(port, proc) - {os.getuid()}):
        try:
            names.append(pwd.getpwuid(uid).pw_name)
        except KeyError:
            names.append(f"uid {uid}")
    return (f"{port} 포트를 다른 계정({', '.join(names)})의 프로그램이 쓰고 있습니다. LAC 가 아닙니다.\n"
            f"  http://127.0.0.1:{port} 에서 로그인하지 마세요. 입력한 비밀번호가 그 프로그램에 전달됩니다.\n"
            f"  그 프로그램을 확인하거나, 다른 포트로 실행하세요: LAC_PORT=<다른 포트> ./run.sh start")
