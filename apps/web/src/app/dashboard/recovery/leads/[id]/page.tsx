import { ReviewScreen } from '@/components/recovery/RecoveryWorkspace';
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ReviewScreen leadId={id} />;
}
