'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { AnimatePresence, motion, useReducedMotion, useScroll, useSpring, useTransform } from 'framer-motion';
import {
  ArrowDownRight, ArrowUpRight, BadgeCheck, Building2, CalendarCheck2,
  Check, CheckCheck, CheckCircle2, ChevronDown, Fingerprint, Layers2,
  LockKeyhole, MessageCircle, MousePointer2, ShieldCheck, Sparkles, Target, Workflow,
} from 'lucide-react';
import Navbar from '@/components/shared/Navbar';
import { WefyLabsLogo } from '@/components/shared/WefyLabsLogo';
import GlobalPricing from '@/components/landing/GlobalPricing';
import LiveWorkflowDemo from '@/components/landing/LiveWorkflowDemo';

type Stage = {
  number: string;
  kicker: string;
  title: string;
  description: string;
  cue: string;
  icon: typeof Target;
};

const stages: Stage[] = [
  { number: '01', kicker: 'THE INQUIRY', title: 'Every lead, with its story.', description: 'Bring enquiries, property interests, notes and follow-up context into one organized view. Start from the details that matter.', cue: 'Context organized', icon: Layers2 },
  { number: '02', kicker: 'THE NEXT MOVE', title: 'Clarity about what happens next.', description: 'Make priorities visible, review suggested actions and keep a human in control of important communication.', cue: 'Action ready for review', icon: Target },
  { number: '03', kicker: 'THE SITE VISIT', title: 'Plans that make it off the screen.', description: 'Coordinate appointments, confirmations, team responsibilities and recorded visit outcomes.', cue: 'Viewing being coordinated', icon: CalendarCheck2 },
  { number: '04', kicker: 'THE FOLLOW-THROUGH', title: 'A process you can actually see.', description: 'Keep deal context and activity history connected without confusing activity with a completed sale.', cue: 'Next action recorded', icon: CheckCheck },
];

const faqs = [
  { q: 'Is the product preview showing live customer data?', a: 'No. Every record, timeline and dashboard on this marketing page is an illustrative design example. Your workspace uses your own permitted records.' },
  { q: 'Do AI and WhatsApp work immediately after sign-up?', a: 'No. AI requires an authorized configured provider. WhatsApp requires an enabled business provider, permission to contact recipients and approved messaging setup. Creating an account does not activate outbound messaging.' },
  { q: 'Can I keep using my existing CRM?', a: 'You can begin with supported import workflows where available. Universal two-way syncing with every CRM is not promised; verify your exact integrations before switching workflows.' },
  { q: 'Can my team use WefyLabs?', a: 'The product has organization workspaces and user roles. Record access depends on backend permissions and the effective plan; do not share access with unauthorized people.' },
  { q: 'Are prices and plans different by country?', a: 'The market selector helps you navigate regional settings. The pricing section below shows the live catalog currency and availability returned by the existing billing API, not automatically converted promotional prices.' },
  { q: 'Does AI make financial or booking decisions?', a: 'Sensitive customer outreach, property claims, inventory holds and commercial decisions require the right permissions, verified information and human oversight.' },
];

function Reveal({ children, delay = 0, className = '' }: { children: React.ReactNode; delay?: number; className?: string }) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y: 38, filter: 'blur(7px)' }}
      whileInView={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
      viewport={{ once: true, amount: 0.14 }}
      transition={{ duration: reduce ? 0 : 0.8, delay, ease: [0.22, 1, 0.36, 1] }}
    >{children}</motion.div>
  );
}

function Eyebrow({ children, inverted = false }: { children: React.ReactNode; inverted?: boolean }) {
  return <span className={`pm-eyebrow ${inverted ? 'pm-eyebrow--light' : ''}`}><span className="pm-eyebrow__dot" />{children}</span>;
}

function WordmarkMotion() {
  const reduce = useReducedMotion();
  return <span className="pm-hero__last-line"><motion.span
    className="pm-wordmark-highlight"
    initial={reduce ? false : { clipPath: 'inset(0 100% 0 0)' }}
    animate={{ clipPath: 'inset(0 0 0 0)' }}
    transition={{ duration: 1.05, delay: 0.48, ease: [0.22, 1, 0.36, 1] }}
  >forward.</motion.span><span className="pm-hero__asterisk" aria-hidden="true">✳</span></span>;
}

/** Decorative, synthetic app scene: never reads customer or provider state. */
function HeroWorkspace() {
  const reduce = useReducedMotion();
  const [previewStep, setPreviewStep] = useState(0);
  const previewStates = ['Enquiry received', 'Requirements reviewed', 'Visit scheduled'];
  useEffect(() => {
    if (reduce) return;
    const timer = window.setInterval(() => setPreviewStep(s => (s + 1) % 3), 3000);
    return () => window.clearInterval(timer);
  }, [reduce]);
  return (
    <div className="pm-scene" aria-label="Illustrative WefyLabs workspace interface. All records are fictional.">
      <div className="pm-scene__halo" aria-hidden="true" /><div className="wow-hero-orbit wow-hero-orbit--one" aria-hidden="true" /><div className="wow-hero-orbit wow-hero-orbit--two" aria-hidden="true" />
      <motion.div className="pm-floating-note pm-floating-note--top"
        initial={reduce ? false : { opacity: 0, y: 35, rotate: 9 }}
        animate={{ opacity: 1, y: 0, rotate: 7 }}
        transition={{ duration: 0.9, delay: 0.95 }}>
        <span className="pm-floating-note__icon"><CalendarCheck2 size={17} /></span>
        <span><strong>Site visit</strong><small>Next step in view</small></span>
        <CheckCircle2 size={16} className="pm-green" />
      </motion.div>
      <motion.div
        className="pm-dashboard"
        initial={reduce ? false : { opacity: 0, y: 55, rotateX: 8, rotateY: -5 }}
        animate={{ opacity: 1, y: 0, rotateX: 0, rotateY: 0 }}
        transition={{ type: 'spring', stiffness: 90, damping: 16, delay: 0.3 }}
      >
        <div className="pm-dashboard__chrome"><span className="pm-dashboard__dots"><i/><i/><i/></span><span>WEFY / WORKSPACE</span><span className="pm-dashboard__live"><span/> SIMULATED VIEW</span></div>
        <div className="pm-dashboard__body">
          <aside className="pm-dashboard__sidebar" aria-hidden="true">
            <div className="pm-dashboard__mini-brand"><Image src="/branding/wefylabs-mark.svg" alt="" width={31} height={31} unoptimized /></div>
            <span className="active"><Layers2 size={16}/></span><span><Target size={16}/></span><span><CalendarCheck2 size={16}/></span><span><Workflow size={16}/></span>
            <div className="pm-dashboard__sidebar-end"><span><Sparkles size={16}/></span></div>
          </aside>
          <div className="pm-dashboard__content">
            <div className="pm-dashboard__topline"><span>WORKSPACE / OVERVIEW</span><span><span className="pm-dashboard__online-dot"/> Team overview</span></div>
            <h3>Good morning, team <span aria-hidden="true">↗</span></h3>
            <p>Here&apos;s the work moving forward.</p>
            <div className="pm-dashboard__metrics">
              <div><small>NEEDS ATTENTION</small><strong>08</strong><span className="pm-dashboard__metrics-indicator">Review queue <ArrowUpRight size={11}/></span></div>
              <div><small>VISITS IN VIEW</small><strong>12</strong><span>Sample schedule</span></div>
              <div><small>ACTIVE CONTEXT</small><strong>24</strong><span>Sample records</span></div>
            </div>
            <div className="pm-dashboard__section-title"><strong>Today&apos;s next moves</strong><span>View all <ArrowUpRight size={12}/></span></div>
            <div className="pm-dashboard__rows">
              <div className={`pm-dashboard__row ${previewStep===0 ? 'wow-preview-active' : ''}`}><span className="pm-dashboard__avatar">AR</span><span className="pm-dashboard__row-main"><strong>Apartment enquiry</strong><small>Confirm requirements · Example lead</small></span><span className="pm-dashboard__tag">TO REVIEW</span></div>
              <div className={`pm-dashboard__row ${previewStep===1 ? 'wow-preview-active' : ''}`}><span className="pm-dashboard__avatar pm-dashboard__avatar--blue">SK</span><span className="pm-dashboard__row-main"><strong>Shortlist discussion</strong><small>Property interests · Example lead</small></span><span className="pm-dashboard__tag pm-dashboard__tag--mint">QUALIFIED</span></div>
              <div className={`pm-dashboard__row ${previewStep===2 ? 'wow-preview-active' : ''}`}><span className="pm-dashboard__avatar pm-dashboard__avatar--violet">MJ</span><span className="pm-dashboard__row-main"><strong>Site visit preparation</strong><small>Viewing details · Example lead</small></span><span className="pm-dashboard__tag pm-dashboard__tag--blue">PLANNED</span></div>
            </div>
          </div>
        </div>
        <div className="pm-dashboard__caption">INTERACTIVE CONCEPT / SAMPLE DATA ONLY</div>
      </motion.div>
      <motion.div className="wow-hero-progress"
        initial={reduce ? false : { opacity: 0, x: 22, y: 12 }}
        animate={{opacity:1,x:0,y:0}} transition={{duration:.8,delay:1.25}}>
        <div className="wow-hero-progress__top"><span><span className="wow-hero-progress__beacon" /> WORKFLOW PLAYBACK</span><span>0{previewStep + 1} / 03</span></div>
        <AnimatePresence mode="wait"><motion.div key={previewStep} initial={reduce ? false : {opacity:0,y:8}} animate={{opacity:1,y:0}} exit={reduce ? undefined : {opacity:0,y:-7}} transition={{duration:.24}} className="wow-hero-progress__label"><CheckCircle2 size={16}/>{previewStates[previewStep]}</motion.div></AnimatePresence>
        <div className="wow-hero-progress__track"><span style={{width:`${(previewStep + 1)*33.333}%`}} /></div>
        <small>Synthetic data · No live actions</small>
      </motion.div>
      <motion.div className="pm-floating-note pm-floating-note--bottom"
        initial={reduce ? false : { opacity: 0, y: 30, rotate: -6 }}
        animate={{ opacity: 1, y: 0, rotate: -5 }}
        transition={{ duration: 0.85, delay: 1.1 }}>
        <div className="pm-floating-note__spark"><Sparkles size={17}/></div>
        <div><strong>Clearer context.</strong><small>People stay in control.</small></div>
      </motion.div>
    </div>
  );
}

function StageVisual({ active }: { active: number }) {
  const stage = stages[active];
  const Icon = stage.icon;
  return <div className="pm-workflow-visual">
    <div className="pm-workflow-visual__header"><span>WEFY / FLOW</span><span><span className="pm-orbit-dot"/> ILLUSTRATIVE</span></div>
    <div className="pm-workflow-visual__path"><span className="pm-workflow-visual__pathline" />{stages.map((item, index) => <span key={item.number} className={`pm-workflow-visual__node ${index <= active ? 'is-active' : ''}`}>{index < active ? <Check size={15}/> : item.number}</span>)}</div>
    <AnimatePresence mode="wait">
      <motion.div key={stage.number} className="pm-workflow-visual__focus" initial={{ opacity: 0, y: 24, scale: 0.96 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -14, scale: 0.98 }} transition={{ duration: 0.38 }}>
        <div className="pm-workflow-visual__focus-icon"><Icon size={31} strokeWidth={1.6}/></div>
        <span>STEP {stage.number} / {stage.kicker}</span>
        <h3>{stage.cue}</h3>
        <div className="pm-workflow-visual__status"><CheckCircle2 size={17}/><span>Example workflow state</span><ArrowUpRight size={16}/></div>
      </motion.div>
    </AnimatePresence>
    <div className="pm-workflow-visual__foot"><span>ALL ACTIONS HAVE CONTEXT</span><span>01 — 04</span></div>
  </div>;
}

function MotionRule() {
  return <div className="pm-motion-rule" aria-hidden="true"><span/><span/><span/><span/></div>;
}

function PlatformConstellation() {
  return <div className="pm-constellation" aria-hidden="true">
    <span className="pm-constellation__ring pm-constellation__ring--one"/><span className="pm-constellation__ring pm-constellation__ring--two"/>
    <span className="pm-constellation__core"><Image src="/branding/wefylabs-mark.svg" alt="" width={85} height={85} unoptimized /></span>
    <span className="pm-constellation__orbit pm-constellation__orbit--a"><MessageCircle size={22}/></span>
    <span className="pm-constellation__orbit pm-constellation__orbit--b"><Building2 size={22}/></span>
    <span className="pm-constellation__orbit pm-constellation__orbit--c"><CalendarCheck2 size={22}/></span>
    <span className="pm-constellation__orbit pm-constellation__orbit--d"><Target size={22}/></span>
  </div>;
}

export default function LandingExperience() {
  const reduce = useReducedMotion();
  const [activeStage, setActiveStage] = useState(0);
  const storyRef = useRef<HTMLElement>(null);
  const heroRef = useRef<HTMLElement>(null);
  const { scrollYProgress: heroProgress } = useScroll({ target: heroRef, offset: ['start start', 'end start'] });
  const heroVisualY = useSpring(useTransform(heroProgress, [0, 1], [0, 100]), { stiffness: 100, damping: 30 });

  // Stages are intentionally user-controlled (no auto-advance or surprise focus jumps).

  return <div className="pm-site">
    <a href="#main-content" className="pm-skip">Skip to main content</a>
    <Navbar />
    <main id="main-content">
      <section className="pm-hero" ref={heroRef} aria-labelledby="hero-heading">
        <div className="pm-hero__grid" aria-hidden="true"/>
        <div className="pm-hero__ambient pm-hero__ambient--lime" aria-hidden="true"/>
        <div className="pm-hero__ambient pm-hero__ambient--blue" aria-hidden="true"/>
        <div className="pm-shell pm-hero__inner">
          <div className="pm-hero__copy">
            <motion.div className="pm-hero__signal" initial={reduce ? false : { opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6, delay: 0.12 }}>
              <span className="pm-hero__signal-icon"><span /></span> A MORE CONNECTED WAY TO SELL <ArrowUpRight size={13}/>
            </motion.div>
            <motion.h1 id="hero-heading" initial={reduce ? false : { opacity: 0, y: 33 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.88, ease: [0.22, 1, 0.36, 1] }}>
              Every deal<br/>has a <span className="pm-hero__outline">next</span><br/><WordmarkMotion />
            </motion.h1>
            <motion.p className="pm-hero__intro" initial={reduce ? false : { opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.75, delay: 0.65 }}>
              Leads. Properties. People. Next steps. <strong>Finally in sync.</strong> One beautiful workspace for the work that moves real estate forward.
            </motion.p>
            <motion.div className="pm-hero__actions" initial={reduce ? false : { opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.72, delay: 0.8 }}>
              <Link href="/register" className="pm-button pm-button--dark pm-button--large">Start your workspace <ArrowUpRight size={19}/></Link>
              <a href="#live-demo" className="pm-text-link">Watch the flow <ArrowDownRight size={18}/></a>
            </motion.div>
            <div className="pm-hero__fineprint"><span className="pm-hero__rule"/><span>BUILT FOR THE WAY REAL ESTATE REALLY MOVES</span></div>
          </div>
          <motion.div style={reduce ? undefined : { y: heroVisualY }} className="pm-hero__visual"><HeroWorkspace /></motion.div>
        </div>
        <a className="pm-hero__scroll-cue" href="#features"><span>SCROLL TO EXPLORE</span><ArrowDownRight size={17}/></a>
        <span className="pm-hero__corner-code" aria-hidden="true">WEFY / 001</span>
      </section>

      <section id="features" className="pm-interlude" aria-label="The connected real estate workflow">
        <div className="pm-interlude__track"><span>ONE CONNECTED WORKSPACE</span><span className="pm-interlude__star">✳</span><span>FROM INQUIRY TO OPPORTUNITY</span><span className="pm-interlude__star">✳</span><span>BETTER CONTEXT, BETTER FLOW</span><span className="pm-interlude__star">✳</span><span>ONE CONNECTED WORKSPACE</span><span className="pm-interlude__star">✳</span></div>
      </section>

      <LiveWorkflowDemo />

      <section className="pm-manifesto" aria-labelledby="manifesto-heading">
        <div className="pm-shell">
          <div className="pm-manifesto__eyebrow"><Eyebrow>THE BIG PICTURE</Eyebrow><span className="pm-manifesto__index">01 / THE IDEA</span></div>
          <Reveal><h2 id="manifesto-heading" className="pm-manifesto__heading">Real estate moves fast.<br/><span>Disconnected tools</span> shouldn&apos;t slow it down.</h2></Reveal>
          <div className="pm-manifesto__bottom"><Reveal><p>A lead in one place. A property in another. A follow-up no one can see. WefyLabs is designed to bring those moving pieces into focus.</p></Reveal><Reveal delay={0.12}><a href="#how-it-works" className="pm-orbit-link">Explore the experience <span><ArrowUpRight size={22}/></span></a></Reveal></div>
        </div>
      </section>

      <section id="how-it-works" className="pm-story" ref={storyRef} aria-labelledby="story-heading">
        <div className="pm-shell pm-story__inner">
          <div className="pm-story__copy">
            <Eyebrow inverted>THE WAY WORK FLOWS</Eyebrow>
            <Reveal><h2 id="story-heading">From first hello to <em>what&apos;s next.</em></h2></Reveal>
            <p className="pm-story__intro">A simpler rhythm for the moments that matter. Explore each stage of a connected sales journey.</p>
            <div className="pm-stage-list" role="tablist" aria-label="Explore the four workflow stages">
              {stages.map((stage, index) => <button key={stage.number} type="button" role="tab" id={`pm-stage-tab-${index}`} aria-controls="pm-stage-panel" aria-selected={activeStage===index} onClick={()=>setActiveStage(index)} className={`pm-stage ${activeStage === index ? 'is-active' : ''}`}>
                <span className="pm-stage__number">{stage.number}</span><span className="pm-stage__body"><span className="pm-stage__title">{stage.title}</span><span className="pm-stage__description">{stage.description}</span></span><ArrowUpRight className="pm-stage__arrow" size={18}/>
              </button>)}
            </div>
          </div>
          <div id="pm-stage-panel" role="tabpanel" aria-labelledby={`pm-stage-tab-${activeStage}`} className="pm-story__visual"><StageVisual active={activeStage}/></div>
        </div>
      </section>

      <section className="pm-philosophy" aria-labelledby="philosophy-heading">
        <div className="pm-shell pm-philosophy__grid">
          <div className="pm-philosophy__illustration"><PlatformConstellation /></div>
          <div className="pm-philosophy__copy">
            <Eyebrow>LESS TAB-SWITCHING. MORE CLARITY.</Eyebrow>
            <Reveal><h2 id="philosophy-heading">All the moving parts.<br/><span>One shared picture.</span></h2></Reveal>
            <Reveal delay={0.1}><p>Your people, properties and conversations belong in the same story. See the context around every opportunity instead of piecing it together yourself.</p></Reveal>
            <Reveal delay={0.18}><div className="pm-philosophy__points"><span><Check size={16}/> Connected lead context</span><span><Check size={16}/> Inventory and activity together</span><span><Check size={16}/> Next steps that stay visible</span></div></Reveal>
          </div>
        </div>
      </section>

      <section className="pm-showcase" aria-labelledby="showcase-heading">
        <div className="pm-shell">
          <div className="pm-showcase__heading"><div><Eyebrow>DESIGNED FOR THE ACTUAL WORK</Eyebrow><Reveal><h2 id="showcase-heading">Not another dashboard.<br/><em>A better working day.</em></h2></Reveal></div><p>Thoughtful details to make everyday sales work feel less like admin and more like momentum.</p></div>
          <div className="pm-bento">
            <Reveal className="pm-bento__tile pm-bento__tile--priority"><span className="pm-bento__count">01 / ACTION</span><h3>See what matters <em>now.</em></h3><p>A focused view of people and tasks that need your attention—without losing the context behind each next step.</p><div className="pm-bento__queue"><div><span className="pm-bento__queue-symbol">↗</span><span><b>Review buyer requirements</b><small>Example lead / Priority view</small></span><span className="pm-bento__mini-tag">NEXT</span></div><div><span className="pm-bento__queue-symbol pm-bento__queue-symbol--blue"><CalendarCheck2 size={16}/></span><span><b>Prepare site visit</b><small>Example visit / Team queue</small></span><span className="pm-bento__mini-tag pm-bento__mini-tag--outline">PLANNED</span></div></div></Reveal>
            <Reveal delay={0.1} className="pm-bento__tile pm-bento__tile--property"><span className="pm-bento__count">02 / PROPERTY</span><h3>Property details,<br/>in context.</h3><p>Keep relevant information and the people responsible close to the deal.</p><div className="pm-property-art"><div className="pm-property-art__building"><i/><i/><i/><i/><i/><i/><i/><i/><i/></div><span className="pm-property-art__label"><span/> SAMPLE INVENTORY</span></div></Reveal>
            <Reveal delay={0.08} className="pm-bento__tile pm-bento__tile--trust"><span className="pm-bento__count">03 / CONTROL</span><h3>Powerful assistance.<br/>People in control.</h3><p>Review suggestions before sensitive outbound actions. Provider configuration and permissions come first.</p><div className="pm-bento__approval"><span className="pm-bento__approval-icon"><ShieldCheck size={22}/></span><span><b>Human review</b><small>Review before action</small></span><span className="pm-bento__approval-status">ON</span></div></Reveal>
            <Reveal delay={0.14} className="pm-bento__tile pm-bento__tile--follow"><span className="pm-bento__count">04 / MOMENTUM</span><h3>Keep the story moving.</h3><p>From the first enquiry to appointments and follow-ups, keep each step connected.</p><MotionRule /><span className="pm-bento__footer">ENQUIRY → CONTEXT → VISIT → NEXT STEP</span></Reveal>
          </div>
        </div>
      </section>

      <section id="teams" className="pm-roles" aria-labelledby="roles-heading">
        <div className="pm-shell"><div className="pm-roles__intro"><Eyebrow>ONE PLATFORM. DIFFERENT PERSPECTIVES.</Eyebrow><Reveal><h2 id="roles-heading">Built around your <span>way of working.</span></h2></Reveal></div><div className="pm-role-grid">{[
          { no: '01', title: 'Independent agents', body: 'Make space for leads, shortlists, appointments and the next conversation.', icon: MousePointer2 },
          { no: '02', title: 'Brokerage teams', body: 'Keep assignments and shared sales context in view across your organization.', icon: Workflow },
          { no: '03', title: 'Developers & partners', body: 'Bring projects, unit context and deal coordination closer to your sales process.', icon: Building2 },
        ].map(({ no, title, body, icon: Icon }, index) => <Reveal key={no} delay={index * 0.11}><article className="pm-role"><div className="pm-role__top"><span>{no} /</span><Icon size={25} strokeWidth={1.5}/></div><h3>{title}</h3><p>{body}</p><Link href="/register" aria-label={`Create a workspace for ${title}`}><ArrowUpRight size={23}/></Link></article></Reveal>)}</div></div>
      </section>

      <section className="pm-trust" aria-labelledby="trust-heading">
        <div className="pm-shell pm-trust__grid"><div><Eyebrow inverted>BUILT WITH THE REAL WORLD IN MIND</Eyebrow><Reveal><h2 id="trust-heading">Useful AI.<br/><span>Clear boundaries.</span></h2></Reveal><p>Good software should make its limits as clear as its possibilities.</p></div><div className="pm-trust__list">{[
          { icon: LockKeyhole, title: 'Access with accountability', body: 'Workspace access follows configured authentication, organization membership and permissions. Verify each deployment before relying on protections.' },
          { icon: Fingerprint, title: 'Honest about what is connected', body: 'AI, messaging, calendar and payments need provider setup. An account alone does not activate any live integration.' },
          { icon: BadgeCheck, title: 'Human judgment stays important', body: 'Use reviewed suggestions and verify inventory, permissions and commercial terms before acting.' },
        ].map(({ icon: Icon, title, body }) => <Reveal key={title}><div className="pm-trust__item"><Icon size={21}/><div><h3>{title}</h3><p>{body}</p></div><ArrowUpRight size={19}/></div></Reveal>)}</div></div>
      </section>

      <section className="pm-pricing" aria-label="WefyLabs subscription plans"><div className="pm-shell pm-pricing__frame"><GlobalPricing /></div></section>

      <section id="faq" className="pm-faq" aria-labelledby="faq-heading"><div className="pm-shell pm-faq__grid"><div><Eyebrow>THE GOOD QUESTIONS</Eyebrow><Reveal><h2 id="faq-heading">A few things<br/>worth <em>knowing.</em></h2></Reveal><p>Clear expectations make for better partnerships.</p></div><div className="pm-faq__questions">{faqs.map((faq, index) => <details key={faq.q} className="pm-faq__item"><summary><span className="pm-faq__number">0{index+1}</span><span>{faq.q}</span><ChevronDown size={19}/></summary><p>{faq.a}</p></details>)}</div></div></section>

      <section className="pm-final" aria-labelledby="final-heading"><div className="pm-shell pm-final__frame"><div className="pm-final__noise" aria-hidden="true"/><Eyebrow>YOUR NEXT MOVE STARTS HERE</Eyebrow><Reveal><h2 id="final-heading">Less scattered.<br/><span>More moving forward.</span></h2></Reveal><div className="pm-final__bottom"><p>Bring your real estate work into focus with a workspace built around what happens next.</p><Link href="/register" className="pm-button pm-button--dark pm-button--large">Create your workspace <ArrowUpRight size={20}/></Link></div><span className="pm-final__asterisk" aria-hidden="true">✳</span></div></section>
    </main>
    <footer className="pm-footer"><div className="pm-shell"><div className="pm-footer__top"><div><WefyLabsLogo href="/" iconSize={31} textSize="text-2xl"/><p>The next move, made clearer.</p></div><div className="pm-footer__links"><a href="#features">Platform</a><a href="#live-demo">Live demo</a><a href="#how-it-works">How it works</a><a href="#pricing">Pricing</a><a href="#faq">FAQ</a><Link href="/login">Log in</Link><Link href="/register">Create account</Link></div></div><div className="pm-footer__bottom"><span>© {new Date().getFullYear()} WefyLabs. Built for connected work.</span><span>Designed to move things forward. ↗</span></div></div></footer>
  </div>;
}
