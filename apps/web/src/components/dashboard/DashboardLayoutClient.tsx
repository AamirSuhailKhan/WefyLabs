'use client';

import { usePathname, useRouter } from 'next/navigation';
import { AnimatePresence } from 'framer-motion';
import PageTransition from '@/components/shared/PageTransition';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { api, getToken } from '@/lib/api-client';
import { WefyLabsIcon } from '@/components/shared/WefyLabsIcon';
import { isRecoveryPreview } from '@/lib/application-profile';
import { recoveryContext, serverRecoveryContext, subscribeRecoveryContext } from '@/lib/recovery-context';

import DashboardNav from '@/components/shared/DashboardNav';
import { RecoveryNav } from '@/components/recovery/RecoveryWorkspace';

export default function DashboardLayoutClient({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const context = useSyncExternalStore(subscribeRecoveryContext, recoveryContext, serverRecoveryContext);
  const [authContext, setAuthContext] = useState('');
  const [loading, setLoading] = useState(true);
  const [suspended, setSuspended] = useState(false);
  const [authFailure, setAuthFailure] = useState('');
  const [authAttempt, setAuthAttempt] = useState(0);
  const preview = isRecoveryPreview();
  const focusedRecovery = preview || pathname.startsWith('/dashboard/recovery');

  useEffect(() => {
    let active = true;
    let timeoutId: ReturnType<typeof setTimeout> | null = null;
    const current = () => active && context === recoveryContext();

    async function checkAuth() {
      if (!context) return;
      setAuthContext(context); setLoading(true); setSuspended(false); setAuthFailure('');
      const token = getToken();
      if (!token) {
        if (current()) router.push('/login');
        return;
      }

      // Hard timeout: if the session check never resolves (network hang,
      // backend unavailable), redirect to login after 12 seconds.
      timeoutId = setTimeout(() => {
        if (current()) {
          if (focusedRecovery) {
            setAuthFailure('Session verification timed out. Reconnect and retry; your session has not been discarded.');
            setLoading(false);
            return;
          }
          console.warn('[Auth] Session verification timed out — redirecting to login');
          router.push('/login?error=session_timeout');
        }
      }, 12000);

      try {
        const broker = await api.auth.me();
        if (!current()) return;
        if (timeoutId) { clearTimeout(timeoutId); timeoutId = null; }

        if (broker.onboarding_status === 'SUSPENDED') {
          setSuspended(true);
          setLoading(false);
          return;
        }

        if (!preview && broker.onboarding_status === 'AUTHENTICATED_NOT_ONBOARDED') {
          router.push('/onboarding');
          return;
        }

        setLoading(false);
        setAuthFailure('');
      } catch (err) {
        console.error('Auth verification failed', err);
        if (timeoutId) { clearTimeout(timeoutId); timeoutId = null; }
        if (current()) {
          if (focusedRecovery && (err as { status?: number })?.status !== 401) {
            setAuthFailure((err as { status?: number })?.status === 403 ? 'Access denied. Your current workspace membership must be checked.' : 'Session service is unavailable. Reconnect and retry to verify current access.');
            setLoading(false);
            return;
          }
          router.push('/login');
        }
      }
    }

    checkAuth();

    return () => {
      active = false;
      if (timeoutId) clearTimeout(timeoutId);
    };
  }, [router, pathname, focusedRecovery, authAttempt, context, preview]);

  if (authFailure && authContext === context) {
    return <div className="min-h-screen flex items-center justify-center p-6"><div role="alert" className="max-w-lg rounded-xl border border-amber-700 bg-amber-50 p-6"><h1 className="text-xl font-semibold mb-3">Workspace access needs verification</h1><p>{authFailure}</p><button className="mt-5 min-h-11 rounded-lg bg-teal-900 px-5 py-3 text-white focus-visible:outline focus-visible:outline-4 focus-visible:outline-offset-4" onClick={() => { setAuthFailure(''); setLoading(true); setAuthAttempt(value => value + 1); }}>Retry session verification</button></div></div>;
  }

  if (suspended && authContext === context) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[#F0EDE8] p-4 text-center">
        <div className="w-full max-w-md rounded-2xl bg-white p-8 shadow-xl border border-red-100">
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-red-50 text-red-500 mb-6">
            <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor" className="h-8 w-8">
              <path strokeLinecap="round" strokeLinejoin="round" d="M18.364 18.364A9 9 0 0 0 5.636 5.636m12.728 12.728A9 9 0 0 1 5.636 5.636m12.728 12.728L5.636 5.636" />
            </svg>
          </div>
          <h2 className="text-2xl font-bold text-gray-900 tracking-tight mb-2">Account Suspended</h2>
          <p className="text-gray-500 mb-6">
            Your broker account has been suspended by the administrator. Please contact support at support@wefylabs.com for resolution.
          </p>
          <button
            onClick={async () => {
              await api.auth.logout();
              router.push('/login');
            }}
            className="w-full py-3 px-4 bg-gray-950 text-white font-medium rounded-xl hover:bg-gray-800 transition-colors shadow-sm cursor-pointer"
          >
            Return to Login
          </button>
        </div>
      </div>
    );
  }

  if (loading || authContext !== context) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F0EDE8]">
        <div className="flex flex-col items-center space-y-4">
          <div className="relative flex items-center justify-center w-12 h-12">
            <div className="absolute inset-0 animate-spin rounded-full border-2 border-[#D4D0C8] border-t-[#2C4BFB]" />
            <div className="relative z-10 flex items-center justify-center">
              <WefyLabsIcon size={18} className="animate-pulse" />
            </div>
          </div>
          <p className="text-xs font-mono font-medium text-[#6B6B6B]">Verifying WefyLabs session...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F0EDE8] flex flex-col w-full text-[#1A1A1A] antialiased">
      {pathname.startsWith('/dashboard/recovery') ? <RecoveryNav /> : <DashboardNav />}
      <main id="main-content" className="flex-1 w-full flex flex-col">
        <AnimatePresence mode="wait">
          <PageTransition key={pathname}>
            {children}
          </PageTransition>
        </AnimatePresence>
      </main>
    </div>
  );
}
