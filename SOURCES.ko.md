# 구성 요소 및 라이선스

[English](SOURCES.md) | **한국어**

외부 구성 요소의 저작권과 사용 조건은 각 파일의 고지를 따릅니다.

| 구성 요소 | 위치 | 설명 |
|---|---|---|
| `rtl8192cd 4.0.8.5` Wi-Fi 드라이버 (2.4G + 5G) | `rtl8192cd/`, `files/rtl8192cd/`, `patches/rtl8192cd/` | Realtek WLAN 4.0.8.5 통합 드라이버 (2.4G/5G 플래시 nvmem 보정, DL MU-MIMO, 8822B 5G 채널, 2.4G AMSDU 가드) |
| `netifd` / `wifi` 스크립트 및 `rtlmib` | `files/target/linux/rtl819x/base-files/lib/`, `files/package/utils/rtlmib/` | 프라이빗 MIB 제어 및 공식 OpenWrt 초기 기본값 |
| `libiwinfo` WEXT 패치 (`200`–`206`) | `files/package/network/utils/iwinfo/patches/` | LuCI 무선 상태 표시용 `/proc` 및 MIB 연동 |
| LuCI `wireless.js` 패치 | `patches/luci/100-rtl8192cd-wireless.patch` | 암호화 및 `rtl8192cd` UI 옵션 지원 |
| `rtl819x` 플랫폼, 이더넷, PCIe, 로더 | `patches/openwrt/`, `apply_a604mu.py`, `files/target/linux/rtl819x/image/a604mu-factory.py` | 플랫폼 드라이버, 내장 스위치, 소스 빌드 기반 factory 이미지 래퍼 |
| OpenWrt 베이스, LuCI, packages | 빌드 시 클론 (`build.sh` `BASE_COMMIT` + `feeds.lock`) | 재현 빌드를 위한 커밋 고정 |

## 무선 드라이버 원본

[Cudy GP3000 1.0 다운로드 센터](https://www.cudy.com/en-nordic/pages/download-center/gp3000-1-0)에서 제공하는 [GPL_for_GP3000.tar.gz](https://drive.google.com/file/d/10eBiUfZwf6FDRYrUq5c6ie59KTrJ5wGr/view?usp=sharing)의 다음 디렉터리를 그대로 사용합니다.

- SHA-256 `0a5a5012e891872831963c687409fcb4f32c6bfa349e346227d94b59338fe288`
- `rtl9607-u2.2/linux-5.10.x/drivers/net/wireless/realtek/rtl8192cd/`
- `8192cd_cfg.h` — 4.0.8.5 (2023-08-09)

보드 설정과 커널 호환 코드는 `files/rtl8192cd/`에, 원본에 적용하는 패치는 `patches/rtl8192cd/`에 둡니다. 두 무선 칩의 펌웨어와 무선 설정표는 Cudy 배포본의 `WlanHAL/Data/`에서 가져옵니다. RTL8822BE 펌웨어는 31.0.0입니다. 기기별 RF 보정값은 A604MU 플래시의 nvmem에서 읽습니다.

## 라이선스

이 저장소와 vendored `rtl8192cd/` 드라이버는 **GPL-2.0** 라이선스를 따릅니다 ([LICENSE](LICENSE)).
