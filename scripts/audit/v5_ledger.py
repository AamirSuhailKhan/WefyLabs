"""Append-only finding register and resumable stage progress, preserving old audits."""
import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/audit/v5"


def finish(stage, artifact, status="COMPLETE_WITH_LIMITATIONS", limitations=None):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "progress.json"
    ledger = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    ledger[str(stage)] = {"stage": stage, "status": status, "artifact": artifact,
                          "limitations": limitations or [], "updated_utc": datetime.now(UTC).isoformat()}
    path.write_text(json.dumps(ledger, indent=2), encoding="utf-8")


def finding(row):
    required = {"id", "stage", "title", "file_path", "symbol_or_route", "line_range", "status_label",
                "evidence", "customer_impact", "severity", "confidence", "recommended_action", "effort_dev_days", "dependencies"}
    if not required.issubset(row):
        raise ValueError(f"Missing fields: {required - row.keys()}")
    OUT.mkdir(parents=True, exist_ok=True)
    for path in (OUT / "findings.jsonl", ROOT / "docs/audit/findings.jsonl"):
        existing = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        if row["id"] in {json.loads(line)["id"] for line in existing.splitlines() if line.strip()}:
            continue
        with path.open("a", encoding="utf-8") as stream:
            if existing and not existing.endswith("\n"):
                stream.write("\n")
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", type=int)
    parser.add_argument("artifact")
    parser.add_argument("--status", default="COMPLETE_WITH_LIMITATIONS")
    parser.add_argument("--limitation", action="append", default=[])
    args = parser.parse_args()
    finish(args.stage, args.artifact, args.status, args.limitation)
