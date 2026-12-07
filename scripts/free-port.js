#!/usr/bin/env node

/**
 * BeetleLabs Port Cleaner & Process Tree Terminator
 * ===================================================
 * Cross-platform utility to guarantee ports (e.g. 3000, 8000) are 100% free
 * across all interfaces (IPv4, IPv6, localhost).
 */

const { execSync } = require('child_process');
const net = require('net');

const IS_WIN = process.platform === 'win32';

function getPidsOnPort(port) {
  const pids = new Set();
  const currentPid = String(process.pid);

  if (IS_WIN) {
    // 1. Check netstat for all TCP listeners (IPv4 and IPv6)
    try {
      const stdout = execSync('netstat -ano -p tcp', { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] });
      for (const line of stdout.split(/\r?\n/)) {
        if (line.includes(`:${port} `) || line.includes(`]:${port} `)) {
          const parts = line.trim().split(/\s+/);
          const pid = parts[parts.length - 1];
          if (pid && /^\d+$/.test(pid) && pid !== '0' && pid !== currentPid) {
            pids.add(pid);
          }
        }
      }
    } catch {}

    // 2. Check PowerShell Get-NetTCPConnection as authoritative backup
    try {
      const stdout = execSync(
        `powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort ${port} -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess"`,
        { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] }
      );
      for (const line of stdout.trim().split(/\r?\n/)) {
        const pid = line.trim();
        if (pid && /^\d+$/.test(pid) && pid !== '0' && pid !== currentPid) {
          pids.add(pid);
        }
      }
    } catch {}
  } else {
    try {
      const stdout = execSync(`lsof -ti:${port}`, { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] });
      for (const line of stdout.trim().split(/\r?\n/)) {
        const pid = line.trim();
        if (pid && /^\d+$/.test(pid) && pid !== '0' && pid !== currentPid) {
          pids.add(pid);
        }
      }
    } catch {}
    try {
      const stdout = execSync(`fuser ${port}/tcp`, { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] });
      for (const pid of stdout.trim().split(/\s+/)) {
        if (pid && /^\d+$/.test(pid) && pid !== '0' && pid !== currentPid) {
          pids.add(pid);
        }
      }
    } catch {}
  }

  return Array.from(pids);
}

function killPid(pid) {
  if (!pid) return;
  try {
    if (IS_WIN) {
      execSync(`taskkill /pid ${pid} /T /F`, { stdio: 'ignore' });
    } else {
      process.kill(-pid, 'SIGKILL');
    }
  } catch {}
}

function testSocket(port, host) {
  return new Promise((resolve) => {
    const server = net.createServer();
    server.once('error', (err) => {
      resolve(err.code === 'EADDRINUSE' || err.code === 'EACCES');
    });
    server.once('listening', () => {
      server.close(() => resolve(false));
    });
    try {
      server.listen(port, host);
    } catch {
      resolve(true);
    }
  });
}

async function isPortInUse(port) {
  const pids = getPidsOnPort(port);
  if (pids.length > 0) return true;

  const results = await Promise.all([
    testSocket(port, '::'),
    testSocket(port, '0.0.0.0'),
    testSocket(port, '127.0.0.1'),
  ]);
  return results.some(Boolean);
}

async function freePort(port, maxWaitMs = 3000) {
  let pids = getPidsOnPort(port);
  if (pids.length > 0) {
    console.log(`\x1b[33m[Port Cleaner] Port ${port} is occupied by PID(s): ${pids.join(', ')}. Freeing...\x1b[0m`);
    for (const pid of pids) {
      killPid(pid);
    }
  }

  const start = Date.now();
  while (Date.now() - start < maxWaitMs) {
    const busy = await isPortInUse(port);
    if (!busy) return true;
    pids = getPidsOnPort(port);
    for (const pid of pids) {
      killPid(pid);
    }
    await new Promise((r) => setTimeout(r, 150));
  }

  return !(await isPortInUse(port));
}

async function main() {
  const ports = process.argv.slice(2).map(Number).filter((p) => !isNaN(p) && p > 0);
  const targets = ports.length > 0 ? ports : [3000, 8000];

  for (const port of targets) {
    const success = await freePort(port);
    if (!success) {
      console.warn(`[Port Cleaner] Warning: Port ${port} may still be in use.`);
    }
  }
}

if (require.main === module) {
  main().catch((err) => {
    console.error('[Port Cleaner] Error:', err);
    process.exit(1);
  });
}

module.exports = { getPidsOnPort, killPid, isPortInUse, freePort };

