'use client';

import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { Check, ChevronRight, Play, RefreshCw, Workflow, X } from 'lucide-react';
import { api } from '@/lib/api-client';
import type { WorkflowDefinition, WorkflowGraph, WorkflowNode, WorkflowRun } from '@/lib/workflow-types';
import type { Lead } from '@/types';

const errorMessage = (error: unknown, fallback: string) => error instanceof Error ? error.message : fallback;
const label = (value: string) => value.replaceAll('_', ' ').toLowerCase();
const field = 'mt-1 w-full rounded-lg border border-[#D4D0C8] bg-white p-2.5';
const panel = 'rounded-2xl border border-[#D4D0C8] bg-white p-5 sm:p-6';

export default function AutomationsPage() {
  const [workflows, setWorkflows] = useState<WorkflowDefinition[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [graph, setGraph] = useState<WorkflowGraph | null>(null);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [run, setRun] = useState<WorkflowRun | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [name, setName] = useState('');
  const [taskTitle, setTaskTitle] = useState('');
  const [review, setReview] = useState(true);
  const [leadSearch, setLeadSearch] = useState('');
  const [leads, setLeads] = useState<Lead[]>([]);
  const [leadId, setLeadId] = useState('');
  const [leadError, setLeadError] = useState('');
  const listGeneration = useRef(0);
  const tenantGeneration = useRef(0);
  const runGeneration = useRef(0);

  const loadList = useCallback(async () => {
    const generation = ++listGeneration.current;
    setLoading(true); setError('');
    try {
      const data = await api.workflows.list();
      if (generation === listGeneration.current) setWorkflows(data);
    } catch (failure) {
      if (generation === listGeneration.current) setError(errorMessage(failure, 'Unable to load workflows.'));
    } finally {
      if (generation === listGeneration.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadList();
    const changeOrganization = () => {
      ++tenantGeneration.current; setBusy(false);
      ++runGeneration.current;
      setWorkflows([]); setSelectedId(''); setGraph(null); setRuns([]); setRun(null); setLeads([]); setLeadId('');
      setNotice(''); void loadList();
    };
    window.addEventListener('wefylabs:org_changed', changeOrganization);
    return () => { ++tenantGeneration.current; ++listGeneration.current; ++runGeneration.current; window.removeEventListener('wefylabs:org_changed', changeOrganization); };
  }, [loadList]);

  useEffect(() => {
    let active = true;
    ++runGeneration.current;
    setGraph(null); setRuns([]); setRun(null); setLeadId('');
    if (!selectedId) return;
    setDetailLoading(true); setError('');
    Promise.all([api.workflows.get(selectedId), api.workflows.runs(selectedId)]).then(([detail, history]) => {
      if (active) { setGraph(detail); setRuns(history); }
    }).catch(failure => { if (active) setError(errorMessage(failure, 'Unable to load workflow details.')); })
      .finally(() => { if (active) setDetailLoading(false); });
    return () => { active = false; };
  }, [selectedId]);

  useEffect(() => {
    let active = true;
    if (!selectedId) { setLeads([]); return; }
    setLeadError('');
    const timer = window.setTimeout(() => {
      api.getLeads({ search: leadSearch || undefined, limit: 25 }).then(data => {
        if (active) setLeads(data.items || data.data || []);
      }).catch(failure => { if (active) { setLeads([]); setLeadError(errorMessage(failure, 'Unable to load leads.')); } });
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
  }, [selectedId, leadSearch]);

  const saveDraft = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !taskTitle.trim() || busy) return;
    setBusy(true); setError(''); setNotice('');
    const tenantEpoch = tenantGeneration.current;
    const nodes: WorkflowNode[] = [{ id: 'start', type: 'TRIGGER', name: 'Manual start' }];
    if (review) nodes.push({ id: 'approval', type: 'APPROVAL', name: 'Manager review', title: 'Review task creation', description: taskTitle.trim() });
    nodes.push({ id: 'task', type: 'ACTION', name: 'Create task', action_key: 'crm.create_task', parameters: { title: taskTitle.trim() } }, { id: 'end', type: 'END', name: 'Complete' });
    try {
      const created = await api.workflows.create({ name: name.trim(), category: 'operations', trigger_type: 'Manual', nodes, edges: nodes.slice(1).map((node, index) => ({ source: nodes[index].id, target: node.id })) });
      if (tenantEpoch !== tenantGeneration.current) return;
      setWorkflows(previous => [created, ...previous]); setSelectedId(created.id);
      setName(''); setTaskTitle(''); setNotice('Draft saved. Review its steps before publishing.');
    } catch (failure) { if (tenantEpoch === tenantGeneration.current) setError(errorMessage(failure, 'Unable to save the draft.')); }
    finally { if (tenantEpoch === tenantGeneration.current) setBusy(false); }
  };

  const publish = async () => {
    if (!graph || busy) return;
    const tenantEpoch = tenantGeneration.current;
    setBusy(true); setError(''); setNotice('');
    try {
      const published = await api.workflows.publish(graph.id);
      if (tenantEpoch !== tenantGeneration.current) return;
      setGraph(previous => previous ? { ...previous, ...published } : null);
      setWorkflows(previous => previous.map(item => item.id === published.id ? published : item));
      setNotice('Workflow published. It can now be run for a selected lead.');
    } catch (failure) { if (tenantEpoch === tenantGeneration.current) setError(errorMessage(failure, 'Unable to publish this workflow.')); }
    finally { if (tenantEpoch === tenantGeneration.current) setBusy(false); }
  };

  const execute = async (test: boolean) => {
    if (!graph || !leadId || busy) return;
    const generation = ++runGeneration.current;
    setBusy(true); setError(''); setNotice('');
    try {
      const started = await api.workflows.execute(graph.id, leadId, test);
      if (generation === runGeneration.current) {
        setRun(started); setRuns(previous => [started, ...previous.filter(item => item.id !== started.id)]);
      }
    } catch (failure) { if (generation === runGeneration.current) setError(errorMessage(failure, 'Unable to start this workflow.')); }
    finally { if (generation === runGeneration.current) setBusy(false); }
  };

  const selectRun = async (id: string) => {
    const generation = ++runGeneration.current;
    setError('');
    try { const detail = await api.workflows.getRun(id); if (generation === runGeneration.current) setRun(detail); }
    catch (failure) { if (generation === runGeneration.current) setError(errorMessage(failure, 'Unable to load this run.')); }
  };

  const approvalId = run?.status === 'WAITING' ? run.node_executions?.find(item => item.status === 'WAITING' && item.node_id === run.current_node_id)?.output_snapshot.approval_id : undefined;
  const decide = async (decision: 'APPROVED' | 'REJECTED') => {
    if (typeof approvalId !== 'string' || !run || busy) return;
    const generation = ++runGeneration.current;
    setBusy(true); setError('');
    try {
      await api.workflows.decideApproval(approvalId, decision);
      const updated = await api.workflows.getRun(run.id);
      if (generation === runGeneration.current) { setRun(updated); setRuns(previous => previous.map(item => item.id === updated.id ? updated : item)); }
    } catch (failure) { if (generation === runGeneration.current) setError(errorMessage(failure, 'Unable to record this decision.')); }
    finally { if (generation === runGeneration.current) setBusy(false); }
  };

  return <div className="mx-auto max-w-7xl space-y-6 p-4 sm:p-6 text-[#1A1A1A]">
    <header className="flex items-start justify-between gap-4">
      <div><p className="text-xs uppercase tracking-widest text-[#6B6B6B]">Operations</p><h1 className="mt-2 text-2xl font-semibold">Workflow automation</h1><p className="mt-2 text-sm text-[#6B6B6B]">Create task workflows, review approvals and follow recorded runs.</p></div>
      <button type="button" onClick={() => void loadList()} disabled={loading || busy} aria-label="Refresh workflows" className="rounded-xl border border-[#D4D0C8] p-3 disabled:opacity-50"><RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} /></button>
    </header>
    {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
    {notice && <div role="status" className="rounded-xl border border-lime-300 bg-lime-50 p-4 text-sm">{notice}</div>}
    <div className="grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
      <aside className="space-y-6">
        <form onSubmit={saveDraft} className="space-y-4 rounded-2xl border border-[#D4D0C8] bg-[#FAF7F2] p-5">
          <h2 className="font-semibold">New task workflow</h2>
          <label className="block text-sm">Workflow name<input required maxLength={255} value={name} onChange={event => setName(event.target.value)} className={field} /></label>
          <label className="block text-sm">Task title<input required maxLength={255} value={taskTitle} onChange={event => setTaskTitle(event.target.value)} className={field} /></label>
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={review} onChange={event => setReview(event.target.checked)} className="mt-1" />Require approval before creating the task</label>
          <button disabled={busy || !name.trim() || !taskTitle.trim()} className="btn-lime w-full px-4 py-2.5 text-sm disabled:opacity-50">Save draft</button>
        </form>
        <section aria-label="Saved workflows" className="space-y-3">
          <h2 className="font-semibold">Saved workflows</h2>
          {loading ? <p role="status" className="text-sm text-[#6B6B6B]">Loading workflows…</p> : workflows.length === 0 && !error ? <p className="text-sm text-[#6B6B6B]">Your saved drafts and published workflows will appear here.</p> : workflows.map(item =>
            <button key={item.id} type="button" disabled={busy} aria-pressed={item.id === selectedId} onClick={() => setSelectedId(item.id)} className={`w-full rounded-xl border p-4 text-left disabled:opacity-50 ${item.id === selectedId ? 'border-[#1A1A1A] bg-white' : 'border-[#D4D0C8] bg-white/50'}`}>
              <span className="block text-xs capitalize text-[#6B6B6B]">{label(item.status)}{!item.is_active ? ' · paused' : ''}</span><span className="mt-1 block text-sm font-semibold">{item.name}</span>
            </button>)}
        </section>
      </aside>
      <main className="min-w-0 space-y-6">
        {!selectedId ? <div className="flex min-h-72 flex-col items-center justify-center rounded-2xl border border-dashed border-[#D4D0C8] p-8 text-center"><Workflow className="mb-4 h-8 w-8 text-[#6B6B6B]" /><h2 className="font-semibold">Choose a workflow</h2><p className="mt-2 text-sm text-[#6B6B6B]">Open a saved workflow or create your first task workflow.</p></div> : detailLoading ? <p role="status">Loading steps and run history…</p> : graph && <>
          <section className={panel}>
            <div className="flex flex-wrap items-start justify-between gap-4"><div><h2 className="text-lg font-semibold">{graph.name}</h2><p className="mt-1 text-sm capitalize text-[#6B6B6B]">{label(graph.status)} · Version {graph.version_number}</p></div>{graph.status === 'DRAFT' && <button type="button" onClick={() => void publish()} disabled={busy} className="btn-lime px-4 py-2 text-sm disabled:opacity-50">Publish workflow</button>}</div>
            <ol className="mt-6 space-y-3">{graph.nodes.map(node => <li key={node.id} className="rounded-xl border border-[#E8E4DC] p-4">
              <p className="text-xs uppercase tracking-wide text-[#6B6B6B]">{label(node.type)}</p><h3 className="mt-1 text-sm font-medium">{node.name || node.title || label(node.type)}</h3>
              {typeof node.parameters?.title === 'string' && <p className="mt-1 text-sm">{node.parameters.title}</p>}
              {graph.edges.filter(edge => edge.source === node.id).map((edge, index) => <p key={`${edge.target}-${index}`} className="mt-2 flex items-center gap-1 text-xs text-[#6B6B6B]"><ChevronRight className="h-3 w-3" />{edge.label || edge.condition || 'Next'}: {graph.nodes.find(step => step.id === edge.target)?.name || edge.target}</p>)}
            </li>)}</ol>
          </section>
          <section className={`${panel} space-y-4`}>
            <h2 className="font-semibold">Run for a lead</h2>
            <div className="grid gap-3 sm:grid-cols-2"><label className="text-sm">Search leads<input value={leadSearch} onChange={event => setLeadSearch(event.target.value)} placeholder="Name or phone" className={field} /></label><label className="text-sm">Select lead<select value={leadId} onChange={event => setLeadId(event.target.value)} className={field}><option value="">Choose a lead</option>{leads.map(lead => <option key={lead.id} value={lead.id}>{lead.name || lead.phone}</option>)}</select></label></div>
            {leadError && <p role="alert" className="text-sm text-red-700">{leadError}</p>}
            <div className="flex flex-wrap gap-3"><button type="button" disabled={busy || !leadId || graph.status !== 'PUBLISHED' || !graph.is_active} onClick={() => void execute(false)} className="btn-lime flex items-center gap-2 px-4 py-2.5 text-sm disabled:opacity-50"><Play className="h-4 w-4" />Run workflow</button><button type="button" disabled={busy || !leadId} onClick={() => void execute(true)} className="rounded-xl border border-[#D4D0C8] px-4 py-2.5 text-sm disabled:opacity-50">Test without actions</button></div>
            {graph.status !== 'PUBLISHED' && <p className="text-xs text-[#6B6B6B]">Publish this draft before running its actions.</p>}
          </section>
          <section className={panel}>
            <h2 className="font-semibold">Run history</h2>
            {runs.length === 0 ? <p className="mt-3 text-sm text-[#6B6B6B]">No runs recorded for this workflow.</p> : <div className="mt-3 flex flex-wrap gap-2">{runs.map(item => <button key={item.id} type="button" onClick={() => void selectRun(item.id)} disabled={busy} aria-pressed={run?.id === item.id} className={`rounded-lg border px-3 py-2 text-left text-xs disabled:opacity-50 ${run?.id === item.id ? 'border-[#1A1A1A]' : 'border-[#D4D0C8]'}`}><span className="capitalize">{label(item.status)}</span>{item.is_test_run ? ' · test' : ''}<span className="mt-1 block text-[#6B6B6B]">{new Date(item.started_at).toLocaleString()}</span></button>)}</div>}
            {run && <div className="mt-5 border-t border-[#E8E4DC] pt-5">
              <h3 className="text-sm font-semibold capitalize">{label(run.status)}{run.is_test_run ? ' · test run' : ''}</h3>
              {run.error_message && <p role="alert" className="mt-2 text-sm text-red-700">{run.error_message}</p>}
              {typeof approvalId === 'string' && <div className="mt-4 rounded-xl bg-[#FAF7F2] p-4"><p className="text-sm font-medium">Approval required</p><p className="mt-1 text-xs text-[#6B6B6B]">Approve to continue this run, or reject to stop it.</p><div className="mt-3 flex gap-3"><button type="button" disabled={busy} onClick={() => void decide('APPROVED')} className="btn-lime flex items-center gap-1 px-3 py-2 text-sm disabled:opacity-50"><Check className="h-4 w-4" />Approve</button><button type="button" disabled={busy} onClick={() => void decide('REJECTED')} className="flex items-center gap-1 rounded-lg border border-[#D4D0C8] px-3 py-2 text-sm disabled:opacity-50"><X className="h-4 w-4" />Reject</button></div></div>}
              <ol className="mt-4 space-y-2">{run.node_executions?.map(step => <li key={step.id} className="flex items-start justify-between gap-3 rounded-lg border border-[#E8E4DC] p-3 text-sm"><span>{step.node_name}{step.error_details && <span className="mt-1 block text-xs text-red-700">{step.error_details}</span>}</span><span className="shrink-0 text-xs capitalize text-[#6B6B6B]">{label(step.status)}</span></li>)}</ol>
            </div>}
          </section>
        </>}
      </main>
    </div>
  </div>;
}
