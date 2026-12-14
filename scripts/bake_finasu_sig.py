#!/usr/bin/env python3
"""Fetch official FinaSU release APK, extract signing cert, and bake KSU_EXPECTED_SIZE/HASH into Kbuild."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import struct
import sys
import urllib.request


def _http(url: str, token: str = "", binary: bool = False):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "op13-kernel-builder",
            "Accept": "application/vnd.github+json",
        },
    )
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    return data if binary else json.loads(data)


def find_release(ref: str, token: str = "", api_base: str | None = None) -> dict:
    """Locate a FinaSU GitHub release matching `ref` (or latest) that has an APK asset."""
    base = api_base or os.environ.get(
        "FINASU_API_BASE", "https://api.github.com/repos/LyraVoid/FinaSU/releases/"
    )
    tries = []
    if re.match(r"^v?\d", ref):
        tries.append(base + "tags/" + ref)
    tries.append(base + "latest")

    last_err = None
    for url in tries:
        try:
            rel = _http(url, token=token)
            if any(a.get("name", "").endswith(".apk") for a in rel.get("assets", [])):
                return rel
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    raise SystemExit(f"::error::Cannot find a FinaSU release with an APK ({last_err})")


def extract_signing_cert(apk: bytes) -> bytes:
    """Extract the primary APK Signature Scheme v3/v2 DER certificate."""
    def u32(buf: bytes, off: int) -> int:
        return struct.unpack_from("<I", buf, off)[0]

    def u64(buf: bytes, off: int) -> int:
        return struct.unpack_from("<Q", buf, off)[0]

    eocd = apk.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise ValueError("EOCD not found in APK")
    cd_off = u32(apk, eocd + 16)
    if cd_off < 24 or apk[cd_off - 16 : cd_off] != b"APK Sig Block 42":
        raise ValueError("no APK Signing Block")

    size = u64(apk, cd_off - 24)
    pos, end = cd_off - size - 8 + 8, cd_off - 24
    pairs: dict[int, bytes] = {}
    while pos < end:
        length = u64(apk, pos)
        pairs[u32(apk, pos + 8)] = apk[pos + 12 : pos + 8 + length]
        pos += 8 + length

    for block_id in (0xF05368C0, 0x7109871A):  # v3, v2
        val = pairs.get(block_id)
        if val is None:
            continue
        off = 4  # signers sequence length
        off += 4  # first signer length
        signed_len = u32(val, off)
        off += 4
        sd = val[off : off + signed_len]
        co = 4 + u32(sd, 0)  # skip digests
        co += 4  # certificates sequence length
        cert_len = u32(sd, co)
        return sd[co + 4 : co + 4 + cert_len]

    raise ValueError("no APK v2/v3 signature found")


def bake_kbuild_signature(kbuild_path: pathlib.Path, size: int, digest: str) -> tuple[int, int]:
    """Update KSU_EXPECTED_SIZE and KSU_EXPECTED_HASH in Kbuild; return replacement counts."""
    text = kbuild_path.read_text(encoding="utf-8")
    n_size = 0
    n_hash = 0

    def sub_size(m: re.Match[str]) -> str:
        nonlocal n_size
        n_size += 1
        val = m.group(3)
        new_val = f"0x{size:x}" if val.lower().startswith("0x") else str(size)
        return f"{m.group(1)}{m.group(2)} {new_val}"

    def sub_hash(m: re.Match[str]) -> str:
        nonlocal n_hash
        n_hash += 1
        return f"{m.group(1)}{m.group(2)}{m.group(3)}{digest}{m.group(5)}"

    text = re.sub(
        r"(?m)^([ \t]*KSU_EXPECTED_SIZE[ \t]*)(\?=|:=|=)[ \t]*(\S+)",
        sub_size,
        text,
    )
    text = re.sub(
        r"(?m)^([ \t]*KSU_EXPECTED_HASH[ \t]*)(\?=|:=|=)([ \t]*[\"']?)([0-9a-fA-F]{64})([\"']?)",
        sub_hash,
        text,
    )
    if n_size == 0 or n_hash == 0:
        raise SystemExit(
            f"::error::KSU_EXPECTED_SIZE/KSU_EXPECTED_HASH not found in {kbuild_path} "
            f"(found size={n_size} hash={n_hash}): unsupported FinaSU Kbuild layout"
        )
    kbuild_path.write_text(text, encoding="utf-8")
    return n_size, n_hash


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: bake_finasu_sig.py <tag|latest> <path/to/kernel/Kbuild> [local_apk]", file=sys.stderr)
        return 2

    ref = sys.argv[1]
    kbuild = pathlib.Path(sys.argv[2])
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""

    if len(sys.argv) >= 4:
        apk_bytes = pathlib.Path(sys.argv[3]).read_bytes()
        rel_tag = ref
        apk_name = pathlib.Path(sys.argv[3]).name
    else:
        rel = find_release(ref, token=token)
        asset = next(a for a in rel["assets"] if a["name"].endswith(".apk"))
        rel_tag = rel["tag_name"]
        apk_name = asset["name"]
        apk_bytes = _http(asset["browser_download_url"], token=token, binary=True)

    print(f"FinaSU release {rel_tag}, APK {apk_name}")
    cert = extract_signing_cert(apk_bytes)
    size = len(cert)
    digest = hashlib.sha256(cert).hexdigest()
    print(f"manager cert: size={size} (0x{size:x}) sha256={digest}")

    n_size, n_hash = bake_kbuild_signature(kbuild, size, digest)
    print(f"baked FinaSU manager signature into {kbuild} (size lines: {n_size}, hash lines: {n_hash})")

    gh_env = os.environ.get("GITHUB_ENV")
    if gh_env:
        with open(gh_env, "a", encoding="utf-8") as env_f:
            env_f.write(f"FINASU_MANAGER_CERT_SHA256={digest}\n")
            env_f.write(f"FINASU_MANAGER_CERT_SIZE={size}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
