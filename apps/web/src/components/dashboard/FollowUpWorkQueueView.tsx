"use client";

import Link from 'next/link';
import { useId } from 'react';

interface Props { onOpenLead?: (id: string) => void; }

export default function FollowUpWorkQueueView(props: Props) {
  void props; // Preserve the parent prop contract; action review lives in Recovery.
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className="rounded-2xl border border-amber-200 bg-amber-50 p-6 space-y-4">
      <h2 id={titleId} className="text-lg font-semibold text-amber-950">Legacy automation unavailable</h2>
      <p className="text-base text-amber-950">
        Automation state, evaluation and pause/resume controls are unavailable in this view.
        Review actions and recorded outcomes in supervised Recovery.
      </p>
      <Link href="/dashboard/recovery" prefetch={false} className="inline-flex rounded-lg bg-amber-950 px-4 py-2 text-base font-semibold text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-950">
        Open supervised Recovery
      </Link>
    </section>
  );
}
