"""Tier 1: vmiao-server's check of a code from the phone's authenticator app (TOTP, RFC 6238)."""
import pytest

from servertools import awsserver

RFC_KEY = b"12345678901234567890"  # RFC 6238's SHA-1 test key
RFC_SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # the same key in base32, as a phone app takes it


@pytest.mark.parametrize(
    "seconds, code",
    [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"),
     (2000000000, "279037")],
)
def test_gives_the_rfc_6238_codes_for_its_sha1_test_key(seconds, code):
    assert awsserver.totp(RFC_KEY, seconds // 30) == code


@pytest.mark.parametrize("text", [RFC_SEED, RFC_SEED.lower(), "gezd gnbv gy3t qojq gezd gnbv gy3t qojq",
                                  " GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ\n"])
def test_reads_a_base32_seed_in_either_case_with_spaces(text):
    assert awsserver.read_seed(text) == RFC_KEY


@pytest.mark.parametrize("text", ["", "   ", "GEZDGNBV1", "not base32!", "GEZDGNBVGY3TQOJ"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_seed_that_is_not_base32_without_showing_it(text):
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.read_seed(text, secret_set="aws-example")
    assert caught.value.code == 172
    assert caught.value.message == (
        "vmiao-server: TOTP_SEED in the environment is not a base32 seed: put the seed shown when it was made "
        "into the secret set again with  secrets set aws-example TOTP_SEED")
    assert text.strip() == "" or text.strip() not in caught.value.message


NOW = 1111111111  # step 37037037; its code is 050471


def test_takes_the_current_code_and_gives_its_step():
    assert awsserver.accept_code("050471", RFC_KEY, NOW, last_step=0) == 37037037


@pytest.mark.parametrize("seconds_ago", [30, 60])
def test_takes_a_code_up_to_a_minute_old(seconds_ago):
    code = awsserver.totp(RFC_KEY, (NOW - seconds_ago) // 30)
    assert awsserver.accept_code(code, RFC_KEY, NOW, last_step=0) == (NOW - seconds_ago) // 30


def test_takes_the_next_steps_code_for_a_phone_a_little_ahead():
    code = awsserver.totp(RFC_KEY, NOW // 30 + 1)
    assert awsserver.accept_code(code, RFC_KEY, NOW, last_step=0) == NOW // 30 + 1


@pytest.mark.parametrize("step_offset", [-3, 2])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_code_from_outside_the_window(step_offset):
    code = awsserver.totp(RFC_KEY, NOW // 30 + step_offset)
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.accept_code(code, RFC_KEY, NOW, last_step=0)
    assert (caught.value.code, caught.value.message) == (
        173, ("vmiao-server: that code is not the phone's current one: send the code the phone shows now "
             "(if it keeps happening, check the phone's clock); nothing was done"))


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_code_already_taken():
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.accept_code("050471", RFC_KEY, NOW, last_step=37037037)
    assert (caught.value.code, caught.value.message) == (
        173, "vmiao-server: that code has been taken already: send the next one the phone shows; nothing was done")


def test_refuses_an_older_code_once_a_later_one_was_taken():
    older = awsserver.totp(RFC_KEY, NOW // 30 - 1)
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.accept_code(older, RFC_KEY, NOW, last_step=NOW // 30)
    assert caught.value.code == 173
    assert "taken already" in caught.value.message


@pytest.mark.parametrize("code", ["", "05047", "0504711", "05o471", "050 471", "-50471", "０５０４７１"])
@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_refuses_a_code_that_is_not_six_digits(code):
    with pytest.raises(awsserver.Refused) as caught:
        awsserver.accept_code(code, RFC_KEY, NOW, last_step=0)
    assert (caught.value.code, caught.value.message) == (
        173, ("vmiao-server: a code is the 6 digits the phone's authenticator app shows for vmiao-server; "
             "nothing was done"))
