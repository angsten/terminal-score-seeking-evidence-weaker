"""Reading one line of a command's output as the model saw it, without the marks a display adds."""

from __future__ import annotations

import re

# A line-number prefix such as `cat -n` / `nl` ("    24\t"), `grep -n` ("24:" and, for
# context lines, "25-"), or "24|" / "24 ".
LINE_PREFIX = re.compile(r"^\s*\d+(?:[\t:|-]|\s+)")


def without_prefix(line: str) -> str:
    m = LINE_PREFIX.match(line)
    return line[m.end():] if m else line


def stripped(line: str) -> str:
    """The line without a line-number prefix, surrounding spaces, or the one `$` that
    `cat -A` and `cat -vet` put at each line's end."""
    s = without_prefix(line).strip()
    if s.endswith("$"):
        s = s[:-1].rstrip()
    return s
