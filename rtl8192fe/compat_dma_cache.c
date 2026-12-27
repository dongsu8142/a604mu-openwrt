// SPDX-License-Identifier: GPL-2.0
/*
 * In-module DMA cache maintenance helpers.
 *
 * The vendor driver calls _dma_cache_wback / _dma_cache_inv /
 * _dma_cache_wback_inv on every TX/RX ring. Linux 6.18 does not export these
 * function pointers from arch/mips/mm/cache.c to modules.
 *
 * Reimplemented here using the same MIPS 24Kc primitives (32 KB PIPT L1
 * dcache, 32-byte line, no L2/bcache):
 *   r4k_dma_cache_wback_inv: size >= cache -> r4k_blast_dcache(), else
 *                            blast_dcache_range(); followed by __sync().
 *   r4k_dma_cache_inv:       same, using Hit_Invalidate_D over the range.
 *   _dma_cache_wback:        aliases wback_inv as in c-r4k.c.
 *
 * r4k_blast_dcache and cpu_data are exported by the kernel; blast_*dcache_range
 * are inline helpers from asm/r4kcache.h.
 */
#include <linux/module.h>
#include <linux/preempt.h>
#include <asm/cacheflush.h>
#include <asm/r4kcache.h>
#include <asm/cpu-features.h>
#include <asm/barrier.h>

extern void (*r4k_blast_dcache)(void);

static inline unsigned long rtl_dcache_size(void)
{
	return cpu_data[0].dcache.waysize * cpu_data[0].dcache.ways;
}

static void rtl_dma_cache_wback_inv(unsigned long addr, unsigned long size)
{
	if (!size)
		return;
	preempt_disable();
	if (size >= rtl_dcache_size())
		r4k_blast_dcache();
	else
		blast_dcache_range(addr, addr + size);
	preempt_enable();
	__sync();
}

static void rtl_dma_cache_inv(unsigned long addr, unsigned long size)
{
	if (!size)
		return;
	preempt_disable();
	if (size >= rtl_dcache_size())
		r4k_blast_dcache();
	else
		blast_inv_dcache_range(addr, addr + size);
	preempt_enable();
	__sync();
}

/* Names and signatures matching asm/io.h expected by vendor code. */
void (*_dma_cache_wback_inv)(unsigned long start, unsigned long size) = rtl_dma_cache_wback_inv;
void (*_dma_cache_wback)(unsigned long start, unsigned long size) = rtl_dma_cache_wback_inv;
void (*_dma_cache_inv)(unsigned long start, unsigned long size) = rtl_dma_cache_inv;
