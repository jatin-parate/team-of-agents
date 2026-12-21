#!/usr/bin/env python3
"""Report broken local Markdown links and duplicate defined plan IDs."""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urlsplit

LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
ID_DEFINITION = re.compile(
    r"^\s*(?:#{1,6}\s+|\*\*ID:\*\*\s*|ID:\s*)"
    r"((?:(?:REQ|TASK|TEST|DEC|Q|RISK)-\d+[A-Z]?|(?:R|D|Q|T)-[A-Z0-9]+(?:-[A-Z0-9]+)*-\d+))\b",
    re.IGNORECASE | re.MULTILINE,
)


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    definitions: dict[str, list[str]] = defaultdict(list)
    pages = sorted(root.rglob("*.md"))
    for page in pages:
        try:
            content = page.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            errors.append(f"READ {page.relative_to(root)}: {exc}")
            continue
        for match in ID_DEFINITION.finditer(content):
            definitions[match.group(1).upper()].append(page.relative_to(root).as_posix())
        for match in LINK.finditer(content):
            target = match.group(1).strip().split(maxsplit=1)[0].strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or target.startswith("//"):
                continue
            destination = (page.parent / unquote(parsed.path)).resolve() if parsed.path else page
            if not destination.exists():
                errors.append(f"LINK {page.relative_to(root)}: {target}")
            elif parsed.fragment and destination.suffix.lower() == ".md":
                headings = re.findall(r"^#{1,6}\s+(.+?)\s*#*\s*$", destination.read_text(encoding="utf-8"), re.MULTILINE)
                anchors = [re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in headings]
                if unquote(parsed.fragment).lower() not in anchors:
                    errors.append(f"ANCHOR {page.relative_to(root)}: {target}")
    for identifier, sources in sorted(definitions.items()):
        if len(sources) > 1:
            errors.append(f"DUPLICATE {identifier}: {', '.join(sources)}")
    return errors


def main() -> int:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    errors = validate(root)
    if not errors:
        print("Plan links and defined IDs are valid.")
        return 0
    for error in errors[:25]:
        print(error)
    if len(errors) > 25:
        print(f"... {len(errors) - 25} additional issue(s)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
