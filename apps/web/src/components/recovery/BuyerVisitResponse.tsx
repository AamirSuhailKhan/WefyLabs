'use client';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { fetcher } from '@/lib/api-client';
import { formatTime } from './RecoveryWorkspace';

type Preview = { purpose: 'CONFIRM_VISIT' | 'REPORT_ATTENDANCE'; start_utc: string; end_utc: string; timezone: string; is_simulated: boolean };

export default function BuyerVisitResponse() {
  const [token, setToken] = useState(''); const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState(''); const [busy, setBusy] = useState(true); const [recorded, setRecorded] = useState(false);
  const generation = useRef(0);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    let active = true;
    let controller: AbortController | undefined;
    let timer: ReturnType<typeof setTimeout> | undefined;
    function loadLink() {
      controller?.abort(); clearTimeout(timer);
      const current = ++generation.current;
      const value = window.location.hash.slice(1);
      setToken(value); setPreview(null); setError(''); setRecorded(false); setBusy(true);
      if (!/^[A-Za-z0-9_-]{43}$/.test(value)) { setError('This response link is incomplete or unavailable. Ask your agent for a current link.'); setBusy(false); return; }
      controller = new AbortController(); timer = setTimeout(() => controller?.abort(), 20000);
      fetcher<Preview>('/visit-response/preview', { method: 'POST', cache: 'no-store', signal: controller.signal, body: JSON.stringify({ token: value }) })
        .then(value => { if (active && current === generation.current) setPreview(value); })
        .catch(() => { if (active && current === generation.current) setError('This link could not be checked. Reconnect and reload it. If it is expired, already used or no longer matches the appointment, ask your agent for a current link.'); })
        .finally(() => { if (active && current === generation.current) { clearTimeout(timer); setBusy(false); } });
    }
    loadLink(); window.addEventListener('hashchange', loadLink); window.addEventListener('popstate', loadLink);
    return () => { active = false; controller?.abort(); clearTimeout(timer); window.removeEventListener('hashchange', loadLink); window.removeEventListener('popstate', loadLink); };
  }, []);
  useEffect(() => {
    if (preview?.purpose !== 'REPORT_ATTENDANCE') return;
    setNow(Date.now()); const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [preview]);
  const earlyAttendance = preview?.purpose === 'REPORT_ATTENDANCE' && now < Date.parse(preview.start_utc);
  async function respond(answer: 'YES' | 'NO') {
    const current = generation.current;
    setBusy(true); setError('');
    try { await fetcher('/visit-response', { method: 'POST', cache: 'no-store', signal: AbortSignal.timeout(20000), body: JSON.stringify({ token, answer }) }); if (current === generation.current) setRecorded(true); }
    catch { if (current === generation.current) setError('Your response could not be confirmed. The link may have expired, changed or already been used. Check with your agent before requesting a new link.'); }
    finally { if (current === generation.current) setBusy(false); }
  }
  return <main className="buyer-response"><Link href="/" className="buyer-response-brand">wefylabs</Link><section>
    <p className="buyer-response-label">Your visit · one-use response</p><h1>{recorded ? 'Thank you. Your response is recorded.' : preview?.purpose === 'REPORT_ATTENDANCE' ? 'Did you attend this visit?' : 'Will you attend this visit?'}</h1>
    {busy && !preview && <p role="status">Checking this appointment…</p>}{error && <p role="alert">{error}</p>}
    {preview && !recorded && <><p>{formatTime(preview.start_utc, preview.timezone)} · {preview.timezone}</p>{preview.is_simulated && <p className="buyer-response-simulation">Synthetic simulation. This is not a real customer appointment.</p>}
      <p>{preview.purpose === 'CONFIRM_VISIT' ? 'Your answer confirms your intention to attend. It does not record attendance.' : 'Your answer is recorded as your own report of attendance.'}</p>
      {earlyAttendance && <p role="status">Attendance responses open at the recorded appointment start.</p>}
      <div><button disabled={busy || earlyAttendance} onClick={() => respond('YES')}>{preview.purpose === 'CONFIRM_VISIT' ? 'Yes, I plan to attend' : 'Yes, I attended'}</button><button disabled={busy || earlyAttendance} onClick={() => respond('NO')}>{preview.purpose === 'CONFIRM_VISIT' ? 'No, I cannot attend' : 'No, I did not attend'}</button></div>
      <p>No account is needed. Your link can be used once and expires within 48 hours. A response is self-reported and is not independent verification.</p></>}
    {recorded && <p role="status">Your agent can review this response. Please contact them directly if you need to correct it.</p>}
  </section></main>;
}
