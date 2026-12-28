"""What is known of each of server-setup's verbs besides its flags: whether it only reads, and what is done with it while the machine's system disk is read-only under a layer in memory (read-only on), where what it changed would be gone at the next start. Each verb stands on one of these lists; a test wants that of a new one. PLAN.md, Settled 347."""
from servertools import serverplace

READS = frozenset({"inspect", "check", "baseline", "hold status", "driver list", "log status", "block status", "block report", "names report", "memlog report", "freeze", "accept",
                   "network status", "stick check", "packages check", "read-only status", "log-folders status", "no-traces status"})
# Refused under the layer. The first ask in the read that they begin with, or need the layer's whole story; for the others the question is asked here, before they are begun.
ASKS_ITSELF = frozenset({"first-boot", "driver install", "update", "log on", "log off", "network off", "network reopen", "no-traces on", "no-traces off", "read-only on", "read-only off"})
REFUSED = 244
ASKED_HERE = {"hold on": 220, "hold off": 220, "network open": 241, "log-folders": REFUSED, "folder-links": REFUSED, "service-account": REFUSED}          # each with its code for a read that failed
IN_MEMORY = "it is kept in /run and ends with the machine's start anyhow"
MAY_GO_ON = {"block on": IN_MEMORY, "block keep": IN_MEMORY, "block off": IN_MEMORY, "names start": IN_MEMORY, "names stop": IN_MEMORY, "memlog start": IN_MEMORY, "memlog stop": IN_MEMORY,
             "stick fill": "it writes the drive that --to names", "packages fetch": "it writes the folder that --out names"}
UNDONE = "what is changed now would be undone at the next start"


def called(args):
    """The verb with its action, as it is typed."""
    return " ".join(filter(None, (args.verb, getattr(args, "action", None))))


def only_reads(args):
    return called(args) in READS or getattr(args, "dry_run", False)


def refused_under_layer(args, place):
    """The exit code where this verb is not to be begun on that machine, said; None where it may be. A servers.SshNotStarted if ssh cannot be started."""
    verb = called(args)
    if verb not in ASKED_HERE:
        return None
    if place.here:
        try:
            layered = serverplace.is_layered()
        except OSError as error:
            return place.fail(f"{verb}: /proc/mounts cannot be read ({error.strerror}): nothing was changed", ASKED_HERE[verb])
    else:
        code, out, err = place.ask(serverplace.LAYER_READ + "\n")
        if code != 0:
            return place.read_failed(verb, code, err, ASKED_HERE[verb], after="; nothing was changed")
        layered = serverplace.says_layered(out)
    return place.fail(f"{verb}: {serverplace.layered(place.name, UNDONE)}", REFUSED) if layered else None
