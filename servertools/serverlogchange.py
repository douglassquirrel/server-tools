"""server-setup log on and log off: set up the command log kept on a server itself (tlog for people at a terminal,
auditd for every program started), and take it away again, changing our own files and the few system settings PLAN.md
names, and nothing else. PLAN.md, "server-setup log (planned)", "How it is built", 67b, says what it does; the read
and `log status` are serverlog's.
"""


def log_on(settings, server, name, dry_run=False):
    raise NotImplementedError


def log_off(settings, server, name, dry_run=False):
    raise NotImplementedError
