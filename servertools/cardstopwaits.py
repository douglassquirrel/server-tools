"""What a planned server stop waits for besides the jobs, in words: the holds that stand, the reservations, and the closing of a private drive. One that ends after the plan's own time is named as such: the stop will not come, and the rented server would run on."""
import time

from servertools import typed
from servertools.cardbase import clock_time, day_time, format_name_list


def _closing(cut_off):
    end_it = typed.line("cleanroom", "close")
    return f"cleanroom's closing of a private drive, which was cut off ({end_it})," if cut_off else f"cleanroom's closing of a private drive (if none is at work: {end_it})"


def waits_for(until, holds, reservation=None, queue=(), closing=False, cut_off=False, runs=()):
    """The words, with a space before them, about these holds, the reservation in force, those that wait to reserve, a private drive that is being closed (closing), or whose closing is known to be at work no more (cut_off), and the runs of server-job (None: not known),
    for a plan whose time is over at `until`; "" if there is none."""
    stands = [(f"hold {hold['id']}", f"{hold['who']}, until ", hold["who"], hold["until"]) for hold in holds]
    stands += [(f"{one['who']}'s reservation", "until ", one["who"], one.get("until")) for one in ([reservation] if reservation else [])]
    stands += [(f"{one['who']}'s reservation", "", one["who"], None) for one in queue]          # its time has not begun
    stands += [(_closing(cut_off), "", None, None)] if closing else []
    stands += [(name, "", None, None) for name in (["server-job's runs, if any goes (that cannot be told here),"] if runs is None else [f"server-job's run {run}" for run in runs])]
    if not stands:
        return ""
    named = [name if end is None else f"{name} ({before}{_moment(end, until)})" for name, before, _who, end in stands]
    return f" It waits for the end of {format_name_list(named)} too.{_that_outlast([one for one in stands if one[3] is not None and one[3] > until])}"


def _that_outlast(late):
    if not late:
        return ""
    names = format_name_list([name for name, *_rest in late])
    whos = format_name_list(list(dict.fromkeys(who for _name, _before, who, _end in late)))
    one, one_who = len(late) == 1, " and " not in whos
    return (f" {names.replace('hold', 'Hold', 1) if names.startswith('hold') else names} {'ends' if one else 'end'} after this plan's time: the server will not stop unless {whos} "
            f"{'ends' if one_who else 'end'} {'it' if one else 'them'} sooner.")


def _moment(moment, beside):
    """A moment, with its day where that is not the day of `beside`."""
    same = time.gmtime(moment)[:3] == time.gmtime(beside)[:3]
    return clock_time(moment) if same else day_time(moment)
