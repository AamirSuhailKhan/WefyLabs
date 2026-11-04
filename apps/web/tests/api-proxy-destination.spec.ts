import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const config = require('../next.config.js');
describe('API proxy destination', () => {
  it('keeps relative browser URLs from rewriting back into the frontend', async () => {
    const previous = { backend: process.env.BACKEND_INTERNAL_URL, api: process.env.NEXT_PUBLIC_API_URL };
    try {
      delete process.env.BACKEND_INTERNAL_URL;
      process.env.NEXT_PUBLIC_API_URL = '/api/v1';
      expect((await config.rewrites())[0].destination).toBe('http://localhost:8000/api/v1/:path*');
      process.env.BACKEND_INTERNAL_URL = 'http://127.0.0.1:8300';
      expect((await config.rewrites())[0].destination).toBe('http://127.0.0.1:8300/api/v1/:path*');
    } finally {
      const originalValues: Record<string, string | undefined> = { BACKEND_INTERNAL_URL: previous.backend, NEXT_PUBLIC_API_URL: previous.api };
      for (const [key, value] of Object.entries(originalValues)) {
        if (value === undefined) delete process.env[key]; else process.env[key] = value;
      }
    }
  });
});
