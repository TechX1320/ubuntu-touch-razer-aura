#!/usr/bin/env python3
"""Reject cached/stale boot artifacts that lack the compiled Binder fallback."""
import argparse
import hashlib
from pathlib import Path
import struct
import tarfile
import zlib

MARKER = b"RP2_BINDER_SECCTX_FALLBACK_V1"
MAX_BOOT = 128 * 1024 * 1024
MAX_KERNEL = 256 * 1024 * 1024


def boot_from_archive(path: Path) -> bytes:
    with tarfile.open(path, "r:*") as archive:
        entries = [member for member in archive.getmembers()
                   if member.name.lstrip("./") == "partitions/boot.img"]
        if len(entries) != 1 or not entries[0].isfile():
            raise ValueError("Expected exactly one regular partitions/boot.img")
        if not 0 < entries[0].size <= MAX_BOOT:
            raise ValueError("Boot image size is invalid")
        stream = archive.extractfile(entries[0])
        if stream is None:
            raise ValueError("Cannot read packaged boot image")
        image = stream.read(MAX_BOOT + 1)
        if len(image) != entries[0].size:
            raise ValueError("Truncated packaged boot image")
        return image


def check_boot(image: bytes) -> dict:
    if len(image) < 1632 or len(image) > MAX_BOOT or image[:8] != b"ANDROID!":
        raise ValueError("Not a supported Android boot image")
    kernel_size = struct.unpack_from("<I", image, 8)[0]
    page_size = struct.unpack_from("<I", image, 36)[0]
    version = struct.unpack_from("<I", image, 40)[0]
    if version not in (0, 1, 2) or page_size != 4096:
        raise ValueError("Unexpected RP2 boot header/page size")
    if not kernel_size or page_size + kernel_size > len(image):
        raise ValueError("Invalid kernel bounds")
    compressed = image[page_size:page_size + kernel_size]
    if compressed[:2] != b"\x1f\x8b":
        raise ValueError("Expected Image.gz-dtb kernel")
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    kernel = decoder.decompress(compressed, MAX_KERNEL + 1)
    if len(kernel) > MAX_KERNEL or not decoder.eof:
        raise ValueError("Oversized, truncated, or corrupt gzip kernel")
    # zlib stops at gzip EOF, leaving any appended DTB bytes untouched.
    if MARKER not in kernel:
        raise ValueError("STALE KERNEL: compiled Binder fallback marker is absent")
    cmdline = (image[64:576].split(b"\0", 1)[0]
               + image[608:1632].split(b"\0", 1)[0]).decode("ascii", "strict")
    if "selinux=0" not in cmdline.split():
        raise ValueError("Unexpected SELinux mode for this controlled test")
    return {"boot_sha256": hashlib.sha256(image).hexdigest(),
            "kernel_bytes": len(kernel), "marker": MARKER.decode()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device_archive", type=Path)
    args = parser.parse_args()
    try:
        result = check_boot(boot_from_archive(args.device_archive))
    except (OSError, ValueError, UnicodeError, tarfile.TarError, zlib.error) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    for key, value in result.items():
        print(f"{key}: {value}")
    print("PASS: exact packaged boot image contains the compiled Binder fallback")


if __name__ == "__main__":
    main()
