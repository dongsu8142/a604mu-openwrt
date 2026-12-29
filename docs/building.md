# Building & CI/CD

**English** | [한국어](building.ko.md)

## Requirements

- **macOS / Windows (Docker mode)**: Docker Desktop or OrbStack (`ubuntu:24.04` container)
- **Linux / Windows WSL2 (`--native` mode)**: Ubuntu/Debian Linux (no Docker required; build dependencies are installed automatically)
  - Native Windows (cmd/PowerShell) cannot build OpenWrt; use WSL2 (Ubuntu) or Docker.
- ~20 GB free disk space, 4 GB+ RAM

## Local Build

```sh
# macOS / Windows (Docker)
./build.sh                  # Clean build (auto-detects CPU cores)
./build.sh --fast           # Incremental build reusing cache

# Linux / Windows WSL2 (Native, no Docker)
./build.sh --native         # Clean build (work dir: .work/)
./build.sh --native --fast  # Incremental build
./build.sh --native 8       # Explicit parallel jobs
```

Optional environment variables:
- `OPENWRT_WORK_DIR`: custom work directory for `--native` mode (default: `.work/`)
- `OPENWRT_DL_DIR`: shared OpenWrt `dl/` tarball cache directory. Docker reuses a separate container per cache path. Run one build at a time because the containers share a work volume.
- `SKIP_APT=1`: skip automatic `apt-get` dependency installation in `--native` mode

## Updating the Wi-Fi driver

Keep `rtl8192fe/` at the imported driver version. This snapshot includes existing A604MU board support, `a604mu.mk` and `Kconfig.a604mu`. Put subsequent changes in separate `patches/rtl8192fe/NNN-description.patch` files by feature. `build.sh` copies patches with three-digit prefixes automatically and OpenWrt applies them in numerical order to the kernel build tree.

After a driver update, run `python3 -m unittest discover -s tests -p test_rtl8192fe.py` to check patch application and behavior on a temporary copy. The firmware build also checks patch 737 against the parent kernel Makefile and Kconfig.

## Outputs (`images/`)

`build.sh` checks sysupgrade metadata with OpenWrt `fwtool`, verifies both images with `tools/verify_factory_image.py`, and generates `SHA256SUMS`:

- `openwrt-a604mu-factory.bin` — first install from stock firmware (`0x7C0000`)
- `openwrt-a604mu-sysupgrade.bin` — OpenWrt-to-OpenWrt upgrade
- `SHA256SUMS` — SHA-256 checksums

## GitHub Actions CI/CD

[.github/workflows/build.yml](../.github/workflows/build.yml) automates testing, building, and releases on `ubuntu-24.04` natively (no Docker):

- **Pull Request**: runs static checks (`test` job) on every PR; firmware build & artifact upload (`build` job) runs only after the PR is **approved**.
- **Push to `main` (or manual dispatch)**: runs `test` and `build`, uploading `openwrt-a604mu-factory.bin`, `openwrt-a604mu-sysupgrade.bin`, and `SHA256SUMS` as workflow artifacts.
- **Tag push (`v*`)**: builds, verifies, and publishes a **GitHub Release** with auto-generated changelog, firmware binaries, and `SHA256SUMS`.

```sh
git tag v1.0.0
git push origin v1.0.0
```
