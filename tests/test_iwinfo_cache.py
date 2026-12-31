"""Run the WEXT station code from our iwinfo patches with a simulated proc file."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


PATCHES = Path(__file__).resolve().parents[1] / "files/package/network/utils/iwinfo/patches"


def hunks(number):
    patch = next(PATCHES.glob(f"{number}-*.patch")).read_text()
    for block in re.split(r"^@@ .*?@@.*?\n", patch, flags=re.M)[1:]:
        lines = block.splitlines(keepends=True)
        yield tuple("".join(line[1:] for line in lines if line.startswith((" ", sign)))
                    for sign in ("-", "+"))


def station_source():
    # Patch 200 contains the whole parser. Replay only hunks touching this code.
    source = next(hunks(200))[1]
    for before, after in hunks(205):
        if "static int wext_rtl_avg_signal" in after:
            source = after + source
        elif before in source:
            source = source.replace(before, after, 1)
    for before, after in hunks(207):
        if before in source:
            source = source.replace(before, after, 1)
    start = source.index("/*\n * rtl8192cd: signal")
    end = source.index("/*\n * rtl8192cd: the driver's private get_mib")
    parser = source.index("static uint32_t wext_sta_last_rate_kbps")
    return source[start:end] + source[parser:source.index("static int wext_get_txpwrlist")]


class IwinfoCacheTest(unittest.TestCase):
    def test_station_queries(self):
        stub = r"""
#include <assert.h>
#include <ctype.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#define IFNAMSIZ 16
#define IWINFO_BUFSIZE (24 * 1024)
struct iwinfo_rate_entry { int rate, is_ht, is_vht, mcs, nss, mhz, mhz_hi, is_short_gi, is_40mhz; };
struct iwinfo_assoclist_entry {
    uint8_t mac[6];
    int signal, signal_avg, noise, is_authenticated, is_authorized, tx_packets,
        rx_packets, tx_bytes, rx_bytes, tx_failed, tx_retries, connected_time;
    struct iwinfo_rate_entry tx_rate, rx_rate;
};
static int opens, ms, clients = 2;
#define clock_gettime(id, t) ((t)->tv_sec = 1, (t)->tv_nsec = ms * 1000000L, 0)
static const char *wext_rtl_ifname(const char *name) {
    return !strcmp(name, "radio1") ? "wlan1" : name;
}
static FILE *proc(const char *path, const char *mode) {
    opens++;
    if (clients < 0) return NULL;
    FILE *f = tmpfile();
    assert(f && !strcmp(mode, "r"));
    for (int i = 0; i < clients; ++i) {
        fprintf(f, "state: 405\nhwaddr: 0000000000%02x\nrssi: %d\nsnr: 20\n", i,
                (strstr(path, "/wlan1/") ? 40 : 60) + 2*i);
    }
    if (ms == 300) {
        fputs("state: 1\nhwaddr: 101010101010\nrssi: 11\n", f);
        fputs("state: 401\nhwaddr: 121212121212\nrssi: 0\n", f);
        fputs("state: 401\nhwaddr: 131313131313\n", f);
    }
    rewind(f);
    return f;
}
#define fopen proc
"""
        exercise = r"""
int main(void) {
    struct iwinfo_assoclist_entry entries[32];
    char *buf = (char *)entries;
    int len, signal;
    assert(!wext_rtl_avg_signal("radio1", &signal) && signal == -59);
    assert(!wext_rtl_avg_signal("wlan1", &signal) && signal == -59);
    assert(!wext_get_assoclist("wlan1", buf, &len) && len == 2*sizeof(*entries));
    assert(entries[1].noise == -78 && entries[1].mac[5] == 1);
    assert(opens == 1);
    assert(!wext_rtl_avg_signal("wlan0", &signal) && signal == -39 && opens == 2);
    clients = 0;
    ms = 99;
    assert(!wext_get_assoclist("wlan0", buf, &len) && len && opens == 2);
    ms = 100;
    assert(wext_rtl_avg_signal("wlan0", &signal) == -1);
    assert(!wext_get_assoclist("wlan0", buf, &len) && !len && opens == 3);
    ms = 200;
    clients = -1;
    assert(wext_get_assoclist("wlan0", buf, &len) == -1);
    clients = 16;
    assert(!wext_rtl_avg_signal("wlan0", &signal) && signal == -25);
    assert(!wext_get_assoclist("wlan0", buf, &len) && len == 16*sizeof(*entries));
    assert(entries[15].mac[5] == 15 && entries[15].signal == -10);
    ms = 300;
    clients = 1;
    assert(!wext_get_assoclist("radio1", buf, &len) && len == 3*sizeof(*entries));
    assert(!wext_rtl_avg_signal("wlan1", &signal) && signal == -60);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp, "wext")
            subprocess.run(["cc", "-x", "c", "-", "-o", binary], check=True,
                           input=stub + station_source() + exercise, text=True)
            subprocess.run([binary], check=True, cwd=tmp)
