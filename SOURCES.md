# Components & License

**English** | [한국어](SOURCES.ko.md)

Third-party components retain their individual notices and terms.

| Component | Location | Notes |
|---|---|---|
| `rtl8192fe 3.8.0` Wi-Fi driver (2.4G + 5G) | `rtl8192fe/`, `files/rtl8192fe/`, `patches/rtl8192fe/` | Realtek SDK 3.8.0 unified driver with flash nvmem calibration (2.4G/5G), DL MU-MIMO, 8822B 5G channels, 2.4G AMSDU guard |
| `netifd` / `wifi` scripts & `rtlmib` | `files/target/linux/rtl819x/base-files/lib/`, `files/package/utils/rtlmib/` | Private MIB control and standard OpenWrt first-boot defaults |
| `libiwinfo` WEXT patches (`200`–`206`) | `files/package/network/utils/iwinfo/patches/` | `/proc` & MIB support for LuCI wireless status |
| LuCI `wireless.js` patch | `patches/luci/100-rtl8192cd-wireless.patch` | Encryption & `rtl8192cd` UI options |
| `rtl819x` platform, Ethernet, PCIe, loader | `patches/openwrt/`, `apply_a604mu.py`, `files/target/linux/rtl819x/image/a604mu-factory.py` | Platform drivers, internal switch, and factory image wrapper built from source |
| OpenWrt base, LuCI, packages | Cloned during build (`build.sh` `BASE_COMMIT` + `feeds.lock`) | Reproducibly pinned commits |

## Wi-Fi driver source

The unmodified driver tree comes from [GPL_AX12v1_261202.tar.gz](https://static.tp-link.com/upload/gpl-code/2026/202612/20261202/GPL_AX12v1_261202.tar.gz), published on 2026-12-02 on the [TP-Link Archer AX12 V1 GPL page](https://www.tp-link.com/en/support/download/archer-ax12/v1/). The archive date and driver version are independent.

- SHA-256 `be096cbe2f680dc6ac40cc03cecdf95a92a0a111be4192b26f373bf044a79705`
- `GPL_AX12v1/rtl8197/backports-5.2.8-1/drivers/net/wireless/realtek/rtl8192fe/`
- `8192cd_cfg.h` — RTK-8192FE-wlan-driver 3.8.0 (2020-10-08)
- `git_info.h` — MAIN_SHA1 `98fa674fffac18322deeb75d878401e84df07362`

Board configuration, compatibility code and RTL8822BE inputs from the previous A604MU port (`f6c4afc`) live in `files/rtl8192fe/`. The 5 GHz radio retains the board's firmware and radio tables. The 2.4 GHz firmware matches the vendor bytes. The build does not run the bundled Windows utilities.

## License

This repository and the vendored `rtl8192fe/` driver are licensed under **GPL-2.0** ([LICENSE](LICENSE)).
