import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { resolveFrontendProfile, frontendRouteDecision } = require('../src/lib/frontend-profile.cjs');
export {};

describe('Frontend Recovery preview boundary', () => {
  it('defaults deployed builds to preview while retaining development', () => {
    expect(resolveFrontendProfile(true)).toBe('recovery_preview');
    expect(resolveFrontendProfile(false)).toBe('legacy_development');
    expect(resolveFrontendProfile(false, 'recovery_preview')).toBe('recovery_preview');
  });
  it('rejects unknown, empty and broad deployed profiles', () => {
    for (const [production, value] of [[true, 'legacy_development'], [true, ''], [false, 'other']]) {
      let denied = false;
      try { resolveFrontendProfile(production, value); } catch { denied = true; }
      expect(denied).toBe(true);
    }
  });
  it('redirects only the two entry pages without selecting a workspace', () => {
    for (const path of ['/', '/dashboard']) expect(frontendRouteDecision('recovery_preview', path, 'GET')).toBe('REDIRECT');
    expect(frontendRouteDecision('recovery_preview', '/', 'POST')).toBe('DENY');
  });
  it('allows only canonical Recovery pages and read methods', () => {
    for (const path of ['/login', '/visit-response', '/dashboard/recovery', '/dashboard/recovery/visits',
      '/dashboard/recovery/results', '/dashboard/recovery/leads/11111111-1111-4111-8111-111111111111']) {
      expect(frontendRouteDecision('recovery_preview', path, 'GET')).toBe('ALLOW');
      expect(frontendRouteDecision('recovery_preview', path, 'HEAD')).toBe('ALLOW');
      expect(frontendRouteDecision('recovery_preview', path, 'POST')).toBe('DENY');
    }
  });
  it('denies legacy pages, frontend handlers, aliases and encoded traversal', () => {
    for (const path of ['/register', '/auth/callback', '/dashboard/settings', '/api/contact', '/api/contact/',
      '/dashboard/recovery-extra', '/dashboard/recovery/leads/new', '/dashboard/recovery/leads/a/b',
      '/dashboard/%72ecovery', '/_next/static/%2e%2e/api/contact', '/_next/static/%252e%252e/secret', '/_next/image']) {
      expect(frontendRouteDecision('recovery_preview', path, 'GET')).toBe('DENY');
    }
  });
  it('allows static chunks with encoded dynamic folders and explicit branding assets', () => {
    expect(frontendRouteDecision('recovery_preview', '/_next/static/chunks/app/leads/%5Bid%5D/page.js', 'GET')).toBe('ALLOW');
    expect(frontendRouteDecision('recovery_preview', '/branding/wefylabs-logo.svg', 'GET')).toBe('ALLOW');
    expect(frontendRouteDecision('recovery_preview', '/_next/static/chunks/app.js', 'POST')).toBe('DENY');
  });
  it('delegates canonical API proxy requests to the enforced backend boundary', () => {
    for (const method of ['GET', 'POST', 'OPTIONS']) expect(frontendRouteDecision('recovery_preview', '/api/v1/recovery/queue', method)).toBe('ALLOW');
    expect(frontendRouteDecision('recovery_preview', '/api/v1/recovery/queue', 'DELETE')).toBe('DENY');
    expect(frontendRouteDecision('recovery_preview', '/api/v1/%2e%2e/contact', 'POST')).toBe('DENY');
  });
  it('keeps broad development available without declaring shipping acceptance', () => {
    expect(frontendRouteDecision('legacy_development', '/register', 'GET')).toBe('ALLOW');
    expect(frontendRouteDecision('legacy_development', '/api/contact', 'POST')).toBe('ALLOW');
  });
});
