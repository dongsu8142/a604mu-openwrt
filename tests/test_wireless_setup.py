"""Run the netifd setup flow with simulated radios and OpenWrt helpers."""
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / (
    "files/target/linux/rtl819x/base-files/lib/netifd/wireless/rtl8192cd.sh"
)

STUBS = """
json_select() { :; }
json_get_vars() { cell_density="$density"; legacy_rates="$legacy"; }
json_get_var() {
    case "$2" in
        channel) raw_channel="$requested" ;;
    esac
}
ifconfig() { :; }
wireless_setup_vif_failed() { echo "vif $1"; }
wireless_setup_failed() { echo "failed $1"; }
wireless_set_up() { echo up; }
logger() { echo "$3"; }
rtl_apply_mib() { [ "$2" != amsdu=0 ] || [ "$amsdu" = ok ]; }
for_each_interface() {
    case "$1:$modes" in
        ap:sta|sta*:ap) return 0 ;;
        *) "$2" ;;
    esac
}
rtl_setup_vif() {
    echo "ap $vif_idx channel $channel"
    [ -z "$details" ] || echo "$hwmode $band $oprates $basicrates $ldpc_mib"
}
requested=$2
channel=$requested
case "$channel" in auto|'') channel=0 ;; esac
# When band is absent, netifd infers the mode from the channel.
hwmode=g
[ "$channel" -gt 14 ] && hwmode=a
details=$5
density=$6
legacy=$7
modes=$3
amsdu=$4
drv_rtl8192cd_setup "$1"
"""


class WirelessSetupTest(unittest.TestCase):
    def setup_radio(self, radio, channel, modes="ap", amsdu="ok", expected=0, details="", density="", legacy=""):
        source = SCRIPT.read_text()
        functions = source[source.index("# htmode ->"):source.index("add_driver rtl8192cd")]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "wlan0").mkdir()
            (Path(tmp) / "wlan1").mkdir()
            result = subprocess.run(
                ["sh", "-c", functions.replace("/proc/", "./") + STUBS,
                 "setup", radio, channel, modes, amsdu, details, density, legacy],
                cwd=tmp, capture_output=True, text=True,
            )
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(result.stderr, "")
        return result.stdout.splitlines()

    def test_channels(self):
        for radio, default, manual in (("radio0", "1", "6"), ("radio1", "36", "44")):
            for raw, value in (("", default), ("auto", "0"), ("0", "0"), (manual, manual)):
                with self.subTest(radio=radio, channel=raw):
                    self.assertEqual(self.setup_radio(radio, raw), [f"ap 0 channel {value}", "up"])

    def test_missing_band_uses_physical_radio(self):
        for ch in ("", "auto", "0", "36"):
            with self.subTest(ch=ch):
                self.assertEqual(self.setup_radio("radio1", ch, details="1")[1],
                                 "a 76 4080 336 3")
        self.assertEqual(self.setup_radio("radio0", "auto", details="1")[1],
                         "g 11 4095 15 0")

    def test_no_cck_rates_disables_11b(self):
        for density, legacy, rates in (("3", "1", "3840 256"), ("0", "0", "4080 336")):
            result = self.setup_radio("radio0", "1", details="1", density=density, legacy=legacy)
            self.assertEqual(result[1], f"g 10 {rates} 0")

    def test_unsupported_only(self):
        self.assertEqual(self.setup_radio("radio0", "6", "sta", expected=1),
                         ["vif UNSUPPORTED_MODE", "failed UNSUPPORTED_MODE"])

    def test_mixed_modes_keep_root_ap(self):
        self.assertEqual(self.setup_radio("radio0", "6", "mixed"),
                         ["vif UNSUPPORTED_MODE", "ap 0 channel 6", "up"])

    def test_amsdu_warning(self):
        self.assertEqual(self.setup_radio("radio0", "6", amsdu="fail"),
                         ["ap 0 channel 6", "wlan0: failed to disable A-MSDU", "up"])

    def test_mib_batch_preserves_boundaries(self):
        source = SCRIPT.read_text()
        apply = source[source.index("rtl_apply_mib()"):source.index("# MAC filter:")]
        result = subprocess.check_output(["sh", "-c", apply + """
record() { echo "$# $1 $2 $3 $4 $5" >&3; }
exec 3>&1
RTLMIB=record
rtl_apply_mib wlan1 "ssid=two words" "ampdu=1" "hiddenAP=0"
"""], text=True)
        self.assertEqual(result.splitlines(), ["5 wlan1 set ssid=two words ampdu=1 hiddenAP=0"])

    def test_psk_setup_groups_radio_and_vif_writes(self):
        source = SCRIPT.read_text()
        functions = source[source.index("# htmode ->"):source.index("add_driver rtl8192cd")]
        stubs = """
exec 3>&1
rtlmib() { echo $(($#-2)) >&3; }
RTLMIB=rtlmib
json_select() { :; }
json_get_vars() { :; }
json_get_var() { :; }
json_get_values() { :; }
wireless_vif_parse_encryption() { auth_type=psk; wpa_cipher=CCMP; wpa=2; key=dummy1234; }
ifconfig() { :; }
uci() { :; }
rtl_factory_mac() { echo 00:11:22:33:44:55; }
wireless_add_vif() { :; }
ip() { :; }
for_each_interface() { if [ "$1" = ap ]; then "$2" ap; fi; }
wireless_set_up() { :; }
drv_rtl8192cd_setup radio1
"""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "wlan1").mkdir()
            counts = subprocess.check_output(
                ["sh", "-c", functions.replace("/proc/", "./") + stubs], text=True, cwd=tmp)
        self.assertEqual(counts.split(), ["1", "21", "18", "1", "2", "1"])
