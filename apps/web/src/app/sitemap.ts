import type { MetadataRoute } from 'next';

export default function sitemap(): MetadataRoute.Sitemap {
  const baseUrl = 'https://wefylabs.com';
  return [
    {
      url: `${baseUrl}`,
      changeFrequency: 'monthly',
      priority: 1.0,
    },
  ];
}
