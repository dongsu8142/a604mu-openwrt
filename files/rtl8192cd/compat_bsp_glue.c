// SPDX-License-Identifier: GPL-2.0
/*
 * Small helpers that come from Realtek's vendor BSP kernel and are absent
 * in upstream Linux 6.18.
 *
 * Everything here is data or stubs for paths not needed during normal bring-up.
 */
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/printk.h>
#include <linux/delay.h>

/*
 * UART0 RX/TX register addresses. Realtek's kernel selects them at boot by
 * chip ID: offset by 0x24 on 8197F, zero on 8197F-VG (ID 0x8197_0000).
 * Only used by factory MP mode (8192cd_mp.c), which is not enabled here;
 * defaults are still set to valid values.
 */
unsigned int bsp_uart0_rbr = 0xB8147000;	/* BSP_UART0_RBR_8197F_VG */
unsigned int bsp_uart0_thr = 0xB8147000;	/* BSP_UART0_THR_8197F_VG */

/*
 * Function pointers used by Realtek's 4.4 kernel (CONFIG_RTL_8197F_VG) to
 * access radio-side GPIOs. The driver populates them in gpio_func_ptr_init().
 * Nothing calls them in Linux 6.18; kept for symbol compatibility.
 */
typedef int (*RTLWIFINIC_GPIO_read_ptr_t)(unsigned int);
typedef void (*RTLWIFINIC_GPIO_write_ptr_t)(unsigned int, unsigned int);
RTLWIFINIC_GPIO_read_ptr_t RTLWIFINIC_GPIO_read_ptr;
RTLWIFINIC_GPIO_write_ptr_t RTLWIFINIC_GPIO_write_ptr;

/*
 * PCIe0 bring-up for the 5 GHz PCIe radio.
 *
 * In the vendor tree this lives in the BSP (arch/mips/rtl8197f/pci.c; under
 * __ECOS/__OSK__ in 8192cd_host.c). Linux 6.18 lacks it, so we port it here
 * (including MDIO 0x08=0x3101 PHY reset leaving 0xB8000100 = 0x0B).
 *
 * The kernel PCI bus is not needed: the driver accesses PCIe windows directly
 * (TYPE_PCI_DIRECT: cfg 0xB8B10000, mem 0xB9000000, CPU IRQ 5 via IRR2[23:20]=5,
 * GIMR bit 21).
 *
 * Ordering matters: PCIe registers (0xB8B0xxxx) must only be read AFTER
 * enabling clocks (CLK_MANAGE bits 14/18), otherwise the bus hangs.
 *
 * pcie5g=0 skips PCIe bring-up completely (2.4 GHz only, for debugging).
 */
static int pcie5g = 1;
module_param(pcie5g, int, 0444);
MODULE_PARM_DESC(pcie5g, "1 = bring up PCIe0 + RTL8822BE (5 GHz), 0 = do not touch PCIe");

#define RX_REG32(a)		(*(volatile unsigned int *)(a))
#define RX_SYS_CLK_MANAGE	0xB8000010
#define RX_SYS_ENABLE		0xB8000050	/* bit 1 = card PERST# */
#define RX_SYS_PCIE_PHY		0xB8000100	/* PHY MDIO reset */
#define RX_SYS_HW_STRAP		0xB8000008	/* bit 24 = 40 MHz XTAL */
#define RX_ECO_SN		0xB8000000	/* chip ID */
#define RX_PCIE_RC_CFG		0xB8B00000
#define RX_PCIE_EP_CFG		0xB8B10000
#define RX_PCIE_RC_MDIO		0xB8B01000
#define RX_PCIE_RC_PWRCR	0xB8B01008

static void rx_pcie_mdio_write(unsigned int regaddr, unsigned short val)
{
	volatile int count;

	RX_REG32(RX_PCIE_RC_MDIO) = ((regaddr & 0x1f) << 8) |
				    ((val & 0xffff) << 16) | (1 << 0);
	for (count = 0; count < 5555; count++)
		;	/* vendor delay */
}

static void rx_pcie_phy_reset(void)
{
	RX_REG32(RX_PCIE_RC_PWRCR) = 0x01;	/* bit7 PHY reset=0, bit0 LTSSM=1 */
	RX_REG32(RX_PCIE_RC_PWRCR) = 0x81;	/* bit7 PHY reset=1, bit0 LTSSM=1 */
}

int PCIE_reset_procedure_97F(unsigned int PCIeIdx, unsigned int mdioReset)
{
	volatile int count = 5;

	if (!pcie5g) {
		pr_info("rtl8192cd: PCIe%u: pcie5g=0, 5 GHz skipped\n", PCIeIdx);
		return 0;	/* caller returns -ENODEV; 2.4 GHz stays active */
	}
	if (PCIeIdx != 0) {
		pr_warn("rtl8192cd: PCIe%u: 8197F has only PCIe0\n", PCIeIdx);
		return 0;
	}

	pr_info("rtl8192cd: PCIe0 before: CLK_MANAGE=%08x ENABLE=%08x PCIE_PHY=%08x\n",
		RX_REG32(RX_SYS_CLK_MANAGE), RX_REG32(RX_SYS_ENABLE),
		RX_REG32(RX_SYS_PCIE_PHY));

	/* Turn On PCIE IP */
	RX_REG32(RX_SYS_CLK_MANAGE) |= (1 << 12) | (1 << 13) | (1 << 18);
	RX_REG32(RX_SYS_CLK_MANAGE) |= (1 << 14);
	mdelay(10);

	if (mdioReset) {
		printk("Do MDIO_RESET\n");
		mdelay(10);
		RX_REG32(RX_SYS_PCIE_PHY) = (1 << 3) | (0 << 1) | (0 << 0);	/* mdio reset=0 */
		RX_REG32(RX_SYS_PCIE_PHY) = (1 << 3) | (0 << 1) | (1 << 0);	/* mdio reset=1 */
		RX_REG32(RX_SYS_PCIE_PHY) = (1 << 3) | (1 << 1) | (1 << 0);	/* load_done=1 */
	}

	mdelay(10);
	rx_pcie_phy_reset();
	mdelay(10);

	if (mdioReset) {
		if (RX_REG32(RX_SYS_HW_STRAP) & (1 << 24)) {
			printk("40MHz\n");
			rx_pcie_mdio_write(0x0f, 0x12f6);
			rx_pcie_mdio_write(0x00, 0x0071);
			rx_pcie_mdio_write(0x06, 0x1ac1);
			if ((RX_REG32(RX_ECO_SN) & 0xFFFFF000) == 0x81970000)	/* IS_8197F_VG */
				rx_pcie_mdio_write(0x08, 0x3101);
		} else {
			rx_pcie_mdio_write(0x00, 0x0071);
			rx_pcie_mdio_write(0x06, 0x18c1);
		}
	}

	/* PCIE Host Reset */
	mdelay(10);
	rx_pcie_phy_reset();

	/* PCIe Device Reset (PERST#): spec requires >= 100 ms after power-up */
	RX_REG32(RX_SYS_ENABLE) &= ~(1 << 1);
	mdelay(300);
	RX_REG32(RX_SYS_ENABLE) |= (1 << 1);

	/* Check link: LTSSM = 0x11 (L0) */
	mdelay(10);
	while (--count) {
		mdelay(10);
		if ((RX_REG32(RX_PCIE_RC_CFG + 0x728) & 0x1f) == 0x11)
			break;
	}
	if (count == 0) {
		/* keep clocks enabled so stray RC register reads do not hang the bus */
		printk("PCIE ->  Cannot LinkUP (0x728=%08x)\n",
		       RX_REG32(RX_PCIE_RC_CFG + 0x728));
		return 0;
	}

	RX_REG32(RX_PCIE_RC_CFG + 0x04) = 0x00100007;
	RX_REG32(RX_PCIE_EP_CFG + 0x04) = 0x00100007;
	printk("Find PCIE Port, Device:Vender ID=%x\n", RX_REG32(RX_PCIE_EP_CFG));
	return 1;
}

MODULE_DESCRIPTION("Realtek rtl8192cd 4.0.8.5 (RTL8197F+RTL8822BE), port to Linux 6.18 for A604MU");
