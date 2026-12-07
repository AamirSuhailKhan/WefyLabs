'use client';

import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useInView, useReducedMotion } from 'framer-motion';
import { ArrowUpRight, BadgeCheck, CalendarDays, Check, ChevronRight, CirclePause, CirclePlay, Clock3, Fingerprint, Layers3, MessageSquareMore, RotateCcw, ScanSearch, ShieldCheck, Sparkles, type LucideIcon } from 'lucide-react';

type Stage = {
  id: string; short: string; title: string; sub: string; signal: string; source: string;
  status: string; kind: 'blue' | 'lime' | 'violet'; icon: LucideIcon;
  messages: { time: string; label: string; detail: string }[];
};

const SIGNALS: Stage[] = [
  { id: '01', short: 'CAPTURE', title: 'An enquiry enters the orbit.', sub: 'A new buyer enquiry appears with its source, context and assigned owner.', signal: 'New enquiry captured', source: 'Permissioned demo import', status: 'RECEIVED', kind: 'blue', icon: MessageSquareMore,
    messages: [{time:'00:01',label:'Enquiry received',detail:'Demo lead WL-204 created'},{time:'00:02',label:'Source attached',detail:'Sample portal enquiry'},{time:'00:03',label:'Ownership assigned',detail:'Agent Maya / demo'}] },
  { id: '02', short: 'UNDERSTAND', title: 'Every detail finds its place.', sub: 'Preferences are organized into a buyer context, ready for a human to verify.', signal: 'Buyer intent organized', source: 'Example requirements only', status: 'REVIEWED', kind: 'violet', icon: ScanSearch,
    messages: [{time:'00:04',label:'Requirements extracted',detail:'2 bedrooms · near transit'},{time:'00:05',label:'Contact policy checked',detail:'Review needed before outreach'},{time:'00:06',label:'Buyer context ready',detail:'Human confirmation pending'}] },
  { id: '03', short: 'MATCH', title: 'The right property. Not just any property.', sub: 'Candidates are checked against budget, status and the authority of listing information.', signal: 'Property candidates checked', source: 'Synthetic inventory, not live verified', status: 'CHECKED', kind: 'lime', icon: Layers3,
    messages: [{time:'00:07',label:'Budget rule applied',detail:'Out-of-range options excluded'},{time:'00:08',label:'Inventory status checked',detail:'Example availability only'},{time:'00:09',label:'Shortlist prepared',detail:'Awaiting fact verification'}] },
  { id: '04', short: 'APPROVE', title: 'Intelligence with a human in control.', sub: 'The next step is drafted for review. No real message is sent in this simulation.', signal: 'Action submitted for approval', source: 'Consent and facts require verification', status: 'IN REVIEW', kind: 'blue', icon: ShieldCheck,
    messages: [{time:'00:10',label:'Draft proposed',detail:'Follow-up suggestion created'},{time:'00:11',label:'Guardrails evaluated',detail:'Consent · claims · frequency'},{time:'00:12',label:'Human approval required',detail:'No external message sent'}] },
  { id: '05', short: 'SCHEDULE', title: 'A visit moves from maybe to planned.', sub: 'A sample viewing is coordinated, with the buyer, agent and next step visible.', signal: 'Viewing plan created', source: 'Fictional visit; no calendar connection', status: 'PLANNED', kind: 'violet', icon: CalendarDays,
    messages: [{time:'00:13',label:'Viewing proposed',detail:'Thursday · 11:30 AM / sample'},{time:'00:14',label:'Agent coordination',detail:'Sample assignment recorded'},{time:'00:15',label:'Confirmation simulated',detail:'Not real attendance evidence'}] },
  { id: '06', short: 'PROVE', title: 'The story ends with evidence.', sub: 'Activity, confirmation and attendance are separate facts—so the result stays honest.', signal: 'Example outcome recorded', source: 'Demonstration record, not a real visit', status: 'RECORDED', kind: 'lime', icon: Fingerprint,
    messages: [{time:'00:16',label:'Activity trail linked',detail:'Source and steps preserved'},{time:'00:17',label:'Outcome classification',detail:'Demo attendance sample only'},{time:'00:18',label:'Evidence timeline ready',detail:'No revenue claimed'}] },
];

const INTERVAL = 3900;

/** Marketing-only simulation. Never reads customer records or makes network/provider calls. */
export default function SignalEngine({ compact = false }: { compact?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const onScreen = useInView(ref, { amount: compact ? 0.01 : 0.1 });
  const reduceMotion = useReducedMotion();
  const [step, setStep] = useState(0);
  const [running, setRunning] = useState(true);
  const [visible, setVisible] = useState(true);
  const current = SIGNALS[step];
  const CurrentIcon = current.icon;

  useEffect(() => {
    const onVisibility = () => setVisible(document.visibilityState === 'visible');
    document.addEventListener('visibilitychange', onVisibility);
    return () => document.removeEventListener('visibilitychange', onVisibility);
  }, []);
  useEffect(() => {
    if (!running || reduceMotion || !onScreen || !visible) return;
    const interval = window.setInterval(() => setStep(s => (s + 1) % SIGNALS.length), INTERVAL);
    return () => window.clearInterval(interval);
  }, [running, reduceMotion, onScreen, visible]);
  const selectStep = (index: number) => { setStep(index); setRunning(false); };

  return <div ref={ref} className={`vfx-engine ${compact ? 'vfx-engine--compact' : ''}`} aria-label="Interactive simulated lead-to-visit workflow. All data is fictional.">
    <div className="vfx-engine__top">
      <div className="vfx-engine__identity"><span className="vfx-engine__mark"><Layers3 size={18}/></span><strong>WEFY<span>FLOW</span></strong><span className="vfx-engine__slash">/</span><span className="vfx-engine__device">OPERATIONAL PLAYBACK</span></div>
      <div className="vfx-engine__top-right"><span className="vfx-engine__sim-label"><span/> SIMULATION / NO LIVE DATA</span><span className="vfx-engine__clock">SESSION 001</span></div>
    </div>
    <div className="vfx-engine__signal-visual" aria-hidden="true">
      <div className="vfx-engine__signal-grid"/>
      <div className="vfx-engine__rings"><i/><i/><i/><i/></div>
      <div className="vfx-engine__orb vfx-engine__orb--outer"/>
      <div className="vfx-engine__orb vfx-engine__orb--middle"/>
      <div className="vfx-engine__orb vfx-engine__orb--inner"/>
      <div className="vfx-engine__orb-core"><AnimatePresence mode="wait"><motion.div key={step} initial={{scale:.8,opacity:0,rotate:-12}} animate={{scale:1,opacity:1,rotate:0}} exit={{scale:1.15,opacity:0,rotate:9}} transition={{duration:.48}}><CurrentIcon size={compact?30:39} strokeWidth={1.2}/></motion.div></AnimatePresence></div>
      <span className="vfx-engine__scan vfx-engine__scan--a"/><span className="vfx-engine__scan vfx-engine__scan--b"/>
      <div className="vfx-engine__visual-top"><span>OPPORTUNITY SIGNAL</span><strong>0{step+1}<span> / 06</span></strong></div>
      <div className="vfx-engine__visual-bottom"><span>FICTITIOUS EVENT STREAM</span><span>PROVENANCE: DEMO</span></div>
    </div>
    <div className="vfx-engine__pipeline" aria-label="Explore each simulation stage">
      {SIGNALS.map((signal, index) => { const Icon = signal.icon; return <button key={signal.id} type="button" className={`vfx-engine__step ${index === step ? 'is-active' : ''} ${index < step ? 'is-past' : ''}`} onClick={() => selectStep(index)} aria-current={index===step?'step':undefined}>
        <span className="vfx-engine__step-top"><span>{signal.id}</span>{index<step?<Check size={13}/>:<Icon size={14}/>}</span><span className="vfx-engine__step-name">{signal.short}</span>
        {index===step&&running&&!reduceMotion&&onScreen&&visible&&<span key={`run-${step}`} className="vfx-engine__stage-progress" style={{animationDuration:`${INTERVAL}ms`}}/>}
      </button>; })}
    </div>
    <div className="vfx-engine__bottom">
      <div className="vfx-engine__detail">
        <div className="vfx-engine__detail-eyebrow"><span className={`vfx-engine__indicator vfx-engine__indicator--${current.kind}`}/><span>NOW PROCESSING / {current.id}</span><span className="vfx-engine__status">{current.status}</span></div>
        <AnimatePresence mode="wait"><motion.div key={step} initial={{opacity:0,y:14,filter:'blur(6px)'}} animate={{opacity:1,y:0,filter:'blur(0px)'}} exit={{opacity:0,y:-12,filter:'blur(3px)'}} transition={{duration:.32}}>
          <h3>{current.title}</h3><p>{current.sub}</p>
          <div className="vfx-engine__source"><BadgeCheck size={14}/><span>{current.source}</span></div>
        </motion.div></AnimatePresence>
        <div className="vfx-engine__actions"><button type="button" onClick={()=>setRunning(s=>!s)} aria-label={running?'Pause simulation':'Play simulation'}>{running?<CirclePause size={16}/>:<CirclePlay size={16}/>} {running?'PAUSE':'PLAY'}</button><button type="button" onClick={()=>{setStep(0);setRunning(true);}}><RotateCcw size={15}/> REPLAY</button><span className="vfx-engine__action-progress">{String(step+1).padStart(2,'0')} — 06 <ArrowUpRight size={15}/></span></div>
      </div>
      <div className="vfx-engine__activity">
        <div className="vfx-engine__activity-head"><span><span className="vfx-engine__live-pulse"/> EVENT TRACE</span><span>EXAMPLE DATA</span></div>
        <AnimatePresence mode="wait"><motion.div key={step} initial={{opacity:0,x:12}} animate={{opacity:1,x:0}} exit={{opacity:0,x:-9}} transition={{duration:.25}} className="vfx-engine__event-list">
          {current.messages.map((entry,index)=><div className="vfx-engine__event" key={entry.time}><span className="vfx-engine__event-rail"><i className={index===2?'is-current':''}/></span><span className="vfx-engine__event-copy"><b>{entry.label}</b><small>{entry.detail}</small></span><time>{entry.time}</time></div>)}
        </motion.div></AnimatePresence>
        <div className="vfx-engine__event-foot"><Clock3 size={13}/> A visual illustration of how a workflow could move, not a real execution log.</div>
      </div>
    </div>
    {!compact&&<div className="vfx-engine__footer"><span><Sparkles size={14}/> DESIGNED FOR TRACEABLE SALES EXECUTION</span><span>EXAMPLE LEAD WL-204 <ChevronRight size={14}/></span></div>}
  </div>;
}
