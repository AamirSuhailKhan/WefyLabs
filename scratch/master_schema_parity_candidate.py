"""Read-only model/schema comparison against the named local verification DB."""
import asyncio
import json
import re
import sys
from pathlib import Path

import app.models  # Register the production model graph.
from app.config import settings
from app.database import Base
from sqlalchemy import CheckConstraint, UniqueConstraint, inspect, text
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool


def canonical_type(value):
    result = str(value).lower().replace("character varying", "varchar")
    result = result.replace("timestamp with time zone", "timestamptz").replace("timestamp without time zone", "timestamp")
    result = result.replace("double precision", "double").replace("boolean", "bool")
    if result == "float": result = "double"
    return re.sub(r"\s+", "", result)


def fk_signature(columns, target, targets, options):
    return (tuple(columns), target, tuple(targets), str(options.get("ondelete") or "NO ACTION").upper(),
            str(options.get("onupdate") or "NO ACTION").upper(), bool(options.get("deferrable")), str(options.get("initially") or "IMMEDIATE").upper())


def expression_key(value):
    value = str(value).lower().replace('"','')
    value = re.sub(r"\b[a-z_][a-z0-9_]*\.", "", value)
    value = re.sub(r"::(?:text|character varying)", "", value)
    return re.sub(r"[\s()]", "", value)


def reflected_index_key(row):
    expressions = row.get("expressions", [])
    columns = tuple(expression_key(value if value is not None else expressions[number]) for number,value in enumerate(row["column_names"]))
    options = row.get("dialect_options", {})
    return columns, bool(row.get("unique")), expression_key(options.get("postgresql_where") or ""), options.get("postgresql_using") or "btree"


async def main():
    target = make_url(settings.DATABASE_URL)
    assert target.host == "wefylabs-master-postgres" and target.port == 5432 and target.database in ("wefylabs_master_test", "wefylabs_fresh_integrity_test")
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            def collect(conn):
                inspector = inspect(conn)
                columns = conn.execute(text("""SELECT c.relname AS table_name, a.attname AS column_name,
                    format_type(a.atttypid,a.atttypmod) AS data_type, a.attnotnull AS not_null,
                    pg_get_expr(d.adbin,d.adrelid) AS default_expression
                    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    JOIN pg_attribute a ON a.attrelid=c.oid
                    LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
                    WHERE n.nspname='public' AND c.relkind='r' AND a.attnum>0 AND NOT a.attisdropped
                    ORDER BY c.relname,a.attnum""")).mappings().all()
                return {"columns": [dict(row) for row in columns], "tables": inspector.get_table_names(),
                    "indexes": inspector.get_multi_indexes(), "unique": inspector.get_multi_unique_constraints(),
                    "foreign_keys": inspector.get_multi_foreign_keys(), "checks": inspector.get_multi_check_constraints()}
            actual = await connection.run_sync(collect)
        database_columns = {(row["table_name"], row["column_name"]): row for row in actual["columns"]}
        missing_columns, type_differences, nullable_differences, default_differences = [], [], [], []
        missing_indexes, missing_unique, missing_foreign_keys, missing_check_names = [], [], [], []
        indexes_without_coverage, unique_without_coverage = [], []
        pg = dialect()
        for name, table in Base.metadata.tables.items():
            for column in table.columns:
                found = database_columns.get((name,column.name))
                if not found:
                    missing_columns.append({"table":name,"column":column.name}); continue
                expected_type = str(column.type.compile(dialect=pg))
                if canonical_type(expected_type) != canonical_type(found["data_type"]):
                    type_differences.append({"table":name,"column":column.name,"model":expected_type,"database":found["data_type"]})
                if column.nullable == found["not_null"]:
                    nullable_differences.append({"table":name,"column":column.name,"model_nullable":column.nullable,"database_nullable":not found["not_null"]})
                default_arg = getattr(column.server_default, "arg", None)
                default = str(default_arg.compile(dialect=pg, compile_kwargs={"literal_binds":True})) if hasattr(default_arg,"compile") else str(default_arg) if default_arg is not None else None
                if default != found["default_expression"]:
                    default_differences.append({"table":name,"column":column.name,"model":default,"database":found["default_expression"]})
            reflected_indexes = actual["indexes"].get((None,name),[])
            reflected_unique = actual["unique"].get((None,name),[])
            reflected_fks = actual["foreign_keys"].get((None,name),[])
            reflected_checks = actual["checks"].get((None,name),[])
            for index in table.indexes:
                # Names identify declared access paths. SQL/predicates remain in
                # evidence for manual semantic review of legacy equivalent names.
                match = next((row for row in reflected_indexes if row["name"] == index.name), None)
                if match is None:
                    missing_indexes.append({"table":name,"name":index.name,"columns":[str(expr) for expr in index.expressions],"unique":index.unique})
                expected_columns = tuple(expression_key(expr.compile(dialect=pg,compile_kwargs={"literal_binds":True,"include_table":False})) for expr in index.expressions)
                predicate = index.dialect_options["postgresql"].get("where")
                expected_where = expression_key(predicate.compile(dialect=pg,compile_kwargs={"literal_binds":True,"include_table":False})) if predicate is not None else ""
                expected_using = index.dialect_options["postgresql"].get("using") or "btree"
                candidates = [reflected_index_key(row) for row in reflected_indexes]
                candidates += [(tuple(expression_key(column) for column in row["column_names"]),True,"","btree") for row in reflected_unique]
                covered = any((set(columns)==set(expected_columns) and unique and predicate==expected_where) if index.unique else
                    (columns[:len(expected_columns)]==expected_columns and using==expected_using and (not predicate or predicate==expected_where))
                    for columns,unique,predicate,using in candidates)
                if not covered:
                    indexes_without_coverage.append({"table":name,"name":index.name,"columns":expected_columns,"unique":index.unique,"where":expected_where,"using":expected_using})
            for constraint in table.constraints:
                if isinstance(constraint, UniqueConstraint):
                    columns = tuple(column.name for column in constraint.columns)
                    if not any(tuple(row["column_names"]) == columns for row in reflected_unique):
                        missing_unique.append({"table":name,"name":constraint.name,"columns":columns})
                    if not any(set(found)==set(columns) and unique and not where for found,unique,where,_ in [reflected_index_key(row) for row in reflected_indexes]) and not any(set(row["column_names"])==set(columns) for row in reflected_unique):
                        unique_without_coverage.append({"table":name,"name":constraint.name,"columns":columns})
                if isinstance(constraint, CheckConstraint) and constraint.name and not any(row["name"] == constraint.name for row in reflected_checks):
                    missing_check_names.append({"table":name,"name":constraint.name,"expression":str(constraint.sqltext)})
            for constraint in table.foreign_key_constraints:
                expected = fk_signature([element.parent.name for element in constraint.elements],
                    constraint.elements[0].column.table.name, [element.column.name for element in constraint.elements],
                    {"ondelete":constraint.ondelete,"onupdate":constraint.onupdate,"deferrable":constraint.deferrable,"initially":constraint.initially})
                if not any(fk_signature(row["constrained_columns"],row["referred_table"],row["referred_columns"],row.get("options",{})) == expected for row in reflected_fks):
                    missing_foreign_keys.append({"table":name,"name":constraint.name,"signature":expected})
        evidence = {"read_only":True,"database_target":target.database,"model_tables":len(Base.metadata.tables),"database_tables":len(actual["tables"]),
            "missing_tables":sorted(set(Base.metadata.tables)-set(actual["tables"])),"missing_columns":missing_columns,
            "type_differences":type_differences,"nullable_differences":nullable_differences,"default_representation_differences":default_differences,
            "declared_index_names_missing":missing_indexes,"unique_constraints_missing":missing_unique,
            "foreign_keys_missing_or_different":missing_foreign_keys,"declared_check_names_missing":missing_check_names}
        evidence["indexes_without_leading_column_coverage"] = indexes_without_coverage
        evidence["unique_constraints_without_equivalent_index"] = unique_without_coverage
        evidence["database_structure"] = {name:{kind:actual[kind].get((None,name),[]) for kind in ["indexes","unique","foreign_keys","checks"]} for name in Base.metadata.tables}
        Path(sys.argv[1] if len(sys.argv)>1 else '/verification/master-schema-parity-candidate.json').write_text(json.dumps(evidence,indent=2,default=str))
        print(json.dumps({key: len(value) if isinstance(value,(list,dict)) else value for key,value in evidence.items()}))
    finally:
        await engine.dispose()


asyncio.run(main())
