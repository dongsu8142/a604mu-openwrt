#!/usr/bin/env python3
"""ipTIME A604MU offline factory / sysupgrade image verifier.

Usage:
  python3 tools/verify_factory_image.py <factory.bin>
  python3 tools/verify_factory_image.py --sysupgrade <sysupgrade.bin>
Exit code 0 = all checks passed.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import struct
import sys
import zlib
from pathlib import Path

# Single source for layout constants and protect_crc: the image generator.
# Keeping a second copy here let the two drift apart silently.
def _load_factory():
    path = (Path(__file__).resolve().parents[1]
            / "files/target/linux/rtl819x/image/a604mu-factory.py")
    spec = importlib.util.spec_from_file_location("a604mu_factory", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load image generator: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_factory = _load_factory()
FW = _factory.FW_OFFSET
IMAGE_SIZE = _factory.IMAGE_SIZE
ERASE_SIZE = _factory.ERASEBLOCK_SIZE
PROTECT2_MAGIC = _factory.PROTECT2_MAGIC
PROTECT2_SECRET = _factory.PROTECT2_SECRET
MODEL_CONST_BASE = _factory.SYSPARAM_MODEL_CONST_BASE
EXPECT_MODEL = _factory.PRODUCT
LOADER_OFF = FW + 0x58          # cr6b + 0x10
ROOTFS_OFF = _factory.ROOTFS_FILE_OFFSET
SYSUPGRADE_SIZE = 0x780000
SYSUPGRADE_ROOTFS_OFF = 0x2C0000

fails: list[str] = []
oks: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    (oks if ok else fails).append(f"{name}{(' — ' + detail) if detail else ''}")


u32 = _factory.u32
u32le = _factory.u32le


def find_lzma_headers(d: bytes, lo: int, hi: int) -> list[tuple[int, int]]:
    """LZMA alone headers (props 0x5D/0x6D + dict 0x800000) in [lo, hi).

    Locating the kernel stream by signature instead of a fixed offset keeps
    the check valid when the loader binary changes size.
    """
    hits: list[tuple[int, int]] = []
    for magic in (b"\x5d\x00\x00\x80\x00", b"\x6d\x00\x00\x80\x00"):
        off = d.find(magic, lo, hi)
        while off != -1:
            usize = int.from_bytes(d[off + 5:off + 13], "little")
            if 0x400000 < usize < 0x1000000:
                hits.append((off, usize))
            off = d.find(magic, off + 1, hi)
    return hits


protect_crc = _factory.protect_crc_candidate
protect_crc2 = _factory.protect_crc2_candidate


def verify_factory(d: bytes) -> int:
    check("file size", len(d) == IMAGE_SIZE, f"{len(d):#x} (expected {IMAGE_SIZE:#x})")
    if len(d) < ROOTFS_OFF + 0x40:
        print("file too short -- aborting")
        return 1

    model = d[FW:FW + 8]
    version = d[FW + 8:FW + 16]
    check("model field", model == EXPECT_MODEL, repr(model))
    check("version field", version[:6].isdigit() or b"." in version, repr(version))
    check("protect2 magic", u32le(d, FW + 0x10) == PROTECT2_MAGIC,
          f"{u32le(d, FW + 0x10):#010x}")
    check("'te' field (matches stock)",
          d[FW + 0x18:FW + 0x2C] == b"te" + b"\x00" * 18,
          d[FW + 0x18:FW + 0x2C].hex())
    check("kernel marker", d[FW + 0x38:FW + 0x40] == b"kernel\x00\x00")

    rootfs_field = u32le(d, FW + 0x2C)
    check("rootfs offset field", rootfs_field == ROOTFS_OFF, f"{rootfs_field:#x}")

    check_len = u32le(d, FW + 0x30)
    payload_end = FW + 0x38 + check_len
    check("checksum range <= file", payload_end <= len(d), f"{payload_end:#x}")
    byte_sum = sum(d[FW + 0x38:payload_end]) & 0xFFFFFFFF
    primary = protect_crc(byte_sum, PROTECT2_SECRET, model)
    protect2 = protect_crc2(primary, PROTECT2_SECRET, model)
    check("primary checksum", primary == u32le(d, FW + 0x34),
          f"computed {primary:#010x} / stored {u32le(d, FW + 0x34):#010x}")
    check("protect2 checksum", protect2 == u32le(d, FW + 0x14),
          f"computed {protect2:#010x} / stored {u32le(d, FW + 0x14):#010x}")

    desc_len = u32le(d, FW + 0x40)
    desc_sum = sum(d[FW + 0x48:FW + 0x48 + desc_len]) & 0xFFFFFFFF
    check("kernel descriptor checksum", desc_sum == u32le(d, FW + 0x44),
          f"{desc_sum:#010x} vs {u32le(d, FW + 0x44):#010x}")

    check("cr6b signature", d[FW + 0x48:FW + 0x4C] == b"cr6b")
    start_addr = int.from_bytes(d[FW + 0x4C:FW + 0x50], "big")
    burn_addr = int.from_bytes(d[FW + 0x50:FW + 0x54], "big")
    cr6b_len = int.from_bytes(d[FW + 0x54:FW + 0x58], "big")
    check("cr6b startAddr", start_addr == 0x80A00000, f"{start_addr:#x}")
    check("cr6b burnAddr", burn_addr == FW, f"{burn_addr:#x}")
    check("cr6b len == desc_len-0x10", cr6b_len == desc_len - 0x10, f"{cr6b_len:#x}")
    check("cr6b payload <= file", FW + 0x58 + cr6b_len <= len(d))

    first = d[LOADER_OFF:LOADER_OFF + 4]
    check("entry first word is not fill", first not in (b"\xff\xff\xff\xff", b"\x00\x00\x00\x00"),
          first.hex())

    kernel_end = desc_len - 0x10
    hits = find_lzma_headers(d, LOADER_OFF, LOADER_OFF + kernel_end)
    check("LZMA kernel header (exactly 1 in kernel region)", len(hits) == 1,
          ", ".join(f"{off:#x} usize={usize:#x}" for off, usize in hits) or "none")

    check("sysparam magic", d[0x1FC00:0x1FC08] == b"BTMAGIN\x00")
    check("sysparam product name", d[0x1FC08:0x1FC10] == EXPECT_MODEL)
    check("sysparam '1.0'", d[0x1FC28:0x1FC30] == b"1.0\x00\x00\x00\x00\x00")
    const_model = u32(MODEL_CONST_BASE + sum(EXPECT_MODEL))
    actual_model_const = u32le(d, 0x1FC40)
    check("sysparam model const (0x1FC40)", actual_model_const == const_model,
          f"{actual_model_const:#010x} (expected {const_model:#010x})")
    check("sysparam protect seed", u32le(d, 0x1FC54) == PROTECT2_SECRET)
    check("sysparam recovery IP", d[0x1FC58:0x1FC5C] == bytes.fromhex("c0a80001"))

    check("squashfs magic @0x300000", d[ROOTFS_OFF:ROOTFS_OFF + 4] == b"hsqs")
    sb_bytes = int.from_bytes(d[ROOTFS_OFF + 0x28:ROOTFS_OFF + 0x30], "little")
    check("squashfs bytes_used <= partition (with JFFS2 room)",
          ROOTFS_OFF + sb_bytes <= IMAGE_SIZE - ERASE_SIZE, f"{sb_bytes:#x}")
    return 0


def verify_metadata(d: bytes) -> None:
    # append-metadata emits an 8-byte header, JSON and a big-endian fwtool trailer.
    size = len(d) - SYSUPGRADE_SIZE
    if size < 24:
        check("fwtool metadata length", False, f"{size} bytes")
        return
    magic, crc, kind, length = struct.unpack_from(">4sIII", d, len(d) - 16)
    check("fwtool magic and INFO type", magic == b"FWx0" and kind == 0x01000000)
    check("fwtool metadata length", length == size)
    check("fwtool CRC32", zlib.crc32(memoryview(d)[:-16]) ^ 0xFFFFFFFF == crc)
    check("fwtool metadata header", d[SYSUPGRADE_SIZE:SYSUPGRADE_SIZE + 8] == bytes(8))
    try:
        info = json.loads(d[SYSUPGRADE_SIZE + 8:-16].decode("utf-8"))
    except (ValueError, RecursionError):
        check("fwtool metadata JSON", False)
        return
    devices = info.get("supported_devices") if isinstance(info, dict) else None
    check("fwtool supported_devices", isinstance(devices, list) and "iptime,a604mu" in devices)


def verify_sysupgrade(d: bytes) -> int:
    check("minimum size (0x780000 + fwtool metadata)", len(d) > SYSUPGRADE_SIZE, f"{len(d)} bytes")
    if len(d) <= SYSUPGRADE_SIZE:
        return 1

    verify_metadata(d)
    check("model field @0x0", d[0:8] == EXPECT_MODEL, repr(d[0:8]))
    check("protect2 magic @0x10", u32le(d, 0x10) == PROTECT2_MAGIC, f"{u32le(d, 0x10):#010x}")
    check("kernel marker @0x38", d[0x38:0x40] == b"kernel\x00\x00")

    # Same checksums as the factory image, at base 0x0 (the first 0x40000
    # bytes were stripped by dd skip=4). Without these, a corrupted kernel
    # payload passes on magic bytes alone.
    model = d[0:8]
    check("rootfs field @0x2C (flash-absolute)", u32le(d, 0x2C) == ROOTFS_OFF,
          f"{u32le(d, 0x2C):#x}")
    check_len = u32le(d, 0x30)
    payload_end = 0x38 + check_len
    check("checksum range <= file", payload_end <= len(d), f"{payload_end:#x}")
    if payload_end <= len(d):
        byte_sum = sum(d[0x38:payload_end]) & 0xFFFFFFFF
        primary = protect_crc(byte_sum, PROTECT2_SECRET, model)
        protect2 = protect_crc2(primary, PROTECT2_SECRET, model)
        check("primary checksum", primary == u32le(d, 0x34),
              f"computed {primary:#010x} / stored {u32le(d, 0x34):#010x}")
        check("protect2 checksum", protect2 == u32le(d, 0x14),
              f"computed {protect2:#010x} / stored {u32le(d, 0x14):#010x}")

    desc_len = u32le(d, 0x40)
    if desc_len >= 0x10:
        desc_sum = sum(d[0x48:0x48 + desc_len]) & 0xFFFFFFFF
        check("kernel descriptor checksum", desc_sum == u32le(d, 0x44),
              f"{desc_sum:#010x} vs {u32le(d, 0x44):#010x}")
        check("cr6b signature", d[0x48:0x4C] == b"cr6b")
        check("cr6b startAddr", int.from_bytes(d[0x4C:0x50], "big") == 0x80A00000,
              f"{int.from_bytes(d[0x4C:0x50], 'big'):#x}")
        check("cr6b burnAddr", int.from_bytes(d[0x50:0x54], "big") == FW,
              f"{int.from_bytes(d[0x50:0x54], 'big'):#x}")
        check("cr6b len == desc_len-0x10",
              int.from_bytes(d[0x54:0x58], "big") == desc_len - 0x10)
        check("cr6b payload <= file", 0x58 + desc_len - 0x10 <= len(d))
        hits = find_lzma_headers(d, 0x58, 0x58 + desc_len - 0x10)
        check("LZMA kernel header (exactly 1 in kernel region)", len(hits) == 1,
              ", ".join(f"{off:#x} usize={usize:#x}" for off, usize in hits) or "none")
    else:
        check("kernel descriptor length >= 0x10", False, f"{desc_len:#x}")
    check("squashfs magic @0x2C0000",
          d[SYSUPGRADE_ROOTFS_OFF:SYSUPGRADE_ROOTFS_OFF + 4] == b"hsqs")

    sb_bytes = int.from_bytes(
        d[SYSUPGRADE_ROOTFS_OFF + 0x28:SYSUPGRADE_ROOTFS_OFF + 0x30], "little"
    )
    backup_off = ((sb_bytes + ERASE_SIZE - 1) // ERASE_SIZE) * ERASE_SIZE
    check("squashfs + JFFS2 room <= 0x4C0000",
          backup_off < (SYSUPGRADE_SIZE - SYSUPGRADE_ROOTFS_OFF),
          f"squashfs={sb_bytes:#x}, free={(SYSUPGRADE_SIZE - SYSUPGRADE_ROOTFS_OFF - backup_off) // 1024} KiB")
    marker = d[SYSUPGRADE_ROOTFS_OFF + backup_off:SYSUPGRADE_ROOTFS_OFF + backup_off + 4]
    check("deadc0de backup marker", marker == b"\xde\xad\xc0\xde", marker.hex())
    return 0


def main() -> int:
    args = sys.argv[1:]
    is_sysupgrade = False
    if args and args[0] == "--sysupgrade":
        is_sysupgrade = True
        args = args[1:]
    if len(args) != 1:
        print("Usage: verify_factory_image.py [--sysupgrade] <image.bin>")
        return 2

    path = Path(args[0])
    d = path.read_bytes()
    early = verify_sysupgrade(d) if is_sysupgrade else verify_factory(d)

    print(f"Check ({'sysupgrade' if is_sysupgrade else 'factory'}): {path}")
    print(f"sha256: {hashlib.sha256(d).hexdigest()}")
    for line in oks:
        print(f"  PASS  {line}")
    for line in fails:
        print(f"  FAIL  {line}")
    print(f"\nResult: {len(oks)} passed / {len(fails)} failed")
    return 1 if (early or fails) else 0


if __name__ == "__main__":
    raise SystemExit(main())
