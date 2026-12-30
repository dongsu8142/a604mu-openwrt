"""Check a cached feed switch without downloading anything."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FeedTest(unittest.TestCase):
    def test_cached_checkout_uses_only_locked_feeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            (tree / "feeds.conf.default").write_text(
                "src-git packages url1\nsrc-git luci url2\nsrc-git video url3\n")
            (tree / "lock").write_text("# pinned\nluci " + "a"*40 + "\npackages " + "b"*40)
            for d in ("feeds/luci/.git", "feeds/packages/.git", "scripts", "package/feeds/video"):
                (tree / d).mkdir(parents=True)
            stale = tree / "package/feeds/video/qt5"
            stale.symlink_to("qt5")
            for exe in ("scripts/feeds", "git"):
                tool = tree / exe
                tool.write_text('#!/bin/sh\necho "$@" >> calls\n')
                tool.chmod(0o755)
            subprocess.run(["bash", ROOT / "tools/setup_feeds.sh", "lock", "1"],
                           cwd=tree, env={"PATH": f"{tree}:/usr/bin:/bin"}, check=True)
            self.assertEqual((tree / "feeds.conf").read_text().splitlines(),
                             ["src-git packages url1", "src-git luci url2"])
            calls = (tree / "calls").read_text()
            self.assertIn("checkout -q --force " + "b"*40, calls)
            self.assertNotIn("fetch", calls)
            self.assertIn("update -i", calls)
            self.assertIn("install -a", calls)
            self.assertFalse(stale.is_symlink())
