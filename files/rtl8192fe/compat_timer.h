/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Compatibility shim for renamed timer and MMIO helpers in Linux 6.x.
 *
 * del_timer and del_timer_sync were removed in Linux 6.15 in favor of
 * timer_delete and timer_delete_sync (identical semantics; ~180 call sites).
 *
 * init_timer cannot be mapped trivially because Linux 4.15 removed
 * timer_list.data and changed the callback signature; see compat_legacy_timer.h.
 */

#ifndef _RTL8192CD_COMPAT_TIMER_H
#define _RTL8192CD_COMPAT_TIMER_H

#include <linux/timer.h>
#include <linux/netdevice.h>

#ifndef del_timer_sync
#define del_timer_sync(t)	timer_delete_sync(t)
#endif
#ifndef del_timer
#define del_timer(t)		timer_delete(t)
#endif

/*
 * ioremap_nocache was removed in Linux 5.6; ioremap() is already uncached.
 */
#include <linux/io.h>
#ifndef ioremap_nocache
#define ioremap_nocache(a, s)	ioremap((a), (s))
#endif

/*
 * from_timer was renamed to timer_container_of in Linux 6.16 (same semantics).
 */
#ifndef from_timer
#define from_timer(var, ct, fld) timer_container_of(var, ct, fld)
#endif

#endif /* _RTL8192CD_COMPAT_TIMER_H */
