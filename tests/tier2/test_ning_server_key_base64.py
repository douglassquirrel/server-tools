"""Tier 2: NEBIUS_PRIVATE_KEY in base64 on one line (open question 133): lobster-tools' `secrets set` refuses a value
with a line break, and a PEM key has several, so the key may also come as its file in base64."""
import base64

import pytest
from conftest import PRIVATE_KEY

XFAIL = pytest.mark.xfail(strict=True, reason="waiting for the code")
NOT_A_KEY = ("ning-server: NEBIUS_PRIVATE_KEY in the environment is neither a private key in PEM form nor one in "
             "base64 on one line: put it into the secret set again, as  base64 < KEY.pem | tr -d '\\n' | secrets set "
             "--stdin ning-example NEBIUS_PRIVATE_KEY\n")


def ning(clock, *args):
    from servertools import nebiusserver
    return nebiusserver.main(list(args), clock=clock)


@XFAIL
def test_a_key_in_base64_is_written_out_as_its_pem_text(ning_site, clock, monkeypatch):
    monkeypatch.setenv("NEBIUS_PRIVATE_KEY", base64.b64encode(PRIVATE_KEY.encode()).decode())
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    assert ning_site.files(1) == f"folder 700\nkey.pem 600\n{PRIVATE_KEY}"


@XFAIL
def test_base64_with_spaces_or_a_last_newline_is_taken_too(ning_site, clock, monkeypatch):
    text = base64.b64encode(PRIVATE_KEY.encode()).decode()
    monkeypatch.setenv("NEBIUS_PRIVATE_KEY", " " + text[:20] + " " + text[20:] + "\n")
    ning_site.instance("STOPPED")
    assert ning(clock, "state") == 0
    assert ning_site.files(1) == f"folder 700\nkey.pem 600\n{PRIVATE_KEY}"


@XFAIL
@pytest.mark.parametrize("value", ["abc123notakey", base64.b64encode(b"just some words\n").decode(), "!!!!"])
def test_anything_else_is_refused_without_naming_it(ning_site, clock, capfd, monkeypatch, value):
    monkeypatch.setenv("NEBIUS_PRIVATE_KEY", value)
    assert ning(clock, "state") == 172
    err = capfd.readouterr().err
    assert err == NOT_A_KEY
    assert value.strip() not in err
    assert ning_site.calls("nebius") == []
