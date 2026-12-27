# Components & License

**English** | [한국어](SOURCES.ko.md)

All components and patches in this repository are GPL-2.0 compatible.

| Component | Location | Notes |
|---|---|---|
| `rtl8192fe 3.8.0` Wi-Fi driver (2.4G + 5G) | `rtl8192fe/`, `patches/rtl8192fe/` | Realtek SDK 3.8.0 unified driver with flash nvmem calibration (2.4G/5G), DL MU-MIMO, 8822B 5G channels, 2.4G AMSDU guard |
| `netifd` / `wifi` scripts & `rtlmib` | `files/target/linux/rtl819x/base-files/lib/`, `files/package/utils/rtlmib/` | Private MIB control and standard OpenWrt first-boot defaults |
| `libiwinfo` WEXT patches (`200`–`206`) | `files/package/network/utils/iwinfo/patches/` | `/proc` & MIB support for LuCI wireless status |
| LuCI `wireless.js` patch | `patches/luci/100-rtl8192cd-wireless.patch` | Encryption & `rtl8192cd` UI options |
| `rtl819x` platform, Ethernet, PCIe, loader | `patches/openwrt/`, `apply_a604mu.py`, `files/target/linux/rtl819x/image/a604mu-factory.py` | Platform drivers, internal switch, and factory image wrapper built from source |
| OpenWrt base, LuCI, packages | Cloned during build (`build.sh` `BASE_COMMIT` + `feeds.lock`) | Reproducibly pinned commits |

## License

This repository and the vendored `rtl8192fe/` driver are licensed under **GPL-2.0** ([LICENSE](LICENSE)).
