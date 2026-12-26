"""Tier 1: no message of cleanroom's, or of card's about a planned stop, names a command of ours that cannot be typed as it stands (gardener's M4 of its reading of 1699a63, 26 December 2026): no command of ours is on a PATH, and `./cleanroom` works in one folder alone. The texts are looked through, so that a new one is found too."""
import ast
import re
from pathlib import Path

import pytest

from servertools import typed

SOURCES = sorted(path for kind in ("cleanroom", "cardstop") for path in Path(typed.__file__).parent.glob(f"{kind}*.py"))
NO_PATH = re.compile(r"\./(cleanroom|card)\b|(?<![\w/.-])(cleanroom (open|close|status|backup)|card (cancel-stop|release|status|stop|reserve|hold|run|log|free))\b")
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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_no_message_names_a_command_of_ours_without_its_path():
    found = [f"{path.name}:{line}: {text}" for path in SOURCES for line, text in texts(ast.parse(path.read_text(encoding="utf-8"))) if NO_PATH.search(text)]
    assert found == []


def test_the_look_finds_one():
    tree = ast.parse('def f(a):\n    """card status: a docstring."""\n    say(f"{a}: run sudo ./cleanroom close")\n    say("card release frees it")\n    say("/opt/x/card release")\n')
    assert [bool(NO_PATH.search(text)) for _, text in sorted(texts(tree))] == [True, True, False]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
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


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_folder_given_by_a_relative_name_is_named_whole(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert typed.card("queue", "status").endswith(f"/card --dir {tmp_path.resolve()}/queue status")
