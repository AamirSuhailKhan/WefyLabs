'use client';

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { api, getApiBase, getOrganizationId, getToken } from '@/lib/api-client';
import { isRecoveryPreview } from '@/lib/application-profile';
import { recoveryContext, recoveryRequest, requireCurrentRecoveryContext, serverRecoveryContext, subscribeRecoveryContext } from '@/lib/recovery-context';
import PermissionedImport from './PermissionedImport';

export type Contact = {
  id: string; name: string | null; status: string; pipeline_stage: string | null;
  owner_id: string; last_recorded_message_at: string | null; buyer_reply_evidence: 'NOT_EVALUATED'; created_at: string;
  source: string; budget_min: number | null; budget_max: number | null; currency: string | null;
  property_type: string | null; locations: string[]; pending_reviews?: number; email?: string; phone?: string;
};
type Decision = { action_id: string; draft_message_body: string; recommended_channel: string; reason: string };
type Proposal = { id: string; status: string; body: string; reviewed_by: string | null; reviewed_at: string | null; expires_at: string; decision: Decision };
type Detail = { lead: Contact; consent: Record<string, { permitted: boolean; status: string; reason: string }>;
  messages: { id: string; direction: string; body: string; channel: string; status: string; at: string; provider_id: string | null }[];
  proposals: Proposal[]; as_of: string; timeline_partial: boolean; live_external_actions_enabled: boolean; local_simulation_enabled: boolean };
type Queue = { items: Contact[]; total: number; page: number; page_size: number; as_of: string;
  workspace: { id: string; name: string; role: string }; live_external_actions_enabled: boolean; local_simulation_enabled: boolean; quota_status: string };
function queueMatchesWorkspace(value: Queue): boolean { return value.workspace?.id === getOrganizationId(); }
type Visit = { id: string; lead_id: string; title: string; status: string; start_utc: string; end_utc: string;
  customer_timezone: string; buyer_confirmation_status: string; attendance_status: string; calendar_sync_status: string };
type Results = { cohort_start: string; cohort_end: string; as_of: string; definitions: string;
  contacts: number; messages_attempted: number; messages_accepted_only: number; messages_sent_or_better: number;
  messages_failed_or_suppressed: number; messages_unknown: number; contacts_with_confirmed_send: number;
  contacts_with_any_recorded_reply: number; booked_visits: number; buyer_confirmed_visits: number | null;
  independently_verified_attendance: number | null; provider_cost: number | null; roi: number | null; limitations: string[];
  is_demo_workspace: boolean; simulation: { messages_accepted: number; buyer_fixture_replies: number; booked_visits: number } };
type Match = { property_id: string; title: string; price: number; currency: string; status: string;
  inventory_verified: boolean; why_matches: string[]; locality: string | null; city: string | null };

async function request<T>(path: string, body?: object, signal?: AbortSignal): Promise<T> {
  return recoveryRequest<T>(path, { method: body ? 'POST' : 'GET', body: body ? JSON.stringify(body) : undefined,
    cache: 'no-store', signal: signal ?? AbortSignal.timeout(20000) });
}
function message(error: unknown): string {
  const value = error as { status?: number; message?: string; name?: string };
  if (value.name === 'AbortError' || value.name === 'TimeoutError') return 'The request timed out. Refresh the record before retrying; the server may have recorded the action.';
  if (value.status === 403) return 'Access denied. Your current workspace membership or role does not allow this action.';
  if (value.status === 404) return 'This record is unavailable in your current workspace. Return to the queue and refresh.';
  if (value.status === 409) return value.message || 'The record changed. Refresh and review the current version.';
  if (value.status === 429) return 'The request or plan limit has been reached. Wait and review your workspace limits.';
  return value.message || 'The request could not be confirmed. Refresh the record before retrying an action.';
}
export function useRecovery<T>(path: string, validate?: (value: T) => boolean) {
  const context = useSyncExternalStore(subscribeRecoveryContext, recoveryContext, serverRecoveryContext);
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision(value => value + 1), []);
  const key = JSON.stringify([context, path, revision]);
  const [result, setResult] = useState<{ key: string; data: T | null; error: string; loading: boolean }>({ key: '', data: null, error: '', loading: true });
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    if (!context || !getToken() || !getOrganizationId()) {
      setResult({ key, data: null, error: 'Choose a current workspace before requesting records.', loading: false });
      return;
    }
    setResult({ key, data: null, error: '', loading: true });
    const timer = setTimeout(() => controller.abort(), 20000);
    request<T>(path, undefined, controller.signal).then(value => {
      if (validate && !validate(value)) throw new Error('The workspace response could not be verified. Refresh current memberships.');
      if (active && context === recoveryContext()) setResult({ key, data: value, error: '', loading: false });
    }).catch(error => {
      if (active && context === recoveryContext()) setResult({ key, data: null, error: message(error), loading: false });
    }).finally(() => clearTimeout(timer));
    return () => { active = false; clearTimeout(timer); controller.abort(); };
  }, [path, key, context, validate]);
  useEffect(() => {
    window.addEventListener('online', reload);
    return () => window.removeEventListener('online', reload);
  }, [reload]);
  return { data: result.key === key ? result.data : null, error: result.key === key ? result.error : '', loading: result.key !== key || result.loading, reload };
}
export function formatTime(value: string | null, zone?: string): string {
  if (!value) return 'Not recorded';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Unknown time';
  try { return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short', timeZone: zone }); }
  catch { return date.toISOString(); }
}
export function State({ loading, error, reload }: { loading: boolean; error: string; reload: () => void }) {
  if (error) return <div role="alert" className="rescue-alert"><p>{error}</p><button onClick={reload}>Refresh current records</button></div>;
  if (loading) return <p role="status" className="rescue-empty">Loading current workspace records…</p>;
  return null;
}
export function Tag({ children }: { children: React.ReactNode }) { return <span className="rescue-tag">{children}</span>; }
export function RecoveryNav() {
  const pathname = usePathname();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);
  const routes = [['/dashboard/recovery', 'Recovery queue'], ['/dashboard/recovery/visits', 'Visits & evidence'], ['/dashboard/recovery/results', 'Results & trust']];
  return <header className="rescue-topbar"><Link href="/dashboard/recovery" className="rescue-brand">wefylabs<span>Supervised recovery</span></Link>
    <nav aria-label="Recovery workspace">{routes.map(([href, label]) => <Link key={href} href={href} aria-current={pathname === href ? 'page' : undefined}>{label}</Link>)}</nav>
    {isRecoveryPreview() ? <button className="rescue-settings" disabled={leaving} onClick={async () => {
      const token = getToken(); setLeaving(true);
      try { await api.auth.logout(); if (!getToken() || getToken() === token) router.replace('/login'); }
      finally { setLeaving(false); }
    }}>{leaving ? 'Signing out…' : 'Sign out'}</button> : <Link href="/dashboard/settings" className="rescue-settings">Workspace settings</Link>}</header>;
}
export function Workspace({ title, eyebrow, children }: { title: string; eyebrow: string; children: React.ReactNode }) {
  const [offline, setOffline] = useState(false);
  useEffect(() => { const update = () => setOffline(!navigator.onLine); update(); window.addEventListener('online', update); window.addEventListener('offline', update);
    return () => { window.removeEventListener('online', update); window.removeEventListener('offline', update); }; }, []);
  return <div className="rescue-workspace"><div className="rescue-heading"><p className="rescue-eyebrow">{eyebrow}</p><h1>{title}</h1></div>
    {offline && <div role="alert" className="rescue-alert">You are offline. Reconnect and refresh before making a decision.</div>}{children}</div>;
}
export function QueueScreen() {
  const [search, setSearch] = useState(''); const [query, setQuery] = useState(''); const [page, setPage] = useState(1);
  const [importOpen, setImportOpen] = useState(false);
  const { data, loading, error, reload } = useRecovery<Queue>(`/recovery/queue?q=${encodeURIComponent(query)}&page=${page}`, queueMatchesWorkspace);
  const canImport = !!data && ['OWNER', 'ADMIN', 'MANAGER'].includes(data.workspace.role.toUpperCase());
  return <Workspace title="Every contact has a next step." eyebrow="01 / Owner recovery queue">
    <div className="rescue-toolbar"><form onSubmit={event => { event.preventDefault(); setPage(1); setQuery(search); }}><label htmlFor="recovery-search">Find a contact</label><div className="rescue-input-row"><input id="recovery-search" type="search" value={search} maxLength={100} onChange={event => setSearch(event.target.value)} placeholder="Name or phone" /><button type="submit">Search</button></div></form>
      <div className="rescue-actions"><button className="secondary" disabled={!canImport} aria-expanded={canImport && importOpen} onClick={() => setImportOpen(value => !value)}>Import permissioned CSV</button><button className="secondary" onClick={reload}>Refresh</button></div></div>
    {data && !canImport && <p className="rescue-note">An owner, admin or manager must attest permission before importing contacts.</p>}
    {importOpen && <div hidden={!canImport}><PermissionedImport key={getOrganizationId()} onComplete={reload} /></div>}
    <State loading={loading} error={error} reload={reload} />
    {data && <><div className="rescue-context"><span>{data.workspace.name} · {data.workspace.role}</span><Tag>{data.total} contacts in this view</Tag><Tag>{data.live_external_actions_enabled ? 'Live outreach enabled' : 'Live outreach paused'}</Tag><span>Updated {formatTime(data.as_of)}</span></div>
      {data.local_simulation_enabled && <p className="rescue-notice">Synthetic simulation workspace. Transport acknowledgements, contacts and visits here are simulated; no external messages are sent.</p>}
      <p className="rescue-note">Contacts with no recorded message time appear first, followed by the oldest recorded message times. These times do not establish buyer replies or permission to contact. Sending limits need verification before pilot activation.</p>
      <section className="rescue-panel" aria-label="Recovery contacts">{data.items.length === 0 ? <div className="rescue-empty"><h2>{query ? 'No matching contacts' : 'Your queue is empty'}</h2><p>{query ? 'Try a different name or phone.' : canImport ? 'Import a permissioned CSV to begin. Importing does not grant outreach consent.' : 'Ask your workspace manager to import and assign permissioned contacts.'}</p></div> : <div className="rescue-contact-list">{data.items.map(lead => <article key={lead.id} className="rescue-contact"><div><Tag>{lead.pipeline_stage || lead.status}</Tag><h2><Link href={`/dashboard/recovery/leads/${lead.id}`}>{lead.name || 'Unnamed contact'}</Link></h2><p>Recorded message time: {formatTime(lead.last_recorded_message_at)}</p></div><div><p>{lead.property_type || 'Property need unknown'}</p><p>{lead.currency && lead.budget_max != null ? `${lead.currency} ${lead.budget_max.toLocaleString()} maximum` : 'Budget currency or amount unknown'}</p><p>{lead.locations.join(', ') || 'Location needs qualification'}</p></div><div><Tag>{lead.pending_reviews || 0} pending reviews</Tag><p>Check consent in action review</p><Link className="rescue-button" href={`/dashboard/recovery/leads/${lead.id}`}>Review contact <span aria-hidden="true">↗</span></Link></div></article>)}</div>}</section>
      <div className="rescue-pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page} of {Math.max(1, Math.ceil(data.total / data.page_size))}</span><button className="secondary" disabled={page * data.page_size >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div></>}
  </Workspace>;
}
export function ReviewScreen({ leadId }: { leadId: string }) {
  const { data, loading, error, reload } = useRecovery<Detail>(`/recovery/leads/${encodeURIComponent(leadId)}`);
  const [body, setBody] = useState(''); const [busy, setBusy] = useState(false); const [notice, setNotice] = useState(''); const [actionError, setActionError] = useState('');
  const [matches, setMatches] = useState<Match[] | null>(null);
  const proposal = data?.proposals[0];
  useEffect(() => { setBody(proposal?.body || ''); }, [proposal?.id, proposal?.body]);
  useEffect(() => { setMatches(null); setNotice(''); setActionError(''); }, [leadId]);
  async function action(path: string, payload: object, success: string) {
    setBusy(true); setActionError(''); setNotice('');
    try { await request(path, payload); setNotice(success); reload(); } catch (error) { setActionError(message(error)); } finally { setBusy(false); }
  }
  const base = `/leads/${encodeURIComponent(leadId)}/sales-actions`;
  const expired = !!proposal && Date.parse(proposal.expires_at) <= Date.now();
  return <Workspace title={data?.lead.name || 'Contact & action review'} eyebrow="02 / Lead & action review">
    <Link className="rescue-back" href="/dashboard/recovery">← Back to recovery queue</Link><State loading={loading} error={error} reload={reload} />
    {notice && <p role="status" className="rescue-notice">{notice}</p>}{actionError && <p role="alert" className="rescue-alert">{actionError}</p>}
    {data && <><div className="rescue-context"><Tag>{data.lead.pipeline_stage || data.lead.status}</Tag><span>{data.lead.phone} {data.lead.email}</span><span>Updated {formatTime(data.as_of)}</span></div>
      <div className="rescue-two-col"><section className="rescue-panel"><div className="rescue-panel-heading"><h2>Review the next message</h2><Tag>Human approval required</Tag></div>
        <p>Approval covers this exact message and the current contact, conversation, policy and listing state. Reviews expire after 30 minutes.</p>
        <div className="rescue-consent">{Object.entries(data.consent).map(([channel, consent]) => <p key={channel}><strong>{channel}</strong> <Tag>{consent.status}</Tag><span>{consent.reason || (consent.permitted ? 'Permitted by current consent policy' : 'Outreach unavailable')}</span></p>)}</div>
        {!proposal ? <p className="rescue-empty">No saved proposal. Generate a draft, then review its content.</p> : <><div className="rescue-context"><Tag>{expired ? 'EXPIRED · new review needed' : proposal.status}</Tag><span>{proposal.decision.recommended_channel}</span></div><p>{proposal.decision.reason}</p>
          <label htmlFor="review-message">Exact message for approval</label><textarea id="review-message" rows={7} maxLength={4000} value={body} disabled={busy || proposal.status !== 'PENDING' || expired} onChange={event => setBody(event.target.value)} />
          <p className="rescue-note">{proposal.reviewed_by ? `Reviewed ${formatTime(proposal.reviewed_at)}. Approved content is locked.` : 'Check names, claims, recipient and consent before approval.'}</p></>}
        <div className="rescue-actions"><button disabled={busy} onClick={() => action(`${base}/evaluate`, {}, 'Current draft evaluated. Review the saved proposal below.')}>Generate current draft</button>
          {proposal && <><button disabled={busy || expired || proposal.status !== 'PENDING' || !body.trim()} onClick={() => action(`${base}/${proposal.id}/approve`, { custom_message_body: body }, 'Your review was saved for this exact message.')}>Approve exact message</button>
            <button className="secondary" disabled={busy || expired || proposal.status !== 'APPROVED' || (!data.live_external_actions_enabled && !data.local_simulation_enabled)} onClick={() => action(`${base}/${proposal.id}/queue`, {}, 'Approved message queued for the worker. Check its actual receipt status below.')}>{data.local_simulation_enabled ? 'Queue simulated message' : 'Queue approved message'}</button>
            <button className="secondary" disabled={busy || !['PENDING','APPROVED','DISPATCHING'].includes(proposal.status)} onClick={() => action(`${base}/${proposal.id}/cancel`, {}, 'Pending proposal cancelled. A completed provider handoff cannot be undone.')}>Cancel pending work</button></>}
          <button className="secondary" disabled={busy} onClick={() => action(`/leads/${leadId}/follow-up/pause`, {}, 'Automated follow-up paused for this contact.')}>Pause follow-up</button></div>
        {!data.live_external_actions_enabled && <p className="rescue-note">Live outreach is paused. {data.local_simulation_enabled ? 'This demo can queue a clearly simulated acknowledgement only.' : 'Approval alone does not send a message.'}</p>}</section>
      <section className="rescue-panel"><div className="rescue-panel-heading"><h2>Property fit</h2><Tag>Recorded listing evidence</Tag></div><p>Matching does not independently verify price, availability or listing rights. Unknown exchange rates cannot establish affordability.</p>
        <button className="secondary" disabled={busy} onClick={async () => { setBusy(true); setActionError(''); try { const value = await request<{ items: Match[] }>(`/leads/${leadId}/recommendations/generate`, { lead_id: leadId }); setMatches(value.items); } catch (error) { setActionError(message(error)); } finally { setBusy(false); } }}>Check eligible matches</button>
        {matches?.length === 0 && <p className="rescue-empty">No eligible matches. Qualify missing requirements or update inventory; rejected properties are not substituted.</p>}
        {matches?.map(match => <article key={match.property_id} className="rescue-match"><h3>{match.title}</h3><p>{match.currency} {match.price.toLocaleString()} · {match.locality || match.city || 'Location unknown'}</p><Tag>{match.status}</Tag><Tag>{match.inventory_verified ? 'Evidence supplied' : 'Independent verification needed'}</Tag><ul>{match.why_matches.map(reason => <li key={reason}>{reason}</li>)}</ul><Link className="rescue-button secondary" href={`/dashboard/recovery/visits?lead=${leadId}&property=${match.property_id}`}>{isRecoveryPreview() ? 'Review visit availability' : 'Plan a visit'}</Link></article>)}
        <h2 className="rescue-section-title">Contact need</h2><p>{data.lead.property_type || 'Property type unknown'} · {data.lead.locations.join(', ') || 'Location unknown'}</p><p>{data.lead.currency || 'Currency unknown'} {data.lead.budget_max?.toLocaleString() || 'Budget unknown'}</p></section></div>
      <section className="rescue-panel"><div className="rescue-panel-heading"><h2>Recorded conversation & receipts</h2><button className="secondary" onClick={reload}>Refresh receipts</button></div><p className="rescue-note">Accepted is a provider acknowledgement. It does not prove sent, delivered, read or attended.</p>
        {data.messages.length === 0 ? <p className="rescue-empty">No recorded messages yet.</p> : <ol className="rescue-timeline">{data.messages.map(msg => <li key={msg.id}><div><Tag>{msg.direction === 'inbound' ? 'Buyer reply' : msg.status}</Tag> <span>{msg.channel} · {formatTime(msg.at)}</span></div><p className="rescue-message">{msg.body}</p>{msg.provider_id && <small>Provider reference: {msg.provider_id}</small>}</li>)}</ol>}{data.timeline_partial && <p className="rescue-note">Showing the most recent 50 messages. Earlier history is omitted from this view.</p>}</section></>}
  </Workspace>;
}
export function VisitsScreen() {
  const [page, setPage] = useState(1);
  const { data, loading, error, reload } = useRecovery<{ items: Visit[]; total: number; page_size: number }>(`/recovery/visits?page=${page}`);
  const [leadId, setLeadId] = useState(''); const [propertyId, setPropertyId] = useState(''); const [slot, setSlot] = useState(''); const [busy, setBusy] = useState(false); const [actionError, setActionError] = useState(''); const [notice, setNotice] = useState('');
  const booking = useRef({ signature: '', key: '' });
  const [responseLink, setResponseLink] = useState(''); const [selectedVisit, setSelectedVisit] = useState('');
  const [evidenceNote, setEvidenceNote] = useState(''); const [evidenceKind, setEvidenceKind] = useState('AGENT_ATTENDED');
  const [history, setHistory] = useState<{ items: { id: string; kind: string; source: string; note: string | null; recorded_at: string; supersedes_id: string | null }[]; partial: boolean } | null>(null);
  const [correction, setCorrection] = useState('');
  useEffect(() => { const params = new URLSearchParams(window.location.search); setLeadId(params.get('lead') || ''); setPropertyId(params.get('property') || ''); }, []);
  async function book(event: React.FormEvent) { event.preventDefault(); setBusy(true); setActionError(''); setNotice('');
    const signature = JSON.stringify([leadId, propertyId, slot]);
    if (booking.current.signature !== signature) booking.current = { signature, key: crypto.randomUUID() };
    try { await request('/calendar/book', { lead_id: leadId, property_id: propertyId || undefined,
      slot_start_utc: new Date(slot).toISOString(), duration_minutes: 45, idempotency_key: booking.current.key }); setNotice('Appointment recorded. Buyer confirmation and calendar synchronization require separate evidence.'); reload(); }
    catch (error) { setActionError(message(error)); } finally { setBusy(false); } }
  async function createLink(visit: Visit, purpose: string) {
    setBusy(true); setActionError(''); setResponseLink('');
    try { const result = await request<{ response_path: string; is_simulated: boolean }>(`/calendar/bookings/${visit.id}/response-links`, { purpose });
      setResponseLink(window.location.origin + result.response_path); setNotice(`${result.is_simulated ? 'Simulation response link' : 'Buyer self-report link'} created. It has not been sent. It expires within 48 hours and can be used once.`);
    } catch (error) { setActionError(message(error)); } finally { setBusy(false); }
  }
  async function openEvidence(id: string) { setBusy(true); setActionError(''); setSelectedVisit(id); setCorrection(''); setHistory(null);
    try { setHistory(await request(`/calendar/bookings/${id}/evidence`)); } catch (error) { setActionError(message(error)); } finally { setBusy(false); } }
  async function recordEvidence(event: React.FormEvent) { event.preventDefault(); setBusy(true); setActionError('');
    try { await request(`/calendar/bookings/${selectedVisit}/evidence`, { kind: evidenceKind, note: evidenceNote, supersedes_id: correction || null });
      setEvidenceNote(''); setCorrection(''); setNotice('Agent evidence recorded with its source. Buyer reports and earlier evidence are preserved.'); reload(); await openEvidence(selectedVisit);
    } catch (error) { setActionError(message(error)); } finally { setBusy(false); } }
  return <Workspace title="A booking is the beginning." eyebrow="03 / Visits & evidence"><p className="rescue-intro">Keep appointment booking, buyer confirmation and attendance separate. Agent notes alone cannot prove that a buyer attended.</p>
    {notice && <p role="status" className="rescue-notice">{notice}</p>}{actionError && <p role="alert" className="rescue-alert">{actionError}</p>}
    {isRecoveryPreview() && <section className="rescue-panel"><h2>Appointment booking unavailable</h2><p>No calendar invitation or appointment can be created in Recovery preview. Existing visit evidence can be reviewed below.</p></section>}
    {responseLink && <section className="rescue-panel"><label htmlFor="buyer-response-link">One-use buyer response link · not sent</label><input id="buyer-response-link" value={responseLink} readOnly onFocus={event => event.target.select()} /><p className="rescue-note">Treat this link as private. A link response is a buyer self-report and cannot establish independent attendance.</p></section>}
    {leadId && !isRecoveryPreview() && <section className="rescue-panel"><h2>Plan this contact’s visit</h2><p>Choose the time in your device’s timezone: <strong>{Intl.DateTimeFormat().resolvedOptions().timeZone}</strong>. Availability is checked again on booking.</p><form className="rescue-booking" onSubmit={book}><label htmlFor="visit-start">Visit start<input id="visit-start" type="datetime-local" required value={slot} onChange={event => setSlot(event.target.value)} /></label><button disabled={busy || !slot} type="submit">Book 45-minute appointment</button><Link href={`/dashboard/recovery/leads/${leadId}`}>Back to contact</Link></form></section>}
    <State loading={loading} error={error} reload={reload} />{data && <section className="rescue-panel"><div className="rescue-panel-heading"><h2>{data.total} recorded visits</h2><button className="secondary" onClick={reload}>Refresh visits</button></div>
      {data.items.length === 0 ? <p className="rescue-empty">{isRecoveryPreview() ? 'No visits recorded. Appointment booking is unavailable in Recovery preview.' : 'No visits recorded. Open a contact, check eligible inventory and plan a visit.'}</p> : data.items.map(visit => <article key={visit.id} className="rescue-visit"><div><h3>{visit.title}</h3><p>{formatTime(visit.start_utc, visit.customer_timezone)} · {visit.customer_timezone}</p><Tag>{visit.status}</Tag><Link href={`/dashboard/recovery/leads/${visit.lead_id}`}>Open contact</Link><div className="rescue-actions"><button className="secondary" disabled={busy || visit.status === 'CANCELLED'} onClick={() => createLink(visit, 'CONFIRM_VISIT')}>Buyer confirmation link</button><button className="secondary" disabled={busy || visit.status === 'CANCELLED'} onClick={() => createLink(visit, 'REPORT_ATTENDANCE')}>Buyer attendance link</button><button className="secondary" disabled={busy} onClick={() => openEvidence(visit.id)}>Evidence & corrections</button></div></div><dl><dt>Buyer confirmation</dt><dd>{visit.buyer_confirmation_status.replaceAll('_', ' ')}</dd><dt>Attendance evidence</dt><dd>{visit.attendance_status.replaceAll('_', ' ')}</dd><dt>Calendar sync</dt><dd>{visit.calendar_sync_status.replaceAll('_', ' ')}</dd></dl></article>)}
      <div className="rescue-pagination"><button className="secondary" disabled={page === 1} onClick={() => setPage(value => value - 1)}>Previous</button><span>Page {page}</span><button className="secondary" disabled={page * data.page_size >= data.total} onClick={() => setPage(value => value + 1)}>Next</button></div></section>}
    {selectedVisit && <section className="rescue-panel"><h2>Evidence history & correction</h2><p>Agent reports remain agent reports. Contradictory buyer evidence creates a dispute; correcting an agent report keeps the original in history.</p>
      {history && <ol className="rescue-timeline">{history.items.map(item => <li key={item.id}><Tag>{item.kind.replaceAll('_',' ')}</Tag><p>{item.source} · {formatTime(item.recorded_at)}</p><p>{item.note || 'Buyer response recorded'}</p>{item.supersedes_id && <small>Correction of an earlier report</small>}</li>)}</ol>}
      {history?.partial && <p className="rescue-alert">History is partial. Review the complete evidence before making a decision.</p>}
      <form onSubmit={recordEvidence}><label htmlFor="agent-evidence-kind">Agent evidence type<select id="agent-evidence-kind" value={evidenceKind} onChange={event => setEvidenceKind(event.target.value)}><option value="AGENT_ATTENDED">Agent reports attended</option><option value="AGENT_NOT_ATTENDED">Agent reports did not attend</option><option value="DISPUTED">Disputed / needs investigation</option></select></label>
        <label htmlFor="evidence-correction">Correct an earlier agent report (optional)<select id="evidence-correction" value={correction} onChange={event => setCorrection(event.target.value)}><option value="">Append new evidence</option>{history?.items.filter(item => item.source === 'HUMAN_AGENT').map(item => <option key={item.id} value={item.id}>{item.kind} · {formatTime(item.recorded_at)}</option>)}</select></label>
        <label htmlFor="agent-evidence-note">What evidence supports this report?<textarea id="agent-evidence-note" rows={3} required maxLength={500} value={evidenceNote} onChange={event => setEvidenceNote(event.target.value)} /></label><button disabled={busy || !evidenceNote.trim()} type="submit">Record agent evidence</button></form></section>}
  </Workspace>;
}
export function ResultsScreen() {
  const today = new Date().toISOString().slice(0, 10);
  const [start, setStart] = useState(today.slice(0, 8) + '01'); const [end, setEnd] = useState(today);
  const [range, setRange] = useState({ start, end }); const [exportError, setExportError] = useState(''); const [exporting, setExporting] = useState(false);
  const exportRequest = useRef<{ signature: string; key: string } | null>(null);
  const query = `start=${encodeURIComponent(range.start)}&end=${encodeURIComponent(range.end)}`;
  const { data, loading, error, reload } = useRecovery<Results>(`/recovery/results?${query}`);
  async function download() { const context = recoveryContext(); setExporting(true); setExportError(''); try {
      const signature = `${getOrganizationId()}:${query}`;
      if (exportRequest.current?.signature !== signature) exportRequest.current = { signature, key: crypto.randomUUID() };
      const response = await fetch(`${getApiBase()}/recovery/results.csv?${query}`, { credentials: 'include', cache: 'no-store', signal: AbortSignal.timeout(20000), headers: { Authorization: `Bearer ${getToken()}`, 'X-WefyLabs-Organization-Id': getOrganizationId(), 'Idempotency-Key': exportRequest.current.key } });
      if (context !== recoveryContext()) await response.body?.cancel();
      requireCurrentRecoveryContext(context);
      if (!response.ok) { const body = await response.json().catch(() => null); const error = new Error(typeof body?.detail === 'string' ? body.detail : 'Export unavailable. Refresh your membership and cohort selection.') as Error & { status: number }; error.status = response.status; throw error; }
      const blob = await response.blob(); requireCurrentRecoveryContext(context);
      const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url; link.download = 'recovery-cohort.csv'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      exportRequest.current = null;
    } catch (error) { const value = error as { status?: number; message?: string }; setExportError(value.status === 429 ? value.message || 'Export allowance unavailable. Review your workspace allowance.' : message(error)); } finally { setExporting(false); } }
  const metrics: [string, number | null | undefined, string][] = data ? [
    ['Contacts in cohort', data.contacts, 'Contacts created in the selected UTC date window'],
    ['Confirmed contact', data.contacts_with_confirmed_send, 'Distinct contacts with a recorded sent, delivered or read message'],
    ['Any buyer reply', data.contacts_with_any_recorded_reply, `Distinct contacts / ${data.contacts} cohort contacts; not attributed to outreach`],
    ['Booked visits', data.booked_visits, 'Recorded appointments excluding cancelled and simulated appointments'],
    ['Buyer-confirmed visits', data.buyer_confirmed_visits, 'Requires separate buyer evidence'],
    ['Verified attendance', data.independently_verified_attendance, 'Requires independent attendance evidence'],
  ] : [];
  return <Workspace title="Numbers you can explain." eyebrow="04 / Results & trust"><form className="rescue-toolbar rescue-dates" onSubmit={event => { event.preventDefault(); setRange({ start, end }); }}><label htmlFor="cohort-start">Cohort start (UTC)<input id="cohort-start" type="date" required value={start} onChange={event => setStart(event.target.value)} /></label><label htmlFor="cohort-end">Cohort end (UTC)<input id="cohort-end" type="date" required value={end} min={start} onChange={event => setEnd(event.target.value)} /></label><button type="submit">Apply cohort</button><button type="button" className="secondary" disabled={!data || exporting} onClick={download}>Export aggregate CSV</button></form>
    <p className="rescue-note">Each generated CSV uses one export from your workspace allowance. Retrying an unchanged failed request returns the recorded file without using another export.</p>
    {exportError && <p role="alert" className="rescue-alert">{exportError}</p>}<State loading={loading} error={error} reload={reload} />{data && <>{data.is_demo_workspace && <p className="rescue-notice">Synthetic demo workspace. These records do not establish customer or market outcomes.</p>}<p className="rescue-note">{data.definitions} Updated {formatTime(data.as_of)}.</p><div className="rescue-metrics">{metrics.map(([label, value, basis]) => <section className="rescue-panel" key={label}><h2>{label}</h2><p className="rescue-number">{value == null ? 'Unknown' : value.toLocaleString()}</p><p>{basis}</p></section>)}</div><section className="rescue-panel"><h2>Message outcomes</h2><dl className="rescue-outcomes"><dt>Recorded outbound attempts</dt><dd>{data.messages_attempted}</dd><dt>Queued or accepted only</dt><dd>{data.messages_accepted_only}</dd><dt>Sent or better</dt><dd>{data.messages_sent_or_better}</dd><dt>Failed or suppressed</dt><dd>{data.messages_failed_or_suppressed}</dd><dt>Unconfirmed / needs reconciliation</dt><dd>{data.messages_unknown}</dd></dl><p>Provider cost: {data.provider_cost == null ? 'Unknown' : data.provider_cost}. Attributable ROI: {data.roi == null ? 'Not established' : data.roi}.</p><ul>{data.limitations.map(item => <li key={item}>{item}</li>)}</ul></section>{data.is_demo_workspace && <section className="rescue-panel"><h2>Local simulation evidence</h2><p>{data.simulation.messages_accepted} simulated acknowledgements · {data.simulation.buyer_fixture_replies} synthetic buyer replies · {data.simulation.booked_visits} simulated bookings.</p><p>These are excluded from real message and visit outcome counts. They do not establish delivery or attendance.</p></section>}</>}
  </Workspace>;
}
