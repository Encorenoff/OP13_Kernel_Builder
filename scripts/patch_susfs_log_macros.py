#!/usr/bin/env python3
"""Ensure SUSFS rate-limited log macros have no-op stubs when logging is disabled."""

from __future__ import annotations

import pathlib
import re
import sys


def patch_susfs_c(path: pathlib.Path) -> int:
    """Add missing SUSFS_LOGI_RL/SUSFS_LOGE_RL stubs in the #else branch of fs/susfs.c."""
    if not path.is_file():
        print(f"::error::susfs.c not found: {path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8", errors="surrogateescape")
    block_re = re.compile(
        r"(#ifdef\s+CONFIG_KSU_SUSFS_ENABLE_LOG\b)(.*?)(#else\b)(.*?)(#endif[^\r\n]*)",
        re.DOTALL,
    )
    match = block_re.search(text)
    if not match:
        print(
            f"::error::Could not locate #ifdef CONFIG_KSU_SUSFS_ENABLE_LOG ... #else ... #endif block in {path}",
            file=sys.stderr,
        )
        return 1

    ifdef_hdr, enabled_body, else_hdr, disabled_body, endif_hdr = match.groups()
    newline = "\r\n" if "\r\n" in match.group(0) else "\n"

    needed: list[str] = []
    if re.search(r"^\s*#\s*define\s+SUSFS_LOGI_RL\s*\(", enabled_body, re.M) and not re.search(
        r"^\s*#\s*define\s+SUSFS_LOGI_RL\s*\(", disabled_body, re.M
    ):
        needed.append("#define SUSFS_LOGI_RL(fmt, ...)")
    if re.search(r"^\s*#\s*define\s+SUSFS_LOGE_RL\s*\(", enabled_body, re.M) and not re.search(
        r"^\s*#\s*define\s+SUSFS_LOGE_RL\s*\(", disabled_body, re.M
    ):
        needed.append("#define SUSFS_LOGE_RL(fmt, ...)")

    if not needed:
        print(f"No change needed in {path}: rate-limited SUSFS log stubs already present.")
        return 0

    loge_re = re.compile(r"^([ \t]*#\s*define\s+SUSFS_LOGE\s*\([^\r\n]*)", re.M)
    if loge_re.search(disabled_body):
        new_disabled = loge_re.sub(
            lambda m: m.group(1) + newline + newline.join(needed),
            disabled_body,
            count=1,
        )
    else:
        trimmed = disabled_body.rstrip("\r\n")
        new_disabled = f"{trimmed}{newline}{newline.join(needed)}{newline}"

    updated = (
        text[: match.start()]
        + ifdef_hdr
        + enabled_body
        + else_hdr
        + new_disabled
        + endif_hdr
        + text[match.end() :]
    )
    path.write_bytes(updated.encode("utf-8", errors="surrogateescape"))
    print(f"Patched {path}: added {', '.join(needed)} to #else branch.")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"Usage: {argv[0]} <path/to/fs/susfs.c>", file=sys.stderr)
        return 2
    return patch_susfs_c(pathlib.Path(argv[1]))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
