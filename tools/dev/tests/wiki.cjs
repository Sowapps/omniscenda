// Read-only Playwright check against the local project article.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
function playwright() {
    try {
        return require.resolve('playwright');
    } catch (error) {
        const cli = '/usr/local/bin/playwright';
        if (error.code !== 'MODULE_NOT_FOUND' || !fs.existsSync(cli)) throw error;
        const directory = path.dirname(fs.realpathSync(cli));
        const cache = '/srv/forge/tools/ms-playwright';
        if (fs.existsSync(cache)) process.env.PLAYWRIGHT_BROWSERS_PATH ||= cache;
        return require.resolve(directory);
    }
}
const { chromium } = require(playwright());

async function main() {
    const browser = await chromium.launch({ headless: true });
    try {
        if (process.argv[2] === '--check') {
            const full = await chromium.launch({ channel: 'chromium', headless: true });
            try {
                const page = await full.newPage({ offline: true });
                await page.setContent('<button onclick="this.textContent=42">Test</button>');
                await page.locator('button').click();
                assert.equal(await page.locator('button').innerText(), '42');
                assert((await page.screenshot()).length);
            } finally {
                await full.close();
            }
            console.log('ready');
            return;
        }
        const port = Number(process.env.OS_PRIVATE_PORT || 18090);
        assert(Number.isInteger(port) && port > 1023 && port <= 65535);
        const origin = 'http://127.0.0.1:' + port;
        const page = await browser.newPage({ serviceWorkers: 'block' });
        page.setDefaultTimeout(4500);
        await page.route('**/*', route =>
            new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
        for (const [lang, width, heading, field] of [
            ['fr', 1440, 'Le nom du projet', 'Sigle'],
            ['en', 390, 'The project name', 'Abbreviation']
        ]) {
            await page.setViewportSize({ width, height: 900 });
            const wiki = origin + '/' + lang + '/wiki/';
            assert.equal((await page.goto(wiki + '?q=Omniscenda')).status(), 200);
            const first = page.locator('a[href*="/' + lang + '/wiki/omniscenda"]').first();
            await first.waitFor();
            const link = new URL(await first.getAttribute('href'), wiki);
            assert.equal(link.pathname, '/' + lang + '/wiki/omniscenda');
            for (const [url, label] of [[link.href, heading], [wiki + 'omniscenda/technical', field]]) {
                assert.equal((await page.goto(url)).status(), 200);
                await page.getByText(label, { exact: false }).first().waitFor();
                assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
                assert(await page.locator('body').innerText().then(s => s.includes('Omniscenda')));
            }
        }
        console.log('PASS project search, direct links, article and record at desktop and mobile widths');
    } finally {
        await browser.close();
    }
}

main().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
