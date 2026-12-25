"""Tier 1: serverfacts.whole_answer: whether what the server answered for inspect, check or baseline is whole (gardener's Request 14, part B, point 6), and the answer itself, unchanged up to its end mark."""
import pytest

from servertools import serverfacts


def text(verb, *without, more=""):
    """A whole answer: a line under each heading, but for those named."""
    head = "@@{}@@" if verb == "check" else "== {}"
    parts = [head.format(name) + ("\n" if name in without else f"\nsomething of {name}\n") for name in serverfacts.NEEDED[verb]]
    return "".join(parts) + more


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_a_whole_answer_is_given_as_it_came_without_the_mark(verb):
    body = text(verb, more="\na line after a blank one\n\n")
    assert serverfacts.whole_answer(verb, body + "@@end@@\n") == (body, None)
    assert serverfacts.whole_answer(verb, body + "@@end@@\n\n  \n") == (body, None)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_an_answer_without_the_mark_at_its_end_is_cut_short(verb):
    for answer in (text(verb), text(verb) + "@@end@@\nmore\n", "", "\n"):
        assert serverfacts.whole_answer(verb, answer)[1] == "its answer is cut short"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("verb", ["inspect", "check", "baseline"])
def test_a_part_with_nothing_under_it_is_named(verb):
    first = serverfacts.NEEDED[verb][0]
    assert serverfacts.whole_answer(verb, text(verb, first) + "@@end@@\n") == (text(verb, first), f"it says nothing under {first}")
    names = serverfacts.NEEDED[verb]
    said = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
    assert serverfacts.whole_answer(verb, "@@end@@\n") == ("", f"it says nothing under {said}")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_follows_a_checks_heading_on_its_line_is_no_part_of_its_name():
    first = serverfacts.NEEDED["check"][0]
    answer = text("check").replace(f"@@{first}@@", f"@@{first}@@ 0")
    assert serverfacts.whole_answer("check", answer + "@@end@@\n") == (answer, None)
