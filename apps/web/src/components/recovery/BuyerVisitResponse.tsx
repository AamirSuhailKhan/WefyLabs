'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { fetcher } from '@/lib/api-client';
import { formatTime } from './RecoveryWorkspace';

type Preview = { purpose: 'CONFIRM_VISIT' | 'REPORT_ATTENDANCE'; start_utc: string; end_utc: string; timezone: string; is_simulated: boolean };

export default function BuyerVisitResponse() {
  const [token, setToken] = useState(''); const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState(''); const [busy, setBusy] = useState(true); const [recorded, setRecorded] = useState(false);
  useEffect(() => {
    const value = window.location.hash.slice(1); setToken(value);
    if (!/^[A-Za-z0-9_-]{43}$/.test(value)) { setError('This response link is incomplete or unavailable. Ask your agent for a current link.'); setBusy(false); return; }
    let active = true;
    fetcher<Preview>('/visit-response/preview', { method: 'POST', cache: 'no-store', body: JSON.stringify({ token: value }) })
      .then(value => { if (active) setPreview(value); }).catch(() => { if (active) setError('This link is unavailable, expired, already used or no longer matches the appointment. Ask your agent for a current link.'); })
      .finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, []);
  async function respond(answer: 'YES' | 'NO') {
    setBusy(true); setError('');
    try { await fetcher('/visit-response', { method: 'POST', cache: 'no-store', body: JSON.stringify({ token, answer }) }); setRecorded(true); }
    catch { setError('Your response could not be confirmed. The link may have expired, changed or already been used. Check with your agent before requesting a new link.'); }
    finally { setBusy(false); }
  }
  return <main className="buyer-response"><Link href="/" className="buyer-response-brand">wefylabs</Link><section>
    <p className="buyer-response-label">Your visit · one-use response</p><h1>{recorded ? 'Thank you. Your response is recorded.' : preview?.purpose === 'REPORT_ATTENDANCE' ? 'Did you attend this visit?' : 'Will you attend this visit?'}</h1>
    {busy && !preview && <p role="status">Checking this appointment…</p>}{error && <p role="alert">{error}</p>}
    {preview && !recorded && <><p>{formatTime(preview.start_utc, preview.timezone)} · {preview.timezone}</p>{preview.is_simulated && <p className="buyer-response-simulation">Synthetic simulation. This is not a real customer appointment.</p>}
      <p>{preview.purpose === 'CONFIRM_VISIT' ? 'Your answer confirms your intention to attend. It does not record attendance.' : 'Your answer is recorded as your own report of attendance.'}</p>
      <div><button disabled={busy} onClick={() => respond('YES')}>{preview.purpose === 'CONFIRM_VISIT' ? 'Yes, I plan to attend' : 'Yes, I attended'}</button><button disabled={busy} onClick={() => respond('NO')}>{preview.purpose === 'CONFIRM_VISIT' ? 'No, I cannot attend' : 'No, I did not attend'}</button></div>
      <p>No account is needed. Your link can be used once and expires within 48 hours. A response is self-reported and is not independent verification.</p></>}
    {recorded && <p role="status">Your agent can review this response. Please contact them directly if you need to correct it.</p>}
  </section></main>;
}
