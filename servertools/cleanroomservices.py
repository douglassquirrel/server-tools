"""Which programs of the machine belong to a service that card started, read from the kernel's own list. card gives a service a group of its own where it can (cardload.py), and a group is what a program cannot lose by being started in the background. But tmux puts each program that it starts into a
group of tmux's making: that one is the service's by its parent, the tmux server, which stays in the service's group."""
import re

from servertools.cardbase import format_name_list
from servertools.cleanroomchecks import at, group_of, parent_of

SERVICE_GROUP = re.compile(r"/card-(?:service|svc)-([^/]+)\.(?:scope|service)(?:/|$)")          # card-service-NAME.scope with SCOPE, card-svc-NAME.service with SANDBOX


def _service_in(group):
    found = SERVICE_GROUP.search(group)
    return found and found[1]


def service_of(number):
    """The service of card's that a program belongs to, by its own group or by that of one of its parents; None if it is none's."""
    seen = set()
    while number > 0 and number not in seen:
        seen.add(number)
        name = _service_in(group_of(at("/proc") / str(number)))
        if name:
            return name
        number = parent_of(at("/proc") / str(number))
    return None


def none_of_cards(holders):
    """Those of these programs (cleanroomchecks.holders) that belong to no service, and are there still: one that has ended since it was found has no group and no parent any more."""
    others = [holder for holder in holders if not _service_in(holder[3]) and not service_of(holder[0])]
    return [holder for holder in others if (at("/proc") / str(holder[0])).exists()]


def with_groups():
    """The services that have a program running in a group of their own."""
    return {_service_in(group_of(folder)) for folder in at("/proc").iterdir() if folder.name.isdigit()} - {None}


def if_a_services(names):
    """The way on where a program refuses the close, and may be one of these services', which run in no groups of their own though card.conf has SCOPE."""
    one = len(names) == 1
    return f"; if it is the card's service{'' if one else 's'} {format_name_list(names)}, which {'runs' if one else 'run'} in no group of {'its' if one else 'their'} own, close with --stop-now, which stops {'it' if one else 'them'}"


def cannot_be_told(names):
    """What follows for others where these services run in no groups of their own, so that the drive is marked before it is known whether it can be closed."""
    one = len(names) == 1
    return (f"programs that look for this closing may end their own work now, even if the drive stays open: what belongs to the card's service{'' if one else 's'} {format_name_list(names)} cannot be told from other programs, "
            f"as {'it runs' if one else 'they run'} in no group of {'its' if one else 'their'} own (card.conf has no SCOPE, or had none when {'it was' if one else 'they were'} loaded)")
