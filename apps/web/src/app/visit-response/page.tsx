import type { Metadata } from 'next';
import BuyerVisitResponse from '@/components/recovery/BuyerVisitResponse';
import './response.css';
export const metadata: Metadata = { title: 'Your visit response | WefyLabs', referrer: 'no-referrer', robots: { index: false, follow: false } };
export default function Page() { return <BuyerVisitResponse />; }
