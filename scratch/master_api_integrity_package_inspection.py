from pathlib import Path
import hashlib,json,subprocess,os,sys

def files(root):
    result={}
    for group in ['app','alembic','scripts']:
        for path in (root/group).rglob('*.py'):
            rel=path.relative_to(root)
            if '__pycache__' in rel.parts or 'tests' in rel.parts: continue
            result[str(rel)]=hashlib.sha256(path.read_bytes()).hexdigest()
    for name in ['entrypoint.sh','alembic.ini']:
        result[name]=hashlib.sha256((root/name).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return result
packaged,source=files(Path('/app')),files(Path('/workspace/apps/api'))
differences=[key for key in sorted(set(packaged)|set(source)) if packaged.get(key)!=source.get(key)]
check=subprocess.run(['python','-m','pip','check'],capture_output=True,text=True)
heads=subprocess.run(['python','-m','alembic','heads'],capture_output=True,text=True)
assert not differences and check.returncode==0 and heads.returncode==0
result={'package_files':len(packaged),'source_matches':not differences,'source_tree_sha256':hashlib.sha256(json.dumps(source,sort_keys=True).encode()).hexdigest(),'differences':differences,'uid':os.getuid(),'pip_check':check.stdout.strip(),'alembic_heads':heads.stdout.strip()}
Path(sys.argv[1] if len(sys.argv)>1 else '/verification/master-api-integrity-package-inspection.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
