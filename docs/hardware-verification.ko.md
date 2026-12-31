# 하드웨어 지원 (ipTIME A604MU)

[English](hardware-verification.md) | **한국어**

> Cudy GP3000의 `rtl8192cd 4.0.8.5`를 적용한 `2542bcc`에서 설정 유지 업그레이드와 재부팅, 5 GHz 단말의 인터넷 접속을 확인했습니다. 2.4 GHz는 AP 기동까지 확인했습니다. 이후 변경한 VLAN 처리, TX 큐 크기, 선택형 NAPI 수신 경로와 무선 설정 일괄 적용은 실기기 검증이 남아 있습니다. 아래에서 이전 빌드로 표시한 결과는 `rtl8192fe 3.8.0` 기준입니다.

## 하드웨어 사양

- **SoC**: Realtek **RTL8197FN** (MIPS 24Kc, 2.4 GHz 2T2R Wi-Fi, 5포트 10/100 스위치 내장, 40 MHz XTAL)
- **5 GHz Wi-Fi**: Realtek **RTL8822BE** (PCIe, 802.11ac Wave 2 2T2R, 내장 FEM `RFE5`, DL MU-MIMO)
- **RAM / Flash**: 64 MiB RAM / 8 MiB SPI NOR (`bootloader` 256 KiB, `firmware` 2.75 MiB, `rootfs` 5.00 MiB)
- **공장 캘리브레이션 nvmem (`mtd0`)**: MAC `@0x20007`, 5 GHz 보정 `@0x20013` (`0x640`), 2.4 GHz 보정 `@0x20653` (`0x640`)

## 보드 전용 수정 및 참고 사항

- **이더넷 (`rtl8197f_eth.c`)**: 내장 5포트 FE 스위치를 Linux DSA 드라이버로 구동합니다(`eth0` conduit, `wan`/`lan1`–`lan4` user 포트, RTL8_4 태그), 하드웨어 IRQ(`MIPS 4`)와 `CPUIISR PKTHDR_RUNOUT` W1C 클리어 적용. 이전 빌드에서 검증한 항목은 포트별 트래픽, WAN/LAN 분리, 실제 링크 상태입니다. 물리 LAN 잭은 역순 배선(LAN1 = 스위치 포트 4, LAN4 = 포트 1)이라 DT 라벨을 맞췄습니다. LAN 간 통신은 하드웨어에서 처리됩니다(VLAN 1 / VLAN 2 분리). 포트 링크 상태는 내부 PHY(`phy_read`/`phy_write`, MDIO 주소 = 포트 인덱스, WAN은 주소 8)로 보고합니다(RTL8208 계열 PHY ID `001c:c882` 바인딩에는 `CONFIG_GENERIC_PHY=y` 필요). `phylink_get_caps`가 `INTERNAL`/`MII`/`RMII`/`GMII`와 10/100 `mac_capabilities`를 선언하지 않으면 phylink 검증이 PHY를 거부합니다. `Failed to create a device link to DSA switch` 경고는 conduit와 스위치가 같은 플랫폼 디바이스를 공유해서 생기는 무해한 경고입니다. LuCI의 Port status는 DSA 포트를 `br-lan` 멤버로 표시합니다(스위치 MIB 미노출).
- **첫 부팅 무선 (`/etc/init.d/boot`)**: `wifi config`를 `kmodloader`(드라이버 로드) **뒤**에 실행합니다. 이전에는 드라이버 로드 전에 감지가 돌아 `/etc/config/wireless`가 비어 있었습니다. netifd 핸들러는 `band`/`channel`/`htmode`가 빠졌을 때 인터페이스 기준( wlan0: 2g/1/HT20, wlan1: 5g/36/VHT80)으로 기본값을 채웁니다(LuCI 저장 시 해당 옵션이 빠지는 경우 대비).
- **RF 캘리브레이션 ([`732-a604mu-radio-init.patch`](../patches/rtl8192cd/732-a604mu-radio-init.patch))**: 부팅 시 `mtd0` nvmem에서 채널별 TX 파워, `xCap`, 온도 기준값(`Ther`), RFE 타입(2.4 GHz `RFE2`, 5 GHz `RFE5`)을 직접 로드.
- **5 GHz DL MU-MIMO**: 부팅 시 자동 활성화(`txbf=1`, `txbfer=1`, `txbf_mu=1`, `applyVmatrix=1`). 이전 빌드에서 MU 지원 단말 2대 기준 사운딩·BB 페어링(`bitmap=0x0001`)·MU TX 큐 그룹핑 실기기 검증 완료.
- **2.4 GHz TX AMSDU 가드 ([`745-swq-timers-and-aggregation.patch`](../patches/rtl8192cd/745-swq-timers-and-aggregation.patch))**: RTL8197F에 하드웨어 TX AMSDU가 없으므로 `SUPPORT_TX_SWQ_AMSDU` 경로에 `IS_SUPPORT_TX_AMSDU(priv)` 가드 적용.
- **A-MPDU / A-MSDU (`rtl8192cd.sh`)**: A-MPDU(`ampdu`)는 HT/VHT 모드에서 기본으로 켜집니다. A-MSDU in A-MPDU(`amsdu`)는 기본으로 꺼져 있습니다. 드라이버가 `ifconfig up` 시 `dot11nAMSDU`를 2로 되돌리므로, 핸들러가 무선 인터페이스 올린 뒤 `amsdu=0`을 설정해 MIPS CPU 부하를 피합니다. 필요하면 `rtlmib <iface> set amsdu=2`로 수동으로 켤 수 있습니다.
- **64 MiB RAM & 8 MiB Flash**: `a604mu-minfree`가 Wi-Fi 초기화 전 `vm.min_free_kbytes=4096`을 설정해 OOM을 방지하며, `CONFIG_KERNEL_KALLSYMS=n`으로 압축 커널을 2.75 MiB `mtd1` 한도 내로 유지.
- **RESET 버튼 (`rtl8197f-a604mu.dts`)**: `KEY_RESTART`(`0x198`) 및 노드 이름 `gpio-keys-polled`로 polled 드라이버 정상 바인딩.
- **연결된 단말 목록 (`iwinfo` WEXT 백엔드)**: `state`는 16진수(`%x`) 비트마스크로 출력됩니다. `401`은 `WIFI_AUTH_SUCCESS|WIFI_ASOC_STATE`이고, `405`는 여기에 `WIFI_SLEEP_STATE`가 더해진 값으로 절전 중인(그러나 여전히 연결된) 단말, 예컨대 유휴 상태의 iPhone입니다. 따라서 assoclist 파서는 `401`과의 동등 비교가 아니라 `(state & 0x401) == 0x401`을 검사합니다. 동등 비교만 쓰면 절전 중인 단말이 목록에서 사라졌습니다.
- **메모리 압박 (64 MiB)**: 부하 시 `MemAvailable`이 약 5 MiB 수준입니다(Wi-Fi 드라이버 풀 + skb 캐시). 접속 폭주 시 `netifd`가 OOM-kill되고 재시작됩니다. 누수는 확인되지 않았습니다(Slab이 샘플링 동안 일정). 무거운 사용 후에는 재부팅해 주세요.
- **런타임 주의사항**: 실행 중인 공유기에서 `rmmod rtl8192cd`를 수행하지 마세요(벤더 드라이버 종료 경로 크래시). 드라이버 변경은 `sysupgrade`로 적용합니다.

## 추후 과제

- **DSA FDB/MDB 오프로드**: 정적 포워딩 데이터베이스와 멀티캐스트 데이터베이스 프로그래밍은 미구현입니다. 하드웨어 학습으로 기본 설정은 동작합니다.
- **Wi-Fi RX NAPI (2.4GHz + 5GHz)**: 이전 빌드의 `rtl8192fe` Wi-Fi 수신 경로는 tasklet 기반입니다(`8192cd_cfg.h`에서 `RX_TASKLET` 강제 활성화). 업로드 시 단일 MIPS 코어가 softirq에 포화되어(실측 `sirq 61%`) 2.4GHz 업로드가 약 25Mbps에 막히고, 5GHz 업로드 부하 시 핑이 552ms까지 오릅니다. 유선 `rtl8197f_eth.c` 드라이버(`netif_napi_add` + `napi_gro_receive`)처럼 Wi-Fi RX 경로를 NAPI 폴링 + GRO로 변환합니다. 유선 이더넷 경로는 이미 NAPI/GRO를 사용합니다.
