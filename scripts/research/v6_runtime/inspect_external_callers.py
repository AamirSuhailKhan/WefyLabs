"""Static caller candidates only; no execution, credentials or control-flow proof."""
import argparse
import ast
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
SDK_PREFIXES=('openai.','anthropic.','google.genai.','google.generativeai.',
    'boto3.','smtplib.','aiosmtplib.','twilio.','telegram.')
FACTORIES={'Client','AsyncClient','AsyncOpenAI','OpenAI','AsyncAzureOpenAI','AzureOpenAI',
    'Anthropic','AsyncAnthropic','GenerativeModel','SMTP','SMTP_SSL','Bot','client'}
MODEL_METHODS={'generate_content','generate_content_async','stream_generate_content','predict','apredict'}
COMM_METHODS={'send_message','send_email','send_sms','send_whatsapp','send_mail','sendmail','send_photo','send_document'}
DOCUMENT_METHODS={'analyze_document','detect_document_text','start_document_analysis','get_document_analysis'}
BACKGROUND_METHODS={'send_task','apply_async','delay'}
FLAGS={'LIVE_EXTERNAL_ACTIONS_ENABLED','AI_EXTERNAL_GENERATION_ENABLED','ALLOW_LIVE_AI_CALLS_IN_TESTS'}


def target(node):
    # Never unparse a Call's arguments: nested SDK options can contain keys,
    # recipient data or literal URLs. Export symbol paths only.
    if isinstance(node,ast.Name):return node.id
    if isinstance(node,ast.Attribute):return target(node.value)+'.'+node.attr
    if isinstance(node,ast.Call):return target(node.func)+'(...)'
    if isinstance(node,ast.Subscript):return target(node.value)+'[...]'
    return '<dynamic>'


def signals(function):
    if function is None:return {'scope':'MODULE; no enclosing function subtree','flag_names':[], 'candidate_control_calls':[]}
    flags=set();calls=set()
    for node in ast.walk(function):
        if isinstance(node,(ast.Name,ast.Attribute)):
            name=target(node).split('.')[-1]
            if name in FLAGS:flags.add(name)
        if isinstance(node,ast.Call):
            name=target(node.func)
            if any(word in name.lower() for word in ['budget','consent','approval','authorize','handoff']):calls.add(name)
    return {'scope':'Enclosing function subtree, including nested definitions; incidence only, no dominance/identity/resource proof',
        'flag_names':sorted(flags),'candidate_control_calls':sorted(calls)}


class Candidates(ast.NodeVisitor):
    def __init__(self,tree):
        self.aliases={};self.frames=[];self.rows=[]
        # Multiple imported meanings are retained as candidates. Conditional,
        # local and shadowed aliases do not establish a runtime binding.
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):
                for alias in node.names:
                    key=alias.asname or alias.name.split('.')[0]
                    self.aliases.setdefault(key,set()).add(alias.name if alias.asname else key)
            elif isinstance(node,ast.ImportFrom) and node.module:
                for alias in node.names:
                    self.aliases.setdefault(alias.asname or alias.name,set()).add(node.module+'.'+alias.name)

    def scoped(self,node,kind):
        self.frames.append((kind,node.name,node));self.generic_visit(node);self.frames.pop()
    def visit_ClassDef(self,node):self.scoped(node,'class')
    def visit_FunctionDef(self,node):self.scoped(node,'function')
    def visit_AsyncFunctionDef(self,node):self.scoped(node,'function')

    def visit_Call(self,node):
        name=target(node.func);leaf=name.split('.')[-1];root=name.split('.')[0]
        resolved=sorted(value+name[len(root):] for value in self.aliases.get(root,{root}))
        category=None
        if leaf in FACTORIES and any(value.startswith(SDK_PREFIXES) for value in resolved):
            category='SDK_CLIENT_OR_CONNECTION_FACTORY_CANDIDATE'
        elif leaf in MODEL_METHODS or '.chat.completions.create' in name or '.messages.create' in name:
            category='MODEL_OR_MESSAGE_HANDOFF_CANDIDATE'
        elif leaf in DOCUMENT_METHODS:category='DOCUMENT_PROVIDER_OR_PROXY_CANDIDATE'
        elif leaf in COMM_METHODS:category='COMMUNICATION_OR_LOCAL_PROXY_CANDIDATE'
        elif leaf in BACKGROUND_METHODS:category='BACKGROUND_DISPATCH_CANDIDATE'
        elif leaf in {'get','post','put','patch','delete','request'} and (
            any(value.startswith(('httpx.','requests.','aiohttp.')) for value in resolved)
            or any(word in name.rsplit('.',1)[0].lower() for word in ['client','session'])):
            category='HTTP_OR_LOCAL_API_PROXY_CANDIDATE'
        if category:
            function=next((frame[2] for frame in reversed(self.frames) if frame[0]=='function'),None)
            self.rows.append({'line':node.lineno,'symbol':'.'.join(frame[1] for frame in self.frames) or '<module>',
                'call_target':name,'import_resolution_candidates':resolved,'category':category,
                'lexical_signals':signals(function),'review_status':'OPEN','runtime_evidence_refs':[],
                'authorization_budget_consent_coverage':'UNVERIFIED'})
        self.generic_visit(node)


def controls():
    probe="client.with_options(api_key='synthetic-probe-not-for-export').chat.completions.create()"
    assert 'synthetic-probe-not-for-export' not in target(ast.parse(probe).body[0].value.func)
    tree=ast.parse("from google import genai as sdk\nasync def run():\n if False: consume_model_handoff(None)\n client=sdk.Client(api_key='synthetic-probe-not-for-export')\n return client.models.generate_content(model='synthetic',contents='never executed')\n")
    visitor=Candidates(tree);visitor.visit(tree)
    assert len(visitor.rows)==2
    assert all(row['review_status']=='OPEN' and row['authorization_budget_consent_coverage']=='UNVERIFIED' for row in visitor.rows)
    assert all(row['lexical_signals']['candidate_control_calls']==['consume_model_handoff'] for row in visitor.rows)
    assert 'synthetic-probe-not-for-export' not in json.dumps(visitor.rows)
    return ['Nested call arguments are never exported','Known SDK factory/model symbols detected',
        'Dead-code guard incidence never promotes coverage or review status']


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    out=ROOT/'docs/launch/evidence'/(args.label+'.json')
    if out.exists():parser.error('Prior evidence retained; choose a fresh label')
    checks=controls();names=subprocess.check_output(['git','ls-files','-z','apps/api/app'],cwd=ROOT).decode().rstrip('\0').split('\0')
    selected=[name for name in names if name.endswith('.py') and 'tests' not in Path(name).parts]
    rows=[];parse_errors=[];manifest={}
    for name in selected:
        raw=(ROOT/name).read_bytes();digest=hashlib.sha256(raw).hexdigest();manifest[name]=digest
        try:tree=ast.parse(raw.decode('utf-8-sig'),filename=name)
        except (SyntaxError,UnicodeError) as error:
            parse_errors.append({'path':name,'error_type':type(error).__name__,'line':getattr(error,'lineno',None)});continue
        visitor=Candidates(tree);visitor.visit(tree)
        rows.extend(dict(row,path=name,file_sha256=digest) for row in visitor.rows)
    result={'run_at_utc':datetime.now(timezone.utc).isoformat(),'review_date':'2026-11-25',
        'commit_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'source_manifest':manifest,
        'source_manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),
        'source_files_parsed':len(selected)-len(parse_errors),'parse_errors':parse_errors,'harness_controls':checks,
        'category_counts':dict(Counter(row['category'] for row in rows)),
        'candidate_calls':rows,'candidate_count':len(rows),'reviewed_runtime_boundaries':0,
        'successful_static_collection':not parse_errors,'complete_caller_coverage':False,
        'scope':'Tracked production-path Python source; tests directories excluded; AST only; no modules imported or arguments/credentials/record values exported',
        'limits':['Candidates include factories, local proxies and false positives; they are not measured attempts, charges or certified defects.',
            'Import alias resolution is conservative/ambiguous; reflection/dynamic imports/generated calls and full call-graph/control-flow coverage remain unverified.',
            'Lexical flags/control names do not prove guarded handoff, current actor/resource binding, consent, spend reservation or retry/reconciliation semantics.',
            'Every candidate remains OPEN; no route, feature, provider flag, account, data or launch gate is changed.']}
    out.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({key:result[key] for key in ['successful_static_collection','source_files_parsed','candidate_count',
        'category_counts','reviewed_runtime_boundaries','complete_caller_coverage']},indent=2))


if __name__=='__main__':main()
