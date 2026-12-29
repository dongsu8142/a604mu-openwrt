# 구성 요소 및 라이선스

[English](SOURCES.md) | **한국어**

외부 구성 요소의 저작권과 사용 조건은 각 파일의 고지를 따릅니다.

| 구성 요소 | 위치 | 설명 |
|---|---|---|
| `rtl8192fe 3.8.0` Wi-Fi 드라이버 (2.4G + 5G) | `rtl8192fe/`, `files/rtl8192fe/`, `patches/rtl8192fe/` | Realtek SDK 3.8.0 통합 드라이버 (2.4G/5G 플래시 nvmem 보정, DL MU-MIMO, 8822B 5G 채널, 2.4G AMSDU 가드) |
| `netifd` / `wifi` 스크립트 및 `rtlmib` | `files/target/linux/rtl819x/base-files/lib/`, `files/package/utils/rtlmib/` | 프라이빗 MIB 제어 및 공식 OpenWrt 초기 기본값 |
| `libiwinfo` WEXT 패치 (`200`–`206`) | `files/package/network/utils/iwinfo/patches/` | LuCI 무선 상태 표시용 `/proc` 및 MIB 연동 |
| LuCI `wireless.js` 패치 | `patches/luci/100-rtl8192cd-wireless.patch` | 암호화 및 `rtl8192cd` UI 옵션 지원 |
| `rtl819x` 플랫폼, 이더넷, PCIe, 로더 | `patches/openwrt/`, `apply_a604mu.py`, `files/target/linux/rtl819x/image/a604mu-factory.py` | 플랫폼 드라이버, 내장 스위치, 소스 빌드 기반 factory 이미지 래퍼 |
| OpenWrt 베이스, LuCI, packages | 빌드 시 클론 (`build.sh` `BASE_COMMIT` + `feeds.lock`) | 재현 빌드를 위한 커밋 고정 |

## 무선 드라이버 원본

[TP-Link Archer AX12 V1 GPL 배포 페이지](https://www.tp-link.com/en/support/download/archer-ax12/v1/)에서 2026-12-02 공개된 [GPL_AX12v1_261202.tar.gz](https://static.tp-link.com/upload/gpl-code/2026/202612/20261202/GPL_AX12v1_261202.tar.gz)의 다음 디렉터리를 그대로 사용합니다. 배포 날짜와 드라이버 버전은 별개입니다.

- SHA-256 `be096cbe2f680dc6ac40cc03cecdf95a92a0a111be4192b26f373bf044a79705`
- `GPL_AX12v1/rtl8197/backports-5.2.8-1/drivers/net/wireless/realtek/rtl8192fe/`
- `8192cd_cfg.h` — RTK-8192FE-wlan-driver 3.8.0 (2020-10-08)
- `git_info.h` — MAIN_SHA1 `98fa674fffac18322deeb75d878401e84df07362`

기존 A604MU 포트(`f6c4afc`)의 보드 설정, 커널 호환 코드와 RTL8822BE 전용 입력은 `files/rtl8192fe/`에 보관합니다. 5 GHz에는 기존 보드에서 사용한 펌웨어와 무선 설정표를 적용합니다. 2.4 GHz 펌웨어는 배포본과 기존 포트의 내용이 같습니다. 원본에 포함된 Windows 도구는 빌드에서 실행하지 않습니다.

## 라이선스

이 저장소와 vendored `rtl8192fe/` 드라이버는 **GPL-2.0** 라이선스를 따릅니다 ([LICENSE](LICENSE)).
