# Hardware Support (ipTIME A604MU)

**English** | [한국어](hardware-verification.ko.md)

## Hardware Specs

- **SoC**: Realtek **RTL8197FN** (MIPS 24Kc, 2.4 GHz 2T2R Wi-Fi, integrated 5-port 10/100 switch, 40 MHz XTAL)
- **5 GHz Wi-Fi**: Realtek **RTL8822BE** (PCIe, 802.11ac Wave 2 2T2R, internal FEM `RFE5`, DL MU-MIMO)
- **RAM / Flash**: 64 MiB RAM / 8 MiB SPI NOR (`bootloader` 256 KiB, `firmware` 2.75 MiB, `rootfs` 5.00 MiB)
- **Factory nvmem (`mtd0`)**: MAC `@0x20007`, 5 GHz cal `@0x20013` (`0x640`), 2.4 GHz cal `@0x20653` (`0x640`)

## Board-Specific Fixes & Notes

- **Ethernet (`rtl8197f_eth.c`)**: Uses the SoC's integrated 5-port FE switch (`eth0` LAN / `eth1` WAN) with hardware IRQ (`MIPS 4`), shared TX ring wakeup for `eth1`, and `CPUIISR PKTHDR_RUNOUT` W1C clear.
- **RF Calibration (`rtl8192fe/8192cd_osdep.c`)**: Loads per-channel TX power, `xCap`, thermal meter, and RFE type (`RFE2` for 2.4 GHz, `RFE5` for 5 GHz) directly from `mtd0` nvmem at boot.
- **5 GHz DL MU-MIMO**: Enabled at boot (`txbf=1`, `txbfer=1`, `txbf_mu=1`, `applyVmatrix=1`); verified on hardware with 2 MU-capable clients (sounding, BB pairing `bitmap=0x0001`, and MU TX queue grouping).
- **2.4 GHz TX AMSDU Guard (`rtl8192fe/core/8192cd_core_tx.c`)**: Guards `SUPPORT_TX_SWQ_AMSDU` with `IS_SUPPORT_TX_AMSDU(priv)` because RTL8197F lacks hardware TX AMSDU.
- **64 MiB RAM & 8 MiB Flash**: `a604mu-minfree` sets `vm.min_free_kbytes=4096` before Wi-Fi init to prevent OOM; `CONFIG_KERNEL_KALLSYMS=n` keeps the compressed kernel within the 2.75 MiB `mtd1` limit.
- **RESET Button (`rtl8197f-a604mu.dts`)**: Uses `KEY_RESTART` (`0x198`) and node name `gpio-keys-polled` to bind the polled driver cleanly.
- **Runtime Note**: Do not `rmmod rtl8192cd` on a live router (vendor teardown crash); apply driver updates via `sysupgrade`.

## Future Work

- **Per-port Switch Interfaces (`lan1`–`lan4`, `wan` / Linux DSA)**: The internal 5-port 10/100 switch is currently exposed as two interfaces—`eth0` (LAN ports 1–4, hardware VLAN 1) and `eth1` (WAN port 0, hardware VLAN 2)—so LuCI Port Status shows 2 ports. Splitting out individual ports via a Linux DSA driver is deferred because it adds significant kernel size against the tight 2.75 MiB `mtd1` limit (~100 KiB free) and requires hardware validation.
  - Note: A software-only 5-`net_device` bridge split was avoided because LAN-to-LAN traffic would traverse the 660 MHz single-core CPU instead of hardware switching.
