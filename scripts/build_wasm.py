#!/usr/bin/env python3
"""Build a Cabal entry point with the one-thread crew, or run its Node tests."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def stage(work, testing):
    # Blood 0.0.19 follows calls into pthread code even in dead target branches.
    # Select one implementation before loading. Never edit the native workspace.
    for name in ("workspace.blood", "package.lock"):
        shutil.copyfile(ROOT / name, work / name)

    def omit(path, names):
        # In tests take only the benchmark manifest, which has the dependencies
        # of the picture and physics tests, and supply our own small entry point.
        if testing and Path(path) == ROOT / "apps/cabal_bench":
            return set(names) - {"package.blood"}
        return {".blood", "build"}

    for name in ("pkg", "apps", ".blood/pkgs"):
        shutil.copytree(ROOT / name, work / name, ignore=omit)
    for package, source in (("cabal_crew", "backend.blood"), ("cabal_hands", "rooms.blood")):
        root = work / "pkg" / package
        shutil.copyfile(root / "wasm" / (source + ".in"), root / "src" / source)


def build(work, entry, output):
    env = os.environ.copy()
    env.pop("BLOOD_DB", None)
    # Blood 0.0.19 refuses --lto full for WebAssembly, where release builds always use ThinLTO.
    subprocess.run(["blood", "build", entry, "--release", "--target", "wasm32-unknown-unknown",
                    "-o", str(output)], cwd=work, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("entry", nargs="?")
    parser.add_argument("-o", type=Path)
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    if (args.test and (args.entry or args.o)) or (not args.test and not (args.entry and args.o)):
        parser.error("give ENTRY -o FILE.wasm or --test")
    if not shutil.which("blood"):
        os.environ["PATH"] = str(ROOT / ".toolchain/blood") + os.pathsep + os.environ.get("PATH", "")
    if not shutil.which("blood") or not (ROOT / ".blood/pkgs").is_dir():
        parser.error("run ./install.sh to install Blood and fetch the workspace packages")
    if args.test and not shutil.which("node"):
        parser.error("--test needs Node.js on PATH to run the WebAssembly modules")
    with tempfile.TemporaryDirectory(prefix="cabal-wasm-") as folder:
        work = Path(folder)
        stage(work, args.test)
        if args.test:
            source = (ROOT / "scripts/crew_wasm.blood").read_text()
            main_file = work / "apps/cabal_bench/src/main.blood"
            main_file.parent.mkdir()
            for entry in ("main", "conflict", "twice", "missing", "reentry"):
                module = work / (entry + ".wasm")
                main_file.write_text(source + """
pub fn main() -> u8 {
    provide { std.tasks.PoolTasks } { test_ENTRY() }
}
""".replace("ENTRY", entry))
                build(work, "cabal_bench.main", module)
                subprocess.run(["node", str(ROOT / "scripts/crew_wasm.cjs"), str(module), entry], check=True)
        else:
            build(work, args.entry, args.o.absolute())


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode)
