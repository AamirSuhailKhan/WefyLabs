"""Global screening and research design; no fabricated market valuation."""
import json
import random

from v5_global_data import profiles
from v5_reports import DATE, OUT, report, table, write


def stage15():
    raw = json.loads((OUT / 'un_m49_parsed.json').read_text(encoding='utf-8'))
    directory = {}
    selected = {r['iso']: r for r in profiles()}
    for r in raw:
        if r[10] in directory:
            continue  # English table precedes five translated copies.
        directory[r[10]] = {'country_iso': r[10], 'country': r[8], 'region': r[3],
                            'iso_alpha3': r[11], 'source_url': 'https://unstats.un.org/unsd/methodology/m49/overview/',
                            'access_date': DATE, 'coverage': 'DEEP_DIVE' if r[10] in selected else 'INSUFFICIENT_DATA',
                            'depth_limit': 'Research profile, NOT launch-grade diligence' if r[10] in selected else 'No country-specific buyer/firm research',
                            'practical_market_access': 'UNKNOWN'}
    # UN statistical table is 248 entries. Explicit ISO supplement, no geopolitical inference.
    directory['TW'] = {'country_iso': 'TW', 'country': 'Taiwan (ISO code supplement)', 'region': 'Asia',
                       'iso_alpha3': 'TWN', 'source_url': 'https://www.fisheries.noaa.gov/s3/2026-04/part-7-certification-4.10.26.pdf',
                       'access_date': DATE, 'coverage': 'INSUFFICIENT_DATA',
                       'depth_limit': 'ISO OBP dynamic page did not render; NOAA primary document explicitly references ISO TW; current full ISO export unverified',
                       'practical_market_access': 'UNKNOWN'}
    if len(directory) != 249:
        raise ValueError(f'Directory reconciliation changed: {len(directory)}')
    table('country_directory.csv', sorted(directory.values(), key=lambda r: r['country_iso']))
    atlas, sections = [], []
    for r in profiles():
        base = directory[r['iso']]
        atlas.append({'country_iso': r['iso'], 'country': base['country'], 'region': base['region'],
                      'evidence_date': DATE, 'year': '2026 snapshot; source reference periods differ',
                      'addressable_firm_count': 'UNKNOWN', 'count_basis': r['observation'],
                      'confidence': 'LOW for addressability; source-scoped official observation',
                      'verified_industry_software_market': 'UNKNOWN', 'currency': r['currency'],
                      'software_market_scope': 'No verified country-specific CRM revenue series', 'source_url': r['url'],
                      'lead_source_ecosystem': 'Permissioned CRM/CSV first; portal rights unverified; see connector_matrix.csv',
                      'payment_routes': 'Merchant entity eligibility and tax review required; Stage25',
                      'primary_languages': r['languages'] + ' (localization proposal)',
                      'privacy_risk': 'COUNSEL REVIEW REQUIRED', 'telemarketing_risk': 'NO SEND pending applicable policy',
                      'portal_access_risk': 'UNKNOWN commercial rights', 'market_access_score': 'NOT SCORED: buyer reach/WTP unknown',
                      'data_gaps': 'Active deduplicated eligible firms; lead volume; software invoices; renewal; rights; tax; support; deal/segment mix',
                      'research_priority': 'P1 discovery' if r['iso'] == 'IN' else 'P2 comparison; no expansion approval'})
        sections.append(f"## {r['iso']} — {base['country']}\n\nPUBLIC_SOURCE observation: {r['observation']}. [Primary source]({r['url']}); accessed {DATE}.\n\nWorkflow hypothesis: {r['workflow']}. Proposed currency/localization: {r['currency']}; {r['languages']}. These labels do not establish consumer language/channel prevalence.\n\n**Decision record:** actual annual lead-generating firms, developers versus resale/rental shares, software budgets, lead/visit volumes, typical collected brokerage, portal penetration, channel mix, CRM adoption, licenses by purchasing entity and tax treatment remain UNKNOWN. Transaction values, when available, are context only. Registered individuals, active firms, teams/locations and budget owners remain distinct.\n\n**Next primary data:** reconcile regulator/business-register entity IDs and branch/license overlap; permissioned interviews with 20 budget owners, 5 workflow observations, 3 paid offers, 2 renewal decisions. Obtain exact portal/provider contract and country/subdivision legal review. Purchase-cycle/support friction UNKNOWN. Local formats must use locale, IANA timezone/DST and currency metadata; no assumed universal day/month convention. **Gate:** screened research candidate only; no decision-grade addressable count or launch recommendation.")
    table('country_market_atlas.csv', atlas)
    write('country_research_profiles.md', '\n\n'.join(sections))
    write('global_heatmap_spec.json', json.dumps({'status': 'SPECIFICATION_ONLY', 'join_key': 'ISO alpha2',
          'coverage_field': 'country_directory.coverage', 'value_field': None,
          'unknown_color': '#9ca3af', 'rule': 'No opportunity/market-size colors until comparable denominators, rights and WTP exist; coverage is not market attractiveness'}, indent=2))
    report(15, '15_global_market_atlas.md', '''# Worldwide coverage, limited market depth

**Nateeja:** 249 country/territory codes ka directory aur 25 focused research profiles banaye gaye. Yeh 25 launch-grade market studies nahin hain: reliable eligible-firm counts aur WTP abhi missing hain. Global CRM TAM ka credible numeric total abhi NOT ESTIMABLE hai.

[Country directory](country_directory.csv), [atlas](country_market_atlas.csv), [25 research profiles](country_research_profiles.md), [heat-map specification](global_heatmap_spec.json). Directory uses the [UN M49 table](https://unstats.un.org/unsd/methodology/m49/overview/) (248 unique alpha2 codes, six language copies deduplicated), plus TW explicitly documented by [NOAA's 2026 ISO-code instruction](https://www.fisheries.noaa.gov/s3/2026-04/part-7-certification-4.10.26.pdf). [ISO's maintenance explanation](https://www.iso.org/iso-3166-country-codes.html) read; dynamic OBP full export could not be independently extracted. Thus 249-code reconciliation is useful but not a certified current licensed ISO dataset. Accessed 7 November 2026.

Singapore is the clearest published agency/individual distinction in this sample: [CEA](https://www.cea.gov.sg/about-cea/newsroom-publications/industry-statistics/) records 997 agencies versus 36,816 individuals, with 55 agencies in the 11–50 bands on 1 January 2026. This does not establish 55 budget-qualified buyers. India's [MoHUA dashboard](https://dashboard.mohua.gov.in/) displays 112,712 RERA agent registrations, without an agency-only denominator or clear snapshot reference date. NAR's [firm profile](https://www.nar.realtor/research-and-statistics/research-reports/profile-of-real-estate-firms) describes more than 300,000 US firms; the wedge-fit share remains unknown.

Dubai conflict: official [H1 2025 release](https://www.mediaoffice.ae/en/news/2025/july/26-07/brokers-cement-their-role-in-dubai-real-estate-market-contributing-to-over-42000-transactions) reports 1,223 offices; the year-end release saved in atlas_asia.txt reports 9,785. Definitions/activity/reference-period reconciliation is mandatory; never average them or call either a UAE national paying-market count. Netherlands parliamentary research explicitly warns that registry-derived totals include other professions/inactive entries; no numeric denominator is adopted.

No comparable country-specific real-estate CRM revenue series was verified. Property transactions, commission pools, rental/property-operator industry revenue and software spend are different quantities. Never add regional market estimates to country totals or mix stocks and annual flows. No private market report was purchased; no invented report estimates fill the gaps.

Top research priorities: IN for current INR/CP code fit; SG for clearer agency denominator; AE for adjacent unit/off-plan hypothesis, subject to count/permit/right conflicts. These are evidence-collection priorities, not global market winners. Bottom of near-term rollout priority: countries without founder access, support language, rights and policy review (all other entries presently unknown). No evidence supports calling any country commercially worst. Geography ranking uncertainty dominates any colorful map.
''', ['25 profiles remain incomplete; no claim of 20 decision-grade studies', 'Full ISO OBP export and active eligible-firm counts not verified'])


def stage16():
    model, wtp = [], []
    for p in profiles():
        for scenario, fit, arpa in [('bear', .1, 1800), ('base', .25, 3600), ('bull', .5, 6000)]:
            model.append({'country_iso': p['iso'], 'scenario': scenario, 'active_firms': 'UNKNOWN',
                          'eligible_firm_formula': 'active_firms * size_fit * lead_volume_fit * budget_fit * contactability_fit * integration_fit',
                          'annual_TAM': 'NOT ESTIMABLE', 'SAM': 'NOT ESTIMABLE', 'SOM_36m': 'NOT ESTIMABLE',
                          'currency': p['currency'], 'achievable_ARPA': 'UNKNOWN', 'source_url': p['url'], 'source_access_date': DATE,
                          'assumption_note': 'No verified active deduplicated denominator and WefyLabs WTP; scenario labels do not create numeric estimates'})
            if p['iso'] == 'SG':
                # Arithmetic demonstration, explicitly separate from actual TAM columns.
                demo = 55 * .6 * .4 * .7 * fit
                model[-1]['assumption_note'] = f'HYPOTHETICAL SG11–50 only: 55 registered agencies * lead_fit .6 * budget_fit .4 * contactability .7 * integration {fit} = {demo:.3f} equivalent firms; * ASSUMED annual SGD{arpa} = SGD{demo*arpa:.2f}; not observed TAM. Agency activity/branch authority unknown.'
        for segment in ['solo', 'boutique2–9', '10–50brokerage', 'developer', 'CPteam', 'portal/franchisor']:
            wtp.append({'country_iso': p['iso'], 'segment': segment, 'observed_payment': 'NONE ACCESSED',
                        'WefyLabs_WTP': 'UNKNOWN', 'price_basis': 'IN 4999 pilot only is hypothesis; other offers Stage25 are local-currency experiments',
                        'current_benchmark': 'competitors.csv published rates are context, not incremental WTP',
                        'data_to_collect': 'Prior approved spend + buyer authority + signed paid offer + activated use + actual renewal',
                        'date': DATE, 'evidence_rank': 'No invoice/deposit/renewal evidence'})
    table('market_model.csv', model)
    table('wtp_hypotheses.csv', wtp)
    funnels = []
    for name, mql, sql, demo, pilot, active, sub, churn in [('bear',20,.25,.5,.2,.7,.5,.08), ('base',40,.4,.6,.3,.8,.6,.04), ('bull',80,.5,.7,.4,.9,.7,.02)]:
        stages = [mql]
        for rate in (sql,demo,pilot,active,sub):
            stages.append(stages[-1]*rate)
        retained = 0
        for _ in range(36):
            retained = retained*(1-churn) + stages[-1]
        funnels.append({'scenario': name, 'status': 'HYPOTHETICAL EXPECTED VALUES; not actual fractional buyers', 'monthly_MQL': mql,
                            'monthly_SQL': stages[1], 'monthly_demo': stages[2], 'monthly_paid_pilot': stages[3], 'monthly_activated': stages[4],
                            'monthly_subscribed': stages[5], 'monthly_churn': churn, 'accounts_36m_before_capacity': round(retained,2),
                            'accounts_36m_with_40_support_hours_at_4h_per_account': min(10,round(retained,2)),
                            'CAC': 'UNKNOWN: (sales labor + marketing + partner fees) / actual new subscribed accounts'})
    table('acquisition_capacity_scenarios.csv', funnels)
    report(16, '16_global_TAM_SAM_SOM_WTP.md', '''# No defensible global TAM number yet

**Nateeja:** chosen wedge supervised missed-visit companion hai, full CRM/platform market nahin. Actual TAM/SAM/SOM and WTP NOT ESTIMABLE; spreadsheet formulas and hypothetical arithmetic are provided without calling them market forecasts.

[75 scenario-country rows](market_model.csv), [150 country/segment research cells](wtp_hypotheses.csv), [capacity funnel](acquisition_capacity_scenarios.csv). Currency is native; no unverified FX conversion or global addition. No separate founder WTP spreadsheet was found in supplied files; existing master prompt and pricing docs are proposals, not paid customer evidence.

Annual eligible_firms = active distinct purchasing firms × size_fit × real_lead_volume_fit × budget_fit × contactability_fit × integration_fit. TAM = eligible_firms × achievable annual ARPA excluding taxes/pass-through. SAM_36m = TAM × legally reachable share × serviceable share × available-integration share. SOM_36m = min(SAM_36m, retained capacity-constrained accounts × ARPA). Separate developer and CP entities only if purchasing accounts/branches are deduplicated; related team accounts cannot be counted twice. Company UUID + ultimate buyer + region/branch entitlement are dedup keys, not licensed-person count.

Singapore arithmetic uses the published 55 registered agencies in 11–50 bands with explicitly assumed fit and SGD ARPA; it is NOT a measured market. All other country calculations retain UNKNOWN denominators. A representative-hypothesis result cannot be extrapolated worldwide.

Funnel uses MQL → SQL → demo → paid pilot → activated → subscribed → retained. Bear/base/bull stage conversion and churn are assumptions; capacity cap 40 support hours/month divided by 4 hours/account =10 accounts is also hypothetical. Fractional expected counts are arithmetic, not customer forecasts. CAC cannot be inferred from free founder labor; include founder time, travel, demos, implementation subsidies and failed trials. No absolute TAM floor from competitor subscribers or property values.

Sensitivity priority: (1) eligible paying firms, (2) actual annual ARPA, (3) renewal/churn, (4) support and gross contribution, (5) acquisition cost, (6) integration permission, (7) funnel conversion. Vary each ±20% individually then combine downside bounds; a missing denominator stays UNKNOWN. High confidence in agency count does not confer confidence on budget fit. Country rankings must not use synthetic SOM as evidence.

Evidence hierarchy: authorized invoice/renewal > paid deposit with executed pilot > published competitor price > buyer purchase-history interview > preferences > speculation. Per-seat, team, developer/enterprise and API offers have different implementation and procurement costs; a published per-seat rate does not prove willingness to pay for an overlay.

Replacement plan for each high-impact unknown: 20 budget-owner interviews/market, 5 observed recent workflows, 3 actual paid offers, 2 real renewal decisions, permissioned historical cohort with contactability/lead/visit evidence. Begin IN only; secondary-market research waits for capacity. Track refusals and source bias. No interviews, invoices, offers or renewals were conducted/accessed here.
''', ['Actual TAM/SAM/SOM and WTP not estimable', 'Scenarios are hypothetical and capacity inputs unvalidated'])


def stage17():
    jobs = [
        ('developer presales','presales head','project/pricebook','P1','Long procurement and authoritative inventory dependency'),
        ('off-plan CP brokerage','broker owner','missed visit recovery','P0 candidate','CP attribution and inventory mandate require proof'),
        ('new-construction marketer','sales director','unit campaign follow-up','P1','Listing/marketing rights and status feed'),
        ('buyer-side team','team principal','buyer appointment follow-up','P2','Representation/MLS workflow differs from India CP'),
        ('seller listing team','broker principal','listing inquiry to viewing','P2','Seller mandate and showing constraints'),
        ('wholesale investor','investor owner','seller acquisition follow-up','REJECT NOW','Different counterparties, offers and compliance'),
        ('resale brokerage','broker owner','viewing follow-up','P1 research','Listing authority and inventory conflict'),
        ('rental/leasing','lettings manager','viewing capacity','P2','Higher volume/different tenancy and fair-treatment duties'),
        ('property manager','portfolio operator','maintenance/arrears','REJECT NOW','Outside selected revenue workflow'),
        ('independent solo','agent','personal task reminders','P2','Low team coordination value and budget unknown'),
        ('franchise network','regional operations','branch governance','P3','Enterprise parity/governance burden'),
        ('commercial leasing','leasing head','long-cycle viewing coordination','P3','Different inventory and decision committee'),
        ('international investor','broker owner','remote buyer evidence','P3','Cross-border language/advice/identity risk'),
        ('luxury brokerage','principal','concierge viewing coordination','P3','Human trust and bespoke service may dominate'),
        ('short-term rental','operator','guest turnover','REJECT NOW','Not brokerage visit recovery'),
    ]
    rows=[]
    for name,buyer,job,tier,barrier in jobs:
        rows.append({'ICP':name,'economic_buyer':buyer,'end_user':'coordinator/agent; verify by observation',
                     'job':job,'current_stack':'UNKNOWN per buyer; ask CRM + personal messaging + calendar + spreadsheet',
                     'already_solved':'Incumbent record/routing/reminder capabilities claimed; configured use unknown',
                     'unsolved_job':'UNTESTED until recent observed failure','volume':'UNKNOWN','trigger':'Documented repeated handoff/attendance exception, hypothesis',
                     'paid_software':'UNKNOWN actual invoices','loss_mechanism':'Unworked handoff may lose eligible visit; not proven monetary loss',
                     'barrier':barrier,'budget_controller':buyer+'; authority unverified','sales_cycle':'UNKNOWN',
                     'source_access':'Permissioned export first; portal rights unknown','languages':'Country/local buyer preference, not ethnic inference',
                     'tier':tier,'evidence_label':'UNTESTED'})
    table('jobs_and_icps.csv',rows)
    extra = [
        'What changed in the last 30 days that made this task urgent?', 'Show the last renewal invoice and approval rationale, if permitted.',
        'How many licensed people belong to one purchasing team here?', 'How are seller mandates or buyer representation recorded locally?',
        'What happened to the last booking deposit after cancellation?', 'Who can approve a message in the buyer’s preferred language?',
        'How are quiet hours and phone permissions checked in your market?', 'What happened when your portal or CRM feed last failed?',
        'Who independently checked the last claimed visit outcome?', 'What would make you stop a pilot immediately?']
    # Reuse exact Stage14 script text without duplicating inconsistent bank.
    base=(OUT/'14_redteam_and_founder_decision.md').read_text(encoding='utf-8').split('## Unbiased buyer script (20 questions)')[1].split('Observation:')[0].strip()
    bank=base+'\n'+'\n'.join(f'{i}. {q}' for i,q in enumerate(extra,21))
    write('buyer_interview_bank.md', '# 30 questions — not interviews conducted\n\n'+bank+'''\n\nLocalization: India ask project/CP claim and last missed site visit; US/Canada ask representation/MLS and last showing; UK ask branch/letting progression; Gulf ask permit/unit price lineage; SG ask agency vs team budget authority. Use the respondent’s words and professional translation; preserve meaning rather than imply uniform country behavior.\n\nAsk for redacted observation of recent 30/90-day records; record OBSERVED separately from INTERVIEW_CLAIM, INFERRED and UNTESTED. Refusal is legitimate and must not become a negative customer claim. Recruitment proposal: association-approved research request, permissioned warm introductions, opt-in brokerage communities and independent practitioners; no messages sent. Keep research invitation separate from selling, disclose compensation if any, log tool satisfaction and refusals. Association members and founder contacts can overrepresent accessible/tech-friendly teams.''')
    weights=[18,18,12,12,12,10,8,6,4]
    names=['pain','economics','purchase_trigger','founder_reach','tech_readiness','integration','regulation','time_to_value','defensibility']
    candidates={'India CP companion':[3,3,3,3,4,3,2,4,2], 'Dubai brokerage companion':[3,3,3,3,3,2,2,2,2],
                'SG agency companion':[3,3,3,3,3,2,2,2,2], 'US buyer team':[3,3,3,3,3,1,2,2,2],
                'UK lettings':[3,3,3,3,2,2,2,2,2]}
    scored=[]
    for name,scores in candidates.items():
        scored.append(dict(candidate=name,**dict(zip(names,scores,strict=True)),score=sum(w*s/5 for w,s in zip(weights,scores,strict=True)),
                           basis='ASSUMPTION ONLY; pain/economics/trigger/reach neutral3; code/workflow fit informs remaining judgments'))
    rng=random.Random(61107); wins=dict.fromkeys(candidates,0)
    for _ in range(1000):
        varied=[w*rng.uniform(.8,1.2) for w in weights]
        scores={n:sum(w*max(1,min(5,s+rng.choice([-1,0,1])))/5 for w,s in zip(varied,ss,strict=True))/sum(varied)*100 for n,ss in candidates.items()}
        wins[max(scores,key=scores.get)]+=1
    table('global_icp_scores.csv',scored)
    write('global_icp_sensitivity.json',json.dumps({'seed':61107,'iterations':1000,'weights':dict(zip(names,weights,strict=True)),
                                                'wins':wins,'meaning':'Synthetic sensitivity frequency, NOT probability of commercial success'},indent=2))
    report(17,'17_global_jobs_and_research.md','''# One job, country-specific operating contracts

**Nateeja:** current code-fit India CP companion ko provisional lead deta hai; pain, purchase urgency aur founder reachability abhi UNTESTED hain. [15 ICP/job contracts](jobs_and_icps.csv), [30-question bank](buyer_interview_bank.md), [weighted scores](global_icp_scores.csv) and [sensitivity](global_icp_sensitivity.json) are research tools, not customer validation.

Developer unit sale, seller-authorized listing, buyer representation and rental management are different transactions. Mandate owner ≠ lead source ≠ commission beneficiary. Deposits/holds are not informal calendar bookings; cancellation/refund must follow authorized contractual state. Off-plan stages and ready-unit availability need different freshness sources. Financing information requires purpose limits and fair-treatment review; never infer eligibility from protected traits.

Weights exactly: pain18, economics18, urgency12, founder reach12, tech readiness12, integration10, regulation8, time-to-value6, defensibility4. Unknown commercial dimensions use neutral3 with explicit assumption, never inferred from country GDP or WhatsApp stereotypes. 1000 seeded scenarios vary weights ±20% and scores ±1; synthetic win frequencies are not empirical probabilities. Stage10 winner remains provisional because existing INR/CP assets lower assumed implementation friction, not because India demand has been proved. A reachable paying buyer and authorized feed in another market can overturn the ranking.

No field observation or buyer interview was conducted. Required evidence to change decision: repeated recent failure in permissioned records, actual budget/controller, source/communications rights, signed paid offer, independently verified workflow outcome, real renewal and sustainable support cost. Reject property management, short-term rentals and wholesale acquisition now because the job differs; do not reuse the same demo as proof of fit.
''',['No observed buyer journeys or volumes','Ranking driven by explicit assumptions; founder reach unknown'])


if __name__=='__main__':
    stage15()
    stage16()
    stage17()
