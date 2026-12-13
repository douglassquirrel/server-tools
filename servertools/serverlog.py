"""server-setup log: the command log kept on a server itself (tlog for people at a terminal, auditd for every program
started), read and judged. `log status` reads only. PLAN.md, "server-setup log (planned)", "How it is built", 67a,
says what it does; `log on` and `log off` are serverlogchange's.
"""


def status(settings, server, name):
    raise NotImplementedError
