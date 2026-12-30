/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Compatibility shim for kernel symbols removed or renamed in Linux 6.18.
 *
 * Collects miscellaneous compatibility definitions that do not belong in
 * compat_dma.h or compat_timer.h.
 */

#ifndef _RTL8192CD_COMPAT_KERNEL_H
#define _RTL8192CD_COMPAT_KERNEL_H

#include <linux/proc_fs.h>
#include <linux/types.h>

/*
 * The vendor hmac_sha1() (1x_kmsm_hmac.c) collides with the kernel's
 * hmac_sha1() (lib/crypto/sha1.c, different signature) when built-in.
 * Rename the vendor symbol via macro across all driver translation units.
 * The driver does not include <crypto/sha1.h> directly or transitively.
 */
#define hmac_sha1 rtl_hmac_sha1

/*
 * PDE_DATA was renamed to pde_data in Linux 5.17 (same semantics).
 */
#ifndef PDE_DATA
#define PDE_DATA(inode) pde_data(inode)
#endif

/*
 * IPX support and <net/ipx.h> were removed in Linux 5.15. The driver only
 * needs the wire-format header definitions to inspect bridged frames.
 */
#ifndef IPX_NODE_LEN
#define IPX_NODE_LEN 6

struct ipx_address {
	__be32	net;
	__u8	node[IPX_NODE_LEN];
	__be16	sock;
};

struct ipxhdr {
	__be16			ipx_checksum;
#define IPX_NO_CHECKSUM	cpu_to_be16(0xFFFF)
	__be16			ipx_pktsize;
	__u8			ipx_tctrl;
	__u8			ipx_type;
	struct ipx_address	ipx_dest __packed;
	struct ipx_address	ipx_source __packed;
};
#endif /* IPX_NODE_LEN */

/*
 * RTL8197F package/bonding types from the vendor bspchip.h.
 * rtl819x_bond_option() is implemented in arch/mips/realtek/setup.c.
 */
#ifndef BSP_BOND_97FB
#define BSP_BOND_97FB	1
#define BSP_BOND_97FN	2
#define BSP_BOND_97FS	3
#endif

/* ---- Compatibility additions for rtl8192cd 4.0.8.5 ---- */

/*
 * 802.11 Action frame category codes (IEEE 802.11-2016, Table 9-76).
 * Normally provided by <linux/ieee80211.h> via cfg80211; defined here since
 * we build without cfg80211 (matching Linux 6.18 values).
 */
#ifndef WLAN_CATEGORY_HT
#define WLAN_CATEGORY_RADIO_MEASUREMENT	5
#define WLAN_CATEGORY_HT		7
#define WLAN_CATEGORY_WNM		10
#define WLAN_CATEGORY_WNM_UNPROTECTED	11
#endif

/*
 * Realtek's kernel tagged guest-network frames in skb->__unused = 0xe5.
 * Upstream kernels have no such field; drop the tag here (use skb->mark +
 * nftables if guest isolation is needed).
 */
#define RTL_SKB_GUEST_MARK(skb, v)	do { (void)(skb); } while (0)

/*
 * Headroom reservation for RX skbs (RTL_PRIV_DATA_SIZE = 128 in Realtek's
 * kernel; matches vendor comment "dev_alloc_8190_skb: reserve 128").
 */
#ifndef RTL_PRIV_DATA_SIZE
#define RTL_PRIV_DATA_SIZE	128
#endif

/*
 * Since Linux 5.17 dev->dev_addr is const and must be updated via
 * eth_hw_addr_set() so dev_addr_shadow stays in sync and avoids the
 * "Incorrect netdev->dev_addr" warning on unregister.
 */
#include <linux/etherdevice.h>
static inline void rtl_dev_addr_set(struct net_device *dev, const u8 *addr)
{
	eth_hw_addr_set(dev, addr);
}

#endif /* _RTL8192CD_COMPAT_KERNEL_H */
