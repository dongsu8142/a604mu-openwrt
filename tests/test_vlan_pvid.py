"""Exercise the generated DSA callbacks against in-memory VLAN and PVCR registers."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .test_apply_a604mu import PORT, make_tree
else:
    from test_apply_a604mu import PORT, make_tree


STUBS = r"""
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint16_t u16;
#define __iomem
#define RTL_NPORTS 5
#define BRIDGE_VLAN_INFO_PVID (1 << 1)
#define BRIDGE_VLAN_INFO_UNTAGGED (1 << 2)
struct rtl_eth { unsigned char *swcore; };
struct dsa_switch { struct rtl_eth *priv; };
struct switchdev_obj_port_vlan { u16 vid, flags; };
struct netlink_ext_ack;
static u32 table[4096][3], regs[0x4a14 / 4];
#define readl(addr) (*(u32 *)(addr))
#define writel(value, addr) (*(u32 *)(addr) = (value))
#define mutex_lock(lock)
#define mutex_unlock(lock)
#define spin_lock_irqsave(lock, flags)
#define spin_unlock_irqrestore(lock, flags)
#define RTL_TBL_ADDR(type, vid) (vid)
#define rtl_tbl_rd(p, vid, entry, n) (memcpy(entry, table[vid], sizeof(table[vid])), 0)
#define rtl_tbl_wr(p, vid, entry, n) (memcpy(table[vid], entry, sizeof(table[vid])), 0)
#define rtl_tlu_stop(p, save) 0
#define rtl_tlu_start(p, save)
"""

SCENARIO = r"""
int main(void)
{
    struct rtl_eth eth = { .swcore = (unsigned char *)regs };
    struct dsa_switch ds = { .priv = &eth };
    int port, vid, flags;
    regs[0x4a08 / 4] = (1u << 12) | 2u; /* LAN port 1 and WAN port 0 */
    while (scanf("%d%d%d", &port, &vid, &flags) == 3) {
        struct switchdev_obj_port_vlan vlan = { .vid = vid, .flags = flags };
        int err = flags < 0 ? rtl_dsa_port_vlan_del(&ds, port, &vlan)
                            : rtl_dsa_port_vlan_add(&ds, port, &vlan, NULL);
        if (err)
            return 1;
        u32 pair = regs[0x4a08 / 4];
        printf("%u %u %u %u\n", pair & 0xfff, (pair >> 12) & 0xfff,
               (table[vid][0] >> port) & 1, (table[vid][0] >> (port + 9)) & 1);
    }
    return 0;
}
"""

PVID, UNTAGGED, DELETE = 2, 4, -1


class VlanPvidTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        tree = make_tree(Path(tmp.name) / "openwrt")
        subprocess.run([sys.executable, PORT / "apply_a604mu.py", tree, PORT],
                       check=True, stdout=subprocess.DEVNULL)
        eth = (tree / "target/linux/rtl819x/files/drivers/net/ethernet/realtek/rtl8197f_eth.c").read_text()
        start = eth.index("static u16 rtl_dsa_port_pvid_get(")
        end = eth.index("static const struct dsa_switch_ops rtl_dsa_ops", start)
        cls.program = Path(tmp.name) / "vlan"
        subprocess.run(["cc", "-std=c99", "-x", "c", "-", "-o", cls.program],
                       input=STUBS + eth[start:end] + SCENARIO, text=True, check=True)

    def simulate(self, *operations):
        """Apply (port, vid, flags) and return WAN/LAN PVID, membership and untag bits."""
        commands = "".join(f"{port} {vid} {flags}\n" for port, vid, flags in operations)
        out = subprocess.check_output([self.program], text=True, input=commands)
        return [tuple(map(int, line.split())) for line in out.splitlines()]

    def test_ingress_pvid_and_egress_untag_are_independent(self):
        for flags in (0, PVID, UNTAGGED, PVID | UNTAGGED):
            with self.subTest(flags=flags):
                self.assertEqual(self.simulate((1, 10, flags)),
                                 [(2, 10 if flags & PVID else 1, 1, int(bool(flags & UNTAGGED)))])

    def test_delete_restores_only_the_selected_pvid(self):
        self.assertEqual(self.simulate((1, 10, PVID | UNTAGGED), (1, 20, PVID),
                                       (1, 10, DELETE), (1, 20, DELETE)),
                         [(2, 10, 1, 1), (2, 20, 1, 0), (2, 20, 0, 0), (2, 1, 0, 0)])
        self.assertEqual(self.simulate((0, 1, PVID | UNTAGGED), (0, 10, PVID), (0, 10, DELETE)),
                         [(2, 1, 0, 0), (10, 1, 1, 0), (2, 1, 0, 0)])

    def test_clearing_pvid_keeps_vlan_membership(self):
        self.assertEqual(self.simulate((1, 10, PVID | UNTAGGED), (1, 10, UNTAGGED)),
                         [(2, 10, 1, 1), (2, 1, 1, 1)])
