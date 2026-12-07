import type { Metadata } from 'next';
import LandingExperience from '@/components/landing/LandingExperience';
import './marketing-horizon.css';

const description='A new perspective on real-estate sales. Explore how WefyLabs connects leads, property context, human decisions and site-visit evidence in one workspace.';
export const metadata:Metadata={title:'WefyLabs — Every opportunity, in motion.',description,alternates:{canonical:'/'},openGraph:{title:'WefyLabs — Every opportunity, in motion.',description,url:'/'},twitter:{title:'WefyLabs — Every opportunity, in motion.',description}};
export default function Home(){return <LandingExperience/>}
