"""Reproducible audit artifact helpers; never modifies application code."""
import csv
import json
import re
from pathlib import Path

from v5_ledger import finish

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'docs/audit/v5'
DATE = '2026-11-07'


def write(name, text):
    if name.endswith('.md'):
        text = readable_prose(text)
    (OUT / name).write_text(text.strip() + '\n', encoding='utf-8')


def readable_prose(text):
    """Space compact report prose while preserving code and link destinations."""
    replacements = {
        'A–AFblueprint': 'A–AF blueprint', 'A–AFreport': 'A–AF report', 'countrycodes': 'country codes',
        'competitoroffers': 'competitor offers', 'syntheticAIcases': 'synthetic AI cases',
        'synthetic_AI_cases': 'synthetic_AI_cases', 'actualTAM': 'actual TAM',
        'Fullmasterobjective': 'Full master objective', 'Fullmaster': 'Full master',
        'workingcapital': 'working capital', 'Firstcontact': 'First contact',
        'readableCSV': 'readable CSV', 'PermissionedCSV': 'Permissioned CSV',
        'approvedWhatsApp': 'approved WhatsApp', 'currentCRM': 'current CRM',
        'readinessRED': 'readiness RED', 'pipelinevalue': 'pipeline value',
        'rawAED': 'raw AED', 'all-pathSTOP': 'all-path STOP',
        'no-rejectedfallback': 'no rejected-candidate fallback',
        'price-bookownership': 'price-book ownership', 'tenantcomparison': 'tenant comparison',
        'truthfulsecurity': 'truthful security', 'honesterasure': 'honest erasure',
        'unknownFX': 'unknown FX', 'FXerrorfailclosed': 'FX error fail closed',
        'realcurrencyprovenance': 'real currency provenance',
        'removeunsupportedconfidence': 'remove unsupported confidence',
        'applicationfix': 'application fix', 'GitHub-readyissues': 'GitHub-ready issues',
        'founderanswers': 'founder answers', 'Sixdetailedquestions': 'Six detailed questions',
        'Evidenceindex': 'Evidence index', 'eventvariants': 'event variants',
        'strict21event': 'strict 21-event', 'qualifiedwritten': 'qualified written',
        'actualrenewals': 'actual renewals', 'countryprofiles': 'country profiles',
        'paiddeposits': 'paid deposits', 'actual paidrenewals': 'actual paid renewals',
        'sourcerights': 'source rights', 'supportgates': 'support gates',
        'livelock': 'live lock', 'month7bear': 'month 7 bear',
        'month8base': 'month 8 base', 'typed21event': 'typed 21-event',
        'leadrecords': 'lead records', 'fewerthan2': 'fewer than 2',
        'tasktest': 'task test', 'zero unsafe': 'zero unsafe',
        'aftersetup': 'after setup', 'sixmonths': 'six months', 'primarymeasure': 'primary measure',
        'fieldjoins': 'field joins', 'namedbattlecards': 'named battlecards',
        'modelruns': 'model runs', 'topissues': 'top issues',
        'eligibleleads': 'eligible leads', 'daypilot': 'day pilot',
        'scopedrows': 'scoped rows', 'full-greenquality': 'full-green quality',
        'codefit': 'code fit', 'generationstested': 'generations tested',
        'developer/CP': 'developer/CP', 'IRN': 'IRN',
        'collectionerror': 'collection error', 'decision-grade': 'decision-grade',
        'FullA–AF': 'Full A–AF', 'pilotINR': 'pilot INR',
        'STOPproof': 'STOP proof', 'inclaliases': 'including aliases', 'docsHEAD': 'docs HEAD',
        'onehead': 'one head', 'twohead': 'two heads', 'ResearchZIP': 'research ZIP',
        'PAIDTO': 'PAID TO', 'READYTO': 'READY TO', 'TO PILOT': 'TO PILOT',
        'country/channel/action': 'country/channel/action', 'permarket': 'per market',
        'sourceledger': 'source ledger', 'Sourceledger': 'Source ledger',
        'primarydata': 'primary data', 'stateprivacy': 'state privacy',
        'FairHousing': 'Fair Housing', 'actualpaid': 'actual paid',
        'sourceowned': 'source owned', 'countrycost': 'country cost',
        'no3renewals': 'no 3 renewals', 'proofpoint': 'proof point',
        'fullmasterobjective': 'full master objective', 'stageartifacts': 'stage artifacts',
    }
    protected = re.compile(r'(```[\s\S]*?```|`[^`\n]+`|\]\([^)]*\)|\b[a-f0-9]{40}\b)')
    pieces = protected.split(text)
    suffixes = r'(?:failed|passed|skipped|collectionerror|supplemental|frontend|backend|specs|registered|model|Celery|queues|beat|revisions|static|source|focused|country|competitor|opportunities|synthetic|event|hypotheses|actual|named|new|prioritized|secondary|days|day|months|month|weeks|week|hours|hour|minutes|minute|users|user|eligible|dimension|battlecards|offers|reports|concepts|rows|variants|engineers|tasks|capabilities|independent|observation|questions|answers|markets|demands|account|countrycodes|countryprofiles|leads|agent|agents|coordinators|support|leadrecords|matchedtasks|correct|unsafe|deposits|renewals|years|year|calendar|callbacks|firm|head|bases|EOL|h|fixed|screen|screens|minute|revocation|point|role|event|agent|geography|productiveh)'
    for i in range(0, len(pieces), 2):
        part = pieces[i]
        part = re.sub(r'\bISSUE(?=\d{3})', 'ISSUE-', part)
        part = re.sub(r'\bREPORT(?=\d{2})', 'REPORT-', part)
        part = re.sub(r'\b(Stage|Top|top|month|INR|USD|AED|EUR|SGD|CAD|NZD|GBP|AU|Q|PRD)(?=\d)', r'\1 ', part)
        part = re.sub(r'(?<=\d)(?='+suffixes+r'\b)', ' ', part)
        part = re.sub(r'\b([A-Za-z]{3,})(\d+)', r'\1 \2', part)
        part = re.sub(r'\b(\d+)([A-Za-z]{2,})', r'\1 \2', part)
        part = re.sub(r'\ba(?=\d)', 'a ', part)
        part = re.sub(r'(\d)(January|February|March|April|May|June|July|August|September|October|November|December)(\d)', r'\1 \2 \3', part)
        part = re.sub(r',(?=[A-Za-z])', ', ', part)
        part = re.sub(r'(?<=[A-Za-z])\.(?=\d)', '. ', part)
        for compact, expanded in replacements.items():
            part = part.replace(compact, expanded)
        part = re.sub(r'\b([A-Za-z]{3,})(\d+)', r'\1 \2', part)
        part = re.sub(r'(?<=%)(?=[A-Za-z])', ' ', part)
        part = re.sub(r'(?<=[A-Za-z]),(?=[A-Za-z0-9])', ', ', part)
        part = re.sub(r'([;:])(?=[A-Za-z0-9])', r'\1 ', part)
        pieces[i] = part
    return ''.join(pieces)


def table(name, rows):
    if not rows:
        raise ValueError('Refuse empty data table')
    with (OUT / name).open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def report(stage, name, text, limits):
    # Sequential stage creation: missing predecessor cannot silently become complete.
    ledger = json.loads((OUT / 'progress.json').read_text(encoding='utf-8'))
    if stage > 0 and str(stage - 1) not in ledger:
        raise ValueError(f'Stage {stage - 1} is not recorded')
    write(name, text)
    finish(stage, 'docs/audit/v5/' + name, limitations=limits)

