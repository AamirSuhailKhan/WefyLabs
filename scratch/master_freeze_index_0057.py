"""One-time source preparation; migrations consume the frozen result, not models."""
import json
import re
from pathlib import Path

import app.models
from app.database import Base
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.schema import CreateIndex

report = json.loads(Path('/verification/master-schema-after-0056.json').read_text())
pg = dialect()
result = []
for row in report['indexes_without_leading_column_coverage']:
    assert row['unique'] is False and row['using'] == 'btree'
    table = Base.metadata.tables[row['table']]
    index = next(index for index in table.indexes if index.name == row['name'])
    ddl = str(CreateIndex(index).compile(dialect=pg))
    match = re.match(r'^CREATE INDEX (?:CONCURRENTLY )?(\S+) ON (.*)$',ddl,re.S)
    assert match
    token = pg.identifier_preparer.format_table(table)
    assert match[2].startswith(token+' ')
    tail = 'ON "public"."'+table.name+'"'+match[2][len(token):]
    result.append({**row,'declared_name':row['name'],'name':match[1].strip('"'),'sql_tail':tail})
result.sort(key=lambda row:(-len(row['columns']),row['table'],row['name']))
Path('/verification/master-0057-frozen-indexes.json').write_text(json.dumps(result,indent=2))
print(json.dumps({'frozen_indexes':len(result),'unique_indexes':sum(row['unique'] for row in result),'partial_indexes':sum(bool(row['where']) for row in result)}))
