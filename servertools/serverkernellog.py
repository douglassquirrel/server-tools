"""The kernel's log on a server, for the reports that look through it: whether it could be read at all. A search that finds nothing in a log that nobody could read says nothing. PLAN.md, Settled 341."""

# journalctl says nothing and may end with 0 where the log cannot be read or its beginning is gone, and a kernel that runs has always said something since the start. The last line may be of a program that wrote into the log, not of
# "kernel:" itself (systemd does): any line will do.
READABLE = "[ -n \"$(journalctl -k -b -n 1 -q --no-pager -o short 2>/dev/null)\" ]"
MARK = "@@unread@@"          # what a script says in place of what it would have found
NOT_READ = "the kernel's log could not be read"
