#!/usr/bin/env python3
"""Audit the final generated .config to ensure critical safety, SUSFS, and feature flags landed."""

from __future__ import annotations

import argparse
import pathlib
import sys


def parse_config(path: pathlib.Path) -> dict[str, str]:
    cfg: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            sym = line[2 : -len(" is not set")].strip()
            cfg[sym] = "n"
        elif line.startswith("CONFIG_") and "=" in line:
            sym, val = line.split("=", 1)
            cfg[sym.strip()] = val.strip()
    return cfg


def audit(cfg: dict[str, str], args: argparse.Namespace) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    def require_val(sym: str, expected: str, hard: bool = True, note: str = "") -> None:
        actual = cfg.get(sym, "n")
        if actual != expected:
            msg = f"{sym}: expected '{expected}', got '{actual}'" + (f" ({note})" if note else "")
            (errors if hard else warnings).append(msg)

    # 1. Built-in Root + Built-in SUSFS (NO LKM)
    require_val("CONFIG_KSU", "y", hard=True, note="built-in KernelSU required")
    require_val("CONFIG_KSU_SUSFS", "y", hard=True, note="built-in SUSFS required (no LKM)")

    if args.ksu_type == "FINASU":
        require_val("CONFIG_KSU_HOOK_SUSFS_INLINE", "y", hard=False)
        if cfg.get("CONFIG_KSU_HOOK_TRACEPOINT") == "y":
            errors.append("CONFIG_KSU_HOOK_TRACEPOINT=y conflicts with FinaSU SUSFS inline hooks")

    for sym in (
        "CONFIG_KSU_SUSFS_SUS_PATH",
        "CONFIG_KSU_SUSFS_SUS_MOUNT",
        "CONFIG_KSU_SUSFS_SUS_KSTAT",
        "CONFIG_KSU_SUSFS_SUS_MAP",
        "CONFIG_KSU_SUSFS_SPOOF_UNAME",
        "CONFIG_KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG",
        "CONFIG_KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS",
        "CONFIG_KSU_SUSFS_OPEN_REDIRECT",
        "CONFIG_KSU_SUSFS_PRIORITY_UID_FILTER",
    ):
        require_val(sym, "y", hard=False, note="SUSFS feature missing")

    # Battery safety: SUSFS log must stay off unless explicitly requested
    if args.susfs_log:
        require_val("CONFIG_KSU_SUSFS_ENABLE_LOG", "y", hard=False)
    elif cfg.get("CONFIG_KSU_SUSFS_ENABLE_LOG") == "y":
        errors.append("CONFIG_KSU_SUSFS_ENABLE_LOG=y drains battery; must be disabled by default")

    # 2. Custom recovery safety: ZRAM/ZSMALLOC MUST stay modular (=m), never =y
    if cfg.get("CONFIG_ZRAM") == "y" or cfg.get("CONFIG_ZSMALLOC") == "y":
        errors.append("CONFIG_ZRAM/ZSMALLOC=y breaks custom recovery boot; must remain =m")
    if args.zram_lz4_zstd:
        require_val("CONFIG_CRYPTO_LZ4", "y", hard=True, note="LZ4 crypto required for ZRAM")
        require_val("CONFIG_ZSTD_COMPRESS", "y", hard=False)

    # 3. Baseband Guard recovery/boot write safety
    if cfg.get("CONFIG_BBG") == "y":
        if cfg.get("CONFIG_BBG_BLOCK_RECOVERY") == "y":
            errors.append("CONFIG_BBG_BLOCK_RECOVERY=y blocks flashing custom recovery from Android")
        if cfg.get("CONFIG_BBG_BLOCK_BOOT") == "y":
            errors.append("CONFIG_BBG_BLOCK_BOOT=y blocks flashing boot/init_boot from Android")

    # 4. Gaming / Battery / Network requested features
    if args.ntsync:
        require_val("CONFIG_NTSYNC", "y", hard=False)
    if args.mglru:
        require_val("CONFIG_LRU_GEN", "y", hard=False)
        require_val("CONFIG_LRU_GEN_ENABLED", "y", hard=False)
    if args.bbr3:
        require_val("CONFIG_TCP_CONG_BBR3", "y", hard=False)
        require_val("CONFIG_NET_SCH_CAKE", "y", hard=False)
        require_val("CONFIG_NET_SCH_FQ_CODEL", "y", hard=False)
    if args.bbr3_default:
        if cfg.get("CONFIG_DEFAULT_BBR3") != "y" and cfg.get("CONFIG_DEFAULT_TCP_CONG") != '"bbr"':
            warnings.append("BBRv3 was requested as default TCP congestion control, check CONFIG_DEFAULT_BBR3/DEFAULT_TCP_CONG")
    if args.wireguard:
        require_val("CONFIG_WIREGUARD", "y", hard=False)
    if args.ip_set:
        require_val("CONFIG_IP_SET", "y", hard=False)
        require_val("CONFIG_NETFILTER_XT_SET", "y", hard=False)
        require_val("CONFIG_IP6_NF_NAT", "y", hard=False)
    if args.kpm:
        require_val("CONFIG_KPM", "y", hard=False)
    if args.nomount:
        require_val("CONFIG_NOMOUNT", "y", hard=True, note="built-in NoMount required when enabled")
        require_val("CONFIG_KEYS", "y", hard=True, note="KEYS subsystem required by NoMount")

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=pathlib.Path)
    parser.add_argument("--ksu-type", default="FINASU", choices=("FINASU", "KSUN"))
    parser.add_argument("--susfs-log", action="store_true")
    parser.add_argument("--zram-lz4-zstd", action="store_true")
    parser.add_argument("--ntsync", action="store_true")
    parser.add_argument("--mglru", action="store_true")
    parser.add_argument("--bbr3", action="store_true")
    parser.add_argument("--bbr3-default", action="store_true")
    parser.add_argument("--wireguard", action="store_true")
    parser.add_argument("--ip-set", action="store_true")
    parser.add_argument("--kpm", action="store_true")
    parser.add_argument("--nomount", action="store_true")
    args = parser.parse_args()

    if not args.config.is_file():
        print(f"::error::Config file not found: {args.config}", file=sys.stderr)
        return 1

    cfg = parse_config(args.config)
    errors, warnings = audit(cfg, args)

    print(f"=== Kernel .config Audit ({args.config}) ===")
    for w in warnings:
        print(f"::warning::{w}")
    for e in errors:
        print(f"::error::{e}", file=sys.stderr)

    if not errors and not warnings:
        print("All audited .config invariants passed.")
    elif not errors:
        print(f"Passed with {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
