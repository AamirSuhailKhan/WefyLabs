"""Reproduce v5 Stage 0 without importing the app or reading private env values.

Writes evidence only to docs/audit/v5_stage0. Runtime probes are deliberately
separate: this command never starts services, migrates a DB, or calls a provider.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/audit/v5_stage0"
LANGUAGES = {".py": "Python", ".ts": "TypeScript", ".tsx": "TSX", ".js": "JavaScript",
             ".mjs": "JavaScript", ".css": "CSS", ".sql": "SQL", ".md": "Markdown",
             ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".sh": "Shell"}
FLAG = re.compile(r"enabled|enable_|disable_|feature_|flag|simulat|mock|autonom|auto_create", re.IGNORECASE)
SENSITIVE = re.compile(r"secret|token|password|api_key|private_key|credential", re.IGNORECASE)


def private_file(name: str) -> bool:
    p = PurePosixPath(name)
    return (p.name.startswith(".env") and not ("example" in p.name or "sample" in p.name)
            or p.suffix.lower() in {".pem", ".key", ".db", ".sqlite", ".sqlite3"})


def redact(text: str) -> str:
    # Remote URLs can include credentials; never preserve URL userinfo or query strings.
    text = re.sub(r"(https?://)[^/\s@]+@", r"\1[REDACTED]@", text)
    return re.sub(r"(https?://[^\s?]+)\?[^\s]+", r"\1?[REDACTED]", text)


def command(args: list[str], timeout: int = 25) -> dict:
    try:
        p = subprocess.run(args, check=False, cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        return {"command": args, "exit_code": p.returncode,
                "stdout": redact(p.stdout.strip()), "stderr": redact(p.stderr.strip())}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"command": args, "exit_code": None, "error": type(exc).__name__}


def git_files() -> list[str]:
    p = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True)
    return sorted(p.stdout.decode("utf-8").rstrip("\0").split("\0"))


def literal(node: ast.AST | None, name: str = ""):
    if SENSITIVE.search(name):
        return "REDACTED"
    if node is None:
        return "UNKNOWN"
    try:
        value = ast.literal_eval(node)
        if isinstance(value, (bool, int, float, str, type(None))):
            return value
    except (ValueError, TypeError, SyntaxError):
        pass
    if isinstance(node, ast.Call) and node.args and isinstance(node.func, (ast.Name, ast.Attribute)):
        # Pydantic Field(default=...) / Field(False, ...), not an evaluated expression.
        func = node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        if func == "Field":
            return literal(node.args[0], name)
    if isinstance(node, ast.Call):
        for kw in node.keywords:
            if kw.arg == "default":
                return literal(kw.value, name)
    return "DYNAMIC_OR_UNKNOWN"


def scan_flags(files: list[str]) -> tuple[list[dict], list[str], list[str]]:
    """Static candidates plus all identifier/string references; no reachability claim."""
    definitions, refs, errors = [], defaultdict(list), []
    trees = []
    for name in files:
        if not name.startswith("apps/api/app/") or not name.endswith(".py"):
            continue
        try:
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))
        except (SyntaxError, UnicodeError, OSError) as exc:
            errors.append(f"{name}: {type(exc).__name__}")
            continue
        trees.append((name, tree))
        for node in ast.walk(tree):
            candidates = []
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if FLAG.search(node.target.id):
                    candidates.append((node.target.id, node.value, "annotated_assignment"))
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and FLAG.search(target.id):
                        candidates.append((target.id, node.value, "assignment"))
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                  and node.func.attr in {"getenv", "get"} and node.args):
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str) and FLAG.search(first.value):
                    candidates.append((first.value, node.args[1] if len(node.args) > 1 else None,
                                       "environment_or_mapping_lookup"))
            for flag_name, default, kind in candidates:
                definitions.append({"name": flag_name, "file_path": name, "line": node.lineno,
                                    "default": literal(default, flag_name), "kind": kind,
                                    "status_label": "UNKNOWN",
                                    "reachability": "UNKNOWN"})
    names = {d["name"] for d in definitions}
    for path, tree in trees:
        for node in ast.walk(tree):
            token = (node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute)
                     else node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None)
            if token in names:
                refs[token].append(f"{path}:{node.lineno}")
    for d in definitions:
        d["references"] = ";".join(sorted(set(refs[d["name"]])))
    # Frontend/build-time flags may be process.env.NAME and have no static default.
    frontend = []
    for path in files:
        if path.startswith("apps/web/") and Path(path).suffix in {".js", ".mjs", ".ts", ".tsx"}:
            for number, line in enumerate((ROOT / path).read_text(encoding="utf-8-sig").splitlines(), 1):
                for flag_name in re.findall(r"process\.env\.([A-Z][A-Z0-9_]+)", line):
                    frontend.append({"name": flag_name, "file_path": path, "line": number,
                                     "default": "UNKNOWN (inspect expression)", "kind": "frontend_environment_read",
                                     "status_label": "UNKNOWN", "reachability": "UNKNOWN",
                                     "references": f"{path}:{number}"})
    return definitions + frontend, errors, sorted(names)


def normalized_bytes(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def compare_archive(path: Path, tracked: dict[str, bytes]) -> dict:
    result = {"filename": path.name, "size_bytes": path.stat().st_size,
              "modified_utc": datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
              "commit_identity": "UNKNOWN (ZIP timestamps are not commit evidence)"}
    with zipfile.ZipFile(path) as archive:
        entries = [e for e in archive.infolist() if not e.is_dir()]
        result["file_entries"] = len(entries)
        roots = {PurePosixPath(e.filename).parts[0] for e in entries}
        prefix = next(iter(roots)) + "/" if len(roots) == 1 and all("/" in e.filename for e in entries) else ""
        safe = {}
        for entry in entries:
            name = entry.filename.removeprefix(prefix)
            # Do not extract ZIPs or inspect private env/key/data files.
            if ".." in PurePosixPath(name).parts or PurePosixPath(name).is_absolute() or private_file(name):
                continue
            safe[name] = entry
        result["zip_timestamp_range"] = [list(min(e.date_time for e in entries)),
                                         list(max(e.date_time for e in entries))] if entries else []
        common = set(safe) & set(tracked)
        same, eol_only, changed = [], [], []
        for name in sorted(common):
            data = archive.read(safe[name])
            if data == tracked[name]:
                same.append(name)
            elif normalized_bytes(data) == normalized_bytes(tracked[name]):
                eol_only.append(name)
            else:
                changed.append(name)
        result.update({"comparison_basis": "current tracked working-tree bytes; excludes private env/key/DB files",
                       "identical_count": len(same), "line_endings_only_count": len(eol_only),
                       "content_changed": changed, "only_current": sorted(set(tracked) - set(safe)),
                       "only_archive": sorted(set(safe) - set(tracked)),
                       "missing_required_directories": [p for p in ("apps/api/", "apps/web/")
                                                        if not any(n.startswith(p) for n in safe)]})
    return result


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, default=Path.home() / "Downloads")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    files = git_files()
    stats = defaultdict(lambda: {"files": 0, "physical_lines_including_blanks_comments": 0})
    tracked, examples, omitted, missing = {}, [], [], []
    for name in files:
        path = ROOT / name
        if not path.is_file():
            missing.append(name)
            continue
        if private_file(name):
            omitted.append(name)
            continue
        content = path.read_bytes()
        tracked[name] = content
        if path.suffix in LANGUAGES:
            stats[LANGUAGES[path.suffix]]["files"] += 1
            stats[LANGUAGES[path.suffix]]["physical_lines_including_blanks_comments"] += len(content.splitlines())
        if path.name.startswith(".env") and ("example" in path.name or "sample" in path.name):
            for number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
                match = re.match(r"\s*(?:export\s+)?([A-Z][A-Z0-9_]+)\s*=", line)
                if match:
                    examples.append({"file_path": name, "line": number, "key": match[1], "value": "NOT_READ_OR_REPORTED"})
    flags, errors, _names = scan_flags(files)
    probes = {"python": command([sys.executable, "--version"]),
              "node": command(["node", "--version"]), "npm": command(["npm.cmd" if sys.platform == "win32" else "npm", "--version"]),
              "docker_server": command(["docker", "version", "--format", "{{.Server.Version}}"]),
              "docker_containers": command(["docker", "ps", "--format", "{{.Names}} {{.Image}} {{.Ports}}"])}
    evidence = {"audit_version": "5.0", "captured_utc": datetime.now(UTC).isoformat(),
                "client_execution_date": "2026-11-07", "mode": "MODE C; Stage 0 local evidence only",
                "git": {"head": command(["git", "rev-parse", "HEAD"]),
                        "branch": command(["git", "branch", "--show-current"]),
                        "remotes": command(["git", "remote", "-v"]),
                        "status_at_capture": command(["git", "status", "--short"]),
                        "last_20_commits": command(["git", "log", "-20", "--format=%h %ad %s", "--date=iso-strict"])},
                "tracked_file_count": len(files), "missing_tracked_files": missing,
                "private_files_excluded": omitted, "language_stats": dict(stats),
                "required_directories": {p: (ROOT / p).is_dir() for p in ("apps/api", "apps/web")},
                "compose_files": [n for n in files if Path(n).name.startswith("docker-compose")],
                "flag_scan_scope": "tracked apps/api/app Python AST + tracked apps/web process.env reads; candidates, not runtime truth",
                "flag_candidates": len(flags), "flag_parse_errors": errors, "tools": probes,
                "prompt_files": [], "archives": []}
    for filename in ("WEFYLABS_ULTIMATE_GLOBAL_MASTER_PROMPT_V5_2026.md", "WEFYLABS_ULTIMATE_GLOBAL_MASTER_PROMPT_V5_2026,,.txt"):
        path = args.downloads / filename
        evidence["prompt_files"].append({"filename": filename, "exists": path.exists(),
                                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None})
    for path in sorted(args.downloads.glob("*level-3*.zip")):
        try:
            evidence["archives"].append(compare_archive(path, tracked))
        except (OSError, zipfile.BadZipFile) as exc:
            evidence["archives"].append({"filename": path.name, "error": type(exc).__name__})
    manifest = [{"file_path": name, "sha256": hashlib.sha256(content).hexdigest()} for name, content in sorted(tracked.items())]
    (OUT / "snapshot.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    write_csv(OUT / "tracked_manifest.csv", manifest, ["file_path", "sha256"])
    write_csv(OUT / "environment_contract.csv", examples, ["file_path", "line", "key", "value"])
    write_csv(OUT / "flag_candidates.csv", flags,
              ["name", "file_path", "line", "default", "kind", "status_label", "reachability", "references"])
    print(json.dumps({"output": str(OUT), "tracked_files": len(files), "flag_candidates": len(flags),
                      "parse_errors": errors, "docker_available": probes["docker_server"].get("exit_code") == 0,
                      "archives": [{"filename": a["filename"], "changed": len(a.get("content_changed", [])),
                                    "only_current": len(a.get("only_current", [])), "only_archive": len(a.get("only_archive", []))}
                                   for a in evidence["archives"]]}, indent=2))


if __name__ == "__main__":
    main()
