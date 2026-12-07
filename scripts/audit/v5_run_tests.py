"""Bounded synthetic audit test runner; no inherited application configuration."""
import argparse
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from v5_stage0_checks import clean_environment
from v5_stage1 import OUT, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pattern", default="test_v5_regressions.py")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.child:
        from v5_runtime import install_guard

        install_guard()
        sys.path.insert(0, str(ROOT / "apps/api"))
        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests/audit"), pattern=args.pattern)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        summary = {"pattern": args.pattern, "tests_run": result.testsRun, "failures": len(result.failures),
                   "errors": len(result.errors), "skipped": len(result.skipped), "successful": result.wasSuccessful(),
                   "scope": "synthetic local tests; reproduction success does not mean application fixed"}
        (OUT / (Path(args.pattern).stem + ".json")).write_text(json.dumps(summary, indent=2), encoding="utf-8")
        raise SystemExit(0 if result.wasSuccessful() else 1)
    with tempfile.TemporaryDirectory(dir=ROOT / "scripts/audit", prefix=".v5-test-") as temp:
        empty = Path(temp) / "empty.env"
        empty.write_text("", encoding="utf-8")
        env = dict(clean_environment(), ENV_FILE=str(empty))
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child", "--pattern", args.pattern],
                                cwd=temp, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=180, check=False)
        log = result.stdout + result.stderr
        (OUT / (Path(args.pattern).stem + ".log")).write_text(log, encoding="utf-8")
        print("\n".join(log.splitlines()[-22:]))
        raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
