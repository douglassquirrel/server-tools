"""server-hours' question to the server and what its answer says: the machine's starts and ends, from its journal, and card's log of use with the
job running now. Reads only, on the server and here. PLAN.md, "server-hours"."""

import json
import shlex

JOINED = 300    # a gap of up to this many seconds between two starts is a restart, counted as up; a longer one is a stop
JOURNAL_ERROR = "its journal lists no start of the machine: may this user read the journal there?"


SECTION_MARKERS = ("@@now@@", "@@start@@", "@@boots@@", "@@folder@@", "@@state@@", "@@usage@@", "@@end@@")
UNREADABLE, NO_FILE = "@@unreadable@@", "@@no-file@@"          # in the place of a file: this user may not read it; it is no plain file


class Unreadable(Exception):
    """The answer cannot be counted from; the text says why, in plain words."""


def _shown(file):
    """The line of sh that shows a file of card's, if it is there. An account writes them, and the login may be root: so no link is followed, and no pipe waited at."""
    return f"if [ -L {file} ]; then echo {NO_FILE}; elif [ -e {file} ]; then if [ -f {file} ]; then cat {file} 2>/dev/null || echo {UNREADABLE}; else echo {NO_FILE}; fi; fi"


def question(folder):
    """The shell command that asks the server everything at once, card's folder being `folder` there."""
    q = shlex.quote(folder)
    state_q = shlex.quote(folder + "/state.json")
    usage_q = shlex.quote(folder + "/usage.log")
    lines = [
        "echo @@now@@",
        "date -u +%s",
        "echo @@start@@",
        "cat /proc/sys/kernel/random/boot_id 2>/dev/null",
        "echo @@boots@@",
        "journalctl --list-boots --no-pager -o json 2>/dev/null",
        "echo",
        "echo @@folder@@",
        f"if [ -d {q} ]; then if [ -x {q} ]; then echo open; else echo closed; fi; else echo missing; fi",
        "echo @@state@@",
        _shown(state_q),
        "echo",
        "echo @@usage@@",
        _shown(usage_q),
        "echo @@end@@",
    ]
    return "\n".join(lines)


def _split_sections(text):
    """Split text into a dict of section name to list of lines."""
    sections = {}
    current_name = None
    for line in text.splitlines():
        if line in SECTION_MARKERS:
            current_name = line[2:-2]
            sections[current_name] = []
        elif current_name is not None:
            sections[current_name].append(line)
    return sections


def _parse_boots(boots_lines):
    """Parse boots JSON lines into sorted list of (first, last) tuples in seconds."""
    try:
        data = json.loads("\n".join(boots_lines))
    except ValueError:
        raise Unreadable(JOURNAL_ERROR) from None
    if not isinstance(data, list) or len(data) == 0:
        raise Unreadable(JOURNAL_ERROR)
    spans = []
    for item in data:
        if not isinstance(item, dict) or "first_entry" not in item or "last_entry" not in item:
            raise Unreadable(JOURNAL_ERROR)
        first_val = item["first_entry"]
        last_val = item["last_entry"]
        if not _is_number(first_val) or not _is_number(last_val):
            raise Unreadable(JOURNAL_ERROR)
        first = int(first_val / 1000000)
        last = int(last_val / 1000000)
        spans.append((first, last))
    spans.sort()
    return spans




def _is_number(value):
    """Check if value is an int or float but not bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_folder(folder_word, folder):
    """Check folder status word and raise Unreadable if needed."""
    if folder_word == "missing":
        raise Unreadable(f"it has no folder {folder}, where card's record should be")
    if folder_word == "closed":
        raise Unreadable(f"this user may not read card's record in {folder} there")


def _check_section(section_lines, name, folder):
    """Raise Unreadable if the server could not show this file of card's."""
    if NO_FILE in section_lines:
        raise Unreadable(f"there is a link, a pipe or a folder in the place of card's {name} in {folder}: take it away, and card makes its own")
    if UNREADABLE in section_lines:
        raise Unreadable(f"this user may not read card's record in {folder} there")


def _parse_state(state_text, folder):
    """Parse state.json content into jobs list or raise Unreadable."""
    if state_text.strip() == "":
        return []
    try:
        obj = json.loads(state_text)
    except ValueError:
        raise Unreadable(f"card's state in {folder} there cannot be read") from None
    if not isinstance(obj, dict) or "jobs" not in obj or not isinstance(obj["jobs"], list):
        raise Unreadable(f"card's state in {folder} there cannot be read")
    return obj["jobs"]


def _find_running_jobs(jobs, now, start):
    """Find the running jobs (several when they share the card) and an unended earlier job. Returns (running_uses, unended_info)."""
    running = []
    unended = None
    for job in jobs:
        if not isinstance(job, dict) or job.get("state") != "running":
            continue

        boot = job.get("boot")
        if boot and start and boot != start:
            if unended is None:
                unended = {"id": job.get("id"), "who": job.get("who"), "from": job.get("started")}
        else:
            running.append({
                "kind": "job",
                "who": job.get("who"),
                "id": job.get("id"),
                "from": job.get("started"),
                "to": now,
                **{k: v for k, v in job.items() if k in ("name", "uses", "taken")}
            })
    return running, unended


def _is_job_covered(uses, running_use):
    """Check if uses already contains a matching ended job for running_use."""
    for u in uses:
        if u.get("kind") == "job" and u.get("id") == running_use["id"] and u.get("from") == running_use["from"]:
            return True
    return False


def _parse_uses(usage_lines):
    """Parse usage log lines into valid uses and count unread."""
    uses = []
    unread = 0
    for line in usage_lines:
        if not line.strip():
            continue
        use = _parse_use_line(line)
        if use is None:
            unread += 1
        else:
            uses.append(use)
    return uses, unread


def _parse_use_line(line):
    """Return the use dict if the line is a valid use, else None."""
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    if "kind" not in obj or "who" not in obj:
        return None
    if not isinstance(obj.get("kind"), str) or not isinstance(obj.get("who"), str):
        return None
    frm = obj.get("from")
    to = obj.get("to")
    if not _is_number(frm) or not _is_number(to):
        return None
    if obj["kind"] == "job" and "id" not in obj:
        return None
    return obj


def read_answer(text, folder):
    """What the answer says: {"now", "boots", "uses", "unread", "running", "unended"}, and "running_beside", the others, when several run at once; Unreadable when it cannot be counted from."""
    sections = _split_sections(text)
    if "end" not in sections or "now" not in sections:
        raise Unreadable("its answer is cut short")

    now_lines = sections["now"]
    if not now_lines or not now_lines[0].strip().isdigit():
        raise Unreadable("its answer is cut short")
    now = int(now_lines[0])

    start_lines = sections.get("start", [])
    start = start_lines[0].strip() if start_lines else ""

    boots = _parse_boots(sections.get("boots", []))

    folder_word = sections.get("folder", [""])[0] if sections.get("folder") else ""
    _check_folder(folder_word, folder)

    state_lines = sections.get("state", [])
    _check_section(state_lines, "state.json", folder)

    usage_lines = sections.get("usage", [])
    _check_section(usage_lines, "usage.log", folder)

    state_text = "\n".join(state_lines)
    jobs = _parse_state(state_text, folder)

    uses, unread = _parse_uses(usage_lines)

    running, unended = _find_running_jobs(jobs, now, start)

    running = [use for use in running if not _is_job_covered(uses, use)]

    if unended is not None:
        check_use = {"kind": "job", "id": unended["id"], "from": unended["from"]}
        if _is_job_covered(uses, check_use):
            unended = None

    return {"now": now, "boots": boots, "uses": uses, "unread": unread, "running": running[0] if running else None,
            **({"running_beside": running[1:]} if len(running) > 1 else {}), "unended": unended}


def up_spans(boots, now):
    """The spans the machine was up and the gaps it was stopped, two lists of (from, to); the newest start lasts until now."""
    if not boots:
        return [], []
    spans = []
    gaps = []
    cur_start, cur_end = boots[0]
    for i in range(1, len(boots)):
        next_start, next_end = boots[i]
        gap = next_start - cur_end
        if gap <= JOINED:
            cur_end = max(cur_end, next_end)
        else:
            spans.append((cur_start, cur_end))
            gaps.append((cur_end, next_start))
            cur_start, cur_end = next_start, next_end
    spans.append((cur_start, now))
    return spans, gaps
