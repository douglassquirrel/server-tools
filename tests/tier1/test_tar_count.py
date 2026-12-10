"""Tier 1: server-copy counts the files and bytes in a tar stream as it passes (PLAN.md, "server-copy, temporary",
progress). The streams are made here by Python's tarfile, in each of its formats.
"""
import io
import tarfile

import pytest

from servertools.copyprogress import TarCount

FORMATS = {"ustar": tarfile.USTAR_FORMAT, "gnu": tarfile.GNU_FORMAT, "pax": tarfile.PAX_FORMAT}


def stream(entries, form=tarfile.USTAR_FORMAT):
    """A whole tar stream of these (name, kind, content) entries; kind is file, dir or symlink."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=form) as tar:
        for name, kind, content in entries:
            info = tarfile.TarInfo(name)
            if kind == "dir":
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            elif kind == "symlink":
                info.type = tarfile.SYMTYPE
                info.linkname = "a.txt"
                tar.addfile(info)
            else:
                info.size = len(content)
                tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def counted(data, chunk_size=None):
    count = TarCount()
    size = chunk_size or len(data)
    for start in range(0, len(data), size):
        count.feed(data[start:start + size])
    return count.files, count.bytes


SOME = [("results", "dir", b""), ("results/a.txt", "file", b"alpha\n"),
        ("results/sub/b.txt", "file", b"beta beta\n"), ("results/empty", "file", b""),
        ("results/link", "symlink", b"")]


@pytest.mark.parametrize("form", FORMATS)
def test_counts_each_regular_file_and_its_bytes_and_not_folders_or_links(form):
    assert counted(stream(SOME, FORMATS[form])) == (3, 16)


@pytest.mark.parametrize("chunk_size", [1, 7, 511, 512, 513, 1024, 5000])
def test_the_count_is_the_same_however_the_stream_is_cut_into_chunks(chunk_size):
    data = stream(SOME + [("results/frame.png", "file", bytes(range(256)) * 9)])
    assert counted(data, chunk_size) == (4, 16 + 2304)


def test_a_file_part_way_through_counts_its_bytes_so_far_but_not_as_a_file():
    data = stream([("a.txt", "file", b"x" * 700), ("clip.mov", "file", b"y" * 2000)])
    header_and_part = 512 + 1024 + 512 + 700   # a.txt's header and data (padded), clip.mov's header, 700 of its bytes
    assert counted(data[:header_and_part]) == (1, 700 + 700)


@pytest.mark.parametrize("form", ["gnu", "pax"])
def test_a_long_or_non_ascii_name_s_extra_block_is_not_counted_as_a_file(form):
    long_name = "beat 03/" + "frame-" * 30 + "Zoë.png"
    assert counted(stream([(long_name, "file", b"z" * 300)], FORMATS[form])) == (1, 300)


@pytest.mark.parametrize("form", ["gnu", "pax"])
def test_a_size_too_big_for_the_plain_field_is_read_as_its_format_writes_it(form):
    info = tarfile.TarInfo("model.safetensors")
    info.size = 9_000_000_000   # over 8 GiB: base-256 in a GNU header, a size= record in a pax one
    header = info.tobuf(FORMATS[form], "utf-8", "surrogateescape")
    assert counted(header + b"w" * 1000) == (0, 1000)


def test_a_pax_size_after_a_non_ascii_name_is_read_by_its_byte_lengths():
    info = tarfile.TarInfo("renders/Zoë's clip, ünïcode.mov")
    info.size = 9_000_000_000   # pax records count bytes: the name's record comes first and is longer in bytes
    header = info.tobuf(tarfile.PAX_FORMAT, "utf-8", "surrogateescape")
    assert counted(header + b"w" * 1000) == (0, 1000)


@pytest.mark.parametrize("chunk_size", [1, 100, 511, 513])
@pytest.mark.parametrize("form", ["gnu", "pax"])
def test_long_names_extra_blocks_cut_across_chunks_are_still_skipped(form, chunk_size):
    long_name = "beat 03/" + "frame-" * 30 + "Zoë.png"
    data = stream([(long_name, "file", b"z" * 300), ("results", "dir", b""), ("b.txt", "file", b"bb")], FORMATS[form])
    assert counted(data, chunk_size) == (2, 302)


def test_a_pax_global_header_is_skipped_and_not_counted():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT, pax_headers={"comment": "x" * 600}) as tar:
        info = tarfile.TarInfo("a.txt")
        info.size = 6
        tar.addfile(info, io.BytesIO(b"alpha\n"))
    assert buffer.getvalue()[156:157] == b"g"
    assert counted(buffer.getvalue(), 100) == (1, 6)


def header_with(name, size_field, kind=b"0"):
    """One header block with this raw size field, as a tar that wrote it oddly might."""
    block = bytearray(512)
    block[0:len(name)] = name
    block[124:136] = size_field
    block[156:157] = kind
    return bytes(block)


def test_a_blank_size_field_is_taken_as_an_empty_file():
    assert counted(header_with(b"empty", b"\0" * 12)) == (1, 0)


def test_a_size_field_that_is_not_a_number_is_taken_as_empty_rather_than_failing_the_copy():
    assert counted(header_with(b"odd", b"zz not octal")) == (1, 0)


def test_pax_records_that_are_not_well_formed_are_left_without_a_size_and_without_looping():
    for records in (b"x size=99\n", b"0 size=99\n", b"999 size=99\n", b"12 size=99"):
        data = records + bytes(-len(records) % 512)
        size_field = b"%011o\0" % len(records)
        stream_ = header_with(b"PaxHeader", size_field, b"x") + data + header_with(b"a.txt", b"%011o\0" % 6) + b"alpha\n"
        assert counted(stream_) == (1, 6), records
