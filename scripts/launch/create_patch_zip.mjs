import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { execSync } from 'node:child_process';

const distDir = path.resolve('dist');
if (!fs.existsSync(distDir)) fs.mkdirSync(distDir, { recursive: true });

const patchZip = path.join(distDir, 'WefyLabs_Misty_Sage_Workflow_Patch.zip');
if (fs.existsSync(patchZip)) fs.unlinkSync(patchZip);

const stagingDir = path.join(distDir, 'staging');
if (fs.existsSync(stagingDir)) fs.rmSync(stagingDir, { recursive: true, force: true });
fs.mkdirSync(stagingDir, { recursive: true });

// Copy files
fs.copyFileSync('apps/web/src/app/marketing-horizon.css', path.join(stagingDir, 'marketing-horizon.css'));
fs.copyFileSync('apps/web/src/components/shared/Navbar.tsx', path.join(stagingDir, 'Navbar.tsx'));
fs.copyFileSync('apps/web/src/components/landing/WorkflowCanvas.tsx', path.join(stagingDir, 'WorkflowCanvas.tsx'));

// Compress via PowerShell script execution
const psCmd = `powershell -NoProfile -Command "Compress-Archive -Path '${stagingDir}\\*' -DestinationPath '${patchZip}' -Force"`;
execSync(psCmd, { stdio: 'inherit' });

// Calculate SHA256
const buffer = fs.readFileSync(patchZip);
const hash = crypto.createHash('sha256').update(buffer).digest('hex');
console.log('PATCH ZIP CREATED SUCCESSFULLY:');
console.log('Path:', patchZip);
console.log('Size:', buffer.length, 'bytes');
console.log('SHA256:', hash);

// Clean staging
fs.rmSync(stagingDir, { recursive: true, force: true });

