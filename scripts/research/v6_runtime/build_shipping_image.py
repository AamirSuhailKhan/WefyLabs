"""Build the exact production Dockerfile from committed, allowlisted API files.

Local image only: public dependency downloads, no registry push or deployment.
A timed-out Docker build is recorded as unverified and its context is retained.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/launch'))
from local_services import LABEL
from safe_runtime import clean_environment
from evidence_source import source_file_names

PATHS = ['apps/api/app', 'apps/api/alembic', 'apps/api/scripts',
         'apps/api/alembic.ini', 'apps/api/entrypoint.sh', 'apps/api/requirements.txt',
         'apps/api/requirements.lock.txt', 'apps/api/Dockerfile.prod', 'apps/api/.dockerignore']


def working_python_sources():
    return [name for name in source_file_names('apps/api/app', 'apps/api/alembic', 'apps/api/scripts')
            if name.endswith('.py')]


def overlay_working_tree(context, manifest):
    """Add new Python source and overlay current bytes on the verified archive."""
    names = set(manifest)
    discovered = working_python_sources()
    names.update(Path(name).relative_to('apps/api').as_posix() for name in discovered)
    changed, added = [], []
    total = 0
    for relative in sorted(names):
        member = PurePosixPath(relative)
        if member.is_absolute() or '..' in member.parts or any(part.startswith('.env') for part in member.parts):
            raise ValueError('Unsafe working source member refused')
        original = ROOT / 'apps/api' / relative
        if (not original.is_file() or original.is_symlink()
                or not original.resolve().is_relative_to(ROOT.resolve())):
            raise ValueError('Working source member missing or nonregular')
        raw = original.read_bytes()
        total += len(raw)
        if len(raw) > 10_000_000 or total > 100_000_000:
            raise ValueError('Unexpected working source size')
        digest = hashlib.sha256(raw).hexdigest()
        if relative not in manifest:
            added.append(relative)
        elif digest != manifest[relative]:
            changed.append(relative)
        target = context / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        manifest[relative] = digest
    return changed, added, total, discovered


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    parser.add_argument('--max-seconds', type=int, default=1800)
    parser.add_argument('--working-tree', action='store_true',help='Snapshot current allowlisted files; explicitly not a committed artifact')
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    evidence = ROOT / 'docs/launch/evidence'
    output = evidence / (args.label + '.json')
    if output.exists():
        parser.error('Retain prior evidence; use a fresh label')
    run_id = uuid.uuid4().hex
    folder = Path(tempfile.mkdtemp(prefix='wefylabs-v6-shipping-')).resolve()
    owner = {'workspace': str(ROOT.resolve()), 'run_id': run_id}
    (folder / 'ownership.json').write_text(json.dumps(owner), encoding='utf-8')
    context = folder / 'context'
    context.mkdir()
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    image_tag = 'wefylabs-v6-recovery-shipping:' + run_id[:12]
    result = {'successful': False, 'run_id': run_id, 'source_commit': commit,
              'run_at_utc': datetime.now(timezone.utc).isoformat(),
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'image_tag': image_tag, 'build_exit_code': None,
              'build_completion_verified': False, 'context_cleanup': 'RETAINED',
              'scope': 'Local production Dockerfile build from committed allowlisted API files. '
                  'Public dependency downloads only; no push/deployment/provider/customer action. '
                  'Build success does not prove runtime, readiness, worker or release acceptance.'}
    manifest = {}
    try:
        # Windows Git archive can apply core.autocrlf; require actual blob bytes.
        archive = subprocess.check_output(['git', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
                                          'archive', '--format=tar', commit, '--', *PATHS], cwd=ROOT)
        tree = subprocess.check_output(['git', 'ls-tree', '-rz', commit, '--', *PATHS], cwd=ROOT)
        blobs = {}
        for item in tree.rstrip(b'\0').split(b'\0'):
            meta, name = item.split(b'\t', 1)
            mode, kind, oid = meta.split()
            if kind != b'blob' or mode not in {b'100644', b'100755'}:
                raise ValueError('Nonregular Git tree member refused')
            blobs[name.decode('utf-8')] = oid.decode('ascii')
        object_format = subprocess.check_output(['git', 'rev-parse', '--show-object-format'],
                                                 cwd=ROOT, text=True).strip()
        verified_blobs = 0
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            total = 0
            for member in source.getmembers():
                if member.isdir():
                    continue
                name = PurePosixPath(member.name)
                if (not member.isfile() or name.is_absolute() or '..' in name.parts
                        or name.parts[:2] != ('apps', 'api') or member.size > 10_000_000):
                    raise ValueError('Unsafe/nonregular archive member refused')
                if any(part == '.env' or part.startswith('.env.') for part in name.parts):
                    raise ValueError('Environment file refused')
                total += member.size
                if total > 100_000_000:
                    raise ValueError('Unexpected context size')
                relative = Path(*name.parts[2:])
                target = context / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                raw = source.extractfile(member).read()
                blob = b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw
                if hashlib.new(object_format, blob).hexdigest() != blobs.get(member.name):
                    raise ValueError('Exported bytes differ from committed Git blob')
                verified_blobs += 1
                target.write_bytes(raw)
                manifest[relative.as_posix()] = hashlib.sha256(raw).hexdigest()
        if args.working_tree:
            # Retain the verified archive as the base, then replace only its
            # explicit non-secret API allowlist with actual current bytes.
            changed, added, total, discovered = overlay_working_tree(context, manifest)
            result.update(source_kind='WORKING_TREE',working_copy_bytes_verified=True,
                working_copy_changed_files=changed, working_copy_added_files=added,
                scope='Local production Dockerfile build from a frozen allowlisted working copy; base commit recorded, current byte manifest verified. Not a clean committed shipping artifact. No push/deploy/provider actions.')
        else:result['source_kind']='COMMITTED_GIT_BLOBS'
        manifest_name = args.label + '-source-manifest.json'
        manifest_bytes = (json.dumps(manifest, sort_keys=True, indent=2) + '\n').encode('utf-8')
        (evidence / manifest_name).write_bytes(manifest_bytes)
        assert verified_blobs == len(blobs)
        if not args.working_tree:
            assert verified_blobs == len(manifest)
        result.update(source_file_count=len(manifest), context_bytes=total,
                      committed_blob_bytes_verified=not args.working_tree, verified_committed_blobs=verified_blobs,
                      source_manifest=manifest_name,
                      source_manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
                      environment_files_excluded=True)
        command = ['docker', 'build', '--progress=plain', '--file', 'Dockerfile.prod',
                   '--tag', image_tag, '--label', 'wefylabs.v6.workspace=' + LABEL,
                   '--label', 'wefylabs.v6.run=' + run_id,
                   '--label', 'wefylabs.v6.source=' + commit,
                   '--iidfile', str(folder / 'image-id.txt'), str(context)]
        result['build_status'] = 'RUNNING'
        output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        log_name = args.label + '-build.log'
        with (evidence / log_name).open('w', encoding='utf-8') as log:
            process = subprocess.run(command, cwd=context, env=clean_environment(),
                                     stdout=log, stderr=subprocess.STDOUT, timeout=args.max_seconds)
        result.update(build_exit_code=process.returncode, build_completion_verified=True,
                      build_status='COMPLETED' if process.returncode == 0 else 'FAILED',
                      build_log=log_name)
        if process.returncode == 0:
            identity = (folder / 'image-id.txt').read_text(encoding='utf-8').strip()
            if len(identity) != 71 or not identity.startswith('sha256:'):
                raise ValueError('Invalid image ID')
            actual = json.loads(subprocess.check_output(['docker', 'image', 'inspect', identity],
                                env=clean_environment(), text=True, encoding='utf-8', timeout=30))[0]
            labels = actual['Config']['Labels']
            verified = (actual['Id'] == identity and labels.get('wefylabs.v6.workspace') == LABEL
                        and labels.get('wefylabs.v6.run') == run_id
                        and labels.get('wefylabs.v6.source') == commit)
            result.update(image_id=identity, image_labels_verified=verified,
                          configured_user=actual['Config']['User'], image_bytes=actual['Size'])
            result['successful'] = verified and actual['Config']['User'] == 'appuser'
            if args.working_tree:
                result['working_source_unchanged_during_build']=(discovered == working_python_sources() and all(
                    (ROOT/'apps/api'/name).is_file() and not (ROOT/'apps/api'/name).is_symlink()
                    and hashlib.sha256((ROOT/'apps/api'/name).read_bytes()).hexdigest()==digest for name,digest in manifest.items()))
                result['successful']=result['successful'] and result['working_source_unchanged_during_build']
    except subprocess.TimeoutExpired:
        result.update(build_status='DEADLINE_BUILD_COMPLETION_UNVERIFIED', error_type='TimeoutExpired')
    except Exception as error:
        result['error_type'] = type(error).__name__
    finally:
        if result['build_completion_verified']:
            if (folder.parent == Path(tempfile.gettempdir()).resolve()
                    and folder.name.startswith('wefylabs-v6-shipping-')
                    and json.loads((folder / 'ownership.json').read_text(encoding='utf-8')) == owner):
                shutil.rmtree(folder)
                result['context_cleanup'] = 'REMOVED' if not folder.exists() else 'RETAINED_REMOVAL_UNVERIFIED'
            else:
                result['context_cleanup'] = 'RETAINED_OWNERSHIP_MISMATCH'
        else:
            result['retained_context'] = str(folder)
        result['successful'] = result['successful'] and result['context_cleanup'] == 'REMOVED'
        output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: result.get(key) for key in
        ['successful', 'build_status', 'build_exit_code', 'source_file_count', 'image_id', 'context_cleanup', 'error_type']}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
