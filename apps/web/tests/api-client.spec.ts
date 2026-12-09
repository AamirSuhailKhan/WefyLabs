import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import ts from 'typescript';

const webRoot = fileURLToPath(new URL('../', import.meta.url));

function loadApiClient(sandboxWindow?: { location: { origin: string; hostname: string } }): { getApiBase: () => string } {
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
    const context: Record<string, unknown> = {
      module: mod,
      exports: mod.exports,
      require: requireSource,
      process,
      URL,
      console,
    };
    if (sandboxWindow !== undefined) {
      context.window = sandboxWindow;
    }
    new vm.Script(code, { filename: targetFile }).runInNewContext(context);
    return mod.exports;
  };

  return loadModule(filename) as { getApiBase: () => string };
}

describe('getApiBase', () => {
  it('uses NEXT_PUBLIC_API_URL when configured', () => {
    const previous = { ...process.env };
    try {
      process.env.NEXT_PUBLIC_API_URL = 'https://api.wefylabs.com/api/v1/';
      const { getApiBase } = loadApiClient();
      expect(getApiBase()).toBe('https://api.wefylabs.com/api/v1');
    } finally {
      for (const key of Object.keys(process.env)) {
        if (!(key in previous)) delete process.env[key];
      }
      Object.assign(process.env, previous);
    }
  });

  it('fails fast for production recovery preview without NEXT_PUBLIC_API_URL', () => {
    const previous = { ...process.env };
    const env = process.env as Record<string, string | undefined>;
    try {
      env.NODE_ENV = 'production';
      env.NEXT_PUBLIC_APPLICATION_PROFILE = 'recovery_preview';
      delete env.NEXT_PUBLIC_API_URL;

      const { getApiBase } = loadApiClient();
      assert.throws(() => getApiBase(), /NEXT_PUBLIC_API_URL is required for production server builds/);

      const browserClient = loadApiClient({ location: { protocol: 'https:', origin: 'https://app.wefylabs.com', hostname: 'app.wefylabs.com' } as any });
      assert.throws(() => browserClient.getApiBase(), /NEXT_PUBLIC_API_URL is required for production frontend builds/);
    } finally {
      for (const key of Object.keys(env)) {
        if (!(key in previous)) delete env[key];
      }
      Object.assign(env, previous);
    }
  });
});
