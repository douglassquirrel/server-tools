"""Tier 1: cardroom, the sum of the NEEDS of the services loaded on the card against its whole memory (Miao task 78a;
Request 04 from model-manager-tools, Settled 116; PLAN.md "card: the NEEDS of the loaded services"). Pure functions:
cardload calls over_card before a START (task 78b), cardservices the line and the JSON (task 78c)."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import cardroom

CARD = 97887   # MiB: 95.6G, aws's card


@pytest.mark.parametrize("text, mib", [("86G", 86 * 1024), ("512M", 512), ("0G", 0), ("38G", 38912)])
def test_needs_mib_reads_a_size_in_g_or_m(text, mib):
    assert cardroom.needs_mib(text) == mib


@pytest.mark.parametrize("text", [None, "", "a lot", "86", "86 GB", "-5G", "86g", "８６G", "1.5G"])
def test_needs_mib_of_anything_else_is_none(text):
    assert cardroom.needs_mib(text) is None


def test_a_service_alone_that_fits_is_not_over():
    assert cardroom.over_card(5, "alpha", "86G", [], CARD) is None


def test_two_that_fit_together_are_not_over():
    assert cardroom.over_card(5, "beta", "57G", [("alpha", "38G")], CARD) is None   # 95G = 97280 MiB


def test_two_whose_needs_together_pass_the_card_are_over_naming_each():
    assert cardroom.over_card(5, "comfyui-shared", "58G", [("q27-fp8-shared", "38G")], CARD) == (
        "card: job 5: comfyui-shared needs 58G, and the services loaded need q27-fp8-shared (38G): together 96.0G, more "
        "than the card's whole 95.6G: the job is not run.")


def test_three_are_named_in_the_order_given():
    assert cardroom.over_card(7, "gamma", "4G", [("alpha", "38G"), ("beta", "56G")], CARD) == (
        "card: job 7: gamma needs 4G, and the services loaded need alpha (38G), beta (56G): together 98.0G, more than "
        "the card's whole 95.6G: the job is not run.")


def test_a_loaded_service_with_no_needs_or_no_size_counts_as_nothing():
    loaded = [("alpha", None), ("beta", "a lot"), ("gamma", "")]
    assert cardroom.over_card(5, "delta", "95G", loaded, CARD) is None


def test_a_new_service_with_no_needs_is_never_over():
    assert cardroom.over_card(5, "delta", None, [("alpha", "95G")], CARD) is None
    assert cardroom.over_card(5, "delta", "a lot", [("alpha", "95G")], CARD) is None


def test_exactly_the_card_is_not_over():
    assert cardroom.over_card(5, "beta", "1024M", [("alpha", "1024M")], 2048) is None
    assert cardroom.over_card(5, "beta", "1025M", [("alpha", "1024M")], 2048) is not None


def test_the_loaded_line_names_each_and_the_sum_beside_the_card():
    assert cardroom.loaded_line([("q27-fp8-shared", "38G"), ("comfyui-shared", "58G")], CARD) == (
        "loaded: q27-fp8-shared (38G), comfyui-shared (58G): 96.0G of the card's 95.6G")


def test_the_loaded_line_with_a_service_of_no_needs_and_with_none():
    assert cardroom.loaded_line([("alpha", None)], CARD) == "loaded: alpha (no NEEDS): 0.0G of the card's 95.6G"
    assert cardroom.loaded_line([], CARD) == "loaded: none: 0.0G of the card's 95.6G"


def test_the_loaded_json_gives_each_and_the_sums_in_mib():
    assert cardroom.loaded_json([("q27-fp8-shared", "38G"), ("alpha", None)], CARD) == {
        "services": [{"name": "q27-fp8-shared", "needs": "38G"}, {"name": "alpha", "needs": None}],
        "needs_mib": 38912, "total_mib": CARD}
