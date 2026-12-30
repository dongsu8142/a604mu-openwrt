// SPDX-License-Identifier: GPL-2.0
/*
 * Platform device for DMA allocations.
 *
 * Vendor code allocates the RX ring with dma_alloc_coherent(NULL, ...).
 * Realtek's 4.4 kernel allowed NULL, whereas Linux 6.18 dereferences
 * dev->coherent_dma_mask immediately and oopses.
 *
 * The integrated 2.4 GHz radio sits on the SoC bus without a PCI device, so
 * we register a minimal platform device with a 32-bit DMA mask and pass it
 * instead of NULL (allocating uncached KSEG1 memory on non-coherent MIPS).
 */
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/dma-mapping.h>

static struct platform_device *rtl_dma_pdev;

struct device *rtl_dma_dev(void)
{
	return rtl_dma_pdev ? &rtl_dma_pdev->dev : NULL;
}

int rtl_dma_dev_init(void)
{
	struct platform_device_info info = {
		.name		= "rtl8192cd-dma",
		.id		= PLATFORM_DEVID_NONE,
		.dma_mask	= DMA_BIT_MASK(32),
	};
	int rc;

	rtl_dma_pdev = platform_device_register_full(&info);
	if (IS_ERR(rtl_dma_pdev)) {
		rc = PTR_ERR(rtl_dma_pdev);
		rtl_dma_pdev = NULL;
		pr_err("rtl8192cd: DMA device register failed (%d)\n", rc);
		return rc;
	}
	rc = dma_set_mask_and_coherent(&rtl_dma_pdev->dev, DMA_BIT_MASK(32));
	if (rc) {
		pr_err("rtl8192cd: DMA mask failed (%d)\n", rc);
		platform_device_unregister(rtl_dma_pdev);
		rtl_dma_pdev = NULL;
		return rc;
	}
	pr_info("rtl8192cd: DMA device ready\n");
	return 0;
}

void rtl_dma_dev_exit(void)
{
	if (rtl_dma_pdev) {
		platform_device_unregister(rtl_dma_pdev);
		rtl_dma_pdev = NULL;
	}
}
