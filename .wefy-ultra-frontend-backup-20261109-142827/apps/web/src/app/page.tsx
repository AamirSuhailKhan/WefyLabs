import type { Metadata } from 'next';
import LandingExperience from '@/components/landing/LandingExperience';
import './marketing-premium.css';

const description = 'See real-estate work in motion. Explore a connected workspace for enquiries, buyer context, team actions and verified visit outcomes.';

export const metadata: Metadata = {
  title: 'WefyLabs — See the next move happen',
  description,
  alternates: { canonical: '/' },
  openGraph: {
    title: 'WefyLabs — See the next move happen',
    description,
    url: '/',
  },
  twitter: { title: 'WefyLabs — See the next move happen', description },
};

export default function LandingPage() {
  return <LandingExperience />;
}
