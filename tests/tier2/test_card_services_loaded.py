"""Tier 2: card services says the NEEDS of the services on card's record of those loaded, their sum and the card's whole
memory (Miao task 78c; Request 04 from model-manager-tools, Settled 116; PLAN.md "card: the NEEDS of the loaded
services"). Read only: it asks no service its HEALTH and starts nothing; it runs card.conf's MEMORY, here `cat` of a
file the test writes in nvidia-smi's form."""
import json
import os
import shlex

import pytest
from conftest import card_main


def service(maintainer, needs):
    lines = ["START=sh -c 'echo up'", "STOP=/bin/echo down", "HEALTH=/bin/false", f"MAINTAINER={maintainer}"]
    return "\n".join(lines + ([f"NEEDS={needs}"] if needs else [])) + "\n"


@pytest.fixture
def services(folder):
    """alpha (38G), beta (58G) and gamma (no NEEDS), in a SERVICES folder named in card.conf; none answers its HEALTH."""
    path = folder / "services"
    path.mkdir(mode=0o755)
    os.chmod(path, 0o755)
    for name, needs in (("alpha", "38G"), ("beta", "58G"), ("gamma", None)):
        (path / f"{name}.conf").write_text(service("model-manager-tools", needs), encoding="utf-8")
        os.chmod(path / f"{name}.conf", 0o644)
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write("SERVICES=services\n")
    return path


@pytest.fixture
def memory(tmp_path, folder):
    path = tmp_path / "memory now"
    path.write_text("40000 MiB, 97887 MiB\n", encoding="utf-8")
    with (folder / "card.conf").open("a", encoding="utf-8") as conf:
        conf.write(f"MEMORY=cat {shlex.quote(str(path))}\n")
    return path


def on_record(folder, *names):
    state = {"next": 1, "jobs": [], "reservation": None, "ended": [],
             "loaded": {name: {"since": 1_800_000_000.0, "job": None} for name in names}}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def card(clock, folder, *args):
    return card_main(clock, "--dir", str(folder), *args)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_list_ends_with_the_loaded_services_their_sum_and_the_card(clock, folder, services, memory, capsys):
    on_record(folder, "beta", "alpha")
    assert card(clock, folder, "services") == 0
    out = capsys.readouterr().out
    assert out.endswith("loaded: alpha (38G), beta (58G): 96.0G of the card's 95.6G\n")
    assert out.count("loaded:") == 1


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_loaded_service_with_no_needs_is_named_and_counts_as_nothing(clock, folder, services, memory, capsys):
    on_record(folder, "gamma", "alpha")
    card(clock, folder, "services")
    assert capsys.readouterr().out.endswith("loaded: alpha (38G), gamma (no NEEDS): 38.0G of the card's 95.6G\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_with_none_loaded_it_says_none(clock, folder, services, memory, capsys):
    on_record(folder)
    card(clock, folder, "services")
    assert capsys.readouterr().out.endswith("loaded: none: 0.0G of the card's 95.6G\n")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_name_on_the_record_that_is_no_usable_service_is_passed_over(clock, folder, services, memory, capsys):
    on_record(folder, "alpha", "gone-away")
    card(clock, folder, "services")
    assert capsys.readouterr().out.endswith("loaded: alpha (38G): 38.0G of the card's 95.6G\n")


def test_without_memory_in_card_conf_there_is_no_line(clock, folder, services, capsys):
    on_record(folder, "alpha")
    card(clock, folder, "services")
    assert "loaded:" not in capsys.readouterr().out


def test_with_memory_unreadable_there_is_no_line(clock, folder, services, memory, capsys):
    memory.write_text("no memory here\n", encoding="utf-8")
    on_record(folder, "alpha")
    assert card(clock, folder, "services") == 0
    assert "loaded:" not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_json_has_the_loaded_services_and_the_sums(clock, folder, services, memory, capsys):
    on_record(folder, "beta", "alpha", "gamma")
    assert card(clock, folder, "services", "--json") == 0
    assert json.loads(capsys.readouterr().out)["loaded"] == {
        "services": [{"name": "alpha", "needs": "38G"}, {"name": "beta", "needs": "58G"},
                     {"name": "gamma", "needs": None}],
        "needs_mib": 98304, "total_mib": 97887}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_the_json_loaded_is_null_without_memory(clock, folder, services, capsys):
    on_record(folder, "alpha")
    card(clock, folder, "services", "--json")
    assert json.loads(capsys.readouterr().out)["loaded"] is None
