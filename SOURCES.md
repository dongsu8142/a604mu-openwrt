# Components & License

**English** | [한국어](SOURCES.ko.md)

Third-party components retain their individual notices and terms.

| Component | Location | Notes |
|---|---|---|
| `rtl8192cd 4.0.8.5` Wi-Fi driver (2.4G + 5G) | `rtl8192cd/`, `files/rtl8192cd/`, `patches/rtl8192cd/` | Realtek WLAN 4.0.8.5 unified driver with flash nvmem calibration (2.4G/5G), DL MU-MIMO, 8822B 5G channels, 2.4G AMSDU guard |
| `netifd` / `wifi` scripts & `rtlmib` | `files/target/linux/rtl819x/base-files/lib/`, `files/package/utils/rtlmib/` | Private MIB control and standard OpenWrt first-boot defaults |
| `libiwinfo` WEXT patches (`200`–`207`) | `files/package/network/utils/iwinfo/patches/` | `/proc` & MIB support for LuCI wireless status |
| LuCI `wireless.js` patch | `patches/luci/100-rtl8192cd-wireless.patch` | Encryption & `rtl8192cd` UI options |
| `rtl819x` platform, Ethernet, PCIe, loader | `patches/openwrt/`, `apply_a604mu.py`, `files/target/linux/rtl819x/image/a604mu-factory.py` | Platform drivers, internal switch, and factory image wrapper built from source |
| OpenWrt base, LuCI, packages | Cloned during build (`build.sh` `BASE_COMMIT` + `feeds.lock`) | Reproducibly pinned commits |

## Wi-Fi driver source

The unmodified driver comes from [GPL_for_GP3000.tar.gz](https://drive.google.com/file/d/10eBiUfZwf6FDRYrUq5c6ie59KTrJ5wGr/view?usp=sharing) on the [Cudy GP3000 1.0 download page](https://www.cudy.com/en-nordic/pages/download-center/gp3000-1-0).

- SHA-256 `0a5a5012e891872831963c687409fcb4f32c6bfa349e346227d94b59338fe288`
- `rtl9607-u2.2/linux-5.10.x/drivers/net/wireless/realtek/rtl8192cd/`
- `8192cd_cfg.h` — 4.0.8.5 (2023-08-09)

Board settings and compatibility code live in `files/rtl8192cd/`. Patches in `patches/rtl8192cd/` apply to the kernel build copy. Both radios use firmware and RF tables from the Cudy archive’s `WlanHAL/Data/` directory, including RTL8822BE firmware 31.0.0. Per-device RF calibration comes from the A604MU flash via nvmem.

## License

This repository and the vendored `rtl8192cd/` driver are licensed under **GPL-2.0** ([LICENSE](LICENSE)).
