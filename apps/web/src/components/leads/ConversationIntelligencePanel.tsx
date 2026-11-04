'use client';
import { useEffect, useRef, useState } from 'react';
import { BrainCircuit, RefreshCw } from 'lucide-react';
import { api } from '@/lib/api-client';
type Analysis = {
  intents?: { intent: string; confidence?: number; evidence?: string }[];
  buying_signal?: { level: string; confidence?: number; evidence?: string };
  objections?: { category: string; evidence?: string }[];
  qualification_update?: { budget_min?: number | string | null; budget_max?: number | string | null; budget_currency?: string | null; timeline?: string | null; location?: string | null };
  next_best_action_suggested?: string | null;
  requires_human_handoff?: boolean;
  draft_response?: string | null;
};
export default function ConversationIntelligencePanel({ leadId, leadName }: { leadId: string; leadName?: string }) {
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [input, setInput] = useState('');
  const [draft, setDraft] = useState('');
  const [channel, setChannel] = useState('webchat');
  const [busy, setBusy] = useState<'analyze' | 'send' | null>(null);
  const running = useRef(false);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  useEffect(() => { setAnalysis(null); setInput(''); setDraft(''); setError(''); setFeedback(''); }, [leadId]);
  async function analyze(event: React.FormEvent) {
    event.preventDefault(); if (running.current || !input.trim()) return;
    running.current = true; setBusy('analyze'); setError(''); setFeedback('');
    try {
      const result = await api.conversationIntelligence.analyze(leadId, input.trim()) as Analysis;
      if (!result || !Array.isArray(result.intents) || !result.buying_signal) throw new Error('The analysis response was incomplete. Please try again.');
      setAnalysis(result); setDraft(result.draft_response || ''); setFeedback('Response analyzed. Review the extracted facts and suggested reply.');
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'Analysis failed. Your text is still here.'); }
    finally { running.current = false; setBusy(null); }
  }
  async function approve() {
    if (running.current || !draft.trim()) return;
    running.current = true; setBusy('send'); setError(''); setFeedback('');
    try {
      const result = await api.conversationIntelligence.approveReply(leadId, draft.trim(), channel);
      const execution = result?.execution;
      const status = String(execution?.status || result?.status || '').toUpperCase();
      if (!['SENT', 'QUEUED', 'COMPLETED'].includes(status)) throw new Error('Delivery was not confirmed. Check channel configuration, consent and approval requirements before retrying.');
      setFeedback(status === 'SENT' ? 'Message sent via ' + execution.channel + '.' : status === 'QUEUED' ? 'Message queued via ' + execution.channel + '.' : 'Action completed via ' + execution.channel + '.');
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'Delivery failed. Your draft has been kept.'); }
    finally { running.current = false; setBusy(null); }
  }
  const facts = analysis?.qualification_update;
  const budget = [facts?.budget_min, facts?.budget_max].filter(value => value !== null && value !== undefined);
  const budgetText = budget.length ? budget.map(value => Number(value).toLocaleString()).join(' – ') + (facts?.budget_currency ? ' ' + facts.budget_currency : ' (currency not recorded)') : 'Not recorded';
  return <section className="rounded-2xl border border-[var(--warm-border)] p-5 bg-[var(--card)] space-y-5" aria-label="Conversation insights">
    <div className="flex items-start gap-3"><BrainCircuit size={21} aria-hidden="true" /><div><h3 className="font-semibold text-base">Conversation insights</h3><p className="text-xs text-[var(--ink-secondary)] mt-1">Analyze a customer response and review its evidence before taking action.</p></div></div>
    {!analysis ? <p className="text-sm text-[var(--ink-muted)] py-3">No response has been analyzed in this view. Enter the customer's actual words below to begin.</p> : <>
      {analysis.requires_human_handoff && <p role="status" className="text-sm font-semibold text-amber-800">Human follow-up required</p>}
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
        <div><dt className="text-xs text-[var(--ink-muted)]">Detected intent</dt><dd className="font-semibold mt-1">{analysis.intents?.map(item => item.intent).join(', ') || 'Not recorded'}</dd></div>
        <div><dt className="text-xs text-[var(--ink-muted)]">Buying signal</dt><dd className="font-semibold mt-1">{analysis.buying_signal?.level || 'Not recorded'}</dd></div>
        <div><dt className="text-xs text-[var(--ink-muted)]">Stated budget</dt><dd className="font-semibold mt-1">{budgetText}</dd></div>
        <div><dt className="text-xs text-[var(--ink-muted)]">Detected objections</dt><dd className="font-semibold mt-1">{analysis.objections?.map(item => item.category).join(', ') || 'None detected in this response'}</dd></div>
      </dl>
      {analysis.buying_signal?.evidence && <p className="text-sm leading-6 border-l-2 border-[var(--warm-border)] pl-3">Evidence: {analysis.buying_signal.evidence}</p>}
      {analysis.next_best_action_suggested && <p className="text-sm">Suggested next action: <strong>{analysis.next_best_action_suggested}</strong></p>}
      {draft && <div className="border-t border-[var(--warm-border)] pt-5 space-y-3"><label htmlFor={'reply-' + leadId} className="text-sm font-semibold">Review reply for {leadName || 'this lead'}</label><textarea id={'reply-' + leadId} value={draft} onChange={event => setDraft(event.target.value)} rows={4} className="w-full rounded-lg border border-[var(--warm-border)] bg-white p-3 text-sm" /><label className="text-sm flex flex-wrap gap-3 items-center">Delivery channel<select value={channel} onChange={event => setChannel(event.target.value)} className="rounded-lg border border-[var(--warm-border)] p-2 bg-white"><option value="webchat">Web chat</option><option value="whatsapp">WhatsApp</option><option value="email">Email</option></select></label><button type="button" disabled={busy !== null || !draft.trim()} onClick={approve} className="btn-outline disabled:opacity-50">{busy === 'send' ? 'Submitting…' : 'Approve delivery'}</button></div>}
    </>}
    <form onSubmit={analyze} className="border-t border-[var(--warm-border)] pt-4 space-y-3"><label htmlFor={'response-' + leadId} className="text-sm font-semibold">Customer response to analyze</label><textarea id={'response-' + leadId} value={input} onChange={event => setInput(event.target.value)} required maxLength={10000} rows={3} placeholder="Paste the customer's actual response" className="w-full bg-white border border-[var(--warm-border)] rounded-lg p-3 text-sm" /><p className="text-xs leading-5 text-[var(--ink-muted)]">Analysis can update qualification facts. Review the result before approving delivery.</p><button type="submit" disabled={busy !== null || !input.trim()} className="btn-outline gap-2 disabled:opacity-50"><RefreshCw size={14} className={busy === 'analyze' ? 'animate-spin' : ''} aria-hidden="true" />{busy === 'analyze' ? 'Analyzing…' : 'Analyze response'}</button></form>
    {error && <p role="alert" className="rounded-lg bg-red-50 border border-red-200 p-3 text-sm text-red-700">{error}</p>}
    {feedback && <p role="status" className="text-sm text-[var(--ink-secondary)]">{feedback}</p>}
  </section>;
}
