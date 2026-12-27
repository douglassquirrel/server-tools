"""leak-check's search of one file: for words as they are, as UTF-16, and as hex (as the command log writes an argument with a space in it), in the file and in what is packed in it.
PLAN.md, Settled 180."""
import bz2
import gzip
import lzma
import os
import subprocess
import zipfile
import zlib
from collections import namedtuple

try:
    from compression import zstd  # Python 3.14 and later, as on Ubuntu 26.04
except ImportError:
    zstd = None

from servertools import plainfile
from servertools.serverplace import last_line

BLOCK = 4 * 1024 * 1024
UNPACKED_AT_MOST = 1 << 38          # bytes that are unpacked from one file: more than any log or package holds; a small file can be made that unpacks without end
JOURNAL = b"LPKSHHRH"
JOURNALS = (".journal", ".journal~")          # how journald ends the names of its files: the second is one that was not closed
LOOKS = 5          # of journalctl --verify at a journal, before its word is taken
NOT_KNOWN = "what it holds is not known"
NO_JOURNAL = f"it has a journal's name and does not begin as one: {NOT_KNOWN}"
NOT_ROOTS = f"this journal is not root's, and journalctl is given none that an account may have written: {NOT_KNOWN}"
ZSTD = b"\x28\xb5\x2f\xfd"
NO_READER = (ZSTD, b"\x04\x22\x4d\x18", b"\x02\x21\x4c\x18")     # zstd where Python cannot unpack it, and lz4
BROKEN = (OSError, EOFError, ValueError, RuntimeError, NotImplementedError, zlib.error, lzma.LZMAError, zipfile.BadZipFile, *([zstd.ZstdError] if zstd else []))

# What was found: hits, a set of (number of the word, how it was there); whether all that is packed in it could be unpacked; the bytes read; and why a journal could not be read whole, in words, or None.
Found = namedtuple("Found", "hits unpacked size unread", defaults=(None,))


class Unread(Exception):
    """A file that could not be looked at: why, in words."""


def forms(words):
    """What to look for, for each word: ((its number, how it is there), the bytes)."""
    wanted = []
    for number, word in enumerate(words):
        plain = word.encode("ascii")
        # UTF-16 of either kind has these bytes in it, whichever half comes first.
        wanted += [((number, ""), plain), ((number, "as UTF-16"), b"\0".join(bytes([byte]) for byte in plain)),
                   ((number, "as hex"), plain.hex().encode()), ((number, "as hex"), plain.hex().upper().encode())]
    return wanted


class _WithoutEnd(ValueError):
    """More came out of a packed file than is looked at."""


def search(stream, wanted, hits=None, at_most=None):
    """Look through a stream: where each thing wanted is first, and the bytes read. A dict given for the hits has what was found even if the stream breaks. at_most: a _WithoutEnd once more bytes than that have come."""
    hits = {} if hits is None else hits
    keep = max(len(data) for _, data in wanted) - 1
    size, tail = 0, b""
    while True:
        block = stream.read1(BLOCK)      # what there is, so that a broken packed file gives what it can
        if not block:
            return hits, size
        held = tail + block
        for key, data in wanted:
            if key not in hits:
                at = held.find(data)
                if at >= 0:
                    hits[key] = size - len(tail) + at
        size += len(block)
        if at_most is not None and size > at_most:
            raise _WithoutEnd
        tail = held[-keep:]


def _search_zip(file, wanted, hits):
    """Look through each file in a zip; their names are in it as they are, and found without this."""
    left = UNPACKED_AT_MOST
    with zipfile.ZipFile(file) as archive:
        for member in archive.infolist():
            with archive.open(member) as stream:
                left -= search(stream, wanted, hits, left)[1]


def _why_not_verified(path):
    """Why a journal that was read may not have been read whole, in words, or None: only --verify tells, as reading one passes over what is damaged, says nothing and ends with 0. One that is being written can fail a look.
    Its own last line is given: it fails for want of room in /var/tmp too."""
    for _ in range(LOOKS):
        done = subprocess.run(["journalctl", "--file", path, "--verify"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, check=False)
        if done.returncode == 0:
            return None
    return f"journalctl --verify does not pass it ({last_line(done.stderr.decode('utf-8', 'replace'))}), and journalctl passes over what is damaged without a word: {NOT_KNOWN}"


def _search_journal(path, wanted, hits):
    """Look through a journal as journalctl gives it, since its longer lines are packed inside it; why not all of it could be read, in words, or None. What was found by then is in the hits."""
    try:
        with subprocess.Popen(["journalctl", "--file", path, "--output=export", "--all", "--no-pager"], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as run:
            search(run.stdout, wanted, hits)
            said = run.stderr.read().decode("utf-8", "replace").strip()
        if run.returncode != 0:
            return said.splitlines()[-1] if said else f"journalctl ended with {run.returncode}"
        return _why_not_verified(path)
    except OSError as error:
        return f"journalctl: {error.strerror}"


def _search_packed(file, start, wanted, hits):
    """Look through what is packed in a file, by how it starts; False if it cannot be unpacked."""
    file.seek(0)
    if start.startswith(b"PK\x03\x04"):
        _search_zip(file, wanted, hits)
        return True
    if start.startswith(ZSTD) and zstd:
        opened = zstd.open(file)
    elif start.startswith(NO_READER):
        return False
    else:
        opened = next(module.open(file) for sign, module in ((b"\x1f\x8b", gzip), (b"BZh", bz2), (b"\xfd7zXZ\0", lzma)) if start.startswith(sign))
    with opened as stream:
        search(stream, wanted, hits, UNPACKED_AT_MOST)
    return True


def is_packed(start):
    """Whether a file that starts so is packed."""
    return start.startswith((b"PK\x03\x04", b"\x1f\x8b", b"BZh", b"\xfd7zXZ\0", *NO_READER))


def is_ours(file):
    """Whether an open file is of the account that we run as: root, on a server."""
    return os.fstat(file.fileno()).st_uid == os.getuid()


def _why_no_journal(path, start):
    """Why a file that journalctl is not given cannot be read, in words, if its name is a journal's; else None. Its lines may be packed, and what is seen of it as a plain file is not all."""
    if not str(path).endswith(JOURNALS):
        return None
    return NOT_ROOTS if start == JOURNAL else NO_JOURNAL


def look(path, words):
    """Look through one file, and what is packed in it."""
    wanted, hits, unpacked = forms(words), {}, {}
    try:
        with open(plainfile.open_plain(path), "rb") as file:          # it was a plain file when it was found: whoever may write in its folder could have put a link there since
            start = file.read(8)
            file.seek(0)
            _, size = search(file, wanted, hits)
            journal = start == JOURNAL and is_ours(file)
            unread = _why_no_journal(path, start) if start and not journal else None
            whole = start != JOURNAL or journal or unread is not None          # journalctl is given no file that an account wrote for it
            if is_packed(start):
                try:
                    whole = _search_packed(file, start, wanted, unpacked)
                except BROKEN:
                    whole = False
    except OSError as error:
        raise Unread(error.strerror or str(error)) from error
    if journal:
        unread = _search_journal(path, wanted, unpacked)
    inside = {(number, f"unpacked, {how}" if how else "unpacked") for number, how in unpacked if (number, how) not in hits}
    return Found(set(hits) | inside, whole, size, unread)
