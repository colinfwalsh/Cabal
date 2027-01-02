"""Exercise the installer in an isolated checkout without downloading a compiler."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Cabal source"
        (self.root / "scripts").mkdir(parents=True)
        self.script = self.root / "install.sh"
        shutil.copy(Path(__file__).resolve().parents[1] / "install.sh", self.script)
        self.cli = self.root / "cabal"
        self.binary = self.root / "build/cabal_cli"
        for tool in ("clang", "ld.lld", "xcode-select"):
            self.executable("bin/" + tool, "exit 0")
        self.executable("scripts/install-blood.sh", "test -x .toolchain/blood/blood")
        self.executable(".toolchain/blood/blood", """
case "$*" in
    "pkg fetch") test "${FAIL:-}" != fetch ;;
    "build cabal_cli.main --release --lto full -o "*)
        cp sample-cli "$7"
        test "${FAIL:-}" != build ;;
    *) exit 1 ;;
esac""")
        self.executable("sample-cli", """
test "$*" = 'test --project examples/orb_run'
test "${FAIL:-}" != test""")

    def executable(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        path.chmod(0o755)

    def install(self, *args, fail="", success=True):
        path = str(self.root / "bin") + os.pathsep + os.environ["PATH"]
        result = subprocess.run([self.script, *args], cwd=self.root.parent, text=True,
                                capture_output=True, env=dict(os.environ, PATH=path, FAIL=fail))
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

    def test_rerun_from_outside_checkout(self):
        self.install()
        self.assertTrue(self.cli.samefile(self.binary))
        self.binary.write_text("old binary")
        self.install()
        self.assertEqual(self.cli.read_text(), (self.root / "sample-cli").read_text())

    def test_failure_preserves_previous_install(self):
        self.install()
        self.binary.write_text("old binary")
        for step in ("fetch", "build", "test"):
            with self.subTest(step=step):
                self.install(fail=step, success=False)
                self.assertEqual(self.cli.read_text(), "old binary")
                self.assertEqual(list(self.binary.parent.iterdir()), [self.binary])

    def test_unrelated_file_or_link_is_preserved(self):
        self.cli.write_text("mine")
        self.install(success=False)
        self.assertEqual(self.cli.read_text(), "mine")
        self.cli.unlink()
        self.cli.symlink_to("other")
        self.install(success=False)
        self.assertEqual(os.readlink(self.cli), "other")
        self.assertFalse(self.binary.exists())

    def test_reinstall_after_cleaning_build_directory(self):
        self.install()
        shutil.rmtree(self.binary.parent)
        self.install()
        self.assertTrue(self.cli.samefile(self.binary))

    def test_help_and_bad_options_do_not_install(self):
        self.install("--help")
        self.install("--unknown", success=False)
        self.assertFalse(self.binary.exists())


if __name__ == "__main__":
    unittest.main()
