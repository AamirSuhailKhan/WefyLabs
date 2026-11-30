import React from 'react';
import Link from 'next/link';
import { PageContainer } from '@/components/ui/PageContainer';
import { PageHeader } from '@/components/ui/PageHeader';
import { PredictionUnavailable } from '@/components/analytics/PredictionUnavailable';

export default function AnalyticsPage() {
  return (
    <PageContainer maxWidth="lg" className="space-y-6">
      <PageHeader title="Analytics" description="Review recorded outcomes and their supporting evidence." />
      <PredictionUnavailable />
      <Link href="/dashboard/recovery/results" className="inline-flex min-h-11 items-center rounded-lg border border-[#D4D0C8] px-4 py-2 text-sm font-semibold text-[#1A1A1A] underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">
        Open recorded recovery results
      </Link>
    </PageContainer>
  );
}
