import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const root = path.resolve(__dirname, '../..');
const require = createRequire(path.join(root, 'apps/web/package.json'));
const { chromium } = require('playwright-core');

const chromePath = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const browser = await chromium.launch({ executablePath: chromePath, headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });
await page.waitForTimeout(1400);

// 1. Navbar + Hero
await page.screenshot({ path: 'docs/audit/screenshots/horizon_v4/09_focus_navbar_hero.png', clip: { x: 0, y: 0, width: 1440, height: 860 } });

// 2. Workflow section
const wf = page.locator('#live-demo');
await wf.scrollIntoViewIfNeeded();
await page.waitForTimeout(500);
await wf.screenshot({ path: 'docs/audit/screenshots/horizon_v4/10_focus_workflow.png' });

// 3. Manifesto section
const mf = page.locator('.wh-manifesto');
await mf.scrollIntoViewIfNeeded();
await page.waitForTimeout(300);
await mf.screenshot({ path: 'docs/audit/screenshots/horizon_v4/11_focus_manifesto.png' });

// 4. Footer section
const ft = page.locator('.wh-footer');
await ft.scrollIntoViewIfNeeded();
await page.waitForTimeout(300);
await ft.screenshot({ path: 'docs/audit/screenshots/horizon_v4/12_focus_footer.png' });

await browser.close();
console.log('Focused screenshots captured successfully!');
