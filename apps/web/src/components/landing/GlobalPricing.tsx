'use client';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowRight, Loader2, X } from 'lucide-react';
import { getApiBase } from '@/lib/api-client';
type Plan = { plan_id: string; name: string; amount_paise: number; period: string };
export default function GlobalPricing() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [period, setPeriod] = useState('monthly');
  const dialog = useRef<HTMLDialogElement>(null);
  const [form, setForm] = useState({ name: '', email: '', phone: '', company: '', message: '', allow_contact: false, _hp_trap: '' });
  const [submitting, setSubmitting] = useState(false);
  const submittingRef = useRef(false);
  const [submitted, setSubmitted] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    let disposed = false;
    const deadline = setTimeout(() => controller.abort(), 10000);
    setLoading(true); setLoadError(false);
    fetch(getApiBase() + '/billing/plans', { signal: controller.signal, cache: 'no-store' })
      .then(async response => {
        if (!response.ok) throw new Error('Catalog unavailable');
        const data: unknown = await response.json();
        if (!Array.isArray(data) || !data.every(plan => typeof plan.plan_id === 'string' && typeof plan.name === 'string' && Number.isSafeInteger(plan.amount_paise) && plan.amount_paise >= 0 && typeof plan.period === 'string')) throw new Error('Invalid catalog');
        setPlans(data);
      })
      .catch(() => { if (!disposed) setLoadError(true); })
      .finally(() => { clearTimeout(deadline); if (!disposed) setLoading(false); });
    return () => { disposed = true; clearTimeout(deadline); controller.abort(); };
  }, [attempt]);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (submittingRef.current) return;
    submittingRef.current = true; setSubmitting(true); setError('');
    try {
      const response = await fetch('/api/contact', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(form), signal: AbortSignal.timeout(15000) });
      const body = await response.json().catch(() => ({}));
      if (!response.ok || body.success !== true) throw new Error(typeof body.error === 'string' ? body.error : 'Your request could not be saved. Please try again.');
      setSubmitted(true);
    } catch (failure) {
      setError(failure instanceof Error && failure.name !== 'TimeoutError' ? failure.message : 'The request timed out. Your details are still here; please try again.');
    } finally { submittingRef.current = false; setSubmitting(false); }
  }
  const visiblePlans = plans.filter(plan => plan.period === period);
  return <section id="pricing" className="marketing-section mx-auto max-w-6xl px-5 sm:px-8" aria-labelledby="pricing-heading">
    <p className="marketing-eyebrow">PLANS FOR YOUR WORKSPACE</p>
    <h2 id="pricing-heading" className="marketing-heading mt-4">Start with a clearer working day.</h2>
    <p className="mt-4 max-w-2xl text-sm leading-7 text-[var(--ink-secondary)]">Current subscription prices from our billing catalog, shown in INR. New accounts receive a seven-day trial. Integrations require configuration; review plan limits in your workspace before subscribing.</p>
    <div className="inline-flex gap-2 mt-7 rounded-xl border border-[var(--warm-border)] p-1" aria-label="Billing period">
      {['monthly', 'annual'].map(value => <button key={value} type="button" aria-pressed={period === value} onClick={() => setPeriod(value)} className={'min-h-11 px-5 rounded-lg text-sm capitalize ' + (period === value ? 'bg-[var(--ink)] text-white' : '')}>{value}</button>)}
    </div>
    {loading ? <p role="status" className="mt-8 py-12">Loading current plans…</p> : loadError ? <div role="alert" className="marketing-surface p-6 mt-8"><p>Prices are temporarily unavailable.</p><button type="button" className="mt-4 underline underline-offset-4 text-sm" onClick={() => setAttempt(value => value + 1)}>Try again</button></div> : visiblePlans.length === 0 ? <p className="mt-8">No plans are listed for this billing period.</p> : <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 mt-8">{visiblePlans.map(plan => <article key={plan.plan_id} className="marketing-surface p-6 flex flex-col"><h3 className="font-semibold text-lg">{plan.name}</h3><p className="font-mono font-bold text-3xl mt-7">{new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(plan.amount_paise / 100)}</p><p className="text-sm text-[var(--ink-muted)] mt-2">{plan.period === 'annual' ? 'per year, billed annually' : 'per month'}</p><p className="text-sm leading-7 text-[var(--ink-secondary)] mt-6 mb-7">A connected workspace for real estate operations. Review plan entitlements and provider availability before purchasing.</p><Link href="/register" className="btn-outline mt-auto gap-2 justify-center">CREATE ACCOUNT <ArrowRight size={15} aria-hidden="true" /></Link></article>)}</div>}
    <div className="mt-8 flex flex-col sm:flex-row sm:items-center justify-between gap-5 border-t border-[var(--warm-border)] pt-7"><p className="text-sm text-[var(--ink-secondary)]">Need help planning a team workspace?</p><button type="button" onClick={() => { setError(''); dialog.current?.showModal(); }} className="btn-outline self-start">REQUEST A QUOTE</button></div>
    <dialog ref={dialog} className="w-[calc(100%_-_2rem)] max-w-lg max-h-[90dvh] overflow-y-auto rounded-2xl border border-[var(--warm-border)] bg-[var(--card)] p-6 sm:p-8 backdrop:bg-black/40" aria-labelledby="quote-title">
      <div className="flex items-center justify-between gap-4"><h3 id="quote-title" className="text-xl font-semibold">Plan your workspace</h3><button type="button" onClick={() => dialog.current?.close()} aria-label="Close quote request" className="p-3 -mr-3"><X size={20} /></button></div>
      {submitted ? <div role="status" className="py-8"><p className="font-semibold">Your request has been saved.</p><p className="mt-3 text-sm leading-7 text-[var(--ink-secondary)]">Thank you. We have your details for this enquiry.</p><button type="button" className="btn-outline mt-6" onClick={() => dialog.current?.close()}>CLOSE</button></div> : <form onSubmit={submit} className="mt-6 space-y-4">
        <div><label htmlFor="quote-name" className="text-sm font-medium">Full name *</label><input id="quote-name" autoComplete="name" required maxLength={255} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
        <div><label htmlFor="quote-email" className="text-sm font-medium">Work email *</label><input id="quote-email" type="email" autoComplete="email" required maxLength={254} value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
        <div><label htmlFor="quote-phone" className="text-sm font-medium">Phone (optional)</label><input id="quote-phone" type="tel" autoComplete="tel" maxLength={32} value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
        <div><label htmlFor="quote-company" className="text-sm font-medium">Company (optional)</label><input id="quote-company" autoComplete="organization" maxLength={255} value={form.company} onChange={e => setForm({ ...form, company: e.target.value })} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
        <div><label htmlFor="quote-message" className="text-sm font-medium">What does your team need?</label><textarea id="quote-message" rows={3} maxLength={4000} value={form.message} onChange={e => setForm({ ...form, message: e.target.value })} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
        <input className="hidden" aria-hidden="true" tabIndex={-1} autoComplete="off" name="website_url_hp" value={form._hp_trap} onChange={e => setForm({ ...form, _hp_trap: e.target.value })} />
        <label className="flex gap-3 items-start text-sm leading-6"><input type="checkbox" required className="mt-1.5" checked={form.allow_contact} onChange={e => setForm({ ...form, allow_contact: e.target.checked })} />You may contact me by email about this enquiry.</label>
        {error && <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg p-3">{error}</p>}
        <button type="submit" disabled={submitting} className="btn-lime w-full justify-center gap-2 disabled:opacity-60">{submitting ? <><Loader2 size={16} className="animate-spin" />SAVING REQUEST…</> : 'SEND REQUEST'}</button>
      </form>}
    </dialog>
  </section>;
}
