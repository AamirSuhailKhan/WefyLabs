const { chromium } = require('../apps/web/node_modules/playwright-core');

(async () => {
  const browser = await chromium.launch({
    executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    headless: true
  });
  const page = await browser.newPage();
  
  page.on('response', resp => {
    if (resp.url().includes('/auth/') || resp.url().includes('/api/')) {
      console.log('  [HTTP RESPONSE]', resp.status(), resp.request().method(), resp.url());
    }
  });

  console.log('Navigating to /register...');
  await page.goto('http://127.0.0.1:3000/register', { waitUntil: 'domcontentloaded' });
  
  const rand = Date.now().toString().slice(-6);
  const email = `test.agent.${rand}@wefylabs.com`;
  const phone = `+9198${rand}12`;
  
  console.log(`Filling form with email=${email}, phone=${phone}...`);
  await page.fill('input[placeholder="First Last"]', 'Test Agent');
  await page.fill('input[placeholder="you@example.com"]', email);
  await page.fill('input[placeholder="••••••••"]', 'SecureP@ss2026!');
  
  // Phone input has placeholder "+91 XXXXX XXXXX"
  const phoneInputs = await page.$$('input[type="tel"]');
  if (phoneInputs.length > 0) {
    await phoneInputs[0].fill(phone);
  }

  console.log('Clicking submit button...');
  const submitBtn = await page.$('button[type="submit"]');
  if (submitBtn) {
    await submitBtn.click();
  }

  await page.waitForTimeout(3000);
  console.log('Current URL:', page.url());
  const token = await page.evaluate(() => localStorage.getItem('wefylabs_token'));
  console.log('Token in localStorage:', token ? token.slice(0, 20) + '...' : null);
  
  await browser.close();
})();

