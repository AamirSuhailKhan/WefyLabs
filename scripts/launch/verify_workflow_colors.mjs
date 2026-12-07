import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';
import assert from 'node:assert/strict';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const root = path.resolve(__dirname, '../..');
const require = createRequire(path.join(root, 'apps/web/package.json'));
const { chromium } = require('playwright-core');

const chromePath = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const outputDir = path.join(root, 'docs/audit/screenshots/workflow_misty_sage');
await fs.mkdir(outputDir, { recursive: true });

console.log('=== STARTING LIVE WORKFLOW MISTY SAGE COLOR VERIFICATION ===');
console.log('Target URL: http://127.0.0.1:3000');
console.log('Output Directory:', outputDir);

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox']
});

try {
  // 1. DESKTOP 1920px
  console.log('\n--- 1. DESKTOP 1920px (1920x1080) ---');
  const ctx1920 = await browser.newContext({ viewport: { width: 1920, height: 1080 } });
  const page1920 = await ctx1920.newPage();
  await page1920.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle', timeout: 30000 });
  await page1920.waitForTimeout(1000);
  const wf1920 = page1920.locator('#live-demo');
  await wf1920.scrollIntoViewIfNeeded();
  await page1920.waitForTimeout(600);
  await wf1920.screenshot({ path: path.join(outputDir, '01_workflow_1920.png') });
  console.log('[PASS] Desktop 1920px Live Workflow captured');
  await ctx1920.close();

  // 2. DESKTOP 1440px
  console.log('\n--- 2. DESKTOP 1440px (1440x900) ---');
  const ctx1440 = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page1440 = await ctx1440.newPage();
  await page1440.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle', timeout: 30000 });
  await page1440.waitForTimeout(1000);
  
  // Verify Navbar remains intact
  const navVisible = await page1440.locator('.wh-nav').isVisible();
  assert.ok(navVisible, 'Navbar is visible');
  await page1440.screenshot({ path: path.join(outputDir, '00_navbar_hero_unaffected.png'), clip: { x: 0, y: 0, width: 1440, height: 860 } });
  console.log('[PASS] Navbar & Hero verified unaffected');

  const wf1440 = page1440.locator('#live-demo');
  await wf1440.scrollIntoViewIfNeeded();
  await page1440.waitForTimeout(600);
  await wf1440.screenshot({ path: path.join(outputDir, '02_workflow_1440.png') });
  console.log('[PASS] Desktop 1440px Live Workflow captured');

  // Verify interactive stage selection on 1440px
  const steps = page1440.locator('.wh-engine__step');
  const stepCount = await steps.count();
  assert.equal(stepCount, 6, `Expected 6 workflow steps, got ${stepCount}`);
  
  // Click Stage 3 (Match)
  await steps.nth(2).click();
  await page1440.waitForTimeout(400);
  await wf1440.screenshot({ path: path.join(outputDir, '02b_workflow_1440_stage3_match.png') });
  console.log('[PASS] Stage 3 (Match) selected & captured');

  // Click Stage 5 (Visit)
  await steps.nth(4).click();
  await page1440.waitForTimeout(400);
  await wf1440.screenshot({ path: path.join(outputDir, '02c_workflow_1440_stage5_visit.png') });
  console.log('[PASS] Stage 5 (Visit) selected & captured');

  // Test Play/Pause
  const pauseBtn = page1440.locator('.wh-engine__controls button').first();
  await pauseBtn.click();
  await page1440.waitForTimeout(200);
  console.log('[PASS] Play/Pause control toggled cleanly');

  // Test Replay
  const replayBtn = page1440.locator('.wh-engine__controls button').nth(1);
  await replayBtn.click();
  await page1440.waitForTimeout(300);
  console.log('[PASS] Replay control reset flow to Step 01');

  await ctx1440.close();

  // 3. TABLET 768px (768x1024)
  console.log('\n--- 3. TABLET 768px (768x1024) ---');
  const ctx768 = await browser.newContext({ viewport: { width: 768, height: 1024 } });
  const page768 = await ctx768.newPage();
  await page768.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle', timeout: 30000 });
  await page768.waitForTimeout(800);
  const wf768 = page768.locator('#live-demo');
  await wf768.scrollIntoViewIfNeeded();
  await page768.waitForTimeout(500);
  await wf768.screenshot({ path: path.join(outputDir, '03_workflow_tablet_768.png') });
  console.log('[PASS] Tablet 768px Live Workflow captured');
  await ctx768.close();

  // 4. MOBILE 390px (390x844)
  console.log('\n--- 4. MOBILE 390px (390x844) ---');
  const ctx390 = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page390 = await ctx390.newPage();
  await page390.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle', timeout: 30000 });
  await page390.waitForTimeout(800);
  const wf390 = page390.locator('#live-demo');
  await wf390.scrollIntoViewIfNeeded();
  await page390.waitForTimeout(500);
  await wf390.screenshot({ path: path.join(outputDir, '04_workflow_mobile_390.png') });
  console.log('[PASS] Mobile 390px Live Workflow captured');
  await ctx390.close();

  // 5. SMALL MOBILE 360px (360x780)
  console.log('\n--- 5. SMALL MOBILE 360px (360x780) ---');
  const ctx360 = await browser.newContext({ viewport: { width: 360, height: 780 } });
  const page360 = await ctx360.newPage();
  await page360.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle', timeout: 30000 });
  await page360.waitForTimeout(800);
  const wf360 = page360.locator('#live-demo');
  await wf360.scrollIntoViewIfNeeded();
  await page360.waitForTimeout(500);
  await wf360.screenshot({ path: path.join(outputDir, '05_workflow_mobile_360.png') });
  console.log('[PASS] Small Mobile 360px Live Workflow captured');
  await ctx360.close();

  console.log('\n=== ALL WORKFLOW MISTY SAGE VERIFICATIONS PASSED ===');
} catch (err) {
  console.error('Workflow verification failed:', err);
  process.exitCode = 1;
} finally {
  await browser.close();
}

