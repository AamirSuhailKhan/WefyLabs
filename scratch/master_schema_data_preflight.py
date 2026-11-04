"""Counts only; never repairs or deletes legacy rows to satisfy a migration."""
import asyncio
import json
import re
from pathlib import Path

from app.config import settings
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool


def identifier(value):
    assert re.fullmatch(r"[a-z_][a-z0-9_]*", value)
    return '"' + value + '"'


async def main():
    target = make_url(settings.DATABASE_URL)
    assert target.host == "wefylabs-master-postgres" and target.port == 5432 and target.database == "wefylabs_master_test"
    report = json.loads(Path('/verification/master-schema-parity-candidate.json').read_text())
    engine = create_async_engine(settings.DATABASE_URL,poolclass=NullPool)
    result = {"read_only":True,"required_null_counts":[],"duplicate_group_counts":[],"foreign_key_orphan_counts":[]}
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SET TRANSACTION READ ONLY"))
            for row in report['nullable_differences']:
                if row['model_nullable']: continue
                table,column=identifier(row['table']),identifier(row['column'])
                count=await connection.scalar(text(f'SELECT count(*) FROM {table} WHERE {column} IS NULL'))
                result['required_null_counts'].append({"table":row['table'],"column":row['column'],"null_count":count})
            constraints=report['unique_constraints_without_equivalent_index']+[row for row in report['indexes_without_leading_column_coverage'] if row['unique']]
            for row in constraints:
                table=identifier(row['table']); columns=[identifier(column) for column in row['columns']]
                query=f'SELECT count(*) FROM (SELECT {",".join(columns)} FROM {table} WHERE '+ ' AND '.join(f'{column} IS NOT NULL' for column in columns)+f' GROUP BY {",".join(columns)} HAVING count(*) > 1) duplicate_groups'
                count=await connection.scalar(text(query))
                result['duplicate_group_counts'].append({"table":row['table'],"columns":row['columns'],"duplicate_groups":count})
            for row in report['foreign_keys_missing_or_different']:
                columns,target,targets,*_=row['signature']
                assert len(columns)==len(targets)==1
                table=identifier(row['table']); column=identifier(columns[0]); target_table=identifier(target); target_column=identifier(targets[0])
                query=f'SELECT count(*) FROM {table} child LEFT JOIN {target_table} parent ON lower(child.{column}::text)=lower(parent.{target_column}::text) WHERE child.{column} IS NOT NULL AND parent.{target_column} IS NULL'
                count=await connection.scalar(text(query))
                result['foreign_key_orphan_counts'].append({"table":row['table'],"column":columns[0],"target_table":target,"orphan_rows":count})
        Path('/verification/master-schema-data-preflight.json').write_text(json.dumps(result,indent=2))
        print(json.dumps({"null_violations":[row for row in result['required_null_counts'] if row['null_count']],
            "duplicate_violations":[row for row in result['duplicate_group_counts'] if row['duplicate_groups']],
            "foreign_key_violations":[row for row in result['foreign_key_orphan_counts'] if row['orphan_rows']]}))
    finally:
        await engine.dispose()


asyncio.run(main())
