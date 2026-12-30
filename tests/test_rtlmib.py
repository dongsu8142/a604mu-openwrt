"""Compile the actual rtlmib command with a recording ioctl."""
import subprocess
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "files/package/utils/rtlmib/src/rtlmib.c"


class RtlMibTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.binary = Path(tmp.name) / "rtlmib"
        src = SOURCE.read_text().replace("#include <linux/sockios.h>", "#define SIOCDEVPRIVATE 0x89f0")
        stub = r"""
static int fake_call(int fd, int cmd, struct rtl_iwreq *req) {
    unsigned char *buf = req->u.data.pointer;
    if (cmd == RTL_GET_MIB) {
        if (!strcmp((char *)buf,"unknown")) return 0;
        int n = !strcmp((char *)buf,"band") ? 1 : 4;
        memset(buf,0,n);
        buf[0] = 76;
        return req->u.data.flags == 0x604d ? n+1 : 0;
    }
    printf("%d %s\n", fd, buf);
    return !strncmp((char *)buf, "fail=", 5) ? -1 : 0;
}
#define ioctl fake_call
"""
        src = src.replace("int main(", stub + "\nint main(")
        subprocess.run(["cc", "-x", "c", "-", "-o", cls.binary], input=src, text=True, check=True)

    def invoke(self, *args):
        return subprocess.run([self.binary, "wlan1", *args], text=True, capture_output=True)

    def test_exact_get_length(self):
        self.assertEqual(self.invoke("get", "band").stdout.split(), ["4c"])
        self.assertEqual(self.invoke("get", "oprates").stdout.split(), ["4c", "00", "00", "00"])
        self.assertNotEqual(self.invoke("get", "unknown").returncode, 0)

    def test_batch_on_one_socket(self):
        args = ["ssid=dual band", "ampdu=1", "basicrates=336"]
        result = self.invoke("set", *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = [row.split(" ", 1) for row in result.stdout.splitlines()]
        self.assertEqual([call[1] for call in calls], args)
        self.assertEqual(len(set(row[0] for row in calls)), 1)
        self.assertNotEqual(self.invoke("get", "band", "channel").returncode, 0)

    def test_batch_stops_without_logging_values(self):
        result = self.invoke("set", "ampdu=1", "fail=private", "hiddenAP=1")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("private", result.stderr)
        self.assertNotIn("hiddenAP", result.stdout)
        self.assertEqual(len(result.stdout.splitlines()), 2)
