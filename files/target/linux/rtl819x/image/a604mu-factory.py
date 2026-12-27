#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build an ipTIME A604MU factory firmware wrapper.

Wraps the OpenWrt loader/kernel/rootfs layout with the ipTIME A604MU header
fields and protect_crc/protect_crc2 checksums (PRODUCT="a604mu",
VERSION="16.019", sysparam word 0x015419f7). No stock firmware bytes are used.
"""

from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path


FW_OFFSET = 0x40000
HEADER_LEN = 0x38
CR6B_OFFSET = FW_OFFSET + 0x48
CR6B_HEADER_LEN = 0x10
# The boot code copies the cr6b payload to cr6b.startAddr and jumps to it, so
# the first byte after the 16-byte cr6b header is the first instruction the CPU
# executes. The loader must start exactly here: any padding left in front of it
# is executed as code (0xff fill decodes to a reserved instruction, which the
# stock boot code reports as "Undefined Exception happen.").
LOADER_OFFSET = CR6B_OFFSET + CR6B_HEADER_LEN
ROOTFS_FILE_OFFSET = 0x300000
DTS_ROOTFS_PARTITION_OFFSET = 0x300000
ERASEBLOCK_SIZE = 0x10000
IMAGE_SIZE = 0x7C0000
FLASH_SIZE = 0x800000

PROTECT2_MAGIC = 0x9A8F998B
PROTECT2_SECRET = 0x128A8392
PRODUCT = b"a604mu\x00\x00"
VERSION = b"16.019\x00\x00"
KERNEL_MARKER = b"kernel\x00\x00"
SYSPARAM_MAGIC = b"BTMAGIN\x00"
SYSPARAM_CONSTANTS_OFFSET = 0x1FC38
# The sysparam constant word at 0x1FC40 observed in stock ipTIME RTL8197F
# images equals 0x0154181A + sum(model field bytes). Verified against both
# stock a604mu_ml_16_018.bin (0x015419f7) and a2004m_ml_16_018.bin
# (0x015419ae); the two differ by exactly the model-byte-sum difference.
SYSPARAM_MODEL_CONST_BASE = 0x0154181A
SYSPARAM_CONSTANTS = bytes.fromhex(
    "00089f00"
    "ffff0000"
    "00000000"  # replaced below with SYSPARAM_MODEL_CONST_BASE + sum(PRODUCT)
    "00000200"
    "00000000"
    "00000001"
    "00000000"
    "92838a12"
    "c0a80001"
)
SYSPARAM_PROTECT_SEED_OFFSET = 0x1FC54


def u32(value: int) -> int:
    return value & 0xFFFFFFFF


def u32le(data: bytes | bytearray, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 4], "little")


def u64le(data: bytes | bytearray, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 8], "little")


def u32be(data: bytes | bytearray, offset: int) -> int:
    return int.from_bytes(data[offset : offset + 4], "big")


def putle(data: bytearray, offset: int, value: int) -> None:
    struct.pack_into("<I", data, offset, u32(value))


def putbe(data: bytearray, offset: int, value: int) -> None:
    struct.pack_into(">I", data, offset, u32(value))


def sysparam_constants(product: bytes = PRODUCT) -> bytes:
    consts = bytearray(SYSPARAM_CONSTANTS)
    struct.pack_into("<I", consts, 8, u32(SYSPARAM_MODEL_CONST_BASE + sum(product)))
    return bytes(consts)


def protect_crc_candidate(base_sum: int, secret: int, model_raw: bytes) -> int:
    model_len = len(model_raw.split(b"\x00", 1)[0])
    return u32(u32(model_len * secret) + u32(~base_sum)) ^ base_sum


def protect_crc2_candidate(base_sum: int, secret: int, model_raw: bytes) -> int:
    model = model_raw.split(b"\x00", 1)[0]
    model_len = len(model)
    value = protect_crc_candidate(base_sum, secret, model_raw)
    for byte in model:
        value = u32(value + byte * model_len)
    return value


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def align_up(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def split_input(input_data: bytes) -> tuple[bytes, bytes, int, int]:
    hsqs = input_data.find(b"hsqs")
    if hsqs < 0:
        raise ValueError("input does not contain SquashFS magic")

    if hsqs != 0x2C0000:
        raise ValueError(f"expected OpenWrt rootfs at 0x2c0000, got 0x{hsqs:x}")
    rootfs_file_offset = ROOTFS_FILE_OFFSET
    kernel_end = max(i for i, byte in enumerate(input_data[:hsqs]) if byte) + 1
    kernel = input_data[:kernel_end]
    rootfs = input_data[hsqs:]
    return kernel, rootfs, rootfs_file_offset, kernel_end


def build_image(input_data: bytes) -> tuple[bytes, list[tuple[str, bool, str]]]:
    kernel, rootfs, rootfs_file_offset, kernel_end = split_input(input_data)

    output_size = IMAGE_SIZE
    rootfs_end = rootfs_file_offset + len(rootfs)
    if rootfs_end > FLASH_SIZE:
        raise ValueError(f"factory wrapper exceeds 8MB flash: 0x{rootfs_end:x}")
    if rootfs_end - FW_OFFSET > IMAGE_SIZE:
        raise ValueError(f"factory payload exceeds image size: 0x{rootfs_end - FW_OFFSET:x}")
    if LOADER_OFFSET + len(kernel) > rootfs_file_offset:
        raise ValueError(
            "loader-wrapped kernel overlaps rootfs: "
            f"end=0x{LOADER_OFFSET + len(kernel):x} rootfs=0x{rootfs_file_offset:x}"
        )
    if rootfs[:4] != b"hsqs" or len(rootfs) < 0x30:
        raise ValueError("rootfs does not contain a complete SquashFS superblock")
    squashfs_bytes_used = u64le(rootfs, 0x28)
    if squashfs_bytes_used > len(rootfs):
        raise ValueError(
            "SquashFS bytes_used exceeds rootfs input: "
            f"0x{squashfs_bytes_used:x} > 0x{len(rootfs):x}"
        )
    # padffs2 pads the input with 0xff and appends a 4-byte JFFS2 end marker
    # (de ad c0 de); only the real SquashFS bytes belong in the factory image,
    # otherwise the marker pushes rootfs_end past the 0x7c0000 upload limit.
    rootfs = rootfs[:squashfs_bytes_used]
    rootfs_end = rootfs_file_offset + len(rootfs)
    immutable_end = align_up(
        rootfs_file_offset + squashfs_bytes_used, ERASEBLOCK_SIZE
    )
    if immutable_end > output_size:
        raise ValueError(
            f"immutable payload exceeds image size: 0x{immutable_end:x}"
        )

    # The stock web UI compares the complete upload size against the 0x7c0000
    # firmware-partition limit before firmware.cgi runs. Keep the 0x40000-byte
    # stock prefix in that limit and pad the writable remainder with 0xff.
    image = bytearray(b"\xff" * output_size)
    image[0x1FC00 : 0x1FC08] = SYSPARAM_MAGIC
    image[0x1FC08 : 0x1FC10] = PRODUCT
    image[0x1FC28 : 0x1FC30] = b"1.0\x00\x00\x00\x00\x00"
    image[
        SYSPARAM_CONSTANTS_OFFSET : SYSPARAM_CONSTANTS_OFFSET + len(SYSPARAM_CONSTANTS)
    ] = sysparam_constants()

    image[FW_OFFSET : FW_OFFSET + 8] = PRODUCT
    image[FW_OFFSET + 8 : FW_OFFSET + 16] = VERSION
    putle(image, FW_OFFSET + 0x10, PROTECT2_MAGIC)
    putle(image, FW_OFFSET + 0x14, 0)
    # Stock images carry the literal bytes "te" + zero padding in the header
    # gap at 0x40018..0x4002B (20 bytes total; verified on stock a604mu and
    # a2004m 16.018 images).
    image[FW_OFFSET + 0x18 : FW_OFFSET + 0x2C] = b"te" + b"\x00" * 18
    putle(image, FW_OFFSET + 0x2C, rootfs_file_offset)
    putle(image, FW_OFFSET + 0x30, immutable_end - (FW_OFFSET + HEADER_LEN))
    putle(image, FW_OFFSET + 0x34, 0)
    image[FW_OFFSET + 0x38 : FW_OFFSET + 0x40] = KERNEL_MARKER
    image[FW_OFFSET + 0x48 : FW_OFFSET + 0x4C] = b"cr6b"
    putbe(image, FW_OFFSET + 0x4C, 0x80A00000)
    putbe(image, FW_OFFSET + 0x50, FW_OFFSET)

    image[LOADER_OFFSET : LOADER_OFFSET + len(kernel)] = kernel
    image[rootfs_file_offset:rootfs_end] = rootfs

    # Mark the writable config-backup region that follows the SquashFS with the
    # same deadcode marker the stock firmware / padffs2 layout uses, so the
    # on-device sysupgrade check can find it. It belongs at the erase-block
    # aligned end of the SquashFS (== immutable_end), i.e. just past the
    # checksummed payload, so the runtime-rewritten bytes stay out of the
    # checksum. padffs2's own marker cannot be reused: it aligns to 256k while
    # the layout (and the verifier) expect the 64k erase-block boundary.
    backup_marker_off = align_up(rootfs_end, ERASEBLOCK_SIZE)
    if backup_marker_off + 4 <= output_size:
        image[backup_marker_off : backup_marker_off + 4] = b"\xde\xad\xc0\xde"

    cr6b_offset = CR6B_OFFSET
    descriptor_len = LOADER_OFFSET + len(kernel) - cr6b_offset
    putle(image, FW_OFFSET + 0x40, descriptor_len)
    putbe(image, FW_OFFSET + 0x54, descriptor_len - 0x10)
    kernel_sum = sum(image[cr6b_offset : cr6b_offset + descriptor_len]) & 0xFFFFFFFF
    putle(image, FW_OFFSET + 0x44, kernel_sum)

    payload_start = FW_OFFSET + HEADER_LEN
    payload_end = immutable_end
    byte_sum = sum(image[payload_start:payload_end]) & 0xFFFFFFFF
    primary = protect_crc_candidate(byte_sum, PROTECT2_SECRET, image[FW_OFFSET : FW_OFFSET + 8])
    protect2 = protect_crc2_candidate(primary, PROTECT2_SECRET, image[FW_OFFSET : FW_OFFSET + 8])
    putle(image, FW_OFFSET + 0x34, primary)
    putle(image, FW_OFFSET + 0x14, protect2)

    checks = self_check(image, input_data, kernel_end, rootfs_file_offset)
    return bytes(image), checks


def self_check(
    image: bytearray,
    input_data: bytes,
    kernel_end: int,
    rootfs_file_offset: int,
) -> list[tuple[str, bool, str]]:
    checks: list[tuple[str, bool, str]] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, ok, detail))

    check_len = u32le(image, FW_OFFSET + 0x30)
    payload_start = FW_OFFSET + HEADER_LEN
    payload_end = payload_start + check_len
    squashfs_bytes_used = u64le(image, rootfs_file_offset + 0x28)
    immutable_end = align_up(
        rootfs_file_offset + squashfs_bytes_used, ERASEBLOCK_SIZE
    )
    descriptor_len = u32le(image, FW_OFFSET + 0x40)
    cr6b_offset = FW_OFFSET + 0x48
    kernel_sum = sum(image[cr6b_offset : cr6b_offset + descriptor_len]) & 0xFFFFFFFF
    byte_sum = sum(image[payload_start:payload_end]) & 0xFFFFFFFF
    primary = protect_crc_candidate(byte_sum, PROTECT2_SECRET, image[FW_OFFSET : FW_OFFSET + 8])
    protect2 = protect_crc2_candidate(primary, PROTECT2_SECRET, image[FW_OFFSET : FW_OFFSET + 8])

    add("sysparam_magic", image[0x1FC00 : 0x1FC08] == SYSPARAM_MAGIC)
    add("sysparam_product", image[0x1FC08 : 0x1FC10] == PRODUCT)
    add(
        "sysparam_constants",
        image[
            SYSPARAM_CONSTANTS_OFFSET : SYSPARAM_CONSTANTS_OFFSET + len(SYSPARAM_CONSTANTS)
        ]
        == sysparam_constants(),
    )
    add(
        "sysparam_protect_seed",
        u32le(image, SYSPARAM_PROTECT_SEED_OFFSET) == PROTECT2_SECRET,
        f"0x{u32le(image, SYSPARAM_PROTECT_SEED_OFFSET):08x}",
    )
    add("product", image[FW_OFFSET : FW_OFFSET + 8] == PRODUCT)
    add("protect2_magic", u32le(image, FW_OFFSET + 0x10) == PROTECT2_MAGIC)
    add(
        "rootfs_field", u32le(image, FW_OFFSET + 0x2C) == rootfs_file_offset
    )
    add(
        "checksum_boundary",
        payload_end == immutable_end,
        f"checksum_end=0x{payload_end:x} immutable_end=0x{immutable_end:x}",
    )
    add(
        "writable_overlay_excluded",
        payload_end < len(image),
        f"checksum_end=0x{payload_end:x} image_end=0x{len(image):x}",
    )
    add("kernel_marker", image[FW_OFFSET + 0x38 : FW_OFFSET + 0x40] == KERNEL_MARKER)
    add("cr6b", image[FW_OFFSET + 0x48 : FW_OFFSET + 0x4C] == b"cr6b")
    add("loader_start", image[LOADER_OFFSET : LOADER_OFFSET + 16] == input_data[:16])

    # Entry contract: the CPU begins executing at the first byte of the cr6b
    # payload, so the loader must sit there with no padding in front of it.
    entry_offset = CR6B_OFFSET + CR6B_HEADER_LEN
    add(
        "loader_at_cr6b_payload",
        LOADER_OFFSET == entry_offset,
        f"loader=0x{LOADER_OFFSET:x} entry=0x{entry_offset:x}",
    )
    add(
        "entry_is_not_fill",
        image[entry_offset : entry_offset + 4] not in (b"\xff\xff\xff\xff", b"\x00\x00\x00\x00"),
        f"first_word={image[entry_offset:entry_offset + 4].hex()}",
    )
    add(
        "cr6b_payload_covers_loader",
        u32be(image, FW_OFFSET + 0x54) == kernel_end,
        f"cr6b_len=0x{u32be(image, FW_OFFSET + 0x54):x} loader_len=0x{kernel_end:x}",
    )
    add("kernel_checksum", u32le(image, FW_OFFSET + 0x44) == kernel_sum, f"0x{kernel_sum:08x}")
    add("total_checksum", u32le(image, FW_OFFSET + 0x34) == primary, f"0x{primary:08x}")
    add("protect2_checksum", u32le(image, FW_OFFSET + 0x14) == protect2, f"0x{protect2:08x}")
    add("hsqs_offset", image.find(b"hsqs") == rootfs_file_offset, f"0x{image.find(b'hsqs'):x}")
    add("kernel_rootfs_gap", LOADER_OFFSET + kernel_end <= rootfs_file_offset)
    add(
        "rootfs_eraseblock_aligned",
        rootfs_file_offset % ERASEBLOCK_SIZE == 0,
        f"0x{rootfs_file_offset:x} % 0x{ERASEBLOCK_SIZE:x}",
    )
    add(
        "dts_rootfs_match",
        rootfs_file_offset == DTS_ROOTFS_PARTITION_OFFSET,
        f"dts=0x{DTS_ROOTFS_PARTITION_OFFSET:x}",
    )
    add("image_size", len(image) - FW_OFFSET <= IMAGE_SIZE, f"0x{len(image) - FW_OFFSET:x}")
    add("web_upload_size", len(image) <= IMAGE_SIZE, f"0x{len(image):x} <= 0x{IMAGE_SIZE:x}")
    add("flash_size", len(image) <= FLASH_SIZE, f"0x{len(image):x}")
    add(
        "writable_flash_range",
        FW_OFFSET <= rootfs_file_offset and len(image) <= FLASH_SIZE,
        f"body=0x{FW_OFFSET:x}..0x{len(image):x} writable=0x{FW_OFFSET:x}..0x{FLASH_SIZE:x}",
    )
    return checks


def write_report(path: Path, output: bytes, checks: list[tuple[str, bool, str]]) -> None:
    lines = [
        "A604MU factory wrapper self-check",
        "Offline arithmetic/structure check; on-device flashing is at your own risk.",
        f"file_size=0x{len(output):x} ({len(output)})",
        f"sha256={sha256(output)}",
        f"product={output[FW_OFFSET:FW_OFFSET + 8]!r}",
        f"protect2=0x{u32le(output, FW_OFFSET + 0x10):08x}",
        f"rootfs_field=0x{u32le(output, FW_OFFSET + 0x2C):x}",
        "rootfs_coordinates:",
        f"  factory_file_offset=0x{output.find(b'hsqs'):x}",
        f"  flash_offset=0x{output.find(b'hsqs'):x}",
        f"  image_fw_relative_offset=0x{output.find(b'hsqs') - FW_OFFSET:x}",
        f"  image_body_relative_offset=0x{output.find(b'hsqs') - (FW_OFFSET + HEADER_LEN):x}",
        f"  header_rootfs_field=0x{u32le(output, FW_OFFSET + 0x2C):x} (flash-absolute file offset)",
        f"  dts_rootfs_partition_offset=0x{DTS_ROOTFS_PARTITION_OFFSET:x}",
        f"check_len=0x{u32le(output, FW_OFFSET + 0x30):x}",
        f"checksum_end=0x{FW_OFFSET + HEADER_LEN + u32le(output, FW_OFFSET + 0x30):x}",
        f"total_checksum=0x{u32le(output, FW_OFFSET + 0x34):08x}",
        f"kernel_len=0x{u32le(output, FW_OFFSET + 0x40):x}",
        f"kernel_checksum=0x{u32le(output, FW_OFFSET + 0x44):08x}",
        f"load=0x{u32be(output, FW_OFFSET + 0x4C):08x}",
        f"flash_offset=0x{u32be(output, FW_OFFSET + 0x50):08x}",
        f"cr6b_size=0x{u32be(output, FW_OFFSET + 0x54):x}",
        f"hsqs_offset=0x{output.find(b'hsqs'):x}",
        f"loader_area_first_16={output[LOADER_OFFSET:LOADER_OFFSET + 16].hex(' ')}",
        "checks:",
    ]
    for name, ok, detail in checks:
        lines.append(f"  {name}: {'PASS' if ok else 'FAIL'} {detail}")
    lines.append(
        "overall: "
        + ("PASS" if all(ok for _, ok, _ in checks) else "FAIL")
        + " (offline arithmetic only)"
    )
    path.write_text("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()

    input_data = args.input.read_bytes()
    output, checks = build_image(input_data)
    if not all(ok for _, ok, _ in checks):
        write_report(args.report, output, checks)
        for name, ok, detail in checks:
            if not ok:
                print(f"self-check failed: {name} {detail}")
        return 1

    args.output.write_bytes(output)
    write_report(args.report, output, checks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
