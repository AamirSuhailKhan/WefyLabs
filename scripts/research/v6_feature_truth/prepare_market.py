"""Join manually reviewed primary-source observations with explicit research gaps.

This is a research register, not a legal policy generator or country launch gate.
Historical country labels/languages/currency are retained only as proposals.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEST = ROOT / 'docs/launch/research/market_sources.json'
AS_OF = '2026-11-23'

# Claim, actual URL reviewed, access level. Search-only captures stay distinct
# from a readable full page; neither is a complete current-law review.
OBSERVATIONS = {
    'IN': ('The MeitY-hosted DPDP Rules2025 Gazette specifies staggered commencement, rather than one universal activation date.',
           'https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf?v=20261027115856', 'PRIMARY_TEXT_READ',
           'Verify Act commencement, later amendments/corrigenda and applicable dates; RERA/state mandates, TRAI/DLT, portal rights and merchant eligibility remain open.'),
    'AE': ('Government search capture describes the federal personal-data framework and consent with exceptions. Direct page returned no readable text.',
           'https://u.ae/en/about-the-uae/digital-uae/data/data-protection-laws', 'PRIMARY_SEARCH_CAPTURE',
           'Federal/free-zone and emirate scope, DLD/Trakheesi, off-plan inventory/advertising permits, marketing rules and payments require separate review.'),
    'SG': ('PDPC publication describes consent, notification, purpose, protection, retention and transfer obligations. Its information date is May2021; it is not a current consolidated-law review.',
           'https://www.pdpc.gov.sg/-/media/Files/PDPC/PDF-Files/Resource-for-Organisation/Data-Protection-Obligations-under-the-PDPA.pdf?la=en', 'PRIMARY_SEARCH_CAPTURE',
           'Refresh amendments and commencement, DNC/marketing, estate-agent licensing, portal contracts and current provider eligibility.'),
    'US': ('FTC business guidance links privacy promises, data security and sector-specific resources.',
           'https://www.ftc.gov/business-guidance/privacy-security', 'PRIMARY_PAGE_READ',
           'No single national clearance: state/federal privacy, TCPA/10DLC, Fair Housing, brokerage/board rules and MLS/IDX/VOW licenses require specific review.'),
    'CA': ('OPC PIPEDA hub lists accountability, consent, limited collection/use/retention, safeguards and access resources, plus an applicability tool.',
           'https://www.priv.gc.ca/en/privacy-topics/privacy-laws-in-canada/the-personal-information-protection-and-electronic-documents-act-pipeda/', 'PRIMARY_PAGE_READ',
           'Determine provincial/federal applicability, CASL, provincial brokerage rules, MLS rights and English/French usability before enabling.'),
    'GB': ('ICO organisation hub links UK GDPR guidance and separate direct-marketing guidance.',
           'https://ico.org.uk/for-organisations/', 'PRIMARY_PAGE_READ',
           'Review current UK GDPR/PECR changes, applicable estate-agency material information, AML, agency rights and specific contact channels.'),
    'IE': ('DPC organisation hub separates data rights, electronic/direct marketing and international-transfer resources.',
           'https://www.dataprotection.ie/en/organisations', 'PRIMARY_PAGE_READ',
           'Irish marketing/agency licensing and GDPR roles/transfers require specific review; an EU framework is not uniform country clearance.'),
    'DE': ('No current substantive page claim assigned: the BfDI page returned403.',
           'https://www.bfdi.bund.de/EN/Home/home_node.html', 'ACCESS_LIMITED',
           'Identify competent federal/state authority, current GDPR/ePrivacy/local marketing and brokerage rules, and licensed data sources.'),
    'FR': ('CNIL public site provides privacy guidance/news and mobile-application recommendations. Only the hub was reviewed.',
           'https://www.cnil.fr/en', 'PRIMARY_PAGE_READ',
           'Review French marketing, agency mandates/licensing, current privacy/AI rules, transfers and portal rights for the selected task.'),
    'ES': ('AEPD hub links secure-processing guidance, AI processing resources and GDPR assistance. This does not determine applicable requirements.',
           'https://www.aepd.es/en', 'PRIMARY_PAGE_READ',
           'Review Spanish/regional agency rules, marketing consent, language, GDPR/AI applicability, transfers and source contracts.'),
    'NL': ('AP search capture describes GDPR and Dutch implementation legislation and notes that business information can identify a natural person.',
           'https://autoriteitpersoonsgegevens.nl/en/themes/basic-gdpr/privacy-and-personal-data/what-are-personal-data', 'PRIMARY_SEARCH_CAPTURE',
           'Refresh full text, Dutch marketing and brokerage obligations, GDPR roles/transfers, language and portal contracts.'),
    'PL': ('No substantive current claim assigned: the UODO page retrieval timed out.',
           'https://uodo.gov.pl/en', 'ACCESS_LIMITED',
           'Review Polish marketing/agency practice, national GDPR implementation, language, current AI rules and commercial data rights.'),
    'PT': ('CNPD hub links organisational data-breach reporting and guidance. No specific applicability determination was made.',
           'https://www.cnpd.pt/', 'PRIMARY_PAGE_READ',
           'Review Portuguese marketing, brokerage licensing, current GDPR/AI requirements, local language and portal rights.'),
    'AU': ('OAIC privacy hub separates Australian Privacy Principles, organisation guidance, legislation and notifiable-breach resources.',
           'https://www.oaic.gov.au/privacy', 'PRIMARY_PAGE_READ',
           'Determine current Privacy Act applicability/exemptions/reforms, Spam Act/marketing, state licensing, portals and communications permissions.'),
    'NZ': ('Privacy Commissioner site provides Privacy Act2020, agency guidance and breach resources.',
           'https://www.privacy.org.nz/', 'PRIMARY_PAGE_READ',
           'Review current privacy/unsolicited-message rules, real-estate licensing, local portal contracts and provider/merchant eligibility.'),
    'MY': ('Personal-data authority site identifies Act709 and links controller registration, DPO and breach-reporting resources.',
           'https://www.pdp.gov.my/en/akta/pdp-act-2010-en/', 'PRIMARY_PAGE_READ',
           'Verify amendments/effective dates, applicability, marketing, local agency licensing, transfer rules, languages and portal contracts.'),
    'PH': ('National Privacy Commission hosts Republic Act10173 with scope, extraterritorial application and processing sections.',
           'https://privacy.gov.ph/data-privacy-act/', 'PRIMARY_TEXT_READ',
           'Review implementing issuances/current rules, brokerage licensing, contact permission, cross-border processing and licensed portal access.'),
    'JP': ('PPC English site identifies current privacy-policy resources and international-cooperation publications. No consolidated law was analysed.',
           'https://www.ppc.go.jp/en/', 'PRIMARY_PAGE_READ',
           'Review current APPI guidance, marketing/recording, real-estate licensing/disclosures, Japanese usability, transfers and data contracts.'),
    'KR': ('PIPC English government site links business/public policy and privacy safeguards guidance. Hub observation only.',
           'https://pipc.go.kr/eng/', 'PRIMARY_PAGE_READ',
           'Review current PIPA/marketing and platform requirements, local licensing, Korean usability, transfers and portal contracts.'),
    'BR': ('ANPD government hub links technology-supplier guidance, data-processing roles and AI/data-protection resources.',
           'https://www.gov.br/anpd/pt-br', 'PRIMARY_PAGE_READ',
           'Review current LGPD and regulator rules, brokerage registration/mandates, WhatsApp/recording permissions, Portuguese usability and transfer rights.'),
    'ZA': ('Information Regulator site identifies POPIA/PAIA resources and the information-officer registration process.',
           'https://inforegulator.org.za/', 'PRIMARY_PAGE_READ',
           'Review POPIA marketing/transfer applicability, property-practitioner rules, portal contracts, affordable acquisition and provider/payment eligibility.'),
    'SA': ('SDAIA government portal links personal-data protection, breach notification, impact assessment and registration resources.',
           'https://dgp.sdaia.gov.sa/wps/portal/pdp/home', 'PRIMARY_PAGE_READ',
           'Review current PDPL implementing/transfer rules, real-estate permissions, marketing, Arabic usability, source licenses and payment eligibility.'),
    'BH': ('No substantive current claim assigned: the personal-data authority page returned403.',
           'https://www.pdp.gov.bh/en/', 'ACCESS_LIMITED',
           'Obtain readable official law and current decisions; review brokerage, marketing, transfer, Arabic/English and merchant/provider permissions.'),
    'QA': ('NCSA personal-data department URL resolved but exposed no readable page content.',
           'https://ncsa.gov.qa/en/pages/personal-data-privacy-protection-department', 'ACCESS_LIMITED',
           'Obtain current official privacy rules/guidance and separately verify marketing, real-estate permits, transfers and commercial data rights.'),
    'OM': ('No substantive current claim assigned: ministry retrieval timed out.',
           'https://www.mtcit.gov.om/', 'ACCESS_LIMITED',
           'Obtain current official privacy law/regulations, then review marketing, real-estate permits, transfers, Arabic usability and provider/payment eligibility.'),
}


def main():
    data = json.loads(DEST.read_text(encoding='utf-8'))
    prior = json.loads((ROOT / 'docs/launch/research/historical_discovery.json').read_text(encoding='utf-8'))['countries']
    assert len(prior) == len(OBSERVATIONS) == 25
    rows = []
    for old in prior:
        iso = old['country_iso']
        claim, url, access, dependency = OBSERVATIONS[iso]
        rows.append(dict(iso=iso, country=old['country'], region=old['region'],
            current_observation=claim, source_url=url, access_date=AS_OF, source_access=access,
            decision_grade='NO: partial source register; commercial and legal proof missing',
            launch='BLOCKED', next_dependency=dependency,
            proposed_currency=old['currency'], proposed_languages=old['primary_languages'],
            proposal_provenance='Historical V5 proposals,2026-11-07; not refreshed as legal/localization configuration',
            eligible_firms=None, verified_software_market=None, validated_wtp=None,
            payment_eligibility='UNKNOWN', source_rights='UNKNOWN', provider_readiness='UNKNOWN',
            legal_review='OPEN', market_access_score='NOT_SCORED',
            sizing='TAM/SAM/SOM UNKNOWN: eligible firms, serviceable/reachable shares and achievable paid ARPA unverified',
            evidence_limit='Overview/search capture is not a current consolidated-law review, activation permission or an active-firm count.'))
    data['countries'] = rows
    data['country_scope'] = ('25 selected research entries;20 contain at least a primary page/text/search observation,5access-limited. '
        'Zero decision-grade countries. Broader ISO directory and task-specific country evidence remain open.')
    for row in data['competitors']:
        row['icp'] = f"Publisher positioning: {row['category']}; exact buyer/team fit unverified"
        row['operating_countries'] = 'UNKNOWN: applicable contracting entity, coverage and source rights not verified'
        row['contracts_implementation'] = 'UNKNOWN: no written offer or implementation acceptance'
        row['lead_sources_permissions'] = 'UNKNOWN: no customer/source contract examined'
        row['inventory_buyer_workflow'] = 'Only the advertised scope in claim; actual task performance untested'
        for key in ('qualification', 'multilingual_messaging', 'ai_voice', 'site_visits', 'attendance_evidence',
                    'outcome_attribution', 'partner_disputes', 'export_api', 'mobile_ux', 'support', 'migration', 'customer_feedback'):
            row.setdefault(key, 'UNKNOWN: not established by this source capture')
        row['positive_aspect'] = 'Advertised existing category coverage; incumbent may already solve the buyer job (analyst inference)'
        row['wefylabs_disadvantage'] = ('Switching adds onboarding/reconciliation risk; WefyLabs lacks proven customer renewals and '
            'comparative task evidence. Prefer coexistence until measured benefit and data rights are proved (analyst judgement).')
    assert len(data['competitors']) == 33
    assert len({r['id'] for r in data['competitors']}) == 33
    assert sum(r['source_access'] != 'ACCESS_LIMITED' for r in rows) == 20
    DEST.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'competitors':33,'countries':25,'country_observations':20,
                      'decision_grade_countries':0,'country_launches_enabled':0}))


if __name__ == '__main__':
    main()
