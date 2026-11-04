import ast, json, sys
from pathlib import Path
sys.path.insert(0,str(Path('apps/api').resolve()))
from sqlalchemy import MetaData
from sqlalchemy.schema import CreateTable, CreateIndex, CreateColumn
from sqlalchemy.dialects import postgresql
import app.models
from app.database import Base
import importlib.util
spec=importlib.util.spec_from_file_location('baseline', 'apps/api/alembic/versions/9999_production_baseline.py')
b=importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
removed={}
created=set(b.POST_MERGE_TABLES)
later_indexes=set()
def literal(node):
    return node.value if isinstance(node,ast.Constant) and isinstance(node.value,str) else None
def visit(nodes, tables):
    for n in nodes:
        if isinstance(n,ast.With):
            scoped=dict(tables)
            for it in n.items:
                c=it.context_expr
                if isinstance(c,ast.Call) and isinstance(c.func,ast.Attribute) and c.func.attr=='batch_alter_table' and c.args and isinstance(it.optional_vars,ast.Name): scoped[it.optional_vars.id]=literal(c.args[0])
            visit(n.body,scoped)
        elif isinstance(n,ast.Expr) and isinstance(n.value,ast.Call):
            c=n.value
            if not isinstance(c.func,ast.Attribute): continue
            owner=c.func.value.id if isinstance(c.func.value,ast.Name) else None
            method=c.func.attr
            if method=='add_column':
                table=literal(c.args[0]) if owner=='op' else tables.get(owner)
                col=c.args[1] if owner=='op' and len(c.args)>1 else c.args[0] if c.args else None
                if table and isinstance(col,ast.Call) and col.args:
                    name=literal(col.args[0]); removed.setdefault(table,set()).add(name)
            elif method=='create_table' and c.args: created.add(literal(c.args[0]))
            elif method=='create_index' and c.args: later_indexes.add(literal(c.args[0]))
        else:
            for field in ['body','orelse','finalbody']:
                children=getattr(n,field,[])
                if isinstance(children,list): visit(children,tables)
for p in Path('apps/api/alembic/versions').glob('*.py'):
    if p.name[:4].isdigit() and '0015'<=p.name[:4]<='0051':
        tree=ast.parse(p.read_text(encoding='utf-8-sig'))
        for f in tree.body:
            if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)) and f.name=='upgrade': visit(f.body,{})
meta=MetaData()
for t in Base.metadata.tables.values(): t.to_metadata(meta)
for table,cols in removed.items():
    if table not in meta.tables or table in created: continue
    t=meta.tables[table]
    for name in cols:
        if not name or name not in t.c: continue
        col=t.c[name]
        for idx in list(t.indexes):
            if any(c is col for c in idx.columns): t.indexes.remove(idx)
        for cons in list(t.constraints):
            if hasattr(cons,'columns') and any(c is col for c in cons.columns): t.constraints.remove(cons)
        t._columns.remove(col)
# The snapshot must not pre-create indexes which later migrations add.
for t in meta.tables.values():
    for idx in list(t.indexes):
        if idx.name in later_indexes: t.indexes.remove(idx)
dialect=postgresql.dialect()
records=[]
for t in meta.sorted_tables:
    if t.name in created: continue
    records.append({'table':t.name,'statements':[str(CreateTable(t).compile(dialect=dialect))]+[str(CreateIndex(i).compile(dialect=dialect)) for i in sorted(t.indexes,key=lambda i:i.name)], 'preexisting_columns': [{'name': c.name, 'sql': 'ALTER TABLE '+dialect.identifier_preparer.quote(t.name)+' ADD COLUMN '+str(CreateColumn(c).compile(dialect=dialect))} for c in t.c] if t.name in {'brokers','leads','conversations','scores','follow_ups','subscriptions','users'} else []})
out=Path('apps/api/alembic/snapshots/9999_baseline_schema.json'); out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'tables':len(records),'bytes':out.stat().st_size,'removed':{k:sorted(v) for k,v in removed.items() if k not in created}},indent=2))
