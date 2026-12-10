"""Tier 1: the services a job uses and keeps, kept on the job (Miao task 13; PLAN.md, "card services: a job names what
it uses")."""
import ast
from pathlib import Path

from servertools import card

OLDER_LONG = {"build_parser", "command_status", "command_usage", "command_reserve", "run_queued", "parse_conf"}


def job_for(*extra):
    args = card.parse(["--dir", "x", "run", "--who", "film", "--name", "scene", "--limit", "1m", *extra, "--", "true"])
    return card.new_job({"next": 4}, args, 1_800_000_000.0)


def test_a_job_keeps_the_services_it_uses_and_keeps_in_the_order_given():
    job = job_for("--uses", "beta", "--uses", "alpha", "--keeps", "gamma")
    assert (job["uses"], job["keeps"]) == (["beta", "alpha"], ["gamma"])


def test_a_job_naming_neither_has_empty_lists():
    job = job_for()
    assert (job["uses"], job["keeps"]) == ([], [])


def test_job_line_names_what_a_job_uses_and_keeps():
    job = job_for("--uses", "alpha", "--uses", "beta", "--keeps", "gamma")
    assert card.job_line(job) == "limit 1m, cannot be stopped; uses alpha and beta; keeps gamma: true"


def test_job_line_of_a_job_from_before_services_is_as_it_was():
    job = job_for()
    del job["uses"], job["keeps"]
    assert card.job_line(job) == "limit 1m, cannot be stopped: true"


def test_no_function_in_card_is_over_30_lines_but_six_older_ones():
    """The task's rule: every function but the six older ones that were already longer."""
    modules = [path for path in Path(card.__file__).parent.glob("card*.py") if path.name != "cardview.py"]
    tree = ast.Module(body=[node for path in modules for node in ast.parse(path.read_text(encoding="utf-8")).body],
                      type_ignores=[])
    long = [f"{node.name} ({node.end_lineno - node.lineno + 1} lines)" for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name not in OLDER_LONG
            and node.end_lineno - node.lineno >= 30]
    assert long == []
