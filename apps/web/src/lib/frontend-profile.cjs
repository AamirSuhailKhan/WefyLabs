// Shared by Next configuration, middleware and client code; no I/O.
function resolveFrontendProfile(production, requested) {
  if (typeof production !== 'boolean') throw new Error('A production/development mode is required');
  const profile = requested == null ? (production ? 'recovery_preview' : 'legacy_development') : String(requested).trim();
  if (!['recovery_preview', 'legacy_development'].includes(profile)) throw new Error('Unknown frontend application profile');
  if (production && profile !== 'recovery_preview') throw new Error('Deployed frontend requires the Recovery preview profile');
  return profile;
}

const pages = new Set(['/login', '/visit-response', '/dashboard/recovery', '/dashboard/recovery/visits', '/dashboard/recovery/results']);
const assets = new Set(['/favicon.ico', '/icon.svg', '/site.webmanifest',
  '/branding/wefylabs-logo.svg', '/branding/wefylabs-logo-light.svg', '/branding/wefylabs-logo-dark.svg',
  '/branding/wefylabs-mark.svg', '/branding/wefylabs-mark-light.svg', '/branding/wefylabs-mark-dark.svg',
  '/branding/wefylabs-mark.png', '/branding/wefylabs-mark.webp',
  '/branding/favicon/favicon.ico', '/branding/favicon/favicon-16x16.png', '/branding/favicon/favicon-32x32.png',
  '/branding/favicon/favicon-48x48.png', '/branding/favicon/apple-touch-icon.png',
  '/branding/favicon/android-chrome-192x192.png', '/branding/favicon/android-chrome-512x512.png']);

function frontendRouteDecision(profile, pathname, method) {
  if (!['recovery_preview', 'legacy_development'].includes(profile)) throw new Error('Unknown frontend application profile');
  if (profile === 'legacy_development') return 'ALLOW';
  if (typeof pathname !== 'string' || typeof method !== 'string' || !pathname.startsWith('/')) return 'DENY';
  let decoded;
  try { decoded = decodeURIComponent(pathname); } catch { return 'DENY'; }
  if (/[\x00-\x20\x7f\\?#%]/.test(decoded) || decoded.split('/').some(part => part === '.' || part === '..')) return 'DENY';
  const read = method === 'GET' || method === 'HEAD';
  if (pathname.startsWith('/_next/static/') && read) return 'ALLOW';
  if (decoded !== pathname) return 'DENY';
  if (read && ['/', '/dashboard'].includes(pathname)) return 'REDIRECT';
  if (read && (pages.has(pathname) || assets.has(pathname)
      || /^\/dashboard\/recovery\/leads\/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(pathname))) return 'ALLOW';
  // The API's independently enforced profile still binds exact method/path/endpoint identities.
  if (pathname.startsWith('/api/v1/') && ['GET', 'POST', 'OPTIONS'].includes(method)) return 'ALLOW';
  return 'DENY';
}

module.exports = { resolveFrontendProfile, frontendRouteDecision };
