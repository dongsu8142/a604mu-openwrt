"""Exercise Docker argument assembly without running a build or touching Docker."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1] / "build.sh"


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
