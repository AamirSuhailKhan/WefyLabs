from pathlib import Path
import hashlib,json
roots=[Path('/app/app'),Path('/workspace/apps/api/app')]
def fingerprint(root):
    values={}
    for path in root.rglob('*.py'):
        relative=path.relative_to(root)
        if 'tests' in relative.parts or '__pycache__' in relative.parts: continue
        values[str(relative)]=hashlib.sha256(path.read_bytes()).hexdigest()
    return values
image,workspace=map(fingerprint,roots)
differences=[key for key in sorted(set(image)|set(workspace)) if image.get(key)!=workspace.get(key)]
evidence={'product_python_files':len(image),'source_matches_packaged_image':not differences,'differences':differences,'workspace_tree_sha256':hashlib.sha256(json.dumps(workspace,sort_keys=True).encode()).hexdigest()}
Path('/verification/master-api-source-fingerprint.json').write_text(json.dumps(evidence,indent=2))
print(json.dumps(evidence))
