"""Tier 2: words that must agree on the server before each thing server-copy does there, in the same command (gardener's reading of card-try, 0eef736, 26 December 2026, mend 1; PLAN.md, Settled 307): a copy that is made again after hours asks again.
card-try gives them; no flag does."""
import pytest

from servertools import servercopy

NOT_FIRST = 223          # what they end with where they do not agree
NO = ("sh", "-c", f"echo 'not now' >&2; exit {NOT_FIRST}", "sh")
YES = ("sh", "-c", 'exec "$@"', "the first words")
WAITING = pytest.mark.xfail(strict=True, reason="waiting for the code")


@pytest.fixture
def words(site, disk, tmp_path):
    """The words of each thing that server-copy does."""
    (tmp_path / "mine").write_text("mine\n", encoding="utf-8")
    new = str(site.results.parent / "new")
    return {"get": ["get", str(site.results), str(tmp_path / "home")], "put": ["put", str(tmp_path / "mine"), new], "replace": ["--replace", "put", str(tmp_path / "mine"), new], "ls": ["ls", str(site.results)],
            "rm": ["--who", "film", "rm", str(disk[0] / "J1")]}


@WAITING
@pytest.mark.parametrize("what", ["get", "put", "replace", "ls", "rm"])
def test_where_the_first_words_do_not_agree_nothing_is_done_nor_tried_again(site, disk, words, tmp_path, capfd, what):
    assert servercopy.main(words[what], first=NO) == NOT_FIRST
    said = capfd.readouterr()
    assert said.out == "" and said.err.endswith("not now\nserver-copy: that is not to be done on gex now, as said above\n")
    assert not (tmp_path / "home").exists() and not (site.results.parent / "new").exists() and (disk[0] / "J1").exists()


@WAITING
def test_where_they_agree_all_is_as_without_them_and_every_call_carries_them(site, words, tmp_path):
    assert [servercopy.main(words[what], first=YES) for what in ("get", "put", "replace", "ls", "rm")] == [0, 0, 0, 0, 0]
    assert (site.results.parent / "new" / "mine").exists() and len(list((tmp_path / "home" / site.results.name).rglob("*"))) == len(list(site.results.rglob("*")))
    assert site.ssh_calls() and all("the first words" in call[-1] for call in site.ssh_calls())
