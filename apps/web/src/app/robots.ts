import type { MetadataRoute } from 'next';

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: '*',
      allow: '/',
      disallow: ['/dashboard', '/admin', '/api/', '/settings', '/leads', '/knowledge', '/onboarding', '/operations', '/mobile', '/portal', '/invite', '/auth', '/login', '/register'],
    },
    sitemap: 'https://wefylabs.com/sitemap.xml',
  };
}
