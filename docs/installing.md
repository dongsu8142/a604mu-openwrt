# Installation & Recovery

**English** | [한국어](installing.ko.md)

> Do not power off the router during flashing. Upgrades never touch the bootloader (`0x0..0x3ffff`), so TFTP recovery to stock firmware remains available.

## 1. Stock Firmware to OpenWrt (First Install)

1. Rename `openwrt-a604mu-factory.bin` to **`a604mu_ml_16_019.bin`**.
2. Upload it in the stock web UI under **System → Firmware Upgrade (Manual)**.
3. Wait ~1 minute for reboot, then connect via **LAN** (`192.168.1.1`).
4. Open `http://192.168.1.1` (LuCI) or `ssh root@192.168.1.1` to set a root password and enable Wi-Fi (Wi-Fi is disabled by default per standard OpenWrt policy).

## 2. OpenWrt Upgrade (`sysupgrade`)

Back up your settings and connect over Ethernet. In v1.2.0, Wi-Fi networks configured for WEP or TKIP alone will fail to start. Switch to WPA2-PSK with CCMP (AES) and verify client connectivity before upgrading. New builds enable Wi-Fi NAPI by default; see [Wi-Fi NAPI settings](building.md#wi-fi-napi) for the tasklet fallback and the v1.2.0 warning.

### Recommended (SSH)

```sh
scp -O openwrt-a604mu-sysupgrade.bin root@192.168.1.1:/tmp/sysupgrade.bin
ssh root@192.168.1.1 "sysupgrade --test /tmp/sysupgrade.bin"
ssh root@192.168.1.1 "sysupgrade -v /tmp/sysupgrade.bin"      # keep settings
# ssh root@192.168.1.1 "sysupgrade -n /tmp/sysupgrade.bin"   # reset settings (use LAN)
```

### LuCI Web UI Note

If LuCI reports a size warning, leave **Force upgrade** unchecked. Verify the A604MU sysupgrade image against the release’s `SHA256SUMS`, then use the SSH procedure above. Stop if `sysupgrade --test` fails.

## 3. Buttons & LEDs

- **RESET (GPIO 19)**: short press (<1s) reboots; hold 5s+ resets to defaults.
- **WPS**: not wired to SoC GPIO (unsupported).
- **LEDs**: `blue:cpu` (system), `blue:wlan2g` (`wlan0`), `blue:wlan5g` (`wlan1`).

## 4. Recommended Post-Install Tuning

Enable Software Flow Offloading for lower CPU usage (`wan txqueuelen=64` and `vm.min_free_kbytes=4096` are applied automatically on first boot):

```sh
uci set firewall.@defaults[0].flow_offloading='1'
uci commit firewall
/etc/init.d/firewall restart
```

## 5. TFTP Recovery to Stock Firmware

1. Disconnect WAN and connect a PC directly to a LAN port.
2. Hold **RESET** while powering on to enter bootloader recovery mode.
3. Set PC Ethernet static IP to `192.168.0.2/24`.
4. Send your stock firmware backup (`a604mu_ml_16_018.bin`) to `192.168.0.1` using TFTP in binary mode.
