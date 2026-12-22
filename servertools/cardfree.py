"""card free: stop every loaded service so that the card is empty (film-director-tools' Request 29; PLAN.md "card free"). To be written by Miao (task 190)."""
# ruff: noqa: F401  (the imports are for the code Miao writes; the comment goes when it is in)
import argparse

from servertools.cardbase import (
    CardError,
    clock_time,
    format_duration,
    format_name_list,
    run_setting,
)
from servertools.cardload import _read_memory, is_loaded, stop_service
from servertools.cardreserve import command_reserve
from servertools.cardservices import get_services_list
from servertools.cardstate import active_reservation


def command_free(folder, args, clock):
    """card free [--dry-run] [--reserve DURATION] [--who NAME]: refuse while a job runs or waits or the card is reserved; else stop every loaded service and say so."""
    return 0
