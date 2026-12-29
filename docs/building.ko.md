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

`rtl8192fe/`에는 저장소에 가져온 드라이버 버전을 유지합니다. 이 버전에는 기존 A604MU 보드 지원 코드와 `a604mu.mk`, `Kconfig.a604mu`가 포함되어 있습니다. 이후 수정은 `patches/rtl8192fe/NNN-설명.patch`에 기능별로 분리합니다. `build.sh`가 세 자리 번호로 시작하는 패치를 자동으로 복사하고 OpenWrt가 커널 빌드 트리에 번호순으로 적용합니다.

드라이버 업데이트 후 `python3 -m unittest discover -s tests -p test_rtl8192fe.py`로 임시 복사본에서 패치 충돌과 동작을 확인하세요. 상위 커널의 Makefile과 Kconfig를 수정하는 737번 패치는 전체 빌드에서 확인합니다.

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

```sh
git tag v1.0.0
git push origin v1.0.0
```
