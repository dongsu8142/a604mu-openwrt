/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef A604MU_NAPI_H
#define A604MU_NAPI_H

int rtl_rx_drain(struct rtl8192cd_priv *priv, int budget);
bool rtl_rx_pending(struct rtl8192cd_priv *priv);
int rtl_napi_init(struct net_device *dev);
void rtl_napi_uninit(struct net_device *dev);
int rtl_napi_open(struct net_device *dev);
int rtl_napi_stop(struct net_device *dev);
bool rtl_napi_irq(struct rtl8192cd_priv *priv);

#endif
