'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { TableauNLQueryBar } from '@/components/analytics/TableauNLQueryBar';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { api } from '@/lib/api-client';

type Summary = Awaited<ReturnType<typeof api.bi.getExecutiveSummary>>;

export default function ExecutiveAnalyticsPage() {
  const [loading, setLoading] = useState(true);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sequence = useRef(0);
  const fetchSummary = useCallback(async () => {
    const request = ++sequence.current;
    setLoading(true); setSummary(null); setError(null);
    try {
      const data = await api.bi.getExecutiveSummary();
      if (request === sequence.current) setSummary(data);
    } catch (failure) {
      if (request === sequence.current) setError(failure instanceof Error ? failure.message : 'Recorded analytics are unavailable.');
    } finally {
      if (request === sequence.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchSummary();
    const changed = () => { void fetchSummary(); };
    window.addEventListener('wefylabs:org_changed', changed);
    return () => { sequence.current++; window.removeEventListener('wefylabs:org_changed', changed); };
  }, [fetchSummary]);

  const metric = (value: number | null | undefined, suffix = '') => loading ? 'Loading...' : error ? 'Unavailable' : value == null ? 'Unknown' : `${value.toLocaleString()}${suffix}`;
  const cards = [
    ['Recorded contacts', metric(summary?.lead_counts.total), 'Current contacts in this view'],
    ['Marked hot', metric(summary?.lead_counts.hot), 'Recorded CRM label; not a probability'],
    ['Qualified status share', metric(summary?.qualification_rate_pct, '%'), 'Current qualified rows / current contacts'],
    ['Marked converted', metric(summary?.lead_counts.converted), 'Recorded status; not verified revenue'],
  ];
  const financial = [
    ['Collected revenue', 'Payment reconciliation is unavailable.'],
    ['Deal pipeline value', 'Buyer budgets do not establish deal value.'],
    ['Acquisition cost', 'Acquisition spend and paid cohorts are unverified.'],
    ['Campaign ROI', 'Attributed spend and collected returns are unverified.'],
  ];

  return (
    <div className="p-4 sm:p-6 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold font-mono text-[#1A1A1A]">Recorded workspace analytics</h1>
          <p className="mt-1 text-sm text-[#6B6B6B]">Current CRM status counts, with financial evidence kept separate.</p>
        </div>
        <button onClick={() => { void fetchSummary(); }} disabled={loading}
          className="min-h-11 flex items-center gap-2 px-4 py-2 bg-white border border-[#D4D0C8] rounded-xl disabled:opacity-60"
          aria-label="Refresh recorded analytics">
          <RefreshCw aria-hidden="true" className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900">{error}</div>}
      <p role="status" className="text-xs text-[#6B6B6B]">
        {loading ? 'Loading recorded analytics...' : summary ? `${summary.statistics_scope === 'ASSIGNED_CONTACTS' ? 'Your assigned contacts' : 'Selected workspace contacts'}. Read at ${new Date(summary.as_of).toLocaleString()}.` : 'No analytics are available for this view.'}
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {cards.map(([label, value, note]) => <div key={label} className="bg-white border border-[#D4D0C8] p-4 rounded-2xl space-y-2">
          <h2 className="text-xs font-mono font-bold text-gray-600">{label}</h2>
          <p className="text-2xl font-bold font-mono text-[#1A1A1A]">{value}</p>
          <p className="text-xs text-gray-600">{note}</p>
        </div>)}
      </div>
      <p className="text-xs text-gray-600">A current status snapshot is not a conversion cohort, forecast or verified business outcome.</p>

      <section aria-labelledby="financial-evidence" className="space-y-3">
        <h2 id="financial-evidence" className="font-mono font-bold text-[#1A1A1A]">Financial evidence</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
          {financial.map(([label, note]) => <div key={label} className="bg-[#FAF7F2] border border-[#D4D0C8] p-4 rounded-2xl space-y-2">
            <h3 className="text-xs font-mono font-bold text-gray-600">{label}</h3>
            <p className="text-lg font-bold text-[#1A1A1A]">Unknown</p>
            <p className="text-xs text-gray-600">{note}</p>
          </div>)}
        </div>
      </section>

      <section aria-labelledby="recorded-checks" className="space-y-3">
        <h2 id="recorded-checks" className="font-mono font-bold flex items-center gap-2 text-[#1A1A1A]">
          <AlertTriangle aria-hidden="true" className="w-4 h-4 text-amber-600" /> Recorded-state checks
        </h2>
        {summary?.anomalies.length ? summary.anomalies.map(alert => <div key={alert.id} className="rounded-2xl border border-[#D4D0C8] bg-white p-4 space-y-2">
          <h3 className="text-sm font-bold">{alert.metric_name}</h3>
          <p className="text-sm text-gray-700">{alert.description}</p>
          <p className="text-xs text-gray-600">Cause: {alert.root_cause ?? 'Unknown'}</p>
          <p className="text-xs text-gray-700">{alert.action}</p>
        </div>) : <p className="rounded-2xl border border-[#D4D0C8] bg-white p-4 text-sm text-gray-600">
          {loading ? 'Loading recorded checks...' : error ? 'Recorded checks are unavailable.' : 'No matching hot/new contacts were recorded in this view. This check does not establish overall CRM health.'}
        </p>}
      </section>
      <TableauNLQueryBar />
    </div>
  );
}
