# 구성 요소 및 라이선스

[English](SOURCES.md) | **한국어**

이 저장소의 모든 구성 요소와 패치는 GPL-2.0 호환 라이선스를 따릅니다.

| 구성 요소 | 위치 | 설명 |
|---|---|---|
| `rtl8192fe 3.8.0` Wi-Fi 드라이버 (2.4G + 5G) | `rtl8192fe/`, `patches/rtl8192fe/` | Realtek SDK 3.8.0 통합 드라이버 (2.4G/5G 플래시 nvmem 보정, DL MU-MIMO, 8822B 5G 채널, 2.4G AMSDU 가드) |
| `netifd` / `wifi` 스크립트 및 `rtlmib` | `files/target/linux/rtl819x/base-files/lib/`, `files/package/utils/rtlmib/` | 프라이빗 MIB 제어 및 공식 OpenWrt 초기 기본값 |
| `libiwinfo` WEXT 패치 (`200`–`206`) | `files/package/network/utils/iwinfo/patches/` | LuCI 무선 상태 표시용 `/proc` 및 MIB 연동 |
| LuCI `wireless.js` 패치 | `patches/luci/100-rtl8192cd-wireless.patch` | 암호화 및 `rtl8192cd` UI 옵션 지원 |
| `rtl819x` 플랫폼, 이더넷, PCIe, 로더 | `patches/openwrt/`, `apply_a604mu.py`, `files/target/linux/rtl819x/image/a604mu-factory.py` | 플랫폼 드라이버, 내장 스위치, 소스 빌드 기반 factory 이미지 래퍼 |
| OpenWrt 베이스, LuCI, packages | 빌드 시 클론 (`build.sh` `BASE_COMMIT` + `feeds.lock`) | 재현 빌드를 위한 커밋 고정 |

## 라이선스

이 저장소와 vendored `rtl8192fe/` 드라이버는 **GPL-2.0** 라이선스를 따릅니다 ([LICENSE](LICENSE)).
