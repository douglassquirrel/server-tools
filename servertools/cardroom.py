"""card's room: the sum of the NEEDS of the services loaded on the card, against its whole memory, so that services
whose shares together pass the card are not started side by side. PLAN.md, "card: the NEEDS of the loaded services".
"""

import re


def needs_mib(text):
    if text is None or not isinstance(text, str):
        return None
    match = re.fullmatch(r"([0-9]+)G", text)
    if match:
        return int(match.group(1)) * 1024
    match = re.fullmatch(r"([0-9]+)M", text)
    if match:
        return int(match.group(1))
    return None


def size_str(mib):
    return f"{mib / 1024:.1f}G"


def over_card(job_id, name, needs, loaded, total_mib):
    new_mib = needs_mib(needs)
    if new_mib is None:
        return None

    loaded_sum = 0
    parts = []
    for n, nd in loaded:
        m = needs_mib(nd)
        if m is not None:
            loaded_sum += m
        parts.append(f"{n} ({nd})")

    total_needed = new_mib + loaded_sum
    if total_needed <= total_mib:
        return None

    loaded_desc = ", ".join(parts)
    msg = (
        f"card: job {job_id}: {name} needs {needs}, and the services loaded need {loaded_desc}: "
        f"together {size_str(total_needed)}, more than the card's whole {size_str(total_mib)}: "
        "the job is not run."
    )
    return msg


def loaded_line(loaded, total_mib):
    if not loaded:
        return f"loaded: none: {size_str(0)} of the card's {size_str(total_mib)}"

    parts = []
    total_sum = 0
    for n, nd in loaded:
        m = needs_mib(nd)
        if m is not None:
            total_sum += m
            parts.append(f"{n} ({nd})")
        else:
            parts.append(f"{n} (no NEEDS)")

    desc = ", ".join(parts)
    return f"loaded: {desc}: {size_str(total_sum)} of the card's {size_str(total_mib)}"


def loaded_json(loaded, total_mib):
    services = [{"name": n, "needs": nd} for n, nd in loaded]
    total_sum = 0
    for _, nd in loaded:
        m = needs_mib(nd)
        if m is not None:
            total_sum += m

    return {
        "services": services,
        "needs_mib": total_sum,
        "total_mib": total_mib
    }
