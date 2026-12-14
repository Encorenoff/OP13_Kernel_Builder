#!/usr/bin/env python3
"""Conditionally declare `p` in SUSFS HIDE_KSU_SUSFS_SYMBOLS loop in scripts/kallsyms.c."""

from __future__ import annotations

import pathlib
import re
import sys


def patch_kallsyms_file(path: pathlib.Path) -> bool:
    """Return True if file was modified, False if already clean or pattern absent."""
    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    changed = False

    # Handle all occurrences defensively in case multiple loops exist
    pattern = re.compile(r"for\s*\(\s*p\s*=\s*ksu_susfs_prefixes\s*;")
    while True:
        match = pattern.search(text)
        if not match:
            break
        head = text[: match.start()]
        fn_sep = head.rfind("\n}\n")
        fn_head = head[fn_sep + 1 :] if fn_sep >= 0 else head
        if re.search(
            r"(?m)^\s*(?:const\s+)?char\s+(?:const\s+)?\*+\s*(?:const\s+)?\*?\s*p\s*[;=]",
            fn_head,
        ):
            print("scripts/kallsyms.c already declares 'p': nothing to fix")
            break
        text = (
            text[: match.start()]
            + "for (const char * const *p = ksu_susfs_prefixes;"
            + text[match.end() :]
        )
        changed = True
        print("Fixed undeclared 'p' in scripts/kallsyms.c (SUSFS hide-symbols hunk)")
        break

    if changed:
        path.write_text(text, encoding="utf-8", errors="surrogateescape")
    return changed


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: patch_kallsyms.py <path/to/scripts/kallsyms.c>", file=sys.stderr)
        return 2
    target = pathlib.Path(sys.argv[1])
    if not target.is_file():
        print(f"kallsyms.c not found: {target}", file=sys.stderr)
        return 1
    patch_kallsyms_file(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
