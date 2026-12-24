"""apt decides what is removed, so LAC asks apt before it warns. Found and reproduced on 2026-12-25."""
import pytest
from fake_system import Box, ask, levels, text

from lac.core.validators import ValidationError

PURGE_CLIENT = "Purg openssh-server [1:9]\nPurg openssh-client [1:9]\nPurg openssh-sftp-server [1:9]\n"


def remove(names, answers, remote=False, **kw):
    return ask("package.remove", {"packages": names, **kw}, Box(answers=answers, remote=remote))[0]


@pytest.mark.parametrize("remote", [False, True])
def test_a_harmless_name_that_takes_the_ssh_server_along(remote):
    g = remove(["openssh-client"], {"apt-get -s purge": PURGE_CLIENT}, remote, purge=True)
    assert [x.retype for x in g] == ["openssh-server"] and "openssh-sftp-server" in text(g)


def test_other_removals_are_shown():
    g = remove(["nginx-common"], {"apt-get -s remove": "Remv nginx [1.24]\nRemv nginx-common [1.24]\n"})
    assert levels(g) == ["confirm"] and "1 other package(s): nginx." in text(g)
    g = remove(["tree"], {"apt-get -s remove": "Remv tree [2]\n"})
    assert levels(g) == ["confirm"] and "other package" not in text(g)


def test_no_answer_from_apt_is_not_a_yes():
    assert levels(remove(["tree"], {"apt-get -s remove": ("", 100)})) == ["retype"]


@pytest.mark.parametrize("aid", ["package.remove", "package.install", "package.upgrade"])
@pytest.mark.parametrize("name", ["sud.", "openssh-serve.", "s+do", "bash+"])
def test_a_pattern_is_not_a_package_name(aid, name):
    box = Box(answers={"dpkg-query -W": ("", 1), "apt-cache pkgnames": "sudo\nsudo-ldap\n"})
    with pytest.raises(ValidationError):
        ask(aid, {"packages": [name]}, box)


def test_names_with_a_dot_or_plus_that_exist():
    box = Box(answers={"dpkg-query -W": "g++\n", "apt-cache pkgnames g++": "g++-12\ng++\n", "apt-get -s remove": "Remv g++ [4]\n"})
    assert levels(ask("package.remove", {"packages": ["g++"]}, box)[0]) == ["confirm"]
    assert levels(ask("package.install", {"packages": ["g++"]}, box)[0]) == []


def test_installing_something_that_removes_something():
    box = Box(answers={"apt-get -s install": "Remv ufw [0.36]\nInst firewalld (2.1)\n"})
    g, _ = ask("package.install", {"packages": ["firewalld"]}, box)
    assert [x.retype for x in g] == ["ufw"]
    box = Box(answers={"apt-get -s install": "Remv exim4 [4]\nInst postfix (3)\n"})
    g, _ = ask("package.install", {"packages": ["postfix"]}, box)
    assert levels(g) == ["confirm"] and "exim4" in text(g)
    assert levels(ask("package.install", {"packages": ["tree"]}, Box(answers={"apt-get -s install": "Inst tree (2)\n"}))[0]) == []


def test_upgrading_something_that_removes_something():
    box = Box(answers={"apt-get -s install --only-upgrade": "Remv network-manager [1]\nInst libnm0 [1] (2)\n"})
    assert [x.retype for x in ask("package.upgrade", {"packages": ["libnm0"]}, box)[0]] == ["network-manager"]


def test_sources_that_apt_does_not_check():
    from lac.core.queries import aptsrc
    lst = aptsrc.parse_list("x.list", "deb [trusted=yes] http://a s main\ndeb [arch=amd64 allow-insecure=yes] http://b s main\n"
                                      "deb [trusted=no signed-by=/k.gpg] http://c s main\ndeb http://d s main\n")
    assert [r["unchecked"] for r in lst] == [True, True, False, False]
    src = aptsrc.parse_sources("x.sources", "Types: deb\nURIs: http://a\nSuites: s\nTrusted: Yes\n\nTypes: deb\nURIs: http://b\nSuites: s\nAllow-Insecure: 1\n\n"
                                            "Types: deb\nURIs: http://c\nSuites: s\nSigned-By: /k.gpg\n")
    assert [r["unchecked"] for r in src] == [True, True, False]
