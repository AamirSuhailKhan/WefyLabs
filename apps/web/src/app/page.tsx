import type { Metadata } from 'next';
import Link from 'next/link';
import { ArrowRight, ArrowUpRight, Building2, Check, ChevronDown, Layers3, ListChecks, LockKeyhole, Network, Sparkles } from 'lucide-react';
import Navbar from '@/components/shared/Navbar';
import { WefyLabsLogo } from '@/components/shared/WefyLabsLogo';
import GlobalPricing from '@/components/landing/GlobalPricing';

const description = 'Bring leads, properties, follow-ups and deals into one real estate workspace. Built for independent agents, agencies and developer teams.';
export const metadata: Metadata = {
  title: 'WefyLabs — Your real estate revenue workspace',
  description,
  alternates: { canonical: '/' },
  openGraph: { title: 'WefyLabs — Your real estate revenue workspace', description, url: '/' },
  twitter: { title: 'WefyLabs — Your real estate revenue workspace', description },
};

const capabilities = [
  { icon: Network, title: 'A connected customer journey', text: 'Keep lead requirements, contacts, notes and property interests together as conversations become opportunities.' },
  { icon: Building2, title: 'Property and inventory operations', text: 'Manage listings, projects and unit availability. Track reservations and their history alongside your sales work.' },
  { icon: ListChecks, title: 'Follow-through, made visible', text: 'Organize tasks, follow-ups and site visits. Give your team a shared view of what needs attention next.' },
  { icon: Sparkles, title: 'AI assistance, with oversight', text: 'Use configured AI services for qualification, summaries and knowledge retrieval. Review suggestions before taking sensitive actions.' },
];
const roles = [
  { title: 'Independent agents', text: 'One place for your leads, property shortlist, appointments and next steps.', label: 'Keep your day in focus' },
  { title: 'Agencies and brokerages', text: 'Coordinate assignments, invite your team and work within organization permissions.', label: 'Keep the team connected' },
  { title: 'Developers and partners', text: 'Connect project inventory, unit holds and deal activity to your sales process.', label: 'Keep stock and sales aligned' },
];
const faqs = [
  { q: 'What can I do when I create an account?', a: 'Create your workspace, add leads and properties, organize tasks and manage your sales pipeline. Provider-dependent features require their own configuration.' },
  { q: 'Is the product preview showing live customer data?', a: 'No. The preview on this page is an illustrative example using sample records. Your workspace displays your own permitted records.' },
  { q: 'Are AI and WhatsApp ready to use automatically?', a: 'AI needs a configured provider and credentials. WhatsApp requires an enabled, configured business provider. Availability depends on your workspace setup; signing up does not activate outbound messaging.' },
  { q: 'Can I work with a team?', a: 'Organization workspaces support invitations and roles. Your role determines which records and actions you can access.' },
  { q: 'Can I import or export leads?', a: 'The lead acquisition workspace supports CSV import, and supported record lists provide export controls. Access depends on your role and plan.' },
  { q: 'Does AI make booking or payment decisions?', a: 'Sensitive actions require the appropriate permissions and human review. Check actual inventory availability and confirm commercial terms before proceeding.' },
];

export default function LandingPage() {
  return (
    <>
      <a href="#main-content" className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[100] focus:bg-white focus:p-3 focus:rounded-lg">Skip to content</a>
      <Navbar />
      <main id="main-content" className="marketing-page pt-28 sm:pt-36">
        <section className="mx-auto max-w-6xl px-5 sm:px-8 pb-16 sm:pb-24" aria-labelledby="hero-heading">
          <div className="grid lg:grid-cols-[1.05fr_1fr] gap-12 lg:gap-14 items-center">
            <div>
              <p className="marketing-eyebrow mb-6"><span className="inline-block w-2 h-2 rounded-full bg-[var(--ink)] mr-2" />REAL ESTATE, WORKING TOGETHER</p>
              <h1 id="hero-heading" className="text-4xl sm:text-5xl lg:text-[3.4rem] leading-[1.12] font-bold tracking-tight max-w-xl">Less scattered work.<br /><span className="bg-[var(--lime)] px-1">More connected sales.</span></h1>
              <p className="mt-7 text-lg leading-relaxed text-[var(--ink-secondary)] max-w-lg">Your leads, properties, team and next steps in one workspace. Move from first enquiry to a clearer sales process with WefyLabs.</p>
              <div className="mt-8 flex flex-wrap items-center gap-4">
                <Link href="/register" className="btn-lime gap-2">CREATE YOUR WORKSPACE <ArrowRight size={16} aria-hidden="true" /></Link>
                <a href="#how-it-works" className="text-sm font-semibold underline underline-offset-4">Explore the workflow</a>
              </div>
              <p className="mt-5 text-sm text-[var(--ink-muted)]">For independent agents, agencies and developer teams.</p>
            </div>
            <div className="marketing-surface p-4 sm:p-6 shadow-sm rotate-0 lg:rotate-1" aria-label="Illustrative product preview with sample records">
              <div className="flex items-center justify-between gap-3 pb-4 border-b border-[var(--warm-border)]">
                <span className="font-mono font-semibold text-sm">Sales workspace</span>
                <span className="text-[10px] font-mono tracking-wide uppercase bg-[var(--beige)] px-2 py-1 rounded-md">Sample records</span>
              </div>
              <div className="flex items-center justify-between mt-6 mb-5"><p className="text-lg font-semibold">A clear next step.</p><Layers3 size={20} aria-hidden="true" /></div>
              <div className="grid grid-cols-3 gap-2 text-xs font-semibold text-[var(--ink-muted)] mb-3"><span>NEW ENQUIRY</span><span>QUALIFIED</span><span>SITE VISIT</span></div>
              <div className="grid grid-cols-3 gap-2 items-start">
                {[
                  { name: 'Enquiry A', note: 'Apartment buyer', task: 'Confirm requirements', color: 'bg-white' },
                  { name: 'Enquiry B', note: 'Budget confirmed', task: 'Review shortlist', color: 'bg-[var(--lime)]' },
                  { name: 'Enquiry C', note: 'Visit scheduled', task: 'Prepare viewing', color: 'bg-white' },
                ].map(item => <div key={item.name} className={`${item.color} border border-[var(--warm-border)] rounded-xl p-3 min-h-36`}><p className="text-sm font-semibold">{item.name}</p><p className="text-xs text-[var(--ink-secondary)] mt-2">{item.note}</p><p className="text-[11px] mt-5 border-t border-black/10 pt-2">{item.task}</p></div>)}
              </div>
              <div className="mt-5 rounded-xl border border-[var(--warm-border)] bg-white p-4 flex gap-3 items-start"><ListChecks className="shrink-0 mt-0.5" size={18} aria-hidden="true" /><div><p className="text-sm font-semibold">Context travels with the lead</p><p className="text-xs text-[var(--ink-secondary)] mt-1 leading-relaxed">Requirements, notes, property interests and follow-ups stay connected.</p></div></div>
              <p className="text-[11px] text-[var(--ink-muted)] mt-4">Illustrative preview. Your workspace uses your own data.</p>
            </div>
          </div>
        </section>

        <section id="features" className="marketing-section border-y border-[var(--warm-border)] bg-[var(--card)]" aria-labelledby="features-heading">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <p className="marketing-eyebrow">ONE WORKSPACE, CONNECTED WORK</p>
            <h2 id="features-heading" className="marketing-heading mt-4 max-w-2xl">The details that move a deal forward.</h2>
            <div className="grid sm:grid-cols-2 gap-6 mt-10">{capabilities.map(({icon: Icon, title, text}) => <article key={title} className="rounded-2xl border border-[var(--warm-border)] p-6 sm:p-8 bg-[var(--beige)]"><Icon size={23} className="mb-6" aria-hidden="true" /><h3 className="text-xl font-semibold">{title}</h3><p className="mt-3 text-sm leading-7 text-[var(--ink-secondary)]">{text}</p></article>)}</div>
          </div>
        </section>

        <section id="how-it-works" className="marketing-section mx-auto max-w-6xl px-5 sm:px-8" aria-labelledby="workflow-heading">
          <p className="marketing-eyebrow">FROM ENQUIRY TO OPPORTUNITY</p>
          <h2 id="workflow-heading" className="marketing-heading mt-4">A workflow your team can follow.</h2>
          <ol className="grid md:grid-cols-3 gap-7 mt-12">{[
            ['Bring the context in', 'Add or import leads, capture requirements and organize your property records.'],
            ['Plan the next conversation', 'Qualify interest, review matches and keep tasks and site visits visible.'],
            ['Move the deal forward', 'Track deal progress and coordinate inventory holds with the people responsible.'],
          ].map(([title,text],index) => <li key={title} className="border-t border-[var(--warm-border)] pt-6"><span className="font-mono text-sm text-[var(--ink-muted)]">0{index+1}</span><h3 className="text-lg font-semibold mt-5">{title}</h3><p className="text-sm leading-7 mt-3 text-[var(--ink-secondary)]">{text}</p></li>)}</ol>
        </section>

        <section id="teams" className="marketing-section bg-[var(--card)] border-y border-[var(--warm-border)]" aria-labelledby="teams-heading"><div className="mx-auto max-w-6xl px-5 sm:px-8"><p className="marketing-eyebrow">BUILT AROUND YOUR WORK</p><h2 id="teams-heading" className="marketing-heading mt-4">Room for the way you sell.</h2><div className="grid md:grid-cols-3 gap-6 mt-10">{roles.map(role => <article key={role.title} className="marketing-surface p-6"><p className="text-xs text-[var(--ink-muted)] mb-6">{role.label}</p><h3 className="text-xl font-semibold">{role.title}</h3><p className="text-sm leading-7 mt-4 text-[var(--ink-secondary)]">{role.text}</p><Link href="/register" className="inline-flex gap-2 items-center mt-6 text-sm font-semibold">Create a workspace <ArrowUpRight size={16} aria-hidden="true" /></Link></article>)}</div></div></section>

        <section id="trust" className="marketing-section mx-auto max-w-6xl px-5 sm:px-8" aria-labelledby="trust-heading"><div className="grid md:grid-cols-2 gap-12"><div><LockKeyhole size={26} aria-hidden="true" /><h2 id="trust-heading" className="marketing-heading mt-5">Your workspace.<br />Your team's context.</h2><p className="text-sm leading-7 text-[var(--ink-secondary)] mt-5">Organization roles and record permissions govern access. Only invite people who should have access to your business information.</p></div><div className="space-y-6">{[
          ['Access follows permissions', 'Workspace records are protected by backend authentication and organization access checks.'],
          ['Integrations need configuration', 'AI, messaging, calendar and payment providers require setup. Live provider connections are not activated by creating an account.'],
          ['Keep people in control', 'Review AI suggestions and retain human approval for sensitive outbound and commercial actions.'],
        ].map(([title,text]) => <div key={title} className="border-b border-[var(--warm-border)] pb-6"><h3 className="font-semibold text-base flex gap-2 items-center"><Check size={16} aria-hidden="true" />{title}</h3><p className="text-sm leading-7 text-[var(--ink-secondary)] mt-2">{text}</p></div>)}</div></div></section>

        <GlobalPricing />

        <section id="faq" className="marketing-section mx-auto max-w-3xl px-5 sm:px-8" aria-labelledby="faq-heading"><p className="marketing-eyebrow">BEFORE YOU GET STARTED</p><h2 id="faq-heading" className="marketing-heading mt-4 mb-8">A few useful answers.</h2>{faqs.map(faq => <details key={faq.q} className="group border-b border-[var(--warm-border)] py-5"><summary className="font-semibold text-sm sm:text-base flex justify-between items-center gap-4 cursor-pointer list-none">{faq.q}<ChevronDown size={18} className="shrink-0 group-open:rotate-180" aria-hidden="true" /></summary><p className="mt-4 text-sm leading-7 text-[var(--ink-secondary)] max-w-2xl">{faq.a}</p></details>)}</section>
        <section className="mx-auto max-w-6xl px-5 sm:px-8 pb-20"><div className="marketing-surface bg-[var(--lime)] p-7 sm:p-12 flex flex-col md:flex-row md:items-center justify-between gap-8"><div><p className="marketing-eyebrow">A MORE CONNECTED WORKING DAY</p><h2 className="text-2xl sm:text-3xl font-semibold mt-4">Put the next step in view.</h2></div><Link href="/register" className="btn-outline bg-white gap-2 self-start md:self-auto">GET STARTED <ArrowRight size={16} aria-hidden="true" /></Link></div></section>
      </main>
      <footer className="border-t border-[var(--warm-border)] py-10"><div className="mx-auto max-w-6xl px-5 sm:px-8 flex flex-col sm:flex-row gap-8 justify-between"><div><WefyLabsLogo href="/" iconSize={24} textSize="text-xl" /><p className="text-sm text-[var(--ink-muted)] mt-3">Your real estate revenue workspace.</p></div><nav aria-label="Footer" className="flex flex-wrap gap-x-7 gap-y-4 text-sm"><a href="#features">Product</a><a href="#trust">Access &amp; integrations</a><a href="#faq">FAQ</a><Link href="/login">Sign in</Link><Link href="/register">Create account</Link></nav></div></footer>
    </>
  );
}
