"""Check committed frontend blobs with a fresh lockfile install in owned Temp.

Public npm dependencies only; no installed-workspace dependency reuse, account,
provider, browser, publication or deployment action. Build output is discarded.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from owned_process import processes_using, run_owned
from safe_runtime import clean_environment


def export_web(commit, destination):
    archive = subprocess.check_output(['git', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
                                      'archive', '--format=tar', commit, '--', 'apps/web'], cwd=ROOT)
    tree = subprocess.check_output(['git', 'ls-tree', '-rz', commit, '--', 'apps/web'], cwd=ROOT)
    blobs = {}
    for item in tree.rstrip(b'\0').split(b'\0'):
        metadata, name = item.split(b'\t', 1)
        mode, kind, oid = metadata.split()
        if kind != b'blob' or mode not in {b'100644', b'100755'}:
            raise ValueError('Nonregular committed frontend entry refused')
        blobs[name.decode()] = oid.decode()
    algorithm = subprocess.check_output(['git', 'rev-parse', '--show-object-format'], cwd=ROOT, text=True).strip()
    manifest = {}
    omitted = []
    total = 0
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        for member in source.getmembers():
            if member.isdir():
                continue
            name = PurePosixPath(member.name)
            if (not member.isfile() or name.is_absolute() or '..' in name.parts
                    or name.parts[:2] != ('apps', 'web') or member.size > 20_000_000):
                raise ValueError('Unsafe frontend archive member refused')
            if name.name.startswith('.env') or name.suffix == '.tsbuildinfo':
                omitted.append(name.as_posix())
                continue
            total += member.size
            if total > 150_000_000:
                raise ValueError('Unexpected frontend source size')
            raw = source.extractfile(member).read()
            blob = b'blob ' + str(len(raw)).encode() + b'\0' + raw
            if hashlib.new(algorithm, blob).hexdigest() != blobs[member.name]:
                raise ValueError('Frontend export differs from Git blob')
            relative = Path(*name.parts[2:])
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
            manifest[relative.as_posix()] = hashlib.sha256(raw).hexdigest()
    assert len(manifest) + len(omitted) == len(blobs)
    return manifest, omitted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    base = ROOT / 'docs/launch/evidence'
    output = base / (args.label + '.json')
    if list(base.glob(args.label + '*')):
        parser.error('Retain previous artifacts; use a fresh label')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    folder = Path(tempfile.mkdtemp(prefix='wefylabs-v6-committed-web-')).resolve()
    marker = {'workspace': str(ROOT.resolve()), 'run_id': uuid.uuid4().hex}
    (folder / 'owner.json').write_text(json.dumps(marker), encoding='utf-8')
    result = {'successful': False, 'execution_status': 'PREPARING', 'source_commit': commit,
              'temporary_workdir': str(folder), 'run_id': marker['run_id'], 'checks': [],
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'scope': 'Committed apps/web blob export and fresh npm lockfile installation with lifecycle scripts disabled; '
                       'build/typecheck/specs only. No browser/API/worker/provider/operator or release acceptance.'}
    def save():
        output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    save()
    try:
        web = folder / 'web'
        manifest, omitted = export_web(commit, web)
        result.update(committed_blob_bytes_verified=True, committed_files=len(manifest), excluded_paths=omitted)
        manifest_name = args.label+'-source-manifest.json'
        raw = (json.dumps(manifest, sort_keys=True, indent=2)+'\n').encode()
        (base / manifest_name).write_bytes(raw)
        result.update(source_manifest=manifest_name, source_manifest_sha256=hashlib.sha256(raw).hexdigest())
        locked = json.loads((web/'package-lock.json').read_text(encoding='utf-8'))
        for entry in locked['packages'].values():
            if entry.get('resolved'):
                url = urlsplit(entry['resolved'])
                if url.scheme != 'https' or url.hostname != 'registry.npmjs.org' or url.username or url.password or url.query:
                    raise ValueError('Only public npm registry lockfile URLs are allowed')
        result['public_registry_only_lockfile_verified'] = True
        for name in ['npm-user.conf', 'npm-global.conf']:
            (folder / name).write_text('', encoding='utf-8')
        (folder / 'tmp').mkdir()
        env = clean_environment() | {'NEXT_TELEMETRY_DISABLED': '1',
            'NEXT_PUBLIC_APPLICATION_PROFILE': 'recovery_preview', 'APPLICATION_PROFILE': 'recovery_preview',
            'NEXT_PUBLIC_API_URL': 'http://127.0.0.1:1/api/v1', 'BACKEND_INTERNAL_URL': 'http://127.0.0.1:1/api/v1',
            'NPM_CONFIG_USERCONFIG': str(folder / 'npm-user.conf'), 'NPM_CONFIG_GLOBALCONFIG': str(folder / 'npm-global.conf'),
            'NPM_CONFIG_CACHE': str(folder / 'npm-cache'), 'NPM_CONFIG_REGISTRY': 'https://registry.npmjs.org/',
            'NPM_CONFIG_AUDIT': 'false', 'NPM_CONFIG_FUND': 'false', 'NPM_CONFIG_UPDATE_NOTIFIER': 'false',
            'TEMP': str(folder / 'tmp'), 'TMP': str(folder / 'tmp'), 'NODE_OPTIONS': '--max-old-space-size=2048'}
        npm = shutil.which('npm.cmd' if os.name == 'nt' else 'npm')
        result['node_version']=subprocess.check_output([shutil.which('node'),'--version'],env=env,text=True,timeout=15).strip()
        result['npm_version']=subprocess.check_output([npm,'--version'],env=env,text=True,timeout=15).strip()
        result['node_heap_limit_mb']=2048
        for name, command, seconds in [('install', [npm, 'ci', '--ignore-scripts', '--no-audit', '--no-fund'], 900),
                ('build', [npm, 'run', 'build'], 300), ('typecheck', [npm, 'run', 'typecheck'], 300),
                ('test', [npm, 'run', 'test'], 300)]:
            result['execution_status'] = name.upper(); save()
            with (base / (args.label+'-'+name+'.log')).open('w', encoding='utf-8') as log:
                observed = run_owned(command, cwd=web, env=env, stdout=log, timeout_seconds=seconds)
            result['checks'].append({'name': name, **observed}); save()
            if observed['exit_code'] != 0 or not observed['owned_process_cleanup_verified']:
                raise RuntimeError(name+' failed or cleanup unverified')
        lock = json.loads((web / 'package-lock.json').read_text(encoding='utf-8'))
        package = json.loads((web / 'package.json').read_text(encoding='utf-8'))
        pins = {}
        for name in set(package.get('dependencies', {})) | set(package.get('devDependencies', {})):
            actual = json.loads((web / 'node_modules' / name / 'package.json').read_text(encoding='utf-8'))['version']
            expected = lock['packages']['node_modules/'+name]['version']
            pins[name] = {'expected': expected, 'actual': actual, 'matches': actual == expected}
        result['direct_dependency_pins'] = pins
        changes = [name for name, digest in manifest.items() if not (web/name).is_file()
                   or hashlib.sha256((web/name).read_bytes()).hexdigest() != digest]
        result['source_changes_after_checks'] = changes
        # Next may regenerate this framework-owned declaration; record, never conceal it.
        result['only_framework_declaration_changed'] = all(name == 'next-env.d.ts' for name in changes)
        result['successful'] = bool(pins) and all(row['matches'] for row in pins.values()) and result['only_framework_declaration_changed']
    except Exception as error:
        result['error_type'] = type(error).__name__
        if isinstance(error, RuntimeError):
            result['failure_stage'] = str(error)
    finally:
        users = processes_using(folder)
        result['workdir_reference_pids'] = users
        safe = not users and all(row['owned_process_cleanup_verified'] for row in result['checks'])
        valid = (folder.parent == Path(tempfile.gettempdir()).resolve() and folder.name.startswith('wefylabs-v6-committed-web-')
                 and json.loads((folder/'owner.json').read_text(encoding='utf-8')) == marker)
        if safe and valid:
            shutil.rmtree(folder)
        result['workdir_cleanup'] = 'REMOVED' if not folder.exists() else 'RETAINED_UNVERIFIED'
        result['successful'] = result['successful'] and result['workdir_cleanup'] == 'REMOVED'
        result['execution_status'] = 'COMPLETED' if result['successful'] else 'FAILED'
        save()
    print(json.dumps({'successful': result['successful'], 'execution_status': result['execution_status'],
                      'failure_stage': result.get('failure_stage'), 'workdir_cleanup': result['workdir_cleanup']}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
