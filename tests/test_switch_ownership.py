"""Exercise switch slot ownership across reassociation and roaming."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SwitchTest(unittest.TestCase):
    def test_reference_counts(self):
        src = (ROOT / "apply_a604mu.py").read_text()
        start = src.index("int rtl819x_wifi_sta_l2_sync(", src.index("# the sync function + export"))
        func = src[start:src.index("EXPORT_SYMBOL_GPL", start)]
        code = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
struct rtl_eth { int id; } eth, *rtl_l2_eth = &eth;
static u32 table[1024][8], zero[8];
#define BIT(n) (1U<<(n))
#define spin_lock_irqsave(l,f)
#define spin_unlock_irqrestore(l,f)
#define rtl_tlu_start(p,s)
#define rtl_tlu_stop(p,s) 0
#define rtl_tbl_rd(p,i,b,n) (memcpy(b,table[i],sizeof(zero)),0)
#define rtl_tbl_wr(p,i,b,n) (memcpy(table[i],b,sizeof(zero)),0)
#define RTL_TBL_ADDR(t,i) (i)
#define memchr_inv(x,v,s) memcmp(x,zero,s)
""" + func + r"""
int main(void) {
    u8 mac[6] = {2,1,0,0,0,3};
    assert(!rtl819x_wifi_sta_l2_sync(mac,1));
    assert(!rtl819x_wifi_sta_l2_sync(mac,1));
    assert(!rtl819x_wifi_sta_l2_sync(mac,0));
    assert(table[0][1] & BIT(18));
    assert(!rtl819x_wifi_sta_l2_sync(mac,0));
    assert(!memcmp(table[0],zero,sizeof(zero)));
    /* A later dynamic entry with the same MAC must survive. */
    table[0][0] = 1u << 24;
    table[0][1] = 2 | BIT(9);
    assert(!rtl819x_wifi_sta_l2_sync(mac,0));
    assert(table[0][1] & BIT(9));
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["cc", "-std=c99", "-x", "c", "-", "-o", "check"],
                           cwd=tmp, input=code, text=True, check=True)
            subprocess.run(["./check"], cwd=tmp, check=True)
