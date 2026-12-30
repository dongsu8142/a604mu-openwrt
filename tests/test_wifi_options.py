"""Cross-check LuCI and the physical radio defaults in the netifd handler."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class WirelessUiTest(unittest.TestCase):
    def test_ldpc_defaults_follow_physical_radio(self):
        patch = (ROOT / "patches/luci/100-rtl8192cd-wireless.patch").read_text()
        added = "\n".join(s[1:] for s in patch.splitlines() if s.startswith("+"))
        self.assertIn("radioNet.getWifiDeviceName(), 'ifname'", added)
        self.assertIn("radioNet.getWifiDeviceName() == 'radio0'", added)
        self.assertIn("== 'wlan0'", added)
        for key in ("rxldpc", "ldpc"):
            stanza = added.split("form.Flag, '" + key + "'", 1)[1].split("o = ss.", 1)[0]
            self.assertRegex(stanza, r"o.default = is2g \? '0' : '1'")
