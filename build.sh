#!/bin/bash
# One-shot reproducible OpenWrt build for ipTIME A604MU.
#
# Includes:
#   - OpenWrt main (Linux 6.18.68) + LuCI (luci-light)
#   - Feeds pinned to feeds.lock (reproducible builds)
#   - Realtek rtl8192fe 3.8.0 unified Wi-Fi driver (2.4G RTL8197FN + 5G RTL8822BE
#     with flash RF calibration and 802.11ac Wave 2 DL MU-MIMO)
#   - Internal 5-port 10/100 switch as Linux DSA (eth0 conduit, wan/lan1-lan4),
#     hardware IRQ mode, and CPUIISR PKTHDR_RUNOUT clear fix
#   - libiwinfo WEXT backend + rtl8192cd patches, LuCI wireless.js patch, rtlmib
#   - LEDs (cpu, wlan2g, wlan5g) and RESET button (GPIO 19)
#
# Usage: ./build.sh [--native] [--fast] [jobs]
#   --native  Build directly on a Linux host (Ubuntu/Debian, WSL2, GitHub Actions)
#             without Docker. Set OPENWRT_WORK_DIR to override the work directory.
#   --fast    Reuse existing staging_dir/build_dir/feeds cache for quick rebuilds.
# Outputs land in ./images/ when done.
set -euo pipefail
cd "$(dirname "$0")"
PORT_DIR="$(pwd)"
FAST=0
NATIVE=0
while [ $# -gt 0 ]; do
	case "$1" in
		--fast)   FAST=1; shift ;;
		--native) NATIVE=1; shift ;;
		*)        break ;;
	esac
done
JOBS="${1:-$(sysctl -n hw.ncpu 2>/dev/null || nproc 2>/dev/null || echo 4)}"
CONTAINER=a604mu-build
BASE_COMMIT=7f6df9c14112bc200681af45fcd7b96987e3d685

if [ "$NATIVE" -eq 1 ]; then
	if [ "$(uname -s)" != "Linux" ]; then
		echo "error: --native requires a Linux host (use Docker mode on macOS)" >&2
		exit 1
	fi
	WORK_DIR="${OPENWRT_WORK_DIR:-$PORT_DIR/.work}"
	mkdir -p "$WORK_DIR"
else
	WORK_DIR="/work"
fi

run_in_build() {
	if [ "$NATIVE" -eq 1 ]; then
		WORK_DIR="$WORK_DIR" bash -c "$1"
	else
		docker exec -e WORK_DIR="$WORK_DIR" "$CONTAINER" bash -c "$1"
	fi
}

run_make_in_build() {
	if [ "$NATIVE" -eq 1 ]; then
		if [ "$(id -u)" -eq 0 ]; then
			FORCE_UNSAFE_CONFIGURE=1 WORK_DIR="$WORK_DIR" CCACHE_DIR="${CCACHE_DIR:-}" CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-}" bash -c "$1"
		else
			WORK_DIR="$WORK_DIR" CCACHE_DIR="${CCACHE_DIR:-}" CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-}" bash -c "$1"
		fi
	else
		docker exec -e FORCE_UNSAFE_CONFIGURE=1 -e WORK_DIR="$WORK_DIR" "$CONTAINER" bash -c "$1"
	fi
}

copy_to_build() {
	local src="$1" rel="$2"
	if [ "$NATIVE" -eq 1 ]; then
		mkdir -p "$(dirname "$WORK_DIR/$rel")"
		rm -rf "$WORK_DIR/$rel"
		cp -a "$src" "$WORK_DIR/$rel"
	else
		docker cp "$src" "$CONTAINER:$WORK_DIR/$rel"
	fi
}

copy_from_build() {
	local rel="$1" dst="$2"
	if [ "$NATIVE" -eq 1 ]; then
		cp -a "$WORK_DIR/$rel" "$dst"
	else
		docker cp "$CONTAINER:$WORK_DIR/$rel" "$dst"
	fi
}

if [ "$NATIVE" -eq 1 ]; then
	echo "== native Linux build (work dir: $WORK_DIR)"
	if [ "${SKIP_APT:-0}" != "1" ] && command -v apt-get >/dev/null 2>&1; then
		SUDO=""
		[ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1 && SUDO="sudo"
		if ! dpkg -s build-essential >/dev/null 2>&1 || ! command -v dtc >/dev/null 2>&1 || { [ "${ENABLE_CCACHE:-0}" = "1" ] && ! command -v ccache >/dev/null 2>&1; }; then
			echo "== installing build dependencies"
			$SUDO apt-get update -qq
			$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
				build-essential ccache clang flex bison g++ gawk gettext git \
				libncurses-dev libssl-dev python3 rsync unzip zlib1g-dev \
				file wget time cpio patch diffutils device-tree-compiler xz-utils >/dev/null
		fi
	fi
else
	DOCKER_VOLS=(-v a604mu-work:/work)
	if [ -n "${OPENWRT_DL_DIR:-}" ]; then
		mkdir -p "$OPENWRT_DL_DIR"
		cache_dir="$(cd "$OPENWRT_DL_DIR" && pwd -P)"
		# Bind mounts cannot be changed on a running container.
		cache_id="$(python3 -c 'import hashlib, os, sys; print(hashlib.sha256(os.fsencode(sys.argv[1])).hexdigest()[:16])' "$cache_dir")"
		CONTAINER="$CONTAINER-dl-$cache_id"
		DOCKER_VOLS+=(-v "$cache_dir:/work/dl-cache")
	fi
	echo "== starting container $CONTAINER"
	if docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
		echo "== reusing running container $CONTAINER"
	else
		docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
		docker run -d --name "$CONTAINER" --dns 8.8.8.8 --dns 1.1.1.1 "${DOCKER_VOLS[@]}" ubuntu:24.04 sleep infinity >/dev/null
	fi

	echo "== installing build dependencies"
	run_in_build '
		set -e
		dpkg -s build-essential >/dev/null 2>&1 || {
			apt-get update -qq
			DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
				build-essential clang flex bison g++ gawk gettext git \
				libncurses-dev libssl-dev python3 rsync unzip zlib1g-dev \
				file wget time cpio patch diffutils device-tree-compiler xz-utils
		}' >/dev/null
fi

echo "== checking out OpenWrt @ $BASE_COMMIT (fast=$FAST)"
CLEAN_EXCLUDES="-e dl/"
if [ "$FAST" -eq 1 ]; then
	CLEAN_EXCLUDES="-e dl/ -e build_dir/ -e staging_dir/ -e feeds/ -e package/feeds/ -e tmp/"
fi
run_in_build "
	set -e
	test -d \"\$WORK_DIR/openwrt/.git\" || git clone -q https://github.com/openwrt/openwrt.git \"\$WORK_DIR/openwrt\"
	cd \"\$WORK_DIR/openwrt\"
	git cat-file -e $BASE_COMMIT^{commit} 2>/dev/null || git fetch -q --depth=1 origin $BASE_COMMIT || git fetch -q --unshallow origin
	git checkout -q --force $BASE_COMMIT
	git reset -q --hard
	git clean -qfd $CLEAN_EXCLUDES
	# The ucode /usr/bin/iwinfo (wifi-scripts) enumerates only nl80211
	# interfaces, so on wext-only radios it finds nothing and prints usage
	# for every command. Drop it so the C CLI from libiwinfo (wext backend)
	# stays installed at /usr/bin/iwinfo.
	rm -f package/network/config/wifi-scripts/files-ucode/usr/bin/iwinfo
"

if [ "$NATIVE" -eq 1 ] && [ -n "${OPENWRT_DL_DIR:-}" ]; then
	mkdir -p "$OPENWRT_DL_DIR"
	if [ ! -L "$WORK_DIR/openwrt/dl" ]; then
		rm -rf "$WORK_DIR/openwrt/dl"
		ln -s "$OPENWRT_DL_DIR" "$WORK_DIR/openwrt/dl"
	fi
fi

echo "== updating and installing feeds (pinned by feeds.lock)"
if [ -f "$PORT_DIR/feeds.lock" ]; then
	copy_to_build "$PORT_DIR/feeds.lock" "feeds.lock"
fi
run_in_build "
	set -e
	cd \"\$WORK_DIR/openwrt\"
	if [ $FAST -eq 0 ] || [ ! -d feeds/luci ]; then
		./scripts/feeds update -a
	fi
	if [ -f \"\$WORK_DIR/feeds.lock\" ]; then
		while read -r feed commit; do
			case \$feed in ''|\#*) continue ;; esac
			git -C feeds/\$feed cat-file -e \$commit^{commit} 2>/dev/null || git -C feeds/\$feed fetch -q --depth=1 origin \$commit || git -C feeds/\$feed fetch -q --unshallow origin
			git -C feeds/\$feed checkout -q --force \$commit
			git -C feeds/\$feed clean -qfd
		done < \"\$WORK_DIR/feeds.lock\"
	elif [ -d feeds/luci/.git ]; then
		for f in feeds/*/; do
			[ -d \$f/.git ] && echo \"\$(basename \$f) \$(git -C \$f rev-parse HEAD)\"
		done > \"\$WORK_DIR/feeds.lock\"
	fi
	if [ $FAST -eq 0 ] || [ ! -d package/feeds/luci ]; then
		./scripts/feeds install -a
	fi
"
if [ ! -f "$PORT_DIR/feeds.lock" ]; then
	copy_from_build "feeds.lock" "$PORT_DIR/feeds.lock"
	echo "   feeds.lock generated from current feed state"
fi

echo "== applying 0001 (rtl8197f platform support)"
copy_to_build "$PORT_DIR/patches/openwrt/0001-rtl8197f-platform-support.patch" "0001.patch"
run_in_build '
	set -e
	cd "$WORK_DIR/openwrt"
	git apply "$WORK_DIR/0001.patch"
	git add -A
	git -c user.email=port@local -c user.name=a604mu-port commit -q -m "rtl8197f platform base (0001)"
'

echo "== applying A604MU support (0002)"
run_in_build '
	set -e
	rm -rf "$WORK_DIR/a604mu-port"
	mkdir -p "$WORK_DIR/a604mu-port"
'
copy_to_build "$PORT_DIR/files" "a604mu-port/files"
copy_to_build "$PORT_DIR/apply_a604mu.py" "a604mu-port/apply_a604mu.py"
run_in_build '
	set -e
	python3 "$WORK_DIR/a604mu-port/apply_a604mu.py" "$WORK_DIR/openwrt" "$WORK_DIR/a604mu-port"
	cd "$WORK_DIR/openwrt"
	git add -A
	git -c user.email=port@local -c user.name=a604mu-port commit -q -m "ipTIME A604MU support (0002)"
'

echo "== applying LuCI rtl8192cd wireless.js patch"
copy_to_build "$PORT_DIR/patches/luci/100-rtl8192cd-wireless.patch" "100-rtl8192cd-wireless.patch"
run_in_build '
	set -e
	cd "$WORK_DIR/openwrt/feeds/luci"
	F=modules/luci-mod-network/htdocs/luci-static/resources/view/network/wireless.js
	if grep -q rtl8192cd "$F"; then
		echo "   wireless.js already patched"
	else
		git apply "$WORK_DIR/100-rtl8192cd-wireless.patch"
		echo "   wireless.js patched (encryption fix + rtl8192cd options)"
	fi
'

echo "== adding rtl8192fe vendor Wi-Fi driver (RTL8197FN 2.4G + RTL8822BE 5G, in-tree)"
run_in_build '
	set -e
	rm -rf "$WORK_DIR/openwrt/package/kernel/rtl8192cd"
	mkdir -p "$WORK_DIR/openwrt/target/linux/rtl819x/files-6.18/drivers/net/wireless"
'
copy_to_build "$PORT_DIR/rtl8192fe" "openwrt/target/linux/rtl819x/files-6.18/drivers/net/wireless/rtl8192fe"
copy_to_build "$PORT_DIR/patches/rtl8192fe/737-wlan-rtl8192fe.patch" "openwrt/target/linux/rtl819x/patches-6.18/737-wlan-rtl8192fe.patch"
copy_to_build "$PORT_DIR/patches/rtl8192fe/738-wholeframe-clamp.patch" "openwrt/target/linux/rtl819x/patches-6.18/738-wholeframe-clamp.patch"
copy_to_build "$PORT_DIR/patches/rtl8192fe/740-ra-watchdog-init-level.patch" "openwrt/target/linux/rtl819x/patches-6.18/740-ra-watchdog-init-level.patch"
copy_to_build "$PORT_DIR/patches/rtl8192fe/741-ra-watchdog-no-forced-resend.patch" "openwrt/target/linux/rtl819x/patches-6.18/741-ra-watchdog-no-forced-resend.patch"
copy_to_build "$PORT_DIR/patches/rtl8192fe/742-enable-fw-ra-on-registration.patch" "openwrt/target/linux/rtl819x/patches-6.18/742-enable-fw-ra-on-registration.patch"
copy_to_build "$PORT_DIR/files/target/linux/rtl819x/modules.mk" "openwrt/target/linux/rtl819x/modules.mk"
run_in_build '
	set -e
	F="$WORK_DIR/openwrt/target/linux/rtl819x/rtl8197f/config-6.18"
	grep -q "^CONFIG_RTL8192FE_A604MU=" "$F" || echo "CONFIG_RTL8192FE_A604MU=m" >> "$F"
'

echo "== configuring"
copy_to_build "$PORT_DIR/configs/a604mu.config" "openwrt/.config"
if [ "$NATIVE" -eq 0 ] && [ -n "${OPENWRT_DL_DIR:-}" ]; then
	# Keep the clone destination empty even on a fresh volume.
	run_in_build 'printf "\nCONFIG_DEVEL=y\nCONFIG_DOWNLOAD_FOLDER=\"/work/dl-cache\"\n" >> "$WORK_DIR/openwrt/.config"'
fi
if [ "${ENABLE_CCACHE:-0}" = "1" ]; then
	[ -n "${CCACHE_DIR:-}" ] && mkdir -p "$CCACHE_DIR"
	run_in_build '
		set -e
		printf "\nCONFIG_DEVEL=y\nCONFIG_CCACHE=y\n" >> "$WORK_DIR/openwrt/.config"
	'
fi
run_in_build '
	set -e
	cd "$WORK_DIR/openwrt"
	make defconfig >/dev/null
	grep -q "CONFIG_TARGET_rtl819x_rtl8197f_DEVICE_iptime_a604mu=y" .config
	grep -q "CONFIG_PACKAGE_luci-light=y" .config
'
echo "   device + luci-light selected in .config"

echo "== forcing rebuild of patched iwinfo + LuCI packages"
run_make_in_build 'cd "$WORK_DIR/openwrt" && make package/network/utils/iwinfo/clean package/feeds/luci/luci-base/clean package/feeds/luci/luci-mod-network/clean >/dev/null'

echo "== building (-j$JOBS); this may take a while on a clean tree"
run_make_in_build "cd \"\$WORK_DIR/openwrt\" && make -j$JOBS"

echo "== collecting and verifying images"
run_in_build '
	cd "$WORK_DIR/openwrt" &&
	staging_dir/host/bin/fwtool -i /dev/null bin/targets/rtl819x/rtl8197f/openwrt-rtl819x-rtl8197f-iptime_a604mu-squashfs-sysupgrade.bin
'
mkdir -p "$PORT_DIR/images"
copy_from_build "openwrt/bin/targets/rtl819x/rtl8197f/openwrt-rtl819x-rtl8197f-iptime_a604mu-squashfs-sysupgrade.bin" \
	"$PORT_DIR/images/openwrt-a604mu-sysupgrade.bin"
copy_from_build "openwrt/bin/targets/rtl819x/rtl8197f/openwrt-rtl819x-rtl8197f-iptime_a604mu-squashfs-factory.bin" \
	"$PORT_DIR/images/openwrt-a604mu-factory.bin"

python3 "$PORT_DIR/tools/verify_factory_image.py" \
	"$PORT_DIR/images/openwrt-a604mu-factory.bin"
python3 "$PORT_DIR/tools/verify_factory_image.py" --sysupgrade \
	"$PORT_DIR/images/openwrt-a604mu-sysupgrade.bin"

SHA256_CMD="sha256sum"
command -v sha256sum >/dev/null 2>&1 || SHA256_CMD="shasum -a 256"
( cd "$PORT_DIR/images" && $SHA256_CMD \
	openwrt-a604mu-factory.bin \
	openwrt-a604mu-sysupgrade.bin ) \
	> "$PORT_DIR/images/SHA256SUMS"

ls -lh "$PORT_DIR/images/"
echo "== done"
