import Link from 'next/link';
import { PageContainer } from '@/components/ui/PageContainer';
import { PageHeader } from '@/components/ui/PageHeader';

export default function RevenueIntelligencePage() {
  return (
    <PageContainer maxWidth="lg" className="space-y-6">
      <PageHeader title="Revenue reports unavailable" description="Review recorded recovery outcomes and their supporting evidence." />
      <section aria-labelledby="revenue-availability" className="rounded-xl border border-[#D4D0C8] bg-white p-6 text-[#1A1A1A] space-y-4">
        <h2 id="revenue-availability" className="text-lg font-semibold">Revenue and conversion evidence is unavailable</h2>
        <p className="text-base leading-relaxed">Budget fields, estimated commissions and recorded statuses do not establish reconciled revenue, sales conversion or physical attendance.</p>
        <p className="text-base leading-relaxed">Advanced reports and historical snapshots are unavailable while their evidence and retention requirements remain incomplete. An empty report does not establish data quality.</p>
        <Link href="/dashboard/recovery/results" className="inline-flex min-h-11 items-center rounded-lg border border-[#D4D0C8] px-4 py-2 text-base font-semibold underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2">
          Open recorded recovery results
        </Link>
      </section>
    </PageContainer>
  );
}
