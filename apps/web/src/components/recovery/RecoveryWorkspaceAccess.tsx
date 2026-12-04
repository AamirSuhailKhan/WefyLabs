'use client';

import Link from 'next/link';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { fetcher, getOrganizationId, getToken, setOrganizationId } from '@/lib/api-client';
import { recoveryContext, serverRecoveryContext, subscribeRecoveryContext } from '@/lib/recovery-context';

type Membership = { id: string; name: string; role: string };
type MembershipPage = { items: Membership[]; page: number; page_size: number; has_more: boolean };

export default function RecoveryWorkspaceAccess({ children }: { children: React.ReactNode }) {
  const context = useSyncExternalStore(subscribeRecoveryContext, recoveryContext, serverRecoveryContext);
  const [navigation, setNavigation] = useState({ context: '', page: 1 });
  const page = navigation.context === context ? navigation.page : 1;
  const [revision, setRevision] = useState(0);
  const [choice, setChoice] = useState({ context: '', id: '' });
  const [verifiedContext, setVerifiedContext] = useState('');
  const [result, setResult] = useState<{ key: string; data: MembershipPage | null; error: string }>({ key: '', data: null, error: '' });
  const key = JSON.stringify([context, page, revision]);
  const current = result.key === key ? result : null;
  const selected = choice.context === context ? choice.id : getOrganizationId();

  useEffect(() => {
    if (!context || !getToken()) return;
    let active = true;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 20000);
    fetcher<MembershipPage>(`/recovery/workspaces?page=${page}&page_size=50`, { cache: 'no-store', signal: controller.signal }).then(data => {
      if (!active || context !== recoveryContext()) return;
      setResult({ key, data, error: '' });
      if (data.items.some(item => item.id === getOrganizationId())) setVerifiedContext(context);
      else if (!data.has_more && page === 1) setVerifiedContext('');
    }).catch(error => {
      if (!active || context !== recoveryContext()) return;
      setVerifiedContext('');
      setResult({ key, data: null, error: controller.signal.aborted ? 'Workspace lookup timed out. Reconnect and retry.' :
        (error as { status?: number }).status === 403 ? 'Your current account cannot access Recovery workspaces.' : 'Workspace lookup is unavailable. Reconnect and retry.' });
    }).finally(() => clearTimeout(timer));
    return () => { active = false; clearTimeout(timer); controller.abort(); };
  }, [context, key, page]);

  if (!context) return <p role="status" className="rescue-empty">Checking workspace selection…</p>;
  if (!getToken()) return <section className="rescue-panel"><h1>Sign in to Recovery</h1><p>Your previous workspace records have been cleared from this view.</p><Link href="/login">Sign in</Link></section>;
  function refresh() { setVerifiedContext(''); setRevision(value => value + 1); }
  return <>
    <div className="rescue-workspace rescue-workspace-selector"><section className="rescue-panel" aria-label="Workspace selection">
      <h2>Choose a workspace</h2>
      <p>Choose one of your current memberships. Workspace access does not grant permission to contact a buyer.</p>
      {!current && <p role="status">Loading current workspace memberships…</p>}
      {current?.error && <p role="alert">{current.error}</p>}
      {current?.data && <>
        {current.data.items.length === 0 ? <p>No active memberships are available on this page. Ask your workspace owner to review your access.</p> :
          <form onSubmit={event => {
            event.preventDefault();
            if (context !== recoveryContext() || !current.data?.items.some(item => item.id === selected)) return;
            setOrganizationId(selected);
            if (getOrganizationId() === selected) setVerifiedContext(context === recoveryContext() ? context : '');
          }}>
            <label htmlFor="recovery-workspace-choice">Workspace</label>
            <div className="rescue-input-row"><select id="recovery-workspace-choice" value={current.data.items.some(item => item.id === selected) ? selected : ''}
              onChange={event => setChoice({ context, id: event.target.value })}>
              <option value="">Select a workspace</option>
              {current.data.items.map(item => <option key={item.id} value={item.id}>{item.name} · {item.role}</option>)}
            </select><button type="submit" disabled={!current.data.items.some(item => item.id === selected)}>Open workspace</button></div>
          </form>}
        <div className="rescue-actions"><button className="secondary" disabled={page === 1} onClick={() => setNavigation({ context, page: page - 1 })}>Previous workspaces</button>
          <span>Workspace page {page}</span><button className="secondary" disabled={!current.data.has_more} onClick={() => setNavigation({ context, page: page + 1 })}>More workspaces</button></div>
      </>}
      <button className="secondary" onClick={refresh}>Refresh memberships</button>
    </section></div>
    {verifiedContext === context ? <div key={context}>{children}</div> : <p role="status" className="rescue-empty">Open a current workspace to view its records.</p>}
  </>;
}
