import { NextResponse, type NextRequest } from 'next/server';
import { isRecoveryPreview } from '@/lib/application-profile';
import { frontendRouteDecision } from '@/lib/frontend-profile.cjs';

export function middleware(_request: NextRequest) {
  let response = NextResponse.next();
  if (isRecoveryPreview()) {
    const decision = frontendRouteDecision('recovery_preview', _request.nextUrl.pathname, _request.method);
    if (decision === 'REDIRECT') response = NextResponse.redirect(new URL('/dashboard/recovery', _request.url), 307);
    if (decision === 'DENY') response = _request.nextUrl.pathname.startsWith('/api/')
      ? NextResponse.json({ detail: 'This request is unavailable in the Recovery preview.' }, { status: 503 })
      : new NextResponse('<!doctype html><html lang="en"><head><title>Recovery preview</title></head><body><main><h1>This page is unavailable</h1><p><a href="/dashboard/recovery">Return to Recovery</a></p></main></body></html>',
        { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
  }
  response.headers.set('X-Robots-Tag', 'noindex, nofollow, noarchive');
  response.headers.set('Cache-Control', 'private, no-store, max-age=0');
  response.headers.set('Referrer-Policy', _request.nextUrl.pathname === '/visit-response' ? 'no-referrer' : 'same-origin');
  return response;
}

export const config = {
  matcher: ['/:path*'],
};
