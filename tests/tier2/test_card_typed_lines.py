"""Tier 2: a line that card tells a person to type is typed (PLAN.md, Settled 299; the way: typed_lines.py)."""
import pytest
from conftest import card_main, write_state
from test_card_run_as_root import MIAO, as_caller, run_film
from test_card_sandbox import install, marks, sets, start_used, stubs  # noqa: F401
from test_release_install import NOW2, T1, T2, A, B, projects, put, refusal, release  # noqa: F401
from typed_lines import after, typed

from servertools import card, cardload

# card

def test_the_line_that_ends_a_hold_is_typed(clock, folder, capsys, tmp_path):
    assert card_main(clock, "--dir", str(folder), "hold", "--who", "film", "--for", "8h", "the third film") == 0
    typed(after(capsys.readouterr().out, "sooner with: ", "\n"), tmp_path / "typed")


def test_the_line_that_shows_the_holds_is_typed(clock, folder, capsys, tmp_path):
    write_state(folder)
    assert card_main(clock, "--dir", str(folder), "hold", "--end", "4", "--who", "film") == 121
    typed(after(capsys.readouterr().err, "now: ", " shows"), tmp_path / "typed")


def test_the_line_that_lists_the_jobs_is_typed(clock, folder, capsys, tmp_path):
    write_state(folder)
    assert card_main(clock, "--dir", str(folder), "wait", "9") == 125
    typed(after(capsys.readouterr().err, "no job 9: ", " lists"), tmp_path / "typed")


def test_the_line_for_the_queues_own_account_is_typed(clock, folder, capsys, monkeypatch, tmp_path):
    write_state(folder)
    as_caller(monkeypatch, 0, MIAO)
    assert run_film(clock, folder) == 134
    line = after(capsys.readouterr().err, "Run card as miao: ", " ...")
    typed(line + " --who film --name test --limit 1h -- true", tmp_path / "typed")



def test_the_line_that_goes_back_to_the_release_before_is_typed(projects, tmp_path):  # noqa: F811
    put(projects, release(B, T2))
    words = refusal(projects, release(A, T1), when=NOW2)
    typed(after(words, "the current one use ", "; "), tmp_path / "typed")


# What Settled 299 left: card's two lines for server-boot (forms with words to fill in, filled in here)

@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_line_that_starts_a_sandboxed_service_with_server_boot_is_typed(clock, folder, marks, stubs, sets, monkeypatch, tmp_path):  # noqa: F811
    install(folder, marks, stubs)
    monkeypatch.setattr(cardload, "running_user", lambda: (1001, "miao"))
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    line = after(caught.value.message, "Start the service with server-boot (", "), not with card")
    typed(line.replace("WHO", "film").replace("NAME", "page").replace("PROGRAM", "/usr/bin/true"), tmp_path / "typed")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_line_that_makes_the_memory_disk_is_typed(clock, folder, marks, stubs, sets, monkeypatch, tmp_path):  # noqa: F811
    install(folder, marks, stubs)
    monkeypatch.setattr(cardload, "is_mounted", lambda mount: mount != "/run/casual")
    with pytest.raises(card.CardError) as caught:
        start_used(clock, folder, ["alpha"])
    line = after(caught.value.message, "is not mounted (", " makes it)")
    typed(line.replace("SIZE", "1G").replace("MODE", "0700").replace("OWNER", "miao"), tmp_path / "typed")
