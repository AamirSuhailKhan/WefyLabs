"""Run the backend suite in a credential-free copy of tracked source.

Ephemeral test teardown is confined to the copied source and in-memory DBs.
No production env files, git metadata, or existing business databases are copied.
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from v5_stage0 import private_file
from v5_stage0_checks import clean_environment
from v5_stage1 import OUT, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--label", default="backend_suite")
    parser.add_argument("--extra-deps", type=Path)
    parser.add_argument("--fake-redis-for-pause", action="store_true")
    parser.add_argument("--nullpool", action="store_true")
    args = parser.parse_args()
    if not args.label.replace("_", "").isalnum():
        raise SystemExit("Label must contain letters/numbers/underscores only")
    OUT.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix=".v5-suite-", dir=ROOT / "scripts/audit") as temp:
        sandbox = Path(temp)
        source = sandbox / "source"
        source.mkdir()
        paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().rstrip("\0").split("\0")
        copied = 0
        for name in paths:
            original = ROOT / name
            if private_file(name) or not original.is_file():
                continue
            destination = source / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, destination)
            copied += 1
        guarddir = sandbox / "guard"
        guarddir.mkdir()
        (guarddir / "sitecustomize.py").write_text("""import sys
sys.path.insert(0, AUDIT_PATH)
from v5_runtime import install_guard
install_guard()
""".replace("AUDIT_PATH", repr(str(ROOT / "scripts/audit"))), encoding="utf-8")
        empty = sandbox / "empty.env"
        empty.write_text("", encoding="utf-8")
        env = dict(clean_environment(), ENV_FILE=str(empty),
                   PYTHONPATH=os.pathsep.join([str(guarddir), str(source / "apps/api")]),
                   TEST_DATABASE_URL="sqlite+aiosqlite:///:memory:", TEST_DB_URL="sqlite+aiosqlite:///:memory:",
                   DATABASE_SYNC_URL="sqlite:///:memory:", DOTENV_DISABLED="1")
        if args.extra_deps:
            env["PYTHONPATH"] += os.pathsep + str(args.extra_deps.resolve())
        if args.nullpool:
            env["DATABASE_USE_NULLPOOL"] = "true"
        result_xml = OUT / f"{args.label}.xml"
        command = [sys.executable, "-m", "pytest", "-q", "--continue-on-collection-errors", "--tb=short",
                   "--junitxml", str(result_xml), "--durations=15"]
        command += args.only
        if args.fake_redis_for_pause:
            env["PYTHONPATH"] += os.pathsep + str(ROOT / "tests/audit")
            command += ["-p", "v5_pytest_fixtures"]
        if importlib.util.find_spec("xdist"):
            command += ["-n", "4", "--dist", "loadfile"]
        if importlib.util.find_spec("pytest_timeout"):
            command += ["--timeout", "45"]
        evidence = {"command": command, "selection": args.only, "label": args.label,
                    "in_memory_redis_double_for_pause": args.fake_redis_for_pause, "explicit_nullpool_override": args.nullpool,
                    "cwd": "ephemeral tracked-source copy/apps/api", "copied_files": copied,
                    "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                    "python": sys.version, "isolation": "empty env file; no inherited app credentials; external network blocked in Python children",
                    "limitations": ["SQLite cannot prove PostgreSQL semantics", "No git metadata in isolated source", "No live provider credentials"]}
        (OUT / f"{args.label}_invocation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"Copied {copied} tracked files; running full backend suite in isolated source", flush=True)
        with (OUT / f"{args.label}.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, cwd=source / "apps/api", env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                exit_code = process.wait(timeout=1800)
                evidence["timed_out"] = False
            except subprocess.TimeoutExpired:
                if sys.platform == "win32":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, check=False)
                else:
                    process.terminate()
                exit_code = process.wait(timeout=15)
                evidence["timed_out"] = True
        evidence.update(exit_code=exit_code, duration_seconds=round(time.monotonic() - started, 2))
        (OUT / f"{args.label}_invocation.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(json.dumps(evidence, indent=2), flush=True)
    print("Isolated suite source removed; original application source unchanged.", flush=True)


if __name__ == "__main__":
    main()
