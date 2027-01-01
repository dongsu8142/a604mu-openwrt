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

Keep `rtl8192cd/` identical to the archive in [SOURCES.md](../SOURCES.md). `tools/prepare_rtl8192cd.py` stages board settings and compatibility code from `files/rtl8192cd/` in the kernel copy. It generates `data_*.c` from the original `WlanHAL/Data/8197F/` and `WlanHAL/Data/8822B/` inputs. OpenWrt applies `patches/rtl8192cd/NNN-description.patch` in numerical order. After the build, the script checks the root filesystem's `rtl8192cd.ko` for both firmware images and the MIB names used by `netifd`.

1. Check the new archive SHA-256 and version headers. Replace the entire source directory to avoid stale files. Preserve executable bits and symbolic links.
2. After verifying the import, update the source record and the snapshot digest in `tests/test_rtl8192cd.py`. Change the radio firmware hashes only after reviewing an intentional firmware change.
3. Run `python3 -m unittest discover -s tests -p test_rtl8192cd.py` on a temporary copy. Refresh conflicting patches and run `./build.sh --fast` to check patch 737 against the parent kernel Makefile and Kconfig as well.

## Wi-Fi NAPI

**Keep the default tasklet receive path on v1.2.0.** The experimental NAPI/GRO path showed Wi-Fi loss during upload warm-up and an unexpected reboot. Development builds with the NAPI IRQ fix still require hardware validation. They keep `napi=1` as an opt-in for bounded polling, use the same `netif_rx()` delivery as tasklet mode, and do not enable Wi-Fi GRO.

`cat /sys/module/rtl8192cd/parameters/napi` should print `N`. If you previously added `napi=1`, connect over Ethernet, remove that option from `/etc/modules.d/60-rtl8192cd` and reboot. Avoid unloading the running driver.

For hardware validation on a development build, keep a separate wired management connection and a settings backup. Add `napi=1` to the `rtl8192cd` line in that file and reboot; verify the parameter reads `Y`. With the test client associated to each band in turn, run sustained TCP uploads and downloads, then reconnect and repeat. Check that management stays reachable, the boot ID does not change, and the kernel log has no oops, watchdog, or OOM events. Restore tasklet mode over Ethernet if either band fails.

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

For custom release notes, add `docs/releases/<tag>.md`. The first line must be a level-one heading. It becomes the release title, and the body appears before the generated changelog.

```sh
git tag v1.0.0
git push origin v1.0.0
```
