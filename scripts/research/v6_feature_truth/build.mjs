import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { Workbook, SpreadsheetFile } from '@oai/artifact-tool';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const out = path.join(root, 'outputs/wefylabs-v6-20261123-51cb9a8');
const catalog = JSON.parse(await fs.readFile(path.join(root, 'docs/launch/research/feature_catalog.json'), 'utf8'));
const market = JSON.parse(await fs.readFile(path.join(root, 'docs/launch/research/market_sources.json'), 'utf8'));
const directory = JSON.parse(await fs.readFile(path.join(root, 'docs/launch/research/country_area_directory.json'), 'utf8'));
assert.equal(catalog.features.length, 122);
assert.equal(market.competitors.length, 33);
assert.equal(market.countries.length, 25);
assert.equal(new Set(catalog.features.map(r => r.id)).size, 122);
await fs.mkdir(out, { recursive: true });

const wb = Workbook.create();
const summary = wb.worksheets.add('Summary');
const features = wb.worksheets.add('Features');
const competitors = wb.worksheets.add('Competitors');
const countries = wb.worksheets.add('Countries');
const areas = wb.worksheets.add('Directory');
const ink = '#223044', navy = '#253D5B', muted = '#64748B', amber = '#FFF2CC', red = '#FCE8E6';
const safe = value => typeof value === 'string' && /^[=+@-]/.test(value) ? "'" + value : value;
const column = index => { let s = ''; for (let i = index + 1; i; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + (i - 1) % 26) + s; return s; };

function opening(sheet, title, context, lastCol, lastRow) {
  sheet.showGridLines = false;
  const all = sheet.getRange(`A1:${lastCol}${lastRow}`);
  all.format.font = { name: 'Arial', size: 10, color: ink };
  all.format.verticalAlignment = 'center';
  all.format.rowHeight = 22;
  sheet.getRange('A1').format.rowHeight = 10;
  sheet.getRange('A2').values = [[title]];
  sheet.getRange('A2').format.font = { name: 'Arial', size: 14, bold: true, color: navy };
  sheet.getRange('A2').format.rowHeight = 28;
  sheet.getRange(`A3:${lastCol}3`).format.borders = { bottom: { style: 'thin', color: '#C3CBD5' } };
  sheet.getRange('A4').values = [[context]];
  sheet.getRange('A4').format.font = { name: 'Arial', size: 10, italic: true, color: muted };
}

// Required row-level evidence travels inside the same filter table as its ID.
// This prevents sorting a feature/vendor away from its source/provenance.
function dataTable(sheet, title, context, records, cols, tableName) {
  const last = column(cols.length - 1), end = records.length + 6;
  opening(sheet, title, context, last, end);
  const values = records.map(record => cols.map(([key]) => safe(record[key] ?? null)));
  sheet.getRange(`A6:${last}6`).values = [cols.map(([, name]) => name)];
  sheet.getRange(`A7:${last}${end}`).values = values;
  const table = sheet.tables.add(`A6:${last}${end}`, true, tableName);
  table.style = 'TableStyleLight1';
  table.showFilterButton = true;
  sheet.getRange(`A6:${last}6`).format = {
    fill: navy, font: { name: 'Arial', size: 10, bold: true, color: '#FFFFFF' },
    horizontalAlignment: 'center', verticalAlignment: 'center', wrapText: true,
  };
  sheet.getRange(`A6:${last}6`).format.rowHeight = 38;
  sheet.getRange(`A7:${last}${end}`).format.wrapText = true;
  sheet.getRange(`A7:${last}${end}`).format.fill = '#FFFFFF';
  sheet.getRange(`A7:${last}${end}`).format.verticalAlignment = 'top';
  cols.forEach(([key, , width], index) => {
    sheet.getRange(`${column(index)}6:${column(index)}${end}`).format.columnWidth = width;
    if (key.includes('date') || key === 'observed') sheet.getRange(`${column(index)}7:${column(index)}${end}`).setNumberFormat('dd mmm yyyy');
  });
  values.forEach((row, index) => {
    const lines = Math.max(...row.map((value, col) => String(value ?? '').split('\n')
      .reduce((n, part) => n + Math.max(1, Math.ceil(part.length / Math.max(8, cols[col][2] * .86))), 0)));
    const height = Math.max(40, lines * 13 + 10);
    assert.ok(height <= 409, `${tableName} row ${index + 7} would exceed Excel row height`);
    sheet.getRange(`A${index + 7}:${last}${index + 7}`).format.rowHeight = height;
    if (index % 2 === 0) sheet.getRange(`A${index + 7}:${last}${index + 7}`).format.fill = '#F3F5F8';
  });
  sheet.freezePanes.freezeRows(6);
  sheet.freezePanes.freezeColumns(2);
  return end;
}

const featureCols = [
  ['id', 'Feature ID', 16], ['name', 'Feature / workflow', 32],
  ['state', 'Evidence state', 25], ['action', 'Recommendation', 21], ['stage', 'Launch stage', 25],
  ['job', 'User job', 39], ['hypothesis', 'Quantified hypothesis (unproven)', 50],
  ['acceptance', 'Required acceptance', 62],
  ['effort_low', 'Remaining effort low (days)', 21], ['effort_high', 'Remaining effort high (days)', 21],
  ['effort_basis', 'Effort basis / exclusions', 52], ['maintenance', 'Maintenance cost', 43],
  ['security', 'Security / compliance dependency', 48], ['code', 'Current code reference', 62],
  ['api', 'Mounted API evidence', 54], ['ui', 'UI evidence and limit', 48],
  ['db', 'DB evidence (static unless stated)', 83], ['worker', 'Worker evidence and limit', 48],
  ['provider', 'Provider evidence and limit', 48], ['test', 'Named test / proof', 70],
  ['test_kind', 'Test scope', 29], ['observed', 'Observed / prepared', 23],
  ['review', 'Founder review (input)', 26], ['next', 'Next dependency', 56],
  ['competitor', 'Comparable status / source', 62], ['provenance', 'Provenance and limits', 68],
  ['scope', 'Scope of this row', 56], ['domain', 'Domain', 22],
];
const featureRecords = catalog.features.map(row => ({ ...row, observed: new Date(`${row.observed}T00:00:00Z`) }));
const fEnd = dataTable(features, 'WEFYLABS | Feature truth and value',
  '122 decisions • Source presence is not working behavior • Costs/effort are unknown or assumptions • Filter by ID/state/action',
  featureRecords, featureCols, 'FeatureTruth');
features.getRange(`I7:J${fEnd}`).setNumberFormat('0.0');
features.getRange(`I7:J${fEnd}`).format.horizontalAlignment = 'right';
features.getRange(`W7:W${fEnd}`).format.fill = amber;
features.getRange(`W7:W${fEnd}`).dataValidation = { rule: { type: 'list', values: ['Accept', 'Rework', 'Defer'] } };
for (const state of ['UNKNOWN', 'MISSING_PROOF', 'UNAVAILABLE']) features.getRange(`C7:C${fEnd}`).conditionalFormats.add('containsText', {
  text: state, format: { fill: red, font: { color: '#8F2525' } },
});
features.getRange(`C7:C${fEnd}`).conditionalFormats.add('containsText', { text: 'PARTIAL', format: { fill: amber } });

const competitorCols = [
  ['id', 'Source ID', 16], ['name', 'Product / substitute', 30], ['category', 'Publisher category', 32],
  ['comparison_role', 'Analyst comparison role', 31], ['claim', 'Advertised scope (publisher claim)', 66],
  ['price_amount', 'Displayed amount (not TCO)', 23], ['currency_code', 'Explicit ISO currency', 23],
  ['price_context', 'Billing unit, mode and exclusions', 74], ['icp', 'ICP and limit', 54],
  ['operating_countries', 'Countries / account eligibility', 52], ['contracts_implementation', 'Contracts / implementation', 52],
  ['lead_sources_permissions', 'Lead sources / permissions', 52], ['inventory_buyer_workflow', 'Inventory / buyer workflow', 52],
  ['qualification', 'Qualification', 45], ['multilingual_messaging', 'Multilingual messaging', 45],
  ['ai_voice', 'AI voice', 45], ['site_visits', 'Site visits', 45], ['attendance_evidence', 'Attendance evidence', 45],
  ['outcome_attribution', 'Outcome attribution', 45], ['partner_disputes', 'Partner disputes', 45],
  ['export_api', 'Export / API', 45], ['mobile_ux', 'Mobile UX', 45], ['support', 'Support', 45], ['migration', 'Migration', 45],
  ['customer_feedback', 'Independent customer feedback', 50], ['positive_aspect', 'Positive aspect (inference)', 64],
  ['wefylabs_disadvantage', 'WefyLabs replacement disadvantage', 78], ['limit', 'Observation limits', 66],
  ['source_url', 'Primary source URL', 89], ['access_date', 'Access date', 23], ['status', 'Source status', 42],
];
const cRecords = market.competitors.map(row => ({ ...row,
  currency_code: row.currency_code ?? 'UNKNOWN (symbol alone insufficient)',
  access_date: new Date(`${row.access_date}T00:00:00Z`) }));
dataTable(competitors, 'WEFYLABS | Competitor and substitute sources',
  '33 product/substitute records, ownership not deduplicated • Publisher claims only • No trials or customer outcomes verified',
  cRecords, competitorCols, 'CompetitorSources');
competitors.getRange('F7:F39').setNumberFormat('0.########');
competitors.getRange('F7:F39').format.horizontalAlignment = 'right';
for (let i = 0; i < cRecords.length; i++) {
  const amount = cRecords[i].price_amount;
  if (typeof amount === 'number') {
    const places = String(amount).split('.')[1]?.length ?? 0;
    competitors.getRange(`F${i + 7}`).setNumberFormat(places ? '0.' + '0'.repeat(places) : '0');
  }
}

const countryCols = [
  ['iso', 'Country code', 16], ['country', 'Country', 25], ['region', 'Region', 23],
  ['source_access', 'Source access', 30], ['current_observation', 'Source-scoped observation', 80],
  ['decision_grade', 'Decision-grade evidence?', 56], ['launch', 'Launch status', 21],
  ['next_dependency', 'Country-specific next review', 85], ['proposed_currency', 'Currency proposal (historical)', 28],
  ['proposed_languages', 'Language proposals (historical)', 54], ['eligible_firms', 'Eligible firms', 23],
  ['verified_software_market', 'Verified software market', 27], ['validated_wtp', 'Validated WefyLabs WTP', 27],
  ['payment_eligibility', 'Merchant / payment eligibility', 29], ['source_rights', 'Commercial source rights', 29],
  ['provider_readiness', 'Provider readiness', 25], ['legal_review', 'Legal review', 22],
  ['market_access_score', 'Market access score', 25], ['sizing', 'TAM / SAM / SOM basis', 67],
  ['evidence_limit', 'Evidence limits', 72], ['proposal_provenance', 'Proposal provenance', 68],
  ['source_url', 'Primary source URL', 100], ['access_date', 'Access date', 23],
];
const countryRecords = market.countries.map(row => ({ ...row,
  eligible_firms: 'UNKNOWN', verified_software_market: 'UNKNOWN', validated_wtp: 'UNKNOWN',
  access_date: new Date(`${row.access_date}T00:00:00Z`) }));
dataTable(countries, 'WEFYLABS | Selected country research register',
  '25 selected entries • 20 primary page/text/search observations • Zero decision-grade countries • All country launches blocked',
  countryRecords, countryCols, 'CountrySources');
countries.getRange('G7:G31').conditionalFormats.add('containsText', { text: 'BLOCKED', format: { fill: red, font: { color: '#8F2525' } } });

dataTable(areas, 'WEFYLABS | Provisional country and area directory',
  'UN M49 identifiers only • Complete ISO3166-1 coverage unverified • Every launch blocked • Names/groupings imply no market or territorial claim',
  directory.records.map(row => ({...row, access_date:new Date(`${row.access_date}T00:00:00Z`)})), [
    ['iso2','ISO alpha2 as displayed',24], ['country_area','UN country / area name',48],
    ['iso3','ISO alpha3 as displayed',24], ['m49','M49 code (text)',24], ['region','UN statistical region',28],
    ['tier','Research tier',37], ['local_workflow','Local workflow',28], ['eligible_firms','Eligible firms',25],
    ['validated_wtp','Validated WTP',25], ['legal_contact_policy','Legal / contact policy',31],
    ['source_provider_payment_rights','Source / provider / payment rights',36], ['launch','Launch status',24],
    ['limit','Evidence limit',70], ['source_url','Official identifier source',80], ['access_date','Access date',23],
  ], 'AreaDirectory');
// Values stay text in OpenXML; the explicit zero pad also protects the renderer.
areas.getRange(`D7:D${directory.records.length+6}`).setNumberFormat('000');
areas.getRange(`L7:L${directory.records.length+6}`).conditionalFormats.add('containsText', {
  text:'BLOCKED',format:{fill:red,font:{color:'#8F2525'}},
});

opening(summary, 'WEFYLABS | V6 evidence review',
  'Prepared23Nov2026 • Internal review workbook • No readiness percentage or market-size estimate is implied', 'H', 32);
summary.tabColor = navy;
summary.getRange('A2:A32').format.columnWidth = 36;
summary.getRange('B2:B32').format.columnWidth = 19;
summary.getRange('C2:C32').format.columnWidth = 3;
summary.getRange('D2:D32').format.columnWidth = 29;
summary.getRange('E2:E32').format.columnWidth = 18;
summary.getRange('F2:F32').format.columnWidth = 3;
summary.getRange('G2:G32').format.columnWidth = 29;
summary.getRange('H2:H32').format.columnWidth = 30;
summary.getRange('A6:B11').values = [
  ['Release gate', 'Current state'], ['L0', 'RED'], ['L1', 'BLOCKED'], ['L2', 'EXTERNAL_BLOCKED'],
  ['Countries enabled', 0], ['Live provider acceptance', 'UNKNOWN'],
];
summary.getRange('D6:E13').values = [['Recommendation', 'Features'], ...['KEEP','FIX','ACTIVATE','MERGE','BUILD','HIDE','DEFER'].map(a => [a, null])];
summary.getRange('D14:E14').values = [['REMOVE', null]];
summary.getRange('G6:H11').values = [['Evidence state', 'Features'], ...['SOURCE_OBSERVED','PARTIAL','UNKNOWN','MISSING_PROOF','UNAVAILABLE'].map(s => [s, null])];
for (let row = 7; row <= 14; row++) summary.getRange(`E${row}`).formulas = [[`=COUNTIFS(Features!$D$7:$D$${fEnd},D${row})`]];
for (let row = 7; row <= 11; row++) summary.getRange(`H${row}`).formulas = [[`=COUNTIFS(Features!$C$7:$C$${fEnd},G${row})`]];
summary.getRange('A14:B19').values = [
  ['Review inputs (amber on Features)', 'Count'], ['Feature decisions', null], ['Founder review pending', null],
  ['Accept', null], ['Rework', null], ['Defer', null],
];
summary.getRange('B15').formulas = [[`=COUNTA(Features!$A$7:$A$${fEnd})`]];
summary.getRange('B16').formulas = [[`=COUNTBLANK(Features!$W$7:$W$${fEnd})`]];
for (let row = 17; row <= 19; row++) summary.getRange(`B${row}`).formulas = [[`=COUNTIFS(Features!$W$7:$W$${fEnd},A${row})`]];
summary.getRange('D17:E21').values = [['Research scope', 'Count'], ['Products / substitutes', null], ['Selected countries', null], ['Decision-grade countries', 0], ['Broader ISO directory', 'OPEN']];
summary.getRange('E18').formulas = [['=COUNTA(Competitors!$A$7:$A$39)']];
summary.getRange('E19').formulas = [['=COUNTA(Countries!$A$7:$A$31)']];
summary.getRange('G21:H21').values = [['UN M49 directory entries', null]];
summary.getRange('H21').formulas = [[`=COUNTA(Directory!$A$7:$A$${directory.records.length+6})`]];
summary.getRange('G14:H19').values = [
  ['How to read this workbook', 'Meaning'], ['SOURCE_OBSERVED', 'Symbol/route presence only'],
  ['PARTIAL', 'Named scoped proof; gaps open'], ['UNKNOWN / MISSING_PROOF', 'Required evidence absent'],
  ['Amber review cells', 'Editable judgement; not proof'], ['Effort / maintenance', 'Assumption / unknown cost'],
];
summary.getRange('A22:H22').values = [['Evidence boundary', null, null, null, null, null, null, null]];
summary.getRange('A24').values = [['Code source: ' + catalog.source_commit]];
summary.getRange('A25').values = [['Code digest: ' + catalog.source_sha256]];
summary.getRange('A26').values = [['Dates identify observations, not a claim of continuous work or production performance.']];
summary.getRange('A28').values = [['No paid WTP, renewals, actual contribution margin or comparative workflow superiority is established.']];
summary.getRange('A29').values = [['Country entries are partial research; broader legal, licensing, contact, portal, provider and commercial reviews remain open.']];
summary.getRange('A30').values = [['Feature scope and row-level sources remain inside each filter table to preserve their relationship when sorted.']];
for (const range of ['A6:B6','D6:E6','G6:H6','A14:B14','D17:E17','G14:H14','A22:H22']) {
  summary.getRange(range).format = { fill: navy, font: { name: 'Arial', size: 10, bold: true, color: '#FFFFFF' } };
  summary.getRange(range).format.rowHeight = 27;
}
summary.getRange('G15:H19').format.wrapText = true;
summary.getRange('G15:H19').format.rowHeight = 32;
summary.getRange('B7:B9').format.fill = red;
summary.getRange('B15:B19').setNumberFormat('0');
summary.getRange('B15:B19').format.horizontalAlignment = 'right';
summary.getRange('E7:E14').setNumberFormat('0');
summary.getRange('H7:H11').setNumberFormat('0');

// Verify the only editable review control updates its dependent counts; restore.
wb.recalculate();
assert.equal(summary.getRange('B15').values[0][0], 122);
assert.equal(summary.getRange('B16').values[0][0], 122);
features.getRange('W7').values = [['Accept']];
wb.recalculate();
assert.equal(summary.getRange('B16').values[0][0], 121);
assert.equal(summary.getRange('B17').values[0][0], 1);
features.getRange('W7').values = [[null]];
wb.recalculate();
assert.equal(summary.getRange('B16').values[0][0], 122);
assert.equal(summary.getRange('B17').values[0][0], 0);
assert.equal(summary.getRange('E18').values[0][0], 33);
assert.equal(summary.getRange('E19').values[0][0], 25);
assert.equal(summary.getRange('H21').values[0][0], directory.records.length);
const expectedActions = new Map();
for (const row of catalog.features) expectedActions.set(row.action, (expectedActions.get(row.action) ?? 0) + 1);
for (let row = 7; row <= 14; row++) assert.equal(summary.getRange(`E${row}`).values[0][0], expectedActions.get(summary.getRange(`D${row}`).values[0][0]) ?? 0);

const inspected = await wb.inspect({ kind: 'region', sheetId: 'Summary', range: 'A6:H21', maxChars: 4500, tableMaxRows: 16, tableMaxCols: 8 });
await fs.writeFile(path.join(out, 'summary-inspection.json'), inspected.ndjson);
const errors = await wb.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',
  options: { useRegex: true, maxResults: 100 }, maxChars: 4000 });
await fs.writeFile(path.join(out, 'formula-scan.json'), errors.ndjson);
assert.ok(!/"kind":"match"/.test(errors.ndjson), 'Formula error scan returned a match; inspect before export');
const regions = [
  ['Summary','A1:H30','summary'], ['Features','A1:H9','features-opening'],
  ['Features','I6:M9','features-effort'], ['Features','N6:V9','features-evidence'],
  ['Features','W6:AB9','features-review'], ['Features',`A${fEnd - 2}:H${fEnd}`,'features-tail'],
  ['Features',`N${fEnd-2}:V${fEnd}`,'features-tail-evidence'],
  ['Features',`W${fEnd-2}:AB${fEnd}`,'features-tail-review'],
  ['Competitors','A1:H8','competitors-opening'], ['Competitors','I6:P8','competitors-scope'],
  ['Competitors','Q6:AE8','competitors-proof'], ['Countries','A1:H8','countries-opening'],
  ['Countries','I6:Q8','countries-unknowns'], ['Countries','R6:W8','countries-sources'],
  ['Directory','A1:H9','directory-opening'], ['Directory','I6:O9','directory-limits'],
];
for (const [sheetName, range, name] of regions) {
  const preview = await wb.render({ sheetName, range, scale: 1, format: 'png' });
  await fs.writeFile(path.join(out, `${name}.png`), new Uint8Array(await preview.arrayBuffer()));
  console.log('Rendered ' + name);
}
wb.recalculate();
const output = await SpreadsheetFile.exportXlsx(wb);
const destination = path.join(out, 'feature_truth.xlsx');
await output.save(destination);
const bytes = await fs.readFile(destination);
const controls = { file: path.relative(root, destination).replaceAll('\\','/'), bytes: bytes.length,
  sha256: crypto.createHash('sha256').update(bytes).digest('hex'), features:122, competitors:33, selected_countries:25,
  decision_grade_countries:0, formulas_recalculated:true, review_input_perturbation_and_restore:true,
  m49_directory_entries:directory.records.length,complete_iso_directory:false,
  render_regions:regions.length, source_commit:catalog.source_commit, source_sha256:catalog.source_sha256,
  limits:['No native Excel acceptance claimed','Visual QA required after rendering','Research and runtime gaps remain explicit'] };
await fs.writeFile(path.join(out, 'build-controls.json'), JSON.stringify(controls, null, 2));
console.log(JSON.stringify(controls));
