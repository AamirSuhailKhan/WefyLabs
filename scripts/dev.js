#!/usr/bin/env node

/**
 * BeetleLabs Enterprise Development Server Orchestrator
 * =======================================================
 * Cross-platform process lifecycle manager for FastAPI & Next.js.
 * 
 * Features:
 * - Pre-flight port availability verification & cleanup (ports 8000 and 3000).
 * - IPv4 & IPv6 dual-stack socket detection.
 * - Automatic detection and cleanup of stale/orphaned processes from previous sessions.
 * - Clean recursive process-tree termination on SIGINT (Ctrl+C), SIGTERM, and unexpected exits.
 * - Cross-platform compatibility (Windows, macOS, Linux).
 */

const { spawn, execSync } = require('child_process');
const path = require('path');
const { freePort, isPortInUse } = require('./free-port');

const IS_WIN = process.platform === 'win32';
const API_PORT = 8000;
const WEB_PORT = 3000;

function killProcessTree(pid) {
  if (!pid) return;
  try {
    if (IS_WIN) {
      execSync(`taskkill /pid ${pid} /T /F`, { stdio: 'ignore' });
    } else {
      process.kill(-pid, 'SIGKILL');
    }
  } catch (e) {
    // Process might already be dead
  }
}

async function start() {
  console.log('\x1b[36m%s\x1b[0m', '═════════════════════════════════════════════════════════════════════');
  console.log('\x1b[36m%s\x1b[0m', '           BEETLELABS ENTERPRISE DEV SERVER ORCHESTRATOR             ');
  console.log('\x1b[36m%s\x1b[0m', '═════════════════════════════════════════════════════════════════════');

  // Pre-flight port verification and cleanup
  console.log(`[BeetleLabs Dev] Verifying port availability (API:${API_PORT}, WEB:${WEB_PORT})...`);
  await freePort(API_PORT);
  await freePort(WEB_PORT);

  // Pause to ensure OS releases socket handles
  await new Promise((r) => setTimeout(r, 400));

  const rootDir = path.resolve(__dirname, '..');
  const webDir = path.resolve(rootDir, 'apps/web');

  const processes = [];

  // 1. Spawn FastAPI Backend (Python Uvicorn)
  const pythonCmd = IS_WIN ? 'python' : 'python3';
  const apiArgs = [
    '-m',
    'uvicorn',
    'app.main:app',
    '--app-dir',
    'apps/api',
    '--host',
    '0.0.0.0',
    '--port',
    String(API_PORT),
    '--reload',
  ];

  console.log(`\x1b[34m[api]\x1b[0m Starting FastAPI backend on http://0.0.0.0:${API_PORT}...`);
  const apiProc = spawn(pythonCmd, apiArgs, {
    cwd: rootDir,
    stdio: 'inherit',
    shell: false,
  });
  processes.push(apiProc);

  // 2. Spawn Next.js Frontend
  console.log(`\x1b[35m[web]\x1b[0m Starting Next.js frontend on http://localhost:${WEB_PORT}...`);
  const webCmd = IS_WIN ? 'cmd.exe' : 'npm';
  const webArgs = IS_WIN ? ['/c', 'npm', 'run', 'dev'] : ['run', 'dev'];

  const webProc = spawn(webCmd, webArgs, {
    cwd: webDir,
    stdio: 'inherit',
    shell: false,
  });
  processes.push(webProc);

  let isShuttingDown = false;

  async function shutdown(signal) {
    if (isShuttingDown) return;
    isShuttingDown = true;

    console.log(`\n\x1b[33m[BeetleLabs Dev] Clean shutdown initiated (${signal || 'exit'}), terminating processes...\x1b[0m`);

    for (const proc of processes) {
      if (proc && proc.pid) {
        killProcessTree(proc.pid);
      }
    }

    await freePort(API_PORT);
    await freePort(WEB_PORT);

    setTimeout(() => {
      process.exit(0);
    }, 400);
  }

  process.on('SIGINT', () => shutdown('SIGINT'));
  process.on('SIGTERM', () => shutdown('SIGTERM'));
  process.on('SIGHUP', () => shutdown('SIGHUP'));

  apiProc.on('exit', (code) => {
    if (!isShuttingDown && code !== 0) {
      console.log(`\x1b[31m[api] FastAPI exited with code ${code}\x1b[0m`);
      shutdown('API exit');
    }
  });

  webProc.on('exit', (code) => {
    if (!isShuttingDown && code !== 0) {
      console.log(`\x1b[31m[web] Next.js exited with code ${code}\x1b[0m`);
      shutdown('Web exit');
    }
  });
}

start().catch((err) => {
  console.error('[BeetleLabs Dev] Fatal startup error:', err);
  process.exit(1);
});
