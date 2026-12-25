"""Tomcat 9 (Ubuntu package tomcat9) web applications: deploy a .war that is on the server, undeploy it.

Tomcat's Host has autoDeploy=true (Ubuntu default): a NAME.war placed in /var/lib/tomcat9/webapps is unpacked to
webapps/NAME and served at /NAME/ (ROOT.war → /); removing NAME.war undeploys it and deletes the unpacked folder.
The background check runs every ~10 s, so verification waits for the folder and then asks Tomcat over HTTP.
"""
from __future__ import annotations

import inspect
import json
import re
import shlex

from .. import managed
from .. import validators as V
from ..registry import Action, Check, Guard, Param, Step, T, register
from ..remote import same_argv

WEBAPPS = "/var/lib/tomcat9/webapps"
APP_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WAIT = 80                                     # retries × 0.5 s (+ the command time): autoDeploy runs every ~10 s


def _app(v, ctx):
    v = str(v).strip()
    if not APP_RE.match(v):
        raise V.ValidationError("app", "letters, digits, '_' and '-' (ROOT = the / application)")
    return v


def _war(v, ctx):
    v = V.abs_path(v, "war")
    try:
        ok = v.endswith(".war") and ctx.executor.stat(v)["type"] == "file"
    except OSError:
        ok = False
    if not ok:
        raise V.ValidationError("war", f"{v}: an existing .war file on the selected server")
    return v


def _installed(a, ctx):
    if not ctx.executor.exists(WEBAPPS):
        raise V.ValidationError("app", f"{WEBAPPS} not found: install the tomcat9 package first")


def url(app: str) -> str:
    return "http://127.0.0.1:8080/" + ("" if app == "ROOT" else f"{app}/")


def http_code(app: str, want_ok: bool) -> Check:
    def ok(r):
        code = r.stdout.strip()[-3:]
        return (code not in ("000", "404")) if want_ok else code == "404"
    return Check(T(f"Tomcat answers {url(app)} ({'not 404' if want_ok else '404'})", f"Tomcat 응답 {url(app)} ({'404 아님' if want_ok else '404'})"),
                 ["curl", "-s", "-o", "/dev/null", "-m", "5", "-w", "%{http_code}", url(app)], ok, retries=20)


def _deploy_guards(a, ctx):
    if ctx.executor.exists(f"{WEBAPPS}/{a['app']}") or ctx.executor.exists(f"{WEBAPPS}/{a['app']}.war"):
        return [Guard("confirm", T(f"{a['app']} is deployed: Tomcat redeploys it with the new file (sessions are lost).",
                                   f"{a['app']} 가 이미 배포되어 있어 새 파일로 다시 배포합니다 (세션이 끊깁니다)."))]
    return []


# `install` follows links in both names, and runs as root: a .war in a shared folder could be swapped for a link to /etc/shadow after
# LAC looked at it, and Tomcat's folder belongs to the tomcat account. The same program runs here and on a remote server.
DEPLOY = "import contextlib, errno, os, pwd, secrets, shutil, stat, sys\n" + "\n".join(
    inspect.getsource(f) for f in (managed._trusted_folder, managed.open_folder)) + r'''
def deploy(account, src, dst):
    who = pwd.getpwnam(account)
    folder, name = os.path.split(src)
    sdir = open_folder(folder)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=sdir)
    except OSError as e:
        if e.errno == errno.ELOOP:
            sys.exit(f"{src} is a symbolic link: give the path of the real file. Nothing was deployed")
        raise
    with os.fdopen(fd, "rb") as war:
        if not stat.S_ISREG(os.fstat(war.fileno()).st_mode):
            sys.exit(f"{src} is not a regular file. Nothing was deployed")
        folder, name = os.path.split(dst)
        ddir = open_folder(folder)
        with contextlib.suppress(FileNotFoundError):
            if not stat.S_ISREG(os.stat(name, dir_fd=ddir, follow_symlinks=False).st_mode):
                sys.exit(f"{dst} is a link or not a file: remove it first. Nothing was deployed")
        tmp = f".{name}.lac-{secrets.token_hex(4)}"          # not *.war: Tomcat must not unpack half a file
        out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=ddir)
        try:
            with os.fdopen(out, "wb") as f:
                shutil.copyfileobj(war, f, 1 << 20)
                f.flush()
                os.fchown(f.fileno(), who.pw_uid, who.pw_gid)
                os.fchmod(f.fileno(), 0o640)
            os.rename(tmp, name, src_dir_fd=ddir, dst_dir_fd=ddir)
        except BaseException:
            os.unlink(tmp, dir_fd=ddir)
            raise
if __name__ == "__main__":
    try:
        deploy(*sys.argv[1:4])
    except (OSError, KeyError, RuntimeError) as e:
        sys.exit(f"{type(e).__name__}: {e}")
'''


def _deploy_plan(a, ctx):
    _installed(a, ctx)
    return [Step(["python3", "-I", "-c", DEPLOY, "tomcat", a["war"], f"{WEBAPPS}/{a['app']}.war"],
                 note=T("Copies the .war as tomcat:tomcat 0640 under a temporary name, then renames it in one step; links are refused. "
                        "autoDeploy unpacks it within ~10 s",
                        ".war 를 임시 이름으로 tomcat:tomcat 0640 으로 복사한 뒤 한 번에 이름을 바꿉니다. 링크는 거부합니다. "
                        "autoDeploy 가 약 10초 안에 압축을 풉니다"))]


SERVER_XML = "/etc/tomcat9/server.xml"
# server.xml holds secrets under many names (keystorePass, encryptionKey, url="jdbc:…password=…", <Environment value=…>,
# the shutdown word …). Blanking a list of names always misses one, so the privileged side parses the file itself and
# prints only the connector fields the console shows, as JSON. Nothing else of the file leaves the helper (or sudo -n).
CONNECTORS = r"""
import json, sys
import xml.etree.ElementTree as ET
try:
    root = ET.parse(sys.argv[1]).getroot()
except ET.ParseError as e:
    print(json.dumps({"error": "server.xml: " + str(e)}))
    sys.exit(0)
print(json.dumps({"connectors": [{"port": c.get("port"), "protocol": c.get("protocol") or "HTTP/1.1", "address": c.get("address"),
                                  "redirect_port": c.get("redirectPort"), "tls": (c.get("SSLEnabled") or "").lower() == "true"}
                                 for c in root.iter("Connector")]}))
"""


def connectors(output: str) -> list[dict]:
    """The output of tomcat.read: the <Connector> elements (commented-out ones are not read). ValueError if server.xml is
    not well-formed or the output is not what the read prints."""
    try:
        d = json.loads(output)
    except ValueError:
        raise ValueError("tomcat.read: unexpected output")
    if "error" in d:
        raise ValueError(str(d["error"]))
    return [{k: c.get(k) for k in ("port", "protocol", "address", "redirect_port", "tls")} for c in d["connectors"]]


register(Action(
    id="tomcat.read", area="services", title=T("Read Tomcat connectors", "Tomcat 커넥터 조회"), risk="read", privileged=True,
    readonly=True, commands=["python3"],
    summary=T("Parses /etc/tomcat9/server.xml (readable by root and tomcat only) as root and returns only the connectors' port, "
              "protocol, address, redirectPort and SSLEnabled — no other attribute, so no password or key leaves the server.",
              "/etc/tomcat9/server.xml(root·tomcat 만 읽기 가능)을 root 로 해석해 커넥터의 port, protocol, address, redirectPort, "
              "SSLEnabled 만 돌려줍니다. 다른 속성은 내보내지 않으므로 비밀번호·키가 서버 밖으로 나가지 않습니다."),
    params=[], plan=lambda a, ctx: [Step(["python3", "-I", "-c", CONNECTORS, SERVER_XML])],
))

register(Action(
    id="tomcat.deploy", area="services", title=T("Deploy a web application (.war)", "웹 애플리케이션 배포 (.war)"), risk="medium",
    privileged=True, helper=True, commands=["python3", "curl"],
    summary=T("Copies the .war into /var/lib/tomcat9/webapps as NAME.war; Tomcat (autoDeploy) unpacks it and serves /NAME/.",
              ".war 를 /var/lib/tomcat9/webapps 에 NAME.war 로 복사하면 Tomcat(autoDeploy)이 압축을 풀어 /NAME/ 으로 제공합니다."),
    params=[Param("war", required=True, validate=_war, label=T(".war file on the server", "서버의 .war 파일")),
            Param("app", required=True, validate=_app, label=T("Context name", "컨텍스트 이름"))],
    guards=_deploy_guards, plan=_deploy_plan, remote=same_argv(_deploy_plan),
    verify=lambda a, ctx: [
        # newer than the .war: on a redeploy the old folder exists already; Tomcat's folder is not readable by others
        Check(T(f"Unpacked to {WEBAPPS}/{a['app']}/WEB-INF after the copy", f"복사 후 {WEBAPPS}/{a['app']}/WEB-INF 로 압축 해제"),
              ["find", f"{WEBAPPS}/{a['app']}/WEB-INF", "-maxdepth", "0", "-newer", f"{WEBAPPS}/{a['app']}.war"],
              lambda r: r.returncode == 0 and bool(r.stdout.strip()), privileged=True, retries=WAIT),
        http_code(a["app"], True)],
    cli=lambda a: [f"sudo install -o tomcat -g tomcat -m 0640 {shlex.quote(a['war'])} {WEBAPPS}/{a['app']}.war", f"curl -I {url(a['app'])}"],
))


def _undeploy_guards(a, ctx):
    g = [Guard("confirm", T(f"{url(a['app'])} stops answering; Tomcat deletes {WEBAPPS}/{a['app']}/.",
                            f"{url(a['app'])} 가 응답하지 않게 되고 Tomcat 이 {WEBAPPS}/{a['app']}/ 를 삭제합니다."))]
    return g


def _undeploy_plan(a, ctx):
    if not ctx.executor.exists(f"{WEBAPPS}/{a['app']}.war"):
        raise V.ValidationError("app", f"{a['app']}.war is not in {WEBAPPS}: only .war deployments are undeployed here "
                                "(an unpacked folder without a .war is left alone)")
    return [Step(["rm", "-f", "--", f"{WEBAPPS}/{a['app']}.war"])]


register(Action(
    id="tomcat.undeploy", area="services", title=T("Undeploy a web application", "웹 애플리케이션 배포 해제"), risk="medium",
    privileged=True, helper=True, commands=["rm", "curl"],
    summary=T("Removes NAME.war; Tomcat undeploys the application and deletes its unpacked folder.",
              "NAME.war 를 지우면 Tomcat 이 애플리케이션을 내리고 압축 해제 폴더를 삭제합니다."),
    params=[Param("app", required=True, validate=_app)],
    guards=_undeploy_guards, plan=_undeploy_plan, remote=same_argv(_undeploy_plan),
    verify=lambda a, ctx: [
        Check(T(f"{WEBAPPS}/{a['app']} removed by Tomcat", f"Tomcat 이 {WEBAPPS}/{a['app']} 삭제"),
              ["test", "!", "-e", f"{WEBAPPS}/{a['app']}"], privileged=True, retries=WAIT),
        http_code(a["app"], False)],
))
