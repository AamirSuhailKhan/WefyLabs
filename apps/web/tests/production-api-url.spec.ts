import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import ts from 'typescript';

const webRoot = fileURLToPath(new URL('../', import.meta.url));

function loadBrowserApiClient(): { getApiBase: () => string } {
  const filename = path.join(webRoot, 'src', 'lib', 'api-client.ts');
  const nativeRequire = createRequire(filename);
  const modules = new Map<string, { exports: Record<string, unknown> }>();

  const loadModule = (targetFile: string): Record<string, unknown> => {
    const cached = modules.get(targetFile);
    if (cached) return cached.exports;
    if (targetFile.endsWith('.cjs')) {
      return nativeRequire(targetFile) as Record<string, unknown>;
    }
    const mod = { exports: {} as Record<string, unknown> };
    modules.set(targetFile, mod);
    const code = ts.transpileModule(fs.readFileSync(targetFile, 'utf8'), {
      compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS, esModuleInterop: true },
    }).outputText;
    const requireSource = (name: string): unknown => {
      if (name.startsWith('.') || name.startsWith('@/')) {
        const base = name.startsWith('@/')
          ? path.join(webRoot, 'src', name.slice(2))
          : path.resolve(path.dirname(targetFile), name);
        if (fs.existsSync(base) && fs.statSync(base).isFile()) return loadModule(base);
        const local = [base + '.ts', base + '.tsx', base + '.cjs', base + '.js', path.join(base, 'index.ts')].find(
          candidate => fs.existsSync(candidate) && fs.statSync(candidate).isFile()
        );
        if (local) return loadModule(local);
      }
      return nativeRequire(name);
    };
    const storage = {
      getItem() { return null; },
      setItem() {},
      removeItem() {},
    };
    const context: Record<string, unknown> = {
      module: mod,
      exports: mod.exports,
      require: requireSource,
      process,
      URL,
      console,
      localStorage: storage,
      window: {
        localStorage: storage,
        location: {
          protocol: 'https:',
          hostname: 'app.example.com',
          origin: 'https://app.example.com',
          pathname: '/',
        },
        dispatchEvent() {},
      },
    };
    new vm.Script(code, { filename: targetFile }).runInNewContext(context);
    return mod.exports;
  };

  return loadModule(filename) as { getApiBase: () => string };
}

describe('Production API URL configuration', () => {
  it('the source API client enforces a production API URL in browser production mode', () => {
    const oldEnv = process.env.NEXT_PUBLIC_API_URL;
    try {
      delete process.env.NEXT_PUBLIC_API_URL;
      const mod = loadBrowserApiClient();

      let denied = false;
      try {
        mod.getApiBase();
      } catch (err: any) {
        denied = String(err.message || err).includes('NEXT_PUBLIC_API_URL is required');
      }

      expect(denied).toBe(true);
    } finally {
      if (oldEnv === undefined) {
        delete process.env.NEXT_PUBLIC_API_URL;
      } else {
        process.env.NEXT_PUBLIC_API_URL = oldEnv;
      }
    }
  });
});
