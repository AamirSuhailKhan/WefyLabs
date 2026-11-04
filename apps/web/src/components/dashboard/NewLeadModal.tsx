'use client';
import { useEffect, useId, useRef, useState } from 'react';
import { X, UserPlus } from 'lucide-react';
import { api } from '@/lib/api-client';
interface NewLeadModalProps { isOpen: boolean; onClose: () => void; onSuccess: () => void; }
export default function NewLeadModal({ isOpen, onClose, onSuccess }: NewLeadModalProps) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const submitting = useRef(false);
  const [phone, setPhone] = useState('');
  const [name, setName] = useState('');
  const [notes, setNotes] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => {
    if (isOpen && !dialog.current?.open) { setError(''); dialog.current?.showModal(); }
    if (!isOpen && dialog.current?.open) dialog.current?.close();
  }, [isOpen]);
  const close = () => { if (!submitting.current) onClose(); };
  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    if (!phone.trim()) { setError('Please enter a phone number.'); return; }
    submitting.current = true; setLoading(true); setError('');
    try {
      await api.createLead({ phone: phone.trim(), name: name.trim() || undefined, source: 'manual', notes: notes.trim() || undefined });
      onSuccess(); onClose(); setPhone(''); setName(''); setNotes('');
    } catch (failure) { setError(failure instanceof Error ? failure.message : 'The lead could not be saved. Please try again.'); }
    finally { submitting.current = false; setLoading(false); }
  }
  return <dialog ref={dialog} onCancel={event => { event.preventDefault(); close(); }} onClose={close} aria-labelledby={`${id}-title`} aria-describedby={`${id}-description`} className="w-[calc(100%_-_2rem)] max-w-md max-h-[90dvh] overflow-y-auto rounded-2xl border border-[var(--warm-border)] p-6 bg-[var(--card)] text-[var(--ink)] backdrop:bg-black/40">
    <button type="button" onClick={close} disabled={loading} aria-label="Close new lead" className="absolute top-3 right-3 p-3 disabled:opacity-50"><X size={20} /></button>
    <UserPlus size={23} className="mb-4" aria-hidden="true" />
    <h2 id={`${id}-title`} className="text-xl font-semibold pr-8">Add New Lead</h2>
    <p id={`${id}-description`} className="text-sm leading-6 text-[var(--ink-secondary)] mt-2 mb-6">Save contact details and requirements. AI and messaging depend on your workspace configuration.</p>
    {error && <div id={`${id}-error`} role="alert" className="mb-4 p-3 rounded-lg bg-red-50 border border-red-200 text-red-700 text-sm">{error}</div>}
    <form onSubmit={handleSubmit} className="space-y-4" aria-busy={loading}>
      <div><label htmlFor={`${id}-phone`} className="block text-sm font-medium">Phone number *</label><input id={`${id}-phone`} type="tel" autoComplete="tel" placeholder="+91 98765 43210" value={phone} onChange={event => setPhone(event.target.value)} required maxLength={32} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
      <div><label htmlFor={`${id}-name`} className="block text-sm font-medium">Lead full name</label><input id={`${id}-name`} type="text" autoComplete="name" placeholder="e.g. Rajesh Kumar" value={name} onChange={event => setName(event.target.value)} maxLength={255} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
      <div><label htmlFor={`${id}-notes`} className="block text-sm font-medium">Initial notes</label><textarea id={`${id}-notes`} placeholder="Met at property expo, interested in 2BHK..." value={notes} onChange={event => setNotes(event.target.value)} rows={3} maxLength={4000} className="mt-2 w-full rounded-lg border border-[var(--warm-border)] p-3 bg-white" /></div>
      <div className="flex justify-end items-center gap-3 pt-2"><button type="button" disabled={loading} onClick={close} className="btn-outline disabled:opacity-50">CANCEL</button><button type="submit" disabled={loading} className="btn-lime disabled:opacity-50">{loading ? 'Creating...' : 'Create lead'}</button></div>
    </form>
  </dialog>;
}
