"""What server-setup accept makes of the facts it read on a machine, beside the values expected of it: one check a line. PLAN.md,
"server-setup accept"."""
from servertools import (
    serverclock,
    serverexposure,
    serverkernellog,
    serverlook,
    serversecureboot,
    serverunwhole,
)
from servertools.serverreport import Check


def judge(facts, expected):
    """What server-setup accept makes of the facts it read on a machine, beside the values expected of it: one check a line."""
    checks = _box_checks(facts, expected)
    checks += _card_checks(facts, expected)
    checks += _memory_checks(facts, expected)
    checks += _disk_checks(facts, expected)
    checks += _rest_checks(facts, expected)
    if "exposure" in facts:
        checks += serverexposure.exposure_checks(facts["exposure"])
    if "clock" in facts:
        checks += serverclock.clock_checks(facts["clock"])
    if "look" in facts:
        checks += serverlook.look_checks(facts["look"])
    if "restart" in facts:
        checks += serverunwhole.restart_checks(facts["restart"])
    if "secure_boot" in facts:
        checks += serversecureboot.secure_boot_checks(facts["secure_boot"], expected.get("secure_boot"))
    return checks


def _check(looked, wanted, expected, found, well):
    """One check: to note when nothing was wanted (None) or the machine did not say (well is None), else ok or not ok."""
    if wanted is None:
        return Check(looked, "", found, "to note")
    return Check(looked, expected, found, "to note" if well is None else "ok" if well else "not ok")


def _box_checks(facts, expected):
    cpu_exp = expected.get("processor")
    cores = facts.get("cores", 0)
    threads = facts.get("threads", 0)
    cpu_found = f"{facts['cpu']}, {cores} cores, {threads} threads"
    c1 = _check("the processor", cpu_exp, str(cpu_exp), cpu_found, cpu_exp in facts["cpu"] if cpu_exp else None)

    rel_exp = expected.get("release")
    rel_found = facts["release"]
    c2 = _check("the release", rel_exp, str(rel_exp), rel_found, rel_exp in rel_found if rel_exp else None)

    kernel_found = facts["kernel"]
    c3 = _check("the kernel", None, "", kernel_found, None)
    return [c1, c2, c3]


def _card_checks(facts, expected):
    card_exp = expected.get("card")
    cards = facts.get("card", [])

    if not cards:
        pci_lines = facts.get("pci", [])
        exp_str = f"one {card_exp}" if card_exp is not None else ""
        if pci_lines:
            found = ("no driver answers yet, so only seen on the bus: " + "; ".join(pci_lines) +
                     "; run this again once the driver is installed")
            verdict = "to note"
        else:
            found = "none seen"
            verdict = "not ok" if card_exp is not None else "to note"
        return [Check("the card", exp_str, found, verdict)]

    checks = []
    if len(cards) == 1:
        name = cards[0]["name"]
        exp_str = f"one {card_exp}" if card_exp is not None else ""
        well = (card_exp in name) if card_exp is not None else None
        checks.append(_check("the card", card_exp, exp_str, name, well))
    else:
        names = "; ".join([c["name"] for c in cards])
        found = f"{len(cards)} cards: {names}"
        exp_str = f"one {card_exp}" if card_exp is not None else ""
        verdict = "not ok" if card_exp is not None else "to note"
        checks.append(Check("the card", exp_str, found, verdict))

    first_card = cards[0]
    checks.extend(_first_card_checks(first_card, facts, expected))
    return checks


def _first_card_checks(card, facts, expected):
    mem_exp = expected.get("card_memory")
    mem_val = card.get("memory")
    gib = mem_val / 1024.0 if mem_val is not None else None
    found_mem = f"{round(gib, 1):.1f} GiB" if gib is not None else "not said"
    exp_mem = f"at least {mem_exp} GiB" if mem_exp is not None else ""
    well_mem = (gib >= mem_exp) if (mem_exp is not None and gib is not None) else None
    c_mem = _check("the card's memory", mem_exp, exp_mem, found_mem, well_mem)

    pow_exp = expected.get("card_power")
    pow_val = card.get("power")
    found_pow = f"{int(pow_val)} W" if pow_val is not None else "not said"
    exp_pow = f"{pow_exp} W" if pow_exp is not None else ""
    well_pow = (int(pow_val) == pow_exp) if (pow_exp is not None and pow_val is not None) else None
    c_pow = _check("the card's power limit", pow_exp, exp_pow, found_pow, well_pow)

    drv_exp = expected.get("driver")
    drv_val = card.get("driver")
    found_drv = drv_val if drv_val is not None else "not said"
    exp_drv = str(drv_exp) if drv_exp is not None else ""
    well_drv = (drv_val == drv_exp or (drv_val and drv_val.startswith(drv_exp + "."))) if (drv_exp is not None and drv_val is not None) else None
    c_drv = _check("the card's driver", drv_exp, exp_drv, found_drv, well_drv)

    c_cuda = _cuda_check(facts, expected)

    ecc_val = card.get("ecc", "")
    found_ecc = ecc_val if ecc_val else "not said"
    c_ecc = _check("the card's error correction", None, "", found_ecc, None)

    return [c_mem, c_pow, c_drv, c_cuda, c_ecc]


def _cuda_check(facts, expected):
    cuda_exp = expected.get("cuda")
    cuda_val = facts.get("cuda", "")
    found_cuda = cuda_val if cuda_val else "not said"
    exp_cuda = f"at least {cuda_exp[0]}.{cuda_exp[1]}" if cuda_exp is not None else ""
    well_cuda = None
    if cuda_exp is not None and cuda_val:
        parts = cuda_val.split(".")
        try:
            cur = (int(parts[0]), int(parts[1]))
            well_cuda = cur >= cuda_exp
        except (ValueError, IndexError):
            well_cuda = False
    elif cuda_exp is not None and not cuda_val:
        well_cuda = None
    return _check("the driver's CUDA", cuda_exp, exp_cuda, found_cuda, well_cuda)


def _memory_checks(facts, expected):
    mem_exp = expected.get("memory")
    mem_kb = facts.get("memory")
    gib = mem_kb / (1024 * 1024) if mem_kb is not None else None
    found_mem = f"{gib:.1f} GiB" if gib is not None else "not said"
    exp_mem = f"at least {mem_exp} GiB" if mem_exp is not None else ""
    well_mem = (gib is not None and gib >= mem_exp) if mem_exp is not None else None
    c_mem = _check("the memory", mem_exp, exp_mem, found_mem, well_mem)

    c_mods = _modules_check(facts, expected)
    c_ecc = _error_correction_check(facts)

    return [c_mem, c_mods, c_ecc]


def _modules_check(facts, expected):
    mods_exp = expected.get("modules")
    modules = facts.get("modules", [])
    groups = {}
    order = []
    for m in modules:
        key = (m["size"], m["type"], m["detail"], m["speed"], m["configured"])
        if key not in groups:
            groups[key] = 0
            order.append(key)
        groups[key] += 1

    parts = []
    for k in order:
        n = groups[k]
        size, typ, detail, speed, conf = k
        parts.append(f"{n} of {size}, {typ}, {detail}, {speed}, running at {conf}")

    found_mods = "; ".join(parts) if parts else "not said"
    exp_mods = f"{mods_exp[0]} of {mods_exp[1]} GB" if mods_exp is not None else ""
    well_mods = None
    if mods_exp is not None and parts:
        exp_n, exp_size = mods_exp
        well_mods = (len(order) == 1 and order[0][0] == f"{exp_size} GB" and groups[order[0]] == exp_n)

    return _check("the memory modules", mods_exp, exp_mods, found_mods, well_mods)


def _error_correction_check(facts):
    ecc_val = facts.get("ecc", "")
    edac = facts.get("edac", 0)
    ecc_str = ecc_val if ecc_val else "not said"
    if edac == 0:
        edac_str = "; no memory controller reports errors to the kernel"
    elif edac == 1:
        edac_str = "; 1 memory controller reports errors to the kernel"
    else:
        edac_str = f"; {edac} memory controllers report errors to the kernel"

    found_ecc = ecc_str + edac_str
    return _check("the memory's error correction", None, "", found_ecc, None)


def _disk_checks(facts, expected):
    disks_exp = expected.get("disks", [])
    disks = facts.get("disks", [])

    expected_checks, taken = _expected_disks(disks, disks_exp)
    checks = list(expected_checks)

    for d in disks:
        if d["name"] not in taken:
            found = _disk_text(d)
            checks.append(Check("another disk", "", found, "to note"))

    hours_max = expected.get("disk_hours")
    for d in disks:
        checks.append(_health_check(d, hours_max))

    return checks


def _expected_disks(disks, wanted):
    taken = set()
    checks = []
    for size_tb, model_sub in wanted:
        label = f"a disk of {size_tb:g} TB"
        found_disk = "none seen"
        verdict = "not ok"

        for d in disks:
            if d["name"] in taken:
                continue
            d_size = d.get("size")
            if d_size is None:
                continue
            d_size_tb = d_size / (10**12)
            if abs(d_size_tb - size_tb) <= size_tb / 10 and model_sub in d["model"]:
                taken.add(d["name"])
                found_disk = _disk_text(d)
                verdict = "ok"
                break

        checks.append(Check(label, model_sub, found_disk, verdict))
    return checks, taken


def _disk_text(disk):
    d_size = disk.get("size")
    if d_size is None:
        size_str = "size not said"
    else:
        size_str = f"{d_size / (10**12):.1f} TB"
    return f"{disk['name']}, {size_str}, {disk['model']}"


def _health_check(disk, hours_max):
    name = disk["name"]
    smart = disk.get("smart")
    label = f"the health of {name}"

    exp_parts = ["passed", "no media errors"]
    if hours_max is not None:
        exp_parts.append(f"at most {hours_max} hours on")
    exp_health = ", ".join(exp_parts)

    if smart is None:
        found = "not looked at: smartctl is not here, or cannot read this disk"
        return Check(label, exp_health, found, "to note")

    passed = smart.get("passed")
    hours = smart.get("hours")
    media_err = smart.get("media_errors")

    parts = []
    if passed is None:
        parts.append("its verdict not said")
        verdict_base = "to note"
    elif passed:
        parts.append("passed")
        verdict_base = "ok"
    else:
        parts.append("FAILED")
        verdict_base = "not ok"

    if media_err is None:
        parts.append("media errors not said")
    else:
        parts.append(f"{media_err} media errors")
        if media_err > 0:
            verdict_base = "not ok"

    if hours is None:
        parts.append("hours not said")
    else:
        parts.append(f"{hours} hours on")
        if hours_max is not None and hours > hours_max:
            verdict_base = "not ok"

    found_health = ", ".join(parts)
    return Check(label, exp_health, found_health, verdict_base)


def _rest_checks(facts, expected):
    errors = facts.get("errors", [])
    if errors is None:
        checks = [Check("hardware errors in the kernel's log", "none", f"not known: {serverkernellog.NOT_READ}", "not ok")]
    elif not errors:
        found_err = "none"
        checks = [Check("hardware errors in the kernel's log", "none", found_err, "ok")]
    else:
        joined = "; ".join(errors)
        found_err = f"{len(errors)}: {joined}"
        checks = [Check("hardware errors in the kernel's log", "none", found_err, "not ok")]

    links = facts.get("links", [])
    link_parts = []
    for name, state, addrs in links:
        if name == "lo":
            continue
        addr_str = " ".join(addrs)
        link_parts.append(f"{name} {state.lower()} {addr_str}".strip())

    found_links = "; ".join(link_parts) if link_parts else "none seen"
    checks.append(Check("the network links", "", found_links, "to note"))

    radios = facts.get("radios", [])
    radio_parts = []
    for r in radios:
        status = "blocked" if (r.get("soft") or r.get("hard")) else "on"
        radio_parts.append(f"{r['name']} ({r['type']}) {status}")

    found_radios = "; ".join(radio_parts) if radio_parts else "none seen"
    checks.append(Check("the radios", "", found_radios, "to note"))

    return checks
