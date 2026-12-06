"""Prepare the bounded Next15 security patch in owned Temp; no workspace edits."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'scripts/launch'))
from owned_process import processes_using, run_owned
from safe_runtime import clean_environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--label', required=True)
    args = parser.parse_args()
    if not args.label.replace('-', '').replace('_', '').isalnum():
        parser.error('Invalid label')
    base = ROOT/'docs/launch/evidence'; output = base/(args.label+'.json')
    if list(base.glob(args.label+'*')):
        parser.error('Use a fresh label')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    folder = Path(tempfile.mkdtemp(prefix='wefylabs-v6-next-patch-')).resolve()
    marker = {'workspace': str(ROOT.resolve()), 'run_id': uuid.uuid4().hex}
    (folder/'owner.json').write_text(json.dumps(marker), encoding='utf-8')
    result = {'successful': False, 'source_commit': commit, 'temporary_workdir': str(folder),
        'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'target_version': '15.5.29', 'scope': 'Public lockfile resolution only; no workspace dependency install, audit fix, account, customer or deployment action.'}
    def save():
        output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    observed = None; save()
    try:
        web = folder/'web'; web.mkdir()
        original = {}
        for name in ['package.json', 'package-lock.json']:
            original[name] = subprocess.check_output(['git', 'show', commit+':apps/web/'+name], cwd=ROOT)
            (web/name).write_bytes(original[name])
        package = json.loads(original['package.json'])
        assert package['dependencies']['next'] == package['devDependencies']['eslint-config-next'] == '15.5.28'
        package['dependencies']['next'] = package['devDependencies']['eslint-config-next'] = '15.5.29'
        (web/'package.json').write_text(json.dumps(package, indent=2)+'\n', encoding='utf-8')
        for name in ['user.conf', 'global.conf']:
            (folder/name).write_text('', encoding='utf-8')
        env = clean_environment() | {'NPM_CONFIG_USERCONFIG': str(folder/'user.conf'),
            'NPM_CONFIG_GLOBALCONFIG': str(folder/'global.conf'), 'NPM_CONFIG_CACHE': str(folder/'cache'),
            'NPM_CONFIG_REGISTRY': 'https://registry.npmjs.org/', 'NPM_CONFIG_UPDATE_NOTIFIER': 'false'}
        with (base/(args.label+'-resolve.log')).open('w', encoding='utf-8') as log:
            observed = run_owned([shutil.which('npm.cmd' if sys.platform == 'win32' else 'npm'),
                'install', '--package-lock-only', '--ignore-scripts', '--no-audit', '--no-fund'],
                cwd=web, env=env, stdout=log, timeout_seconds=300)
        result['process'] = observed
        if observed['exit_code'] != 0 or not observed['owned_process_cleanup_verified']:
            raise RuntimeError('Patch resolution failed or cleanup unverified')
        actual = json.loads((web/'package.json').read_text(encoding='utf-8'))
        assert actual == package
        lock = json.loads((web/'package-lock.json').read_text(encoding='utf-8'))
        assert lock['packages']['']['dependencies']['next'] == lock['packages']['']['devDependencies']['eslint-config-next'] == '15.5.29'
        assert lock['packages']['node_modules/next']['version'] == lock['packages']['node_modules/eslint-config-next']['version'] == '15.5.29'
        previous = json.loads(original['package-lock.json'])['packages']
        result['changed_locked_versions'] = {name: {'before': previous.get(name, {}).get('version'), 'after': entry.get('version')}
            for name, entry in lock['packages'].items() if previous.get(name, {}).get('version') != entry.get('version')}
        result['removed_lock_entries'] = sorted(set(previous)-set(lock['packages']))
        result['target_artifacts'] = {}
        for name in ['package.json', 'package-lock.json']:
            raw = (web/name).read_bytes(); destination = args.label+'-target-'+name
            (base/destination).write_bytes(raw)
            result['target_artifacts'][name] = {'file': destination, 'sha256': hashlib.sha256(raw).hexdigest()}
        result['no_node_modules_installed'] = not (web/'node_modules').exists()
        result['successful'] = result['no_node_modules_installed']
    except Exception as error:
        result['error_type'] = type(error).__name__
    finally:
        users = processes_using(folder); result['workdir_reference_pids'] = users
        if (not users and (observed is None or observed['owned_process_cleanup_verified'])
                and folder.parent == Path(tempfile.gettempdir()).resolve() and folder.name.startswith('wefylabs-v6-next-patch-')
                and json.loads((folder/'owner.json').read_text(encoding='utf-8')) == marker):
            try: shutil.rmtree(folder)
            except OSError as error: result['cleanup_error_type'] = type(error).__name__
        result['workdir_cleanup'] = 'REMOVED' if not folder.exists() else 'RETAINED_UNVERIFIED'
        result['successful'] = result['successful'] and result['workdir_cleanup'] == 'REMOVED'; save()
    print(json.dumps({key: result.get(key) for key in ['successful', 'changed_locked_versions', 'removed_lock_entries', 'workdir_cleanup', 'error_type']}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
