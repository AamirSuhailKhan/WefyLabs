"""Query npm production advisories for committed public dependency metadata only."""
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
    base = ROOT/'docs/launch/evidence'
    output = base/(args.label+'.json')
    if list(base.glob(args.label+'*')):
        parser.error('Retain prior artifacts; use a fresh label')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    folder = Path(tempfile.mkdtemp(prefix='wefylabs-v6-web-audit-')).resolve()
    marker = {'workspace': str(ROOT.resolve()), 'run_id': uuid.uuid4().hex}
    (folder/'owner.json').write_text(json.dumps(marker), encoding='utf-8')
    result = {'successful': False, 'scan_completed': False, 'execution_status': 'PREPARING',
        'source_commit': commit, 'temporary_workdir': str(folder), 'run_id': marker['run_id'],
        'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'scope': 'Read-only npm audit of committed package/lock public dependency metadata, prod only. '
                 'No audit fix, install, account, customer data or provider action; registry known-advisory scope only.'}
    def save():
        output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    observed = None
    save()
    try:
        web = folder/'web'; web.mkdir()
        hashes = {}
        for name in ['package.json', 'package-lock.json']:
            raw = subprocess.check_output(['git', 'show', commit+':apps/web/'+name], cwd=ROOT)
            (web/name).write_bytes(raw); hashes[name] = hashlib.sha256(raw).hexdigest()
        result['committed_file_hashes'] = hashes
        for name in ['npm-user.conf', 'npm-global.conf']:
            (folder/name).write_text('', encoding='utf-8')
        env = clean_environment() | {'NPM_CONFIG_USERCONFIG': str(folder/'npm-user.conf'),
            'NPM_CONFIG_GLOBALCONFIG': str(folder/'npm-global.conf'), 'NPM_CONFIG_CACHE': str(folder/'npm-cache'),
            'NPM_CONFIG_REGISTRY': 'https://registry.npmjs.org/', 'NPM_CONFIG_UPDATE_NOTIFIER': 'false'}
        npm = shutil.which('npm.cmd' if sys.platform == 'win32' else 'npm')
        result['execution_status'] = 'RUNNING'; save()
        with (base/(args.label+'-output.log')).open('w', encoding='utf-8') as log:
            observed = run_owned([npm, 'audit', '--package-lock-only', '--omit=dev', '--json',
                                  '--ignore-scripts', '--no-fund', '--registry=https://registry.npmjs.org/'],
                                 cwd=web, env=env, stdout=log, timeout_seconds=180)
        result['process'] = observed
        raw = (base/(args.label+'-output.log')).read_text(encoding='utf-8')
        report, _ = json.JSONDecoder().raw_decode(raw[raw.index('{'):])
        report_bytes = (json.dumps(report, indent=2)+'\n').encode()
        report_name = args.label+'-report.json'
        (base/report_name).write_bytes(report_bytes)
        result.update(report_file=report_name, report_sha256=hashlib.sha256(report_bytes).hexdigest())
        result['scan_completed'] = bool('vulnerabilities' in report.get('metadata', {})
            and observed['exit_code'] in {0, 1} and not observed['parent_timed_out'])
        result['vulnerabilities'] = report.get('metadata', {}).get('vulnerabilities')
        result['source_unchanged'] = all(hashlib.sha256((web/name).read_bytes()).hexdigest() == digest
                                         for name, digest in hashes.items())
        result['no_dependency_install'] = not (web/'node_modules').exists()
        result['successful'] = (result['scan_completed'] and result['vulnerabilities']['total'] == 0
            and result['source_unchanged'] and result['no_dependency_install'] and observed['owned_process_cleanup_verified'])
    except Exception as error:
        result['error_type'] = type(error).__name__
    finally:
        users = processes_using(folder); result['workdir_reference_pids'] = users
        safe = not users and (observed is None or observed['owned_process_cleanup_verified'])
        valid = (folder.parent == Path(tempfile.gettempdir()).resolve() and folder.name.startswith('wefylabs-v6-web-audit-')
                 and json.loads((folder/'owner.json').read_text(encoding='utf-8')) == marker)
        if safe and valid:
            try: shutil.rmtree(folder)
            except OSError as error: result['cleanup_error_type'] = type(error).__name__
        result['workdir_cleanup'] = 'REMOVED' if not folder.exists() else 'RETAINED_UNVERIFIED'
        result['successful'] = result['successful'] and result['workdir_cleanup'] == 'REMOVED'
        result['execution_status'] = 'COMPLETED' if result['scan_completed'] else 'FAILED'
        save()
    print(json.dumps({key: result.get(key) for key in ['successful', 'scan_completed', 'vulnerabilities', 'workdir_cleanup', 'error_type']}))
    return 0 if result['successful'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
