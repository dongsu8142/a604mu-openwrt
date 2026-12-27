# 하드웨어 지원 (ipTIME A604MU)

[English](hardware-verification.md) | **한국어**

## 하드웨어 사양

- **SoC**: Realtek **RTL8197FN** (MIPS 24Kc, 2.4 GHz 2T2R Wi-Fi, 5포트 10/100 스위치 내장, 40 MHz XTAL)
- **5 GHz Wi-Fi**: Realtek **RTL8822BE** (PCIe, 802.11ac Wave 2 2T2R, 내장 FEM `RFE5`, DL MU-MIMO)
- **RAM / Flash**: 64 MiB RAM / 8 MiB SPI NOR (`bootloader` 256 KiB, `firmware` 2.75 MiB, `rootfs` 5.00 MiB)
- **공장 캘리브레이션 nvmem (`mtd0`)**: MAC `@0x20007`, 5 GHz 보정 `@0x20013` (`0x640`), 2.4 GHz 보정 `@0x20653` (`0x640`)

## 보드 전용 수정 및 참고 사항

- **이더넷 (`rtl8197f_eth.c`)**: 내장 5포트 FE 스위치(`eth0` LAN / `eth1` WAN) 사용, 하드웨어 IRQ(`MIPS 4`), 공유 TX 링에서 `eth1` 큐 깨우기, `CPUIISR PKTHDR_RUNOUT` W1C 클리어 적용.
- **RF 캘리브레이션 (`rtl8192fe/8192cd_osdep.c`)**: 부팅 시 `mtd0` nvmem에서 채널별 TX 파워, `xCap`, 온도 기준값(`Ther`), RFE 타입(2.4 GHz `RFE2`, 5 GHz `RFE5`)을 직접 로드.
- **5 GHz DL MU-MIMO**: 부팅 시 자동 활성화(`txbf=1`, `txbfer=1`, `txbf_mu=1`, `applyVmatrix=1`). MU 지원 단말 2대 기준 사운딩·BB 페어링(`bitmap=0x0001`)·MU TX 큐 그룹핑 실기기 검증 완료.
- **2.4 GHz TX AMSDU 가드 (`rtl8192fe/core/8192cd_core_tx.c`)**: RTL8197F에 하드웨어 TX AMSDU가 없으므로 `SUPPORT_TX_SWQ_AMSDU` 경로에 `IS_SUPPORT_TX_AMSDU(priv)` 가드 적용.
- **64 MiB RAM & 8 MiB Flash**: `a604mu-minfree`가 Wi-Fi 초기화 전 `vm.min_free_kbytes=4096`을 설정해 OOM을 방지하며, `CONFIG_KERNEL_KALLSYMS=n`으로 압축 커널을 2.75 MiB `mtd1` 한도 내로 유지.
- **RESET 버튼 (`rtl8197f-a604mu.dts`)**: `KEY_RESTART`(`0x198`) 및 노드 이름 `gpio-keys-polled`로 polled 드라이버 정상 바인딩.
- **런타임 주의사항**: 실행 중인 공유기에서 `rmmod rtl8192cd`를 수행하지 마세요(벤더 드라이버 종료 경로 크래시). 드라이버 변경은 `sysupgrade`로 적용합니다.

## 추후 과제

- **스위치 포트별 인터페이스 분리 (`lan1`–`lan4`, `wan` / Linux DSA)**: 현재 내장 5포트 10/100 스위치는 `eth0`(LAN 1–4, 하드웨어 VLAN 1)과 `eth1`(WAN 포트 0, 하드웨어 VLAN 2) 2개 인터페이스로만 노출되어 LuCI의 Port status에도 2개만 표시됩니다. 포트별 개별 제어를 위한 Linux DSA 드라이버 구현은 2.75 MiB `mtd1` 커널 파티션 여유(~100 KiB) 제약과 실기기 검증 범위 때문에 추후 과제로 남겨두었습니다.
  - 참고: 단순 소프트웨어 브릿지 기반 5포트 분리는 LAN 간 유선 통신까지 660 MHz 싱글코어 CPU를 타게 되므로 채택하지 않았습니다.
