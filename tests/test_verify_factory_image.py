#!/usr/bin/env python3
"""Sysupgrade verifier must reject payload tampering, not just bad magic."""
import importlib.util
import struct
import unittest
import zlib
from pathlib import Path

PORT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VERIFY = load("verify_factory_image", PORT / "tools/verify_factory_image.py")
FACTORY = load("a604mu_factory", PORT / "files/target/linux/rtl819x/image/a604mu-factory.py")


def make_sysupgrade():
    d = bytearray(b"\xff" * VERIFY.SYSUPGRADE_SIZE)
    d[0:8] = FACTORY.PRODUCT
    VERIFY._factory.putle(d, 0x10, FACTORY.PROTECT2_MAGIC)
    VERIFY._factory.putle(d, 0x2C, FACTORY.ROOTFS_FILE_OFFSET)
    VERIFY._factory.putle(d, 0x30, 0x1000)  # check_len; payload_end = 0x1038
    d[0x38:0x40] = FACTORY.KERNEL_MARKER
    # Kernel descriptor: desc_len 0x20, LZMA header at 0x58.
    VERIFY._factory.putle(d, 0x40, 0x20)
    d[0x48:0x4C] = b"cr6b"
    VERIFY._factory.putbe(d, 0x4C, 0x80A00000)
    VERIFY._factory.putbe(d, 0x50, FACTORY.FW_OFFSET)
    VERIFY._factory.putbe(d, 0x54, 0x10)
    d[0x58:0x5D] = b"\x5d\x00\x00\x80\x00"
    struct.pack_into("<Q", d, 0x5D, 0x500000)
    VERIFY._factory.putle(d, 0x44, sum(d[0x48:0x68]) & 0xFFFFFFFF)
    # SquashFS at 0x2C0000 with a 0x1000-byte superblock, backup marker aligned.
    d[VERIFY.SYSUPGRADE_ROOTFS_OFF:VERIFY.SYSUPGRADE_ROOTFS_OFF + 4] = b"hsqs"
    struct.pack_into("<Q", d, VERIFY.SYSUPGRADE_ROOTFS_OFF + 0x28, 0x1000)
    marker = VERIFY.SYSUPGRADE_ROOTFS_OFF + 0x10000
    d[marker:marker + 4] = b"\xde\xad\xc0\xde"
    # Checksums over the payload, like the real generator.
    byte_sum = sum(d[0x38:0x38 + 0x1000]) & 0xFFFFFFFF
    primary = FACTORY.protect_crc_candidate(byte_sum, FACTORY.PROTECT2_SECRET, bytes(d[0:8]))
    protect2 = FACTORY.protect_crc2_candidate(primary, FACTORY.PROTECT2_SECRET, bytes(d[0:8]))
    VERIFY._factory.putle(d, 0x34, primary)
    VERIFY._factory.putle(d, 0x14, protect2)
    return append_info(bytes(d), b'{"supported_devices":["iptime,a604mu"]}')


def append_info(payload, info):
    body = payload + bytes(8) + info
    crc = zlib.crc32(body) ^ 0xffffffff
    return body + struct.pack(">4sIB3xI", b"FWx0", crc, 1, len(info) + 24)


class VerifySysupgradeTest(unittest.TestCase):
    def run_verify(self, d):
        VERIFY.fails.clear()
        VERIFY.oks.clear()
        rc = VERIFY.verify_sysupgrade(d)
        return rc, list(VERIFY.fails)

    def test_valid_sysupgrade_passes(self):
        rc, fails = self.run_verify(make_sysupgrade())
        self.assertEqual(rc, 0, fails)
        self.assertEqual(fails, [])

    def test_metadata_damage(self):
        image = make_sysupgrade()
        payload = image[:VERIFY.SYSUPGRADE_SIZE]
        for bad in (image[:-12], payload + b"iptime,a604mu",
                    append_info(payload, b"iptime,a604mu"),
                    append_info(payload, b'{"supported_devices":"iptime,a604mu"}'),
                    append_info(payload, b'{"supported_devices":["other"],"board":"iptime,a604mu"}')):
            self.assertTrue(self.run_verify(bad)[1])
        for offset in (-16, -12, -8, -1, VERIFY.SYSUPGRADE_SIZE):
            bad = bytearray(image)
            bad[offset] ^= 1
            self.assertTrue(self.run_verify(bytes(bad))[1], offset)

    def test_payload_tamper_rejected(self):
        bad = bytearray(make_sysupgrade())
        bad[0x100] ^= 0xFF  # inside the checksummed payload, no magic touched
        # (protect_crc is coarse for +/-1 byte-sum deltas, so use a large one)
        _, fails = self.run_verify(bytes(bad))
        self.assertTrue(any("checksum" in f for f in fails), fails)


if __name__ == "__main__":
    unittest.main()
