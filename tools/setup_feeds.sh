#!/bin/bash
# Run in the disposable OpenWrt checkout. Keep the download cache between builds.
set -euo pipefail
lock=$1
fast=$2

if [ -f "$lock" ]; then
	# Unselected feeds (in particular video/Qt) can break defconfig even
	# without a single package selected from that feed.
	awk 'NR == FNR { if ($1 ~ /^[a-zA-Z0-9_-]+$/) wanted[$1]=1; next }
	     /^src-/ && ($2 in wanted) {print; delete wanted[$2]; count++}
	     END { if (!count || length(wanted)) exit 1 }' "$lock" feeds.conf.default > feeds.conf
	while read -r feed commit || [ -n "$feed" ]; do
		case "$feed" in ''|\#*) continue ;; esac
		[[ "$feed" =~ ^[A-Za-z0-9_-]+$ && "$commit" =~ ^[0-9a-f]{40}$ ]] || exit 1
		if [ ! -d "feeds/$feed/.git" ]; then
			./scripts/feeds update "$feed"
		fi
		git -C "feeds/$feed" cat-file -e "$commit^{commit}" 2>/dev/null ||
			git -C "feeds/$feed" fetch -q --depth=1 origin "$commit" ||
			git -C "feeds/$feed" fetch -q --unshallow origin
		git -C "feeds/$feed" checkout -q --force "$commit"
		git -C "feeds/$feed" clean -qfd
	done < "$lock"
else
	# Bootstrap the two feeds required by this target.
	awk '/^src-/ && ($2 == "packages" || $2 == "luci")' feeds.conf.default > feeds.conf
	./scripts/feeds update -a
	for feed in luci packages; do
		echo "$feed $(git -C "feeds/$feed" rev-parse HEAD)"
	done > "$lock"
fi

# Fast mode retains old symlinks and indexes even after feeds.lock changes.
if [ "$fast" = 0 ] || ! cmp -s "$lock" tmp/a604mu-feeds.lock ||
   [ ! -d package/feeds/luci ] || [ ! -d package/feeds/packages ]; then
	if [ -d package/feeds ]; then
		find package/feeds -mindepth 2 -maxdepth 2 -type l -delete
	fi
	./scripts/feeds update -i -a
	./scripts/feeds install -a
	mkdir -p tmp
	cp "$lock" tmp/a604mu-feeds.lock
fi
