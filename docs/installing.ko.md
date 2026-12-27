# 설치 및 복구

[English](installing.md) | **한국어**

> 플래시 중 공유기 전원을 끄지 마세요. 업그레이드는 부트로더(`0x0..0x3ffff`)를 건드리지 않으므로 문제가 생겨도 TFTP 복구 모드로 정품 펌웨어 복구가 가능합니다.

## 1. 정품 펌웨어 → OpenWrt (최초 설치)

1. `openwrt-a604mu-factory.bin` 파일을 **`a604mu_ml_16_019.bin`** 으로 이름 변경합니다.
2. 정품 웹 UI의 **시스템 → 펌웨어 업그레이드(수동)**에서 업로드합니다.
3. 재부팅(약 1분) 후 **유선 LAN**으로 연결합니다 (`192.168.1.1`).
4. `http://192.168.1.1` (LuCI) 또는 `ssh root@192.168.1.1`로 접속해 루트 비밀번호를 설정하고 Wi-Fi를 활성화합니다 (공식 OpenWrt 정책에 따라 초기 설치 시 Wi-Fi는 꺼져 있습니다).

## 2. OpenWrt 업그레이드 (`sysupgrade`)

### 권장 방법 (SSH)

```sh
scp -O openwrt-a604mu-sysupgrade.bin root@192.168.1.1:/tmp/sysupgrade.bin
ssh root@192.168.1.1 "sysupgrade --test /tmp/sysupgrade.bin"
ssh root@192.168.1.1 "sysupgrade -v /tmp/sysupgrade.bin"      # 설정 유지
# ssh root@192.168.1.1 "sysupgrade -n /tmp/sysupgrade.bin"   # 설정 초기화 (유선 LAN 권장)
```

### LuCI 웹 UI 참고

`mtd1`(`firmware`, 2.75 MiB)과 `mtd2`(`rootfs`, 5.00 MiB)가 분리되어 있어 LuCI가 `"image does not fit into the flash memory"` 오탐 경고를 표시할 수 있습니다. `SHA256SUMS`가 일치한다면 **Force upgrade** 체크 후 진행해도 안전합니다 (`platform.sh`가 커널과 루트FS를 자동으로 나누어 기록합니다).

## 3. 버튼 및 LED

- **RESET (GPIO 19)**: 짧게 누름(<1초) 재부팅, 5초 이상 길게 누름 공장초기화.
- **WPS**: SoC GPIO 미배선 (미지원).
- **LED**: `blue:cpu`(시스템), `blue:wlan2g`(`wlan0`), `blue:wlan5g`(`wlan1`).

## 4. 설치 후 권장 설정

CPU 부하를 줄이기 위해 Software Flow Offloading 활성화를 권장합니다 (`eth1 txqueuelen=64`와 `vm.min_free_kbytes=4096`은 첫 부팅 시 자동 적용됩니다):

```sh
uci set firewall.@defaults[0].flow_offloading='1'
uci commit firewall
/etc/init.d/firewall restart
```

## 5. 정품 펌웨어 TFTP 복구

1. WAN 선을 분리하고 PC를 LAN 포트에 직접 연결합니다.
2. **RESET** 버튼을 누른 채 전원을 켜 부트로더 복구 모드에 진입합니다.
3. PC 이더넷 고정 IP를 `192.168.0.2/24`로 설정합니다.
4. `tftp` binary 모드로 `192.168.0.1`에 정품 펌웨어 백업(`a604mu_ml_16_018.bin`)을 전송합니다.
