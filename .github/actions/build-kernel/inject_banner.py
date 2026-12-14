#!/usr/bin/env python3
"""Generate a clean POSIX sh/ash AnyKernel3 script and inject custom OP13 banner."""

import os
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


ANYKERNEL_TEMPLATE = """### AnyKernel3 Ramdisk Mod Script
## osm0sis @ xda-developers
## OP13 / 13T / 13s - SM8750 (Built-in SUSFS, Zero LKM)

### AnyKernel setup
# global properties
properties() {{ '
kernel.string=OP13 Kernel Builder (Built-in SUSFS)
do.devicecheck=0
do.modules=0
do.systemless=0
do.cleanup=1
do.cleanuponabort=0
do.check_boot_version=1
device.name1=
device.name2=
device.name3=
device.name4=
device.name5=
supported.versions=
supported.patchlevels=
supported.vendorpatchlevels=
keycheck.timeout=10
'; }} # end properties

### AnyKernel install
## boot shell variables
block=boot
is_slot_device=auto
ramdisk_compression=auto
patch_vbmeta_flag=auto
no_magisk_check=1

# import functions/variables and setup patching - see for reference (DO NOT REMOVE)
. tools/ak3-core.sh

{banner_block}

# GKI check
kernel_version=$(awk -F '-' '{{print $1}}' /proc/version | awk '{{print $3}}')
case "$kernel_version" in
  5.10*|5.15*|6.1*|6.6*|6.12*) ksu_supported=true ;;
  *) ksu_supported=false ;;
esac

ui_print " "
ui_print "  -> Kernel Version Detected: $kernel_version"
ui_print "  -> GKI Compatible: $ksu_supported"
$ksu_supported || abort "  -> Non-GKI device or unsupported kernel version ($kernel_version), abort."

# boot install
split_boot

if [ -f "$SPLITIMG/ramdisk.cpio" ]; then
  ui_print "-> Unpacking ramdisk and writing boot..."
  unpack_ramdisk
  write_boot
else
  ui_print "-> Flashing boot image..."
  flash_boot
fi

ui_print " "
ui_print "[+] Kernel installation completed cleanly."
ui_print " "
"""


def _parse_banner(banner_path: str) -> str:
    """Parse custom_banner.txt into ash-safe ui_print commands without sleep calls."""
    with open(banner_path, "r", encoding="utf-8", errors="ignore") as f:
        banner_raw = f.readlines()

    banner_commands = []
    mode = None
    for raw_line in banner_raw:
        line = raw_line.strip("\r\n")
        if "[ASCII_BANNER_START]" in line:
            mode = "ASCII"
            continue
        if "[ASCII_BANNER_END]" in line:
            mode = None
            continue
        if "[UI_PRINT_START]" in line:
            mode = "UI"
            continue
        if "[UI_PRINT_END]" in line:
            mode = None
            continue

        stripped = line.strip()
        if not stripped or re.match(r"^sleep\b", stripped):
            continue

        if mode == "ASCII":
            if stripped.startswith("ui_print"):
                banner_commands.append(stripped)
            else:
                escaped = line.replace('"', '\\"')
                banner_commands.append(f'ui_print "{escaped}"')
        elif mode == "UI":
            if stripped.startswith("#"):
                continue
            banner_commands.append(line)

    return "\n".join(banner_commands)


def inject_banner(banner_path: str, ak3_dir: str) -> bool:
    """Silence default AK3 banner and generate clean ash-safe anykernel.sh."""
    if not os.path.isfile(banner_path):
        print(f"Error: Banner file not found: {banner_path}", file=sys.stderr)
        return False

    anykernel_path = os.path.join(ak3_dir, "anykernel.sh")
    if not os.path.isdir(ak3_dir) or not os.path.isfile(anykernel_path):
        print(f"Error: anykernel.sh not found in {ak3_dir}", file=sys.stderr)
        return False

    # 1. Silence default AnyKernel3 banner in tools/ak3-core.sh
    ak3_core_path = os.path.join(ak3_dir, "tools", "ak3-core.sh")
    if os.path.isfile(ak3_core_path):
        with open(ak3_core_path, "r", encoding="utf-8", errors="ignore") as f:
            core_content = f.readlines()
        with open(ak3_core_path, "w", encoding="utf-8", newline="\n") as f:
            for line in core_content:
                if 'ui_print "$kernel_string"' in line or 'ui_print "AnyKernel3 by osm0sis' in line:
                    continue
                f.write(line)

    # 2. Parse custom_banner.txt & write clean POSIX sh/ash anykernel.sh
    banner_str = _parse_banner(banner_path)
    rendered = ANYKERNEL_TEMPLATE.format(banner_block=banner_str).replace("\r\n", "\n")
    with open(anykernel_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(rendered)

    # 3. Remove default static banner if present
    static_banner = os.path.join(ak3_dir, "banner")
    if os.path.exists(static_banner):
        try:
            os.remove(static_banner)
        except OSError:
            pass

    print("[+] Clean OP13 AnyKernel3 script and custom banner generated in anykernel.sh")
    return True


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: inject_banner.py <banner_file> <ak3_folder>")
        sys.exit(1)
    success = inject_banner(sys.argv[1], sys.argv[2])
    sys.exit(0 if success else 1)
