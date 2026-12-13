"""server-copy home: copy files and folders home from a server with the Mac's own rsync, over the same checked ssh
every tool uses, so that a second copy brings only what changed and a cut file is finished. PLAN.md, "server-copy
home", "How it is built", 72a, says what it does.
"""


def home(settings, server, name, sources, local_folder, excludes=(), check=False, dry_run=False):
    raise NotImplementedError
