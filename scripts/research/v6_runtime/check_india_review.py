"""Validate a dated source register and calendar scenarios, never legal readiness."""
import calendar
import hashlib
import json
from datetime import date,datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[3]
SOURCE=ROOT/'docs/launch/research/india_pilot_requirements_20261124.json'
CACHE=ROOT/'outputs/wefylabs-v6-20261124-india/source-cache'
OUT=ROOT/'docs/launch/evidence/india-source-review-20261124.json'
HOSTS={'www.meity.gov.in','www.pib.gov.in','www.trai.gov.in','www.maharera.maharashtra.gov.in'}


def add_months(value,months):
    absolute=value.year*12+value.month-1+months
    year,month=absolute//12,absolute%12+1
    return date(year,month,min(value.day,calendar.monthrange(year,month)[1]))


def relation(as_of,candidates,months):
    dates=[add_months(value,months) for value in candidates]
    passed=[as_of>=value for value in dates]
    label=('ELAPSED_UNDER_ALL_STORED_DATE_BASES' if all(passed) else
        'FUTURE_UNDER_ALL_STORED_DATE_BASES' if not any(passed) else 'BOUNDARY_DATE_REVIEW_REQUIRED')
    return {'planning_dates':[value.isoformat() for value in dates],'calendar_relation':label}


def main():
    raw=SOURCE.read_bytes();data=json.loads(raw);as_of=date.fromisoformat(data['as_of'])
    assert data['version']=='india-pilot-source-review/v1' and data['country']=='IN'
    assert data['decision_grade'] is False and data['activation_authorized'] is False
    assert data['launch_status']=='BLOCKED' and data['eligible_firms_verified']==0 and data['validated_wtp'] is None
    ids=[row['id'] for row in data['sources']];assert len(ids)==len(set(ids))==11
    cache_checks=[]
    for row in data['sources']:
        url=urlsplit(row['url']);assert url.scheme=='https' and url.hostname in HOSTS and not url.username
        assert date.fromisoformat(row['access_date'])<=as_of
        assert row['observation'] and row['limit']
        for key in ['source_publication_date','data_as_of']:
            if row.get(key):assert date.fromisoformat(row[key])<=as_of
        if row.get('cache_file'):
            name=row['cache_file'];assert Path(name).name==name
            content=(CACHE/name).read_bytes()
            assert content.startswith(b'%PDF') and len(content)<=12*1024*1024
            assert hashlib.sha256(content).hexdigest()==row['sha256']
            assert row['reviewed_pdf_pages'] and all(type(n) is int and n>0 for n in row['reviewed_pdf_pages'])
            cache_checks.append({'source_id':row['id'],'sha256':row['sha256'],'bytes':len(content),
                'visually_reviewed_pdf_pages':row['reviewed_pdf_pages']})
    requirements=data['requirements'];assert len(requirements)==12
    assert len({row['id'] for row in requirements})==12
    for row in requirements:
        assert row['status']=='OPEN' and row['acceptance_evidence'] is None
        assert row['owner_role_needed'] and all(source_id in ids for source_id in row['source_ids'])
    analysis=data['dpdp_date_analysis']
    candidates=[date.fromisoformat(value) for value in analysis['planning_publication_date_candidates']]
    assert candidates==[date(2025,11,13),date(2025,11,14)]
    # Calendar boundary controls: publication ambiguity cannot silently choose
    # an earlier compliance day or become an execution permission.
    assert add_months(date(2024,8,31),6)==date(2025,2,28)
    assert relation(date(2027,5,13),candidates,18)['calendar_relation']=='BOUNDARY_DATE_REVIEW_REQUIRED'
    assert relation(date(2027,5,12),candidates,18)['calendar_relation']=='FUTURE_UNDER_ALL_STORED_DATE_BASES'
    assert relation(date(2027,5,14),candidates,18)['calendar_relation']=='ELAPSED_UNDER_ALL_STORED_DATE_BASES'
    scenarios=[]
    for cohort in analysis['cohorts']:
        assert cohort['months_after_publication'] in {0,12,18}
        scenarios.append(dict(cohort,**relation(as_of,candidates,cohort['months_after_publication'])))
    assert [row['calendar_relation'] for row in scenarios]==[
        'ELAPSED_UNDER_ALL_STORED_DATE_BASES','ELAPSED_UNDER_ALL_STORED_DATE_BASES','FUTURE_UNDER_ALL_STORED_DATE_BASES']
    result={'successful':True,'verification_scope':'Source-register structure, cached PDF hashes and calendar arithmetic only',
        'as_of':data['as_of'],'checked_at_utc':datetime.now(timezone.utc).isoformat(),
        'register_sha256':hashlib.sha256(raw).hexdigest(),'harness_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'primary_sources':len(ids),'cached_pdf_hashes_verified':cache_checks,'open_requirements':len(requirements),
        'calendar_scenarios':scenarios,'decision_grade':False,'activation_authorized':False,'launch_status':'BLOCKED',
        'evidence_limits':['Calendar arithmetic does not determine legal commencement, current amendments or entity-specific applicability.',
            'Source observations do not establish eligible firms, source/contact/provider/merchant rights, WTP or engineering acceptance.',
            'No production policy, country activation, account, contact, payment, legal certification or deployment is changed.']}
    if OUT.exists():raise RuntimeError('Preserve existing review proof; use a separately versioned register/harness for later changes')
    OUT.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ['successful','primary_sources','open_requirements','decision_grade','launch_status']}))


if __name__=='__main__':main()
