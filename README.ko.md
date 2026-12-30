# OpenWrt for ipTIME A604MU

[English](README.md) | **한국어**

ipTIME A604MU (**Realtek RTL8197FN** SoC + **RTL8822BE** 5 GHz PCIe) 공유기용 비공식 OpenWrt 포트입니다.  
OpenWrt `main` (**Linux 6.18.68**, **LuCI `luci-light`**)과 Realtek 통합 무선 드라이버 **`rtl8192cd 4.0.8.5`** 기반으로 빌드됩니다.

> OpenWrt, ipTIME, Realtek 어느 쪽도 이 프로젝트를 보증하거나 후원하지 않습니다.

## 현재 상태

> Cudy GP3000 원본에서 가져온 `rtl8192cd 4.0.8.5`는 A604MU 실기기 검증 전입니다. 아래의 기존 실기기 결과는 `rtl8192fe 3.8.0`을 사용한 이전 빌드에 해당합니다.

| 기능 | 상태 | 세부 사항 |
|---|---|---|
| 부팅 / 플래시 / `sysupgrade` | 실기기 확인 필요 | 부트로더 보존, `mtd1` firmware (2.75 MiB) + `mtd2` rootfs (5.00 MiB) |
| 유선 LAN / WAN (`lan1`–`lan4` / `wan`) | 이전 빌드에서 확인 | 내장 5포트 10/100 스위치를 Linux DSA로 구동 (`eth0` conduit, RTL8_4 태그), 하드웨어 IRQ |
| 2.4 GHz Wi-Fi (`wlan0`) | 실기기 확인 필요 | RTL8197FN, 플래시 RF 보정(`RFE2`, 40 MHz XTAL), TX AMSDU 가드 |
| 5 GHz Wi-Fi (`wlan1`) | 실기기 확인 필요 | RTL8822BE, 플래시 RF 보정(`RFE5`, `xCap`/`Ther`/TX 파워), **802.11ac Wave 2 DL MU-MIMO** |
| LuCI / `libiwinfo` | 실기기 확인 필요 | `luci-light`, WEXT `libiwinfo` 백엔드(`rtl8192cd` 패치), PPPoE + IPv6 (`odhcpd-ipv6only`) |
| LED 및 RESET 버튼 | 이전 빌드에서 확인 | `cpu`, `wlan2g`, `wlan5g` LED; RESET (GPIO 19): 짧게 재부팅, 5초 이상 공장초기화 |
| WPS 버튼 | 미지원 | 물리 WPS 버튼이 SoC GPIO에 배선되지 않음 |

## 기본값

클린 설치 시 공식 OpenWrt 기본값이 적용됩니다:
- **LAN IP**: `192.168.1.1` (DHCP 활성), 호스트명 `OpenWrt`, 루트 비밀번호 없음
- **Wi-Fi**: SSID `OpenWrt`, 암호화 `none`, **초기 비활성** (`disabled=1`) — 유선 LAN으로 접속해 비밀번호 설정 후 Wi-Fi 활성화

## 빠른 시작

```sh
./build.sh                  # macOS / Windows (Docker Desktop): Docker 빌드
./build.sh --fast           # 캐시 재사용 증분 빌드
./build.sh --native         # Linux / Windows WSL2 (Ubuntu): 네이티브 빌드 (Docker 불필요)
```

> 네이티브 Windows(cmd/PowerShell)에서는 OpenWrt 빌드가 불가능하므로 **WSL2(Ubuntu)에서 `--native`** 또는 **Docker Desktop**을 사용하세요.

## 문서

- [설치 및 복구](docs/installing.ko.md)
- [빌드 및 CI/CD](docs/building.ko.md)
- [하드웨어 지원](docs/hardware-verification.ko.md)
- [구성 요소 및 라이선스](SOURCES.ko.md)

## 라이선스

이 저장소와 vendored `rtl8192cd/` 드라이버는 **GPL-2.0** 라이선스를 따릅니다 ([LICENSE](LICENSE)).
