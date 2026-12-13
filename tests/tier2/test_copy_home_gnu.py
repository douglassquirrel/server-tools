"""Tier 2: copyhome reads GNU rsync's count of what came as well as openrsync's (Miao task 75; Settled 114). The Mac's
rsync is openrsync (`Total transferred file size: 5 B`); GNU rsync, Ubuntu's and Homebrew's, writes the word `bytes` and
puts commas in its numbers (`Number of files: 32,860 (reg: 25,558, dir: 2,427, link: 4,875)`, `Total transferred file
size: 258,434,913 bytes`), as GNU rsync 3.5.2 gave on a test machine, 13 December 2026. The answers below are invented
in that shape."""
import os

import pytest

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import copyhome

GNU = (">f+++++++++ results/a.txt\n>f+++++++++ results/sub/b.txt\n\n"
       "Number of files: 1,204 (reg: 1,170, dir: 34)\nNumber of created files: 2 (reg: 2)\n"
       "Number of regular files transferred: 2\nTotal file size: 7,340,032 bytes\n"
       "Total transferred file size: 5,000,011 bytes\nLiteral data: 5,000,011 bytes\nMatched data: 0 bytes\n"
       "Total bytes sent: 612\nTotal bytes received: 5,001,130\n\n"
       "sent 612 bytes  received 5,001,130 bytes  1,484.00 bytes/sec\ntotal size is 7,340,032  speedup is 1.47\n")
GNU_AGAIN = ("\nNumber of files: 1,204 (reg: 1,170, dir: 34)\nNumber of created files: 0\n"
             "Number of regular files transferred: 0\nTotal file size: 7,340,032 bytes\n"
             "Total transferred file size: 0 bytes\n")


def test_reads_gnu_rsyncs_counts_with_their_commas_and_the_word_bytes():
    assert copyhome.read_output(GNU) == {"came": ["results/a.txt", "results/sub/b.txt"], "files": 1204,
                                         "bytes": 5000011}


def test_reads_gnu_rsyncs_counts_when_nothing_came():
    assert copyhome.read_output(GNU_AGAIN) == {"came": [], "files": 1204, "bytes": 0}
