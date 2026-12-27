# OpenWrt for ipTIME A604MU

**English** | [한국어](README.ko.md)

Unofficial OpenWrt port for the **ipTIME A604MU** (Realtek RTL8197FN SoC + RTL8822BE 5 GHz PCIe), built on OpenWrt `main` (**Linux 6.18.68**, **LuCI `luci-light`**) with the unified Realtek **`rtl8192fe 3.8.0`** Wi-Fi driver.

> Not affiliated with or endorsed by OpenWrt, ipTIME, or Realtek.

## Status

| Feature | Status | Details |
|---|---|---|
| Boot / Flash / `sysupgrade` | Working | Bootloader preserved, `mtd1` firmware (2.75 MiB) + `mtd2` rootfs (5.00 MiB), ~704 KiB JFFS2 `/overlay` free |
| Wired LAN / WAN (`eth0` / `eth1`) | Working | Integrated 5-port 10/100 switch (`eth0` = LAN 1–4, `eth1` = WAN; per-port DSA is [future work](docs/hardware-verification.md#future-work)), hardware IRQ |
| 2.4 GHz Wi-Fi (`wlan0`) | Working | RTL8197FN, flash RF calibration (`RFE2`, 40 MHz XTAL), TX AMSDU guard |
| 5 GHz Wi-Fi (`wlan1`) | Working | RTL8822BE, flash RF calibration (`RFE5`, `xCap`/`Ther`/TX power), **802.11ac Wave 2 DL MU-MIMO** |
| LuCI / `libiwinfo` | Working | `luci-light`, WEXT `libiwinfo` backend (`rtl8192cd` patches), PPPoE + IPv6 (`odhcpd-ipv6only`) |
| LEDs & RESET button | Working | `cpu`, `wlan2g`, `wlan5g` LEDs; RESET (GPIO 19): short press reboot, 5s+ factory reset |
| WPS button | Unsupported | Physical WPS button is not wired to SoC GPIO |

## Defaults

Standard OpenWrt defaults on clean install:
- **LAN IP**: `192.168.1.1` (DHCP enabled), hostname `OpenWrt`, no root password set
- **Wi-Fi**: SSID `OpenWrt`, encryption `none`, **disabled by default** (`disabled=1`) — connect via LAN to set a password and enable Wi-Fi

## Quick Start

```sh
./build.sh                  # macOS / Windows (Docker Desktop): Docker build
./build.sh --fast           # Incremental build reusing cache
./build.sh --native         # Linux / Windows WSL2 (Ubuntu): native build (no Docker)
```

> Native Windows (cmd/PowerShell) cannot build OpenWrt; use **WSL2 (Ubuntu) with `--native`** or **Docker Desktop**.

## Documentation

- [Installation & Recovery](docs/installing.md)
- [Building & CI/CD](docs/building.md)
- [Hardware Support](docs/hardware-verification.md)
- [Sources & Licenses](SOURCES.md)

## License

This repository and the vendored `rtl8192fe/` driver are licensed under **GPL-2.0** ([LICENSE](LICENSE)).
