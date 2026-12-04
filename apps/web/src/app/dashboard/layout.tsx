import type { Metadata } from 'next';
import DashboardLayoutClient from '@/components/dashboard/DashboardLayoutClient';
import { isRecoveryPreview } from '@/lib/application-profile';

export const metadata: Metadata = isRecoveryPreview() ? {
  title: 'Recovery workspace — WefyLabs',
  description: 'Recorded contacts, supervised action reviews and visit evidence.',
} : {
  title: 'Broker Dashboard — WefyLabs',
  description: 'Visual pipeline stages, task reminders, AI lead scoring and CRM for real estate brokers.',
};

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen bg-[#F0EDE8]">
      <DashboardLayoutClient>{children}</DashboardLayoutClient>
    </div>
  );
}
