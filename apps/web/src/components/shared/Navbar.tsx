'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowUpRight, Menu, X } from 'lucide-react';
import { WefyLabsLogo } from './WefyLabsLogo';
import RegionSwitcher from './RegionSwitcher';

/** Marketing-only navigation; preserved auth and market controls. */
export default function Navbar() {
  const [scrolled, setScrolled] = useState(false), [open, setOpen] = useState(false);
  useEffect(() => { const sync = () => setScrolled(window.scrollY > 30); sync(); window.addEventListener('scroll', sync, { passive: true }); return () => window.removeEventListener('scroll', sync) }, []);
  const close = () => setOpen(false);
  return <header className={`wh-header ${scrolled ? 'wh-header--scrolled' : ''}`}>
    <nav className="wh-nav" aria-label="Main navigation">
      <div className="wh-nav__brand"><WefyLabsLogo href="/" theme="light" size="md" /></div>
      <div className="wh-nav__links">
        <a href="#platform">Platform</a>
        <a href="#live-demo">Live demo <span /></a>
        <a href="#roles">How it works</a>
        <a href="#roles">Who it's for</a>
        <a href="#pricing">Pricing</a>
      </div>
      <div className="wh-nav__actions">
        <div className="wh-nav__region"><RegionSwitcher /></div>
        <Link href="/login" className="wh-nav__login">Log in</Link>
        <Link href="/register" className="wh-nav__action">Start your workspace <ArrowUpRight size={15} /></Link>
      </div>
      <button className="wh-nav__menu" type="button" aria-label={open ? 'Close menu' : 'Open menu'} aria-controls="wh-mobile-menu" aria-expanded={open} onClick={() => setOpen(v => !v)}>{open ? <X size={22} /> : <Menu size={22} />}</button>
    </nav>
    {open && <div className="wh-mobile" id="wh-mobile-menu">
      <a href="#platform" onClick={close}>Platform</a>
      <a href="#live-demo" onClick={close}>Live demo</a>
      <a href="#roles" onClick={close}>How it works</a>
      <a href="#roles" onClick={close}>Who it's for</a>
      <a href="#pricing" onClick={close}>Pricing</a>
      <div className="wh-mobile__region"><span>Market</span><RegionSwitcher /></div>
      <Link href="/login" onClick={close}>Log in</Link>
      <Link href="/register" onClick={close}>Start your workspace <ArrowUpRight size={15} /></Link>
    </div>}
  </header>;
}
