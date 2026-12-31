#!/usr/bin/env python3
"""Apply ipTIME A604MU board support on top of the rtl8197f platform tree.

Run inside the OpenWrt tree AFTER patches/openwrt/0001 has been applied:

    python3 apply_a604mu.py /path/to/openwrt /path/to/a604mu-port
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

tree = Path(sys.argv[1]).resolve()
port = Path(sys.argv[2]).resolve()

RTL = tree / "target/linux/rtl819x"

# --- new files -------------------------------------------------------------
shutil.copyfile(
    port / "files/target/linux/rtl819x/dts/rtl8197f-a604mu.dts",
    RTL / "dts/rtl8197f-a604mu.dts",
)
shutil.copyfile(
    port / "files/target/linux/rtl819x/image/a604mu-factory.py",
    RTL / "image/a604mu-factory.py",
)
rec = RTL / "base-files/etc/init.d/a604mu-network-recovery"
rec.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/etc/init.d/a604mu-network-recovery",
    rec,
)
rec.chmod(0o755)

leds = RTL / "base-files/etc/board.d/01_leds"
leds.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/etc/board.d/01_leds",
    leds,
)
leds.chmod(0o755)

wan_qlen = RTL / "base-files/etc/uci-defaults/06_a604mu_wan_qlen"
wan_qlen.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/etc/uci-defaults/06_a604mu_wan_qlen",
    wan_qlen,
)
wan_qlen.chmod(0o755)

minfree_default = RTL / "base-files/etc/uci-defaults/08_a604mu_minfree"
minfree_default.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/etc/uci-defaults/08_a604mu_minfree",
    minfree_default,
)
minfree_default.chmod(0o755)

# min_free_kbytes=4096 must be in effect BEFORE /etc/init.d/boot (S10) runs
# kmodloader on the Wi-Fi module — S11sysctl is too late (the driver's init
# burst OOM-killed insmod/netifd at the default 8192, 2026-12-22). This S0
# script (procd globs rc.d in byte order: S0 < S10) is auto-enabled by
# prepare_rootfs (rc.common shebang).
minfree_initd = RTL / "base-files/etc/init.d/a604mu-minfree"
minfree_initd.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/etc/init.d/a604mu-minfree",
    minfree_initd,
)
minfree_initd.chmod(0o755)

# --- rtl8192cd vendor Wi-Fi: netifd handler + radio detection + rtlmib tool ---
# The driver has no cfg80211/nl80211 path; netifd drives it through the private
# MIB. /lib/netifd/wireless/rtl8192cd.sh is the netifd handler and talks to the
# driver with the rtlmib helper (SIOCDEVPRIVATE set_mib/get_mib); the rtlmib
# userspace package is what makes that possible on kernel 6.18 (no WEXT iwpriv).
# /lib/wifi/rtl8192cd.sh seeds /etc/config/wireless from /proc/wlanN on first boot.
netifd_wireless = RTL / "base-files/lib/netifd/wireless/rtl8192cd.sh"
netifd_wireless.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/lib/netifd/wireless/rtl8192cd.sh",
    netifd_wireless,
)
netifd_wireless.chmod(0o755)

wifi_detect = RTL / "base-files/lib/wifi/rtl8192cd.sh"
wifi_detect.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(
    port / "files/target/linux/rtl819x/base-files/lib/wifi/rtl8192cd.sh",
    wifi_detect,
)
wifi_detect.chmod(0o755)

rtlmib_pkg = tree / "package/utils/rtlmib"
if rtlmib_pkg.exists():
    shutil.rmtree(rtlmib_pkg)
shutil.copytree(
    port / "files/package/utils/rtlmib",
    rtlmib_pkg,
)

# --- libiwinfo: enable WEXT backend + rtl8192cd /proc & MIB patches ----------
# OpenWrt main builds libiwinfo with BACKENDS="nl80211" only. Without wext and
# the rtl8192cd patches (200..207), ubus iwinfo fails
# with "Not found" and LuCI shows "? GHz", "? Mbit/s", and "Wireless is not
# associated".
iwinfo_dir = tree / "package/network/utils/iwinfo"
iwinfo_patches = iwinfo_dir / "patches"
iwinfo_patches.mkdir(parents=True, exist_ok=True)
for p in sorted((port / "files/package/network/utils/iwinfo/patches").glob("20*.patch")):
    shutil.copyfile(p, iwinfo_patches / p.name)

iwinfo_mk = iwinfo_dir / "Makefile"
iwinfo_mk_text = iwinfo_mk.read_text()
old_dep = "PKG_CONFIG_DEPENDS:=CONFIG_WIFI_SCRIPTS_UCODE"
new_dep = "PKG_CONFIG_DEPENDS:=CONFIG_WIFI_SCRIPTS_UCODE CONFIG_TARGET_rtl819x"
assert old_dep in iwinfo_mk_text, "iwinfo PKG_CONFIG_DEPENDS anchor not found"
iwinfo_mk_text = iwinfo_mk_text.replace(old_dep, new_dep, 1)
old_be = '\tBACKENDS="nl80211" \\'
new_be = '\tBACKENDS="nl80211$(if $(CONFIG_TARGET_rtl819x), wext)" \\'
assert old_be in iwinfo_mk_text, "iwinfo BACKENDS anchor not found"
iwinfo_mk_text = iwinfo_mk_text.replace(old_be, new_be, 1)
# The ucode /usr/bin/iwinfo (wifi-scripts) enumerates only nl80211
# interfaces, so on wext-only radios it finds nothing and prints usage
# for every command; build.sh drops that script. Install the C CLI
# unconditionally instead of skipping it under CONFIG_WIFI_SCRIPTS_UCODE.
old_cli = """ifdef CONFIG_WIFI_SCRIPTS_UCODE
  define Package/iwinfo/install
\t:
  endef
else
  define Package/iwinfo/install
\t$(INSTALL_DIR) $(1)/usr/bin
\t$(INSTALL_BIN) $(PKG_BUILD_DIR)/iwinfo $(1)/usr/bin/iwinfo
  endef
endif
"""
new_cli = """define Package/iwinfo/install
\t$(INSTALL_DIR) $(1)/usr/bin
\t$(INSTALL_BIN) $(PKG_BUILD_DIR)/iwinfo $(1)/usr/bin/iwinfo
endef
"""
assert old_cli in iwinfo_mk_text, "iwinfo CLI install anchor not found"
iwinfo_mk_text = iwinfo_mk_text.replace(old_cli, new_cli, 1)
iwinfo_mk.write_text(iwinfo_mk_text)

# --- rtl8197f/config-6.18: enable GPIO LEDs + generic PHY for DSA ---
kcfg = RTL / "rtl8197f/config-6.18"
kcfg_text = kcfg.read_text()
for sym in ("CONFIG_LEDS_GPIO=y", "CONFIG_ARCH_FORCE_MAX_ORDER=10", "CONFIG_GENERIC_PHY=y"):
    if sym not in kcfg_text:
        kcfg_text += f"\n{sym}\n"
kcfg.write_text(kcfg_text)

# --- base-files/etc/init.d/boot: run `wifi config` AFTER kmodloader ---
# Stock order runs wifi config before the driver is loaded, so first-boot
# detection finds no radios and /etc/config/wireless stays empty. Moving
# it after kmodloader makes detection work on the first pass.
boot = tree / "package/base-files/files/etc/init.d/boot"
boot_text = boot.read_text()
old = """\t# update wifi config before additional ieee80211 hotplug events
\t# get executed because of '/sbin/kmodloader' kmod loading.
\t[ -f /etc/board.json ] && /sbin/wifi config

\t/sbin/kmodloader
"""
new = """\t/sbin/kmodloader

\t# update wifi config after the driver is loaded (rtl8192cd probe
\t# takes ~28 s; running it before kmodloader finds no radios)
\t[ -f /etc/board.json ] && /sbin/wifi config
"""
assert old in boot_text, "boot wifi-config anchor not found"
boot_text = boot_text.replace(old, new, 1)
boot.write_text(boot_text)

# --- rtl8197f_eth.c: internal 5-port 10/100 switch as Linux DSA
eth = RTL / "files/drivers/net/ethernet/realtek/rtl8197f_eth.c"
eth_text = eth.read_text()

# 0. BRIDGE_VLAN_INFO_* (DSA port_vlan_add) lives in linux/if_bridge.h
old = "#include <linux/if_vlan.h>\n"
new = "#include <linux/if_vlan.h>\n#include <linux/if_bridge.h>\n"
assert old in eth_text, "if_vlan include anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 1. struct rtl_eth: add internal_switch flag and wan_ndev
old = "\tbool dma_on;\t\t\t/* CPU-NIC DMA engine enabled (runtime-gated) */\n};"
new = ("\tbool dma_on;\t\t\t/* CPU-NIC DMA engine enabled (runtime-gated) */\n"
       "\tstruct dsa_switch *dsa_ds;\t/* internal switch as DSA */\n"
       "};")
assert old in eth_text, "rtl_eth struct anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 1d. Serialize MDIO access: the switch has a single MDC/MDIO controller,
# and DSA phylink polls several PHYs concurrently -- without locking,
# concurrent reads corrupt each other (PHY ID reads return 0, PHY
# detection fails, user ports are dropped).
old = """static int rtl_mdio_read(struct rtl_eth *p, unsigned int phy, unsigned int reg)
{
\tif (rtl_mdio_wait(p))
\t\treturn -ETIMEDOUT;
\twritel((phy << MDC_PHYADD_SH) | (reg << MDC_REGADD_SH),
\t       p->swcore + SW_MDCIOCR);
\tif (rtl_mdio_wait(p))
\t\treturn -ETIMEDOUT;
\treturn readl(p->swcore + SW_MDCIOSR) & 0xffff;
}"""
new = """static DEFINE_SPINLOCK(rtl_mdio_lock);

static int rtl_mdio_read(struct rtl_eth *p, unsigned int phy, unsigned int reg)
{
\tunsigned long flags;
\tint ret;

\tspin_lock_irqsave(&rtl_mdio_lock, flags);
\tif (rtl_mdio_wait(p))
\t\tret = -ETIMEDOUT;
\telse {
\t\twritel((phy << MDC_PHYADD_SH) | (reg << MDC_REGADD_SH),
\t\t       p->swcore + SW_MDCIOCR);
\t\tif (rtl_mdio_wait(p))
\t\t\tret = -ETIMEDOUT;
\t\telse
\t\t\tret = readl(p->swcore + SW_MDCIOSR) & 0xffff;
\t}
\tspin_unlock_irqrestore(&rtl_mdio_lock, flags);
\treturn ret;
}"""
assert old in eth_text, "rtl_mdio_read anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = """static void rtl_mdio_write(struct rtl_eth *p, unsigned int phy,
\t\t\t   unsigned int reg, u16 val)
{
\tif (rtl_mdio_wait(p))
\t\treturn;
\twritel(MDC_CMD_WRITE | (phy << MDC_PHYADD_SH) |
\t       (reg << MDC_REGADD_SH) | val, p->swcore + SW_MDCIOCR);
\trtl_mdio_wait(p);
}"""
new = """static void rtl_mdio_write(struct rtl_eth *p, unsigned int phy,
\t\t\t   unsigned int reg, u16 val)
{
\tunsigned long flags;

\tspin_lock_irqsave(&rtl_mdio_lock, flags);
\tif (!rtl_mdio_wait(p)) {
\t\twritel(MDC_CMD_WRITE | (phy << MDC_PHYADD_SH) |
\t\t       (reg << MDC_REGADD_SH) | val, p->swcore + SW_MDCIOCR);
\t\trtl_mdio_wait(p);
\t}
\tspin_unlock_irqrestore(&rtl_mdio_lock, flags);
}"""
assert old in eth_text, "rtl_mdio_write anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 1c. rtl_rx_poll: clear CPUIISR PKTHDR_RUNOUT (and NAPI sources in polled mode)
# after re-arming RX descriptors; RTL8197F halts RX DMA until RUNOUT is W1C'd.
old = """\t\t\tp->rx_head[r] = (h + 1) % rtl_rx_ring_size(r);
\t\t\tdone++;
\t\t}
\t}

\tif (done < budget) {"""
new = """\t\t\tp->rx_head[r] = (h + 1) % rtl_rx_ring_size(r);
\t\t\tdone++;
\t\t}
\t}

\t{
\t\tu32 iisr = rtl_rd(p, CPUIISR);
\t\tu32 clr = p->irq_mode ? (iisr & II_PKTHDR_RUNOUT_ALL)
\t\t\t\t      : (iisr & II_NAPI_SOURCES);

\t\tif (clr)
\t\t\trtl_wr(p, CPUIISR, clr);
\t}

\tif (done < budget) {"""
assert old in eth_text, "rtl_rx_poll runout clear anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 3. ndo_poll_controller for the conduit
old = "static const struct net_device_ops rtl_netdev_ops = {"
new = """#ifdef CONFIG_NET_POLL_CONTROLLER
static void rtl_poll_controller(struct net_device *ndev)
{
\tstruct rtl_eth *p = netdev_priv(ndev);

\trtl_tx_reap(p);
}
#endif

static const struct net_device_ops rtl_netdev_ops = {"""
assert old in eth_text, "rtl_netdev_ops def anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = """static const struct net_device_ops rtl_netdev_ops = {
\t.ndo_open = rtl_open,
\t.ndo_stop = rtl_stop,
\t.ndo_start_xmit = rtl_start_xmit,"""
new = """static const struct net_device_ops rtl_netdev_ops = {
\t.ndo_open = rtl_open,
\t.ndo_stop = rtl_stop,
\t.ndo_start_xmit = rtl_start_xmit,
#ifdef CONFIG_NET_POLL_CONTROLLER
\t.ndo_poll_controller = rtl_poll_controller,
#endif"""
assert old in eth_text, "rtl_netdev_ops anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 4. Forward-declare rtl_internal_switch_init and call it from rtl_open
old = "static void rtl_apply_a(struct rtl_eth *p);\nstatic void rtl_apply_fwd(struct rtl_eth *p);"
new = ("static void rtl_apply_a(struct rtl_eth *p);\n"
       "static void rtl_apply_fwd(struct rtl_eth *p);\n"
       "static void rtl_internal_switch_init(struct rtl_eth *p);\n"
       "static const struct dsa_switch_ops rtl_dsa_ops;")
assert old in eth_text, "rtl_apply_a decl anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = "\trtl_apply_a(p);\n\trtl_apply_fwd(p);"
new = """\tif (p->dsa_ds) {
\t\trtl_internal_switch_init(p);
\t} else {
\t\trtl_apply_a(p);
\t\trtl_apply_fwd(p);
\t}"""
assert old in eth_text, "rtl_open apply anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 5. Implement rtl_internal_switch_init with hardware VLAN 1 (LAN1-4) & VLAN 2 (WAN)
old = "static ssize_t applyFwd_store("
impl = """static DEFINE_SPINLOCK(rtl_l2_lock);

static void rtl_internal_switch_init(struct rtl_eth *p)
{
\tvoid __iomem *sw = p->swcore;
\tconst u8 *lan_mac = p->ndev->dev_addr;
\tu8 wan_mac[ETH_ALEN];
\tether_addr_copy(wan_mac, lan_mac);
\teth_addr_inc(wan_mac);
\tu32 vlan_lan[5] = { 0 }, vlan_wan[5] = { 0 };
\tu32 netif_lan[8] = { 0 }, netif_wan[8] = { 0 };
\tu32 swtcr0;
\tunsigned int i;
\tint err;

\t/*
\t * Non-destructive internal 5-port 10/100 switch bring-up (ipTIME A604MU).
\t * Bootloader already configured internal FE PHYs (EXTPHYID 16..20) and
\t * PITCR=0x00000000. Enable switch port MACs (PHYIF | MAC_RESET_L | STP
\t * FORWARDING) without disturbing PHY/EXTPHYID/PITCR, and isolate WAN
\t * (Port 0, VLAN 2, NETIF 1) from LAN1-4 (Ports 1..4, VLAN 1, NETIF 0).
\t */
\twritel(readl(sw + SW_MAC_CONFIG) | 0x1000, sw + SW_MAC_CONFIG);
\t/* Port 0 -> NETIF 1 (WAN), Ports 1..4 -> NETIF 0 (LAN) */
\twritel(0x00000001, sw + SW_PORT_NETIF_MAP);
\twritel(readl(sw + SW_P0GMIICR) & ~(P0GMIICR_CPU_TAG | P0GMIICR_TX_CPU_TAG),
\t       sw + SW_P0GMIICR);
\tfor (i = 0; i < RTL_NPORTS; i++)
\t\twritel(readl(sw + SW_PORTCFG(i)) | SW_PORTCFG_PHYIF |
\t\t       SW_PORTCFG_MAC_RESET_L | 0x30,
\t\t       sw + SW_PORTCFG(i));
\twritel(readl(sw + SW_SIRR) | SIRR_TRXRDY, sw + SW_SIRR);
\twritel(readl(sw + SW_MODULE_SW_CONTROL) | SW_L2_ENGINE_ENABLE,
\t       sw + SW_MODULE_SW_CONTROL);
\twritel(readl(sw + SW_FRAME_FWD_CFG) |
\t       SW_UNICAST_TO_CPU | SW_MULTICAST_TO_CPU,
\t       sw + SW_FRAME_FWD_CFG);
\twritel((readl(sw + SW_TABLE_CONTROL_0) &
\t\t~(SW_LAN_DECISION_MASK << SW_LAN_DECISION_SH)) |
\t       SW_UNKNOWN_VLAN_TO_CPU | SW_UNKNOWN_NAPT_TO_CPU,
\t       sw + SW_TABLE_CONTROL_0);
\twritel(0, sw + SW_VLAN_CONTROL_0);

\t/* VLAN 1 (LAN1-4 + CPU): member=0x11e, untag=0x11e<<9 */
\tvlan_lan[0] = (0x11eu << 9) | 0x11eu;
\t/* VLAN 2 (WAN Port 0 + CPU): member=0x101, untag=0x101<<9 */
\tvlan_wan[0] = (0x101u << 9) | 0x101u;
\trtl_pack_netif(netif_lan, 1, lan_mac, false);
\trtl_pack_netif(netif_wan, 2, wan_mac, false);

\tmutex_lock(&p->tbl_lock);
\t{
\t\tunsigned long flags;
\t\tspin_lock_irqsave(&rtl_l2_lock, flags);
\t\terr = rtl_tlu_stop(sw, &swtcr0);
\t\tif (!err) {
\t\t\terr = rtl_tbl_wr(sw, RTL_TBL_ADDR(RTL_TBL_VLAN, 1), vlan_lan, 3);
\t\t\tif (!err)
\t\t\t\terr = rtl_tbl_wr(sw, RTL_TBL_ADDR(RTL_TBL_VLAN, 2), vlan_wan, 3);
\t\t\tif (!err)
\t\t\t\terr = rtl_tbl_wr(sw, RTL_TBL_ADDR(RTL_TBL_NETIF, 0), netif_lan, 5);
\t\t\tif (!err)
\t\t\t\terr = rtl_tbl_wr(sw, RTL_TBL_ADDR(RTL_TBL_NETIF, 1), netif_wan, 5);
\t\t\trtl_tlu_start(sw, swtcr0);
\t\t}
\t\tspin_unlock_irqrestore(&rtl_l2_lock, flags);
\t}
\tmutex_unlock(&p->tbl_lock);
\tif (err)
\t\tdev_err(p->dev, "internal switch VLAN/NETIF setup failed: %d\\n", err);

\t/* PVID: Port 0 = VID 2 (WAN), Ports 1..4 = VID 1 (LAN) */
\twritel((1u << 12) | 2u, sw + 0x4a08);
\twritel(0x00001001, sw + 0x4a0c);
\twritel((readl(sw + 0x4a10) & ~0xfffu) | 1u, sw + 0x4a10);

\tnetdev_info(p->ndev, "internal 5-port 10/100 switch ready: LAN=P1..4(VLAN1) WAN=P0(VLAN2) PITCR=0x%08x\\n",
\t\t    readl(sw + 0x4100));
}

"""
assert old in eth_text, "applyFwd_store anchor not found"
eth_text = eth_text.replace(old, impl + old, 1)

# 6. rtl_eth_probe: register the internal switch as a DSA switch when
# the DT carries a `ports` child (A604MU). eth0 stays the DSA conduit;
# DSA creates wan/lan1-lan4 user ports. Failure is fatal (no fallback).
old = """\tret = devm_register_netdev(&pdev->dev, ndev);
\tif (ret)
\t\treturn ret;"""
new = """\tret = devm_register_netdev(&pdev->dev, ndev);
\tif (ret)
\t\treturn ret;

\t{
\t\tstruct device_node *ports_np;

\t\t/* The MDIO scan in dsa_register_switch needs the switch
\t\t * clock on (rtl_open enables it later, too late). */
\t\twritel(readl(p->sysreg + CLK_MANAGE) | CLK_MANAGE_SWITCH,
\t\t       p->sysreg + CLK_MANAGE);
\t\tports_np = of_get_child_by_name(pdev->dev.of_node, "ports");
\t\tif (ports_np) {
\t\t\tstruct dsa_switch *ds;

\t\t\tof_node_put(ports_np);
\t\t\tds = devm_kzalloc(&pdev->dev, sizeof(*ds), GFP_KERNEL);
\t\t\tif (!ds)
\t\t\t\treturn -ENOMEM;
\t\t\tds->dev = &pdev->dev;
\t\t\tds->priv = p;
\t\t\tds->ops = &rtl_dsa_ops;
\t\t\t/* 5 user ports (0..4) + CPU port at index 5. */
\t\t\tds->num_ports = RTL_NPORTS + 1;
\t\t\tret = dsa_register_switch(ds);
\t\t\tif (ret)
\t\t\t\treturn dev_err_probe(&pdev->dev, ret,
\t\t\t\t\t\t     "internal switch DSA registration failed");
\t\t\tp->dsa_ds = ds;
\t\t\tdev_info(&pdev->dev,
\t\t\t\t "internal switch registered as DSA (wan/lan1-lan4)\\n");
\t\t}
\t}

\t/* Only publish for rtl819x_wifi_sta_l2_sync once registration has
\t * succeeded: every return above frees p via devm, so publishing
\t * earlier would leave a dangling pointer. */
\trtl_l2_eth = p;"""
assert old in eth_text, "rtl_eth_probe register anchor not found"
eth_text = eth_text.replace(old, new, 1)

# --- A604MU: Linux DSA switch driver for the on-chip 5-port switch ---
# eth0 is the DSA conduit; this registers the switch core (swcore) as a
# dsa_switch so DSA creates wan (port 0) + lan1-lan4 (ports 1-4) user
# ports. TX/RX already use the RTL8_4 tag (descriptor port mask on TX,
# spa in the injected tag on RX), so no conduit datapath change is needed.
# Switch programming happens in rtl_open (rings armed), not in setup.
# shortcut: FDB/MDB/ageing/PHY ops return -EOPNOTSUPP -- hardware
# learning + unknown-to-CPU forwarding covers the default bridge setup.
old = "module_platform_driver(rtl_eth_driver);"
new = """/* A604MU: DSA ops for the on-chip 5-port 10/100 switch. */
static enum dsa_tag_protocol rtl_dsa_get_tag_protocol(struct dsa_switch *ds,
\t\t\t\t\t\t      int port,
\t\t\t\t\t\t      enum dsa_tag_protocol mprot)
{
\treturn DSA_TAG_PROTO_RTL8_4;
}

static int rtl_dsa_change_tag_protocol(struct dsa_switch *ds,
\t\t\t\t       enum dsa_tag_protocol proto)
{
\t/* The DT CPU port selects rtl8_4 explicitly; DSA refuses the
\t * registration without this op ("Tag protocol cannot be modified").
\t * Only RTL8_4 is supported (see rtl_dsa_get_tag_protocol). */
\tif (proto != DSA_TAG_PROTO_RTL8_4)
\t\treturn -EOPNOTSUPP;
\treturn 0;
}

static int rtl_dsa_setup(struct dsa_switch *ds)
{
\t/* Do NOT program the switch core here: at probe time the DMA rings
\t * are not armed yet (rtl_dma_enable runs from rtl_open), so enabling
\t * switch TRX here delivers frames to stale ring bases and crashes
\t * on the first frame. rtl_open() calls rtl_internal_switch_init(). */
\tdev_info(ds->dev, "DSA switch setup (deferred to rtl_open)\\n");
\treturn 0;
}

static int rtl_dsa_port_enable(struct dsa_switch *ds, int port,
\t\t\t       struct phy_device *phy)
{
\tstruct rtl_eth *p = ds->priv;

\tif (port >= RTL_NPORTS)
\t\treturn 0; /* CPU port: nothing to enable in the switch core */
\twritel(readl(p->swcore + SW_PORTCFG(port)) | SW_PORTCFG_PHYIF |
\t       SW_PORTCFG_MAC_RESET_L | 0x30, p->swcore + SW_PORTCFG(port));
\treturn 0;
}

static void rtl_dsa_port_disable(struct dsa_switch *ds, int port)
{
\tstruct rtl_eth *p = ds->priv;

\tif (port >= RTL_NPORTS)
\t\treturn;
\twritel(readl(p->swcore + SW_PORTCFG(port)) &
\t       ~(SW_PORTCFG_PHYIF | 0x30), p->swcore + SW_PORTCFG(port));
}

static void rtl_dsa_port_stp_state_set(struct dsa_switch *ds, int port,
\t\t\t\t       u8 state)
{
\tstruct rtl_eth *p = ds->priv;

\tif (port >= RTL_NPORTS)
\t\treturn;
\twritel((readl(p->swcore + SW_PORTCFG(port)) & ~0x30) |
\t       ((u32)state << 4), p->swcore + SW_PORTCFG(port));
}

/* Internal PHYs are on the switch MDIO bus: ports 1-4 at the same
 * MDIO address, WAN (port 0) at address 8 (measured on hardware). */
static int rtl_dsa_phy_addr(int port)
{
\treturn port == 0 ? 8 : port;
}

static int rtl_dsa_phy_read(struct dsa_switch *ds, int port, int regnum)
{
\tstruct rtl_eth *p = ds->priv;

\tif (port >= RTL_NPORTS)
\t\treturn -ENODEV;
\treturn rtl_mdio_read(p, rtl_dsa_phy_addr(port), regnum);
}

static int rtl_dsa_phy_write(struct dsa_switch *ds, int port,
\t\t\t     int regnum, u16 val)
{
\tstruct rtl_eth *p = ds->priv;

\tif (port >= RTL_NPORTS)
\t\treturn -ENODEV;
\trtl_mdio_write(p, rtl_dsa_phy_addr(port), regnum, val);
\treturn 0;
}

static void rtl_dsa_phylink_get_caps(struct dsa_switch *ds, int port,
\t\t\t\t     struct phylink_config *config)
{
\t/* The internal PHYs report possible interfaces (MII/RMII/GMII);
\t * without them phylink_validate_phy rejects the INTERNAL mode
\t * (empty interface intersection). */
\t__set_bit(PHY_INTERFACE_MODE_INTERNAL, config->supported_interfaces);
\t__set_bit(PHY_INTERFACE_MODE_MII, config->supported_interfaces);
\t__set_bit(PHY_INTERFACE_MODE_RMII, config->supported_interfaces);
\t__set_bit(PHY_INTERFACE_MODE_GMII, config->supported_interfaces);
	/* 10/100 switch MAC: without mac_capabilities, phylink_validate
	 * clears every supported mode and rejects the PHY. */
	config->mac_capabilities = MAC_10 | MAC_100 | MAC_SYM_PAUSE |
				   MAC_ASYM_PAUSE;
}

static int rtl_dsa_set_ageing_time(struct dsa_switch *ds, unsigned int msecs)
{
\treturn -EOPNOTSUPP;
}

static int rtl_dsa_port_vlan_filtering(struct dsa_switch *ds, int port,
\t\t\t\t       bool vlan_filtering,
\t\t\t\t       struct netlink_ext_ack *extack)
{
\t/* Membership/untag live in the VLAN table (vlan_set) and ingress
\t * tagging in the port PVID, so filtering is real once vlan_set
\t * programs both. */
\treturn 0;
}

/* PVCR registers 0x4a08/0x4a0c/0x4a10 hold two 12-bit PVIDs each
 * (port p: register p/2, shift (p%2)*12), as in rtl_internal_switch_init. */
static u16 rtl_dsa_port_pvid_get(struct rtl_eth *p, int port)
{
\treturn (readl(p->swcore + 0x4a08 + (port / 2) * 4) >> ((port % 2) * 12)) & 0xfffu;
}

static void rtl_dsa_port_pvid_set(struct rtl_eth *p, int port, u16 vid)
{
\tvoid __iomem *reg = p->swcore + 0x4a08 + (port / 2) * 4;
\tunsigned int shift = (port % 2) * 12;

\twritel((readl(reg) & ~(0xfffu << shift)) | ((vid & 0xfffu) << shift), reg);
}

static int rtl_dsa_port_vlan_set(struct dsa_switch *ds, int port,
\t\t\t\t u16 vid, bool untagged, bool pvid, bool add)
{
\tstruct rtl_eth *p = ds->priv;
\tu32 entry[3] = { 0 };
\tu32 swtcr0;
\tunsigned long flags;
\tint err;

\tif (port > RTL_NPORTS || vid == 0 || vid > 4095)
\t\treturn -EINVAL;
\t/* WAN (port 0) must stay on VLAN 2 only: DSA assigns a default
\t * VLAN 1 to standalone ports, but the hardware PVID for port 0
\t * is 2 -- accept the request without touching the table. */
\tif (port == 0 && vid == 1)
\t\treturn 0;

\tmutex_lock(&p->tbl_lock);
\tspin_lock_irqsave(&rtl_l2_lock, flags);
\terr = rtl_tbl_rd(p->tbl, RTL_TBL_ADDR(RTL_TBL_VLAN, vid), entry, 3);
\tif (!err) {
\t\t/* CPU port (index RTL_NPORTS) is hardware extension bit 8. */
\t\tu32 hwport = (port == RTL_NPORTS) ? 8 : port;
\t\tu32 member = 1u << hwport;
\t\tu32 untag = 1u << (hwport + 9);

\t\tif (add) {
\t\t\tentry[0] |= member;
\t\t\tif (untagged)
\t\t\t\tentry[0] |= untag;
\t\t\telse
\t\t\t\tentry[0] &= ~untag;
\t\t} else {
\t\t\tentry[0] &= ~member;
\t\t\tentry[0] &= ~untag;
\t\t}
\t\terr = rtl_tlu_stop(p->swcore, &swtcr0);
\t\tif (!err) {
\t\t\terr = rtl_tbl_wr(p->swcore,
\t\t\t\t\t RTL_TBL_ADDR(RTL_TBL_VLAN, vid),
\t\t\t\t\t entry, 3);
\t\t\trtl_tlu_start(p->swcore, swtcr0);
\t\t}
\t}
\tspin_unlock_irqrestore(&rtl_l2_lock, flags);
\tmutex_unlock(&p->tbl_lock);

\t/* Untagged ingress must be tagged with the port PVID, not just
\t * listed as untagged in the VLAN table. On deletion or PVID removal, restore the
\t * default PVID (WAN=2, LAN=1) only if this vid was the PVID. */
\tif (!err && port < RTL_NPORTS) {
\t\tif (add && pvid)
\t\t\trtl_dsa_port_pvid_set(p, port, vid);
\t\telse if (rtl_dsa_port_pvid_get(p, port) == vid)
\t\t\trtl_dsa_port_pvid_set(p, port, port == 0 ? 2 : 1);
\t}
\treturn err;
}

static int rtl_dsa_port_vlan_add(struct dsa_switch *ds, int port,
\t\t\t\t const struct switchdev_obj_port_vlan *vlan,
\t\t\t\t struct netlink_ext_ack *extack)
{
\treturn rtl_dsa_port_vlan_set(ds, port, vlan->vid,
\t\t\t\t     vlan->flags & BRIDGE_VLAN_INFO_UNTAGGED,
\t\t\t\t     vlan->flags & BRIDGE_VLAN_INFO_PVID,
\t\t\t\t     true);
}

static int rtl_dsa_port_vlan_del(struct dsa_switch *ds, int port,
\t\t\t\t const struct switchdev_obj_port_vlan *vlan)
{
\treturn rtl_dsa_port_vlan_set(ds, port, vlan->vid, false, false, false);
}

static const struct dsa_switch_ops rtl_dsa_ops = {
\t.get_tag_protocol = rtl_dsa_get_tag_protocol,
\t.change_tag_protocol = rtl_dsa_change_tag_protocol,
\t.setup = rtl_dsa_setup,
\t.port_enable = rtl_dsa_port_enable,
\t.port_disable = rtl_dsa_port_disable,
\t.port_stp_state_set = rtl_dsa_port_stp_state_set,
\t.set_ageing_time = rtl_dsa_set_ageing_time,
\t.port_vlan_filtering = rtl_dsa_port_vlan_filtering,
\t.port_vlan_add = rtl_dsa_port_vlan_add,
\t.port_vlan_del = rtl_dsa_port_vlan_del,
\t.phylink_get_caps = rtl_dsa_phylink_get_caps,
\t.phy_read = rtl_dsa_phy_read,
\t.phy_write = rtl_dsa_phy_write,
};

module_platform_driver(rtl_eth_driver);"""
assert old in eth_text, "module_platform_driver anchor not found"
eth_text = eth_text.replace(old, new, 1)

# --- A604MU: WiFi STA <-> on-chip switch L2 sync (called by rtl8192cd) ---
# rtl8192cd calls rtl819x_wifi_sta_l2_sync(mac, add) on STA assoc/disassoc to
# register/unregister the STA MAC as a static L2 entry on the CPU port (6), so
# unicast/DHCP reaches wireless clients instead of being mislearned on a LAN
# port. fid 0 = LAN client (matches hwnat's client entry). Standalone (no hwnat
# save/restore) so NAT teardown cannot drop STA entries. Needs HW validation.

# global declaration before the probe (probe assigns it)
old = "static int rtl_eth_probe(struct platform_device *pdev)"
new = ("static struct rtl_eth *rtl_l2_eth;\n\n"
       "int rtl819x_wifi_sta_l2_sync(const unsigned char *mac, int add);\n\n"
       "static int rtl_eth_probe(struct platform_device *pdev)")
assert old in eth_text, "rtl_eth_probe anchor not found"
eth_text = eth_text.replace(old, new, 1)

# The global is published after devm_register_netdev / DSA registration
# in the block above, not here: probe returns between the two would free
# p via devm and leave rtl_l2_eth dangling.

# the sync function + export, just before the platform driver registration
old = "module_platform_driver(rtl_eth_driver);"
new = r'''/* A604MU: WiFi STA <-> on-chip switch L2 sync (rtl8192cd wireless driver). */
int rtl819x_wifi_sta_l2_sync(const unsigned char *mac, int add)
{
	/* A roaming client may be associated with two radios at once. */
	static u8 refs[256][4];
	struct rtl_eth *p = rtl_l2_eth;
	u32 entry[8], old[8], swtcr0;
	u8 row = mac[0] ^ mac[1] ^ mac[2] ^ mac[3] ^ mac[4] ^ mac[5];
	unsigned long flags;
	int col, found = -1, empty = -1, slot, err;

	if (!p)
		return -ENODEV;

	spin_lock_irqsave(&rtl_l2_lock, flags);

	for (col = 0; col < 4; col++) {
		u32 index = (row << 2) | col;
		err = rtl_tbl_rd(p->tbl, RTL_TBL_ADDR(RTL_TBL_L2, index), old, 8);
		if (err) {
			spin_unlock_irqrestore(&rtl_l2_lock, flags);
			return err;
		}
		if (!memchr_inv(old, 0, sizeof(old))) {
			if (empty < 0)
				empty = col;
			continue;
		}
		if (old[0] == (((u32)mac[1] << 24) | ((u32)mac[2] << 16) |
			       ((u32)mac[3] << 8) | mac[4]) &&
		    (old[1] & 0xff) == mac[0]) {
			found = col;
			break;
		}
	}

	slot = (found >= 0) ? found : empty;
	err = 0;
	if (found < 0 && !add)
		goto unlock;
	if (slot < 0) {
		err = -ENOSPC;
		goto unlock;
	}

	/* Only release entries installed as static CPU destinations. */
	if (found < 0 || !(old[1] & BIT(18)) || !(old[1] & BIT(14)))
		refs[row][slot] = 0;
	if (!add && !refs[row][slot])
		goto unlock;
	if (add && refs[row][slot]) {
		if (refs[row][slot] == 255)
			err = -EOVERFLOW;
		else
			refs[row][slot]++;
		goto unlock;
	}
	if (!add && --refs[row][slot])
		goto unlock;

	err = rtl_tlu_stop(p->swcore, &swtcr0);
	if (err)
		goto unlock;
	memset(entry, 0, sizeof(entry));
	if (add) {
		entry[0] = ((u32)mac[1] << 24) | ((u32)mac[2] << 16) |
			   ((u32)mac[3] << 8) | mac[4];
		entry[1] = mac[0] | ((u32)BIT(6) << 8) | BIT(18) |
			   (3u << 19) | BIT(22);
	}
	err = rtl_tbl_wr(p->swcore, RTL_TBL_ADDR(RTL_TBL_L2, (row << 2) | slot),
			 entry, 8);
	if (!err && add)
		refs[row][slot] = 1;

	rtl_tlu_start(p->swcore, swtcr0);
unlock:
	spin_unlock_irqrestore(&rtl_l2_lock, flags);
	return err;
}
EXPORT_SYMBOL_GPL(rtl819x_wifi_sta_l2_sync);

module_platform_driver(rtl_eth_driver);'''
assert old in eth_text, "module_platform_driver anchor not found"
eth_text = eth_text.replace(old, new, 1)

eth.write_text(eth_text)

# --- image/Makefile ----------------------------------------------------------
mk = RTL / "image/Makefile"
text = mk.read_text()
anchor = "TARGET_DEVICES += rtl8197f\n"
assert anchor in text, "rtl8197f device anchor not found"
addition = anchor + '''
define Build/a604mu-factory
\tpython3 ./a604mu-factory.py \\
\t\t--input "$@" \\
\t\t--output "$@.new" \\
\t\t--report "$@.selfcheck.txt"
\tmv "$@.new" "$@"
\tcp "$@.selfcheck.txt" "$(BIN_DIR)/$(DEVICE_IMG_PREFIX)-factory.bin.selfcheck.txt"
endef

define Build/a604mu-sysupgrade
\tpython3 ./a604mu-factory.py \\
\t\t--input "$@" \\
\t\t--output "$@.factory" \\
\t\t--report "$@.selfcheck.txt"
\tdd if="$@.factory" of="$@.new" bs=65536 skip=4
\trm -f "$@.factory" "$@.selfcheck.txt"
\tmv "$@.new" "$@"
endef

define Device/iptime_a604mu
  DEVICE_VENDOR := ipTIME
  DEVICE_MODEL := A604MU
  DEVICE_DTS := rtl8197f-a604mu
  IMAGE_SIZE := 7936k
  KERNEL_SIZE := 2816k
  KERNEL := kernel-bin | append-dtb | lzma | loader-kernel
  DEVICE_PACKAGES := dnsmasq kmod-rtl8192cd
  IMAGES := sysupgrade.bin factory.bin
  IMAGE/sysupgrade.bin := append-kernel | pad-to $$(KERNEL_SIZE) | \\
\tappend-rootfs | pad-rootfs | check-size | a604mu-sysupgrade | append-metadata
  IMAGE/factory.bin := append-kernel | pad-to $$(KERNEL_SIZE) | \\
\tappend-rootfs | pad-rootfs | check-size | a604mu-factory
  DEFAULT := n
endef
TARGET_DEVICES += iptime_a604mu
'''
text = text.replace(anchor, addition, 1)
mk.write_text(text)

# --- base-files/lib/upgrade/platform.sh ---------------------------------------
psh = RTL / "base-files/lib/upgrade/platform.sh"
text = psh.read_text()
old = '''	board="$(board_name)"
	[ "$board" = "realtek,rtl8197f" ] || {
		echo "Sysupgrade is not supported on $board."
		return 1
	}
'''
new = '''	board="$(board_name)"
	[ "$board" = "realtek,rtl8197f" ] || [ "$board" = "iptime,a604mu" ] || {
		echo "Sysupgrade is not supported on $board."
		return 1
	}

	case "$board" in
	realtek,rtl8197f) expected_product=61323030346d0000 ;;
	iptime,a604mu) expected_product=613630346d750000 ;;
	esac
'''
assert old in text, "platform.sh board check not found"
text = text.replace(old, new, 1)
old = '''	[ "$product" = "61323030346d0000" ] || {
		echo "RTL8197F sysupgrade image has no valid product header."
		return 1
	}
'''
new = '''	[ "$product" = "$expected_product" ] || {
		echo "$board sysupgrade image has no valid product header."
		return 1
	}
'''
assert old in text, "platform.sh product check not found"
text = text.replace(old, new, 1)
old = '''	board="$(board_name)"
	[ "$board" = "realtek,rtl8197f" ] || exit 1
'''
new = '''	board="$(board_name)"
	[ "$board" = "realtek,rtl8197f" ] || [ "$board" = "iptime,a604mu" ] || exit 1
'''
assert old in text, "platform.sh do_upgrade board check not found"
text = text.replace(old, new, 1)

# Make upgrade script messages board-neutral.
old = 'Unexpected RTL8197F MTD layout.'
new = 'Unexpected MTD layout for $board.'
assert old in text, "platform.sh MTD message not found"
text = text.replace(old, new)
old = 'RTL8197F sysupgrade image'
new = '$board sysupgrade image'
assert old in text, "platform.sh image messages not found"
text = text.replace(old, new)
psh.write_text(text)

# --- package/base-files/files/etc/board.d/99-default_network ------------------
net = tree / "package/base-files/files/etc/board.d/99-default_network"
text = net.read_text()
old = """realtek,rtl8197f)
	ucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "wan"
	ucidef_set_country KR
	;;"""
new = """realtek,rtl8197f)
	ucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "wan"
	ucidef_set_country KR
	;;
iptime,a604mu)
	ucidef_set_interfaces_lan_wan "lan1 lan2 lan3 lan4" "wan"
	ucidef_set_country KR
	;;"""
assert old in text, "99-default_network board case not found"
text = text.replace(old, new, 1)
net.write_text(text)

print("A604MU support applied to", tree)
