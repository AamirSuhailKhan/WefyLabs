"""Read-only schema/default inventory of the verified owned synthetic database.

Never executes migrations, defaults, generated DDL, customer-row queries or an
autogenerate server-default equivalence check. Candidate classifications remain
OPEN; especially no legacy column, index, uniqueness or FK is removed.
"""
import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT/'docs/launch/evidence'
sys.path.insert(0,str(ROOT/'scripts/launch'))
from evidence_source import source_identity
from local_services import LABEL, docker
from safe_runtime import clean_environment, install_guard


def owned_runtime():
    data=json.loads((ROOT/'docs/launch/runtime.local.json').read_text(encoding='utf-8'))
    url=urlsplit(data['database_url'])
    if data.get('workspace_label')!=LABEL or url.hostname!='127.0.0.1' or url.path!='/wefylabs_v6':
        raise RuntimeError('Unrecognized owned synthetic database')
    name=data['containers'][0]
    if docker('inspect','--format','{{index .Config.Labels "wefylabs.v6.workspace"}}',name)!=LABEL:
        raise RuntimeError('Container workspace label mismatch')
    if docker('inspect','--format','{{.State.Running}}',name)!='true':
        raise RuntimeError('Owned database must already be running; this audit never starts/replaces it')
    if docker('port',name,'5432/tcp')!=f'127.0.0.1:{url.port}':
        raise RuntimeError('Database URL does not match its owned loopback binding')
    return data


def stable(value):
    if value is None or isinstance(value,(bool,int,str)):
        return value
    if isinstance(value,float):
        return str(value)  # Metadata only; no non-finite JSON or implied money.
    if isinstance(value,(list,tuple)):
        return [stable(v) for v in value]
    if isinstance(value,dict):
        return {str(k):stable(v) for k,v in value.items()}
    if hasattr(value,'compile'):
        from sqlalchemy.dialects.postgresql import dialect
        return str(value.compile(dialect=dialect()))
    return re.sub(r'0x[0-9a-fA-F]+','<address>',str(value))


def client_default(default):
    if default is None:
        return None
    arg=getattr(default,'arg',None)
    if callable(arg):
        return {'kind':'CALLABLE_NOT_EXECUTED','symbol':getattr(arg,'__module__','')+'.'+getattr(arg,'__qualname__',type(arg).__name__)}
    return {'kind':type(default).__name__,'value':stable(arg)}


def server_default(default):
    if default is None:
        return None
    arg=getattr(default,'arg',None)
    if arg is not None:
        return stable(arg)
    if getattr(default,'is_identity',False):
        return {'kind':'Identity',**{key:stable(getattr(default,key,None))
                for key in ['always','start','increment','minvalue','maxvalue','cycle','cache']}}
    if getattr(default,'is_computed',False):
        return {'kind':'Computed','sqltext':stable(default.sqltext),'persisted':default.persisted}
    return {'kind':type(default).__name__,'expression':stable(default)}


def index_record(index):
    pg=index.dialect_options.get('postgresql',{})
    return dict(name=index.name,table=index.table.fullname,columns=[str(e) for e in index.expressions],
        unique=bool(index.unique),where=stable(pg.get('where')),include=stable(pg.get('include')),
        using=pg.get('using'),nulls_not_distinct=pg.get('nulls_not_distinct'),ops=stable(pg.get('ops')))


def constraint_record(constraint):
    return dict(name=constraint.name,table=constraint.table.fullname,
        columns=list(constraint.columns.keys()),type=type(constraint).__name__,
        deferrable=constraint.deferrable,initially=constraint.initially,
        ondelete=getattr(constraint,'ondelete',None),onupdate=getattr(constraint,'onupdate',None),
        targets=[getattr(item,'target_fullname',None) for item in getattr(constraint,'elements',[])])


def operations(differences):
    records=[]
    def visit(diff):
        if isinstance(diff,list):
            for nested in diff:
                visit(nested)
            return
        kind=diff[0]
        row=dict(id=f'DIFF-{len(records)+1:04}',operation=kind,review_state='OPEN',
            migration_authorized=False,candidate_related_ids=[])
        if kind in {'add_index','remove_index'}:
            row.update(object=index_record(diff[1]),classification='INDEX_REVIEW_REQUIRED')
        elif kind in {'add_constraint','remove_constraint','add_fk','remove_fk'}:
            row.update(object=constraint_record(diff[1]),classification='CONSTRAINT_PRESERVE_AND_REVIEW')
        elif kind in {'add_column','remove_column'}:
            column=diff[3]
            row.update(object=dict(schema=diff[1],table=diff[2],column=column.name,type=str(column.type),
                nullable=column.nullable,server_default=server_default(column.server_default)),
                classification='LEGACY_COLUMN_PRESERVE' if kind=='remove_column' else 'COLUMN_REVIEW_REQUIRED')
        else:
            row.update(object=stable(diff[1:]),classification='STRUCTURAL_REVIEW_REQUIRED')
        records.append(row)
    for diff in differences:
        visit(diff)
    signatures=defaultdict(list)
    unique_indexes=defaultdict(list)
    for row in records:
        if row['operation'] in {'add_index','remove_index'}:
            obj=row['object']
            signature=json.dumps({k:v for k,v in obj.items() if k!='name'},sort_keys=True)
            signatures[signature].append(row)
            if row['operation']=='add_index' and obj['unique'] and not obj['where']:
                # Relationship only; deferrability, dependencies, names and
                # ON CONFLICT usages still need manual review.
                columns=tuple(c.split('.')[-1].strip('"') for c in obj['columns'])
                unique_indexes[(obj['table'],columns)].append(row)
    for group in signatures.values():
        if {r['operation'] for r in group}=={'add_index','remove_index'}:
            for row in group:
                row['classification']='INDEX_SIGNATURE_NAME_CHANGE_CANDIDATE'
                row['candidate_related_ids']=[r['id'] for r in group if r is not row]
    for row in records:
        if row['operation']=='remove_constraint' and row['object']['type']=='UniqueConstraint':
            related=unique_indexes.get((row['object']['table'],tuple(row['object']['columns'])),[])
            if related:
                row['classification']='UNIQUE_INDEX_REPRESENTATION_CANDIDATE'
                row['candidate_related_ids']=[r['id'] for r in related]
    return records


def inspect_sync(connection, metadata):
    from sqlalchemy import inspect
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    inspector=inspect(connection)
    tables=set(inspector.get_table_names(schema='public'))
    # Deliberately false: PostgreSQL may execute defaults for equivalence when
    # enabled. Raw defaults below are fetched as catalog strings instead.
    differences=compare_metadata(MigrationContext.configure(connection,opts={
        'compare_type':True,'compare_server_default':False}),metadata)
    defaults=[]
    missing_columns=[]
    count=Counter()
    for table_name,table in sorted(metadata.tables.items()):
        if table.name not in tables:
            continue
        actual={column['name']:column for column in inspector.get_columns(table.name,schema='public')}
        for column in table.columns:
            if column.name not in actual:
                missing_columns.append(dict(table=table_name,column=column.name))
                continue
            stored=actual[column.name]
            observed=stored.get('default')
            expected=server_default(column.server_default)
            if observed is None and expected is None:
                status='ABSENT_BOTH'
            elif observed==expected:
                status='TEXT_IDENTICAL_NOT_SEMANTIC_REVIEWED'
            elif observed is not None and expected is None:
                status='DATABASE_ONLY_SERVER_DEFAULT'
            elif observed is None:
                status='MODEL_ONLY_SERVER_DEFAULT'
            else:
                status='TEXT_DIFFERENT_EQUIVALENCE_UNKNOWN'
            if stored.get('identity') or stored.get('computed') or column.identity or column.computed:
                status='GENERATED_OR_IDENTITY_REVIEW_REQUIRED'
            count[status]+=1
            defaults.append(dict(table=table_name,column=column.name,type=str(column.type),
                database_type=str(stored['type']),database_nullable=stored.get('nullable'),model_nullable=column.nullable,
                database_server_default=observed,model_server_default=expected,
                model_client_default=client_default(column.default),model_onupdate=client_default(column.onupdate),
                database_identity=stable(stored.get('identity')),database_computed=stable(stored.get('computed')),
                review_classification=status,review_state='OPEN',default_executed=False))
    return dict(database_tables=len(tables),model_tables=len(metadata.tables),
        missing_model_tables=sorted(set(metadata.tables)-tables),missing_columns=missing_columns,
        differences=operations(differences),raw_difference_groups=len(differences),
        default_columns=defaults,default_classification_counts=dict(count))


async def inspect_database(label):
    install_guard()
    sys.path.insert(0,str(ROOT/'apps/api'))
    import app.models  # noqa: F401 -- canonical model registration, no lifespan
    from app.database import Base
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool
    engine=create_async_engine(os.environ['DATABASE_URL'],poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            async with connection.begin():
                await connection.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY'))
                await connection.execute(text("SET LOCAL statement_timeout = '60s'"))
                await connection.execute(text("SET LOCAL lock_timeout = '3s'"))
                readonly=await connection.scalar(text('SHOW transaction_read_only'))
                if readonly!='on':
                    raise RuntimeError('Read-only transaction was not established')
                heads=list((await connection.execute(text('SELECT version_num FROM alembic_version'))).scalars())
                result=await connection.run_sync(lambda conn:inspect_sync(conn,Base.metadata))
    finally:
        await engine.dispose()
    defaults=result.pop('default_columns')
    differences=result.pop('differences')
    classifications=dict(Counter(row['classification'] for row in differences))
    assert len({row['id'] for row in differences})==len(differences)
    assert sum(result['default_classification_counts'].values())==len(defaults)
    default_file=OUT/(label+'-defaults.json')
    difference_file=OUT/(label+'-differences.json')
    default_file.write_text(json.dumps(defaults,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    difference_file.write_text(json.dumps(differences,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    result.update(source_identity(),execution_status='COMPLETED_READ_ONLY',transaction_read_only=readonly,
        migration_heads=heads,schema_difference_operations=len(differences),classification_counts=classifications,
        default_columns_reviewed_as_metadata=len(defaults),semantic_defaults_reviewed=0,
        audit_tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        sqlalchemy=importlib.metadata.version('SQLAlchemy'),alembic=importlib.metadata.version('alembic'),
        artifacts={str(p.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
                   for p in [default_file,difference_file]},
        scope='Owned synthetic PostgreSQL catalog/metadata only. No migration, DDL, row change, default invocation or semantic-equivalence conclusion.',
        source_documentation=['https://alembic.sqlalchemy.org/en/latest/autogenerate.html',
                              'https://alembic.sqlalchemy.org/en/latest/api/runtime.html#alembic.runtime.environment.EnvironmentContext.configure.params.compare_server_default'],
        limits=['Every difference/default remains OPEN','Name/signature/unique-index candidates are not permission to drop/recreate objects',
                'No generated migration was applied','No defaults evaluated for equality','No real customer/hosted/schema parity claim'])
    (OUT/(label+'.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['execution_status','transaction_read_only','migration_heads','model_tables',
        'database_tables','schema_difference_operations','classification_counts','default_columns_reviewed_as_metadata',
        'default_classification_counts','semantic_defaults_reviewed']}))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label',required=True)
    parser.add_argument('--child',action='store_true')
    args=parser.parse_args()
    if not re.fullmatch('[a-zA-Z0-9_-]+',args.label):
        parser.error('Invalid evidence label')
    if args.child:
        try:
            asyncio.run(inspect_database(args.label))
        except Exception as exc:
            failure=dict(source_identity(),execution_status='FAILED',error_type=type(exc).__name__,
                audit_tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                trace_frames=[dict(file=Path(frame.filename).name,line=frame.lineno,function=frame.name)
                              for frame in traceback.extract_tb(exc.__traceback__)],
                scope='Read-only audit failed; no migration/default evaluation requested; not schema parity evidence')
            (OUT/(args.label+'.json')).write_text(json.dumps(failure,indent=2)+'\n',encoding='utf-8')
            print(json.dumps({'execution_status':'FAILED','error_type':type(exc).__name__}))
            raise SystemExit(1) from None
        return
    if any(OUT.glob(args.label+'*.json')):
        parser.error('Use a fresh label; prior audit evidence is retained')
    runtime=owned_runtime()
    with tempfile.TemporaryDirectory(prefix='wefylabs-v6-schema-read-') as temp:
        empty=Path(temp)/'empty.env';empty.write_text('',encoding='utf-8')
        env=dict(clean_environment(),ENV_FILE=str(empty),DATABASE_URL=runtime['database_url'],
            REDIS_URL=runtime['redis_url'],DATABASE_USE_NULLPOOL='true')
        try:
            result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--child','--label',args.label],
                cwd=temp,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=600,check=False)
        except subprocess.TimeoutExpired:
            print(json.dumps({'execution_status':'INCOMPLETE','reason':'Parent deadline; no schema change authorized'}))
            raise SystemExit(1) from None
        (OUT/(args.label+'.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode:
            print('Read-only audit failed; inspect the ignored local log. No migration or default evaluation requested.')
        else:
            print(result.stdout.strip())
        raise SystemExit(result.returncode)


if __name__=='__main__':
    main()
