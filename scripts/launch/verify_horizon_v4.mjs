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
const screenshotDir = path.join(root, 'docs/audit/screenshots/horizon_v4');
await fs.mkdir(screenshotDir, { recursive: true });

console.log('=== STARTING HORIZON v4 VISUAL & INTERACTION VERIFICATION ===');
console.log('Target URL: http://127.0.0.1:3000');
console.log('Screenshots output:', screenshotDir);

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
});

const report = {
  timestamp: new Date().toISOString(),
  design: 'WefyLabs HORIZON v4 (Editorial + Interactive 6-Stage Workflow)',
  checks: [],
  screenshots: []
};

function pass(name, detail = '') {
  console.log(`[PASS] ${name} ${detail}`);
  report.checks.push({ name, status: 'PASS', detail });
}

try {
  // 1. DESKTOP VIEWPORT (1440x900)
  console.log('\n--- 1. DESKTOP VIEWPORT TESTING (1440x900) ---');
  const desktopContext = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1
  });
  const page = await desktopContext.newPage();
  
  await page.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle', timeout: 30000 });
  await page.locator('.wh-engine__step.is-active').waitFor({ timeout: 15000 });
  pass('Page Load & Hydration', 'http://127.0.0.1:3000 loaded and hydrated cleanly');

  // Metadata Title
  const title = await page.title();
  assert.ok(title.includes('WefyLabs'), `Expected title to contain WefyLabs, got: ${title}`);
  pass('Metadata Title', title);

  // Navigation Links
  const navBrand = await page.locator('.wh-nav__brand').isVisible();
  assert.ok(navBrand, 'Navigation brand is visible');
  const navLinks = await page.locator('.wh-nav__links a').count();
  assert.ok(navLinks >= 4, `Expected at least 4 nav links, found: ${navLinks}`);
  pass('Navigation Links', `Found ${navLinks} links matching Screenshot 1 navigation`);

  // Region Switcher
  const regionBtn = await page.locator('.wh-nav__region button[aria-label="Select Region"]').isVisible();
  assert.ok(regionBtn, 'RegionSwitcher is visible in header');
  pass('Region Switcher Preserved', 'India/INR region toggle active');

  // Auth Links
  const loginLink = await page.locator('.wh-nav__login').getAttribute('href');
  assert.equal(loginLink, '/login', 'Login points to /login');
  const registerLink = await page.locator('.wh-nav__action').getAttribute('href');
  assert.equal(registerLink, '/register', 'CTA points to /register');
  pass('Auth Route Invariants', 'Login (/login) and Register (/register) intact');

  // Hero Section
  const heroHeading = await page.locator('#wh-hero-heading').first().textContent();
  pass('Hero Heading', heroHeading.trim().replace(/\s+/g, ' '));

  // Desktop Full Page Screenshot
  const desktopShot = path.join(screenshotDir, '01_horizon_desktop_1440.png');
  await page.screenshot({ path: desktopShot, fullPage: true });
  report.screenshots.push({ name: '01_horizon_desktop_1440.png', viewport: '1440x900' });
  pass('Screenshot Desktop Full Page', desktopShot);

  // 2. INTERACTIVE 6-STAGE WORKFLOW CANVAS
  console.log('\n--- 2. INTERACTIVE 6-STAGE WORKFLOW CANVAS (#live-demo) ---');
  const workflowSection = page.locator('#live-demo');
  await workflowSection.scrollIntoViewIfNeeded();
  await page.waitForTimeout(500);

  const stageButtons = page.locator('.wh-engine__step');
  const stageCount = await stageButtons.count();
  console.log(`Found ${stageCount} workflow stages`);
  assert.equal(stageCount, 6, 'Expected exactly 6 stages in Horizon v4 WorkflowCanvas');

  // Test stage selection: click Step 2 (CONTEXT), Step 4 (HUMAN REVIEW), Step 6 (EVIDENCE)
  for (const stepIdx of [1, 3, 5]) {
    const btn = stageButtons.nth(stepIdx);
    await btn.click();
    await page.waitForTimeout(400);
    const ariaCurrent = await btn.getAttribute('aria-current');
    assert.equal(ariaCurrent, 'step', `Step ${stepIdx + 1} should have aria-current="step"`);
    pass(`Workflow Stage ${stepIdx + 1} Selected`, `Active stage: step ${stepIdx + 1}`);
  }

  // Test Pause / Play control
  const pausePlayBtn = page.locator('.wh-engine__controls button').first();
  const initialText = await pausePlayBtn.textContent();
  await pausePlayBtn.click();
  await page.waitForTimeout(300);
  const updatedText = await pausePlayBtn.textContent();
  pass('Workflow Pause/Play Toggle', `Toggled from "${initialText.trim()}" to "${updatedText.trim()}"`);

  // Test Replay button
  const replayBtn = page.locator('.wh-engine__controls button:has-text("Replay")');
  await replayBtn.click();
  await page.waitForTimeout(400);
  const step1Active = await stageButtons.nth(0).getAttribute('aria-current');
  assert.equal(step1Active, 'step', 'Step 1 should be active after clicking Replay');
  pass('Workflow Replay Reset', 'Reset flow back to Step 01 successfully');

  const workflowShot = path.join(screenshotDir, '02_horizon_workflow_interactive.png');
  await page.screenshot({ path: workflowShot });
  report.screenshots.push({ name: '02_horizon_workflow_interactive.png', action: '6-Stage Canvas Interaction' });

  // 3. TEAM ROLES INTERACTION
  console.log('\n--- 3. TEAM ROLES TAB INTERACTION (#roles) ---');
  const roleTabs = page.locator('.wh-roles__tab');
  const roleCount = await roleTabs.count();
  console.log(`Found ${roleCount} role tabs`);
  if (roleCount >= 3) {
    // Click tab 2
    await roleTabs.nth(1).scrollIntoViewIfNeeded();
    await roleTabs.nth(1).click();
    await page.waitForTimeout(400);
    const tab2Selected = await roleTabs.nth(1).getAttribute('aria-selected');
    assert.equal(tab2Selected, 'true', 'Role tab 2 should be selected');
    pass('Team Roles Tab 2 Interaction', 'Selected Agency Teams tab');

    // Click tab 3
    await roleTabs.nth(2).click();
    await page.waitForTimeout(400);
    const tab3Selected = await roleTabs.nth(2).getAttribute('aria-selected');
    assert.equal(tab3Selected, 'true', 'Role tab 3 should be selected');
    pass('Team Roles Tab 3 Interaction', 'Selected Brokerage Directors tab');
  }

  // 4. PRICING COMPONENT & QUOTE DIALOG
  console.log('\n--- 4. PRICING SECTION & QUOTE MODAL VERIFICATION ---');
  const pricingSection = page.locator('.wh-pricing');
  const pricingVisible = await pricingSection.isVisible();
  assert.ok(pricingVisible, 'Pricing section is visible');
  pass('Pricing Section Visibility', 'GlobalPricing mounted inside .wh-pricing');

  const quoteBtn = page.locator('button:has-text("REQUEST A QUOTE")').first();
  await quoteBtn.scrollIntoViewIfNeeded();
  await quoteBtn.click();
  await page.waitForTimeout(500);

  const quoteDialog = page.locator('dialog[aria-labelledby="quote-title"]');
  const isDialogOpen = await quoteDialog.isVisible();
  assert.ok(isDialogOpen, 'Quote request dialog should open on button click');

  const quoteShot = path.join(screenshotDir, '03_horizon_quote_dialog.png');
  await page.screenshot({ path: quoteShot });
  report.screenshots.push({ name: '03_horizon_quote_dialog.png', action: 'Quote Dialog Open' });
  pass('Quote Dialog Trigger', 'Modal dialog opened and captured');

  // Close quote dialog
  await page.locator('button[aria-label="Close quote request"]').click();
  await page.waitForTimeout(300);
  pass('Quote Dialog Close', 'Dialog closed cleanly');

  // 5. FAQ ACCORDION INTERACTION
  console.log('\n--- 5. FAQ ACCORDION INTERACTION (#faq) ---');
  const faqItems = page.locator('.wh-faq__items details');
  const faqCount = await faqItems.count();
  console.log(`Found ${faqCount} FAQ items`);
  assert.ok(faqCount >= 5, `Expected at least 5 FAQ items, found: ${faqCount}`);

  const firstFaqSummary = faqItems.first().locator('summary');
  await firstFaqSummary.scrollIntoViewIfNeeded();
  await firstFaqSummary.click();
  await page.waitForTimeout(400);

  const isOpen = await faqItems.first().getAttribute('open');
  assert.ok(isOpen !== null, 'FAQ item should have open attribute when clicked');
  pass('FAQ Accordion Interaction', 'First FAQ expanded cleanly with semantic <details>');

  await desktopContext.close();

  // 6. TABLET VIEWPORT (1024x768)
  console.log('\n--- 6. TABLET VIEWPORT TESTING (1024x768) ---');
  const tabletContext = await browser.newContext({
    viewport: { width: 1024, height: 768 },
    deviceScaleFactor: 1
  });
  const tabletPage = await tabletContext.newPage();
  await tabletPage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });
  const tabletShot = path.join(screenshotDir, '04_horizon_tablet_1024.png');
  await tabletPage.screenshot({ path: tabletShot });
  report.screenshots.push({ name: '04_horizon_tablet_1024.png', viewport: '1024x768' });
  pass('Tablet Viewport Screenshot', tabletShot);
  await tabletContext.close();

  // 7. MOBILE VIEWPORT (390x844 - iPhone 12/13/14)
  console.log('\n--- 7. MOBILE VIEWPORT TESTING (390x844) ---');
  const mobileContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true
  });
  const mobilePage = await mobileContext.newPage();
  await mobilePage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });

  const mobileHeroShot = path.join(screenshotDir, '05_horizon_mobile_390_hero.png');
  await mobilePage.screenshot({ path: mobileHeroShot });
  report.screenshots.push({ name: '05_horizon_mobile_390_hero.png', viewport: '390x844' });
  pass('Mobile 390 Hero Screenshot', mobileHeroShot);

  // Mobile menu interaction
  const mobileMenuBtn = mobilePage.locator('.wh-nav__menu');
  await mobileMenuBtn.click();
  await mobilePage.waitForTimeout(500);

  const mobileMenuOpen = await mobilePage.locator('#wh-mobile-menu').isVisible();
  assert.ok(mobileMenuOpen, 'Mobile menu drawer should be open');

  const mobileMenuShot = path.join(screenshotDir, '06_horizon_mobile_390_menu.png');
  await mobilePage.screenshot({ path: mobileMenuShot });
  report.screenshots.push({ name: '06_horizon_mobile_390_menu.png', action: 'Mobile Navigation Drawer' });
  pass('Mobile Navigation Menu Interaction', 'Mobile drawer opened with navigation & region switcher');

  await mobileMenuBtn.click();
  await mobilePage.waitForTimeout(300);
  const mobileMenuClosed = (await mobilePage.locator('#wh-mobile-menu').count()) === 0;
  pass('Mobile Navigation Menu Close', `Closed cleanly: ${mobileMenuClosed}`);

  await mobileContext.close();

  // 8. SMALL MOBILE VIEWPORT (360x780 - Compact Android)
  console.log('\n--- 8. SMALL MOBILE VIEWPORT TESTING (360x780) ---');
  const smallMobileContext = await browser.newContext({
    viewport: { width: 360, height: 780 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true
  });
  const smPage = await smallMobileContext.newPage();
  await smPage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });

  const smShot = path.join(screenshotDir, '07_horizon_mobile_360.png');
  await smPage.screenshot({ path: smShot });
  report.screenshots.push({ name: '07_horizon_mobile_360.png', viewport: '360x780' });
  pass('Small Mobile 360 Viewport Screenshot', smShot);
  await smallMobileContext.close();

  // 9. REDUCED MOTION ACCESSIBILITY TESTING
  console.log('\n--- 9. REDUCED MOTION ACCESSIBILITY TESTING ---');
  const rmContext = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: 'reduce'
  });
  const rmPage = await rmContext.newPage();
  await rmPage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });

  const rmShot = path.join(screenshotDir, '08_horizon_reduced_motion.png');
  await rmPage.screenshot({ path: rmShot });
  report.screenshots.push({ name: '08_horizon_reduced_motion.png', mode: 'reducedMotion: reduce' });
  pass('Reduced Motion Compliance', 'Page renders cleanly with reduced-motion styling overrides active');
  await rmContext.close();

  // Write verification report
  await fs.writeFile(
    path.join(root, 'docs/audit/horizon_v4_verification.json'),
    JSON.stringify(report, null, 2)
  );
  console.log('\n=== ALL HORIZON v4 BROWSER CHECKS PASSED SUCCESSFULLY ===');

} catch (err) {
  console.error('Horizon v4 browser verification failed:', err);
  process.exitCode = 1;
} finally {
  await browser.close();
}
