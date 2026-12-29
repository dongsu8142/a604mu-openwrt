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

#ifndef _RTW_CFGVENDOR_H_
#define _RTW_CFGVENDOR_H_

#define OUI_TPLINK 0x001D0F
#define MAC_ALEN 6
enum tplink_vendor_subcmd{
	WIFI_TP_SUBCMD_GET_CHANNEL_UTILIZATION = 0x10,
};


extern int rtl8192_cfgvendor_attach(struct wiphy *wiphy);
extern int rtl8192_cfgvendor_detach(struct wiphy *wiphy);

#endif /* _RTW_CFGVENDOR_H_ */
