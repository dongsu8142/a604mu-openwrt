# Hardware Support (ipTIME A604MU)

**English** | [한국어](hardware-verification.ko.md)

> On the A604MU, build `2542bcc` with the Cudy GP3000 `rtl8192cd 4.0.8.5` driver retained settings through sysupgrade and reboot. A 5 GHz client reached the internet. Testing on 2.4 GHz covered AP startup only. Subsequent changes to VLAN handling, TX queue sizing, optional NAPI and batched wireless setup still need hardware testing. Results marked as previous builds below refer to `rtl8192fe 3.8.0`.

## Hardware Specs

- **SoC**: Realtek **RTL8197FN** (MIPS 24Kc, 2.4 GHz 2T2R Wi-Fi, integrated 5-port 10/100 switch, 40 MHz XTAL)
- **5 GHz Wi-Fi**: Realtek **RTL8822BE** (PCIe, 802.11ac Wave 2 2T2R, internal FEM `RFE5`, DL MU-MIMO)
- **RAM / Flash**: 64 MiB RAM / 8 MiB SPI NOR (`bootloader` 256 KiB, `firmware` 2.75 MiB, `rootfs` 5.00 MiB)
- **Factory nvmem (`mtd0`)**: MAC `@0x20007`, 5 GHz cal `@0x20013` (`0x640`), 2.4 GHz cal `@0x20653` (`0x640`)

## Board-Specific Fixes & Notes

- **Ethernet (`rtl8197f_eth.c`)**: The SoC's integrated 5-port FE switch is driven as a Linux DSA switch (`eth0` conduit, `wan`/`lan1`–`lan4` user ports, RTL8_4 tag) with hardware IRQ (`MIPS 4`) and `CPUIISR PKTHDR_RUNOUT` W1C clear. Verified on hardware: per-port traffic, WAN/LAN isolation, and real link state. Physical LAN jacks are wired in reverse (LAN1 = switch port 4, LAN4 = port 1); the DT labels are swapped to match. LAN-to-LAN traffic stays in hardware (VLAN 1 / VLAN 2 isolation). Port link state is reported via `phy_read`/`phy_write` on the internal PHYs (MDIO addr = port index, WAN at addr 8; `CONFIG_GENERIC_PHY=y` is required for the RTL8208-class PHY ID `001c:c882`). `phylink_get_caps` declares `INTERNAL`/`MII`/`RMII`/`GMII` plus 10/100 `mac_capabilities`, without which phylink validation rejects the PHY. The benign `Failed to create a device link to DSA switch` warning is expected: conduit and switch share one platform device. LuCI "Port status" shows the DSA ports as `br-lan` members (no switch MIB is exposed).
- **First-boot Wi-Fi (`/etc/init.d/boot`)**: `wifi config` runs after `kmodloader` so the rtl8192cd driver is loaded before detection; previously detection ran first and `/etc/config/wireless` was left empty. The netifd handler defaults missing `band`/`channel`/`htmode` by interface (wlan0: 2g/1/HT20, wlan1: 5g/36/VHT80), since LuCI drops those options when saving.
- **RF Calibration ([`732-a604mu-radio-init.patch`](../patches/rtl8192cd/732-a604mu-radio-init.patch))**: Loads per-channel TX power, `xCap`, thermal meter, and RFE type (`RFE2` for 2.4 GHz, `RFE5` for 5 GHz) directly from `mtd0` nvmem at boot.
- **5 GHz DL MU-MIMO**: Enabled at boot (`txbf=1`, `txbfer=1`, `txbf_mu=1`, `applyVmatrix=1`); verified on the prior build with 2 MU-capable clients (sounding, BB pairing `bitmap=0x0001`, and MU TX queue grouping).
- **2.4 GHz TX AMSDU Guard ([`745-swq-timers-and-aggregation.patch`](../patches/rtl8192cd/745-swq-timers-and-aggregation.patch))**: Guards `SUPPORT_TX_SWQ_AMSDU` with `IS_SUPPORT_TX_AMSDU(priv)` because RTL8197F lacks hardware TX AMSDU.
- **A-MPDU / A-MSDU (`rtl8192cd.sh`)**: A-MPDU (`ampdu`) is on by default for HT/VHT modes. A-MSDU in A-MPDU (`amsdu`) is off by default: the driver resets `dot11nAMSDU` to 2 on `ifconfig up`, so the handler sets `amsdu=0` after bringing the radio up to avoid MIPS CPU overhead. Re-enable manually with `rtlmib <iface> set amsdu=2`.
- **64 MiB RAM & 8 MiB Flash**: `a604mu-minfree` sets `vm.min_free_kbytes=4096` before Wi-Fi init to prevent OOM; `CONFIG_KERNEL_KALLSYMS=n` keeps the compressed kernel within the 2.75 MiB `mtd1` limit.
- **RESET Button (`rtl8197f-a604mu.dts`)**: Uses `KEY_RESTART` (`0x198`) and node name `gpio-keys-polled` to bind the polled driver cleanly.
- **Associated Stations (`iwinfo` WEXT backend)**: `state` is printed in hex (`%x`) as a bitmask: `401` = `WIFI_AUTH_SUCCESS|WIFI_ASOC_STATE`, and `405` adds `WIFI_SLEEP_STATE` (a dozing but still associated station, e.g. an idle iPhone). The assoclist parser therefore tests `(state & 0x401) == 0x401` instead of equality with `401`, which used to hide sleeping stations.
- **Memory Pressure (64 MiB)**: `MemAvailable` stays around 5 MiB under load (Wi-Fi driver pools + skb caches); `netifd` may be OOM-killed and restarted under connection storms. No leak was found (Slab stable over sampling); reboot after heavy use.
- **Runtime Note**: Do not `rmmod rtl8192cd` on a live router (vendor teardown crash); apply driver updates via `sysupgrade`.

## Future Work

- **DSA FDB/MDB offload**: Static forwarding-database and multicast-database programming is not implemented yet; hardware learning covers the default setup.
- **Wi-Fi RX NAPI (2.4 GHz + 5 GHz)**: The previous `rtl8192fe` Wi-Fi RX path was tasklet-based (`RX_TASKLET` forced on in `8192cd_cfg.h`), so upload saturates the single MIPS core in softirq (measured `sirq 61%`, upload capped at ~25 Mbps on 2.4 GHz, ping 552 ms under upload load on 5 GHz). Convert the Wi-Fi RX path to NAPI polling with GRO, mirroring the wired `rtl8197f_eth.c` driver (`netif_napi_add` + `napi_gro_receive`). The wired Ethernet path already uses NAPI/GRO.
