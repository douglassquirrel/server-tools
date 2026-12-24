"""server-hours' words: the report `hourssum.count` gives, as text for a person. PLAN.md, "server-hours"."""


def hm(seconds):
    """Seconds as hours and minutes, 25h07m; a part of a minute is left out."""
    raise NotImplementedError


def table(rows):
    """Rows of texts as lines: the first column to the left, the others to the right, two spaces between them."""
    raise NotImplementedError


def words(server, report, currency):
    """The report as text, ending in a newline."""
    raise NotImplementedError
