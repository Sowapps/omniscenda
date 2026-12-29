// Offline Playwright smoke test for the shared FORGE installation.
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const assert = require('node:assert/strict');
const chromium = require('./browser.cjs');

async function check(channel) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'os-browser-'));
  let browser;
  try {
    browser = await chromium.launch({
      channel, headless: true, timeout: 10000,
      env: {PATH: process.env.PATH, LANG: 'C.UTF-8', HOME: home,
            XDG_CONFIG_HOME: path.join(home,'config'), XDG_CACHE_HOME: path.join(home,'cache')}
    });
    const page = await browser.newPage({offline: true});
    page.setDefaultTimeout(3000);
    await page.setContent('<button onclick="this.textContent=42">Test</button>');
    await page.getByText('Test').click();
    assert.equal(await page.locator('button').innerText(), '42');
    assert.ok((await page.screenshot()).length);
    return browser.version();
  } finally {
    try {
      if (browser) {
        await browser.close();
        assert.equal(browser.isConnected(), false);
      }
    } finally {
      fs.rmSync(home, {recursive:true, force:true});
    }
  }
}

(async () => {
  for (const channel of [undefined, 'chromium']) {
    console.log('OK', channel || 'headless shell', await check(channel));
  }
})().catch(error => { console.error(error.message.split('\n')[0]); process.exitCode = 1; });
