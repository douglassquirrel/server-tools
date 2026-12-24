"""An invented server's record for server-hours' tests, small enough to add up by hand.

Up: 13 January 2027, 22:00Z to 14 January, 03:00Z (with a restart of 2 minutes at 01:00Z), and 14 January, 04:00Z to now, 15 January, 08:00Z: 33 hours,
one stopped between. Jobs: film's job 1, over midnight, its line from before card kept a job's facts; film's job 2, on alpha, stopped and put back
once; voices' job 3, on alpha and beta; voices' job 5, on no service, running now. film held the card for half an hour."""
import calendar
import json
import time

FOLDER = "/data/card-queue"


START = "5d1c0b52-0000-4000-8000-000000000002"         # the id of the server's start that lasts until now, as the kernel gives it
EARLIER = "5d1c0b52-0000-4000-8000-000000000001"


def at(text):
    """The seconds of a time in January 2027, UTC, given as "14 05:10"."""
    return calendar.timegm(time.strptime(f"2027-01-{text}", "%Y-%m-%d %H:%M"))


NOW = at("15 08:00")
BOOTS = [(at("13 22:00"), at("14 01:00")), (at("14 01:02"), at("14 03:00")), (at("14 04:00"), at("15 07:59"))]


def job(number, who, begin, end, **facts):
    return {"kind": "job", "who": who, "id": number, "from": at(begin), "to": at(end), **facts}


USES = [
    job(1, "film", "13 23:30", "14 00:30"),
    job(2, "film", "14 05:10", "14 05:40", name="shot 2", uses=["alpha"], taken=at("14 05:00")),
    job(2, "film", "14 06:05", "14 06:35", name="shot 2", uses=["alpha"], taken=at("14 06:00")),
    job(3, "voices", "14 10:30", "14 12:00", name="read it", uses=["beta", "alpha"], taken=at("14 10:00")),
    {"kind": "reservation", "who": "film", "from": at("15 05:00"), "to": at("15 05:30")},
]
RUNNING = {"id": 5, "who": "voices", "command": ["make", "voices"], "state": "running", "started": at("15 07:00"), "taken": at("15 07:00"),
           "name": "try it", "uses": [], "keeps": [], "boot": START}
RUNNING_USE = job(5, "voices", "15 07:00", "15 08:00", name="try it", uses=[], taken=at("15 07:00"))


def boots_json(boots=None):
    """`journalctl --list-boots -o json`'s answer: its times are in microseconds."""
    boots = BOOTS if boots is None else boots
    return json.dumps([{"index": number - len(boots) + 1, "boot_id": f"{number:032x}", "first_entry": first * 1000000,
                        "last_entry": last * 1000000} for number, (first, last) in enumerate(boots)])


def state_json(*jobs):
    return json.dumps({"next": 9, "jobs": list(jobs), "reservation": None, "ended": []}, indent=1)


def usage_text(*uses):
    return "".join(json.dumps(use) + "\n" for use in uses)


def answer_text(boots=None, state=None, usage=None, folder="open", now=NOW, end="@@end@@\n", start=START):
    """The server's whole answer, in the form `hoursread.question` makes it."""
    state = state_json(RUNNING) if state is None else state
    usage = usage_text(*USES) if usage is None else usage
    return (f"@@now@@\n{now}\n@@start@@\n{start}\n@@boots@@\n{boots_json() if boots is None else boots}\n@@folder@@\n{folder}\n@@state@@\n{state}\n"
            f"@@usage@@\n{usage}{end}")


def example():
    """What `hoursread.read_answer` gives for that answer."""
    return {"now": NOW, "boots": list(BOOTS), "uses": list(USES), "unread": 0, "running": dict(RUNNING_USE), "unended": None}
