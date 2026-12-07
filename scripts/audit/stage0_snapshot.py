import os
import sys
import glob
import json
import zipfile
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(".").resolve()

def analyze_loc():
    exts = {
        ".py": "Python",
        ".ts": "TypeScript",
        ".tsx": "TypeScript (React)",
        ".js": "JavaScript",
        ".mjs": "JavaScript",
        ".json": "JSON",
        ".md": "Markdown",
        ".sql": "SQL",
        ".yaml": "YAML",
        ".yml": "YAML",
        ".css": "CSS",
        ".html": "HTML",
        ".sh": "Shell"
    }
    
    stats = defaultdict(lambda: {"files": 0, "lines": 0})
    ignored_dirs = {".git", ".next", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "coverage", "dist", "build"}
    
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in ignored_dirs and not d.startswith(".")]
        for f in files:
            p = Path(root) / f
            ext = p.suffix.lower()
            lang = exts.get(ext)
            if lang:
                stats[lang]["files"] += 1
                try:
                    with open(p, "r", encoding="utf-8", errors="ignore") as fp:
                        lines = sum(1 for _ in fp)
                    stats[lang]["lines"] += lines
                except Exception:
                    pass
    return stats

def inspect_zips():
    zip_candidates = [
        Path(r"C:\Users\aamir\Downloads\WefyLabs-level-3.zip"),
        Path(r"C:\Users\aamir\Downloads\WefyLabs-level-3 research.zip")
    ]
    results = {}
    for zpath in zip_candidates:
        if zpath.exists():
            with zipfile.ZipFile(zpath, "r") as z:
                entries = z.infolist()
                results[zpath.name] = {
                    "path": str(zpath),
                    "size_bytes": zpath.stat().st_size,
                    "entry_count": len(entries),
                    "sample_date": entries[0].date_time if entries else None
                }
        else:
            results[zpath.name] = "NOT_FOUND"
    return results

def inspect_env_and_flags():
    env_examples = []
    for ef in [REPO_ROOT / ".env.example", REPO_ROOT / "apps/api/.env.example", REPO_ROOT / "apps/api/.env.production.example"]:
        if ef.exists():
            with open(ef, "r", encoding="utf-8", errors="ignore") as fp:
                keys = [line.split("=")[0].strip() for line in fp if line.strip() and not line.startswith("#") and "=" in line]
                env_examples.append({"file": str(ef.relative_to(REPO_ROOT)), "keys": keys})

    # Search for feature flags in app/config.py and validated_settings.py
    flags = []
    flag_files = [
        REPO_ROOT / "apps/api/app/config.py",
        REPO_ROOT / "apps/api/app/common/config/validated_settings.py",
        REPO_ROOT / "apps/api/app/modules/global_/feature_flags/market_flag_service.py"
    ]
    for ff in flag_files:
        if ff.exists():
            with open(ff, "r", encoding="utf-8", errors="ignore") as fp:
                for idx, line in enumerate(fp, 1):
                    if any(k in line.lower() for k in ["flag", "feature_", "enable_", "is_simulated", "autonomy"]):
                        flags.append({"file": str(ff.relative_to(REPO_ROOT)), "line": idx, "code": line.strip()})
    return env_examples, flags

def main():
    print("Collecting LOC statistics...")
    loc_stats = analyze_loc()
    
    print("Checking ZIP archives...")
    zip_info = inspect_zips()
    
    print("Inspecting env and feature flags...")
    env_info, flags = inspect_env_and_flags()
    
    output = {
        "loc_stats": loc_stats,
        "zip_info": zip_info,
        "env_info": env_info,
        "flags_sample": flags[:30]
    }
    
    out_path = REPO_ROOT / "scripts/audit/stage0_summary.json"
    with open(out_path, "w", encoding="utf-8") as fp:
        json.dump(output, fp, indent=2)
    print(f"Summary written to {out_path}")

if __name__ == "__main__":
    main()

