"""Exercise the native and Docker build cache paths without building firmware."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build.sh"


class NativeCacheTest(unittest.TestCase):
    def test_board_modules_refresh_kernel_package_index(self):
        # Feed installation scans kernel packages before the board is present.
        # Native cp -a preserves a modules.mk timestamp older than this scan.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "openwrt"
            modules = tree / "target/linux/rtl819x/modules.mk"
            index = tree / "tmp/info/.packageinfo-kernel_linux"
            for file in (modules, index):
                file.parent.mkdir(parents=True)
                file.touch()
            os.utime(modules, (1, 1))
            os.utime(index, (2, 2))
            (tree / ".config").write_text(
                "CONFIG_TARGET_rtl819x_rtl8197f_DEVICE_iptime_a604mu=y\n"
                "CONFIG_PACKAGE_luci-light=y\n")
            (tree / "Makefile").write_text(
                "defconfig: tmp/info/.packageinfo-kernel_linux\n"
                "\tcat $< >> .config\n"
                "tmp/info/.packageinfo-kernel_linux: target/linux/rtl819x/modules.mk\n"
                "\techo CONFIG_PACKAGE_kmod-rtl8192cd=y > $@\n")
            build = BUILD.read_text()
            # Run just the defconfig command, independent of optional cache settings.
            start = build.rindex("run_in_build '", 0, build.index("make defconfig"))
            cmd = build[start + len("run_in_build '"):].split("\n'", 1)[0]
            subprocess.run(["bash", "-c", cmd], env=dict(os.environ, WORK_DIR=tmp), check=True)
            self.assertIn("CONFIG_PACKAGE_kmod-rtl8192cd=y", (tree / ".config").read_text())


class DockerCacheTest(unittest.TestCase):
    def test_cache_mount_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            docker = root / "docker"
            docker.write_text("""#!/bin/bash
case "$1" in
    ps) echo "$RUNNING" ;;
    run) printf '%s\\n' "$@" > "$LOG" ;;
    exec)
        if [[ "${!#}" == *CONFIG_DOWNLOAD_FOLDER* ]]; then
            WORK_DIR="$TEST_ROOT" bash -c "${!#}" || exit 1
        fi
        if [[ "${!#}" == *'make -j'* ]]; then exit 42; fi ;;
esac
""")
            docker.chmod(0o755)
            (root / "openwrt").mkdir()
            log = root / "args"
            config = root / "openwrt/.config"
            running = ""
            for name, reuse in (("cache one", False), ("cache one", True), ("cache two", False)):
                cache = root / name
                log.write_text("")
                config.write_text("")
                env = dict(os.environ, PATH=f"{root}:{os.environ['PATH']}", TEST_ROOT=tmp,
                           LOG=str(log), RUNNING=running, OPENWRT_DL_DIR=str(cache), ENABLE_CCACHE="0")
                result = subprocess.run(["bash", str(BUILD), "2"], env=env,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 42, result.stderr)
                self.assertIn('CONFIG_DOWNLOAD_FOLDER="/work/dl-cache"', config.read_text())
                args = log.read_text().splitlines()
                if reuse:
                    self.assertEqual(args, [])
                else:
                    self.assertIn(f"{cache}:/work/dl-cache", args)
                    running = args[args.index("--name") + 1]
