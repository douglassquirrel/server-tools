"""The one list of what is masked as a secret, in server-run's log and dry run and on card-view's page."""
import re

# A value is a string in single or double quotes, masked whole, or a run of characters that are not spaces.
QUOTED = r"'[^']*'|\"[^\"]*\""
VALUE = rf"(?:{QUOTED}|[^\s]*)"
MASKS = (  # used in this order
    (re.compile(r"\bhf_[A-Za-z0-9]{10,}"), "hf_***"),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_-]+"), "sk-ant-***"),
    (re.compile(r"(?i)(--(?:api[-_]key|password|passwd|token))(=|\s+)" + VALUE), r"\1\2***"),
    # It begins only where a name begins: tried from each letter, a line of 20 KB without a space took 12 seconds.
    (re.compile(r"(?i)(?<![A-Za-z0-9_-])([A-Za-z0-9_-]*(?:key|password|passwd|token|secret)=)" + VALUE), r"\1***"),
    (re.compile(rf"(?i)(api[-_]?key['\"]?\s*:\s*)(?:{QUOTED}|[^\s'\",}}]+)"), r"\1***"),
    (re.compile(r"(?i)(\bauthorization['\"]?\s*[:=]\s*['\"]?bearer\s+)[^\s'\"]+"), r"\1***"),
    (re.compile(r"(?i)(://[^/\s:@]*:)[^@\s]*@"), r"\1***@"),
)


def mask(text):
    """This text with each secret in MASKS replaced."""
    for pattern, replacement in MASKS:
        text = pattern.sub(replacement, text)
    return text
