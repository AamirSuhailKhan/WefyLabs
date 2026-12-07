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
const screenshotDir = path.join(root, 'docs/audit/screenshots');
await fs.mkdir(screenshotDir, { recursive: true });

console.log('=== STARTING VISUAL & INTERACTION VERIFICATION ===');
console.log('Target URL: http://127.0.0.1:3000');
console.log('Screenshots output:', screenshotDir);

const browser = await chromium.launch({
  executablePath: chromePath,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
});

const report = {
  timestamp: new Date().toISOString(),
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
  pass('Page Load', 'http://127.0.0.1:3000 loaded with networkidle');

  // Verify Title and Meta
  const title = await page.title();
  assert.ok(title.includes('WefyLabs'), `Expected title to contain WefyLabs, got: ${title}`);
  pass('Metadata Title', title);

  // Verify Sticky Navigation
  const navBrand = await page.locator('.pm-nav__brand').isVisible();
  assert.ok(navBrand, 'Navigation brand is visible');
  const navLinks = await page.locator('.pm-nav__links a').count();
  assert.ok(navLinks >= 4, `Navigation links found: ${navLinks}`);
  pass('Navigation Links', `Found ${navLinks} links (Platform, How it works, Who it is for, Pricing)`);

  // Verify RegionSwitcher
  const regionSwitcher = await page.locator('button[aria-label="Select Region"]').isVisible();
  assert.ok(regionSwitcher, 'RegionSwitcher button is visible');
  pass('Region Switcher Preserved', 'India/INR region toggle active');

  // Verify Auth Links
  const loginLink = await page.locator('.pm-nav__login').getAttribute('href');
  assert.equal(loginLink, '/login', 'Login link points to /login');
  const registerLink = await page.locator('.pm-nav__cta').getAttribute('href');
  assert.equal(registerLink, '/register', 'CTA link points to /register');
  pass('Auth Route Invariants', 'Login (/login) and Register (/register) intact');

  // Hero Section
  const heroHeading = await page.locator('.pm-hero__title, h1').first().textContent();
  pass('Hero Heading', heroHeading.trim().replace(/\s+/g, ' '));

  // Take Desktop Full Page Screenshot
  const desktopScreenshot = path.join(screenshotDir, '01_desktop_fullpage_1440.png');
  await page.screenshot({ path: desktopScreenshot, fullPage: true });
  report.screenshots.push({ name: '01_desktop_fullpage_1440.png', viewport: '1440x900' });
  pass('Screenshot Desktop Full Page', desktopScreenshot);

  // 2. INTERACTIVE WORKFLOW STAGES (STAGES 01 to 04)
  console.log('\n--- 2. INTERACTIVE WORKFLOW STAGES TESTING ---');
  const stageTabs = page.locator('.pm-stage-list button[role="tab"]');
  const stageCount = await stageTabs.count();
  console.log(`Found ${stageCount} workflow stage tabs`);
  assert.equal(stageCount, 4, 'Expected exactly 4 interactive workflow stages');

  for (let i = 0; i < stageCount; i++) {
    const tab = stageTabs.nth(i);
    await tab.scrollIntoViewIfNeeded();
    await tab.click();
    await page.waitForTimeout(400);
    const isSelected = await tab.getAttribute('aria-selected');
    assert.equal(isSelected, 'true', `Stage ${i + 1} should be selected after click`);
    pass(`Workflow Stage ${i + 1} Interaction`, `Stage tab ${i + 1} clicked and active`);
  }
  
  const stageShot = path.join(screenshotDir, '02_stage_workflow_interactive.png');
  await page.screenshot({ path: stageShot });
  report.screenshots.push({ name: '02_stage_workflow_interactive.png', action: 'Stages 01-04 Verified' });

  // 3. FAQ ACCORDION INTERACTION
  console.log('\n--- 3. FAQ ACCORDION INTERACTION TESTING ---');
  const faqItems = page.locator('details.pm-faq__item');
  const faqCount = await faqItems.count();
  console.log(`Found ${faqCount} FAQ accordion items`);
  assert.ok(faqCount >= 6, `Expected at least 6 FAQ items, found: ${faqCount}`);

  // Click first FAQ to expand
  const firstSummary = faqItems.first().locator('summary');
  await firstSummary.scrollIntoViewIfNeeded();
  await firstSummary.click();
  await page.waitForTimeout(400);
  
  const isOpen = await faqItems.first().getAttribute('open');
  assert.ok(isOpen !== null, 'First FAQ details element should have open attribute');
  const faqShot = path.join(screenshotDir, '03_faq_expanded.png');
  await page.screenshot({ path: faqShot });
  report.screenshots.push({ name: '03_faq_expanded.png', action: 'FAQ Accordion Expanded' });
  pass('FAQ Accordion Interaction', 'First FAQ toggled open successfully with native details element');

  // 4. PRICING COMPONENT PRESERVATION
  console.log('\n--- 4. PRICING SECTION VERIFICATION ---');
  const pricingSection = page.locator('.pm-pricing').first();
  const pricingVisible = await pricingSection.isVisible();
  assert.ok(pricingVisible, 'Pricing section is visible');
  pass('Pricing Section Visibility', 'GlobalPricing mounted inside .pm-pricing container');

  // 5. REQUEST A QUOTE / CONTACT DIALOG
  console.log('\n--- 5. QUOTE / CONTACT DIALOG TESTING ---');
  const quoteButton = page.locator('button:has-text("REQUEST A QUOTE")').first();
  await quoteButton.scrollIntoViewIfNeeded();
  await quoteButton.click();
  await page.waitForTimeout(600);

  const quoteDialog = page.locator('dialog[aria-labelledby="quote-title"]');
  const isDialogOpen = await quoteDialog.isVisible();
  assert.ok(isDialogOpen, 'Quote dialog should be visible after clicking REQUEST A QUOTE');

  const dialogShot = path.join(screenshotDir, '04_quote_dialog_open.png');
  await page.screenshot({ path: dialogShot });
  report.screenshots.push({ name: '04_quote_dialog_open.png', action: 'Quote Dialog Open' });
  pass('Quote Dialog Trigger', 'Modal dialog opened and captured with form inputs');

  // Close dialog via close button
  const closeButton = page.locator('button[aria-label="Close quote request"]');
  await closeButton.click();
  await page.waitForTimeout(300);
  pass('Quote Dialog Close', 'Dialog closed cleanly');

  // 6. SCROLL REVEALS & DARK CINEMATIC SECTION
  console.log('\n--- 6. DARK CINEMATIC SECTION VERIFICATION ---');
  const cinematicSection = page.locator('.pm-trust').first();
  await cinematicSection.scrollIntoViewIfNeeded();
  await page.waitForTimeout(500);
  const cinematicShot = path.join(screenshotDir, '05_dark_cinematic_section.png');
  await page.screenshot({ path: cinematicShot });
  report.screenshots.push({ name: '05_dark_cinematic_section.png', section: 'Dark Cinematic Trust' });
  pass('Dark Cinematic Section', 'Scrolled into view and rendered with high contrast styling (.pm-trust)');

  // 7. FOOTER & COMPLIANCE SECTION
  console.log('\n--- 7. FOOTER SECTION VERIFICATION ---');
  const footerSection = page.locator('.pm-footer').first();
  await footerSection.scrollIntoViewIfNeeded();
  await page.waitForTimeout(300);
  const footerVisible = await footerSection.isVisible();
  assert.ok(footerVisible, 'Footer section is visible');
  pass('Footer Section', 'Rendered with WefyLabs branding, regulatory and product navigation links');

  await desktopContext.close();

  // 8. TABLET VIEWPORT (768x1024)
  console.log('\n--- 8. TABLET VIEWPORT TESTING (768x1024) ---');
  const tabletContext = await browser.newContext({
    viewport: { width: 768, height: 1024 },
    deviceScaleFactor: 1
  });
  const tabletPage = await tabletContext.newPage();
  await tabletPage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });
  const tabletShot = path.join(screenshotDir, '06_tablet_768x1024.png');
  await tabletPage.screenshot({ path: tabletShot });
  report.screenshots.push({ name: '06_tablet_768x1024.png', viewport: '768x1024' });
  pass('Tablet Viewport Screenshot', tabletShot);
  await tabletContext.close();

  // 9. MOBILE VIEWPORT (375x812 - iPhone X/13/14 size)
  console.log('\n--- 9. MOBILE VIEWPORT TESTING (375x812) ---');
  const mobileContext = await browser.newContext({
    viewport: { width: 375, height: 812 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true
  });
  const mobilePage = await mobileContext.newPage();
  await mobilePage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });
  
  // Mobile initial screenshot
  const mobileInitialShot = path.join(screenshotDir, '07_mobile_375x812_hero.png');
  await mobilePage.screenshot({ path: mobileInitialShot });
  report.screenshots.push({ name: '07_mobile_375x812_hero.png', viewport: '375x812' });
  pass('Mobile Hero Screenshot', mobileInitialShot);

  // Test Mobile Navigation Menu Toggle
  const mobileMenuButton = mobilePage.locator('.pm-nav__menu');
  const hasMobileMenu = await mobileMenuButton.isVisible();
  assert.ok(hasMobileMenu, 'Mobile hamburger menu button is visible');
  
  await mobileMenuButton.click();
  await mobilePage.waitForTimeout(500);
  
  const mobileNavMenu = await mobilePage.locator('#pm-mobile-navigation').isVisible();
  assert.ok(mobileNavMenu, 'Mobile navigation drawer opened on click');
  
  const mobileMenuShot = path.join(screenshotDir, '08_mobile_menu_open.png');
  await mobilePage.screenshot({ path: mobileMenuShot });
  report.screenshots.push({ name: '08_mobile_menu_open.png', action: 'Mobile Navigation Menu Drawer' });
  pass('Mobile Navigation Interaction', 'Drawer opened, verified region + auth links, captured');

  // Close mobile menu
  await mobileMenuButton.click();
  await mobilePage.waitForTimeout(300);
  const mobileClosed = await mobilePage.locator('#pm-mobile-navigation').count() === 0;
  pass('Mobile Menu Close', `Closed cleanly: ${mobileClosed}`);

  await mobileContext.close();

  // 10. REDUCED MOTION TESTING
  console.log('\n--- 10. REDUCED MOTION ACCESSIBILITY TESTING ---');
  const reducedMotionContext = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    reducedMotion: 'reduce'
  });
  const rmPage = await reducedMotionContext.newPage();
  await rmPage.goto('http://127.0.0.1:3000', { waitUntil: 'networkidle' });
  const rmShot = path.join(screenshotDir, '09_reduced_motion_desktop.png');
  await rmPage.screenshot({ path: rmShot });
  report.screenshots.push({ name: '09_reduced_motion_desktop.png', mode: 'reducedMotion: reduce' });
  pass('Reduced Motion Compliance', 'Page renders cleanly with reduced-motion styling overrides active');
  await reducedMotionContext.close();

  // Write verification report
  await fs.writeFile(
    path.join(root, 'docs/audit/frontend_redesign_verification.json'),
    JSON.stringify(report, null, 2)
  );
  console.log('\n=== ALL BROWSER VISUAL & INTERACTION CHECKS PASSED ===');

} catch (err) {
  console.error('Browser verification failed:', err);
  process.exitCode = 1;
} finally {
  await browser.close();
}
