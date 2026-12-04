'use client';
import { useRef, useState } from 'react';
import { recoveryRequest } from '@/lib/recovery-context';

type Preview = { total_rows: number; valid_rows_count: number; duplicate_rows_count: number;
  invalid_rows_count: number; preview_items: { name: string | null; phone: string; email?: string | null; currency?: string | null }[]; validation_errors: string[] };
type Receipt = { batch_id: string; total_rows: number; imported_count: number; duplicate_count: number; invalid_count: number; outreach_consent: string; replayed: boolean };

export default function PermissionedImport({ onComplete }: { onComplete: () => void }) {
  const [raw, setRaw] = useState(''); const [filename, setFilename] = useState('permissioned-import.csv');
  const [permission, setPermission] = useState(false); const [note, setNote] = useState('');
  const [preview, setPreview] = useState<Preview | null>(null); const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [busy, setBusy] = useState(false); const [error, setError] = useState('');
  const batch = useRef({ signature: '', key: '' });
  function change(value: string) { setRaw(value); setPreview(null); setReceipt(null); setError(''); }
  async function inspect(event: React.FormEvent) { event.preventDefault(); setBusy(true); setError(''); setReceipt(null);
    try { setPreview(await recoveryRequest('/onboarding/import/preview', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: raw })); }
    catch (error) { setError(error instanceof Error ? error.message : 'CSV preview could not be confirmed.'); }
    finally { setBusy(false); } }
  async function commit() { setBusy(true); setError('');
    const signature = JSON.stringify([raw, filename, note]);
    if (batch.current.signature !== signature) batch.current = { signature, key: crypto.randomUUID() };
    try { const result = await recoveryRequest<Receipt>('/recovery/imports', { method: 'POST', body: JSON.stringify({ raw_csv: raw, filename, authorized_source: permission, permission_note: note, idempotency_key: batch.current.key }) }); setReceipt(result); onComplete(); }
    catch (error) { setError(error instanceof Error ? error.message : 'Import outcome could not be confirmed. Refresh before retrying the same batch.'); }
    finally { setBusy(false); } }
  return <section className="rescue-panel" aria-labelledby="permissioned-import-title"><h2 id="permissioned-import-title">Import a permissioned contact list</h2><p>Import up to 250 rows and 2 MB per batch. Your permission to import records is separate from permission to contact them. This import grants no outreach consent.</p>
    <form onSubmit={inspect}><label htmlFor="recovery-csv-file">Choose CSV (optional)<input id="recovery-csv-file" type="file" accept=".csv,text/csv" disabled={busy} onChange={async event => { const file = event.target.files?.[0]; if (!file) return; if (file.size > 2 * 1024 * 1024) { setError('Choose a CSV file no larger than 2 MB.'); return; } setFilename(file.name.slice(0,100)); change(await file.text()); }} /></label>
      <label htmlFor="recovery-csv">CSV content<textarea id="recovery-csv" required rows={5} value={raw} disabled={busy} maxLength={2 * 1024 * 1024} placeholder={'name,phone,email,currency,budget_max,property_type,locations\nSynthetic contact,+12025550123,buyer@example.invalid,INR,900000,apartment,Synthetic Harbour'} onChange={event => change(event.target.value)} /></label><p className="rescue-note">Use an international phone number. Keep currency explicit when known. Separate multiple locations with semicolons; quote CSV cells containing commas. Unknown currency stays unknown.</p><button disabled={busy || !raw.trim()} type="submit">Preview & reconcile CSV</button></form>
    {error && <p role="alert" className="rescue-alert">{error}</p>}
    {preview && <><div className="rescue-context"><span>{preview.total_rows} rows</span><Tag>{preview.valid_rows_count} new valid</Tag><Tag>{preview.duplicate_rows_count} duplicates</Tag><Tag>{preview.invalid_rows_count} invalid</Tag></div>
      {preview.validation_errors.length > 0 && <ul role="alert">{preview.validation_errors.map(item => <li key={item}>{item}</li>)}</ul>}
      <div className="rescue-table-scroll"><table><caption>First {preview.preview_items.length} new valid contacts. The complete CSV is revalidated on commit.</caption><thead><tr><th scope="col">Name</th><th scope="col">Phone</th><th scope="col">Email</th><th scope="col">Currency</th></tr></thead><tbody>{preview.preview_items.map((item,index) => <tr key={index}><td>{item.name || 'Not supplied'}</td><td>{item.phone}</td><td>{item.email || 'Not supplied'}</td><td>{item.currency || 'Unknown'}</td></tr>)}</tbody></table></div>
      <label htmlFor="import-permission" className="rescue-checkbox"><input id="import-permission" type="checkbox" checked={permission} disabled={busy} onChange={event => setPermission(event.target.checked)} />I have permission to import these records into this workspace.</label><label htmlFor="import-permission-note">Source and permission basis<textarea id="import-permission-note" rows={2} minLength={10} maxLength={500} value={note} disabled={busy} placeholder="Describe the authorized source and permission you hold." onChange={event => setNote(event.target.value)} /></label><button disabled={busy || !permission || note.trim().length < 10 || preview.invalid_rows_count > 0 || preview.validation_errors.length > 0 || preview.total_rows === 0} onClick={commit}>Commit permissioned batch</button></>}
    {receipt && <div role="status" className="rescue-notice"><h3>Import reconciled{receipt.replayed ? ' · replay of the same batch' : ''}</h3><p>{receipt.total_rows} source rows = {receipt.imported_count} new + {receipt.duplicate_count} duplicate + {receipt.invalid_count} invalid. No outreach consent was granted.</p><p>Batch reference: {receipt.batch_id}</p></div>}
  </section>;
}
function Tag({ children }: { children: React.ReactNode }) { return <span className="rescue-tag">{children}</span>; }
