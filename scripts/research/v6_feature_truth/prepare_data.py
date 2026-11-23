"""Prepare a conservative V6 feature inventory without executing application code.

Historical audit labels supply discovery candidates, not current implementation,
database behavior, UI wiring, provider acceptance or customer-value proof.
"""
import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'docs/launch/research'
AS_OF = '2026-11-23'
COMBINED = 'docs/launch/evidence/workforce-booking-source-complete-postgres.json'


def load_json(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


class SourceIndex:
    def __init__(self):
        self.trees = {}

    def tree(self, name):
        if name not in self.trees:
            path = (ROOT / name).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file() or path.suffix != '.py':
                return None
            try:
                self.trees[name] = ast.parse(path.read_text(encoding='utf-8-sig'))
            except (SyntaxError, UnicodeError):
                return None
        return self.trees[name]

    def symbol(self, name, symbol):
        tree = self.tree(name)
        if tree is None:
            return None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
                return node
        return None

    @staticmethod
    def module_file(module):
        return 'apps/api/' + module.replace('.', '/') + '.py'

    def references(self, name, node, depth=2, seen=None):
        """Bounded static references; these never assert a runtime dataflow."""
        seen = set() if seen is None else seen
        key = (name, getattr(node, 'lineno', 0))
        if key in seen:
            return set(), set()
        seen.add(key)
        tree = self.tree(name)
        imports = {}
        for item in ast.walk(tree):
            if isinstance(item, ast.ImportFrom) and item.module and item.module.startswith('app.'):
                for alias in item.names:
                    imports[alias.asname or alias.name] = (item.module, alias.name)
        used = {item.id for item in ast.walk(node) if isinstance(item, ast.Name)}
        models, providers = set(), set()
        for variable in used & imports.keys():
            module, symbol = imports[variable]
            path = self.module_file(module)
            target = self.symbol(path, symbol)
            if target is None:
                continue
            if module.startswith('app.models.') and isinstance(target, ast.ClassDef):
                table = next((item.value.value for item in target.body if isinstance(item, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == '__tablename__' for t in item.targets)
                    and isinstance(item.value, ast.Constant) and isinstance(item.value.value, str)), None)
                if table:
                    models.add(f'{path}:{target.lineno}::{symbol} (table {table}; static reference)')
            if any(word in module for word in ['provider', 'llm_router', 'ai_gateway', 'delivery_engine']):
                providers.add(f'{module}.{symbol} (static only; not live verified)')
        if depth <= 0:
            return models, providers
        bindings = {}
        for item in ast.walk(node):
            if isinstance(item, ast.Assign) and isinstance(item.value, ast.Call) and isinstance(item.value.func, ast.Name):
                for target in item.targets:
                    if isinstance(target, ast.Name) and item.value.func.id in imports:
                        bindings[target.id] = imports[item.value.func.id]
        for call in [item for item in ast.walk(node) if isinstance(item, ast.Call)]:
            target = None
            if isinstance(call.func, ast.Name) and call.func.id in imports:
                module, symbol = imports[call.func.id]
                path = self.module_file(module)
                candidate = self.symbol(path, symbol)
                if isinstance(candidate, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    target = candidate
            elif isinstance(call.func, ast.Attribute):
                binding = None
                if isinstance(call.func.value, ast.Name):
                    binding = bindings.get(call.func.value.id)
                elif isinstance(call.func.value, ast.Call) and isinstance(call.func.value.func, ast.Name):
                    binding = imports.get(call.func.value.func.id)
                if binding:
                    module, symbol = binding
                    path = self.module_file(module)
                    cls = self.symbol(path, symbol)
                    if isinstance(cls, ast.ClassDef):
                        target = next((item for item in cls.body if isinstance(item,
                            (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == call.func.attr), None)
            if target is not None:
                child_models, child_providers = self.references(path, target, depth-1, seen)
                models |= child_models
                providers |= child_providers
        return models, providers


# Twenty-nine V6 decisions beyond the 93 historical discovery labels.
# A missing symbol or file is exposed by validation, never silently invented.
EXTRAS = [
    ('Permissioned recovery cohort import','Recovery','Reconcile dormant contacts without granting outreach consent','apps/api/app/modules/follow_up/recovery_router.py','test_v6_import.py','FIX','P0'),
    ('Immutable reviewed action payload','Recovery','Approve the exact content, resource and policy before queueing','apps/api/app/modules/sales_action/approval_store.py','test_v6_approval.py','KEEP','P0'),
    ('Durable reviewed-send claim','Recovery','Reconcile uncertain handoff without duplicate dispatch','apps/api/app/modules/sales_action/action_executor.py','test_v6_send_fence.py','FIX','P0'),
    ('STOP at the worker handoff gap','Messaging','Suppress a contact who opts out after queue review','apps/api/app/modules/communication/contact_policy.py','test_v6_send_fence.py','FIX','P0'),
    ('Truthful partial erasure reporting','Privacy','See unresolved linked-record removal instead of false completion','apps/api/app/presentation/api/v1/compliance.py','test_v6_security.py','FIX','P0'),
    ('Purpose-bound buyer response link','Visits','Record one-use buyer self-report without asserting independent attendance','apps/api/app/modules/calendar/visit_evidence.py','test_v6_visit_evidence.py','KEEP','P0'),
    ('Append-only attendance corrections','Visits','Preserve contradiction and correction history','apps/api/app/modules/calendar/visit_evidence.py','test_v6_visit_evidence.py','KEEP','P0'),
    ('Honest recovery outcome denominators','Results','Separate simulation and unknown attendance from actual evidence','apps/api/app/modules/follow_up/recovery_router.py','test_v6_recovery_read_models.py','FIX','P0'),
    ('Idempotent metered aggregate export','Results','Recover the same permitted report without another artifact charge','apps/api/app/modules/follow_up/recovery_router.py','test_v6_export_budgets.py','KEEP','P0'),
    ('Atomic finite quota reservations','Billing','Hold capacity before a costly handoff and retain uncertain use','apps/api/app/modules/billing/services/entitlement_service.py','test_v6_quota_reservations.py','FIX','P0'),
    ('Scoped single model handoff','AI safety','Bind one SDK attempt to actor, request and finite currency capacity','apps/api/app/infrastructure/ai_gateway/model_budget.py','test_v6_model_budgets.py','FIX','P0'),
    ('Unknown model-cost reconciliation','Billing','Keep unverified charges visible rather than treating them as free','apps/api/app/infrastructure/ai_gateway/model_budget.py','test_v6_cost_evidence.py','BUILD','P0'),
    ('Unverified brochure observations','Inventory','Review exact source text without invented prices or unit facts','apps/api/app/modules/inventory/brochure_candidates.py','test_v6_brochure_truth.py','FIX','P0'),
    ('Bounded isolated PDF acceptance','Inventory','Parse a permitted document within an actual resource boundary','apps/api/app/modules/inventory/brochure_candidates.py','test_v6_brochure_truth.py','HIDE','P1'),
    ('Pinned currency minor-unit facts','Global','Use an explicit reference exponent instead of a guessed default','apps/api/app/core/domain/currency_reference.py','test_v6_fx_precision.py','KEEP','P0'),
    ('Recorded dated FX availability','Global','Reject stale or missing quote evidence without parity fallback','apps/api/app/modules/global_/currencies/exchange_rate_service.py','test_v6_fx_precision.py','FIX','P0'),
    ('Finite immutable money values','Global','Preserve exact finite money under deterministic arithmetic','apps/api/app/modules/billing/domain/money.py','test_v6_money_values.py','FIX','P0'),
    ('Actor-bound generic approvals','Governance','Prevent another member or resource from consuming an approval','apps/api/app/infrastructure/ai_gateway/action_auth.py','test_v6_action_authorization.py','FIX','P0'),
    ('Observed legacy action results','Governance','Distinguish no-op, queued, simulation and unknown outcomes','apps/api/app/modules/ai_agent/action_executor.py','test_v6_legacy_action_truth.py','FIX','P0'),
    ('Scoped expired-unit release','Inventory','Release only eligible expired holds and preserve commercial review','apps/api/app/modules/inventory/reservation_expiry.py','test_v6_reservation_expiry.py','FIX','P0'),
    ('Exact recorded stock-price summary','Inventory','Keep source currency and decimal values separate from verified quotes','apps/api/app/modules/inventory/snapshot_prices.py','test_v6_inventory_snapshot_money.py','FIX','P0'),
    ('Scoped BI stock counts','Results','Show current scoped counts without invented financial conversion','apps/api/app/services/tableau_bi_service.py','test_v6_bi_truth.py','FIX','P0'),
    ('Manual accessibility acceptance','UX','Complete keyboard, zoom and screen-reader tasks on four release screens','apps/web/src/app/dashboard/recovery/layout.tsx',None,'BUILD','P0'),
    ('Same-host restore fingerprints','Operations','Restore all local table counts and contents from an actual dump','scripts/launch/restore_drill.py',None,'FIX','P0'),
    ('Offsite abrupt-failure recovery','Operations','Recover independent storage and full workers after a non-graceful loss',None,None,'BUILD','P1'),
    ('Exact shipping runtime acceptance','Operations','Repeat the workflow on locked SDKs and the shipping Python runtime','apps/api/Dockerfile',None,'BUILD','P0'),
    ('Observed paid-pilot protocol','Business','Test repeated usage, willingness to pay and incremental attendance',None,None,'BUILD','P0'),
    ('Unavailable legacy workforce booking','Governance','Avoid a fabricated appointment or buyer confirmation from a legacy intent flag','apps/api/app/modules/ai_agent/workforce/specialists/appointment_assistant.py','test_v6_workforce_booking_truth.py','HIDE','P0'),
    ('Unavailable automatic enrichment','AI safety','Avoid fabricated budget classes, confidence or guessed converted lead prices','apps/api/app/modules/enrichment/service.py','test_v6_enrichment_admission.py','HIDE','P0'),
]

DOMAIN_HYPOTHESES = {
    'CRM': 'Hypothesis: reduce active review time per permitted lead by 20% versus the measured manual baseline. Baseline and uplift unknown.',
    'Ingestion': 'Target: reconcile 100% of input rows in a 100-row permitted fixture, with zero implicit consent grants. Customer time savings unmeasured.',
    'Identity': 'Target: zero wrong merges in 100 curated ambiguity cases and a reversible recorded decision. Actual customer error rate unknown.',
    'Inventory': 'Target: zero stale/foreign eligibility promotions in named negative cases. A recorded price is not a verified quote.',
    'Matching': 'Target: zero hard-constraint violations in 100 curated candidate cases. Relevance and customer adoption unmeasured.',
    'Messaging': 'Target: zero unapproved or opted-out contacts in named cases. Human review effort target under 2 minutes is an assumption.',
    'Calendar': 'Hypothesis: improve independently verified attended visits per 100 eligible leads by 5 percentage points versus holdout. Unproven.',
    'Visits': 'Hypothesis: improve independently verified attended visits per 100 eligible leads by 5 percentage points versus holdout. Unproven.',
    'Recovery': 'Hypothesis: reduce active operator review time per eligible dormant lead by 20%. No customer baseline, payment or uplift verified.',
    'Results': 'Target: 100% of displayed outcome denominators trace to the selected cohort and evidence type. No causal revenue claim.',
    'Billing': 'Target: zero admitted costly handoffs without finite scoped holds in named paths. Actual tariffs, support cost and margin unknown.',
    'Security': 'Target: zero foreign record disclosures in named tenant/role cases. This is not complete API coverage or certification.',
    'Privacy': 'Target: zero false complete-erasure claims. Legal sufficiency and all linked provider outcomes remain unknown.',
    'Governance': 'Target: 100% of named state-changing proposals require exact current approval. Wider resource/durable handoff coverage remains open.',
    'Operations': 'Candidate pilot target: RPO 24 hours and RTO 60 minutes. Assumptions, not measured offsite recovery or an SLA.',
    'Global': 'Target: zero guessed currency/FX defaults in selected paths. Country activation, tax and legal acceptance remain unverified.',
    'AI safety': 'Target: one admitted SDK attempt and zero automatic repeat after uncertain submission. No live vendor cost or accuracy proof.',
    'Business': 'Hypothesis: one permitted buyer agrees a bounded paid pilot and renews after measured use. No buyer, payment or renewal verified.',
    'UX': 'Target: complete all four release-screen tasks using keyboard and screen reader at 200% zoom. Manual acceptance is unfinished.',
}

COMPARABLE_SOURCES = {
    'CRM': ['COMP-01', 'COMP-02', 'COMP-03'],
    'Ingestion': ['COMP-02', 'COMP-28'],
    'Inventory': ['COMP-01', 'COMP-04'],
    'Calendar': ['COMP-06', 'COMP-09'],
    'Messaging': ['COMP-21', 'COMP-22', 'COMP-23'],
    'Followup': ['COMP-06', 'COMP-19'],
    'Recovery': ['COMP-06', 'COMP-19', 'COMP-30'],
    'Results': ['COMP-02', 'COMP-18', 'COMP-30'],
    'Autonomy': ['COMP-19', 'COMP-28', 'COMP-29'],
}

EXTRA_DEPENDENCIES = [
    'Import reversal and realistic-size stress; original source authority and explicit outreach consent.',
    'Complete resource/assignment coverage and accountable human review in the actual operator UI.',
    'All caller crash/rollback boundaries and real worker recovery before live activation.',
    'Remaining legacy sends/notifications and selected-country contact policy.',
    'Erasure of all linked local/provider records, retention/dispute holds and legal acceptance.',
    'Forwarded-link and buyer-identity limits; independent attendance evidence outside self-report.',
    'Accountable correction review and actual independent evidence before verified attendance.',
    'Real customer cohorts/holdouts and independently evidenced outcomes before causal claims.',
    'Other export callers, operation-reconciliation UI and current complete browser/backend.',
    'All paid/HTTP/provider caller coverage, actual tariffs and operator reservation reconciliation.',
    'Locked SDK/runtime acceptance, account policy, output/reconciliation UI and all model callers.',
    'Actual vendor charge evidence and an accountable reconciliation workflow/UI.',
    'Document source rights, isolated PDF parser and field-level reviewed save.',
    'CPU/memory/deadline-isolated real PDF parsing and review UI; current endpoint is unavailable.',
    'Dated historical reference coverage and an integrity-checked update/review process.',
    'Actual quote/account permissions, inverse precision and source reconciliation.',
    'All callers/persistence policy and the open scalar-zero equality/hash invariant.',
    'Durable pre-transport claims, full resource ownership and approval issuance UI.',
    'Durable caller crash/rollback and provider budgets; do not activate unsafe legacy transport.',
    'Scheduled scoped worker/actual queue lifecycle, operator review UI and commercial compensation.',
    'Original unit currency defaults, price provenance/rights/expiry and historical cache remediation.',
    'Wider stale/cross-tab behavior, app-wide metrics audit and manual accessibility.',
    'Keyboard, screen reader, 200% zoom, valid guest forms and representative actual devices.',
    'Offsite/non-graceful storage and API/full-worker-on-restored-clone recovery.',
    'A separately authorized offsite target and executed abrupt-failure/full-worker recovery.',
    'Clean clone on shipping Python3.11 and exact locked SDKs, with operational setup/CI checks.',
    'Reachable buyer and city, lawful data/source permissions, approved pilot contact and measured payment/renewal.',
    'Reviewed actor-bound authorization, exact date/resource scope and actual simulation/provider/buyer-response evidence before any legacy reactivation.',
    'Reviewed source rights and grounded field provenance, bounded provider admission and explicit unknowns before enrichment reactivation.',
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = SourceIndex()
    mounted = load_json('docs/launch/evidence/mounted-route-inventory.json')
    proof = load_json(COMBINED)
    if not proof.get('successful') or proof['tests_run'] != 415 or mounted['source_sha256'] != proof['source_sha256']:
        raise RuntimeError('Current matching source/test inventory is required')
    prior = load_json('docs/launch/research/historical_discovery.json')['features']
    features = []
    for row in prior:
        refs = re.findall(r'(apps/api/[^;:\s]+\.py):\d+::([\w.]+)', row['source_evidence'])
        found = [(path, symbol, index.symbol(path, symbol.split('.')[-1])) for path, symbol in refs]
        found = [(path, symbol, node) for path, symbol, node in found if node is not None]
        path, symbol, node = found[0] if found else (None, None, None)
        models, providers = index.references(path, node) if node else (set(), set())
        endpoint = path.removeprefix('apps/api/').removesuffix('.py').replace('/', '.') + '.' + symbol if path else None
        routes = [f"{route['method']} {route['path']}" for route in mounted['routes'] if route['endpoint'] == endpoint]
        domain = row['Domain']
        action = 'FIX' if domain in {'CRM','Ingestion','Identity','Inventory','Matching','Messaging','Followup','Autonomy','Calendar','Security','Onboarding','Observability'} else 'DEFER'
        if row['id'] in {'FEATURE-064','FEATURE-065','FEATURE-066','FEATURE-067','FEATURE-068','FEATURE-069','FEATURE-070','FEATURE-071','FEATURE-072','FEATURE-078','FEATURE-079'}:
            action = 'DEFER'
        features.append(dict(id=row['id'], name=row['Feature'], domain=domain, job=row['User job'],
            state='SOURCE_OBSERVED' if found else 'UNKNOWN', action=action,
            stage='REVIEW_FOR_PILOT' if action == 'FIX' else 'LATER',
            scope='Historical discovery label re-located in current source. Runtime behavior and full UI/provider linkage are not proved by symbol presence.',
            code=f'{path}:{node.lineno}::{symbol}' if node else 'No current matching symbol verified',
            api='; '.join(routes) or 'No exact mounted endpoint binding verified for the historical symbol',
            ui='Prior UI candidates not promoted to current workflow evidence',
            db='; '.join(sorted(models)) or 'No bounded static ORM reference resolved; runtime binding unknown',
            worker='No feature-specific worker handoff verified',
            provider='; '.join(sorted(providers)) or 'Downstream provider linkage unknown; no live acceptance verified',
            test='No per-feature current runtime proof assigned; prior candidate test imports are not treated as coverage',
            test_kind='UNASSIGNED', acceptance=row['Acceptance test'],
            hypothesis=DOMAIN_HYPOTHESES.get(domain, 'Target: zero unauthorized effects in named negative cases. Repeated user value and measured adoption remain unknown.'),
            effort_low=1 if action == 'FIX' else 0.5, effort_high=5 if action == 'FIX' else 2,
            effort_basis='Engineering triage estimate for remaining scoped review only. Assumption; excludes external waiting and is not a delivery commitment.',
            maintenance='UNKNOWN: no feature-specific measured usage, support or account cost',
            security='Current member/resource scope, source rights, consent where applicable, bounded spend and truthful failure state',
            competitor='Feature-level competitor behavior not independently tested; see current publisher observations and limits',
            observed=AS_OF, review='', next='Trace actual data/worker/UI path and acceptance before enabling for the first pilot',
            provenance='Discovery: docs/audit/v5/feature_truth_matrix.csv (2026-11-07). Current symbol/route presence: mounted-route-inventory.json (2026-11-23).'))
    for offset, (name,domain,job,code,test,action,priority) in enumerate(EXTRAS,94):
        path = ROOT/code if code else None
        exists = bool(path and path.is_file())
        test_path = f'tests/audit/{test}' if test else None
        if test_path and not (ROOT/test_path).is_file():
            raise RuntimeError('Named V6 test source is missing: '+test_path)
        ref = code if exists else 'Missing local implementation or required independent proof'
        special = offset in {107,116,118,119,120}
        state = 'UNAVAILABLE' if offset in {107,121,122} else 'MISSING_PROOF' if special else 'PARTIAL'
        features.append(dict(id=f'FEATURE-{offset:03}',name=name,domain=domain,job=job,state=state,action=action,
            stage=priority,scope='Named local scoped proof only. Required broader contracts, real customers and external outcomes remain open.',
            code=ref,api='See canonical route inventory; source/reference is not universal path acceptance',
            ui='Four Recovery routes have prior synthetic browser proof; no current full-app browser acceptance',
            db='Named V6 fixture uses actual migrated PostgreSQL where stated; pure money/reference cases are unit checks',
            worker='Canonical current worker only where named in the proof; no new live/automatic worker claim',
            provider='No live account accepted. SDK/transport doubles or explicitly local simulation where named.',
            test=(test_path+'; '+COMBINED+' (415 tests, 0 skips, scope is not additive)') if test else 'Required proof not completed; see launch quality gates',
            test_kind='UNIT_ONLY' if offset == 110 else 'SCOPED_LOCAL' if test and not special else 'MISSING_OR_UNAVAILABLE',
            acceptance='Positive and negative real-scope cases preserve exact inputs, reject unauthorized effects and show an honest recoverable outcome. Complete the next dependency before activation.',
            hypothesis=DOMAIN_HYPOTHESES.get(domain,'Customer value and cost are unknown until a bounded measured pilot.'),
            effort_low=0.5 if action=='HIDE' else 2,effort_high=1 if action=='HIDE' else 10,
            effort_basis='Remaining engineering validation/repair estimate, not recorded effort. Assumption; excludes external credentials, permissions, legal review and buyer waiting.',
            maintenance='UNKNOWN: measure support, infrastructure and actual provider/account usage in the pilot',
            security='Selected workspace and current role; immutable review; explicit evidence; finite budget; source/legal rights before live use',
            competitor='No superiority/uniqueness claim. Comparable publisher claims are separate from tested operating behavior.',
            observed=AS_OF,review='',next=EXTRA_DEPENDENCIES[offset-94],
            provenance='Current repo source and '+COMBINED+'; prior browser proofs retain their own source/date.'))
        if offset == 117:
            restore = load_json('docs/launch/evidence/restore-drill.json')
            if not restore.get('successful') or restore.get('table_count') != 414:
                raise RuntimeError('The named same-host restore proof is unavailable')
            features[-1].update(test='docs/launch/evidence/restore-drill.json (414 tables; '+restore['run_at_utc']+')',
                test_kind='PRIOR_EXECUTED_LOCAL', scope='Executed same-host dump/restore fingerprints at the recorded source/date. Not an offsite or current worker-recovery proof.')
        if offset == 119:
            features[-1]['hypothesis'] = 'Target: complete all four release workflows on the exact shipping runtime and locked SDKs. No shipping acceptance claimed.'
        if offset in {116,118,119,120}:
            features[-1].update(ui='Required feature-specific acceptance is missing; prior local browser/axe checks do not close it',
                db='No current feature-specific database or customer-environment acceptance proof',
                worker='Required worker/process/customer-operating proof remains missing',
                provider='No external provider/customer/hosting acceptance proof')
        if offset == 107:
            features[-1].update(db='Unavailable PDF path; no document/price/unit write is claimed',
                worker='Bounded isolated PDF worker/parser is not implemented',
                provider='No PDF provider attempt or live document acceptance')
        if offset in {121,122}:
            features[-1]['acceptance'] = ('Actual unavailable contract rejects legacy writes; no provider attempt or domain-row mutation. '
                'Keep explicit unknowns and require the next dependency before any reactivation.')
            features[-1].update(ui='Legacy capability unavailable; no current feature-specific browser acceptance',
                db='Actual PG negative checks preserve meeting/hold or enrichment/profile row counts; no domain write claimed',
                worker='No dispatch in the unavailable adapter; wider legacy callers remain under review',
                provider='No provider attempted in these unavailable paths; no other-caller or account acceptance claim')
    if len(features) != 122 or len({row['id'] for row in features}) != 122:
        raise RuntimeError('Expected 122 distinct feature decisions')
    market = load_json('docs/launch/research/market_sources.json')
    ids = {row['id'] for row in market['competitors']}
    for row in features:
        related = COMPARABLE_SOURCES.get(row['domain'])
        if related:
            if not set(related).issubset(ids):
                raise RuntimeError('A comparable source ID is missing')
            row['competitor'] = ('Related publisher category/scope: '+', '.join(related)+
                ' (Competitors tab, primary URLs/access dates). Exact feature behavior/parity and superiority remain UNKNOWN; no comparative trial.')
    record={'as_of':AS_OF,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'source_sha256':proof['source_sha256'],'scope':'Local symbol references and explicitly named scoped tests; not customer/provider/launch proof',
        'feature_count':len(features),'features':features}
    encoded=json.dumps(record,indent=2,ensure_ascii=False)+'\n'
    (OUT/'feature_catalog.json').write_text(encoded,encoding='utf-8')
    controls={'feature_count':len(features),'unique_ids':len({row['id'] for row in features}),
        'static_relocated_features':sum(row['state']=='SOURCE_OBSERVED' for row in features),
        'unresolved_legacy_features':sum(row['state']=='UNKNOWN' for row in features),
        'record_sha256':hashlib.sha256(encoded.encode()).hexdigest(),
        'record_hash_basis':'UTF-8 text with LF newlines; Windows CRLF transport is normalized',
        'limits':['No heuristic import list is runtime coverage.','No prior vendor price or market-size value is refreshed by this script.']}
    (OUT/'feature_catalog_controls.json').write_text(json.dumps(controls,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(controls))


if __name__ == '__main__':
    main()
