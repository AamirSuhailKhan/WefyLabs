import ast,inspect,json,textwrap
from pathlib import Path
import app.models
from app.database import Base
report=json.loads(Path('/verification/master-schema-defaults-after-0058.json').read_text())
for row in report['defaults']:
    if row['classification']!='database_default_with_client_callable_or_expression': continue
    column=Base.metadata.tables[row['table']].c[row['column']]
    call=inspect.unwrap(column.default.arg)
    if call.__module__=='uuid' and call.__name__=='uuid4' and row['database']=='gen_random_uuid()':
        row['classification']='database_vs_client_random_uuid'
        continue
    source=textwrap.dedent(inspect.getsource(call))
    try: tree=ast.parse(source)
    except SyntaxError: tree=ast.parse("__wrapper__(\n"+source+"\n)")
    expressions=[n.body for n in ast.walk(tree) if isinstance(n,ast.Lambda)]
    def clock(node):
        return (isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute)
            and isinstance(node.func.value,ast.Name) and node.func.value.id=='datetime'
            and node.func.attr=='now' and not node.keywords and len(node.args)==1
            and (isinstance(node.args[0],ast.Name) and node.args[0].id=='UTC'
              or isinstance(node.args[0],ast.Attribute) and isinstance(node.args[0].value,ast.Name)
                and node.args[0].value.id=='timezone' and node.args[0].attr=='utc'))
    if expressions and all(clock(node) for node in expressions) and row['database']=='now()':
        row['classification']='database_transaction_clock_vs_client_wall_clock'
    else:
        row['source_for_review']=source
from collections import Counter
report['counts']=dict(Counter(r['classification'] for r in report['defaults']))
Path('/verification/master-schema-defaults-classified-final.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report['counts']))
print(json.dumps([r for r in report['defaults'] if 'source_for_review' in r]))
