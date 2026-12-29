/******************************************************************************
 *
 * Copyright(c) 2007 - 2019 Realtek Corporation.
 *
 * This program is free software; you can redistribute it and/or modify it
 * under the terms of version 2 of the GNU General Public License as
 * published by the Free Software Foundation.
 *
 * This program is distributed in the hope that it will be useful, but WITHOUT
 * ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
 * FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License for
 * more details.
 *
 *****************************************************************************/



#include "./8192cd_cfg.h"

#include <linux/kernel.h>
#include <linux/netdevice.h>
#include <linux/rtnetlink.h>

#ifdef RTK_NL80211
#include "./8192cd.h"
#include "./8192cd_cfg80211.h"
#endif

#include "rtw_cfgvendor.h"


struct sk_buff *rtw_cfg80211_vendor_event_alloc(
	struct wiphy *wiphy, struct wireless_dev *wdev, int len, int event_id, gfp_t gfp)
{
	struct sk_buff *skb;

#if (LINUX_VERSION_CODE < KERNEL_VERSION(4, 1, 0))
	skb = cfg80211_vendor_event_alloc(wiphy, len, event_id, gfp);
#else
	skb = cfg80211_vendor_event_alloc(wiphy, wdev, len, event_id, gfp);
#endif
	return skb;
}

#define rtw_cfg80211_vendor_event(skb, gfp) \
	cfg80211_vendor_event(skb, gfp)

#define rtw_cfg80211_vendor_cmd_alloc_reply_skb(wiphy, len) \
	cfg80211_vendor_cmd_alloc_reply_skb(wiphy, len)

#define rtw_cfg80211_vendor_cmd_reply(skb) \
	cfg80211_vendor_cmd_reply(skb)

static int rtw_cfgvendor_send_cmd_reply(struct wiphy *wiphy,
			struct net_device *dev, const void  *data, int len)
{
	struct sk_buff *skb;

	/* Alloc the SKB for vendor_event */
	skb = rtw_cfg80211_vendor_cmd_alloc_reply_skb(wiphy, len);
	if (unlikely(!skb)) {
		return -ENOMEM;
	}

	/* Push the data to the skb */
	nla_put_nohdr(skb, len, data);

	return rtw_cfg80211_vendor_cmd_reply(skb);
}




static int rtl8192_cfgvendor_get_channel_utilization(struct wiphy *wiphy,
		struct wireless_dev *wdev, const void  *data, int len)
{
	int err = 0;
	int channel_utilization = 0;
	struct rtl8192cd_priv *priv = GET_DEV_PRIV(wdev->netdev);
	
	/*reference IEEE,Std 802.11-2012,page567,use 0~255 to representing 0~100%*/
	channel_utilization = rtw_get_tp_chanutil(priv);

	/*---------paload数据end-------------*/
	
	/*发送数据包*/
	err= rtw_cfgvendor_send_cmd_reply(wiphy, wdev->netdev, &channel_utilization, sizeof(channel_utilization));
	return err;

}


static const struct wiphy_vendor_command rtw_vendor_cmds[] = {
	{
		{
			.vendor_id = OUI_TPLINK,
			.subcmd = WIFI_TP_SUBCMD_GET_CHANNEL_UTILIZATION
		},
		.flags = WIPHY_VENDOR_CMD_NEED_WDEV | WIPHY_VENDOR_CMD_NEED_NETDEV,
		.doit = rtl8192_cfgvendor_get_channel_utilization,
	},
};

static const struct  nl80211_vendor_cmd_info rtw_vendor_events[] = {

};

int rtl8192_cfgvendor_attach(struct wiphy *wiphy)
{
	wiphy->vendor_commands	= rtw_vendor_cmds;
	wiphy->n_vendor_commands = ARRAY_SIZE(rtw_vendor_cmds);
	wiphy->vendor_events	= rtw_vendor_events;
	wiphy->n_vendor_events	= ARRAY_SIZE(rtw_vendor_events);

	return 0;
}

int rtl8192_cfgvendor_detach(struct wiphy *wiphy)
{
	wiphy->vendor_commands  = NULL;
	wiphy->vendor_events    = NULL;
	wiphy->n_vendor_commands = 0;
	wiphy->n_vendor_events  = 0;

	return 0;
}

