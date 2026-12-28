"""Tier 1: the one list of masks, which server-run's log and card-view's page use."""
import time

import pytest

from servertools.masking import mask


@pytest.mark.parametrize("given, shown", [
    ("vllm serve m --api-key sk-abc123 --port 8000", "vllm serve m --api-key *** --port 8000"),
    ("serve --api_key='two words' next", "serve --api_key=*** next"),
    ("login --passwd   hunter2 --Password=x next", "login --passwd   *** --Password=*** next"),
    ('api --token "two words here" next', "api --token *** next"),
    ("read --password-file=/srv/pw --keyfile=/srv/k stays", "read --password-file=/srv/pw --keyfile=/srv/k stays"),
    ("env HF_TOKEN=a OPENAI_API_KEY=x MY_SECRET=y PATH=/bin go", "env HF_TOKEN=*** OPENAI_API_KEY=*** MY_SECRET=*** PATH=/bin go"),
    ("export AWS_SECRET_ACCESS_KEY='a b' done", "export AWS_SECRET_ACCESS_KEY=*** done"),
    ("api_key=abc db_password=def my_passwd=\"g h\" i", "api_key=*** db_password=*** my_passwd=*** i"),
    ("SECRETS=seen TOKENIZER=seen KEYS=seen", "SECRETS=seen TOKENIZER=seen KEYS=seen"),
    ("clone https://alice:s3cr3t@git.example.test/r.git", "clone https://alice:***@git.example.test/r.git"),
    ("port only https://example.test:8443/a", "port only https://example.test:8443/a"),
    ("download hf_abcdefghij now", "download hf_*** now"),
    ("too short hf_abcdefghi stays", "too short hf_abcdefghi stays"),
    ("curl -H 'Authorization: Bearer sk-abc.def' https://example.test/", "curl -H 'Authorization: Bearer ***' https://example.test/"),
    ("> authorization: bearer abc", "> authorization: bearer ***"),
    ('{"Authorization": "Bearer abc", "n": 1}', '{"Authorization": "Bearer ***", "n": 1}'),
    ("the bearer of news", "the bearer of news"),
    ("plain words, naïve and 'quoted' $HOME", "plain words, naïve and 'quoted' $HOME"),
])
def test_each_secret_is_masked_and_nothing_else(given, shown):
    assert mask(given) == shown
    assert mask(shown) == shown


def test_a_long_line_without_a_space_is_masked_in_a_moment():
    before = time.process_time()
    assert mask("QUJD" * 25_000 + " MY_KEY=x") == "QUJD" * 25_000 + " MY_KEY=***"
    assert time.process_time() - before < 2


def test_server_run_and_card_view_use_this_list_and_have_none_of_their_own():
    from servertools import cardviewpage, masking, serverrun, serverrunlog
    assert cardviewpage.mask is serverrunlog.mask is serverrun.mask is masking.mask
    assert not hasattr(cardviewpage, "MASKS") and not hasattr(serverrunlog, "MASKS")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("given, shown", [
    ("curl -H 'x-api-key: abc-def' https://example.test/", "curl -H 'x-api-key: ***' https://example.test/"),
    ("> X-Api-Key: abc", "> X-Api-Key: ***"),
    ('{"api_key": "a b", "n": 1}', '{"api_key": ***, "n": 1}'),
    ("{'apiKey':'abc'}", "{'apiKey':***}"),
    ("api_key: abc, next", "api_key: ***, next"),
    ("it said sk-ant-api03-AbC_d-9 there", "it said sk-ant-*** there"),
])
def test_an_api_key_after_a_colon_and_anthropics_wherever_it_stands_are_masked(given, shown):
    assert mask(given) == shown
    assert mask(shown) == shown


def test_a_count_of_tokens_is_no_secret():
    assert mask('{"token": 812, "tokens": 40} token: 12') == '{"token": 812, "tokens": 40} token: 12'
