'use client';

import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useInView, useReducedMotion } from 'framer-motion';
import { useRef } from 'react';
import { ArrowUpRight, BadgeCheck, Check, CirclePause, CirclePlay, Clock3, Fingerprint, Layers3, MessageSquareText, RotateCcw, ScanSearch, ShieldCheck, CalendarCheck2, type LucideIcon } from 'lucide-react';

type FlowStage = {
  label: string; title: string; summary: string; status: string; small: string;
  icon: LucideIcon; details: [string, string, string]; trace: [string,string,string];
};

const STAGES: FlowStage[] = [
  {label:'Capture',title:'A buyer enters the picture.',summary:'The enquiry arrives with source context and a clear next owner.',status:'RECEIVED',small:'Source · sample website enquiry',icon:MessageSquareText,details:['New property enquiry','2-bedroom apartment','Assigned to sales desk'],trace:['Sample lead created','Enquiry source recorded','Owner queue updated']},
  {label:'Understand',title:'The details become direction.',summary:'Buyer needs are structured for the team to review—not guessed into certainty.',status:'IN REVIEW',small:'Requirements · example buyer',icon:ScanSearch,details:['2 bedrooms · balcony','Location: central district','Budget: buyer-reported'],trace:['Requirements organized','Missing fields highlighted','Human review available']},
  {label:'Match',title:'Property truth comes first.',summary:'A potential match is checked against budget and listing status before it can be proposed.',status:'CHECKED',small:'Inventory · fictional listing',icon:Layers3,details:['Unit B-204 · example','Availability: demonstration','Price: review required'],trace:['Hard constraints examined','Listing provenance surfaced','Shortlist prepared for review']},
  {label:'Approve',title:'AI proposes. People decide.',summary:'The next action is presented for human judgment with consent and facts visible.',status:'NEEDS APPROVAL',small:'Outreach · not actually sent',icon:ShieldCheck,details:['Suggested follow-up','Consent check required','No demo message is sent'],trace:['Draft available for review','Contact policy shown','Human decision required']},
  {label:'Visit',title:'A plan becomes a moment.',summary:'The proposed viewing is connected to the buyer, property, responsible agent and next step.',status:'PLANNED',small:'Appointment · fictional',icon:CalendarCheck2,details:['Thursday · 11:30 AM','Agent assignment: sample','Confirmation: demonstration'],trace:['Viewing proposed','Agent responsibility linked','Reminder step outlined']},
  {label:'Evidence',title:'The story stays accountable.',summary:'Attempted, confirmed and attended are different states—so the record does not overclaim.',status:'ILLUSTRATED',small:'Outcome · not a real booking',icon:Fingerprint,details:['Activity timeline assembled','Attendance requires evidence','No revenue inferred'],trace:['Action history connected','Outcome awaiting verification','Evidence trail illustrated']},
];
const DURATION = 3800;

/** A safe, client-only fictional demonstration: no network requests, no messages, no customer data. */
export default function WorkflowCanvas() {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, {amount:.13});
  const reduced = useReducedMotion();
  const [step,setStep] = useState(0);
  const [playing,setPlaying] = useState(true);
  const [visible,setVisible] = useState(true);
  useEffect(()=>{const cb=()=>setVisible(document.visibilityState==='visible');document.addEventListener('visibilitychange',cb);return()=>document.removeEventListener('visibilitychange',cb)},[]);
  useEffect(()=>{if(!playing||!inView||!visible||reduced)return;const timer=window.setInterval(()=>setStep(s=>(s+1)%STAGES.length),DURATION);return()=>window.clearInterval(timer)},[playing,inView,visible,reduced]);
  const active=STAGES[step];const Icon=active.icon;
  const select=(index:number)=>{setStep(index);setPlaying(false)};
  return <div ref={ref} className="wh-engine" aria-label="Interactive fictional six-stage real-estate sales workflow demonstration">
    <div className="wh-engine__bar">
      <div className="wh-engine__identity"><span className="wh-engine__logo"><Layers3 size={16}/></span><span>WEFY<span className="wh-engine__identity-accent">/FLOW</span></span><i/> <span className="wh-engine__session">SCENARIO 001</span></div>
      <span className="wh-engine__simulation"><span className="wh-engine__simulation-dot"/> SIMULATED WORKFLOW · NO LIVE DATA</span>
    </div>
    <div className="wh-engine__rail" aria-label="Workflow stages">
      {STAGES.map((stage,index)=>{const StageIcon=stage.icon;return <button type="button" className={`wh-engine__step ${index===step?'is-active':''} ${index<step?'is-previous':''}`} key={stage.label} onClick={()=>select(index)} aria-current={index===step?'step':undefined} aria-label={`Show step ${index+1}: ${stage.label}`}>
        <span className="wh-engine__step-number">{String(index+1).padStart(2,'0')}</span><span className="wh-engine__step-icon">{index<step?<Check size={17}/>:<StageIcon size={18}/>}</span><span className="wh-engine__step-label">{stage.label}</span>
        {index===step&&playing&&inView&&visible&&!reduced&&<span key={`progress-${step}`} className="wh-engine__step-timer" style={{animationDuration:`${DURATION}ms`}}/>}
      </button>})}
    </div>
    <div className="wh-engine__body">
      <div className="wh-engine__main">
        <div className="wh-engine__main-overline"><span>THE NEXT MOVE</span><span>{String(step+1).padStart(2,'0')} / 06</span></div>
        <AnimatePresence mode="wait" initial={false}><motion.div key={step} className="wh-engine__copy" initial={reduced?false:{opacity:0,y:22,filter:'blur(6px)'}} animate={{opacity:1,y:0,filter:'blur(0px)'}} exit={reduced?{}:{opacity:0,y:-15,filter:'blur(3px)'}} transition={{duration:.42,ease:[.22,1,.36,1]}}>
          <div className="wh-engine__current-icon"><Icon size={26} strokeWidth={1.6}/><span>0{step+1}</span></div>
          <h3>{active.title}</h3><p>{active.summary}</p>
          <div className="wh-engine__statusline"><BadgeCheck size={16}/><strong>{active.status}</strong><span>{active.small}</span></div>
        </motion.div></AnimatePresence>
        <div className="wh-engine__controls"><button type="button" onClick={()=>setPlaying(x=>!x)} aria-label={playing?'Pause animation':'Play animation'}>{playing?<CirclePause size={19}/>:<CirclePlay size={19}/>} {playing?'Pause flow':'Play flow'}</button><button type="button" onClick={()=>{setStep(0);setPlaying(true)}}><RotateCcw size={17}/> Replay</button><span>INTERACTIVE DEMO <ArrowUpRight size={15}/></span></div>
      </div>
      <div className="wh-engine__board">
        <div className="wh-engine__board-heading"><span>OPPORTUNITY / WL–204</span><span className="wh-engine__board-badge">SAMPLE RECORD</span></div>
        <div className="wh-engine__board-illustration" aria-hidden="true"><span className="wh-engine__ring wh-engine__ring--one"/><span className="wh-engine__ring wh-engine__ring--two"/><span className="wh-engine__ring wh-engine__ring--three"/><div className="wh-engine__orbit-label wh-engine__orbit-label--first">SOURCE</div><div className="wh-engine__orbit-label wh-engine__orbit-label--last">OUTCOME</div><motion.div className="wh-engine__visual-center" key={step} initial={reduced?false:{scale:.83,opacity:.4}} animate={{scale:1,opacity:1}} transition={{duration:.55}}><Icon size={38}/></motion.div><span className="wh-engine__orbit-ping wh-engine__orbit-ping--one"/><span className="wh-engine__orbit-ping wh-engine__orbit-ping--two"/></div>
        <AnimatePresence mode="wait" initial={false}><motion.div className="wh-engine__record" key={step} initial={reduced?false:{opacity:0,x:20}} animate={{opacity:1,x:0}} exit={reduced?{}:{opacity:0,x:-12}} transition={{duration:.3}}>{active.details.map((line,i)=><div key={line}><span className="wh-engine__record-dot">{i===0?<Check size={12}/>:<span/>}</span>{line}</div>)}</motion.div></AnimatePresence>
      </div>
      <div className="wh-engine__trace"><div className="wh-engine__trace-head"><span><span className="wh-engine__trace-pulse"/> ACTIVITY TRACE</span><Clock3 size={16}/></div><AnimatePresence mode="wait" initial={false}><motion.div key={step} initial={reduced?false:{opacity:0,y:9}} animate={{opacity:1,y:0}} exit={reduced?{}:{opacity:0,y:-9}} transition={{duration:.28}} className="wh-engine__trace-items">{active.trace.map((line,i)=><div className="wh-engine__trace-item" key={line}><span className="wh-engine__trace-tick">{String(i+1).padStart(2,'0')}</span><span>{line}</span><Check size={13}/></div>)}</motion.div></AnimatePresence><div className="wh-engine__trace-foot"><ShieldCheck size={16}/> This is a fictional demonstration, not a real provider activity log.</div></div>
    </div>
  </div>;
}
