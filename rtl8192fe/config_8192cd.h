#define CONFIG_RTL8192CD 1
#define CONFIG_WIFI_HCI 1
#define CONFIG_PCI_HCI 1
#define CONFIG_WLAN_HAL 1
#define CONFIG_WLAN_HAL_88XX 1
#define CONFIG_RTL_ODM_WLAN_DRIVER 1
#define CONFIG_RTL_DISABLE_WLAN_MIPS16 1
#define CONFIG_SOC_WIFI 1
#define CONFIG_WLAN_HAL_8197G 1
/* A604MU: keep in sync with A604MU_DEFS in a604mu.mk — this header is
 * included by 8192cd_cfg.h/Wlan_TypeDef.h; a stale define here silently
 * overrides the -D flags (the set_mib_default RFE #ifdef chain takes the
 * FIRST match: a stale TYPE_0 once nullified -DCONFIG_SOC_RFE_TYPE_2, and
 * a missing SOC_TX_BEAMFORMING let check_txbf_support_cap() zero txbf for
 * the 5G band, killing TXBF/MU-MIMO — both traced 2026-12-23). */
#define CONFIG_SOC_RFE_TYPE_2 1
#define CONFIG_SOC_TX_BEAMFORMING 1
#define CONFIG_BAND_2G_ON_WLAN0 1
#define CONFIG_2G_ON_WLAN0 1
#define CONFIG_RTL_VAP_SUPPORT 1
#define CONFIG_RTL_CLIENT_MODE_SUPPORT 1
#define CONFIG_RTL_REPEATER_MODE_SUPPORT 1
#define CONFIG_RTL_WPS2_SUPPORT 1
#define CONFIG_RTL_80211D_SUPPORT 1
#define CONFIG_RTL_HW_ENC_GROUP_CIPHER 1
#define CONFIG_TXPWR_LMT 1
#define CONFIG_RTL_8197F_VG 1
