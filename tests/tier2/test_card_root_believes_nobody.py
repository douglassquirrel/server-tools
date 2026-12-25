"""Tier 2: what was left of gardener's reading of bbed780 (25 December 2026; PLAN.md, Settled 279): root believes a card.conf only once it is settled whose it is (M1's second half), what root asks of card through a process of the account's
is asked of the one real folder (M2), and install-release looks for holds the same way (I2)."""
import json
import os
from types import SimpleNamespace

import pytest
from conftest import START, write_state
from test_card_install_release_verb import release_file
from test_card_stop_told import card

from servertools import cardapart, cardowner, cardstate, serverreadonly
from servertools.cardbase import CardError


@pytest.fixture
def held(folder):
    write_state(folder)
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    state["holds"] = [{"id": 1, "who": "film", "what": "the third film", "since": START, "until": 9_000_000_000}, {"id": 2, "who": "lab", "what": "over", "since": START, "until": START}]
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")
    return folder


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_root_reads_no_card_conf_before_it_is_settled_whose_it_is(folder, monkeypatch):
    """The next way round it is refused too, whichever it is."""
    cardowner.forget()
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    with pytest.raises(CardError, match="whose queue .* is has not been settled: root reads nothing of it"):
        cardstate.Folder(folder)


def test_whoever_is_not_root_reads_it_as_ever(folder):
    cardowner.forget()
    assert cardstate.Folder(folder).conf["OWNER"] == "ana"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_folder_that_the_accounts_process_is_given_is_the_real_one(folder, tmp_path, monkeypatch):
    """A link that is turned after it was asked whose the folder is leads nobody elsewhere."""
    asked, link = [], tmp_path / "named-so"
    link.symlink_to(folder)
    monkeypatch.setattr(serverreadonly, "ROOT", tmp_path)
    monkeypatch.setattr(cardapart, "converse", lambda real, words, within, hear: (asked.append(os.fspath(real)), hear('{"done": []}')))
    cardapart.jobs_of("/named-so")
    assert asked == [os.path.realpath(folder)]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_holds_that_stand_are_told_by_the_accounts_process(held):
    assert cardapart.holds_of(str(held)) == [{"id": 1, "who": "film", "what": "the third film", "since": START, "until": 9_000_000_000}]


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("answer", ['[{"id": 1}]', '[{"id": 1, "who": "a", "what": "b", "since": "x", "until": 3}]', '[{"id": "1", "who": "a", "what": "b", "since": 1, "until": 3}]', '7'])
def test_holds_in_another_form_are_no_answer(folder, monkeypatch, answer):
    monkeypatch.setattr(cardapart, "converse", lambda real, words, within, hear: hear(f'{{"done": {answer}}}'))
    with pytest.raises(cardapart.CardUnusable):
        cardapart.holds_of(str(folder))


# install-release as root

@pytest.fixture
def as_root(monkeypatch):
    """Root installs; what it asks of card is written down."""
    found = SimpleNamespace(asked=[], answer=[])
    monkeypatch.setattr(os, "geteuid", lambda: 0)

    def holds_of(where):
        found.asked.append(where)
        if isinstance(found.answer, Exception):
            raise found.answer
        return found.answer
    monkeypatch.setattr(cardapart, "holds_of", holds_of)
    return found


def install(clock, folder, tmp_path):
    (tmp_path / "projects").mkdir()
    return card(clock, folder, "install-release", str(release_file(tmp_path)), "--projects", str(tmp_path / "projects"), "--dry-run")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_as_root_install_release_has_the_queues_account_look_for_holds(clock, held, as_root, tmp_path, capsys):
    as_root.answer = [{"id": 1, "who": "film", "what": "the third film", "since": START, "until": START + 3600}]
    assert install(clock, held, tmp_path) == 132
    assert as_root.asked == [str(held)] and "work is going on here: hold 1, film, since 08:00Z until 09:00Z: the third film." in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_as_root_install_release_says_that_it_cannot_be_told_and_repeats_no_line_of_a_file(clock, folder, as_root, tmp_path, capsys):
    """card.conf may be a link to a file that only root may read."""
    (folder / "card.conf").write_text("root:a-secret:1:2\n", encoding="utf-8")
    as_root.answer = cardapart.CardUnusable("card.conf cannot be read")
    assert install(clock, folder, tmp_path) == 132
    err = capsys.readouterr().err
    assert "whether work is going on here cannot be told (card.conf cannot be read)" in err and "a-secret" not in err
