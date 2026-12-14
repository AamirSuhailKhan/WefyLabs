"""Reproduce the V7 historical schema review without connecting to a database.

Only the standard library, tracked first-party Python source and public audit
artifacts are read. No application imports, dotenv files, SQL/default execution,
or migration mutations occur. Historical observations remain historical.
Run: python scripts/audit/v7_schema_review.py
Check deterministic outputs: python scripts/audit/v7_schema_review.py --check
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/audit/v7-20261209"
CATALOG = "docs/launch/evidence/neon-schema-catalog-20261208.json"
DIFFERENCES = "docs/launch/evidence/neon-schema-catalog-20261208-differences.json"
DEFAULTS = "docs/launch/evidence/neon-schema-catalog-20261208-defaults.json"
TRIAGE = "docs/neon/evidence/schema-triage-20261208.json"
INSPECTOR = "scripts/research/v6_schema/inspect_schema.py"
ALLOWED = {
    "INTENTIONAL_DATABASE_ONLY", "REPRESENTATION_EQUIVALENT",
    "NAME_ONLY_DIFFERENCE", "FUNCTIONALLY_EQUIVALENT", "ORM_METADATA_DEFECT",
    "MIGRATION_DEFECT", "DATA_INTEGRITY_DEFECT", "PERFORMANCE_DEFECT",
    "BUSINESS_POLICY_REVIEW", "REQUIRES_MORE_EVIDENCE",
}

# These exact pairs, and only these pairs, were reviewed in the original triage.
# This is not a generic cast-stripping or SQL-equivalence algorithm.
LITERAL_PAIRS = {
    ("ai_request_records", "cost_status"): ("'UNKNOWN'::character varying", "UNKNOWN"),
    ("ai_request_records", "usage_status"): ("'UNKNOWN'::character varying", "UNKNOWN"),
    ("brokers", "subscription_status"): ("'trial'::character varying", "'trial'"),
    ("brokers", "onboarding_status"): ("'AUTHENTICATED_NOT_ONBOARDED'::character varying", "'AUTHENTICATED_NOT_ONBOARDED'"),
    ("conversations", "message_type"): ("'text'::character varying", "'text'"),
    ("cost_events", "cost_status"): ("'UNKNOWN'::character varying", "UNKNOWN"),
    ("entitlement_reservations", "status"): ("'RESERVED'::character varying", "RESERVED"),
    ("follow_ups", "status"): ("'scheduled'::character varying", "'scheduled'"),
    ("leads", "source"): ("'manual'::character varying", "'manual'"),
    ("leads", "score"): ("'pending'::character varying", "'pending'"),
    ("leads", "preferred_locations"): ("'{}'::character varying[]", "'{}'"),
    ("leads", "status"): ("'pending'::character varying", "'pending'"),
    ("leads", "pipeline_stage"): ("'new'::character varying", "'new'"),
    ("leads", "country_confidence"): ("'0'::double precision", "0.0"),
    ("leads", "notes"): ("'[]'::jsonb", "'[]'"),
    ("llm_usage", "cost_status"): ("'UNKNOWN'::character varying", "UNKNOWN"),
    ("llm_usage", "usage_status"): ("'UNKNOWN'::character varying", "UNKNOWN"),
    ("scheduling_meetings", "calendar_sync_status"): ("'UNKNOWN'::character varying", "UNKNOWN"),
    ("scores", "extracted_data"): ("'{}'::jsonb", "'{}'"),
    ("subscriptions", "currency"): ("'INR'::character varying", "'INR'"),
    ("subscriptions", "status"): ("'created'::character varying", "'created'"),
    ("unit_economics_snapshots", "evidence_status"): ("'RECORDED_ONLY'::character varying", "RECORDED_ONLY"),
}

MAPPING_DEFECTS = {
    ("data_residency_policies", "policy_key"),
    ("data_residency_policies", "is_active"),
    ("data_residency_policies", "requires_encryption"),
    ("regional_pipelines", "slug"),
    ("regional_pipeline_stages", "is_terminal"),
    ("regional_pipeline_stages", "is_won"),
    ("market_feature_flags", "config_json"),
}

PURPOSES = {
    "commitments": "Historical commitment evidence and missed-time metadata; retention policy UNKNOWN.",
    "data_residency_policies": "Residency policy identity, country, encryption and retention metadata; infrastructure enforcement is not certified here.",
    "holidays": "Historical holiday classification, publicity and creation metadata; current consumers require further review.",
    "knowledge_embeddings": "Native vector(768) storage used by tenant-scoped raw SQL upsert and cosine retrieval.",
    "leads": "Historical optimistic-version and soft-delete actor metadata; active version enforcement is not established.",
    "market_configurations": "Legacy market configuration overrides; precedence against config_json requires domain review.",
    "market_feature_flags": "Persisted feature flag JSON configuration used by MarketFlagService.",
    "markets": "Legacy market metadata; current consumer semantics UNKNOWN.",
    "regional_pipeline_stages": "Historical terminal/won flags must survive additive stage_type='open' backfill.",
    "regional_pipelines": "Historical required pipeline slug; ORM insertion must provide it.",
    "scheduling_meetings": "Historical opportunity linkage; current linkage writers/readers require review.",
    "translations": "Historical activity flag; precedence against newer status requires domain review.",
}


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8-sig"))


def identifier(kind, table, name, representation):
    identity = canonical([kind, table, name, representation]).encode("utf-8")
    label = re.sub(r"[^a-zA-Z0-9_.-]+", "_", f"{kind}-{table}-{name}")
    return f"SCH-{label}-{digest(identity)[:12]}"


def dotted(node):
    return ast.unparse(node) if node is not None else ""


def literal(node):
    """Decode only Python literals or json.loads of a literal string."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        if (isinstance(node, ast.Call) and dotted(node.func) == "json.loads"
                and len(node.args) == 1 and constant(node.args[0]) is not None):
            return json.loads(constant(node.args[0]))
        return None


def constant(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


class Sources:
    """A conservative static reference index, never an exhaustive call graph."""

    def __init__(self):
        names = subprocess.check_output(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--",
             "apps/api/app", "apps/api/alembic/versions"], cwd=ROOT,
        ).decode("utf-8").rstrip("\0").split("\0")
        self.files = {}
        self.models = defaultdict(list)
        self.columns = defaultdict(list)
        self.migrations = defaultdict(list)
        self.constructors = defaultdict(list)
        self.column_references = defaultdict(list)
        self.manifest = {}
        self.failures = []
        class_tables = defaultdict(set)
        for name in sorted(set(names)):
            path = ROOT / name
            if path.suffix != ".py" or not path.is_file():
                continue
            raw = path.read_bytes()
            self.manifest[name] = digest(raw)
            text = raw.decode("utf-8-sig")
            try:
                tree = ast.parse(text, filename=name)
            except SyntaxError as error:
                self.failures.append({"file": name, "line": error.lineno, "kind": "SyntaxError"})
                continue
            self.files[name] = (text, tree)
            if not name.startswith("apps/api/app/"):
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.ClassDef):
                    continue
                table = next((constant(child.value) for child in node.body
                    if isinstance(child, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__tablename__" for t in child.targets)), None)
                if not table:
                    continue
                class_tables[node.name].add(table)
                self.models[table].append(f"{name}:{node.lineno}:{node.name}")
                for child in node.body:
                    if not isinstance(child, (ast.Assign, ast.AnnAssign)) or not isinstance(child.value, ast.Call):
                        continue
                    if dotted(child.value.func).split(".")[-1] not in {"mapped_column", "Column"}:
                        continue
                    target = child.target if isinstance(child, ast.AnnAssign) else child.targets[0]
                    if isinstance(target, ast.Name):
                        explicit = constant(child.value.args[0]) if child.value.args else None
                        col_name = explicit or target.id
                        self.columns[(table, col_name)].append({
                            "reference": f"{name}:{child.lineno}", "attribute": target.id,
                            "declaration": ast.unparse(child),
                        })
        for name, (text, tree) in self.files.items():
            if name.startswith("apps/api/alembic/versions/"):
                self._migration(name, tree)
            else:
                # Class-name references are candidate callsites. Aliases,
                # runtime types, raw SQL and bulk writers are not fully resolved.
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        for table in class_tables.get(node.func.id, ()):
                            self.constructors[table].append(f"{name}:{node.lineno}:{node.func.id}(...) [constructor candidate]")
                    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                        for table in class_tables.get(node.value.id, ()):
                            self.column_references[(table, node.attr)].append(f"{name}:{node.lineno}:{dotted(node)} [class attribute candidate]")

    def _migration(self, name, tree):
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and dotted(node.func) == "op.create_table" and node.args:
                table = constant(node.args[0])
                if table:
                    for child in node.args[1:]:
                        if not isinstance(child, ast.Call):
                            continue
                        if dotted(child.func).endswith(".Column") and child.args and constant(child.args[0]):
                            self.migrations[(table, constant(child.args[0]))].append(f"{name}:{child.lineno}:create_table column declaration")
                        for kw in child.keywords:
                            if kw.arg == "name" and constant(kw.value):
                                self.migrations[(table, constant(kw.value))].append(f"{name}:{child.lineno}:named table object")
            if isinstance(node, ast.Call) and dotted(node.func) == "op.add_column" and len(node.args) >= 2:
                table, col = constant(node.args[0]), node.args[1]
                if table and isinstance(col, ast.Call) and col.args and constant(col.args[0]):
                    self.migrations[(table, constant(col.args[0]))].append(f"{name}:{node.lineno}:add_column declaration")
            if isinstance(node, ast.Call) and dotted(node.func).endswith(".add_column") and dotted(node.func) != "op.add_column" and node.args:
                col = node.args[0]
                ancestor = parents.get(node)
                while ancestor is not None and not isinstance(ancestor, ast.With):
                    ancestor = parents.get(ancestor)
                if isinstance(ancestor, ast.With):
                    for item in ancestor.items:
                        call = item.context_expr
                        if isinstance(call, ast.Call) and dotted(call.func) == "op.batch_alter_table" and call.args:
                            table = constant(call.args[0])
                            if table and isinstance(col, ast.Call) and col.args and constant(col.args[0]):
                                self.migrations[(table, constant(col.args[0]))].append(f"{name}:{node.lineno}:batch add_column declaration")
            if isinstance(node, ast.Call) and dotted(node.func) == "op.create_index" and len(node.args) >= 2:
                index, table = constant(node.args[0]), constant(node.args[1])
                if index and table:
                    self.migrations[(table, index)].append(f"{name}:{node.lineno}:create_index declaration")
            if isinstance(node, ast.Assign):
                value = literal(node.value)
                if not isinstance(value, list):
                    continue
                for row in value:
                    if isinstance(row, dict) and isinstance(row.get("table"), str):
                        obj = row.get("column") or row.get("name")
                        if obj:
                            self.migrations[(row["table"], obj)].append(f"{name}:{node.lineno}:frozen migration specification; execution path needs review")
                    elif isinstance(row, tuple) and len(row) >= 2 and all(isinstance(v, str) for v in row[:2]):
                        self.migrations[row[:2]].append(f"{name}:{node.lineno}:frozen migration tuple; execution path needs review")
        if name.endswith("0055_native_knowledge_vectors.py"):
            for lineno, line in enumerate(self.files[name][0].splitlines(), 1):
                if "ADD COLUMN embedding vector(768)" in line:
                    self.migrations[("knowledge_embeddings", "embedding")].append(f"{name}:{lineno}:explicit native vector SQL declaration")

    def provenance(self, table, obj):
        rows = sorted(set(self.migrations.get((table, obj), ())))
        return rows or ["UNKNOWN: no direct/static frozen migration declaration resolved"]

    def callers(self, table, columns):
        rows = list(self.constructors.get(table, ()))
        for column in columns:
            rows.extend(self.column_references.get((table, column), ()))
        return sorted(set(rows)) or ["UNKNOWN: static index found no constructor/class-attribute candidates; not proof of no callers"]


def columns_for(obj):
    if obj.get("column"):
        return [obj["column"]]
    return [re.sub(r'^.*\.', '', column).strip('"') for column in obj.get("columns", [])]


def base_record(kind, table, obj_name, representation, source):
    return {
        "issue_id": identifier(kind, table, obj_name, representation),
        "kind": kind, "table": table, "object_name": obj_name,
        "severity": "UNKNOWN: candidate is not a confirmed defect",
        "classification": "REQUIRES_MORE_EVIDENCE",
        "business_purpose": "UNKNOWN: caller/domain semantics not individually established",
        "existing_migration": source.provenance(table, obj_name),
        "application_callers": ["UNKNOWN"],
        "caller_review_status": "STATIC CANDIDATES ONLY; no exhaustive writer or dynamic-call review",
        "required_action": "Preserve current schema; trace writers/readers and migration history before deciding whether a change is required.",
        "potential_regression": "Removing a default, index, constraint or column can change raw/bulk writes, tenant safety, integrity, query plans or historical evidence.",
        "verification_status": "NOT TESTED: catalog candidate authenticated; current behavior/semantic equivalence not established by this script",
        "verification_evidence": [], "migration_authorized": False,
    }


def structural_record(row, source):
    obj = row["object"]
    table = obj.get("table", "UNKNOWN") if isinstance(obj, dict) else "UNKNOWN"
    obj_name = obj.get("name") or obj.get("column") or "UNKNOWN" if isinstance(obj, dict) else "UNKNOWN"
    record = base_record(row["operation"], table, obj_name, obj, source)
    record.update({
        "historical_id": row["id"], "observed_category": row["classification"],
        "orm_representation": obj if row["operation"].startswith("add_") else "UNKNOWN in this remove-operation record; current model source and candidate-related rows are separate evidence",
        "database_representation": obj if row["operation"].startswith("remove_") else "UNKNOWN in this add-operation record; candidate-related rows are separate evidence",
        "candidate_related_historical_ids": row.get("candidate_related_ids", []),
        "verification_evidence": [f"{DIFFERENCES}#{row['id']}", CATALOG],
        "current_orm_columns": source.columns.get((table, obj_name), []),
    })
    record["application_callers"] = source.callers(table, columns_for(obj)) if isinstance(obj, dict) else ["UNKNOWN"]
    if row["operation"] == "remove_column":
        record["business_purpose"] = PURPOSES.get(table, "UNKNOWN")
        record["required_action"] = "Preserve stored data and column. Review migration provenance, readers/writers, dependencies and retention before considering mapping or any DDL."
        record["current_orm_mapped"] = bool(source.columns.get((table, obj_name)))
        if (table, obj_name) in MAPPING_DEFECTS:
            record.update({
                "classification": "ORM_METADATA_DEFECT", "severity": "P1: gated service correctness or tenant policy metadata",
                "required_action": "Retain the reviewed ORM mapping and service regression coverage; no stored-data/schema change. Re-run current catalog independently to establish current drift.",
                "verification_status": "Historical mapping defect; current direct declaration " + ("PRESENT" if record["current_orm_mapped"] else "MISSING") + ". Test results must be read separately; not certified by static review.",
            })
            record["verification_evidence"].append("apps/api/tests/test_regional_schema_contracts.py [test results must be read separately]")
        if (table, obj_name) == ("knowledge_embeddings", "embedding"):
            record.update({
                "classification": "INTENTIONAL_DATABASE_ONLY",
                "severity": "NOT APPLICABLE: native vector accessed through raw SQL",
                "required_action": "Preserve native vector(768) column and HNSW index; keep raw SQL tenant scoping and native-vector regression coverage. Do not add a generic mapping or drop native data.",
                "verification_status": "Static migration and explicit native SQL usage established; hosted vector availability/performance not tested here",
                "application_callers": [
                    "apps/api/app/modules/knowledge/providers/vector_store_provider.py:PgVectorStoreProvider.upsert [native SQL UPDATE]",
                    "apps/api/app/modules/knowledge/providers/vector_store_provider.py:PgVectorStoreProvider.search [native cosine SQL SELECT]",
                    "apps/api/app/modules/knowledge/workers/knowledge_tasks.py [native SQL indexability read; gated worker]",
                ],
            })
    return record


def default_record(row, source, *, textual=False):
    table, column = row["table"], row["column"]
    representation = {key: row[key] for key in ("database_server_default", "model_server_default", "model_client_default")}
    record = base_record("text_default" if textual else "database_only_default", table, column, representation, source)
    record.update({
        "observed_category": row["review_classification"],
        "orm_representation": {"server_default": row["model_server_default"], "client_default": row["model_client_default"], "onupdate": row["model_onupdate"]},
        "database_representation": {"server_default": row["database_server_default"], "type": row["database_type"], "nullable": row["database_nullable"]},
        "application_callers": source.callers(table, [column]),
        "current_orm_declaration": source.columns.get((table, column), []),
        "verification_evidence": [f"{DEFAULTS}#{table}.{column}", CATALOG],
        "default_executed": False,
        "writer_review": {
            "orm_constructors": "STATIC CANDIDATES ONLY",
            "bulk_inserts": "UNKNOWN: not individually traced",
            "raw_sql": "UNKNOWN: not individually traced",
            "imports": "UNKNOWN: not individually traced",
            "admin_scripts": "UNKNOWN: not individually traced",
            "migrations": "STATIC DECLARATIONS ONLY; business effects not individually traced",
            "background_jobs": "UNKNOWN: not individually traced; preview restrictions preserved",
            "external_adapters": "UNKNOWN: not individually traced; no provider execution",
        },
    })
    if textual:
        key = table, column
        if key in LITERAL_PAIRS:
            assert (row["database_server_default"], row["model_server_default"]) == LITERAL_PAIRS[key]
            record.update({
                "classification": "REPRESENTATION_EQUIVALENT",
                "required_action": "Preserve default. Exact recorded literal/cast representation reviewed only; separately establish business meaning and every writer's behavior.",
                "verification_status": "PASS for exact historical representation pair only; business semantics and current runtime are NOT TESTED",
                "business_purpose": "UNKNOWN: representation equality does not approve status/currency/confidence/evidence policy",
            })
            record["verification_evidence"].append(f"{TRIAGE}#text_default_triage:{table}.{column}")
        elif key == ("brokers", "trial_ends_at"):
            record.update({
                "classification": "BUSINESS_POLICY_REVIEW",
                "business_purpose": "Project rules and authentication use a seven-day registration trial. Python UTC wall clock and PostgreSQL transaction-start clock are distinct; session timezone behavior needs a controlled test.",
                "required_action": "Keep existing seven-day defaults. Establish intended clock/timezone policy and raw-writer reliance before any change; test delayed transaction and timezone behavior in a disposable database.",
                "potential_regression": "Changing to wall-clock SQL or changing interval can alter existing raw SQL trial windows; business approval is required for a policy change.",
                "application_callers": ["apps/api/app/modules/auth/service.py:78", "apps/api/app/modules/auth/service.py:152", "apps/api/app/modules/auth/service.py:458", "apps/api/app/routers/auth.py [legacy explicit seven-day values]"],
                "verification_evidence": [f"{DEFAULTS}#brokers.trial_ends_at", "apps/api/app/models/broker.py:16", "apps/api/alembic/versions/001_initial_schema.py:34", "PROJECT_RULES.md [seven-day trial; historical broader rules may be superseded by preview contracts]"],
            })
        else:
            raise ValueError("Unexpected textual default outside exact reviewed set")
    return record


def csv_bytes(rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: canonical(value) if isinstance(value, (dict, list)) else value for key, value in row.items()})
    return stream.getvalue().encode("utf-8")


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def build():
    catalog, differences, defaults, triage = map(read_json, [CATALOG, DIFFERENCES, DEFAULTS, TRIAGE])
    authentication = []
    for name, expected in [*catalog["artifacts"].items(), (INSPECTOR, catalog["audit_tool_sha256"])]:
        actual = digest((ROOT / name).read_bytes())
        if actual != expected:
            raise ValueError(f"Historical evidence hash mismatch: {name}")
        authentication.append({"path": name, "expected_sha256": expected, "actual_sha256": actual, "authenticated": True})
    for name in [CATALOG, TRIAGE]:
        authentication.append({"path": name, "actual_sha256": digest((ROOT / name).read_bytes()), "authenticated": "PROVENANCE HASH ONLY; no independent signed expected hash"})
    source = Sources()
    if source.failures:
        raise ValueError("Source parse failure; inspect source before regenerating review")
    structural = [structural_record(row, source) for row in differences]
    database_only = [default_record(row, source) for row in defaults if row["review_classification"] == "DATABASE_ONLY_SERVER_DEFAULT"]
    textual = [default_record(row, source, textual=True) for row in defaults if row["review_classification"] == "TEXT_DIFFERENT_EQUIVALENCE_UNKNOWN"]
    preserved = [dict(row, retention_requirements="UNKNOWN: preserve historical data; no deletion authorized", original_migration=row["existing_migration"], data_dependencies="UNKNOWN: original constraints/indexes and dynamic consumers require further review") for row in structural if row["kind"] == "remove_column"]
    combined = sorted(structural + database_only, key=lambda row: row["issue_id"])
    assert len(structural) == catalog["schema_difference_operations"] == 490
    assert len(database_only) == 543 and len(combined) == 1033
    assert len(preserved) == 26 and len(textual) == 23
    assert len({row["issue_id"] for row in combined + textual}) == 1056
    assert all(row["classification"] in ALLOWED for row in combined + textual)
    assert Counter(row["classification"] for row in differences) == Counter(catalog["classification_counts"])
    assert set((row["table"], row["object_name"]) for row in textual if row["classification"] == "REPRESENTATION_EQUIVALENT") == set(LITERAL_PAIRS)
    assert len([row for row in triage["text_default_triage"] if row["triage"] == "REVIEWED_LITERAL_OR_CAST_REPRESENTATION"]) == 22
    unknown_sources = [row["issue_id"] for row in combined if row["existing_migration"][0].startswith("UNKNOWN")]
    summary = {
        "scope": "Historical 8 December local READ ONLY catalog authenticated; static current-source reconciliation only. No database connection, default execution, migration, or hosted verification.",
        "historical_commit": catalog["commit_sha"], "historical_source_sha256": catalog["source_sha256"],
        "current_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "current_source_manifest_sha256": digest(canonical(source.manifest).encode("utf-8")),
        "historical_artifact_authentication": authentication,
        "counts": {
            "structural": len(structural), "database_only_defaults": len(database_only), "combined_historical_candidates": len(combined),
            "textual_default_comparisons_separate": len(textual), "preserved_columns_subset_of_structural": len(preserved),
            "observed_structural_categories": dict(Counter(row["observed_category"] for row in structural)),
            "structural_operations": dict(Counter(row["kind"] for row in structural)),
            "combined_semantic_classifications": dict(Counter(row["classification"] for row in combined)),
            "textual_semantic_classifications": dict(Counter(row["classification"] for row in textual)),
            "database_only_client_kinds": dict(Counter(row["orm_representation"]["client_default"]["kind"] for row in database_only)),
            "preserved_columns_now_directly_mapped": sum(row["current_orm_mapped"] for row in preserved),
            "direct_or_frozen_migration_provenance_unresolved": len(unknown_sources),
        },
        "count_discrepancy": {
            "reported_partial_sum": 464, "missing_category": "LEGACY_COLUMN_PRESERVE", "missing_count": 26,
            "proof": "Exact original difference rows, not numeric coincidence: the26 remove_column IDs below are the26 preserved columns.182+30+243+9+26=490;490+543=1033.",
            "historical_remove_column_ids": [row["historical_id"] for row in preserved],
        },
        "unresolved_provenance_issue_ids": unknown_sources,
        "source_parse_failures": source.failures,
        "limits": [
            "Historical DIFF IDs retained for evidence joins; stable issue IDs hash kind/table/object/representation and do not depend on row order.",
            "543 defaults and26 preserved-column files are subsets of1033 combined candidates.23 textual comparisons are separate. Do not add subsets as unique coverage.",
            "All543 database-only default semantics remain REQUIRES_MORE_EVIDENCE; no callable/default SQL executed.",
            "All index/name/unique candidates remain REQUIRES_MORE_EVIDENCE; column order, expressions, predicates, uniqueness, INCLUDE, opclasses, sort, NULL semantics, dependencies and query workload need individual review.",
            "Static constructor/class-attribute candidates are neither a complete call graph nor proof every ORM/bulk/raw/import/admin/job/adapter writer was traced. Missing provenance/caller business meaning is explicitly UNKNOWN.",
            "22 exact literal/cast pairs only are representation-reviewed; no blanket cast normalization or semantic policy approval. Trial timestamp remains BUSINESS_POLICY_REVIEW.",
            "Current direct ORM declarations do not establish current database drift or passing integration tests. Seven historical metadata defects retain their original IDs and classifications after mappings are added.",
            "No mapped/unmapped column is deletion authorization. No DDL generated or applied; existing stored values and migration history preserved.",
            "Hosted Neon schema/catalog/roles/TLS/cold-start and production remain outside this static review.",
        ],
    }
    outputs = {
        "DATABASE_SCHEMA_MATRIX.csv": csv_bytes(combined),
        "DEFAULTS_REVIEW.csv": csv_bytes(sorted(database_only, key=lambda row: row["issue_id"])),
        "TEXTUAL_DEFAULTS_REVIEW.csv": csv_bytes(sorted(textual, key=lambda row: row["issue_id"])),
        "PRESERVED_COLUMNS.csv": csv_bytes(sorted(preserved, key=lambda row: row["issue_id"])),
        "schema-source-manifest.json": json_bytes(source.manifest),
    }
    summary["output_sha256"] = {name: digest(value) for name, value in outputs.items()}
    summary["generator_sha256"] = digest(Path(__file__).read_bytes())
    outputs["schema-review.json"] = json_bytes(summary)
    return outputs, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if existing output differs; never rewrite in check mode")
    args = parser.parse_args()
    outputs, summary = build()
    if args.check:
        mismatches = [name for name, value in outputs.items() if not (OUT / name).is_file() or (OUT / name).read_bytes() != value]
        if mismatches:
            raise SystemExit("Review output stale or missing: " + ", ".join(mismatches))
    else:
        OUT.mkdir(parents=True, exist_ok=True)
        for name, value in outputs.items():
            (OUT / name).write_bytes(value)
    print(json.dumps({"status": "PASS", "mode": "check" if args.check else "generate", "counts": summary["counts"], "database_connections": 0, "defaults_executed": 0}, sort_keys=True))


if __name__ == "__main__":
    main()
