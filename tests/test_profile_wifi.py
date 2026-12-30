"""Feed the station collector the field order of rtl8192cd 4.0.8.5."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class StationOutputTest(unittest.TestCase):
    def test_sample_boundaries(self):
        script = (ROOT / "tools/profile_wifi.sh").read_text()
        stations = script[script.index("function stations("):script.index("function delta(")]
        data = """  state: 401
  aid: 1
  rssi: 42
  bDrop: 00
  muPartner_num: 0
  current_tx_rate: VHT NSS2-MCS6s 585
  maxAggNum: 8
  state: 405
  aid: 2
  rssi: 39
  maxAggNum: 4
"""
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "sta_info").write_text(data)
            result = subprocess.check_output(["awk", stations + 'BEGIN {stations(); print "uptime=10"}'],
                                             text=True, cwd=tmp)
        rows = result.splitlines()
        self.assertEqual(len(rows), 3)
        self.assertRegex(rows[0], "aid=1 .*bDrop:00 .*maxAggNum:8$")
        self.assertRegex(rows[1], "aid=2 .*maxAggNum:4$")
        self.assertEqual(rows[2], "uptime=10")
