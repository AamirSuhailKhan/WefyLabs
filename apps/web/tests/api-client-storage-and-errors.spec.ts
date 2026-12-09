import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import ts from 'typescript';

const webRoot = fileURLToPath(new URL('../', import.meta.url));

function makeStorage() {
  const store = new Map<string, string>();
  return {
    getItem(key: string) {
      return store.has(key) ? store.get(key)! : null;
    },
    setItem(key: string, value: string) {
      store.set(key, String(value));
    },
    removeItem(key: string) {
      store.delete(key);
    },
    clear() {
      store.clear();
    },
    dump() {
      return Object.fromEntries(store.entries());
    },
  };
}

function loadApiClient(storage?: ReturnType<typeof makeStorage>, location?: Record<string, string>) {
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
      Event: class Event { type: string; constructor(type: string) { this.type = type; } },
      CustomEvent: class CustomEvent { type: string; detail: unknown; constructor(type: string, init?: { detail?: unknown }) { this.type = type; this.detail = init?.detail; } },
    };
    if (storage) {
      context.localStorage = storage;
      context.window = {
        localStorage: storage,
        location: location || { protocol: 'http:', hostname: 'localhost', origin: 'http://localhost:3000', pathname: '/' },
        dispatchEvent() {},
      };
    }
    new vm.Script(code, { filename: targetFile }).runInNewContext(context);
    return mod.exports;
  };

  return loadModule(filename) as {
    getToken: () => string;
    getOrganizationId: () => string;
    extractApiErrorMessage: (errorText: string, status: number) => string;
  };
}

describe('API client storage migration and truthful errors', () => {
  it('migrates legacy token key once and removes the legacy key', () => {
    const storage = makeStorage();
    storage.setItem('beetlelabs_token', 'legacy-token');
    const mod = loadApiClient(storage);

    expect(mod.getToken()).toBe('legacy-token');
    const dump = storage.dump();
    expect(dump.wefylabs_token).toBe('legacy-token');
    expect(dump.beetlelabs_token).toBeUndefined();
  });

  it('migrates legacy organization key once and removes the legacy key', () => {
    const storage = makeStorage();
    storage.setItem('beetlelabs_org_id', '11111111-1111-4111-8111-111111111111');
    const mod = loadApiClient(storage);

    expect(mod.getOrganizationId()).toBe('11111111-1111-4111-8111-111111111111');
    const dump = storage.dump();
    expect(dump.wefylabs_org_id).toBe('11111111-1111-4111-8111-111111111111');
    expect(dump.beetlelabs_org_id).toBeUndefined();
  });

  it('does not claim engineering has been alerted for HTTP 500 unless alerting is verified', () => {
    const mod = loadApiClient();
    const message = mod.extractApiErrorMessage('', 500);
    expect(message).toContain('Internal server error');
    expect(message).not.toContain('engineering team has been alerted');
  });
});
