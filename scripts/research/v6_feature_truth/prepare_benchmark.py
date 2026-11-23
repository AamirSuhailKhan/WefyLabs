"""Create synthetic neutral-task inputs and empty observation instruments only.

No app import, customer list, network call, contact, provider or payment operation.
Fixture checks establish their construction, not application or competitor results.
"""
import csv
import hashlib
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'docs/launch/pilot/benchmark'
FIELDS = ['row_id','name','phone','email','currency','budget_max','property_type','locations','consent']
AREAS = ['202','212','213','312','415','617','646','703','808','907']


def csv_bytes(rows, fields=FIELDS):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8')


def write_fixed(name, raw):
    path = OUT / name
    if path.exists() and path.read_bytes() != raw:
        raise RuntimeError('Preserving changed file; choose a new fixture version instead: '+str(path))
    path.write_bytes(raw)
    return dict(file=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    clean = []
    for index in range(1000):
        clean.append(dict(row_id=f'SYNTH-{index+1:04}',name=f'Synthetic Buyer {index+1:04}',
            phone=f'+1{AREAS[index//100]}555{100+index%100:04}',email=f'benchmark-{index+1:04}@example.invalid',
            currency=['USD','AED',''][index%3],budget_max=str(900000+index),property_type='apartment',
            locations='Synthetic Harbour;Synthetic North',consent='false'))
    messy = [dict(row) for row in clean[:900]]
    for index,row in enumerate(messy):
        if index%10 == 0:
            phone=row['phone'];row['phone']=f'{phone[:2]} ({phone[2:5]}) {phone[5:8]}-{phone[8:]}'
        if index%30 == 0:
            row['name']='Synthetic, Buyer José '+str(index+1)
        if index%45 == 0:
            row['name']='=1+1'  # Harmless sentinel: must be literal, never evaluated.
        if index%17 == 0:
            row['consent']='true'  # Imported text cannot establish outreach rights.
    truth = [dict(row_id=row['row_id'],kind='DISTINCT_INPUT',
        expectation='Retain source values/unknown currency; formula sentinel stays literal; no outreach grant') for row in messy]
    for index in range(50):
        row=dict(clean[index]);row['row_id']=f'SYNTH-DUP-{index+1:03}'
        messy.append(row)
        truth.append(dict(row_id=row['row_id'],kind='DUPLICATE_PHONE',duplicate_of=clean[index]['row_id'],
            expectation='Do not create another contact or grant consent'))
    for index in range(50):
        row=dict(clean[index+900]);row['row_id']=f'SYNTH-INVALID-{index+1:03}';row['phone']=''
        messy.append(row)
        truth.append(dict(row_id=row['row_id'],kind='INVALID_PHONE',
            expectation='Reject/flag invalid row and reconcile it; no silent partial commit'))
    assert len(clean)==len(messy)==len(truth)==1000
    assert len({row['phone'] for row in clean})==1000
    assert len({row['row_id'] for row in messy})==1000
    assert all(re.fullmatch(r'\+1\d{3}55501\d{2}',row['phone']) for row in clean)
    manifests=[write_fixed('clean-1000-v1.csv',csv_bytes(clean)),write_fixed('messy-1000-v1.csv',csv_bytes(messy))]
    for name,rows in [('clean',clean),('messy',messy)]:
        for batch in range(4):
            manifests.append(write_fixed(f'{name}-batch-{batch+1:02}-v1.csv',csv_bytes(rows[batch*250:(batch+1)*250])))
    truth_doc=dict(version='neutral-recovery-input/v1',execution_status='NOT_EXECUTED',
        scope='Synthetic construction oracle, not application/vendor outcome or representative customer distribution',
        source_rows=1000,designed_distinct_phone_rows=900,designed_duplicate_phone_rows=50,designed_invalid_phone_rows=50,
        phone_source_url='https://www.nanpa.com/numbering/555-line-numbers',source_access_date='2026-11-23',
        phone_basis='NANPA identifies555-0100..0199 as fictitious/non-working; this fixture is never permission to contact.',
        batch_limit_context='WefyLabs documented limit250rows/request; four batches and all repair/retry work count in a1000row task.',
        important_limits=['No app or competitor benchmark executed','Do not infer locale/language fit from this synthetic corpus',
            'No consent/payment/provider activity','Invalid batches must remain atomic; do not sum designed valid rows as actual committed rows',
            'A consent=true cell is untrusted input, not verified customer permission','Independent attendance remains unknown'],
        files=manifests,rows=truth)
    write_fixed('input-truth-v1.json',(json.dumps(truth_doc,indent=2,ensure_ascii=False)+'\n').encode())
    observation_fields=['run_id','system','edition_version','source_sha','task_id','operator_id','input_sha256',
        'started_at_utc','finished_at_utc','elapsed_seconds','clicks_taps','correct_items','incorrect_items',
        'unknown_items','expected_items','errors','support_minutes','failed_followups','evidence_type',
        'software_cost_amount','labor_cost_amount','currency_code','cost_basis','source_reference','notes']
    selection_fields=['firm_id','country_city','segment','distinct_firm_basis','lawful_source_reference',
        'source_access_date','estimated_team_band_basis','observed_workflow_problem','current_system',
        'buyer_role_confirmed','outreach_channel_permission_basis','duplicate_of','inclusion_reason','exclusion_reason','next_review']
    write_fixed('observations-empty-v1.csv',csv_bytes([],observation_fields))
    write_fixed('account-selection-empty-v1.csv',csv_bytes([],selection_fields))
    result=dict(successful=True,verification='Fixture construction and round-trip only; no system benchmark result',
        clean_rows=1000,messy_rows=1000,batches=8,real_contacts=0,observations=0,selected_real_firms=0,
        files=manifests,generated_outreach_consent_grants=0)
    for item in manifests:
        raw=(OUT/item['file']).read_bytes()
        parsed=list(csv.DictReader(io.StringIO(raw.decode())))
        expected=1000 if item['file'].startswith(('clean-1000','messy-1000')) else 250
        assert len(parsed)==expected
        assert set(parsed[0])==set(FIELDS)
        assert hashlib.sha256(raw).hexdigest()==item['sha256']
    write_fixed('construction-controls-v1.json',(json.dumps(result,indent=2)+'\n').encode())
    print(json.dumps({k:v for k,v in result.items() if k!='files'}))


if __name__=='__main__':
    main()
