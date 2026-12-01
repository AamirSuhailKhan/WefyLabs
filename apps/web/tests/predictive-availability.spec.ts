import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

const webRoot = fileURLToPath(new URL('../', import.meta.url));
const modules = new Map<string, { exports: Record<string, unknown> }>();

// Compile and render the actual TSX components; no copied UI implementation or
// browser/network double. Existing Node specs cannot execute TSX directly.
function componentModule(filename: string): Record<string, unknown> {
  const cached = modules.get(filename);
  if (cached) return cached.exports;
  const module = { exports: {} as Record<string, unknown> };
  modules.set(filename, module);
  const nativeRequire = createRequire(filename);
  const requireSource = (name: string): unknown => {
    if (name.startsWith('.') || name.startsWith('@/')) {
      const base = name.startsWith('@/') ? path.join(webRoot, 'src', name.slice(2)) : path.resolve(path.dirname(filename), name);
      const local = [base + '.tsx', base + '.ts'].find(candidate => fs.existsSync(candidate));
      if (local) return componentModule(local);
    }
    return nativeRequire(name);
  };
  const code = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS,
      jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
  }).outputText;
  new vm.Script(code, { filename }).runInNewContext({ module, exports: module.exports, require: requireSource });
  return module.exports;
}

function load(relative: string, name: string): React.ElementType {
  return componentModule(path.join(webRoot, 'src', relative))[name] as React.ElementType;
}

function assertUnavailable(html: string) {
  assert.match(html, /Prediction estimates unavailable/);
  assert.doesNotMatch(html, /99%|SYNTHETIC_OLD_FOLLOWUP|HIGH RISK|Confidence: HIGH/);
}

describe('Unvalidated prediction availability', () => {
  it('ignores stale numeric props instead of displaying unsupported probabilities or value', () => {
    const Card = load('components/analytics/PredictiveScoreCard.tsx', 'PredictiveScoreCard');
    assertUnavailable(renderToStaticMarkup(React.createElement(Card, {
      conversionProbability: 99, churnRisk: 99, estimatedLtv: 987654321,
      bestFollowupWindow: 'SYNTHETIC_OLD_FOLLOWUP', attributions: [],
    })));
  });
  it('renders explicit availability for a contact rather than a default or loading estimate', () => {
    const Panel = load('components/analytics/LeadIntelligencePanel.tsx', 'LeadIntelligencePanel');
    assertUnavailable(renderToStaticMarkup(React.createElement(Panel, { leadId: 'synthetic-contact' })));
  });
  it('does not show invented data-sufficiency gates on the predictive audit screen', () => {
    const Page = load('app/dashboard/analytics/predictions/page.tsx', 'default');
    const html = renderToStaticMarkup(React.createElement(Page));
    assertUnavailable(html);
    assert.doesNotMatch(html, /Gate Passed|Class Balance|VALIDATED_ML/);
  });
  it('keeps recorded recovery results reachable without publishing a zero revenue forecast', () => {
    const Page = load('app/dashboard/analytics/page.tsx', 'default');
    const html = renderToStaticMarkup(React.createElement(Page));
    assertUnavailable(html);
    assert.match(html, /href="\/dashboard\/recovery\/results"/);
    assert.doesNotMatch(html, /Projected Revenue|Pipeline Health|Revenue Forecast/);
  });
});


describe('Recorded revenue availability in actual components', () => {
  it('renders unavailable advanced reports with recorded results reachable', () => {
    const Page = load('app/dashboard/revenue-intelligence/page.tsx', 'default');
    const html = renderToStaticMarkup(React.createElement(Page));
    assert.match(html, /Revenue reports unavailable/);
    assert.match(html, /href="\/dashboard\/recovery\/results"/);
    assert.doesNotMatch(html, /100%|Verified Realized Income|Overall Win Rate|Recompute/);
  });
  it('does not aggregate mixed-currency contact budgets into a pipeline amount or AI rate', () => {
    const Cards = load('components/dashboard/StatsCards.tsx', 'default');
    const leads = [
      {id:'synthetic-usd',score:'hot',status:'converted',budget_max:100000,budget_currency:'USD'},
      {id:'synthetic-inr',score:'warm',status:'qualified',budget_max:100000,budget_currency:'INR'},
    ];
    const html = renderToStaticMarkup(React.createElement(Cards, {leads}));
    assert.match(html, /PIPELINE AMOUNT/);
    assert.match(html, /Unavailable/);
    assert.match(html, /Recorded statuses; outcomes unverified/);
    assert.doesNotMatch(html, /200,000|200000|\u20b9|AI QUALIFICATION|auto-qualified|READY NOW/);
  });
  it('does not turn an empty contact set into zero currency or a qualification rate', () => {
    const Cards = load('components/dashboard/StatsCards.tsx', 'default');
    const html = renderToStaticMarkup(React.createElement(Cards, {leads:[]}));
    assert.match(html, /LOADED CONTACTS/);
    assert.match(html, /Unavailable/);
    assert.doesNotMatch(html, /\u20b9|AED|INR|AI QUALIFICATION|auto-qualified|100%/);
  });
});
