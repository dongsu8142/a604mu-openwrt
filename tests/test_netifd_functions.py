#!/usr/bin/env python3
"""Test the pure shell helpers in the netifd rtl8192cd handler.

The handler sources OpenWrt libraries that do not exist on a host, so this
extracts only the pure functions (htmode/band/rates/ack-timeout/MAC helpers)
and runs them with sh.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / (
    "files/target/linux/rtl819x/base-files/lib/netifd/wireless/rtl8192cd.sh"
)


def extracted_functions() -> str:
    text = SCRIPT.read_text()
    start = text.index("# htmode ->")
    end = text.index("# Write MIB fields")
    return text[start:end]


def run_sh(body: str) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        funcs = Path(tmp) / "funcs.sh"
        funcs.write_text(extracted_functions())
        result = subprocess.run(
            ["sh", "-c", f'. "{funcs}"\n{body}'],
            capture_output=True, text=True, check=True,
        )
        return result.stdout.strip()


class NetifdFunctionsTest(unittest.TestCase):
    def test_htmode_and_band(self):
        out = run_sh(
            'rtl_parse_htmode VHT80; echo "$ht_bit $vht_bit $use40m $choffset"; '
            'rtl_band_mask a; rtl_parse_htmode HT40+; echo "$use40m $choffset"; '
            'rtl_band_mask g'
        )
        self.assertEqual(out.splitlines(), ["8 64 2 0", "76", "1 2", "11"])

    def test_regdomain(self):
        out = run_sh('rtl_regdomain KR; rtl_regdomain JP; rtl_regdomain XX')
        self.assertEqual(out.splitlines(), ["19", "6", "12"])

    def test_rates(self):
        out = run_sh('rtl_rates b 0 1; rtl_rates a 2 1; rtl_rates g 0 1; rtl_rates g 1 0')
        self.assertEqual(out.splitlines(), ["15 15", "4032 320", "4095 15", "4080 336"])

    def test_very_high_density_excludes_low_rates(self):
        self.assertEqual(run_sh('rtl_rates g 3 1; rtl_rates g 3 0; rtl_rates g 2 1'),
                         '3840 256\n3840 256\n4040 8')

    def test_ack_timeout(self):
        # 100 m -> clamped to 64 us default; 10000 m -> 93 us; auto/empty -> 0.
        out = run_sh('rtl_ack_timeout 100; rtl_ack_timeout 10000; rtl_ack_timeout auto; rtl_ack_timeout ""')
        self.assertEqual(out.splitlines(), ["64", "93", "0", "0"])

    def test_psk_and_pmf(self):
        # PSK: 8-63 chars ok, 64 hex ok, 64 non-hex / 7 / 65 rejected.
        out = run_sh(
            'rtl_psk_ok 12345678 && echo ok1; '
            'rtl_psk_ok 1234567 || echo bad1; '
            'rtl_psk_ok 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef && echo ok64; '
            'rtl_psk_ok 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdeg || echo bad64; '
            'rtl_pmf_mode 2 psk 2; rtl_pmf_mode 1 psk 2; '
            'rtl_pmf_mode 2 psk 1 || echo pmf-fail; rtl_pmf_mode 2 none 2 || echo pmf-fail2; '
            'rtl_pmf_mode 0 psk 2'
        )
        self.assertEqual(
            out.splitlines(),
            ["ok1", "bad1", "ok64", "bad64", "2", "1", "pmf-fail", "pmf-fail2", "0"],
        )

    def test_vif_fail_sets_flag(self):
        text = SCRIPT.read_text()
        func = text[text.index("rtl_vif_fail() {"):text.index("rtl_setup_vif() {")]
        with tempfile.TemporaryDirectory() as tmp:
            funcs = Path(tmp) / "funcs.sh"
            funcs.write_text(
                "wireless_setup_vif_failed() { :; }\n" + func
            )
            result = subprocess.run(
                ["sh", "-c",
                 f'. "{funcs}"\nvif_idx=0; rtl_setup_failed=0; '
                 "rtl_vif_fail INVALID_WPA_PSK; echo \"$rtl_setup_failed $vif_idx\""],
                capture_output=True, text=True, check=True,
            )
        self.assertEqual(result.stdout.strip(), "1 1")

    def test_wep_and_tkip_only_rejected(self):
        text = SCRIPT.read_text()
        self.assertNotIn("\n\t\twep)", text)
        self.assertNotIn("wepkey", text)
        self.assertIn("*TKIP*)                  rtl_vif_fail UNSUPPORTED_ENCRYPTION; return 1", text)

    def test_acl_overflow_fails(self):
        text = SCRIPT.read_text()
        func = text[text.index("rtl_apply_acl() {"):text.index("rtl_vif_fail() {")]
        maclist = " ".join(f"00:00:00:00:{i // 256:02x}:{i % 256:02x}" for i in range(129))
        with tempfile.TemporaryDirectory() as tmp:
            funcs = Path(tmp) / "funcs.sh"
            funcs.write_text(
                "rtl_apply_mib() { echo \"mib $2\"; }\n" + func
            )
            result = subprocess.run(
                ["sh", "-c",
                 f'. "{funcs}"\nmaclist="{maclist}"\n'
                 "rtl_apply_acl wlan0 deny || echo failed"],
                capture_output=True, text=True, check=True,
            )
        lines = result.stdout.splitlines()
        self.assertEqual(lines.count("mib aclnum=0"), 1)
        self.assertEqual(sum(1 for line in lines if line.startswith("mib acladdr=")), 128)
        self.assertEqual(lines[-1], "failed")

    def test_derived_and_vif_mac(self):
        out = run_sh(
            'rtl_derived_mac 00:e0:4c:81:86:86 1; rtl_derived_mac bad 1 || echo fail; '
            'rtl_vif_ifname wlan0 0; rtl_vif_ifname wlan0 2'
        )
        self.assertEqual(
            out.splitlines(),
            ["02:e0:4c:81:96:86", "fail", "wlan0", "wlan0-va1"],
        )


if __name__ == "__main__":
    unittest.main()
