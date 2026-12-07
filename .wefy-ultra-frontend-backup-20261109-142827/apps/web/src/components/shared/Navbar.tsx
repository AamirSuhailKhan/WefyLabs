'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { ArrowUpRight, Menu, X } from 'lucide-react';
import { WefyLabsLogo } from './WefyLabsLogo';
import RegionSwitcher from './RegionSwitcher';

/** Marketing navigation only. Keeps all existing auth + region contracts unchanged. */
export default function Navbar() {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <header className={`pm-header ${scrolled ? 'pm-header--scrolled' : ''}`}>
      <nav className="pm-nav" aria-label="Main navigation">
        <div className="pm-nav__brand"><WefyLabsLogo href="/" iconSize={30} textSize="text-xl" /></div>
        <div className="pm-nav__links">
          <a href="#features">Platform</a>
          <a href="#live-demo">Live demo <span className="wow-nav-dot" aria-hidden="true" /></a>
          <a href="#how-it-works">How it works</a>
          <a href="#teams">Who it's for</a>
          <a href="#pricing">Pricing</a>
        </div>
        <div className="pm-nav__actions">
          <RegionSwitcher />
          <Link href="/login" className="pm-nav__login">Log in</Link>
          <Link href="/register" className="pm-button pm-button--dark pm-nav__cta">Start your workspace <ArrowUpRight size={16} /></Link>
        </div>
        <button
          type="button"
          className="pm-nav__menu"
          onClick={() => setMobileOpen(open => !open)}
          aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          aria-controls="pm-mobile-navigation"
          aria-expanded={mobileOpen}
        >{mobileOpen ? <X size={22} /> : <Menu size={22} />}</button>
      </nav>
      {mobileOpen && (
        <div id="pm-mobile-navigation" className="pm-mobile-menu">
          <a href="#features" onClick={() => setMobileOpen(false)}>Platform</a>
          <a href="#live-demo" onClick={() => setMobileOpen(false)}>Live demo</a>
          <a href="#how-it-works" onClick={() => setMobileOpen(false)}>How it works</a>
          <a href="#teams" onClick={() => setMobileOpen(false)}>Who it's for</a>
          <a href="#pricing" onClick={() => setMobileOpen(false)}>Pricing</a>
          <div className="pm-mobile-menu__region"><span>Market</span><RegionSwitcher /></div>
          <Link href="/login" onClick={() => setMobileOpen(false)}>Log in</Link>
          <Link href="/register" onClick={() => setMobileOpen(false)} className="pm-button pm-button--lime">Start your workspace <ArrowUpRight size={17}/></Link>
        </div>
      )}
    </header>
  );
}
