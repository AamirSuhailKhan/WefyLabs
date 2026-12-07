"""Public dependency advisories and secret-shaped candidates (values never emitted)."""
import concurrent.futures
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from v5_stage0 import private_file
from v5_stage0_checks import clean_environment
from v5_stage1 import OUT, ROOT, csv_write


def run(name, command, cwd, env):
    try:
        p = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240, check=False)
        (OUT / f"{name}.json").write_text(p.stdout, encoding="utf-8")
        (OUT / f"{name}.stderr.log").write_text(p.stderr, encoding="utf-8")
        data = json.loads(p.stdout)
        if name == "npm_audit":
            details = data.get("metadata", {}).get("vulnerabilities", {})
        else:
            deps = data.get("dependencies", [])
            details = {"dependencies": len(deps), "packages_with_advisories": sum(bool(d.get("vulns")) for d in deps),
                       "advisory_matches": sum(len(d.get("vulns", [])) for d in deps)}
        return {"name": name, "command": command, "exit_code": p.returncode, "details": details,
                "scope": "lockfile advisories, not demonstrated exploitation"}
    except (subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as error:
        return {"name": name, "command": command, "status": "UNKNOWN", "error": type(error).__name__}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().rstrip("\0").split("\0")
    patterns = {"openai_key_shape": re.compile(r"sk-(?:proj-|live_)?[A-Za-z0-9_-]{28,}"),
                "google_api_key_shape": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
                "private_key_header": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
                "aws_access_key_shape": re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}")}
    candidates = []
    for name in paths:
        if private_file(name) or Path(name).suffix.lower() not in {".py", ".ts", ".tsx", ".js", ".md", ".yml", ".yaml", ".txt", ".json"}:
            continue
        path = ROOT / name
        if not path.is_file():
            continue
        for line, content in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
            for kind, pattern in patterns.items():
                if pattern.search(content) and not re.search(r"placeholder|dummy|example|synthetic|test[_ -]?key", content, re.IGNORECASE):
                    candidates.append({"file_path": name, "line": line, "type": kind,
                                       "status": "SUSPECTED; secret values never stored or printed", "action": "verify ownership and rotate if real"})
    csv_write("secret_candidates.csv", candidates or [{"file_path": "NONE_DETECTED_IN_SCANNED_SHAPES", "line": 0, "type": "limited-pattern scan", "status": "UNKNOWN outside scanned patterns", "action": "No clean bill of health"}])
    history = subprocess.run(["git", "log", "--all", "--format=%h", "--name-only", "-G", "sk-(proj-|live_)?[A-Za-z0-9_-]{28,}|AIza[0-9A-Za-z_-]{30,}|BEGIN.*PRIVATE KEY"],
                             cwd=ROOT, capture_output=True, text=True, timeout=120, check=False)
    # Names and commit IDs only; never --patch or a matched line.
    (OUT / "secret_history_paths.log").write_text(history.stdout, encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix=".v5-advisories-", dir=ROOT / "scripts/audit") as temp:
        work = Path(temp)
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(ROOT / "apps/web" / name, work / name)
        empty = work / "empty.npmrc"
        empty.write_text("", encoding="utf-8")
        env = dict(clean_environment(), NPM_CONFIG_USERCONFIG=str(empty), NPM_CONFIG_REGISTRY="https://registry.npmjs.org")
        commands = [("npm_audit", ["npm.cmd" if __import__("sys").platform == "win32" else "npm", "audit", "--json"], work),
                    ("pip_audit", ["uv", "tool", "run", "pip-audit", "--no-deps", "--disable-pip", "--progress-spinner", "off", "--format", "json", "-r", str(ROOT / "apps/api/requirements.lock.txt")], ROOT)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run, name, cmd, cwd, env) for name, cmd, cwd in commands]
            results = [future.result() for future in futures]
    summary = {"advisories": results, "secret_candidates": len(candidates),
               "history_scan_exit_code": history.returncode, "secret_scan_limit": "Pattern-only; no proof of full history/credential absence"}
    (OUT / "security_scan_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
