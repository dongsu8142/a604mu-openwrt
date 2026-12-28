#!/bin/sh
# netifd handler for the Realtek rtl8192fe 3.8.0 vendor Wi-Fi driver on ipTIME A604MU
# (RTL8197FN integrated 2.4 GHz = wlan0, RTL8822BE PCIe 5 GHz = wlan1).
# Configures the driver via /usr/sbin/rtlmib (SIOCDEVPRIVATE set_mib, GPL-2.0).
# All options are written explicitly on setup because driver MIB state persists
# across ifconfig down/up.

. /lib/netifd/netifd-wireless.sh
. /lib/functions.sh

init_wireless_driver "$@"

RTLMIB=/usr/sbin/rtlmib

drv_rtl8192cd_init_device_config() {
	# Radio is bound to a fixed driver netdev: radio0 -> wlan0, radio1 -> wlan1.
	config_add_string ifname country require_mode distance
	config_add_boolean ampdu legacy_rates noscan ldpc rxldpc short_gi_20 short_gi_40 short_gi_80
	config_add_int beacon_int rts frag cell_density txpower_percent
}

drv_rtl8192cd_init_iface_config() {
	config_add_boolean hidden wmm isolate short_preamble
	config_add_string macfilter ieee80211w
	config_add_array maclist
	config_add_int dtim_period wpa_group_rekey max_inactivity
	config_add_string key1 key2 key3 key4
}

# netifd-wireless.sh also invokes these on `dump`; omitting them prints "not found" to stderr
# (the driver does not support per-AP VLAN or station sections — empty schemas).
drv_rtl8192cd_init_vlan_config() { :; }
drv_rtl8192cd_init_station_config() { :; }

# htmode -> 11n/11ac bits for band, channel width, and secondary channel offset.
# use40M: 0=20, 1=40, 2=80 MHz; 2ndchoffset: 0=dontcare, 1=below, 2=above.
rtl_parse_htmode() {
	ht_bit=0; vht_bit=0; use40m=0; choffset=0
	case "$1" in
		VHT*) ht_bit=8; vht_bit=64 ;;
		HT*)  ht_bit=8 ;;
	esac
	case "$1" in
		HT40+|VHT40+) use40m=1; choffset=2 ;;
		HT40-|VHT40-) use40m=1; choffset=1 ;;
		HT40|VHT40)   use40m=1 ;;
		VHT80)        use40m=2 ;;
	esac
}

# band (enum NETWORK_TYPE): 1|2|8 = b|g|n on 2.4 GHz, 4|8|64 = a|n|ac on 5 GHz.
rtl_band_mask() {
	case "$1" in
		a) echo $((4 + ht_bit + vht_bit)) ;;
		b) echo 1 ;;
		*) echo $((3 + ht_bit)) ;;
	esac
}

# Country/regdomain. On open, the driver matches countrystr against its country table
# (8192cd_11h.c, 100 countries) to select channels (DOT11D); empty countrystr -> FCC (ch 1-11).
# regdomain is a fallback if the country is not in the table (12 = ch 1-13 / 5 GHz).
rtl_regdomain() {
	case "$1" in
		US|CA|TW|PR|MX|CO|PA|PH|DO|GT|SV|HN|UY|VE|EC|PE|BO|CL|AR|CR|TT) echo 1 ;;
		JP)       echo 6 ;;
		FR)       echo 4 ;;
		IL)       echo 7 ;;
		CN)       echo 11 ;;
		KR)       echo 19 ;;
		*)        echo 12 ;;
	esac
}

# Rate set (bit0..11 = 1, 2, 5.5, 11, 6, 9, 12, 18, 24, 36, 48, 54 Mbps;
# 8192cd_sme.c dot11_rate_table) by cell_density and legacy_rates — matching
# OpenWrt's hostapd.sh table. Prints "oprates basicrates".
rtl_rates() {
	local hw="$1" density="${2:-0}" legacy="${3:-1}"

	case "$hw" in
		b)
			case "$density" in
				0) echo "15 15" ;;          # 1 2 5.5 11 / 1 2 5.5 11
				1) echo "12 12" ;;          # 5.5 11
				*) echo "8 8" ;;            # 11
			esac
		;;
		a)
			case "$density" in
				0|1) echo "4080 336" ;;     # 6..54 / 6 12 24
				2) echo "4032 320" ;;       # 12..54 / 12 24
				*) echo "3840 256" ;;       # 24..54 / 24
			esac
		;;
		*)
			if [ "$density" -le 1 ] && [ "$legacy" = 0 ]; then
				echo "4080 336"             # no 802.11b: 6..54 / 6 12 24
			elif [ "$density" = 0 ]; then
				echo "4095 15"              # driver default: all / 1 2 5.5 11
			elif [ "$density" = 1 ]; then
				echo "4092 12"              # 5.5 6 9 11 12..54 / 5.5 11
			elif [ "$density" = 2 ] || [ "$legacy" != 0 ]; then
				if [ "$legacy" = 0 ]; then
					echo "4032 320"         # 12..54 / 12 24
				else
					echo "4040 8"           # 11 12..54 / 11
				fi
			else
				echo "3840 256"             # 24..54 / 24
			fi
		;;
	esac
}

# Distance in meters -> driver ACK timeout (ACKTO register, 1 us unit, 0 = driver
# default 0x40 = 64 us). Round-trip propagation (2x 300 m/us) plus 16 us SIFS and
# 10 us margin. Clamped to [64, 255] (64 is default, 255 is register max).
rtl_ack_timeout() {
	local d="$1" us

	case "$d" in
		""|auto|0) echo 0; return ;;
	esac
	us=$(( (d * 2 + 299) / 300 + 10 + 16 ))
	[ "$us" -lt 64 ] && us=64
	[ "$us" -gt 255 ] && us=255
	echo "$us"
}

# WPA-PSK validity: passphrase of 8-63 chars, or a 64-digit hex PSK.
rtl_psk_ok() {
	[ "${#1}" -ge 8 ] || return 1
	[ "${#1}" -le 63 ] && return 0
	[ "${#1}" -eq 64 ] || return 1
	case "$1" in
		*[!0-9a-fA-F]*) return 1 ;;
		*) return 0 ;;
	esac
}

# PMF mode for (ieee80211w, auth_type, wpa): prints the mode to use.
# Returns 1 when PMF was requested but the driver only supports it
# with WPA2-PSK -- never downgrade silently.
rtl_pmf_mode() {
	case "$1" in
		1|2)
			if [ "$2" = psk ] && [ "$3" = 2 ]; then
				echo "$1"
				return 0
			fi
			return 1
			;;
		*) echo 0; return 0 ;;
	esac
}

# Derive per-radio factory MAC from the bootloader Ethernet MAC (mtd0 @ 0x20007):
# wlan0 = eth MAC, wlan1 = eth MAC + 1 on the last octet.
rtl_factory_mac() {
	local ifname="$1" mtd ethmac head last
	mtd=$(grep -m1 '"bootloader"' /proc/mtd | cut -d: -f1)
	[ -n "$mtd" ] || mtd=mtd0
	ethmac=$(dd if="/dev/$mtd" bs=1 skip=$((0x20007)) count=6 2>/dev/null |
		hexdump -v -e '6/1 "%02x:"' | sed 's/:$//')
	case "$ethmac" in
		[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]) ;;
		*) return 1 ;;
	esac
	case "$ifname" in
		wlan0) echo "$ethmac" ;;
		wlan1)
			head="${ethmac%:*}"
			last="${ethmac##*:}"
			printf '%s:%02x\n' "$head" $(( (0x$last + 1) & 0xff ))
			;;
		*) return 1 ;;
	esac
}

# Derive locally-administered MAC for secondary VAPs.
rtl_derived_mac() {
	local base="$1" nth="$2" o1 o2 o3 o4 o5 o6 rest
	case "$base" in
		*:*:*:*:*:*:*) return 1 ;;
		*:*:*:*:*:*)   ;;
		*)             return 1 ;;
	esac
	o1="${base%%:*}"; rest="${base#*:}"
	o2="${rest%%:*}"; rest="${rest#*:}"
	o3="${rest%%:*}"; rest="${rest#*:}"
	o4="${rest%%:*}"; rest="${rest#*:}"
	o5="${rest%%:*}"; o6="${rest#*:}"
	printf '%02x:%s:%s:%s:%02x:%s\n' \
		$(( 0x$o1 | 0x02 )) "$o2" "$o3" "$o4" $(( 0x$o5 ^ ((nth % 16) * 16) )) "$o6"
}

rtl_vif_ifname() {
	[ "$2" = 0 ] && echo "$1" || echo "$1-va$(($2 - 1))"
}

rtl_unsupported_vif() {
	wireless_setup_vif_failed UNSUPPORTED_MODE
}

# Write MIB fields one by one and stop on the first failure (passed as separate
# arguments so spaces in SSID are preserved).
rtl_apply_mib() {
	local ifname="$1"
	shift
	while [ $# -gt 0 ]; do
		$RTLMIB "$ifname" set "$1" >/dev/null 2>&1 || {
			echo "rtl8192cd: $ifname: set_mib ${1%%=*} failed" >&2
			return 1
		}
		shift
	done
}

# MAC filter: aclmode 0 = off, 1 = allow list, 2 = deny list.
# Driver supports up to 128 addresses (NUM_ACL with D_ACL); aclnum=0 clears the list,
# each acladdr= appends an address (12 hex digits without colons).
rtl_apply_acl() {
	local ifname="$1" mode="$2" mac n=0 aclmode

	case "$mode" in
		allow) aclmode=1 ;;
		deny)  aclmode=2 ;;
		*)     aclmode=0 ;;
	esac
	rtl_apply_mib "$ifname" "aclnum=0" "aclmode=$aclmode" || return 1
	[ "$aclmode" = 0 ] && return 0

	for mac in $maclist; do
		mac="$(echo "$mac" | tr -d ':-' | tr 'A-F' 'a-f')"
		case "$mac" in
			[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;;
			*) continue ;;
		esac
		[ "$n" -lt 128 ] || break
		rtl_apply_mib "$ifname" "acladdr=$mac" || return 1
		n=$((n + 1))
	done
}

rtl_vif_fail() {
	wireless_setup_vif_failed "$1"
	rtl_setup_failed=1
	vif_idx=$((vif_idx + 1))
}

rtl_setup_vif() {
	local name="$1"
	local ifname ssid key hidden macaddr wmm isolate short_preamble macfilter ieee80211w pmf
	local dtim_period wpa_group_rekey max_inactivity key1 key2 key3 key4 maclist
	local wpa auth_type wpa_cipher auth_mode_open auth_mode_shared
	local psk_enable=0 encmode=0 cipher_mask=0 ieee8021x=0 default_port=1 authtype=0
	local wepkeyid=0 wepk i

	ifname="$(rtl_vif_ifname "$dev_ifname" "$vif_idx")"

	json_select config
	json_get_vars ssid key hidden macaddr wmm short_preamble macfilter ieee80211w \
		dtim_period wpa_group_rekey max_inactivity key1 key2 key3 key4
	json_get_values maclist maclist
	wireless_vif_parse_encryption
	json_select ..

	# Read client isolation from its own UCI section rather than the JSON passed by
	# for_each_interface: netifd-wireless.sh injects isolate=1 there for Linux bridge
	# hairpin/brsnoop (_wireless_set_brsnoop_isolation), which would otherwise force
	# block_relay=1 in the driver even when option isolate is unset.
	# $1 is the interface index ("01"); the UCI section name is in JSON next to config.
	local section
	json_get_var section name
	isolate="$(uci -q get "wireless.${section:-$name}.isolate")"

	[ -d "/proc/$ifname" ] || { rtl_vif_fail NO_SUCH_INTERFACE; return 1; }

	case "$wpa_cipher" in
		*CCMP*TKIP*|*TKIP*CCMP*) cipher_mask=10; encmode=4 ;;
		*CCMP*)                  cipher_mask=8;  encmode=4 ;;
		*TKIP*)                  cipher_mask=2;  encmode=2 ;;
	esac
	case "$auth_type" in
		psk)
			# 1=WPA, 2=WPA2, 3=mixed. Station stays blocked until driver 4-way handshake completes.
			psk_enable="$wpa"; ieee8021x=1; default_port=0
			rtl_psk_ok "$key" || { rtl_vif_fail INVALID_WPA_PSK; return 1; }
		;;
		none)
			psk_enable=0; encmode=0; cipher_mask=0; ieee8021x=0; default_port=1
		;;
		wep)
			# WEP is handled in-driver: encmode 1 = WEP-40 (5 bytes), 5 = WEP-104 (13 bytes);
			# authtype 0 = open, 1 = shared key, 2 = both. Keys are wepkey1..4 (hex),
			# active index is wepdkeyid (0..3). option key follows OpenWrt format: slot 1-4
			# (using key1..key4) or direct key; "s:" prefix denotes ASCII (prepare_key_wep).
			psk_enable=0; cipher_mask=0; ieee8021x=0; default_port=1
			if [ "$auth_mode_shared" = 1 ] && [ "$auth_mode_open" = 1 ]; then
				authtype=2
			elif [ "$auth_mode_shared" = 1 ]; then
				authtype=1
			fi
			case "$key" in
				[1234]) wepkeyid=$((key - 1)) ;;
				*)      key1="$key"; wepkeyid=0 ;;
			esac
			encmode=0
			for wepk in "$key1" "$key2" "$key3" "$key4"; do
				[ -n "$wepk" ] || continue
				wepk="$(prepare_key_wep "$wepk")"
				case "${#wepk}" in
					10) [ "$encmode" = 5 ] && { rtl_vif_fail INVALID_WEP_KEY; return 1; }; encmode=1 ;;
					26) [ "$encmode" = 1 ] && { rtl_vif_fail INVALID_WEP_KEY; return 1; }; encmode=5 ;;
					*)  rtl_vif_fail INVALID_WEP_KEY; return 1 ;;
				esac
			done
			[ "$encmode" != 0 ] || { rtl_vif_fail INVALID_WEP_KEY; return 1; }
		;;
		*)
			# EAP (needs external authenticator — hostapd not in image), SAE/WPA3 and OWE
			# (not compiled into kernel) are unsupported by the built-in authenticator.
			rtl_vif_fail UNSUPPORTED_ENCRYPTION
			return 1
		;;
	esac

	# 802.11w (Protected Management Frames, PMF): 0 = off, 1 = optional, 2 = required.
	# The driver (8192cd_psk.c) supports PMF only with WPA2-PSK: mode 1 advertises
	# AKM PSK + PSK-SHA256 (needs enableSHA256=1); mode 2 advertises PSK-SHA256 only.
	# Fail instead of silently downgrading a requested PMF mode.
	pmf="$(rtl_pmf_mode "$ieee80211w" "$auth_type" "$wpa")" || {
		rtl_vif_fail PMF_UNSUPPORTED; return 1
	}

	# Bring down BEFORE configuring and leave down on error so a half-configured AP
	# never transmits with a stale key or without encryption.
	ifconfig "$ifname" down 2>/dev/null

	if [ -z "$macaddr" ]; then
		# Fail instead of leaving the driver default MAC on every VAP
		# (duplicate BSSIDs) when the factory MAC cannot be read.
		base_mac="$(rtl_factory_mac "$dev_ifname")" || {
			rtl_vif_fail NO_FACTORY_MAC; return 1
		}
		if [ "$vif_idx" = 0 ]; then
			macaddr="$base_mac"
		else
			macaddr="$(rtl_derived_mac "$base_mac" "$vif_idx")" || {
				rtl_vif_fail NO_FACTORY_MAC; return 1
			}
		fi
	fi
	# Assign distinct BSSIDs so clients do not see duplicate 00:e0:4c:81:86:86.
	ip link set dev "$ifname" address "$macaddr" || {
		rtl_vif_fail MAC_SET_FAILED; return 1
	}

	# Write radio-level MIBs only on the root interface (wlanX); wlan LEDs are
	# gpio-leds from DTS, so led_type is not written here.
	if [ "$vif_idx" = 0 ]; then
		rtl_apply_mib "$ifname" \
			"countrystr=$country_str" \
			"regdomain=$regdomain" \
			"band=$band" \
			"deny_legacy=$deny_legacy" \
			"oprates=$oprates" \
			"basicrates=$basicrates" \
			"channel=$channel" \
			"use40M=$use40m" \
			"2ndchoffset=$choffset" \
			"coexist=$coexist" \
			"shortGI20M=$sgi20" \
			"shortGI40M=$sgi40" \
			"shortGI80M=$sgi80" \
			"ldpc=$ldpc_mib" \
			"bcnint=$bcnint" \
			"rtsthres=$rtsthres" \
			"fragthres=$fragthres" \
			"ack_timeout=$acktimeout" \
			"MIMO_TR_mode=2" \
			"powerpercent=$powerpct" \
			"ampdu=$ampdu" || { rtl_vif_fail MIB_WRITE_FAILED; return 1; }
	fi

	rtl_apply_mib "$ifname" \
		"ssid=$ssid" \
		"opmode=16" \
		"hiddenAP=${hidden:-0}" \
		"qos_enable=${wmm:-1}" \
		"block_relay=${isolate:-0}" \
		"preamble=${short_preamble:-0}" \
		"dtimperiod=${dtim_period:-1}" \
		"gk_rekey=${wpa_group_rekey:-0}" \
		"expired_time=$(( ${max_inactivity:-300} * 100 ))" \
		"authtype=$authtype" \
		"psk_enable=$psk_enable" \
		"encmode=$encmode" \
		"802_1x=$ieee8021x" \
		"default_port=$default_port" \
		"wpa_cipher=$cipher_mask" \
		"wpa2_cipher=$cipher_mask" \
		"dot11IEEE80211W=$pmf" \
		"enableSHA256=$([ "$pmf" != 0 ] && echo 1 || echo 0)" || { rtl_vif_fail MIB_WRITE_FAILED; return 1; }

	if [ "$psk_enable" != 0 ]; then
		rtl_apply_mib "$ifname" "passphrase=$key" || { rtl_vif_fail KEY_WRITE_FAILED; return 1; }
	fi
	if [ "$auth_type" = wep ]; then
		i=1
		for wepk in "$key1" "$key2" "$key3" "$key4"; do
			if [ -n "$wepk" ]; then
				rtl_apply_mib "$ifname" "wepkey$i=$(prepare_key_wep "$wepk")" || {
					rtl_vif_fail KEY_WRITE_FAILED; return 1; }
			fi
			i=$((i + 1))
		done
		rtl_apply_mib "$ifname" "wepdkeyid=$wepkeyid" || { rtl_vif_fail KEY_WRITE_FAILED; return 1; }
	fi
	rtl_apply_acl "$ifname" "$macfilter" || { rtl_vif_fail MACFILTER_FAILED; return 1; }

	ifconfig "$ifname" up || { rtl_vif_fail IFUP_FAILED; return 1; }

	# netifd attaches the interface to the bridge according to option network.
	wireless_add_vif "$name" "$ifname"
	vif_idx=$((vif_idx + 1))
}

drv_rtl8192cd_setup() {
	local dev="$1"
	local dev_ifname raw_htmode band ampdu country country_str regdomain vif_idx=0
	local ht_bit vht_bit use40m choffset
	local require_mode distance legacy_rates noscan ldpc rxldpc short_gi_20 short_gi_40 short_gi_80
	local beacon_int rts frag cell_density txpower_percent powerpct
	local deny_legacy coexist sgi20 sgi40 sgi80 ldpc_mib bcnint rtsthres fragthres acktimeout
	local rates oprates basicrates

	json_select config
	json_get_vars ifname ampdu country require_mode distance legacy_rates noscan ldpc rxldpc txpower_percent \
		short_gi_20 short_gi_40 short_gi_80 beacon_int rts frag cell_density
	json_get_var raw_htmode htmode
	json_select ..

	dev_ifname="${ifname:-wlan${dev#radio}}"
	[ -d "/proc/$dev_ifname" ] || {
		wireless_setup_failed NO_SUCH_INTERFACE
		return 1
	}

	# LuCI rewrites the radio section on save and drops band/channel/
	# htmode, which leaves the driver on channel 1/NOHT (5 GHz appears
	# broken). Default by interface when they are missing.
	case "$dev_ifname" in
		wlan0) [ -n "$hwmode" ] || hwmode=g; [ -n "$raw_htmode" ] || raw_htmode=HT20; [ -z "$channel" ] || [ "$channel" = 0 ] && channel=1 ;;
		wlan1) [ -n "$hwmode" ] || hwmode=ac; [ -n "$raw_htmode" ] || raw_htmode=VHT80; [ -z "$channel" ] || [ "$channel" = 0 ] && channel=36 ;;
	esac

	country_str="${country:-KR}"
	regdomain="$(rtl_regdomain "$country_str")"
	rtl_parse_htmode "$raw_htmode"
	case "$raw_htmode" in
		HT*|VHT*) ampdu="${ampdu:-1}" ;;
		*)        ampdu=0 ;;
	esac
	# $hwmode and $channel are populated by _wdev_prepare_channel; channel "auto"
	# becomes 0, which tells the driver to run auto_channel (pick cleanest channel).
	band="$(rtl_band_mask "$hwmode")"

	# N-only / AC-only: deny clients without HT / VHT (legacySTADeny uses same bits
	# as band: 1|2|4 = b|g|a, 8 = n). If 802.11b is disabled, deny 802.11b clients.
	case "$require_mode" in
		n)  deny_legacy=$((1 + 2 + 4)) ;;
		ac) deny_legacy=$((1 + 2 + 4 + 8)) ;;
		*)  deny_legacy=0 ;;
	esac
	[ "$hwmode" = g ] && [ "${legacy_rates:-1}" = 0 ] && deny_legacy=$((deny_legacy | 1))

	# 20/40 MHz on 2.4 GHz: with coexist=1 (OpenWrt default), the driver listens for
	# neighbors and falls back to 20 MHz if the secondary channel is busy.
	# noscan=1 forces 40 MHz. On 5 GHz the driver disables coexist automatically.
	if [ "$use40m" = 1 ] && [ "$hwmode" = g ] && [ "${noscan:-0}" != 1 ]; then
		coexist=1
	else
		coexist=0
	fi

	# Short Guard Interval (400 ns, +11% throughput) on all widths, matching mac80211
	# defaults. Driver default is 0 (780 instead of 867 Mbps on VHT80).
	sgi20="${short_gi_20:-1}"; sgi40="${short_gi_40:-1}"; sgi80="${short_gi_80:-1}"
	# LDPC: bit0 = RX, bit1 = TX. RTL8197FN (2.4 GHz) cannot decode RX LDPC frames
	# from 802.11n clients (causing uplink collapse to legacy CCK/OFDM), so default
	# to 0 on 2.4 GHz and keep 1 on 5 GHz (RTL8822BE).
	if [ "$hwmode" = g ]; then
		ldpc_mib=$(( ${rxldpc:-0} + 2 * ${ldpc:-0} ))
	else
		ldpc_mib=$(( ${rxldpc:-1} + 2 * ${ldpc:-1} ))
	fi

	bcnint="${beacon_int:-100}"
	# Thresholds: 802.11 "disabled" values are 2347 (RTS) and 2346 (fragmentation).
	rtsthres="${rts:-2347}"; [ "$rtsthres" -gt 2347 ] && rtsthres=2347
	fragthres="${frag:-2346}"; [ "$fragthres" -gt 2346 ] && fragthres=2346
	[ "$fragthres" -lt 256 ] && fragthres=256
	acktimeout="$(rtl_ack_timeout "$distance")"
	# TX power as percentage of calibrated value (txpower_percent; OpenWrt's option
	# txpower is in absolute dBm, which this driver does not map directly).
	powerpct="${txpower_percent:-100}"
	[ "$powerpct" -ge 1 ] 2>/dev/null || powerpct=100
	[ "$powerpct" -gt 100 ] && powerpct=100

	rates="$(rtl_rates "$hwmode" "${cell_density:-0}" "${legacy_rates:-1}")"
	oprates="${rates% *}"; basicrates="${rates#* }"

	# Multiple SSIDs per radio (wlanX-va0...): the driver enables VAP beacons when
	# opening the root interface only if vap_enable=1 (8192cd_osdep.c, MBSSID). Without
	# cfg80211 (prepare_iface_nl80211), set vap_enable here before bringing root UP.
	rtl_count_ap() { vap_count=$((vap_count + 1)); }
	vap_count=0
	for_each_interface "ap" rtl_count_ap
	[ -d "/proc/$dev_ifname" ] && ifconfig "$dev_ifname" down 2>/dev/null
	# The driver creates all VAPs (wlanX-va0..va2) at module load and never removes them.
	# If a network is deleted from UCI, bring down any unused VAPs so they do not stay UP
	# in br-lan beaconing the old SSID. Root is index 0; va0..va2 are 1..3 sequentially.
	vap_idx=$((vap_count > 0 ? vap_count - 1 : 0))
	while [ "$vap_idx" -le 3 ]; do
		[ -d "/proc/$dev_ifname-va$vap_idx" ] &&
			ifconfig "$dev_ifname-va$vap_idx" down 2>/dev/null
		vap_idx=$((vap_idx + 1))
	done
	rtl_apply_mib "$dev_ifname" "vap_enable=$([ "$vap_count" -gt 1 ] && echo 1 || echo 0)" || {
		wireless_setup_failed MIB_WRITE_FAILED
		return 1
	}

	rtl_setup_failed=0
	for_each_interface "sta adhoc mesh monitor wds" rtl_unsupported_vif
	for_each_interface "ap" rtl_setup_vif
	if [ "$rtl_setup_failed" != 0 ]; then
		wireless_setup_failed VIF_FAILED
		return 1
	fi

	# Disable A-MSDU after ifconfig up (driver open resets dot11nAMSDU to 2)
	# to avoid MIPS CPU overhead; can be re-enabled via `rtlmib <iface> set amsdu=2`.
	rtl_apply_mib "$dev_ifname" "amsdu=0"

	wireless_set_up
}

drv_rtl8192cd_teardown() {
	local dev="$1" dev_ifname vif

	json_select config
	json_get_vars ifname
	json_select ..
	dev_ifname="${ifname:-wlan${dev#radio}}"

	for vif in "$dev_ifname" "$dev_ifname"-va0 "$dev_ifname"-va1 "$dev_ifname"-va2 "$dev_ifname"-va3; do
		[ -d "/proc/$vif" ] && ifconfig "$vif" down 2>/dev/null
	done
}

drv_rtl8192cd_cleanup() {
	return 0
}

add_driver rtl8192cd
