"""Firewall actions.

Relationship on Ubuntu 22.04:
  ufw  --(writes rules with)-->  iptables / ip6tables  (= iptables-nft, nf_tables backend)
                                       └──> kernel nf_tables  <-- also what `nft list ruleset` shows
So UFW rules appear as 'ufw-*' chains in `iptables -S` AND inside 'table ip filter' in `nft list ruleset`.
LAC manages UFW, offers a dedicated nft table (inet lac_filter) for nft practice, and shows iptables read-only.
"""
from __future__ import annotations

import ipaddress
import ipaddress
import re
import shlex
import socket

from .. import validators as V
from ..models import ExecResult, join_argv
from ..registry import Action, Check, Guard, Param, Step, T, register
from ..remote import root_argv, same_argv

MGMT_PORTS = {"22", "8000", "18710"}   # SSH, LAC up to v1.1.0, LAC default. Not read from lac.config: the root helper would read root's


register(Action(
    id="firewall.read", area="firewall", title=T("Read firewall state", "방화벽 상태 읽기"), risk="read",
    privileged=True, readonly=True, commands=["ufw", "nft", "iptables", "ip6tables"],
    summary=T("ufw status, nft list ruleset and iptables -S all need root.", "ufw status, nft list ruleset, iptables -S 는 모두 root 가 필요합니다."),
    params=[],
    plan=lambda a, ctx: [Step(["ufw", "status", "verbose"], continue_on_fail=True),
                         Step(["ufw", "status", "numbered"], continue_on_fail=True),
                         Step(["nft", "list", "ruleset"], continue_on_fail=True),
                         Step(["iptables", "-S"], continue_on_fail=True),
                         Step(["ip6tables", "-S"], continue_on_fail=True),
                         Step(["iptables-legacy", "-S"], continue_on_fail=True, ok_codes=(0, 1, 3, 127))],
))


# What a way back depends on, read as root before the change. Few and short answers, unlike firewall.read: see _look.
_LOOK = (["ufw", "status"], ["ufw", "show", "added"], ["nft", "-a", "list", "chain", "inet", "lac_filter", "input"], ["ufw", "status", "numbered"])
register(Action(
    id="firewall.look", area="firewall", title=T("Read the state before a firewall change", "방화벽 변경 전 상태 읽기"), risk="read",
    privileged=True, readonly=True, commands=["ufw", "nft"],
    summary=T("What LAC needs to know to put the old state back: is UFW on, its rules, and the rules of LAC's own nft table.",
              "원래 상태로 되돌리는 데 필요한 것: UFW 가 켜져 있는지, 그 규칙, LAC 전용 nft 테이블의 규칙."),
    params=[], plan=lambda a, ctx: [Step(argv, continue_on_fail=True) for argv in _LOOK], whole=True,
))


def _as_root(ctx) -> bool:
    return ctx.in_helper or getattr(ctx.executor, "remote", False)


def _look(ctx, argv: list[str]) -> ExecResult | None:
    """One of the commands of _LOOK, run as root. LAC's own account asks its helper. None: no answer (or not all of it), so nothing is known."""
    if _as_root(ctx):
        r = ctx.executor.run(root_argv(ctx, argv))
    else:
        steps = ctx.executor.helper({"op": "run", "action": "firewall.look", "args": {}}, timeout=30).get("steps") or []
        s = next((s for s in steps if s.get("argv") == argv), None)
        r = ExecResult(**{k: v for k, v in s.items() if k in ExecResult.__dataclass_fields__}) if s else None
    return None if r is None or r.truncated else r


def _unknown(name: str) -> V.ValidationError:
    """Without the present state there is no way back to it: the runner then does nothing and says so."""
    return V.ValidationError(name, "its present state could not be read")


def _ufw_on_check(on: bool):
    return Check(T(f"ufw status: {'active' if on else 'inactive'}", f"ufw 상태: {'active' if on else 'inactive'}"),
                 ["ufw", "status"], lambda r: (("Status: active" in r.stdout) == on), privileged=True)


def _active(ctx) -> bool | None:
    """Is UFW on now? None: it could not be read, which is not the same as off."""
    r = _look(ctx, ["ufw", "status"])
    said = re.match(r"Status: (active|inactive)$", r.stdout, re.M) if r and r.returncode == 0 else None
    return said[1] == "active" if said else None


def _enable_rollback(a, ctx):
    """The state from before: a UFW that was on stays on, also when nobody reports how the change ended. One that was only stopped
    (`systemctl stop ufw`) is stopped again and still starts at boot."""
    on = _active(ctx)
    if on is None:
        raise _unknown("ufw")
    if on:
        return None
    try:
        at_boot = re.search(r"^ENABLED=[\"']?yes\b", ctx.executor.read_text("/etc/ufw/ufw.conf"), re.M | re.I)
    except FileNotFoundError:
        at_boot = None
    return ("firewall.stop" if at_boot else "firewall.disable", {})


register(Action(
    id="firewall.enable", area="firewall", title=T("Enable UFW", "UFW 활성화"), risk="high", privileged=True,
    commands=["ufw", "systemctl"],
    summary=T("ufw --force enable loads the rules and enables UFW at boot.", "ufw --force enable 은 규칙을 적용하고 부팅 시 활성화합니다."),
    params=[], precheck=lambda a, ctx: T("UFW is already active.", "UFW 가 이미 활성화되어 있습니다.") if _as_root(ctx) and _active(ctx) else None,
    # On already: the helper runs nothing, and there is no way back, which would switch a protection off that was on before.
    plan=lambda a, ctx: [] if ctx.in_helper and _active(ctx) else [Step(["ufw", "--force", "enable"])],
    remote=same_argv(lambda a, ctx: [Step(["ufw", "--force", "enable"])]),
    verify=lambda a, ctx: [_ufw_on_check(True)],
    guards=lambda a, ctx: [Guard("confirm", T("Default incoming policy applies immediately. Existing SSH sessions keep working only if allowed. "
                                              "Auto-rollback disables UFW again unless you confirm.",
                                              "기본 수신 정책이 즉시 적용됩니다. SSH 가 허용되지 않으면 접속이 막힐 수 있습니다. "
                                              "확인하지 않으면 UFW 가 자동으로 다시 비활성화됩니다."))],
    rollback=_enable_rollback,
))
register(Action(
    id="firewall.stop", area="firewall", title=T("Stop UFW until the next boot", "UFW 를 다음 부팅까지 중지"), risk="medium", privileged=True,
    commands=["ufw"], summary=T("ufw-init force-stop unloads the rules and leaves the boot setting as it is: the auto-rollback for a UFW that was only stopped.",
                                "ufw-init force-stop 은 규칙만 해제하고 부팅 설정은 그대로 둡니다. 멈춰 있기만 했던 UFW 의 자동 롤백입니다."),
    params=[], plan=lambda a, ctx: [Step(["/lib/ufw/ufw-init", "force-stop"])],
    remote=same_argv(lambda a, ctx: [Step(["/lib/ufw/ufw-init", "force-stop"])]),
    verify=lambda a, ctx: [_ufw_on_check(False)],
    guards=lambda a, ctx: [Guard("confirm", T("All UFW protection is removed until the next boot.", "다음 부팅까지 UFW 보호가 모두 해제됩니다."))],
))
register(Action(
    id="firewall.disable", area="firewall", title=T("Disable UFW", "UFW 비활성화"), risk="medium", privileged=True,
    commands=["ufw"], summary=T("ufw disable unloads all UFW rules.", "ufw disable 은 모든 UFW 규칙을 해제합니다."),
    params=[], plan=lambda a, ctx: [Step(["ufw", "disable"])],
    remote=same_argv(lambda a, ctx: [Step(["ufw", "disable"])]),
    verify=lambda a, ctx: [_ufw_on_check(False)],
    guards=lambda a, ctx: [Guard("confirm", T("All UFW protection is removed.", "UFW 보호가 모두 해제됩니다."))],
))


def _addr(v, ctx):
    return V.ip_or_net(v)


def _rule_argv(a, delete=False) -> list[str]:
    argv = ["ufw"] + (["delete"] if delete else []) + [a["rule"], a["direction"]]
    if a["interface"]:
        argv += ["on", a["interface"]]
    if a["proto"] != "any":
        argv += ["proto", a["proto"]]
    argv += ["from", a["source"] or "any", "to", a["destination"] or "any"]
    if a["port"]:
        argv += ["port", a["port"]]
    if not delete and a.get("comment"):  # rule_delete_spec has no comment param
        argv += ["comment", a["comment"]]
    return argv


def _hits(port: str, mgmt: set[str]) -> bool:
    """port ('22', '20:30', '22,80' or nft's '20-30') includes one of the management ports."""
    ranges = [x.partition(":") for x in port.replace("-", ":").split(",")]
    return any(int(lo) <= int(p) <= int(hi or lo) for lo, _, hi in ranges for p in mgmt)


def _mgmt_ports(ctx) -> set[str]:
    return MGMT_PORTS | ({str(ctx.executor.server["port"])} if getattr(ctx.executor, "remote", False) else set())


def parse_added(line: str) -> dict | None:
    """One line of `ufw show added` as rule_add arguments; None for forms LAC does not write (route rules, application names)."""
    try:
        t = shlex.split(line)
    except ValueError:
        return None
    if len(t) < 3 or t[0] != "ufw" or t[1] not in ("allow", "deny", "reject", "limit"):
        return None
    r = {"rule": t[1], "direction": "in", "interface": "", "proto": "any", "source": "any", "destination": "any", "port": ""}
    t = t[2:]
    if t[0] in ("in", "out"):
        r["direction"] = t.pop(0)
    while t and t[0] in ("log", "log-all"):         # `ufw allow log 22/tcp`
        t.pop(0)
    m = re.fullmatch(r"([0-9:]+)(?:/(tcp|udp))?", t[0]) if t else None
    if m:
        r["port"], r["proto"] = m.group(1), m.group(2) or "any"
        t = t[1:]
    side = None
    while t:
        k = t.pop(0)
        if k in ("log", "log-all"):
            continue
        if k not in ("on", "from", "to", "port", "proto", "comment") or not t:
            return None
        v = t.pop(0)
        if k == "on":
            r["interface"] = v
        elif k == "proto":
            r["proto"] = v
        elif k in ("from", "to"):
            side = "source" if k == "from" else "destination"
            r[side] = v
        elif k == "port":
            if side != "destination":
                return None                  # source port: LAC has no such rule
            r["port"] = v
    return r


def _traffic(x: dict) -> tuple:
    """What ufw compares: two rules with the same one replace each other. It takes "any" and 0.0.0.0/0 (or ::/0) for the same."""
    def net(v):
        try:
            n = ipaddress.ip_network(v, strict=False) if v and v != "any" else None
        except ValueError:
            return v
        return "any" if n is None or n.prefixlen == 0 else str(n)
    return x["direction"], x["interface"] or "", x["proto"], net(x["source"]), net(x["destination"]), x["port"] or ""


def _same_match(a, ctx, required: bool = False) -> dict | None:
    """An existing rule for the same traffic. ufw REPLACES it (allow 22/tcp + deny 22/tcp = deny only), and the auto-rollback,
    which deletes the new rule, would leave neither: on a default-deny host that closes the port the old rule kept open."""
    r = _look(ctx, ["ufw", "show", "added"])
    if r is None or r.returncode != 0:
        if required:
            raise _unknown("ufw")
        return None
    rules = [x for x in map(parse_added, r.stdout.splitlines()) if x]
    return next((x for x in rules if _traffic(x) == _traffic(a)), None)


def _rule_guards(a, ctx):
    g = []
    if _as_root(ctx):      # needs root: checked right before running, as in _num_guards
        old = _same_match(a, ctx)
        if old:
            g.append(Guard("deny", T(f"UFW already has a rule for this traffic ({old['rule']}). Adding this one would replace it, and "
                                     "auto-rollback could not bring it back. Delete the existing rule first.",
                                     f"같은 대상의 UFW 규칙({old['rule']})이 이미 있습니다. 추가하면 기존 규칙이 바뀌고 자동 롤백으로 "
                                     "되돌릴 수 없습니다. 기존 규칙을 먼저 삭제하세요.")))
    if a["port"] and ":" in a["port"] and a["proto"] == "any":
        g.append(Guard("deny", T("A port range needs proto tcp or udp.", "포트 범위에는 tcp 또는 udp 프로토콜이 필요합니다.")))
    blocking = a["rule"] in ("deny", "reject")
    if blocking and a["direction"] == "out":
        g.append(Guard("retype", T("Blocking OUTBOUND traffic can cut this machine's connections (updates, DNS, remote sessions).",
                                   "발신(OUT) 차단은 이 컴퓨터의 연결(업데이트, DNS, 원격 세션)을 끊을 수 있습니다."), retype=a["rule"]))
    if blocking and a["direction"] == "in" and (not a["port"] or _hits(a["port"], _mgmt_ports(ctx))):
        g.append(Guard("retype", T("This may block management access (SSH 22 / LAC 18710).",
                                   "관리 접속(SSH 22 / LAC 18710)이 차단될 수 있습니다."), retype=a["rule"]))
    return g


def _rule_rollback(a, ctx):
    if _same_match(a, ctx, required=True):      # there before: the change is refused, and taking the rule out is not the old state
        return None
    return ("firewall.rule_delete_spec", {k: a[k] for k in ("rule", "direction", "interface", "proto", "source", "destination", "port")})


# ------------------------------------------------------------------ what a rule that is deleted kept open
_ADDR, _PORTS, _APP = r"[0-9a-fA-F.:]+(?:/\d{1,3})?", r"\d{1,5}(?::\d{1,5})?(?:,\d{1,5}(?::\d{1,5})?)*", r"(?![0-9a-fA-F]*[.:][0-9a-fA-F.:]* )[A-Za-z0-9][A-Za-z0-9 _.+-]*?"
_SIDE = re.compile(rf"(?:Anywhere(?:/(?P<p1>[a-z0-9]+))?|(?:(?P<addr>{_ADDR}) )?(?P<port>{_PORTS})(?:/(?P<p2>[a-z0-9]+))?|"
                   rf"(?P<only>{_ADDR})(?:/(?P<p3>[a-z][a-z0-9]*))?|(?P<app>{_APP}))(?P<v6> \(v6\))?(?: on (?P<on>[A-Za-z0-9_.:@+-]{{1,15}}))?")
_NUMBERED = re.compile(r"(?P<to>.+?) (?P<rule>ALLOW|DENY|REJECT|LIMIT) (?P<dir>IN|OUT) (?P<src>.+?)"
                       r"(?: \((?P<attrs>(?:log-all|log|out)(?:, ?(?:log-all|log|out))*)\))?(?: # (?P<comment>.*))?")


def _flat(text: str) -> str:
    """The columns of a listing as one line. Only what ufw writes between them: a comment may hold other kinds of space."""
    return re.sub(r"[ \t]+", " ", text).strip(" \t")


def parse_numbered(text: str) -> dict | None:
    """One rule of `ufw status numbered` (without its number). None for what LAC could not write again exactly: route rules, an address
    together with an application, and anything in a form that is not known here."""
    m = _NUMBERED.fullmatch(_flat(text))
    to, src = (_SIDE.fullmatch(m["to"]), _SIDE.fullmatch(m["src"])) if m else (None, None)
    if not to or not src:
        return None
    addr = lambda x: x["addr"] or x["only"] or ""  # noqa: E731
    protos = {x[k] for x in (to, src) for k in ("p1", "p2", "p3") if x[k]}
    ons = {x["on"] for x in (to, src) if x["on"]}
    if len(protos) > 1 or len(ons) > 1:
        return None
    attrs = (m["attrs"] or "").replace(" ", "").split(",")
    return {"rule": m["rule"].lower(), "direction": m["dir"].lower(), "interface": next(iter(ons), ""), "proto": next(iter(protos), "any"),
            "source": addr(src), "sport": src["port"] or "", "sapp": src["app"] or "", "destination": addr(to), "port": to["port"] or "",
            "app": to["app"] or "", "log": next((x for x in ("log-all", "log") if x in attrs), ""), "comment": m["comment"] or "",
            "v6": bool(to["v6"] or src["v6"])}


def _again(r: dict) -> list[str]:
    """The words after `ufw [insert N]` that write the parsed rule again, for its own IP version only (ufw numbers them apart)."""
    out = [r["rule"], r["direction"], *(["on", r["interface"]] if r["interface"] else []), *([r["log"]] if r["log"] else []),
           *(["proto", r["proto"]] if r["proto"] != "any" else [])]
    every = "::/0" if r["v6"] else "0.0.0.0/0"
    for word, addr, port, app in (("from", r["source"], r["sport"], r["sapp"]),
                                  ("to", r["destination"] or ("" if r["source"] else every), r["port"], r["app"])):
        out += [word, addr or "any", *(["port", port] if port else ["app", app] if app else [])]
    return out + (["comment", r["comment"]] if r["comment"] and not r["comment"].startswith("-") else [])


def _lets_in(r: dict) -> bool:
    """Every such rule comes back unless it is confirmed: LAC knows the usual ports of SSH and its own, not each way in (sshd on 2222,
    LAC on another port, a proxy)."""
    return r["rule"] in ("allow", "limit") and r["direction"] == "in"


def _keeps_access(r: dict | None, ctx) -> bool:
    """Deleting this rule may close the way in: an allow/limit rule for a management port, for every port, or for a named
    application (which ports that means is written in /etc/ufw/applications.d). None = a rule LAC cannot read: assume so."""
    if r is None:
        return True
    return _lets_in(r) and (not r["port"] or _hits(r["port"], _mgmt_ports(ctx)))


_CUTS = T("This rule may be what lets you reach this machine (SSH / LAC). ", "이 컴퓨터에 접속하게 해 주는 규칙(SSH / LAC)일 수 있습니다. ")
_BACK = T("Unless you confirm, it is put back at its place automatically.", "확인하지 않으면 원래 자리에 자동으로 다시 들어갑니다.")
_MAY_CUT = T("If you reach this machine through it, the connection will be cut. ", "이 규칙으로 접속하고 있다면 연결이 끊깁니다. ")


def _port(v) -> str:
    """'0080' -> '80', '90:90' -> '90': ufw writes the port into its files as it is typed, and iptables then refuses the whole file."""
    v = V.port_spec(v)
    if not v:
        return ""
    first, _, last = v.partition(":")
    a, b = int(first), int(last or first)
    return str(a) if a == b else f"{a}:{b}"


RULE_PARAMS = [
    Param("rule", kind="choice", choices=["allow", "deny", "reject", "limit"], default="allow"),
    Param("direction", kind="choice", choices=["in", "out"], default="in"),
    Param("interface", validate=lambda v, c: V.iface(v)),
    Param("proto", kind="choice", choices=["any", "tcp", "udp"], default="tcp"),
    Param("source", default="any", validate=_addr),
    Param("destination", default="any", validate=_addr),
    Param("port", validate=lambda v, c: _port(v)),
]


def _rule_check(a, present=True):
    def expect(r):
        rules = [x for x in map(parse_added, r.stdout.splitlines()) if x]
        return any(x["rule"] == a["rule"] and _traffic(x) == _traffic(a) for x in rules) == present
    return Check(T("Rule listed in 'ufw status' / 'ufw show added'" if present else "Rule no longer listed",
                   "ufw 규칙 목록에 표시" if present else "ufw 규칙 목록에서 제거됨"),
                 ["ufw", "show", "added"], expect, privileged=True)


def _comment(v, ctx):
    v = V.safe_text(v, "comment", 60)
    if v.lstrip().startswith("-"):     # /usr/sbin/ufw scans EVERY argument for --rootdir= / --datadir=
        raise V.ValidationError("comment", "must not start with '-'")
    return v


register(Action(
    id="firewall.rule_add", area="firewall", title=T("Add UFW rule", "UFW 규칙 추가"), risk="high", privileged=True,
    commands=["ufw", "iptables", "nft"],
    summary=T("ufw allow|deny|reject|limit in|out [on IFACE] [proto P] from SRC to DST [port N] [comment C]",
              "ufw allow|deny|reject|limit in|out [on 인터페이스] [proto 프로토콜] from 출발지 to 목적지 [port 포트] [comment 설명]"),
    params=RULE_PARAMS + [Param("comment", validate=_comment)],
    plan=lambda a, ctx: [Step(_rule_argv(a))], remote=same_argv(lambda a, ctx: [Step(_rule_argv(a))]),
    verify=lambda a, ctx: [_rule_check(a, True)],
    guards=_rule_guards, rollback=_rule_rollback,
))

register(Action(
    id="firewall.rule_delete_spec", area="firewall", title=T("Delete UFW rule (by spec)", "UFW 규칙 삭제 (규칙 지정)"), risk="medium",
    privileged=True, commands=["ufw"],
    summary=T("ufw delete <same rule> removes a rule by repeating its definition.", "ufw delete <동일 규칙> 으로 규칙을 삭제합니다."),
    params=RULE_PARAMS,
    plan=lambda a, ctx: [Step(_rule_argv(a, delete=True))], remote=same_argv(lambda a, ctx: [Step(_rule_argv(a, delete=True))]),
    verify=lambda a, ctx: [_rule_check(a, False)],
    guards=lambda a, ctx: _delete_guards(T("", ""), a, ctx) if _lets_in(a) else [],
    rollback=lambda a, ctx: _delete_spec_rollback(a, ctx),
))


def _numbered_rules(ctx) -> dict[int, str] | None:
    """What `ufw status numbered` lists now. None: not known."""
    r = _look(ctx, _LOOK[3])
    return _numbered(r.stdout) if r and r.returncode == 0 else None


def _numbered(listing: str) -> dict[int, str]:
    """{number: text}"""
    return {int(m[1]): _flat(m[2]) for ln in listing.split("\n") if (m := re.match(r"\[\s*([0-9]+)\]\s+(.*)", ln))}


def _num_guards(a, ctx):
    if _as_root(ctx):    # re-check right before running (root reads)
        cur = (_numbered_rules(ctx) or {}).get(a["number"])
        if cur is None or cur != _flat(a["expect"]):
            return [Guard("deny", T(f"Rule #{a['number']} changed since it was displayed (now: {cur}). Reload and retry.",
                                    f"규칙 #{a['number']} 이 표시 후 변경되었습니다 (현재: {cur}). 새로고침 후 다시 시도하세요."))]
    what = T(f"Delete rule #{a['number']}: {a['expect']}. ", f"규칙 #{a['number']} 삭제: {a['expect']}. ")
    r = parse_numbered(a["expect"])
    if r is None:
        return [Guard("retype", T(what["en"] + _CUTS["en"] + "LAC cannot read this kind of rule, so it could NOT put it back: there is no auto-rollback.",
                                  what["ko"] + _CUTS["ko"] + "LAC 가 해석할 수 없는 형식이라 되돌릴 수 없습니다. 자동 롤백이 없습니다."), retype="delete")]
    return _delete_guards(what, r, ctx) if _lets_in(r) else [Guard("confirm", what)]


def _delete_guards(what: dict, r: dict, ctx) -> list[Guard]:
    """For a rule that lets something in: a word for the usual ways to this machine, a plain question for the others."""
    known = _keeps_access(r, ctx)
    text = T(*(what[x] + (_CUTS if known else _MAY_CUT)[x] + _BACK[x] for x in ("en", "ko")))
    return [Guard("retype", text, retype="delete") if known else Guard("confirm", text)]


def _back_to(rules: dict[int, str], numbers: list[int]) -> tuple[str, dict]:
    return "firewall.rule_restore", {"rules": [rules[n] for n in sorted(rules)], "numbers": numbers}


def _delete_rollback(a, ctx):
    r = parse_numbered(a["expect"])
    if not r or not _lets_in(r):
        return None
    rules = _numbered_rules(ctx)
    if rules is None:
        raise _unknown("ufw")
    if rules.get(a["number"]) != _flat(a["expect"]):
        raise V.ValidationError("ufw", "the rule is not at that number any more; reload the page")
    return _back_to(rules, [a["number"]])


def _delete_spec_rollback(a, ctx):
    """One definition can stand for two rules, IPv4 and IPv6. None when there is no such rule: then nothing is deleted."""
    if not _lets_in(a):
        return None
    rules = _numbered_rules(ctx)
    if rules is None:
        raise _unknown("ufw")
    if not rules:            # UFW is off and lists none: the order does not matter yet
        old = _same_match(a, ctx, required=True)
        return ("firewall.rule_add", dict(a)) if old and old["rule"] == a["rule"] else None
    found = [n for n, t in rules.items() if (r := parse_numbered(t)) and r["rule"] == a["rule"] and not (r["sport"] or r["app"] or r["sapp"])
             and _traffic(r) == _traffic(a)]
    return _back_to(rules, found) if found else None


# The number to insert the rule ARGV[1] at. After the last of the ARGV[2] rules that stood before it and are still there, but never behind
# a rule that blocks and stood after it (the rest of ARGV): others may have been deleted or added since, and behind a deny it would let
# nobody in. IPv4 rules are numbered before the IPv6 ones: "end" when none of its own kind follows. Nothing is printed while UFW is off,
# which lists no rules.
_PLACE = r"""function six(t) { sub(/ # .*/, "", t); return t ~ /\(v6\)|:[0-9a-fA-F]*:/ }
BEGIN { me = six(ARGV[1]); for (i = 3; i < ARGC; i++) if (i < 3 + ARGV[2]) old[ARGV[i]] = 1; else wall[ARGV[i]] = 1; ARGC = 1; at = 1 }
/^\[ *[0-9]+\]/ { sub(/^\[ */, ""); n = $0 + 0; sub(/^[0-9]+\][ \t]*/, ""); gsub(/[ \t]+/, " "); sub(/ $/, ""); kind[n] = six($0)
  if ($0 in old) at = n + 1; if (!stop && ($0 in wall)) stop = n; top = n }
END { if (top) { if (stop && at > stop) at = stop; while (at <= top && kind[at] != me) at++; print (at > top ? "end" : at) } }"""


def _restore_plan(a, ctx):
    steps = []
    for n in map(int, a["numbers"]):
        text, before, after = a["rules"][n - 1], a["rules"][:n - 1], [t for t in a["rules"][n:] if not re.search(r" (ALLOW|LIMIT) (IN|OUT) ", t)]
        words = join_argv(_again(parse_numbered(text)))
        # `insert N` is refused when the rule was the last one of the list: then it belongs at the end
        steps.append(Step(["sh", "-c", f"at=$(ufw status numbered | awk '{_PLACE}' \"$@\"); [ \"$at\" = end ] && exec ufw {words}; "
                                       f"[ -n \"$at\" ] || at={n}; ufw insert \"$at\" {words} || ufw {words}", "lac", text, str(len(before)), *before, *after]))
    return steps


def _rule_texts(v, ctx):
    return [_flat(V.safe_text(x, "rules", 1000)) for x in v]


def _restore_check(a, ctx):
    """The numbers of the rules to put back: each one a rule that LAC can write again."""
    for n in a["numbers"]:
        if not re.fullmatch(r"[1-9][0-9]{0,4}", n) or int(n) > len(a["rules"]) or parse_numbered(a["rules"][int(n) - 1]) is None:
            return [Guard("deny", T("Not a rule of `ufw status numbered` that LAC can write again.", "LAC 가 다시 쓸 수 있는 `ufw status numbered` 규칙이 아닙니다."))]
    return []


register(Action(
    id="firewall.rule_restore", area="firewall", title=T("Put a deleted UFW rule back", "삭제한 UFW 규칙 되돌리기"), risk="medium", privileged=True,
    commands=["ufw"],
    summary=T("ufw insert N <rule>: the auto-rollback of a deleted rule that let something in.",
              "ufw insert N <규칙>: 허용 규칙을 삭제했을 때의 자동 롤백입니다."),
    params=[Param("rules", kind="list", required=True, validate=_rule_texts), Param("numbers", kind="list", required=True)],
    plan=_restore_plan, remote=same_argv(_restore_plan), guards=_restore_check,
    verify=lambda a, ctx: [Check(T("Rule is listed again", "규칙이 다시 표시됨"), ["ufw", "status", "numbered"],
                                 lambda r: {a["rules"][int(n) - 1] for n in a["numbers"]} <= set(_numbered(r.stdout).values()), privileged=True)],
))


register(Action(
    id="firewall.rule_delete", area="firewall", title=T("Delete UFW rule", "UFW 규칙 삭제"), risk="medium", privileged=True,
    commands=["ufw"],
    summary=T("ufw --force delete N deletes rule number N from 'ufw status numbered'. The helper re-checks that N is still the same rule.",
              "ufw --force delete N 은 'ufw status numbered' 의 N 번 규칙을 삭제합니다. 헬퍼가 N 번이 같은 규칙인지 다시 확인합니다."),
    params=[Param("number", kind="int", required=True, validate=lambda v, c: V.int_range(v, 1, 10000, "number")),
            Param("expect", required=True, validate=lambda v, c: V.safe_text(v, "expect", 300))],
    plan=lambda a, ctx: [Step(["ufw", "--force", "delete", str(a["number"])])],
    remote=same_argv(lambda a, ctx: [Step(["ufw", "--force", "delete", str(a["number"])])]),
    verify=lambda a, ctx: [Check(T("Rule text no longer at that position", "해당 위치에서 규칙 제거됨"), ["ufw", "status", "numbered"],
                                 lambda r: _flat(a["expect"]) not in _numbered(r.stdout).values(), privileged=True)],
    guards=_num_guards, rollback=_delete_rollback,
))


def _default_guards(a, ctx):
    if a["direction"] == "outgoing" and a["policy"] != "allow":
        return [Guard("retype", T("Denying outgoing traffic by default blocks updates, DNS and remote sessions.",
                                  "발신 기본 차단은 업데이트, DNS, 원격 세션을 막습니다."), retype=a["policy"])]
    if a["direction"] == "incoming" and a["policy"] == "allow":
        return [Guard("confirm", T("Allowing all incoming traffic disables protection.", "모든 수신 허용은 보호를 해제합니다."))]
    return [Guard("confirm", T(f"Default {a['direction']} policy → {a['policy']}", f"기본 {a['direction']} 정책 → {a['policy']}"))]


def _current_default(ctx, direction: str) -> str:
    key = {"incoming": "DEFAULT_INPUT_POLICY", "outgoing": "DEFAULT_OUTPUT_POLICY", "routed": "DEFAULT_FORWARD_POLICY"}[direction]
    try:
        text = ctx.executor.read_text("/etc/default/ufw")
    except OSError:
        return ""
    m = re.search(rf'^{key}="?(\w+)"?', text, re.M)
    return {"ACCEPT": "allow", "DROP": "deny", "REJECT": "reject"}.get(m.group(1), "") if m else ""


def _default_rollback(a, ctx):
    policy = _current_default(ctx, a["direction"])
    if not policy:
        raise _unknown("/etc/default/ufw")
    return "firewall.default", {"direction": a["direction"], "policy": policy}


register(Action(
    id="firewall.default", area="firewall", title=T("Set default policy", "기본 정책 설정"), risk="high", privileged=True,
    commands=["ufw"], summary=T("ufw default allow|deny|reject incoming|outgoing|routed", "ufw default allow|deny|reject incoming|outgoing|routed"),
    params=[Param("direction", kind="choice", choices=["incoming", "outgoing", "routed"], required=True),
            Param("policy", kind="choice", choices=["allow", "deny", "reject"], required=True)],
    plan=lambda a, ctx: [Step(["ufw", "default", a["policy"], a["direction"]])],
    remote=same_argv(lambda a, ctx: [Step(["ufw", "default", a["policy"], a["direction"]])]),
    verify=lambda a, ctx: [Check(T("Policy in ufw status verbose", "ufw status verbose 의 정책"), ["ufw", "status", "verbose"],
                                 lambda r: f"{a['policy']} ({a['direction']})" in r.stdout or "Status: inactive" in r.stdout, privileged=True)],
    guards=_default_guards,
    precheck=lambda a, ctx: T("Already set.", "이미 설정되어 있습니다.") if _current_default(ctx, a["direction"]) == a["policy"] else None,
    rollback=_default_rollback,
))


# ------------------------------------------------------------------ nftables practice table
NFT_TABLE = ["inet", "lac_filter"]


def _nft_plan(a, ctx):
    steps = []
    r = ctx.executor.run(root_argv(ctx, ["nft", "list", "table", "inet", "lac_filter"]))
    if r.returncode != 0:
        steps.append(Step(["nft", "add", "table"] + NFT_TABLE, note=T("Create LAC practice table", "LAC 연습용 테이블 생성")))
        steps.append(Step(["nft", "add", "chain"] + NFT_TABLE + ["input", "{", "type", "filter", "hook", "input", "priority", "10", ";",
                                                                 "policy", "accept", ";", "}"],
                          note=T("Base chain on the input hook, policy accept (never blocks by default)",
                                 "input 훅의 기본 체인, 정책 accept (기본적으로 차단하지 않음)")))
    steps.append(Step(["nft", "add", "rule"] + NFT_TABLE + ["input"] + _nft_match(a) + ["counter", a["verdict"]]))
    return steps


def _nft_match(a) -> list[str]:
    src = a["source"].removesuffix("/128" if ":" in a["source"] else "/32")      # as nft prints it
    return ([] if src == "any" else ["ip6" if ":" in src else "ip", "saddr", src]) + [a["proto"], "dport", a["port"]]


def _nft_find(a) -> str:
    """sed: the handles of the rules with this text, as nft prints them."""
    text = re.escape(" ".join(_nft_match(a))).replace("\\ ", " ").replace("\\-", "-").replace("\\:", ":")
    return f"s|^[[:space:]]*{text} counter packets [0-9]* bytes [0-9]* {a['verdict']} # handle \\([0-9]*\\)$|\\1|p"


_NFT_ROWS = 'rows=$(nft -a list chain inet lac_filter input) || exit 1; '


def _nft_undo_plan(a, ctx):
    """nft deletes by handle, and the handle exists only after the rule was added: look for the rule's own text when it is time to
    delete, and take the newest one. The `keep` rules with the same text that were there before stay."""
    return [Step(["sh", "-c", _NFT_ROWS + 'keep=$1; set -- $(echo "$rows" | sed -n "$0"); [ "$#" -gt "$keep" ] || exit 0; '
                              'shift $(($# - 1)); nft delete rule inet lac_filter input handle "$1"', _nft_find(a), str(a["keep"] or 0)])]


_NFT_OURS = re.compile(r"(?:ip6? saddr (\S+) )?(tcp|udp) dport ([0-9]+(?:-[0-9]+)?) counter packets [0-9]+ bytes [0-9]+ (accept|drop)")


def _nft_rules(ctx) -> list[tuple[int, str]] | None:
    """[(handle, text)] of LAC's nft table in their order, [] without a table. None: not known (or not all of it)."""
    r = _look(ctx, _LOOK[2])
    if r is None:
        return None
    if r.returncode != 0:
        return [] if "No such file or directory" in r.stderr else None
    found = [re.fullmatch(r"\s*(.*\S) # handle ([0-9]+)", ln) for ln in r.stdout.splitlines()]
    return [(int(m[2]), m[1]) for m in found if m and not m[1].endswith("{")]


def _nft_args(text: str) -> dict | None:
    """The rule as arguments of nft_rule_add. None: a rule in a form that LAC does not write, which it could not put back."""
    m = _NFT_OURS.fullmatch(text)
    try:
        return {"proto": m[2], "port": m[3], "source": _nft_addr(m[1] or "any", None), "verdict": m[4]} if m else None
    except V.ValidationError:
        return None


def _nft_same(a, rules) -> int:
    return sum(1 for _, text in rules if (r := _nft_args(text)) and (_nft_match(r), r["verdict"]) == (_nft_match(a), a["verdict"]))


def _nft_add_rollback(a, ctx):
    rules = _nft_rules(ctx)
    if rules is None:
        raise _unknown("nft")
    # only this rule, never the table: other rules may be in it
    return ("firewall.nft_rule_undo", {**a, "keep": _nft_same(a, rules)})


def _nft_delete_guards(a, ctx):
    rules = _nft_rules(ctx)
    if rules is None:
        return [Guard("deny", T(f"LAC could not read which rule has handle {a['handle']}, so it is not deleted. {_CUTS['en']}On this machine, reading it needs "
                                "the root helper of this version: ./run.sh status",
                                f"핸들 {a['handle']} 이 어떤 규칙인지 읽지 못해 삭제하지 않습니다. {_CUTS['ko']}이 컴퓨터에서는 같은 버전의 root 헬퍼가 "
                                "있어야 읽을 수 있습니다: ./run.sh status"))]
    text = dict(rules).get(a["handle"])
    if text is None:
        return [Guard("deny", T(f"There is no rule with handle {a['handle']} in 'inet lac_filter'. Reload and look again.",
                                f"'inet lac_filter' 에 핸들이 {a['handle']} 인 규칙이 없습니다. 새로고침해서 다시 확인하세요."))]
    shown = re.sub(r" packets [0-9]+ bytes [0-9]+", "", text)        # the counter moves; the warning is still the same one
    what = T(f"Delete the rule: {shown}. ", f"삭제할 규칙: {shown}. ")
    r = _nft_args(text)
    if r is None:
        return [Guard("retype", T(f"{what['en']}{_CUTS['en']}This is not a rule in the form that LAC writes, so it could NOT put it back: there is no auto-rollback.",
                                  f"{what['ko']}{_CUTS['ko']}LAC 가 만든 형식이 아니라 되돌릴 수 없습니다. 자동 롤백이 없습니다."), retype="delete")]
    if r["verdict"] != "accept":
        return [Guard("confirm", what)]
    return _delete_guards(what, {"rule": "allow", "direction": "in", "port": r["port"]}, ctx)


def _nft_delete_rollback(a, ctx):
    """For every accept rule, as in _lets_in."""
    rules = _nft_rules(ctx)
    if rules is None:
        raise _unknown("nft")
    at = next((i for i, (handle, _) in enumerate(rules) if handle == a["handle"]), None)
    r = _nft_args(rules[at][1]) if at is not None else None
    return ("firewall.nft_rule_restore", {**r, "before": " ".join(str(h) for h, _ in rules[:at]), "count": _nft_same(r, rules)}) if r and r["verdict"] == "accept" else None


def _nft_restore_plan(a, ctx):
    """At its old place: right after the last rule that stood before it and is still there (others may have been deleted since), else first.
    Behind a drop it would let nobody in. Nothing when it is still there: then it was never deleted."""
    rule = join_argv([*_nft_match(a), "counter", a["verdict"]])
    return [Step(["sh", "-c", _NFT_ROWS + '[ "$(echo "$rows" | sed -n "$0" | wc -l)" -lt "$1" ] || exit 0; '
                              'at=; for h in $2; do echo "$rows" | grep -q " # handle $h\\$" && at=$h; done; '
                              f'[ -n "$at" ] && nft add rule inet lac_filter input handle "$at" {rule} || nft insert rule inet lac_filter input {rule}',
                  _nft_find(a), str(a["count"]), a["before"]])]


def _nft_addr(v, ctx):
    """As nft prints it (::ffff:1.2.3.4, where Python writes ::ffff:102:304): the undo looks for the text of the rule."""
    v = V.ip_or_net(v)
    if ":" not in v:
        return v
    net = ipaddress.ip_network(v)
    return f"{socket.inet_ntop(socket.AF_INET6, net.network_address.packed)}/{net.prefixlen}"


def _handles(v, ctx):
    if not re.fullmatch(r"([0-9]{1,9}( [0-9]{1,9})*)?", v):
        raise V.ValidationError("before", "handles of nft rules, separated by one space")
    return v


def _nft_port(v, ctx):
    return _port(str(v).replace("-", ":")).replace(":", "-")


NFT_PARAMS = [Param("proto", kind="choice", choices=["tcp", "udp"], default="tcp"),
              Param("port", required=True, validate=_nft_port),
              Param("source", default="any", validate=_nft_addr),
              Param("verdict", kind="choice", choices=["accept", "drop"], default="accept")]

register(Action(
    id="firewall.nft_rule_undo", area="firewall", title=T("Take an added nft rule out again", "추가한 nft 규칙 되돌리기"), risk="medium", privileged=True,
    commands=["nft"],
    summary=T("Finds the newest rule with this text in 'inet lac_filter' and deletes it by its handle: the auto-rollback of an added rule.",
              "'inet lac_filter' 에서 같은 내용의 가장 최근 규칙을 찾아 핸들로 삭제합니다. 규칙 추가의 자동 롤백입니다."),
    params=NFT_PARAMS + [Param("keep", kind="int", default=0, validate=lambda v, c: V.int_range(v, 0, 10000, "keep"))],
    plan=_nft_undo_plan, remote=same_argv(_nft_undo_plan),
))

register(Action(
    id="firewall.nft_rule_restore", area="firewall", title=T("Put a deleted nft rule back", "삭제한 nft 규칙 되돌리기"), risk="medium", privileged=True,
    commands=["nft"],
    summary=T("nft add rule … handle N: the auto-rollback of a deleted rule that let something in.",
              "nft add rule … handle N: 허용 규칙을 삭제했을 때의 자동 롤백입니다."),
    params=NFT_PARAMS + [Param("before", default="", validate=_handles),
                         Param("count", kind="int", required=True, validate=lambda v, c: V.int_range(v, 1, 10000, "count"))],
    plan=_nft_restore_plan, remote=same_argv(_nft_restore_plan),
))

register(Action(
    id="firewall.nft_rule_add", area="firewall", title=T("Add nft rule (LAC table)", "nft 규칙 추가 (LAC 테이블)"), risk="high", privileged=True,
    commands=["nft"],
    summary=T("Adds a rule to the dedicated 'inet lac_filter' table (input hook only, never touches UFW tables). Not persistent across reboot.",
              "전용 'inet lac_filter' 테이블(input 훅만)에 규칙을 추가합니다. UFW 테이블은 건드리지 않으며 재부팅 시 사라집니다."),
    params=NFT_PARAMS, plan=_nft_plan, remote=same_argv(_nft_plan),
    verify=lambda a, ctx: [Check(T("Rule in nft list table", "nft 테이블에 규칙 존재"), ["nft", "-a", "list", "table", "inet", "lac_filter"],
                                 lambda r: f"dport {a['port']}" in r.stdout and a["verdict"] in r.stdout, privileged=True)],
    guards=lambda a, ctx: [Guard("retype", T("Dropping management ports may block access. Unless you confirm, the rule is taken out again automatically.",
                                             "관리 포트를 drop 하면 접속이 막힐 수 있습니다. 확인하지 않으면 규칙이 자동으로 다시 빠집니다."), retype="drop")]
    if a["verdict"] == "drop" and _hits(a["port"], _mgmt_ports(ctx)) else [],
    rollback=_nft_add_rollback,
))

register(Action(
    id="firewall.nft_rule_delete", area="firewall", title=T("Delete nft rule (LAC table)", "nft 규칙 삭제 (LAC 테이블)"), risk="medium",
    privileged=True, commands=["nft"], summary=T("nft delete rule inet lac_filter input handle N", "nft delete rule inet lac_filter input handle N"),
    params=[Param("handle", kind="int", required=True, validate=lambda v, c: V.int_range(v, 1, 10**9, "handle"))],
    plan=lambda a, ctx: [Step(["nft", "delete", "rule"] + NFT_TABLE + ["input", "handle", str(a["handle"])])],
    remote=same_argv(lambda a, ctx: [Step(["nft", "delete", "rule"] + NFT_TABLE + ["input", "handle", str(a["handle"])])]),
    verify=lambda a, ctx: [Check(T("Handle gone", "핸들 제거 확인"), ["nft", "-a", "list", "table", "inet", "lac_filter"],
                                 lambda r: not re.search(rf"[^{{] # handle {a['handle']}$", r.stdout, re.M), privileged=True)],
    guards=_nft_delete_guards, rollback=_nft_delete_rollback,
))

register(Action(
    id="firewall.nft_table_delete", area="firewall", title=T("Delete LAC nft table", "LAC nft 테이블 삭제"), risk="medium",
    privileged=True, commands=["nft"], summary=T("nft delete table inet lac_filter", "nft delete table inet lac_filter"),
    params=[], plan=lambda a, ctx: [Step(["nft", "delete", "table"] + NFT_TABLE)],
    remote=same_argv(lambda a, ctx: [Step(["nft", "delete", "table"] + NFT_TABLE)]),
    verify=lambda a, ctx: [Check(T("Table gone", "테이블 삭제 확인"), ["nft", "list", "table"] + NFT_TABLE, lambda r: r.returncode != 0, privileged=True)],
))
