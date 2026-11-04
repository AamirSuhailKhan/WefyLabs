/** @type {import('next').NextConfig} */
const nextConfig = {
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
    const publicApiUrl = process.env.NEXT_PUBLIC_API_URL || '';
    const rawBackendUrl = process.env.BACKEND_INTERNAL_URL || (/^https?:\/\//.test(publicApiUrl) ? publicApiUrl : 'http://localhost:8000/api/v1');
    if (!/^https?:\/\//.test(rawBackendUrl)) {
      throw new Error('BACKEND_INTERNAL_URL must be an absolute HTTP(S) backend origin');
    }
    let cleanBackendUrl = rawBackendUrl.replace(/\/$/, '');
    if (!cleanBackendUrl.endsWith('/api/v1')) {
      cleanBackendUrl = `${cleanBackendUrl}/api/v1`;
    }
    return [
      {
        source: '/api/v1/:path*',
        destination: `${cleanBackendUrl}/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
