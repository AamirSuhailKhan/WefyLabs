'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Bot, RefreshCw, ShieldAlert } from 'lucide-react';
import { aiGetLeadSessions, aiGetHistory, aiGetQualification, aiForceEscalate, AIAgentSession, AIConversationTurn, AIQualificationProfile } from '@/lib/api-client';

interface Props { leadId: string; leadName?: string | null; leadPhone?: string | null; }

export default function AIConversationTab(props: Props) {
  return <AIConversationWorkspace key={props.leadId} {...props} />;
}

function AIConversationWorkspace({ leadId }: Props) {
  const [sessions, setSessions] = useState<AIAgentSession[]>([]);
  const [selected, setSelected] = useState('');
  const [turns, setTurns] = useState<AIConversationTurn[]>([]);
  const [qualification, setQualification] = useState<AIQualificationProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const submitting = useRef(false);
  const request = useRef({ version: 0 }).current;

  const load = useCallback(async (preferred = '') => {
    const version = ++request.version;
    setLoading(true); setError(''); setTurns([]); setQualification(null);
    try {
      const recorded = await aiGetLeadSessions(leadId);
      if (version !== request.version) return;
      setSessions(recorded);
      const session = recorded.find(s => s.id === preferred) || recorded[0];
      setSelected(session?.id || '');
      if (session) {
        const [history, facts] = await Promise.all([
          aiGetHistory(session.id),
          aiGetQualification(session.id).catch((e: any) => { if (e.status === 404) return null; throw e; }),
        ]);
        if (version !== request.version) return;
        setTurns(history); setQualification(facts);
      }
    } catch (e: any) {
      if (version === request.version) setError(e.message || 'Conversation could not be loaded.');
    } finally { if (version === request.version) setLoading(false); }
  }, [leadId, request]);

  useEffect(() => { setSessions([]); setSelected(''); void load(); return () => { request.version++; }; }, [load, request]);
  const session = sessions.find(s => s.id === selected);
  const takeOver = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!session || !reason.trim() || submitting.current) return;
    submitting.current = true; setSaving(true); setError('');
    try {
      await aiForceEscalate(session.id, { reason: reason.trim(), priority: 'high' });
      setReason(''); await load(session.id);
    } catch (e: any) { setError(e.message || 'Handoff could not be recorded.'); }
    finally { submitting.current = false; setSaving(false); }
  };
  const money = (value?: number | null) => value == null ? 'Not recorded' :
    new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 }).format(value) + (qualification?.budget_currency ? ' ' + qualification.budget_currency : ' (currency not recorded)');

  return <section className="space-y-5 rounded-2xl border border-border bg-surface p-5" aria-label="AI conversation">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3"><Bot className="h-5 w-5" /><div>
        <h2 className="font-semibold">AI conversation</h2>
        <p className="text-sm text-text-muted">Recorded conversations and buyer requirements.</p>
      </div></div>
      <button type="button" onClick={() => void load(selected)} disabled={loading} className="btn-secondary" aria-label="Refresh AI conversation"><RefreshCw className={loading ? 'h-4 w-4 animate-spin' : 'h-4 w-4'} /></button>
    </div>
    {error && <div role="alert" className="rounded-lg border border-red-300 p-3 text-sm">{error}</div>}
    {loading ? <p role="status" className="text-sm text-text-muted">Loading recorded conversation…</p> : !session ?
      !error && <div className="rounded-xl bg-background p-6 text-center"><p className="font-medium">No AI conversation recorded</p><p className="mt-2 text-sm text-text-muted">Conversations appear here after a buyer contacts a connected channel. Manage messages and channel availability in your inbox.</p><a href="/dashboard/inbox" className="mt-4 inline-block underline">Open inbox</a></div> : <>
      <label className="block text-sm">Conversation<select aria-label="Conversation channel" value={selected} onChange={e => void load(e.target.value)} className="mt-1 block w-full rounded-lg border border-border bg-background p-2">{sessions.map(s => <option key={s.id} value={s.id}>{s.channel} · {s.current_state.replaceAll('_', ' ')} · {s.turn_count} turns</option>)}</select></label>
      <p className="text-sm">Status: <strong>{session.current_state.replaceAll('_', ' ')}</strong>{session.escalated && ' · Human handoff requested'}</p>
      {qualification && <dl className="grid grid-cols-2 gap-4 rounded-xl bg-background p-4 text-sm">
        <div><dt className="text-text-muted">Budget minimum</dt><dd>{money(qualification.budget_min)}</dd></div>
        <div><dt className="text-text-muted">Budget maximum</dt><dd>{money(qualification.budget_max)}</dd></div>
        <div><dt className="text-text-muted">Bedrooms</dt><dd>{qualification.bedrooms ?? 'Not recorded'}</dd></div>
        <div><dt className="text-text-muted">Locations</dt><dd>{qualification.preferred_locations?.join(', ') || 'Not recorded'}</dd></div>
        <div><dt className="text-text-muted">Timeline</dt><dd>{qualification.timeline || 'Not recorded'}</dd></div>
      </dl>}
      <div className="space-y-4" aria-label="Conversation history">{turns.length === 0 ? <p className="text-sm text-text-muted">No turns recorded for this conversation.</p> : turns.map(turn => <article key={turn.id} className="space-y-2 border-b border-border pb-4">
        {turn.customer_message && <div><p className="text-xs font-medium text-text-muted">Buyer</p><p className="whitespace-pre-wrap text-sm">{turn.customer_message}</p></div>}
        {turn.agent_response && <div><p className="text-xs font-medium text-text-muted">{turn.trigger === 'HUMAN_REPLY' ? 'Team member' : 'Assistant'}</p><p className="whitespace-pre-wrap text-sm">{turn.agent_response}</p></div>}
        <time className="text-xs text-text-muted" dateTime={turn.created_at}>{new Date(turn.created_at).toLocaleString()}</time>
      </article>)}</div>
      {!session.escalated && session.is_active && <form onSubmit={takeOver} className="space-y-2 border-t border-border pt-4">
        <label className="block text-sm">Reason for human handoff<input aria-label="Reason for human handoff" value={reason} onChange={e => setReason(e.target.value)} maxLength={1000} required className="mt-1 block w-full rounded-lg border border-border bg-background p-2" /></label>
        <button type="submit" disabled={saving || !reason.trim()} className="btn-secondary flex items-center gap-2"><ShieldAlert className="h-4 w-4" />{saving ? 'Recording handoff…' : 'Request human handoff'}</button>
      </form>}
    </>}
  </section>;
}
