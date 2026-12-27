"""Tier 1: no message of cleanroom's, or of card's about a planned stop, names a command of ours that cannot be typed as it stands (gardener's M4 of its reading of 1699a63, 26 December 2026): no command of ours is on a PATH, and `./cleanroom` works in one folder alone. The texts are looked through, so that a new one is found too."""
import ast
import re
from pathlib import Path

import pytest

from servertools import typed

WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


SOURCES = sorted(path for kind in ("cleanroom", "cardstop") for path in Path(typed.__file__).parent.glob(f"{kind}*.py"))
NO_PATH = re.compile(r"\./(cleanroom|card)\b|(?<![\w/.-])(cleanroom (open|close|status|backup(?! of ))|card (cancel-stop|release|status|stop|reserve|hold|run|log|free))\b")
SHOWN_BY_HELP = {"DESCRIPTION", "EXIT_CODES", "usage", "description", "help"}          # the usage: there the name alone is right


def texts(tree):
    """Each text of a module that a person may read: no docstring, and nothing of --help."""
    left_out = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and body and isinstance(body[0], ast.Expr):
            left_out.add(id(body[0].value))
        named = [target.id for target in getattr(node, "targets", []) if isinstance(target, ast.Name)] if isinstance(node, ast.Assign) else [node.arg] if isinstance(node, ast.keyword) else []
        if SHOWN_BY_HELP & set(named):
            left_out.update(id(one) for one in ast.walk(node.value))
    return [(node.lineno, node.value) for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in left_out]


def test_no_message_names_a_command_of_ours_without_its_path():
    found = [f"{path.name}:{line}: {text}" for path in SOURCES for line, text in texts(ast.parse(path.read_text(encoding="utf-8"))) if NO_PATH.search(text)]
    assert found == []


def test_the_look_finds_one():
    tree = ast.parse('def f(a):\n    """card status: a docstring."""\n    say(f"{a}: run sudo ./cleanroom close")\n    say("card release frees it")\n    say("/opt/x/card release")\n')
    assert [bool(NO_PATH.search(text)) for _, text in sorted(texts(tree))] == [True, True, False]


def test_a_release_that_an_account_could_change_is_not_named_to_be_run_as_root(tmp_path, monkeypatch):
    """An account's own copy of card would tell a person to run that copy with sudo."""
    current = tmp_path / "current"
    monkeypatch.setattr(typed, "CURRENT", current)
    monkeypatch.setattr(typed, "_roots_alone", lambda: False)
    assert typed.line("card") == f"sudo {typed.RELEASE}/card"          # none is installed there: nothing better to name
    current.mkdir()
    assert typed.line("card") == f"sudo {current}/card"
    monkeypatch.setattr(typed, "_roots_alone", lambda: True)
    assert typed.line("card") == f"sudo {typed.RELEASE}/card"


def test_a_folder_given_by_a_relative_name_is_named_whole(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert typed.card("queue", "status").endswith(f"/card --dir {tmp_path.resolve()}/queue status")


# All of card's and cleanroom's modules, and server-boot and server-setup too (what Settled 299 left)

EVERY_SOURCE = sorted({*(path for kind in ("card", "cleanroom") for path in Path(typed.__file__).parent.glob(f"{kind}*.py")
                         if not path.name.startswith(("cardview", "cardpause"))),                       # card-view and card-pause are commands of their own, on the Mac
                       *(Path(typed.__file__).parent / name for name in ("releaseinstall.py", "rootsown.py"))})
EVERY_NO_PATH = re.compile(r"\./(cleanroom|card|server-boot|server-setup)\b|(?<![\w/.-])(?<!by )(cleanroom (open|close|status|backup(?! of ))|"
                           r"card (cancel-stop|release|status|stop|reserve|hold|run|log|free|install-release)|server-boot --here|server-setup log)\b")
USAGE_FORMS = ("card run --who NAME --name TEXT --limit DURATION -- COMMAND",)       # the usage, said again in an argument error: as argparse says it
NAMES_NOT_LINES = {"FREEING", "USAGE", "RELEASE_USAGE"}                                  # card's own name for nobody's card, and the usage of hold and install-release


def every_text(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    named = {(one.lineno, one.value) for node in ast.walk(tree) if isinstance(node, ast.Assign) and NAMES_NOT_LINES & {target.id for target in node.targets if isinstance(target, ast.Name)}
             for one in ast.walk(node.value) if isinstance(one, ast.Constant)}
    return [found for found in texts(tree) if found not in named]


def test_no_message_of_card_or_cleanroom_names_a_command_of_ours_without_its_path():
    found = [f"{path.name}:{line}: {text}" for path in EVERY_SOURCE for line, text in every_text(path)
             if EVERY_NO_PATH.search(text) and not any(form in text for form in USAGE_FORMS)]
    assert found == []


# server-boot and server-setup at the machine's own keyboard (gardener's reading of 7be9521, D improve 1: the way back from a closed network was a line that no shell finds)

SERVER_SOURCES = sorted(path for path in Path(typed.__file__).parent.glob("server*.py") if path.name != "serverbootcli.py")          # that one holds the usage alone
AT_THE_KEYBOARD = re.compile(r"\./server-(boot|setup)\b|(?<![\w/.-])(server-boot --here|server-setup ([a-z-]+ ){1,2}--here|server-setup read-only (on|off))\b")


@WAITING
def test_no_message_of_server_boot_or_server_setup_has_a_person_type_a_line_without_its_path():
    found = [f"{path.name}:{line}: {text}" for path in [*SERVER_SOURCES, *EVERY_SOURCE] for line, text in every_text(path)
             if AT_THE_KEYBOARD.search(text) and not text.startswith("# server-tools' ")]          # the first line of a file that we write says whose it is
    assert found == []


def test_that_look_finds_each_kind():
    lines = ["type sudo ./server-setup read-only off --here", "server-boot --here list says what there is", "run server-setup network reopen --here", "server-setup read-only off first",
             "sudo /opt/x/server-setup network reopen --here", "see server-setup hold status"]
    assert [bool(AT_THE_KEYBOARD.search(line)) for line in lines] == [True, True, True, True, False, False]


@WAITING
def test_a_line_that_the_mac_says_for_the_server_names_the_release_installed_there():
    """This Mac's own folder is no path on the server."""
    assert typed.there("server-setup", "read-only", "off", "--here") == "sudo /data/work/server-tools/current/server-setup read-only off --here"
