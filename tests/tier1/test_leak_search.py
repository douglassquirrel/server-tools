"""Tier 1: what leak-check finds in one file (PLAN.md, Settled 180): a word as it is, as UTF-16, as hex (as the command log writes some arguments) and in packed files."""
import bz2
import gzip
import io
import lzma
import zipfile

import pytest

from servertools import leaksearch

pytestmark = pytest.mark.xfail(strict=True, reason="waiting for the code")

WORD, OTHER = "leakmark-7Q2x", "othermark-99"


def zipped(name, data):
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, data)
    return held.getvalue()


def look(tmp_path, data):
    path = tmp_path / "file"
    path.write_bytes(data)
    found = leaksearch.look(str(path), [WORD, OTHER])
    return sorted(found.hits), found.unpacked


TEXT = f"a note of {WORD} and more, again and again".encode()


@pytest.mark.parametrize("data, how", [
    (TEXT, ""), (WORD.encode(), ""), (TEXT.decode().encode("utf-16-le"), "as UTF-16"), (TEXT.decode().encode("utf-16-be"), "as UTF-16"), (TEXT.decode().encode("utf-16"), "as UTF-16"),
    (b"a0=6C73 a1=" + WORD.encode().hex().upper().encode(), "as hex"), (WORD.encode().hex().encode(), "as hex"),
    (gzip.compress(TEXT), "unpacked"), (bz2.compress(TEXT), "unpacked"), (lzma.compress(TEXT), "unpacked"), (zipped("a.txt", TEXT), "unpacked"),
    (zipped(f"{WORD}.txt", b"x"), ""), (gzip.compress(TEXT.decode().encode("utf-16")), "unpacked, as UTF-16"),
])
def test_each_form_is_found(tmp_path, data, how):
    assert look(tmp_path, data) == ([(0, how)], True)


@pytest.mark.parametrize("data", [b"", b"nothing here", WORD.lower().encode(), WORD[:-1].encode(), gzip.compress(b"nothing"), zipped("a", b"nothing")])
def test_where_it_is_not_nothing_is_found(tmp_path, data):
    assert look(tmp_path, data) == ([], True)


def test_two_words_and_two_forms(tmp_path):
    assert look(tmp_path, f"{OTHER} {WORD}".encode() + WORD.encode("utf-16-le")) == ([(0, ""), (0, "as UTF-16"), (1, "")], True)


@pytest.mark.parametrize("before", range(1, 16))
def test_a_word_over_the_edge_of_two_blocks_is_found(tmp_path, monkeypatch, before):
    monkeypatch.setattr(leaksearch, "BLOCK", 64)
    assert look(tmp_path, b"." * (64 - before) + WORD.encode() + b"." * 100) == ([(0, "")], True)


def test_the_place_of_the_first_hit_and_the_bytes_read_are_known(monkeypatch):
    monkeypatch.setattr(leaksearch, "BLOCK", 64)
    hits, size = leaksearch.search(io.BytesIO(b"." * 200 + TEXT), leaksearch.forms([WORD]))
    assert (hits, size) == ({(0, ""): 210}, 200 + len(TEXT))


@pytest.mark.parametrize("data", [gzip.compress(TEXT * 99)[:60], b"BZh9 not packed at all", zipped("a", TEXT)[:40], b"\x04\x22\x4d\x18lz4"])
def test_a_file_that_cannot_be_unpacked_is_said(tmp_path, data):
    assert look(tmp_path, data) == ([], False)


def test_what_a_broken_packed_file_gave_before_its_end_counts(tmp_path):
    packed = gzip.compress(TEXT + bytes(range(256)) * 4000)
    assert look(tmp_path, packed[:-100]) == ([(0, "unpacked")], False)
