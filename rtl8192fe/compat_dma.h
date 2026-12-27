/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Compatibility shim for legacy PCI DMA APIs.
 *
 * Linux 5.18 removed the legacy pci_* DMA APIs in favor of generic dma_*.
 * The vendor driver calls them in ~230 places (PCI_DMA_TODEVICE alone appears
 * 104 times). Mapping them in one place avoids manual direction-flag mistakes
 * while keeping vendor source unmodified. Included via -include for every TU.
 *
 * Address translation: on this platform virt_to_bus/bus_to_virt have always
 * been equivalent to virt_to_phys/phys_to_virt (direct physical addressing,
 * no IOMMU).
 */

#ifndef _RTL8192CD_COMPAT_DMA_H
#define _RTL8192CD_COMPAT_DMA_H

#include <linux/dma-mapping.h>
#include <linux/pci.h>

/* Transfer directions. Numeric values match between legacy and modern APIs,
 * so int variables passed around in the driver remain valid. */
#ifndef PCI_DMA_BIDIRECTIONAL
#define PCI_DMA_BIDIRECTIONAL	DMA_BIDIRECTIONAL
#endif
#ifndef PCI_DMA_TODEVICE
#define PCI_DMA_TODEVICE	DMA_TO_DEVICE
#endif
#ifndef PCI_DMA_FROMDEVICE
#define PCI_DMA_FROMDEVICE	DMA_FROM_DEVICE
#endif
#ifndef PCI_DMA_NONE
#define PCI_DMA_NONE		DMA_NONE
#endif

/* API mappings. Modern dma_* takes struct device * instead of struct pci_dev *. */
#ifndef pci_map_single
#define pci_map_single(pdev, p, sz, dir) \
	dma_map_single(&(pdev)->dev, (p), (sz), (dir))
#endif
#ifndef pci_unmap_single
#define pci_unmap_single(pdev, a, sz, dir) \
	dma_unmap_single(&(pdev)->dev, (a), (sz), (dir))
#endif
#ifndef pci_dma_sync_single_for_cpu
#define pci_dma_sync_single_for_cpu(pdev, a, sz, dir) \
	dma_sync_single_for_cpu(&(pdev)->dev, (a), (sz), (dir))
#endif
#ifndef pci_dma_sync_single_for_device
#define pci_dma_sync_single_for_device(pdev, a, sz, dir) \
	dma_sync_single_for_device(&(pdev)->dev, (a), (sz), (dir))
#endif

/* Legacy pci_alloc_consistent allocated atomically; preserve that with
 * explicit GFP_ATOMIC so the driver never sleeps in atomic context. */
#ifndef pci_alloc_consistent
#define pci_alloc_consistent(pdev, sz, dma) \
	dma_alloc_coherent(&(pdev)->dev, (sz), (dma), GFP_ATOMIC)
#endif
#ifndef pci_free_consistent
#define pci_free_consistent(pdev, sz, va, dma) \
	dma_free_coherent(&(pdev)->dev, (sz), (va), (dma))
#endif

#ifndef virt_to_bus
/* Legacy virt_to_bus accepted both pointers and integer addresses; cast here
 * to preserve that tolerance across all vendor call sites. */
#define virt_to_bus(p)		virt_to_phys((void *)(unsigned long)(p))
#endif
#ifndef bus_to_virt
#define bus_to_virt(a)		phys_to_virt((phys_addr_t)(unsigned long)(a))
#endif

#endif /* _RTL8192CD_COMPAT_DMA_H */
