# 빌드 및 CI/CD

[English](building.md) | **한국어**

## 요구사항

- **macOS / Windows (Docker 모드)**: Docker Desktop 또는 OrbStack (`ubuntu:24.04` 컨테이너)
- **Linux / Windows WSL2 (`--native` 모드)**: Ubuntu/Debian Linux (Docker 불필요, 빌드 패키지 자동 설치)
  - 네이티브 Windows(cmd/PowerShell)에서는 OpenWrt 빌드가 불가능하므로 WSL2(Ubuntu) 또는 Docker를 사용하세요.
- 여유 디스크 ~20 GB, RAM 4 GB 이상

## 로컬 빌드

```sh
# macOS / Windows (Docker)
./build.sh                  # 클린 빌드 (CPU 코어 수 자동 감지)
./build.sh --fast           # 캐시 재사용 증분 빌드

# Linux / Windows WSL2 (네이티브, Docker 불필요)
./build.sh --native         # 클린 빌드 (작업 경로: .work/)
./build.sh --native --fast  # 캐시 재사용 증분 빌드
./build.sh --native 8       # 병렬 잡 수 직접 지정
```

선택 환경 변수:
- `OPENWRT_WORK_DIR`: `--native` 모드 작업 디렉터리 지정 (기본 `.work/`)
- `OPENWRT_DL_DIR`: OpenWrt `dl/` 소스 타르볼 캐시 공유 경로. Docker 모드에서는 경로별로 별도 컨테이너를 재사용합니다. 작업 볼륨은 공유하므로 빌드는 한 번에 하나씩 실행하세요.
- `SKIP_APT=1`: `--native` 모드에서 `apt-get` 의존성 자동 설치 생략

## 무선 드라이버 업데이트

[`SOURCES.ko.md`](../SOURCES.ko.md)에 기록한 배포본의 `rtl8192cd/`를 그대로 유지합니다. `tools/prepare_rtl8192cd.py`는 커널 빌드용 복사본에 `files/rtl8192cd/`의 보드 설정과 호환 코드를 추가합니다. 두 무선 칩의 `data_*.c` 배열은 원본의 `WlanHAL/Data/8197F/`와 `WlanHAL/Data/8822B/`에서 생성합니다. OpenWrt는 `patches/rtl8192cd/NNN-설명.patch`를 번호순으로 적용합니다. 빌드 후에는 루트 파일 시스템의 `rtl8192cd.ko`에 두 펌웨어와 `netifd`가 쓰는 MIB 항목이 포함됐는지 확인합니다.

1. 새 배포본의 SHA-256과 버전 헤더를 확인합니다. 원본 디렉터리는 기존 파일이 남지 않도록 통째로 교체하고 실행 권한과 심볼릭 링크를 보존합니다.
2. 원본과 비교한 뒤 출처와 `tests/test_rtl8192cd.py`의 원본 해시를 갱신합니다. 무선 펌웨어 해시는 해당 칩의 펌웨어 변경을 확인한 경우에만 갱신합니다.
3. `python3 -m unittest discover -s tests -p test_rtl8192cd.py`로 임시 복사본에서 검증합니다. 충돌한 패치만 수정하고 `./build.sh --fast`로 상위 커널의 Makefile과 Kconfig에 적용되는 737번 패치까지 확인합니다.

## Wi-Fi NAPI

**v1.2.0에서는 기본 tasklet 수신 경로를 유지하세요.** 실험용 NAPI/GRO 경로에서 업로드 시작 중 무선 연결 끊김과 예기치 않은 재부팅이 관찰됐습니다. NAPI IRQ를 수정한 개발 빌드도 실기기 검증이 필요합니다. 개발 빌드에서 `napi=1`은 수신 폴링만 켭니다. 패킷은 tasklet 모드와 같은 `netif_rx()`로 전달하며 Wi-Fi GRO는 켜지지 않습니다.

`cat /sys/module/rtl8192cd/parameters/napi`의 기본 출력은 `N`입니다. 이전에 `napi=1`을 직접 추가했다면 유선으로 접속해 `/etc/modules.d/60-rtl8192cd`에서 해당 옵션을 제거하고 재부팅하세요. 실행 중인 드라이버를 언로드하지 마세요.

개발 빌드를 실기기에서 검증할 때는 별도의 유선 관리 연결을 확보하고 설정을 백업하세요. 해당 파일의 `rtl8192cd` 줄에 `napi=1`을 추가하고 재부팅한 뒤 파라미터가 `Y`인지 확인합니다. 클라이언트를 각 대역에 차례로 연결해 지속적인 TCP 업로드·다운로드를 실행하고, 재접속한 뒤 반복합니다. 관리 연결이 유지되는지, 부팅 ID가 그대로인지, 커널 로그에 oops·watchdog·OOM이 없는지 확인하세요. 어느 대역에서든 실패하면 유선으로 접속해 tasklet 모드로 복구하세요.

## 빌드 산출물 (`images/`)

`build.sh`는 OpenWrt `fwtool`로 sysupgrade 메타데이터를 확인하고 `tools/verify_factory_image.py`로 두 이미지를 검증한 뒤 `SHA256SUMS`를 생성합니다:

- `openwrt-a604mu-factory.bin` — 정품 펌웨어 최초 설치용 (`0x7C0000`)
- `openwrt-a604mu-sysupgrade.bin` — OpenWrt 업그레이드용
- `SHA256SUMS` — SHA-256 체크섬

## GitHub Actions CI/CD

[.github/workflows/build.yml](../.github/workflows/build.yml)이 `ubuntu-24.04` 러너에서 Docker 없이 네이티브로 테스트·빌드·릴리스를 자동화합니다:

- **Pull Request**: PR 제출/업데이트 시 정적 검사(`test` 잡)만 즉시 실행하고, PR이 **승인(Approved)** 되었을 때만 펌웨어 빌드 및 아티팩트 업로드(`build` 잡)를 실행합니다.
- **`main` 푸시 (또는 수동 실행)**: `test` → `build` 실행 후 `openwrt-a604mu-factory.bin`, `openwrt-a604mu-sysupgrade.bin`, `SHA256SUMS`를 아티팩트로 업로드합니다.
- **태그 푸시 (`v*`)**: 빌드·검증 통과 후 자동 생성 변경사항, 펌웨어 파일, `SHA256SUMS`와 함께 **GitHub Release**를 자동 발행합니다.

릴리즈별 안내는 `docs/releases/<태그>.md`에 작성합니다. 첫 줄의 1단계 제목을 GitHub 릴리즈 제목으로 사용하며 본문은 자동 생성 변경사항 앞에 표시됩니다.

```sh
git tag v1.0.0
git push origin v1.0.0
```
