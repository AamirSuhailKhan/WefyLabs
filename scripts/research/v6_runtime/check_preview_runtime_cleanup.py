"""Fault-inject altered resource ownership; verify network cleanup refuses mutations."""
import argparse
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import preview_api_runtime as module
import run_container_checks as storage


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--label',required=True);args=parser.parse_args()
    if not args.label.replace('-','').replace('_','').isalnum():parser.error('Invalid label')
    output=module.ROOT/'docs/launch/evidence'/(args.label+'.json')
    if output.exists():parser.error('Use fresh label')
    cases=[]
    for case in ['network_owner_changed','unexpected_network_member','existing_service_owner_changed']:
        runtime=module.OwnedPreviewApi('sha256:'+'0'*64)
        runtime.network_id='1'*64;runtime.attached=['2'*64];runtime.services=[{'Id':'2'*64}]
        calls=[]
        def docker(*args,**kwargs):
            calls.append(args[:2])
            if args[:2]==('network','inspect'):
                labels={'wefylabs.v6.workspace':module.LABEL,'wefylabs.v6.run':runtime.run_id}
                if case=='network_owner_changed':labels['wefylabs.v6.run']='other-run'
                members={'2'*64:{}}
                if case=='unexpected_network_member':members['3'*64]={}
                return json.dumps([{'Labels':labels,'Containers':members}])
            if args[0]=='inspect':
                return json.dumps([{'Config':{'Labels':{'wefylabs.v6.workspace':
                    'other-workspace' if case=='existing_service_owner_changed' else module.LABEL}},'State':{'Running':True}}])
            raise AssertionError('Mutation or unexpected operation reached')
        with patch.object(module,'docker',side_effect=docker),patch.object(module,'cleanup_owned_container',return_value=(True,None)):
            result=runtime.stop()
        mutations=[call for call in calls if call in [('network','disconnect'),('network','rm')]]
        cases.append({'case':case,'successful':not result['successful'] and not result['owned_network_removed']
                      and not mutations and result.get('network_error_type')=='RuntimeError',
                      'network_mutations':len(mutations)})
    for case in ['source_volume_owner_changed','source_volume_has_unknown_consumer','source_consumer_absence_unverified']:
        calls=[];volume='wefylabs-v6-source-synthetic-cleanup-probe';run_id='synthetic-run'
        def volume_docker(*args,**kwargs):
            calls.append(args[:2])
            if args[:2]==('volume','ls'):return volume
            if args[:2]==('volume','inspect'):
                return json.dumps([{'Labels':{'wefylabs.v6.workspace':storage.LABEL,
                    'wefylabs.v6.run':'other-run' if case=='source_volume_owner_changed' else run_id}}])
            if args[:2]==('ps','-aq'):return 'unexpected-consumer'
            raise AssertionError('Volume mutation or unexpected operation reached')
        with patch.object(storage,'docker',side_effect=volume_docker):
            removed,error=storage.cleanup_source_volume(volume,run_id,case!='source_consumer_absence_unverified')
        mutations=[call for call in calls if call==('volume','rm')]
        cases.append({'case':case,'successful':not removed and bool(error) and not mutations,
                      'volume_mutations':len(mutations)})
    result={'successful':all(case['successful'] for case in cases),'cases':cases,
        'checker_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'runtime_checker_sha256':hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest(),
        'source_storage_checker_sha256':hashlib.sha256(Path(storage.__file__).read_bytes()).hexdigest(),
        'scope':'Pure altered-ownership/unknown-member cleanup fault injection; Docker and owned-container cleanup mocked. '
                'No actual Docker resources created/deleted; not runtime acceptance.'}
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'successful':result['successful'],'cases':len(cases),'evidence':output.name}))
    return 0 if result['successful'] else 1


if __name__=='__main__':raise SystemExit(main())
