#!/bin/sh
# Initial Wi-Fi setup for the rtl8192cd vendor driver on the ipTIME A604MU.
# `wifi config` (run by /etc/init.d/boot on first boot) finds the driver's radios
# in /proc/wlanN and appends the missing ones to /etc/config/wireless.
#
# Band comes from phyBandSelect (1 = 2.4, 2 = 5 GHz). Uses standard OpenWrt
# first-boot defaults: SSID "OpenWrt", encryption "none", and radios disabled.

append DRIVERS "rtl8192cd"

rtl8192cd_radios() {
	local dir
	for dir in /proc/wlan[0-9]; do
		[ -d "$dir" ] || continue
		echo "${dir##*/}"
	done
}

rtl8192cd_is_5g() {
	grep -qE 'phyBandSelect: *2' "/proc/$1/mib_rf" 2>/dev/null
}

rtl8192cd_check_device() {
	local ifname
	config_get ifname "$1" ifname
	[ "$ifname" = "$2" ] && known=1
}

detect_rtl8192cd() {
	local dev devidx known channel htmode band

	config_load wireless
	for dev in $(rtl8192cd_radios); do
		known=0
		config_foreach rtl8192cd_check_device wifi-device "$dev"
		[ "$known" = 1 ] && continue

		devidx="${dev#wlan}"
		if rtl8192cd_is_5g "$dev"; then
			band=5g; channel=36; htmode=VHT80
		else
			band=2g; channel=1; htmode=HT20
		fi

		uci -q batch <<-EOF
			set wireless.radio${devidx}=wifi-device
			set wireless.radio${devidx}.type=rtl8192cd
			set wireless.radio${devidx}.ifname=${dev}
			set wireless.radio${devidx}.band=${band}
			set wireless.radio${devidx}.channel=${channel}
			set wireless.radio${devidx}.htmode=${htmode}
			set wireless.radio${devidx}.disabled=1
			set wireless.default_radio${devidx}=wifi-iface
			set wireless.default_radio${devidx}.device=radio${devidx}
			set wireless.default_radio${devidx}.network=lan
			set wireless.default_radio${devidx}.mode=ap
			set wireless.default_radio${devidx}.ssid=OpenWrt
			set wireless.default_radio${devidx}.encryption=none
EOF
		uci -q commit wireless
	done
}
