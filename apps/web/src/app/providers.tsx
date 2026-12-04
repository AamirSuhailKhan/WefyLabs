'use client';

import { ReactNode, useEffect } from 'react';
import { AnimatePresence } from 'framer-motion';
import Lenis from 'lenis';
import { usePathname } from 'next/navigation';

import { RegionProvider } from '@/lib/i18n/region-context';
import { BrokerProvider } from '@/lib/auth-context';
import { GlobalAICopilot } from '@/components/copilot/GlobalAICopilot';
import { CommandMenu } from '@/components/ui/CommandMenu';
import { isRecoveryPreview } from '@/lib/application-profile';

export function Providers({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const preview = isRecoveryPreview();
  const focusedRecovery = preview || pathname.startsWith('/dashboard/recovery') || pathname === '/visit-response';
  useEffect(() => {
    if (focusedRecovery) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const lenis = new Lenis({
      duration: 1.2,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
    });
    let frame: number;
    function raf(time: number) {
      lenis.raf(time);
      frame = requestAnimationFrame(raf);
    }
    frame = requestAnimationFrame(raf);
    return () => { cancelAnimationFrame(frame); lenis.destroy(); };
  }, [focusedRecovery]);

  if (preview) return <>{children}</>;
  return (
    <BrokerProvider>
      <RegionProvider>
        <AnimatePresence mode="wait">{children}</AnimatePresence>
        {!focusedRecovery && <GlobalAICopilot />}
        {!focusedRecovery && <CommandMenu />}
      </RegionProvider>
    </BrokerProvider>
  );
}
