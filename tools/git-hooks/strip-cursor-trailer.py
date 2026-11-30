#!/usr/bin/env python3
"""Strip Cursor/agent Co-authored-by trailers from a commit message file."""
from __future__ import annotations

import re
import sys

CURSOR_TRAILER = re.compile(
    r"(?im)^[ \t]*Co-authored-by:[ \t]*.*(?:Cursor|cursoragent|cursor\.com).*\n?"
)


def main() -> int:
    if len(sys.argv) < 2:
        return 0
    path = sys.argv[1]
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return 0
    cleaned = CURSOR_TRAILER.sub("", text)
    if cleaned != text:
        open(path, "w", encoding="utf-8", newline="\n").write(cleaned)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
