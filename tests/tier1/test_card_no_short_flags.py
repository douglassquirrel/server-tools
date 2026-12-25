"""Tier 1: card takes no shortened flag, for any verb: a later flag with the same beginning would change what an old command line means."""
import pytest

from servertools import card, cardbase


@pytest.mark.parametrize("line", [
    "run --who film --name x --limit 1h --stop -- true", "status --js", "reserve 1h --wai", "release --fre", "usage --js", "usage --sinc 2027-01-15", "wait 3 --out", "--di /tmp status",
])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_shortened_flag_is_refused(line, capsys):
    with pytest.raises(cardbase.CardError) as refused:
        card.parse(line.split())
    assert refused.value.code == 2
    assert ("invalid choice: '/tmp'" if line.startswith("--di ") else "unrecognized arguments") in capsys.readouterr().err
