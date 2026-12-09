/** @type {import('next').NextConfig} */
const { resolveFrontendProfile } = require('./src/lib/frontend-profile.cjs');

const publicProfile = process.env.NEXT_PUBLIC_APPLICATION_PROFILE;
const serverProfile = process.env.APPLICATION_PROFILE;

if (publicProfile !== undefined && serverProfile !== undefined && publicProfile !== serverProfile) {
  throw new Error('Frontend/server application profile settings disagree');
}

const isDeployedBuild = process.env.NODE_ENV === 'production'
  || ['production', 'prod', 'staging'].includes((process.env.ENV || '').trim().toLowerCase());

const applicationProfile = resolveFrontendProfile(isDeployedBuild, publicProfile ?? serverProfile);

function requireAbsoluteHttpUrl(name, value) {
  if (!value || !/^https?:\/\//.test(value)) {
    throw new Error(`${name} must be an absolute HTTP(S) URL`);
  }
  return value.replace(/\/$/, '');
}

function resolveBackendRewriteDestination() {
  const publicApiUrl = process.env.NEXT_PUBLIC_API_URL || '';
  const backendInternalUrl = process.env.BACKEND_INTERNAL_URL || '';

  if (isDeployedBuild && !publicApiUrl && !backendInternalUrl) {
    throw new Error('Production frontend builds require NEXT_PUBLIC_API_URL or BACKEND_INTERNAL_URL.');
  }

  const rawBackendUrl = backendInternalUrl
    || (/^https?:\/\//.test(publicApiUrl) ? publicApiUrl : 'http://localhost:8000/api/v1');

  let cleanBackendUrl = requireAbsoluteHttpUrl('BACKEND_INTERNAL_URL/NEXT_PUBLIC_API_URL', rawBackendUrl);
  if (!cleanBackendUrl.endsWith('/api/v1')) {
    cleanBackendUrl = `${cleanBackendUrl}/api/v1`;
  }
  return cleanBackendUrl;
}

const nextConfig = {
  env: { NEXT_PUBLIC_APPLICATION_PROFILE: applicationProfile },
  distDir: process.env.NEXT_DIST_DIR || '.next',
  outputFileTracingRoot: require('path').join(__dirname, '../..'),
  output: 'standalone',
  reactStrictMode: true,
  compress: true,
  poweredByHeader: false,
  images: {
    formats: ['image/avif', 'image/webp'],
    remotePatterns: [],
  },
  experimental: {
    cpus: 2,
    optimizePackageImports: ['lucide-react', 'framer-motion', 'recharts'],
  },
  async rewrites() {
    const cleanBackendUrl = resolveBackendRewriteDestination();
    return [
      {
        source: '/api/v1/:path*',
        destination: `${cleanBackendUrl}/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
