"""Tier 1: a casual sandbox's set file, read as a pure function, and the systemd lines made from it (model-manager's Request 49;
PLAN.md, "server-boot mount, server-boot add --sandbox, card's SANDBOX= and run --no-output", and open question 119).

The set file `/etc/card-sandbox/NAME.conf` holds only `MEMORY=/run/NAME` (the memory disk, a server-boot mount) and one `ALLOW=PATH` line
for each path that may be written besides it. The properties themselves are fixed in code, so no file can weaken the sandbox. Both
server-boot (the unit's lines) and card (the `-p` words of a transient unit) take them from `sandboxset.properties`.

The module servertools/sandboxset.py: each test imports it itself.."""
import os
import stat

import pytest

GOOD = """\
# the casual set: chat words stay in memory
MEMORY=/run/casual

ALLOW=/data/work/model-manager-tools/cache
ALLOW=/data/card-queue
ALLOW=/data/hf/modules
"""


def sandboxset():
    from servertools import sandboxset as module
    return module


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """SET_FOLDER, the folder of set files, made in a place of the test's own."""
    path = tmp_path / "card-sandbox"
    path.mkdir()
    monkeypatch.setattr(sandboxset(), "SET_FOLDER", path)
    return path


def write_set(folder, text=GOOD, mode=0o644):
    path = folder / "casual.conf"
    path.write_text(text, encoding="utf-8")
    os.chmod(path, mode)
    return path


def refusal(text, name="casual"):
    """What parse_set says of a text it refuses."""
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().parse_set(text, name)
    return caught.value.message


# parse_set

def test_reads_a_set():
    assert sandboxset().parse_set(GOOD, "casual") == sandboxset().SandboxSet(
        "casual", "/run/casual", ["/data/work/model-manager-tools/cache", "/data/card-queue", "/data/hf/modules"])


def test_a_set_may_allow_nothing_besides_its_memory():
    assert sandboxset().parse_set("MEMORY=/run/film\n", "film") == sandboxset().SandboxSet("film", "/run/film", [])


def test_comment_and_blank_lines_of_a_set_are_skipped_and_a_value_may_be_quoted():
    assert sandboxset().parse_set('  # one\n\nMEMORY = "/run/casual"\n\t# two\nALLOW=\'/data/a\'\n', "casual") == sandboxset().SandboxSet(
        "casual", "/run/casual", ["/data/a"])


@pytest.mark.parametrize("text, words", [
    ("MEMORY=/run/casual\njust words\n", "casual.conf line 2: not KEY=value: 'just words'"),
    ("MEMORY=/run/casual\nCOLOUR=red\n", "casual.conf line 2: unknown setting 'COLOUR': a set has MEMORY and ALLOW"),
    ("ALLOW=/data/a\n", "casual.conf has no MEMORY: a set needs one MEMORY line, the memory disk"),
    ("MEMORY=/run/casual\nMEMORY=/run/other\n", "casual.conf line 2: MEMORY is given twice: a set has one memory disk"),
    ("MEMORY=\n", "casual.conf line 1: MEMORY is empty"),
    ("MEMORY=/run/casual\nALLOW=\n", "casual.conf line 2: ALLOW is empty"),
    ("MEMORY=/data/work\n", "casual.conf line 1: MEMORY: '/data/work' is not a memory disk: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("MEMORY=/run/Casual\n", "casual.conf line 1: MEMORY: '/run/Casual' is not a memory disk: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("MEMORY=/run/a/b\n", "casual.conf line 1: MEMORY: '/run/a/b' is not a memory disk: give /run/NAME, NAME of a-z, 0-9 and _"),
    ("MEMORY=/run/casual\nALLOW=data/a\n", "casual.conf line 2: ALLOW: 'data/a' is not a whole path: give one beginning /, with no space, quote, $, % or \\, no .. and not / itself"),
    ("MEMORY=/run/casual\nALLOW=/a b\n", "casual.conf line 2: ALLOW: '/a b' is not a whole path: give one beginning /, with no space, quote, $, % or \\, no .. and not / itself"),
    ("MEMORY=/run/casual\nALLOW=/a/../b\n", "casual.conf line 2: ALLOW: '/a/../b' is not a whole path: give one beginning /, with no space, quote, $, % or \\, no .. and not / itself"),
    ("MEMORY=/run/casual\nALLOW=/\n", "casual.conf line 2: ALLOW: '/' is not a whole path: give one beginning /, with no space, quote, $, % or \\, no .. and not / itself"),
    ("MEMORY=/run/casual\nALLOW=/a$b\n", "casual.conf line 2: ALLOW: '/a$b' is not a whole path: give one beginning /, with no space, quote, $, % or \\, no .. and not / itself"),
])
def test_refuses_a_set_that_is_wrong_naming_its_line(text, words):
    assert refusal(text) == f"sandbox set casual: {words}"


def test_the_message_is_carried_whole_in_the_error():
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().parse_set("COLOUR=red\n", "casual")
    assert str(caught.value) == caught.value.message


# properties

def test_the_properties_are_fixed_and_the_writable_paths_are_the_memory_and_the_allow_list():
    sset = sandboxset().SandboxSet("casual", "/run/casual", ["/data/work/model-manager-tools/cache", "/data/card-queue"])
    assert sandboxset().properties(sset) == [
        "ProtectSystem=strict", "ProtectHome=read-only", "PrivateTmp=yes", "NoNewPrivileges=yes", "PrivateDevices=no",
        "ReadWritePaths=/run/casual /data/work/model-manager-tools/cache /data/card-queue"]


def test_with_nothing_allowed_the_only_writable_path_is_the_memory():
    assert sandboxset().properties(sandboxset().SandboxSet("film", "/run/film", []))[-1] == "ReadWritePaths=/run/film"


def test_the_name_of_a_set_is_a_plain_name():
    assert [sandboxset().valid_name(name) for name in ("casual", "a", "film-2", "9x", "x" * 40)] == [True] * 5
    assert [sandboxset().valid_name(name) for name in ("", "Casual", "-a", "a b", "a/b", "../x", "x" * 41, "a_b", "é")] == [False] * 9


# read_set

def test_reads_a_set_file_from_the_folder(folder):
    write_set(folder)
    assert sandboxset().read_set("casual") == sandboxset().parse_set(GOOD, "casual")


def test_a_set_with_no_file_says_where_it_looked_and_what_to_write(folder):
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == (f"sandbox set casual: there is no file {folder}/casual.conf: write one, with MEMORY=/run/NAME "
                                   "and an ALLOW=PATH line for each path that may be written besides")


def test_a_set_file_that_is_a_link_is_refused(folder, tmp_path):
    real = tmp_path / "real.conf"
    real.write_text(GOOD, encoding="utf-8")
    (folder / "casual.conf").symlink_to(real)
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == "sandbox set casual: casual.conf is a link, not a plain file: no set is read from it"


@pytest.mark.parametrize("mode", [0o664, 0o646, 0o666])
def test_a_set_file_others_can_write_is_refused(folder, mode):
    write_set(folder, mode=mode)
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == "sandbox set casual: casual.conf can be written by others than the user running this: no set is read from it"
    assert stat.S_IMODE(os.stat(folder / "casual.conf").st_mode) == mode  # never mended by reading it


def test_a_set_file_of_another_user_is_refused(folder, monkeypatch):
    write_set(folder)
    monkeypatch.setattr(os, "getuid", lambda: os.stat(folder / "casual.conf").st_uid + 1)
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == "sandbox set casual: casual.conf can be written by others than the user running this: no set is read from it"


def test_a_set_file_with_a_wrong_line_names_the_line(folder):
    write_set(folder, "MEMORY=/run/casual\nCOLOUR=red\n")
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == "sandbox set casual: casual.conf line 2: unknown setting 'COLOUR': a set has MEMORY and ALLOW"


def test_a_name_that_is_no_name_is_refused_before_any_file_is_looked_for(folder):
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("../casual")
    assert caught.value.message == "sandbox set ../casual: not a set name: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit"


def test_a_file_that_is_not_text_is_refused_plainly(folder):
    (folder / "casual.conf").write_bytes(b"MEMORY=/run/casual\n\xff\xfe\n")
    os.chmod(folder / "casual.conf", 0o644)
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == "sandbox set casual: casual.conf is not text (UTF-8)"


# a set file of root's, read by a user who is not root (the non-root rehearsal of 21 December 2026)

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")

def as_root_owned(monkeypatch, path):
    """Make the file look as if root owned it, and the one reading it as another user: lstat says uid 0 for that path, getuid says 4242."""
    real = os.lstat

    def lstat(target, *args, **kwargs):
        found = real(target, *args, **kwargs)
        if os.fspath(target) != os.fspath(path):
            return found
        fields = list(found)
        fields[stat.ST_UID] = 0
        return os.stat_result(fields)

    monkeypatch.setattr(os, "lstat", lstat)
    monkeypatch.setattr(os, "getuid", lambda: 4242)


@WAITING
def test_a_set_file_of_root_is_read_by_a_user_who_is_not_root(folder, monkeypatch):
    path = write_set(folder)
    as_root_owned(monkeypatch, path)
    assert sandboxset().read_set("casual") == sandboxset().parse_set(GOOD, "casual")


@pytest.mark.parametrize("mode", [0o664, 0o646])
def test_a_set_file_of_root_that_others_can_write_is_refused_all_the_same(folder, monkeypatch, mode):
    path = write_set(folder, mode=mode)
    as_root_owned(monkeypatch, path)
    with pytest.raises(sandboxset().SandboxSetError) as caught:
        sandboxset().read_set("casual")
    assert caught.value.message == "sandbox set casual: casual.conf can be written by others than the user running this: no set is read from it"
