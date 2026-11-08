import { NextResponse, type NextRequest } from 'next/server';

export function middleware(_request: NextRequest) {
  const response = NextResponse.next();
  response.headers.set('X-Robots-Tag', 'noindex, nofollow, noarchive');
  response.headers.set('Cache-Control', 'private, no-store, max-age=0');
  response.headers.set('Referrer-Policy', _request.nextUrl.pathname === '/visit-response' ? 'no-referrer' : 'same-origin');
  return response;
}

export const config = {
  matcher: [
    '/dashboard/:path*', '/admin/:path*', '/settings/:path*',
    '/leads/:path*', '/knowledge/:path*', '/onboarding/:path*',
    '/operations/:path*', '/mobile/:path*', '/portal/:path*',
    '/invite/:path*', '/auth/:path*', '/login', '/register', '/visit-response',
  ],
};
