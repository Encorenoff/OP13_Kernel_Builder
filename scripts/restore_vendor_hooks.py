#!/usr/bin/env python3
"""Idempotently restore stock GKI vendor hooks missing from OnePlus SM8750 source drops."""

from __future__ import annotations

import pathlib
import re
import sys


def restore_mm_get_zone_mark(kernel_root: pathlib.Path) -> bool:
    """Restore android_vh_mm_get_zone_mark needed by ColorOS/OOS oplus_bsp_zram_opt."""
    name = "android_vh_mm_get_zone_mark"
    h_path = kernel_root / "include/trace/hooks/vmscan.h"
    c_path = kernel_root / "mm/vmscan.c"
    v_path = kernel_root / "drivers/android/vendor_hooks.c"

    for p in (h_path, c_path, v_path):
        if not p.is_file():
            print(f"::warning::Missing {p}; skipping {name} vendor hook restoration")
            return False

    hs = h_path.read_text(encoding="utf-8", errors="surrogateescape")
    cs = c_path.read_text(encoding="utf-8", errors="surrogateescape")
    vs = v_path.read_text(encoding="utf-8", errors="surrogateescape")

    if f"DECLARE_HOOK({name}," in hs:
        print(f"{name}: declaration already present")
    else:
        end_marker = "#endif /* _TRACE_HOOK_VMSCAN_H */"
        if end_marker not in hs:
            print(f"::warning::{name}: end marker not found in {h_path}; skipping")
            return False
        hs = hs.replace(
            end_marker,
            f"DECLARE_HOOK({name},\n\tTP_PROTO(struct zone *zone, unsigned long *mark),\n\tTP_ARGS(zone, mark));\n"
            + end_marker,
            1,
        )
        h_path.write_text(hs, encoding="utf-8", errors="surrogateescape")
        print(f"{name}: declaration added to {h_path}")

    if f"trace_{name}(" in cs:
        print(f"{name}: call site already present")
    else:
        pat = re.compile(
            r"(\t\telse\n\t\t\tmark = high_wmark_pages\(zone\);\n)"
            r"(\t\tif \(zone_watermark_ok_safe\(zone, order, mark, highest_zoneidx\)\))"
        )
        matches = pat.findall(cs)
        if len(matches) != 1:
            print(f"::warning::{name}: call site pattern matched {len(matches)} times in {c_path}; skipping")
            return False
        cs = pat.sub(
            lambda m: f"{m.group(1)}\n\t\ttrace_{name}(zone, &mark);\n\n{m.group(2)}",
            cs,
            count=1,
        )
        c_path.write_text(cs, encoding="utf-8", errors="surrogateescape")
        print(f"{name}: call site added in pgdat_balanced()")

    if f"EXPORT_TRACEPOINT_SYMBOL_GPL({name});" in vs:
        print(f"{name}: export already present")
    else:
        anchor = "EXPORT_TRACEPOINT_SYMBOL_GPL(android_vh_mm_customize_file_is_tiny);"
        if anchor in vs:
            vs = vs.replace(
                anchor,
                f"{anchor}\nEXPORT_TRACEPOINT_SYMBOL_GPL({name});",
                1,
            )
        else:
            vs = vs.rstrip("\n") + f"\nEXPORT_TRACEPOINT_SYMBOL_GPL({name});\n"
        v_path.write_text(vs, encoding="utf-8", errors="surrogateescape")
        print(f"{name}: export added to {v_path}")

    if "trace/hooks/vmscan.h" not in c_path.read_text(encoding="utf-8", errors="surrogateescape"):
        print(f"::warning::{name}: trace/hooks/vmscan.h not included in {c_path}")
        return False
    if "trace/hooks/vmscan.h" not in v_path.read_text(encoding="utf-8", errors="surrogateescape"):
        print(f"::warning::{name}: trace/hooks/vmscan.h not included in {v_path}")
        return False

    print(f"{name}: OK")
    return True


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: restore_vendor_hooks.py <common_kernel_dir>", file=sys.stderr)
        return 2
    root = pathlib.Path(sys.argv[1]).resolve()
    if not root.is_dir():
        print(f"Invalid kernel dir: {root}", file=sys.stderr)
        return 1
    restore_mm_get_zone_mark(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
