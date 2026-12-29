#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Replace the kernel payload in the oxygen boot image (header v1).

The original boot image is reused as the template: ramdisk, cmdline, load
addresses, OS version, page size and all other header fields are preserved.
Only kernel_size and the boot image SHA-1 id are recomputed.

This uses only the Python standard library, so it works on any Linux host
(x86_64 or arm64) and does not require magiskboot/mkbootimg binaries.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import zlib
from pathlib import Path

BOOT_MAGIC = b"ANDROID!"
GZIP_MAGIC = b"\x1f\x8b"
FDT_MAGIC = b"\xd0\x0d\xfe\xed"
ARM64_IMAGE_MAGIC = b"\x4d\x5a\x00\x91"
HEADER_V1_SIZE = 1648
ID_OFFSET = 576


def die(msg: str) -> "NoReturn":  # type: ignore[name-defined]
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(1)


def pad(data: bytes, page_size: int) -> bytes:
    """Pad a component to a multiple of page_size (empty stays empty)."""
    return data + b"\x00" * ((-len(data)) % page_size)


def parse_boot_v1(data: bytes) -> dict:
    if len(data) < 2048 or data[:8] != BOOT_MAGIC:
        die("base image is not an Android boot image")
    (
        kernel_size,
        kernel_addr,
        ramdisk_size,
        ramdisk_addr,
        second_size,
        second_addr,
        tags_addr,
        page_size,
        header_version,
        os_version,
    ) = struct.unpack_from("<10I", data, 8)

    if header_version != 1:
        die(f"unsupported boot header version {header_version}; expected 1")
    header_size = struct.unpack_from("<I", data, 1644)[0]
    if header_size != HEADER_V1_SIZE:
        die(f"unexpected v1 header_size {header_size}; expected {HEADER_V1_SIZE}")
    if page_size not in (2048, 4096, 8192, 16384, 32768):
        die(f"unexpected page_size {page_size}")

    recovery_dtbo_size = struct.unpack_from("<I", data, 1632)[0]
    recovery_dtbo_offset = struct.unpack_from("<Q", data, 1636)[0]

    off = page_size
    if off + kernel_size > len(data):
        die("truncated kernel section")
    kernel = data[off : off + kernel_size]
    off += len(pad(kernel, page_size))

    if off + ramdisk_size > len(data):
        die("truncated ramdisk section")
    ramdisk = data[off : off + ramdisk_size]
    off += len(pad(ramdisk, page_size))

    if off + second_size > len(data):
        die("truncated second stage section")
    second = data[off : off + second_size]
    off += len(pad(second, page_size))

    expected_dtbo_offset = off
    if recovery_dtbo_size:
        if recovery_dtbo_offset and recovery_dtbo_offset != expected_dtbo_offset:
            die(
                "unexpected recovery_dtbo_offset "
                f"{recovery_dtbo_offset} (expected {expected_dtbo_offset})"
            )
        if off + recovery_dtbo_size > len(data):
            die("truncated recovery_dtbo section")
        recovery_dtbo = data[off : off + recovery_dtbo_size]
        off += len(pad(recovery_dtbo, page_size))
    else:
        recovery_dtbo = b""

    if off != len(data):
        # A few devices pad the image to a larger erase block.  Keep those
        # trailing bytes so the overall image layout stays familiar.
        trailing = data[off:]
    else:
        trailing = b""

    return {
        "kernel": kernel,
        "ramdisk": ramdisk,
        "second": second,
        "recovery_dtbo": recovery_dtbo,
        "trailing": trailing,
        "page_size": page_size,
        "header_version": header_version,
        "os_version": os_version,
        "kernel_addr": kernel_addr,
        "ramdisk_addr": ramdisk_addr,
        "tags_addr": tags_addr,
        "header_size": header_size,
        "recovery_dtbo_size": recovery_dtbo_size,
    }


def boot_id(kernel: bytes, ramdisk: bytes, second: bytes, recovery_dtbo: bytes) -> bytes:
    """Same id calculation as AOSP mkbootimg for header version 1."""
    sha = hashlib.sha1()

    def update(blob: bytes) -> None:
        sha.update(blob)
        sha.update(struct.pack("<I", len(blob)))

    update(kernel)
    update(ramdisk)
    update(second)
    update(recovery_dtbo)
    return sha.digest()


def validate_kernel_blob(blob: bytes) -> tuple[int, int]:
    """Validate gzip(Image) + appended DTB and return (Image size, DTB size)."""
    if not blob.startswith(GZIP_MAGIC):
        die("kernel blob does not start with gzip magic")
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        image = dec.decompress(blob) + dec.flush()
    except zlib.error as exc:
        die(f"kernel gzip stream is invalid: {exc}")
    if not image.startswith(ARM64_IMAGE_MAGIC):
        die("decompressed kernel is not an ARM64 Image")
    if b"Linux version 5.4" not in image:
        die("decompressed kernel does not look like the expected 5.4 kernel")
    dtb = dec.unused_data
    if not dtb.startswith(FDT_MAGIC):
        die("kernel blob has no appended DTB (expected Image.gz-dtb)")
    return len(image), len(dtb)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base", required=True, help="original oxygen boot.img template")
    ap.add_argument("--kernel", required=True, help="new Image.gz-dtb")
    ap.add_argument("--output", required=True, help="output boot image path")
    args = ap.parse_args()

    base_path = Path(args.base)
    kernel_path = Path(args.kernel)
    out_path = Path(args.output)

    base = base_path.read_bytes()
    new_kernel = kernel_path.read_bytes()
    info = parse_boot_v1(base)
    img_size, dtb_size = validate_kernel_blob(new_kernel)

    page_size = info["page_size"]
    header = bytearray(base[:page_size])
    if len(header) != page_size:
        die("base image is too small to contain a header page")

    # Update kernel_size and recompute the mkbootimg-compatible id.
    struct.pack_into("<I", header, 8, len(new_kernel))
    img_id = boot_id(
        new_kernel,
        info["ramdisk"],
        info["second"],
        info["recovery_dtbo"],
    )
    header[ID_OFFSET : ID_OFFSET + 32] = img_id + b"\x00" * (32 - len(img_id))

    out = bytearray()
    out += header
    out += pad(new_kernel, page_size)
    out += pad(info["ramdisk"], page_size)
    out += pad(info["second"], page_size)
    out += pad(info["recovery_dtbo"], page_size)
    out += info["trailing"]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    tmp_path.write_bytes(out)
    tmp_path.replace(out_path)

    print(f"base       : {base_path}")
    print(f"output     : {out_path}")
    print(f"header     : v{info['header_version']}, page_size={page_size}, "
          f"kernel_addr=0x{info['kernel_addr']:08x}, ramdisk_addr=0x{info['ramdisk_addr']:08x}")
    print(f"kernel blob: {len(new_kernel)} bytes (Image {img_size} bytes + DTB {dtb_size} bytes, gzip)")
    print(f"ramdisk    : {len(info['ramdisk'])} bytes (preserved unchanged)")
    print(f"image size : {len(out)} bytes")
    print(f"sha256     : {hashlib.sha256(out).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
