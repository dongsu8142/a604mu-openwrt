// SPDX-License-Identifier: GPL-2.0-only
/* Opt-in RX polling for the A604MU's two HAL radios. */
#include <linux/module.h>
#include "8192cd_cfg.h"
#include "8192cd.h"
#include "8192cd_hw.h"
#include "8192cd_headers.h"
#include "a604mu_napi.h"

static bool use_napi;
module_param_named(napi, use_napi, bool, 0444);
MODULE_PARM_DESC(napi, "Use bounded RX polling and GRO on A604MU radios");

static bool rtl_napi_radio(struct rtl8192cd_priv *priv)
{
	return use_napi && IS_ROOT_INTERFACE(priv);
}

static int rtl_napi_poll(struct napi_struct *napi, int budget)
{
	struct rtl8192cd_priv *priv = container_of(napi, struct rtl8192cd_priv, rx_napi);
	struct sk_buff_head batch;
	struct sk_buff *skb;
	unsigned long flags;
	int done;

	if (!budget)
		return 0;

	/* rtl_rx_drain owns the RX lock. Deliver only after it drops the
	 * lock, as the networking stack can transmit back into this radio. */
	__skb_queue_head_init(&batch);
	done = rtl_rx_drain(priv, budget, &batch);
	while ((skb = __skb_dequeue(&batch)))
		napi_gro_receive(napi, skb);

	if (done < budget && napi_complete_done(napi, done)) {
		SAVE_INT_AND_CLI(flags);
		if (IS_DRV_OPEN(priv))
			GET_HAL_INTERFACE(priv)->EnableRxRelatedInterruptHandler(priv);
		RESTORE_INT(flags);
	}
	return done;
}

/* One NAPI instance per physical RX ring. VAPs use the parent's IRQ. */
int rtl_napi_init(struct net_device *dev)
{
	struct rtl8192cd_priv *priv = GET_DEV_PRIV(dev);

	if (rtl_napi_radio(priv))
		netif_napi_add_weight(dev, &priv->rx_napi, rtl_napi_poll, 32);
	return 0;
}

void rtl_napi_uninit(struct net_device *dev)
{
	struct rtl8192cd_priv *priv = GET_DEV_PRIV(dev);

	if (rtl_napi_radio(priv))
		netif_napi_del(&priv->rx_napi);
}

int rtl_napi_open(struct net_device *dev)
{
	struct rtl8192cd_priv *priv = GET_DEV_PRIV(dev);
	int ret;

	if (rtl_napi_radio(priv))
		napi_enable(&priv->rx_napi);
	ret = rtl8192cd_open(dev);
	if (ret && rtl_napi_radio(priv))
		napi_disable(&priv->rx_napi);
	return ret;
}

int rtl_napi_stop(struct net_device *dev)
{
	struct rtl8192cd_priv *priv = GET_DEV_PRIV(dev);

	if (rtl_napi_radio(priv))
		napi_disable(&priv->rx_napi);
	return rtl8192cd_close(dev);
}

bool rtl_napi_irq(struct rtl8192cd_priv *priv)
{
	if (!rtl_napi_radio(priv))
		return false;

	if (napi_schedule_prep(&priv->rx_napi)) {
		GET_HAL_INTERFACE(priv)->DisableRxRelatedInterruptHandler(priv);
		__napi_schedule_irqoff(&priv->rx_napi);
	}
	return true;
}
