/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Legacy pre-4.15 kernel timer API wrapper for rtl8192fe 3.8.0 on Linux 6.18.
 *
 * Vendor code uses the legacy timer pattern:
 *
 *     init_timer(&t);
 *     t.data     = (unsigned long)priv;
 *     t.function = handler;          // void handler(unsigned long data)
 *     mod_timer(&t, jiffies + x);
 *
 * Linux 4.15 removed timer_list.data and changed the callback signature to
 * receive struct timer_list *. With ~100 init_timer and 700+ mod/del calls:
 *
 *   1. In driver sources only, "struct timer_list" is replaced by
 *      struct rtl_legacy_timer (wrapping a real kernel timer_list plus legacy
 *      data, function, expires fields). Kernel headers remain untouched.
 *   2. init_timer() installs the trampoline rtl_lt_fn(), which recovers the
 *      wrapper and invokes function(data) as on pre-4.15 kernels.
 *   3. mod_timer/add_timer/timer_pending/del_timer[_sync] dispatch via
 *      _Generic: wrappers route here; native struct timer_list goes to kernel.
 */
#ifndef _RTL8192CD_COMPAT_LEGACY_TIMER_H
#define _RTL8192CD_COMPAT_LEGACY_TIMER_H

#include <linux/timer.h>
#include <linux/jiffies.h>

struct rtl_legacy_timer {
	struct timer_list	kt;		/* native kernel timer */
	void			(*function)(unsigned long);
	unsigned long		data;
	unsigned long		expires;	/* read/written directly by vendor code */
};

static inline void rtl_lt_fn(struct timer_list *kt)
{
	struct rtl_legacy_timer *t = container_of(kt, struct rtl_legacy_timer, kt);

	if (t->function)
		t->function(t->data);
}

static inline void rtl_lt_init(struct rtl_legacy_timer *t)
{
	t->function = NULL;
	t->data = 0;
	t->expires = 0;
	timer_setup(&t->kt, rtl_lt_fn, 0);
}

static inline int rtl_lt_mod(struct rtl_legacy_timer *t, unsigned long expires)
{
	t->expires = expires;
	return mod_timer(&t->kt, expires);
}

static inline void rtl_lt_add(struct rtl_legacy_timer *t)
{
	/* legacy add_timer took the deadline from the expires field */
	t->kt.expires = t->expires;
	add_timer(&t->kt);
}

static inline int rtl_lt_pending(const struct rtl_legacy_timer *t)
{
	return timer_pending(&t->kt);
}

static inline int rtl_lt_del(struct rtl_legacy_timer *t)
{
	return timer_delete(&t->kt);
}

static inline int rtl_lt_del_sync(struct rtl_legacy_timer *t)
{
	return timer_delete_sync(&t->kt);
}

/* Route wrappers here and native struct timer_list to kernel functions.
 * C preprocessor rules prevent self-recursive macro expansion. */
#define init_timer(t)		rtl_lt_init(t)
#define mod_timer(t, e)		_Generic((t), struct rtl_legacy_timer *: rtl_lt_mod, \
					default: mod_timer)((t), (e))
#define add_timer(t)		_Generic((t), struct rtl_legacy_timer *: rtl_lt_add, \
					default: add_timer)(t)
#define timer_pending(t)	_Generic((t), struct rtl_legacy_timer *: rtl_lt_pending, \
					const struct rtl_legacy_timer *: rtl_lt_pending, \
					default: timer_pending)(t)
#undef  del_timer
#undef  del_timer_sync
#define del_timer(t)		_Generic((t), struct rtl_legacy_timer *: rtl_lt_del, \
					default: timer_delete)(t)
#define del_timer_sync(t)	_Generic((t), struct rtl_legacy_timer *: rtl_lt_del_sync, \
					default: timer_delete_sync)(t)

#endif /* _RTL8192CD_COMPAT_LEGACY_TIMER_H */
