"""Tier 2: server-setup freeze against an invented server (Miao task 74d; Settled 112; PLAN.md "server-setup: the offline
kit"): a record, read only, of the system, the card and driver, every Debian package, every Python environment under the
server's projects folder and the model files under each --models path, written on the Mac. The stand-in ssh answers
from a folder (AFTER_TEST_SSH_ANSWERS). FREEZE is the server's side, proved on a test machine and read on a real server
(13 December 2026); the answers below are invented in the shape it gave there."""
import os
import shlex

import pytest
from conftest import PROJECTS
from test_server_log import NOT_ANSWERING, Answers, as_user, said

if os.environ.get("LMT_MIAO_TESTS") != "1":
    pytest.skip("waiting for Miao", allow_module_level=True)

from servertools import serverfreeze, servers


@pytest.fixture
def answers(site, tmp_path, monkeypatch):
    folder = tmp_path / "answers"
    folder.mkdir()
    monkeypatch.setenv("AFTER_TEST_SSH_ANSWERS", str(folder))
    return Answers(folder)


FREEZE = r"""projects=$1
sums=$2
shift 2
echo "@@system@@"
grep '^PRETTY_NAME=' /etc/os-release | cut -d= -f2- | tr -d '"'
uname -r
echo "@@card@@"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>/dev/null || true
echo "@@debian@@"
dpkg-query -W -f '${Package}\t${Version}\n'
find "$projects" -maxdepth 6 -name pyvenv.cfg 2>/dev/null | sort | while read -r cfg; do
  env=$(dirname "$cfg")
  echo "@@env@@ $env"
  "$env/bin/python" -I - <<'PY' 2>/dev/null || echo "@@unreadable@@"
import importlib.metadata as metadata
names = sorted((d.metadata.get("Name") or "?", d.version) for d in metadata.distributions())
for name, version in names:
    print(f"{name}=={version}")
PY
done
echo "@@models@@"
for top in "$@"; do
  if [ ! -e "$top" ]; then echo "@@missing@@ $top"; continue; fi
  find -L "$top" -type f 2>/dev/null | sort | while read -r file; do
    if [ "$sums" = yes ]; then
      printf '%s\t%s\t%s\t%s\n' "$(stat -L -c %s "$file")" "$(stat -L -c %Y "$file")" "$(sha256sum "$file" | cut -d' ' -f1)" "$file"
    else
      printf '%s\t%s\t-\t%s\n' "$(stat -L -c %s "$file")" "$(stat -L -c %Y "$file")" "$file"
    fi
  done
done
echo "@@end@@"
"""

NOW = 1_797_165_000.0   # 2026-12-13T12:30:00Z
ANSWER = ("@@system@@\nUbuntu 26.04.1 LTS\n7.0.0-1021-aws\n@@card@@\nNVIDIA Example Card, 595.112.07, 97887 MiB\n"
          "@@debian@@\nadduser\t3.137\nzlib1g:amd64\t1:1.3.dfsg-3\n"
          "@@env@@ /data/work/film/.venv\nnumpy==2.3.1\ntorch==2.9.0\n"
          "@@env@@ /data/work/tools/envs/web ui/.venv\nnaïve-pkg==0.1\n"
          "@@env@@ /data/work/broken/.venv\n@@unreadable@@\n"
          "@@models@@\n3000000000\t1797100000\t-\t/data/hf/model one/w.safetensors\n"
          "1500000000\t1797000000\t-\t/data/hf/model one/config.json\n@@missing@@ /data/nowhere\n@@end@@\n")
FREEZE_TEXT = """\
== recorded 2026-12-13T12:30Z from gex
== system
Ubuntu 26.04.1 LTS
7.0.0-1021-aws
== card and driver
NVIDIA Example Card, 595.112.07, 97887 MiB
== Debian packages (name, version): 2
adduser\t3.137
zlib1g:amd64\t1:1.3.dfsg-3
== Python environment /data/work/film/.venv: 2 packages
numpy==2.3.1
torch==2.9.0
== Python environment /data/work/tools/envs/web ui/.venv: 1 package
naïve-pkg==0.1
== Python environment /data/work/broken/.venv: its packages could not be read
"""
MODELS_TEXT = ("size_bytes\tmodified_utc\tsha256\tpath\n"
               "3000000000\t2026-12-12T18:26:40Z\t-\t/data/hf/model one/w.safetensors\n"
               "1500000000\t2026-12-11T14:40:00Z\t-\t/data/hf/model one/config.json\n")


def run(site, out, **flags):
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    return serverfreeze.freeze(settings, server, "gex", str(out), now=lambda: NOW, **flags)


def command(site):
    [call] = site.ssh_calls()
    return call[-1]


def test_the_read_is_the_one_proved_on_the_test_machine():
    assert serverfreeze.FREEZE == FREEZE
    assert (serverfreeze.TIME_LIMIT, serverfreeze.SUMS_TIME_LIMIT) == (600, 6 * 3600)


def test_read_freeze_reads_each_part():
    facts = serverfreeze.read_freeze(ANSWER)
    assert facts["system"] == ["Ubuntu 26.04.1 LTS", "7.0.0-1021-aws"]
    assert facts["card"] == ["NVIDIA Example Card, 595.112.07, 97887 MiB"]
    assert facts["debian"] == ["adduser\t3.137", "zlib1g:amd64\t1:1.3.dfsg-3"]
    assert facts["envs"] == [("/data/work/film/.venv", ["numpy==2.3.1", "torch==2.9.0"], True),
                             ("/data/work/tools/envs/web ui/.venv", ["naïve-pkg==0.1"], True),
                             ("/data/work/broken/.venv", [], False)]
    assert facts["models"] == [("3000000000", "1797100000", "-", "/data/hf/model one/w.safetensors"),
                               ("1500000000", "1797000000", "-", "/data/hf/model one/config.json")]
    assert facts["missing"] == ["/data/nowhere"]


def test_read_freeze_of_nothing_and_of_a_bad_model_line():
    empty = {"system": [], "card": [], "debian": [], "envs": [], "models": [], "missing": []}
    assert serverfreeze.read_freeze("") == empty
    assert serverfreeze.read_freeze("@@models@@\nnot four fields\n@@end@@\n") == empty


def test_freeze_reads_once_and_writes_both_records_and_says_what(site, answers, tmp_path, capfd):
    answers.call(1, ANSWER)
    out = tmp_path / "freeze here"
    assert run(site, out, models=["/data/hf", "/data/nowhere"]) == 230
    record, models = out / "freeze-2026-12-13T1230Z.txt", out / "models-2026-12-13T1230Z.tsv"
    assert record.read_text(encoding="utf-8") == FREEZE_TEXT
    assert models.read_text(encoding="utf-8") == MODELS_TEXT
    out_text, err = capfd.readouterr()
    assert out_text == said(
        f"freeze: written {record}: Ubuntu 26.04.1 LTS, kernel 7.0.0-1021-aws, NVIDIA Example Card, 595.112.07, 97887 "
        "MiB; 2 Debian packages; 3 Python environments (3 packages; 1 could not be read)",
        f"freeze: written {models}: 2 model files, 4.5 GB, without checksums")
    assert err == said("freeze: /data/nowhere is not on gex: nothing was recorded for it")
    assert answers.sent(1) == FREEZE
    assert command(site) == "sh -s " + shlex.join([str(site.server / PROJECTS), "no", "/data/hf", "/data/nowhere"])


def test_freeze_with_checksums_says_so_and_has_the_longer_limit(site, answers, tmp_path, capfd, monkeypatch):
    answers.call(1, ANSWER.replace("\t-\t", "\tab12\t").replace("@@missing@@ /data/nowhere\n", ""))
    assert run(site, tmp_path / "out", models=["/data/hf"], checksums=True) == 0
    assert shlex.split(command(site))[3] == "yes"
    assert capfd.readouterr().out.splitlines()[-1].endswith("2 model files, 4.5 GB, with checksums")
    assert "\tab12\t" in (tmp_path / "out" / "models-2026-12-13T1230Z.tsv").read_text(encoding="utf-8")


def test_freeze_without_models_says_none_were_asked_for(site, answers, tmp_path, capfd):
    answers.call(1, "@@system@@\nUbuntu 26.04.1 LTS\n7.0.0-48-generic\n@@card@@\n@@debian@@\nadduser\t3.137\n"
                    "@@models@@\n@@end@@\n")
    assert run(site, tmp_path / "out") == 0
    lines = capfd.readouterr().out.splitlines()
    assert lines[0].endswith(": Ubuntu 26.04.1 LTS, kernel 7.0.0-48-generic, no NVIDIA card; 1 Debian package; no "
                             "Python environment")
    assert lines[1].endswith(": 0 model files (no --models given)")
    assert "== card and driver\nnone\n" in (tmp_path / "out" / "freeze-2026-12-13T1230Z.txt").read_text(encoding="utf-8")


def test_freeze_never_writes_over_a_record_already_there(site, answers, tmp_path):
    answers.call(1, ANSWER)
    out = tmp_path / "out"
    out.mkdir()
    (out / "freeze-2026-12-13T1230Z.txt").write_text("kept\n", encoding="utf-8")
    run(site, out, models=["/data/hf"])
    assert (out / "freeze-2026-12-13T1230Z.txt").read_text(encoding="utf-8") == "kept\n"
    assert (out / "freeze-2026-12-13T1230Z-2.txt").read_text(encoding="utf-8") == FREEZE_TEXT
    assert (out / "models-2026-12-13T1230Z-2.tsv").read_text(encoding="utf-8") == MODELS_TEXT


def test_freeze_as_another_user_goes_through_sudo(site, answers, tmp_path):
    as_user(site, "ubuntu")
    answers.call(1, ANSWER)
    run(site, tmp_path / "out")
    assert command(site).startswith("sudo -n sh -s ")


def test_a_models_path_not_from_the_root_is_refused_before_reading(site, answers, tmp_path, capfd):
    assert run(site, tmp_path / "out", models=["/data/hf", "hf"]) == 2
    assert capfd.readouterr() == ("", said("freeze: --models hf is not an absolute server path: give it from /"))
    assert site.ssh_calls() == []


def test_an_out_that_is_a_file_is_refused_before_reading(site, answers, tmp_path, capfd):
    a_file = tmp_path / "a file"
    a_file.write_text("x", encoding="utf-8")
    assert run(site, a_file) == 2
    assert capfd.readouterr() == ("", said(f"freeze: {a_file} is not a folder"))
    assert site.ssh_calls() == []


def test_not_answering_is_203_and_writes_nothing(site, answers, tmp_path, capfd):
    answers.call(1, code=255)
    assert run(site, tmp_path / "out") == 203
    assert capfd.readouterr() == ("", NOT_ANSWERING)
    assert not (tmp_path / "out").exists()


def test_past_its_time_limit_is_203(site, answers, tmp_path, capfd, monkeypatch):
    monkeypatch.setattr(serverfreeze, "TIME_LIMIT", 0.5)
    answers.call(1, hang=True)
    assert run(site, tmp_path / "out") == 203
    assert capfd.readouterr().err == "server-setup: gex did not answer within 0.5 seconds: nothing was read.\n"


def test_a_read_that_fails_is_229_and_writes_nothing(site, answers, tmp_path, capfd):
    answers.call(1, err="sudo: a password is required\n", code=1)
    assert run(site, tmp_path / "out") == 229
    assert capfd.readouterr().err == said("freeze: the read failed on the server (exit 1): sudo: a password is required")
    assert not (tmp_path / "out").exists()


def test_a_read_cut_short_is_229_and_writes_nothing(site, answers, tmp_path, capfd):
    answers.call(1, ANSWER.replace("@@end@@\n", ""))
    assert run(site, tmp_path / "out") == 229
    assert capfd.readouterr().err == said("freeze: the read on the server ended before its end: nothing was written")
    assert not (tmp_path / "out").exists()


# ---- the server's own name, never the tests' (found in 74a's and 74c's round 1: "gex" written into messages) ----

@pytest.mark.parametrize("answer", [ANSWER, None])
def test_messages_name_the_server_they_are_given(site, answers, tmp_path, capfd, answer):
    if answer is None:
        answers.call(1, code=255)
    else:
        answers.call(1, answer)
    settings = servers.read_settings(site.settings, "server-setup")
    server = servers.check_server(settings, "gex", "server-setup")
    serverfreeze.freeze(settings, server, "lab", str(tmp_path / "out"), models=["/data/hf"], now=lambda: NOW)
    out, err = capfd.readouterr()
    assert "gex" not in out + err
    assert out.startswith("server-setup: lab") if answer else err.startswith("server-setup: lab")
    if answer:
        assert "from lab\n" in (tmp_path / "out" / "freeze-2026-12-13T1230Z.txt").read_text(encoding="utf-8")
