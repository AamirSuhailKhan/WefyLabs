import ast,json
from pathlib import Path
base=Path('apps/api')
cache={}
def classes(module):
 p=base/Path(*module.split('.')).with_suffix('.py')
 if not p.exists(): return {}
 if module not in cache:
  try:
   tree=ast.parse(p.read_text(encoding='utf-8-sig'))
   cache[module]={c.name:{f.name:f for f in c.body if isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef))} for c in tree.body if isinstance(c,ast.ClassDef)}
  except Exception: return {}
 return cache[module]
issues=[]
for p in (base/'app/modules').rglob('*router*.py'):
 try: tree=ast.parse(p.read_text(encoding='utf-8-sig'))
 except Exception: continue
 imported={}
 for n in tree.body:
  if isinstance(n,ast.ImportFrom) and n.module:
   for alias in n.names:
    cs=classes(n.module)
    if alias.name in cs: imported[alias.asname or alias.name]=cs[alias.name]
 for f in ast.walk(tree):
  if not isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)): continue
  instances={}
  for n in ast.walk(f):
   if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id in imported:
    for target in n.targets:
     if isinstance(target,ast.Name): instances[target.id]=imported[n.value.func.id]
  for n in ast.walk(f):
   if not isinstance(n,ast.Call) or not isinstance(n.func,ast.Attribute) or not isinstance(n.func.value,ast.Name): continue
   methods=instances.get(n.func.value.id)
   if methods is None: continue
   target=methods.get(n.func.attr)
   if target is None:
    issues.append({'file':str(p),'line':n.lineno,'endpoint':f.name,'call':n.func.attr,'problem':'missing method'})
    continue
   if any(k.arg is None for k in n.keywords) or any(isinstance(a,ast.Starred) for a in n.args): continue
   args=target.args
   names=[a.arg for a in args.posonlyargs+args.args][1:]
   kw_names={a.arg for a in args.kwonlyargs}
   passed={k.arg for k in n.keywords}
   extra=passed-set(names)-kw_names if args.kwarg is None else set()
   required=names[:len(names)-len(args.defaults)]
   absent=set(required[len(n.args):])-passed
   if extra or absent: issues.append({'file':str(p),'line':n.lineno,'endpoint':f.name,'call':n.func.attr,'unexpected':sorted(extra),'missing':sorted(absent)})
Path('scratch/master-service-contracts.json').write_text(json.dumps(issues,indent=2),encoding='utf-8')
from collections import Counter
print('Potential contract errors:',len(issues)); print(Counter(x['file'] for x in issues))
for issue in issues:
 if 'sales_pipeline' in issue['file']: print(issue)
