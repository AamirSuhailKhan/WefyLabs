"""Source-scoped market observations. UNKNOWN cells are deliberate, not estimates."""
EU = 'https://commission.europa.eu/law/law-topic/data-protection/legal-framework-eu-data-protection_en'
CEA = 'https://www.cea.gov.sg/about-cea/newsroom-publications/industry-statistics/'
NAR = 'https://www.nar.realtor/research-and-statistics/research-reports/profile-of-real-estate-firms'
IN = 'https://dashboard.mohua.gov.in/'
DUBAI = 'https://www.mediaoffice.ae/en/news/2025/july/26-07/brokers-cement-their-role-in-dubai-real-estate-market-contributing-to-over-42000-transactions'
# iso|currency|working languages (localization proposal, not population claim)|source|published observation|workflow adaptation hypothesis
PROFILES = '''IN|INR|Hindi;English;state language required|''' + IN + '''|112712 RERA agent registrations displayed; snapshot date unspecified, not distinct active firms|Developer/CP unit mandates and visit follow-up; secure authorized unit-owner evidence
AE|AED|Arabic;English|''' + DUBAI + '''|1223 registered Dubai brokerage offices H1 2025; year-end DLD release says 9785, definitions not reconciled; not UAE firm total|Off-plan/resale claims need emirate permits and Arabic/English review
SG|SGD|English;buyer-preferred language|''' + CEA + '''|997 agencies and 36816 individual agents at 1 Jan 2026; 55 agencies in 11–50 bands; not 55 proven buyers|Concentrated agency networks; team budget authority differs from license holder
US|USD|English;Spanish|''' + NAR + '''|NAR describes more than 300000 real-estate firms; exact size/activity fit and count year not established|MLS/IDX rights and buyer/seller representation; avoid importing CP ownership rules
CA|CAD|English;French|https://www.crea.ca/who-we-are/realtor-association-community/|Association membership structure is not independent paying firm count|Province/board feed permissions and CASL; Quebec requires additional review
GB|GBP|English|https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/business-to-business-marketing/|Corporate subscriber distinction does not remove personal-data duties|Sales/lettings progression; branch budgets and PECR/AML review
IE|EUR|English;Irish localization if required|https://www.cso.ie/en/releasesandpublications/ep/p-rptnh/residentialpropertytransactionsbynon-households2025/|2025 non-household property purchases EUR5.1bn are transaction context, not SaaS spend|Agency/branch dedup; property-services licensing and local ePrivacy still unverified
DE|EUR|German|''' + EU + '''|EU data protection framework verified; national agency count and ePrivacy not researched to launch standard|Localized seller mandates, listing rights and brokerage procurement need observation
FR|EUR|French|''' + EU + '''|EU framework applies; professional-card holders and agency branches not enumerated|Local mandate/fee disclosure and prospecting rules require country review
ES|EUR|Spanish;regional buyer language|''' + EU + '''|EU framework verified; autonomous-region brokerage requirements unverified|Agency inventory rights and multilingual international-buyer contacts need mapping
NL|EUR|Dutch;English|https://www.tweedekamer.nl/downloads/document?id=2026D21730|Parliamentary study warns registry totals include other occupations/inactive entries; no reconciled active agency count|Do not substitute directory entries for purchasing entities; test local portal rights
PL|PLN|Polish|''' + EU + '''|EU framework only; agency count, current brokerage licensing and spend unknown|Local workflow, tax and portal rights need primary research and native-language support
PT|EUR|Portuguese|''' + EU + '''|EU framework only; active AMI entity count and lead-generation fit unknown|Verify license, listing authorization and marketing permission before localized trial
AU|AUD|English|https://www.abs.gov.au/statistics/industry/industry-overview/australian-industry/latest-release|ABS 2024–25 industry data aggregates property operators with services; no agency-only SaaS denominator extracted|State licenses, portal contracts, spam/DNC and timezones require verification
NZ|NZD|English;buyer-preferred language|https://www.rea.govt.nz/assets/2025-UPLOADS/Annual-report/REA-Annual-Report-2024-2025_Digital.pdf|REA annual report located; no verified eligible-firm count extracted|Company/agent license distinction; consent and local source rights before data ingestion
MY|MYR|Malay;English;buyer-preferred language|https://www.pdp.gov.my/en/akta/pdp-act-2010-en/|Official PDPA Act page includes amendment materials; estate-firm counts not established|Verify firm/REN role and amended privacy duties with local counsel
PH|PHP|Filipino;English|https://privacy.gov.ph/right-to-object/|NPC describes objection rights including direct marketing; not market-size evidence|Broker/salesperson authority, developer accreditation and data rights unverified
JP|JPY|Japanese|https://www.ppc.go.jp/personalinfo/faq/APPI_QA/|Official privacy FAQ located; no agency count or software budget extracted|Native workflow, APPI transfer and listing-network rights require local partner
KR|KRW|Korean|https://www.law.go.kr/lsInfoP.do?lsiSeq=270351&urlMode=engLsInfoR&viewCls=engLsInfoR|Official English PIPA text located; exact effective version/marketing clauses need review|Local identity, brokerage and portal ecosystem unknown; no launch recommendation
BR|BRL|Portuguese|https://www.gov.br/anpd/pt-br/assuntos/titular-de-dados/direito-dos-titulares|ANPD identifies data subject rights; no eligible brokerage denominator|LGPD, local registrations and portal/payment rights need validation
ZA|ZAR|English;buyer-preferred local language|https://inforegulator.org.za/guidance-notes/|Official regulator lists direct marketing guidance; active firm count unknown|Property practitioner authority, POPIA and electronic marketing review required
SA|SAR|Arabic;English|https://rega.gov.sa/media/epbftwqe/real-estate-brokerage-law.pdf|Official law provides REGA licensing; licenses cannot be treated as firms|FAL/ads eligibility, PDPL and Arabic support; access and setup unverified
BH|BHD|Arabic;English|https://www.slrb.gov.bh/en/law-no-27-of-2017-promulgating-the-real-estate-regulatory-law|Official law requires brokerage licensing and off-plan advertising permission|License/permit lineage and PDPL/telecom rules need review
QA|QAR|Arabic;English|https://www.aqarat.gov.qa/en/legislations/|Official legislation collection located, including brokerage rules; active entities not counted|Developer/broker authority and non-Qatari ownership contexts need local validation
OM|OMR|Arabic;English|https://www.ita.gov.om/itaportal/Data/English/DocLibrary/2024115132533256/PROMULGATING%20THE%20PERSONAL%20DATA%20PROTECTION%20LAW.pdf|Official PDPL text provides controller notice/data-subject rights; brokerage count unknown|Consent, transfer and executive-regulation requirements before marketing'''


def profiles():
    return [dict(zip(('iso', 'currency', 'languages', 'url', 'observation', 'workflow'), line.split('|'), strict=True)) for line in PROFILES.splitlines()]

