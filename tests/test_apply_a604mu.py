#!/usr/bin/env python3
"""Run apply_a604mu.py against a minimal fake OpenWrt tree.

The fixture only carries the anchor strings apply_a604mu.py patches, so a
missing/renamed anchor in upstream OpenWrt fails here instead of on device.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PORT = Path(__file__).resolve().parents[1]

ETH_FIXTURE = (
    "#include <linux/if_vlan.h>\n"
    "static int rtl_mdio_read(struct rtl_eth *p, unsigned int phy, unsigned int reg)\n{\n"
    "\tif (rtl_mdio_wait(p))\n\t\treturn -ETIMEDOUT;\n"
    "\twritel((phy << MDC_PHYADD_SH) | (reg << MDC_REGADD_SH),\n"
    "\t       p->swcore + SW_MDCIOCR);\n"
    "\tif (rtl_mdio_wait(p))\n\t\treturn -ETIMEDOUT;\n"
    "\treturn readl(p->swcore + SW_MDCIOSR) & 0xffff;\n}\n"
    "static void rtl_mdio_write(struct rtl_eth *p, unsigned int phy,\n"
    "\t\t\t   unsigned int reg, u16 val)\n{\n"
    "\tif (rtl_mdio_wait(p))\n\t\treturn;\n"
    "\twritel(MDC_CMD_WRITE | (phy << MDC_PHYADD_SH) |\n"
    "\t       (reg << MDC_REGADD_SH) | val, p->swcore + SW_MDCIOCR);\n"
    "\trtl_mdio_wait(p);\n}\n"
    "\tbool dma_on;\t\t\t/* CPU-NIC DMA engine enabled (runtime-gated) */\n};\n"
    "\tspin_unlock(&p->tx_lock);\n\n"
    "\tif (netif_queue_stopped(p->ndev)) {\n"
    "\t\tp->tx_wakes++;\n"
    "\t\tnetif_wake_queue(p->ndev);\n\t}\n"
    "\t\t\tp->rx_head[r] = (h + 1) % rtl_rx_ring_size(r);\n"
    "\t\t\tdone++;\n\t\t}\n\t}\n\n\tif (done < budget) {\n"
    "\t\t\t\t\tskb_push(skb, RTL8_4_TAG_LEN);\n"
    "\t\t\t\t\tmemmove(skb->data, skb->data + RTL8_4_TAG_LEN,\n"
    "\t\t\t\t\t\t2 * ETH_ALEN);\n"
    "\t\t\t\t\tskb->data[12] = RTL8_4_ETHERTYPE >> 8;\n"
    "\t\t\t\t\tskb->data[13] = RTL8_4_ETHERTYPE & 0xff;\n"
    "\t\t\t\t\tskb->data[14] = RTL8_4_PROTOCOL;\n"
    "\t\t\t\t\tskb->data[15] = 0;\n"
    "\t\t\t\t\tskb->data[16] = 0;\n"
    "\t\t\t\t\tskb->data[17] = 0;\n"
    "\t\t\t\t\tskb->data[18] = 0;\n"
    "\t\t\t\t\tskb->data[19] = p->rx_last_spa;\n"
    "\t\t\t\t\tlen += RTL8_4_TAG_LEN;\n"
    "\t\t\t\t\tskb->protocol = eth_type_trans(skb, p->ndev);\n"
    "\t\t\t\t\tp->ndev->stats.rx_packets++;\n"
    "\t\t\t\t\tp->ndev->stats.rx_bytes += len;\n"
    "static netdev_tx_t rtl_start_xmit(struct sk_buff *skb, struct net_device *ndev)\n{\n"
    "\tstruct rtl_eth *p = netdev_priv(ndev);\n"
    "\tunsigned int idx, next, len;\n\tu16 port_mask = 1;\n"
    "\tif (likely(skb->len >= ETH_HLEN + RTL8_4_TAG_LEN &&\n"
    "\t\t   skb->data[12] == (RTL8_4_ETHERTYPE >> 8) &&\n"
    "\t\t   skb->data[13] == (RTL8_4_ETHERTYPE & 0xff) &&\n"
    "\t\t   skb->data[14] == RTL8_4_PROTOCOL)) {\n"
    "\tndev->stats.tx_packets++;\n"
    "\tndev->stats.tx_bytes += skb->len;\n"
    "\treturn NETDEV_TX_OK;\n}\n"
    "static const struct net_device_ops rtl_netdev_ops = {\n"
    "\t.ndo_open = rtl_open,\n\t.ndo_stop = rtl_stop,\n\t.ndo_start_xmit = rtl_start_xmit,\n"
    "static void rtl_apply_a(struct rtl_eth *p);\n"
    "static void rtl_apply_fwd(struct rtl_eth *p);\n"
    "\trtl_apply_a(p);\n\trtl_apply_fwd(p);\n"
    "static ssize_t applyFwd_store(\n"
    "\tp->irq = -1;\n"
    "\tret = devm_register_netdev(&pdev->dev, ndev);\n"
    "\tif (ret)\n\t\treturn ret;\n"
    "static int rtl_eth_probe(struct platform_device *pdev)\n"
    "\tp->tbl = devm_ioremap(&pdev->dev, 0x1b000000, 0x100000);\n"
    "module_platform_driver(rtl_eth_driver);\n"
)

PLATFORM_FIXTURE = (
    '\tboard="$(board_name)"\n'
    '\t[ "$board" = "realtek,rtl8197f" ] || {\n'
    '\t\techo "Sysupgrade is not supported on $board."\n\t\treturn 1\n\t}\n'
    '\t[ "$product" = "61323030346d0000" ] || {\n'
    '\t\techo "RTL8197F sysupgrade image has no valid product header."\n\t\treturn 1\n\t}\n'
    '\tboard="$(board_name)"\n'
    '\t[ "$board" = "realtek,rtl8197f" ] || exit 1\n'
    "Unexpected RTL8197F MTD layout.\n"
    "RTL8197F sysupgrade image\n"
)

NET_FIXTURE = (
    'realtek,rtl8197f)\n'
    '\tucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "wan"\n'
    '\tucidef_set_country KR\n\t;;\n'
)


def make_tree(root: Path) -> Path:
    rtl = root / "target/linux/rtl819x"
    (rtl / "dts").mkdir(parents=True)
    (rtl / "files/drivers/net/ethernet/realtek").mkdir(parents=True)
    (rtl / "files/drivers/net/ethernet/realtek/rtl8197f_eth.c").write_text(ETH_FIXTURE)
    (rtl / "rtl8197f").mkdir(parents=True)
    (rtl / "rtl8197f/config-6.18").write_text("")
    (rtl / "image").mkdir(parents=True)
    (rtl / "image/Makefile").write_text("TARGET_DEVICES += rtl8197f\n")
    (rtl / "base-files/lib/upgrade").mkdir(parents=True)
    (rtl / "base-files/lib/upgrade/platform.sh").write_text(PLATFORM_FIXTURE)
    net = root / "package/base-files/files/etc/board.d"
    net.mkdir(parents=True)
    (net / "99-default_network").write_text(NET_FIXTURE)
    boot = root / "package/base-files/files/etc/init.d"
    boot.mkdir(parents=True)
    (boot / "boot").write_text(
        '\t# update wifi config before additional ieee80211 hotplug events\n'
        "\t# get executed because of '/sbin/kmodloader' kmod loading.\n"
        '\t[ -f /etc/board.json ] && /sbin/wifi config\n\n'
        '\t/sbin/kmodloader\n'
    )

    iwinfo = root / "package/network/utils/iwinfo"
    iwinfo.mkdir(parents=True)
    (iwinfo / "Makefile").write_text(
        'PKG_CONFIG_DEPENDS:=CONFIG_WIFI_SCRIPTS_UCODE\n'
        '\tBACKENDS="nl80211" \\\n'
        'ifdef CONFIG_WIFI_SCRIPTS_UCODE\n'
        '  define Package/iwinfo/install\n'
        '\t:\n'
        '  endef\n'
        'else\n'
        '  define Package/iwinfo/install\n'
        '\t$(INSTALL_DIR) $(1)/usr/bin\n'
        '\t$(INSTALL_BIN) $(PKG_BUILD_DIR)/iwinfo $(1)/usr/bin/iwinfo\n'
        '  endef\n'
        'endif\n'
    )
    return root


class ApplyA604muTest(unittest.TestCase):
    def run_apply(self, tree: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(PORT / "apply_a604mu.py"), str(tree), str(PORT)],
            capture_output=True, text=True,
        )

    def test_apply_patches_fake_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = make_tree(Path(tmp) / "openwrt")
            result = self.run_apply(tree)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            rtl = tree / "target/linux/rtl819x"
            eth = (rtl / "files/drivers/net/ethernet/realtek/rtl8197f_eth.c").read_text()
            for marker in (
                "dsa_ds", "rtl_dsa_ops", "dsa_register_switch",
                "DSA_TAG_PROTO_RTL8_4", "rtl_dsa_port_vlan_add",
                "rtl_dsa_port_vlan_del", "BRIDGE_VLAN_INFO_UNTAGGED",
                "rtl_dsa_port_pvid_get", "rtl_dsa_port_pvid_set",
                "linux/if_bridge.h", "rtl_internal_switch_init",
                "rtl819x_wifi_sta_l2_sync", "EXPORT_SYMBOL_GPL(rtl819x_wifi_sta_l2_sync)",
            ):
                self.assertIn(marker, eth)

            # The L2 sync function is kept as upstream-verified on hardware:
            # presence and export only, no behaviour assertions on the
            # generated C (it runs only on the RTL8197F switch hardware).
            sync = eth[eth.index("rtl819x_wifi_sta_l2_sync(const"): ]
            self.assertIn("rtl_tlu_stop", sync)
            self.assertIn("rtl_tlu_start", sync)
            self.assertIn("if (!p)", sync)
            # Published only after registration succeeds, and table
            # errors are returned instead of ignored.
            self.assertIn("rtl_l2_eth = p;", eth)
            self.assertIn("err = rtl_tbl_rd(p->tbl", sync)
            self.assertIn("err = rtl_tbl_wr(p->swcore", sync)

            mk = (rtl / "image/Makefile").read_text()
            self.assertIn("define Device/iptime_a604mu", mk)
            self.assertIn("IMAGE_SIZE := 7936k", mk)

            platform = (rtl / "base-files/lib/upgrade/platform.sh").read_text()
            self.assertIn("iptime,a604mu) expected_product=613630346d750000", platform)
            self.assertIn("expected_product", platform)

            net = (tree / "package/base-files/files/etc/board.d/99-default_network").read_text()
            self.assertIn('iptime,a604mu)\n\tucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "wan"', net)

            dts = (rtl / "dts/rtl8197f-a604mu.dts").read_text()
            for label in ('label = "wan"', 'label = "lan1"', 'label = "lan4"',
                          'label = "cpu"', 'dsa-tag-protocol = "rtl8_4"'):
                self.assertIn(label, dts)
            # Only the CPU port uses fixed-link; user ports use real PHYs
            # via phy_read/phy_write so link state is reported truthfully.
            self.assertEqual(dts.count("fixed-link {"), 1)
            self.assertIn("rtl_dsa_phy_read", eth)
            self.assertIn("rtl_dsa_phy_write", eth)
            self.assertIn('phy-mode = "internal"', dts)
            self.assertNotIn("realtek,internal-switch", dts)

            iwinfo = (tree / "package/network/utils/iwinfo/Makefile").read_text()
            self.assertIn("CONFIG_TARGET_rtl819x", iwinfo)
            self.assertIn('wext', iwinfo)

            self.assertTrue((rtl / "dts/rtl8197f-a604mu.dts").exists())
            self.assertTrue((rtl / "image/a604mu-factory.py").exists())
            self.assertTrue((tree / "package/utils/rtlmib/Makefile").exists())

    def test_missing_anchor_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = make_tree(Path(tmp) / "openwrt")
            eth = tree / "target/linux/rtl819x/files/drivers/net/ethernet/realtek/rtl8197f_eth.c"
            eth.write_text(eth.read_text().replace("module_platform_driver(rtl_eth_driver);", ""))
            result = self.run_apply(tree)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("anchor not found", result.stderr)


if __name__ == "__main__":
    unittest.main()
