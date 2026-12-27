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

# --- rtl8192fe vendor Wi-Fi: netifd handler + radio detection + rtlmib tool ---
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
# the rtl8192cd patches (200..206), ubus iwinfo fails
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
iwinfo_mk.write_text(iwinfo_mk_text)

# --- rtl8197f/config-6.18: enable GPIO LEDs + Linux 6.18.68 Kconfig symbol ---
kcfg = RTL / "rtl8197f/config-6.18"
kcfg_text = kcfg.read_text()
for sym in ("CONFIG_LEDS_GPIO=y", "CONFIG_ARCH_FORCE_MAX_ORDER=10"):
    if sym not in kcfg_text:
        kcfg_text += f"\n{sym}\n"
kcfg.write_text(kcfg_text)

# --- rtl8197f_eth.c: internal 5-port 10/100 switch + WAN/LAN split (eth0/eth1)
eth = RTL / "files/drivers/net/ethernet/realtek/rtl8197f_eth.c"
eth_text = eth.read_text()

# 1. struct rtl_eth: add internal_switch flag and wan_ndev
old = "\tbool dma_on;\t\t\t/* CPU-NIC DMA engine enabled (runtime-gated) */\n};"
new = ("\tbool dma_on;\t\t\t/* CPU-NIC DMA engine enabled (runtime-gated) */\n"
       "\tbool internal_switch;\t\t/* on-chip 5-port FE switch (no ext DSA) */\n"
       "\tstruct net_device *wan_ndev;\t/* Port 0 WAN netdev (eth1) */\n"
       "};\n\n"
       "struct rtl_wan_priv {\n"
       "\tstruct rtl_eth *parent;\n"
       "};")
assert old in eth_text, "rtl_eth struct anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 1b. rtl_tx_reap: wake both LAN (ndev) and WAN (wan_ndev) TX queues under tx_lock
old = """\tspin_unlock(&p->tx_lock);

\tif (netif_queue_stopped(p->ndev)) {
\t\tp->tx_wakes++;
\t\tnetif_wake_queue(p->ndev);
\t}"""
new = """\tif (((p->tx_head + 1) % RTL_RING_SIZE) != p->tx_tail) {
\t\tif (netif_queue_stopped(p->ndev)) {
\t\t\tp->tx_wakes++;
\t\t\tnetif_wake_queue(p->ndev);
\t\t}
\t\tif (p->wan_ndev && netif_running(p->wan_ndev) &&
\t\t    netif_queue_stopped(p->wan_ndev)) {
\t\t\tp->tx_wakes++;
\t\t\tnetif_wake_queue(p->wan_ndev);
\t\t}
\t}
\tspin_unlock(&p->tx_lock);"""
assert old in eth_text, "rtl_tx_reap wake anchor not found"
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

# 2. rtl_rx_poll: skip RTL8_4 DSA tag injection and route spa==0 to eth1 (WAN)
old = """\t\t\t\t\tskb_push(skb, RTL8_4_TAG_LEN);
\t\t\t\t\tmemmove(skb->data, skb->data + RTL8_4_TAG_LEN,
\t\t\t\t\t\t2 * ETH_ALEN);
\t\t\t\t\tskb->data[12] = RTL8_4_ETHERTYPE >> 8;
\t\t\t\t\tskb->data[13] = RTL8_4_ETHERTYPE & 0xff;
\t\t\t\t\tskb->data[14] = RTL8_4_PROTOCOL;
\t\t\t\t\tskb->data[15] = 0;
\t\t\t\t\tskb->data[16] = 0;
\t\t\t\t\tskb->data[17] = 0;
\t\t\t\t\tskb->data[18] = 0;
\t\t\t\t\tskb->data[19] = p->rx_last_spa;
\t\t\t\t\tlen += RTL8_4_TAG_LEN;
\t\t\t\t\tskb->protocol = eth_type_trans(skb, p->ndev);"""
new = """\t\t\t\t\tstruct net_device *rx_dev = p->ndev;

\t\t\t\t\tif (p->internal_switch) {
\t\t\t\t\t\tif (p->rx_last_spa == 0 && p->wan_ndev &&
\t\t\t\t\t\t    netif_running(p->wan_ndev))
\t\t\t\t\t\t\trx_dev = p->wan_ndev;
\t\t\t\t\t} else {
\t\t\t\t\t\tskb_push(skb, RTL8_4_TAG_LEN);
\t\t\t\t\t\tmemmove(skb->data, skb->data + RTL8_4_TAG_LEN,
\t\t\t\t\t\t\t2 * ETH_ALEN);
\t\t\t\t\t\tskb->data[12] = RTL8_4_ETHERTYPE >> 8;
\t\t\t\t\t\tskb->data[13] = RTL8_4_ETHERTYPE & 0xff;
\t\t\t\t\t\tskb->data[14] = RTL8_4_PROTOCOL;
\t\t\t\t\t\tskb->data[15] = 0;
\t\t\t\t\t\tskb->data[16] = 0;
\t\t\t\t\t\tskb->data[17] = 0;
\t\t\t\t\t\tskb->data[18] = 0;
\t\t\t\t\t\tskb->data[19] = p->rx_last_spa;
\t\t\t\t\t\tlen += RTL8_4_TAG_LEN;
\t\t\t\t\t}
\t\t\t\t\tskb->protocol = eth_type_trans(skb, rx_dev);"""
assert old in eth_text, "rtl_rx_poll tag anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = """\t\t\t\t\tp->ndev->stats.rx_packets++;
\t\t\t\t\tp->ndev->stats.rx_bytes += len;"""
new = """\t\t\t\t\trx_dev->stats.rx_packets++;
\t\t\t\t\trx_dev->stats.rx_bytes += len;"""
assert old in eth_text, "rtl_rx_poll stats anchor not found"
eth_text = eth_text.replace(old, new, 1)

# 3. rtl_start_xmit: split helper so eth0 sends to LAN1-4 (0x1e) and eth1 to WAN (0x01)
old = """static netdev_tx_t rtl_start_xmit(struct sk_buff *skb, struct net_device *ndev)
{
\tstruct rtl_eth *p = netdev_priv(ndev);
\tunsigned int idx, next, len;
\tu16 port_mask = 1;"""
new = """static netdev_tx_t rtl_xmit_port(struct sk_buff *skb, struct net_device *ndev,
\t\t\t\t struct rtl_eth *p, u16 fixed_port_mask)
{
\tunsigned int idx, next, len;
\tu16 port_mask = fixed_port_mask ? fixed_port_mask : 1;"""
assert old in eth_text, "rtl_start_xmit header anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = """\tif (likely(skb->len >= ETH_HLEN + RTL8_4_TAG_LEN &&
\t\t   skb->data[12] == (RTL8_4_ETHERTYPE >> 8) &&
\t\t   skb->data[13] == (RTL8_4_ETHERTYPE & 0xff) &&
\t\t   skb->data[14] == RTL8_4_PROTOCOL)) {"""
new = """\tif (p->internal_switch) {
\t\t/* fixed_port_mask selects LAN (0x1e) or WAN (0x01) */
\t} else if (likely(skb->len >= ETH_HLEN + RTL8_4_TAG_LEN &&
\t\t   skb->data[12] == (RTL8_4_ETHERTYPE >> 8) &&
\t\t   skb->data[13] == (RTL8_4_ETHERTYPE & 0xff) &&
\t\t   skb->data[14] == RTL8_4_PROTOCOL)) {"""
assert old in eth_text, "rtl_start_xmit tag anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = """\tndev->stats.tx_packets++;
\tndev->stats.tx_bytes += skb->len;
\treturn NETDEV_TX_OK;
}"""
new = """\tndev->stats.tx_packets++;
\tndev->stats.tx_bytes += skb->len;
\treturn NETDEV_TX_OK;
}

static netdev_tx_t rtl_start_xmit(struct sk_buff *skb, struct net_device *ndev)
{
\tstruct rtl_eth *p = netdev_priv(ndev);

\treturn rtl_xmit_port(skb, ndev, p, p->internal_switch ? 0x1e : 0);
}

static int rtl_wan_open(struct net_device *ndev)
{
\tnetif_start_queue(ndev);
\treturn 0;
}

static int rtl_wan_stop(struct net_device *ndev)
{
\tnetif_stop_queue(ndev);
\treturn 0;
}

static netdev_tx_t rtl_wan_start_xmit(struct sk_buff *skb,
\t\t\t\t      struct net_device *ndev)
{
\tstruct rtl_wan_priv *wp = netdev_priv(ndev);

\treturn rtl_xmit_port(skb, ndev, wp->parent, 0x01);
}

static const struct net_device_ops rtl_wan_netdev_ops = {
\t.ndo_open = rtl_wan_open,
\t.ndo_stop = rtl_wan_stop,
\t.ndo_start_xmit = rtl_wan_start_xmit,
};

#ifdef CONFIG_NET_POLL_CONTROLLER
static void rtl_poll_controller(struct net_device *ndev)
{
\tstruct rtl_eth *p = netdev_priv(ndev);

\trtl_tx_reap(p);
}
#endif"""
assert old in eth_text, "rtl_start_xmit tail anchor not found"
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
       "static void rtl_internal_switch_init(struct rtl_eth *p);")
assert old in eth_text, "rtl_apply_a decl anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = "\trtl_apply_a(p);\n\trtl_apply_fwd(p);"
new = """\tif (p->internal_switch) {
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
\tconst u8 *wan_mac = p->wan_ndev ? p->wan_ndev->dev_addr : lan_mac;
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

# 6. rtl_eth_probe: read realtek,internal-switch and register eth1 (WAN)
old = "\tp->irq = -1;"
new = ("\tp->irq = -1;\n"
       "\tp->internal_switch = of_property_read_bool(pdev->dev.of_node,\n"
       "\t\t\t\t\t\t   \"realtek,internal-switch\");")
assert old in eth_text, "rtl_eth_probe anchor not found"
eth_text = eth_text.replace(old, new, 1)

old = """\tret = devm_register_netdev(&pdev->dev, ndev);
\tif (ret)
\t\treturn ret;"""
new = """\tret = devm_register_netdev(&pdev->dev, ndev);
\tif (ret)
\t\treturn ret;

\tif (p->internal_switch) {
\t\tstruct net_device *wan;
\t\tstruct rtl_wan_priv *wp;
\t\tu8 wan_mac[ETH_ALEN];

\t\twan = devm_alloc_etherdev(&pdev->dev, sizeof(*wp));
\t\tif (!wan)
\t\t\treturn -ENOMEM;
\t\tSET_NETDEV_DEV(wan, &pdev->dev);
\t\twp = netdev_priv(wan);
\t\twp->parent = p;
\t\tether_addr_copy(wan_mac, ndev->dev_addr);
\t\teth_addr_inc(wan_mac);
\t\teth_hw_addr_set(wan, wan_mac);
\t\twan->netdev_ops = &rtl_wan_netdev_ops;
\t\twan->hw_features = ndev->hw_features & ~NETIF_F_HW_TC;
\t\twan->features = ndev->features & ~NETIF_F_HW_TC;
\t\tret = devm_register_netdev(&pdev->dev, wan);
\t\tif (ret)
\t\t\treturn ret;
\t\tp->wan_ndev = wan;
\t}"""
assert old in eth_text, "rtl_eth_probe register anchor not found"
eth_text = eth_text.replace(old, new, 1)

# --- A604MU: WiFi STA <-> on-chip switch L2 sync (called by rtl8192fe) ---
# rtl8192fe calls rtl819x_wifi_sta_l2_sync(mac, add) on STA assoc/disassoc to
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

# assign the global once the table base is mapped
old = "\tp->tbl = devm_ioremap(&pdev->dev, 0x1b000000, 0x100000);"
new = old + "\n\trtl_l2_eth = p;"
assert old in eth_text, "probe tbl anchor not found"
eth_text = eth_text.replace(old, new, 1)

# the sync function + export, just before the platform driver registration
old = "module_platform_driver(rtl_eth_driver);"
new = r'''/* A604MU: WiFi STA <-> on-chip switch L2 sync (rtl8192fe wireless driver). */
int rtl819x_wifi_sta_l2_sync(const unsigned char *mac, int add)
{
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
		rtl_tbl_rd(p->tbl, RTL_TBL_ADDR(RTL_TBL_L2, index), old, 8);
		if (old[0] == (((u32)mac[1] << 24) | ((u32)mac[2] << 16) |
			       ((u32)mac[3] << 8) | mac[4]) &&
		    (old[1] & 0xff) == mac[0]) {
			found = col;
			break;
		}
		if (empty < 0 && !memchr_inv(old, 0, sizeof(old)))
			empty = col;
	}

	err = rtl_tlu_stop(p->swcore, &swtcr0);
	if (err) {
		spin_unlock_irqrestore(&rtl_l2_lock, flags);
		return err;
	}

	slot = (found >= 0) ? found : empty;
	if ((add && slot < 0) || (!add && found < 0)) {
		rtl_tlu_start(p->swcore, swtcr0);
		spin_unlock_irqrestore(&rtl_l2_lock, flags);
		return (add && slot < 0) ? -ENOSPC : 0;
	}

	memset(entry, 0, sizeof(entry));
	if (add) {
		entry[0] = ((u32)mac[1] << 24) | ((u32)mac[2] << 16) |
			   ((u32)mac[3] << 8) | mac[4];
		entry[1] = mac[0] | ((u32)BIT(6) << 8) | BIT(18) |
			   (3u << 19) | BIT(22);
	}
	rtl_tbl_wr(p->swcore, RTL_TBL_ADDR(RTL_TBL_L2, (row << 2) | slot),
		   entry, 8);

	rtl_tlu_start(p->swcore, swtcr0);
	spin_unlock_irqrestore(&rtl_l2_lock, flags);
	return 0;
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
  DEVICE_PACKAGES := dnsmasq kmod-rtl8192fe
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
	ucidef_set_interfaces_lan_wan 'eth0' 'eth1'
	ucidef_set_country KR
	;;"""
assert old in text, "99-default_network board case not found"
text = text.replace(old, new, 1)
net.write_text(text)

print("A604MU support applied to", tree)
