"use client";

import Link from 'next/link';
import { useEffect, useId, useRef, useState } from 'react';
import { api, getOrganizationId, getToken, type RecordedProfileDraft } from '@/lib/api-client';

interface LeadAutomationPanelProps { leadId: string; leadName?: string; initialStatus?: string; }

function isProfileDraft(value: unknown): value is RecordedProfileDraft {
  if (value === null || typeof value !== 'object') return false;
  const row = value as Record<string, unknown>;
  return typeof row.lead_id === 'string' && typeof row.message_body === 'string'
    && typeof row.message_subject === 'string' && row.draft_basis === 'RECORDED_PROFILE_ONLY'
    && row.send_permission === 'NOT_ESTABLISHED_BY_DRAFT' && row.ai_generated === false;
}

export function LeadAutomationPanel({ leadId, leadName = 'Contact' }: LeadAutomationPanelProps) {
  const titleId = useId();
  const sequence = useRef(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<{ lead: string; organization: string; data: RecordedProfileDraft } | null>(null);

  useEffect(() => {
    const clear = () => { sequence.current++; setDraft(null); setError(null); setLoading(false); };
    const storage = (event: StorageEvent) => {
      if (!event.key || ['wefylabs_org_id', 'beetlelabs_org_id', 'wefylabs_token', 'beetlelabs_token'].includes(event.key)) clear();
    };
    clear();
    window.addEventListener('wefylabs:org_changed', clear);
    window.addEventListener('storage', storage);
    return () => {
      sequence.current++;
      window.removeEventListener('wefylabs:org_changed', clear);
      window.removeEventListener('storage', storage);
    };
  }, [leadId]);

  const generate = async () => {
    const request = ++sequence.current;
    const organization = getOrganizationId();
    const principal = getToken();
    const current = () => request === sequence.current && organization === getOrganizationId() && principal === getToken();
    setLoading(true); setError(null); setDraft(null);
    try {
      const value: unknown = await api.followups.reengageLead(leadId);
      if (!current()) return;
      if (!isProfileDraft(value) || value.lead_id.toLowerCase() !== leadId.toLowerCase()) throw new Error('Recorded-profile draft unavailable.');
      setDraft({ lead: leadId, organization, data: value });
    } catch (failure) {
      if (current()) setError(failure instanceof Error ? failure.message : 'Recorded-profile draft unavailable.');
    } finally {
      if (request === sequence.current) {
        setLoading(false);
        if (!current()) { setDraft(null); setError(null); }
      }
    }
  };
  const visible = draft?.lead === leadId && draft.organization === getOrganizationId() ? draft.data : null;

  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-3" aria-label="Automation availability">
        <h3 className="text-base font-semibold text-amber-950">Automation state unavailable</h3>
        <p className="text-base text-amber-950">Review actions and recorded outcomes in supervised Recovery.</p>
        <Link href="/dashboard/recovery" prefetch={false} className="inline-flex rounded-lg bg-amber-950 px-4 py-2 text-base font-semibold text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-950">Open supervised Recovery</Link>
      </section>
      <section aria-labelledby={titleId} className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
        <h3 id={titleId} className="text-base font-semibold text-slate-950">Recorded profile draft for {leadName}</h3>
        <p className="text-base text-slate-700">Review this draft and confirm current contact permission before any outreach.</p>
        <button type="button" onClick={generate} disabled={loading || !leadId} aria-busy={loading}
          className="rounded-lg bg-slate-950 px-4 py-2 text-base font-semibold text-white disabled:opacity-60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-950">
          {loading ? 'Creating profile draft...' : 'Generate profile draft'}
        </button>
        {error && <p role="alert" className="text-base text-rose-800">{error}</p>}
        {visible && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 space-y-3">
          <p className="whitespace-pre-wrap break-words text-base text-slate-950">{visible.message_body}</p>
          <button type="button" onClick={() => setDraft(null)} className="rounded-lg border border-slate-400 px-3 py-2 text-base text-slate-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-950">Dismiss profile draft</button>
        </div>}
      </section>
    </div>
  );
}
