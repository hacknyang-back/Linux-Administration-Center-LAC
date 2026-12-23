"""apt reads `name-` as "remove name": package.install must not be a way to remove a package without package.remove's warning."""
import pytest

from lac.core import validators as V


@pytest.mark.parametrize("name", ["sudo-", "openssh-server-", "sudo-:amd64", "a\n"])
def test_apt_removal_suffix_is_refused(name):
    if name.endswith("\n"):
        assert V.package(name) == "a"        # stripped, as before
        return
    with pytest.raises(V.ValidationError):
        V.package(name)


@pytest.mark.parametrize("name", ["g++", "libstdc++6", "python3-venv", "libc6:amd64", "0ad"])
def test_real_names_still_work(name):
    assert V.package(name) == name
