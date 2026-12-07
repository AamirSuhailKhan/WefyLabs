"""Static source-default candidates; never import models or approve semantics."""
import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[3]


def category(table, field):
    value=(table+'.'+field).lower()
    if any(word in value for word in ['consent','permission','authorized','verified','role']):
        return 'AUTHORITY_OR_TRUST_REVIEW'
    if any(word in value for word in ['country','currency','timezone','locale','region','unit_system']):
        return 'EXPLICIT_CONTEXT_REVIEW'
    if any(word in value for word in ['confidence','probability','score','accuracy','revenue','budget','price','commission','cost']):
        return 'EVIDENCE_OR_AMOUNT_REVIEW'
    if field in {'organization_id','broker_id','user_id','actor_id','owner_id'}:
        return 'PRINCIPAL_BINDING_REVIEW'
    if any(word in value for word in ['retention','expires','deleted','withdrawn']):
        return 'LIFECYCLE_REVIEW'
    return 'UNCLASSIFIED_SEMANTIC_REVIEW'


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    output=ROOT/'docs/launch/evidence'/(args.label+'.json')
    if output.exists():parser.error('Retain existing inventory')
    files=subprocess.check_output(['git','ls-files','-z','apps/api/app/models'],cwd=ROOT).decode().rstrip('\0').split('\0')
    rows=[];hashes={};errors=[]
    for name in files:
        path=ROOT/name
        if path.suffix!='.py' or not path.is_file():continue
        raw=path.read_bytes();hashes[name]=hashlib.sha256(raw).hexdigest()
        source=raw.decode('utf-8-sig')
        try:tree=ast.parse(source,filename=name)
        except SyntaxError as error:
            errors.append({'path':name,'line':error.lineno});continue
        for model in (node for node in ast.walk(tree) if isinstance(node,ast.ClassDef)):
            table=None
            for statement in model.body:
                if isinstance(statement,ast.Assign) and any(isinstance(target,ast.Name) and target.id=='__tablename__' for target in statement.targets):
                    if isinstance(statement.value,ast.Constant):table=statement.value.value
            for statement in model.body:
                if isinstance(statement,ast.AnnAssign) and isinstance(statement.target,ast.Name):
                    field=statement.target.id;value=statement.value
                elif isinstance(statement,ast.Assign) and len(statement.targets)==1 and isinstance(statement.targets[0],ast.Name):
                    field=statement.targets[0].id;value=statement.value
                else:continue
                if not isinstance(value,ast.Call):continue
                function=value.func.id if isinstance(value.func,ast.Name) else value.func.attr if isinstance(value.func,ast.Attribute) else None
                if function not in {'Column','mapped_column'}:continue
                keywords={item.arg:item.value for item in value.keywords if item.arg}
                for kind in ['default','server_default']:
                    if kind not in keywords:continue
                    expression=ast.get_source_segment(source,keywords[kind])
                    rows.append({'path':name,'line':statement.lineno,'model':model.name,'table':table,
                        'field':field,'kind':kind,'expression':expression,'category':category(str(table or model.name),field),
                        'review_state':'OPEN_SOURCE_CANDIDATE','callable_or_sql_not_executed':True})
    result={'successful_static_inventory':not errors,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'files':len(hashes),'file_sha256':hashes,'default_expressions':len(rows),
        'category_counts':dict(Counter(row['category'] for row in rows)),
        'parse_errors':errors,'candidates':rows,'semantics_approved':0,
        'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope':'Static tracked model declaration candidates only; no imports/default execution/DB queries/migrations. '
                'Aliases, inheritance, dynamic columns and physical schema coverage are not resolved. Categories are triage only, not semantic approval or the6105-column review.'}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ['successful_static_inventory','files','default_expressions','category_counts','semantics_approved']}))
    return 0 if result['successful_static_inventory'] else 1


if __name__=='__main__':raise SystemExit(main())
