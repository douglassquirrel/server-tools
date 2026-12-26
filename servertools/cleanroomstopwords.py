"""What cleanroom close says last of a stop of the machine that was planned in the session (card stop-after). "c07 stays open" is what a person goes by, and with a stop planned it may be untrue within the minute: so where the drive stays open, that is in the same line."""
from servertools import typed

# once the drive is locked: the plan went with it, and `card status` shows the machine's own queue
NOT_KNOWN_CLOSED = "whether a stop of the machine was planned is not known: only one that was asked for already can still come: sudo shutdown -c calls it off"
OPEN_THEN = "with the drive open"
NOT_LOOKED = "Whether a stop of the machine is planned was not looked at"


def stands(planned, folder, full):
    """planned: the number of the job that it comes after, and whose plan it is. full: card's notes cannot be written, so it cannot be called off before there is room."""
    number, who = planned
    return (f"The machine's stop that is planned after job {number} ({who}) STANDS, and may come as soon as card has nothing left to do, within a minute if that is now, {OPEN_THEN}: "
            f"{'make room, then ' if full else ''}{typed.card(folder, 'cancel-stop')} calls it off")


def called_off(number, who, why):
    """why: "" if it was called off, else what kept it from that."""
    if why:
        return f"The machine's stop that was planned after job {number} ({who}) could not be called off, and may come at any moment, {OPEN_THEN}: sudo shutdown -c calls it off"
    return f"The machine's stop that was planned after job {number} ({who}) is called off, though the drive stays open: plan it anew, if it is wanted still"


def not_known(folder):
    """folder: card's; None where the settings that name it cannot be read, so that nobody can be told where to look."""
    way = f"{typed.card(folder, 'status')} says it" if folder else "sudo shutdown -c calls off one that was asked for already"
    return f"Whether a stop of the machine is planned is not known, and it may come at any moment, {OPEN_THEN}: {way}"
