'use client';

import { useEffect, useRef, useState } from 'react';
import { BarChart2, RefreshCw } from 'lucide-react';
import { api } from '@/lib/api-client';

type Snapshot = Awaited<ReturnType<typeof api.bi.askQuery>>;
interface Props { onExecuteQuery?: (query: string) => void; }

export function TableauNLQueryBar({ onExecuteQuery }: Props) {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const sequence = useRef(0);
  useEffect(() => {
    const changed = () => { sequence.current++; setResult(null); setError(null); setLoading(false); };
    window.addEventListener('wefylabs:org_changed', changed);
    return () => { sequence.current++; window.removeEventListener('wefylabs:org_changed', changed); };
  }, []);
  const load = async () => {
    const request = ++sequence.current;
    const query = 'Show current recorded contact counts';
    setLoading(true); setResult(null); setError(null);
    try {
      const data = await api.bi.askQuery(query);
      if (request === sequence.current) { setResult(data); onExecuteQuery?.(query); }
    } catch (failure) {
      if (request === sequence.current) setError(failure instanceof Error ? failure.message : 'Recorded counts are unavailable.');
    } finally {
      if (request === sequence.current) setLoading(false);
    }
  };

  return <section aria-labelledby="recorded-count-snapshot" className="bg-[#FAF7F2] border border-[#D4D0C8] rounded-2xl p-4 sm:p-5 space-y-4">
    <h2 id="recorded-count-snapshot" className="font-mono font-bold text-[#1A1A1A] flex items-center gap-2">
      <BarChart2 aria-hidden="true" className="w-4 h-4" /> Recorded contact snapshot
    </h2>
    <p className="text-sm text-gray-600">Natural language analysis is unavailable. You can load current recorded contact counts.</p>
    <button onClick={() => { void load(); }} disabled={loading} className="min-h-11 flex items-center gap-2 rounded-xl border border-[#D4D0C8] bg-white px-4 py-2 text-sm font-bold disabled:opacity-60">
      {loading && <RefreshCw aria-hidden="true" className="w-4 h-4 animate-spin" />}
      {loading ? 'Loading counts...' : 'Load recorded counts'}
    </button>
    {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    {result && <div className="space-y-3" role="status">
      <p className="text-xs text-gray-600">{result.explanation_markdown}</p>
      <dl className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {result.data_points.map(point => <div key={point.category} className="rounded-xl border border-[#D4D0C8] bg-white p-3">
          <dt className="text-xs text-gray-600">{point.category}</dt>
          <dd className="mt-1 font-mono font-bold text-[#1A1A1A]">{point.count.toLocaleString()}</dd>
        </div>)}
      </dl>
    </div>}
  </section>;
}
