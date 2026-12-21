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
            ['fr', 320, 'Le nom du projet', 'Sigle'],
            ['en', 320, 'The project name', 'Abbreviation'],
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
                const search = page.locator('form.search input[name=q]');
                assert(await search.evaluate(input => {
                    const style = getComputedStyle(input);
                    const canvas = document.createElement('canvas').getContext('2d');
                    canvas.font = style.font;
                    const width = input.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
                    return input.placeholder.length > 0 && input.getAttribute('aria-label')?.length > 0
                        && canvas.measureText(input.placeholder).width <= width;
                }), 'Search hint should fit the input');
                assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
                assert(await page.locator('body').innerText().then(s => s.includes('Omniscenda')));
            }
        }
        console.log('PASS project search, direct links, article and record at desktop and mobile widths');

        const accountRequests = [];
        page.on('request', request => {
            if (new URL(request.url()).pathname.endsWith('/v1/me')) accountRequests.push(request.url());
        });
        const checkLink = (container, href) =>
            container.locator(`a[href="${href}"], a[href="${origin}${href}"]`).waitFor();
        const checkWidth = async () =>
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
                `Horizontal overflow at ${page.viewportSize().width}px on ${page.url()}`);

        for (const [lang, memberName] of [['fr', 'Espace membre'], ['en', 'Member area']]) {
            for (const width of [320, 390, 1440]) {
                await page.setViewportSize({ width, height: 900 });
                const wikiPath = `/${lang}/wiki/`;
                accountRequests.length = 0;
                assert.equal((await page.goto(origin + wikiPath)).status(), 200);
                assert.equal(page.url(), origin + wikiPath);
                for (const selector of ['.brand', 'h1']) {
                    const title = page.locator(selector);
                    await title.waitFor();
                    assert.equal((await title.innerText()).trim(), 'OmniScenda', selector);
                }
                assert(await page.locator('link[rel~="icon"][href="/omniscenda.svg"]').count());
                const project = page.locator('.project-links');
                for (const href of [wikiPath + 'omniscenda', wikiPath + 'omniscenda/technical',
                    `/${lang}/history/omniscenda`]) {
                    await checkLink(project, href);
                }
                await checkWidth();
                assert.deepEqual(accountRequests, [], 'Wiki home requested /v1/me');

                const member = page.locator('.member');
                const summary = member.locator('summary');
                assert.equal(await summary.getAttribute('aria-label'), memberName);
                await summary.focus();
                await page.keyboard.press('Enter');
                for (const section of ['requests', 'inbox', 'contribute']) {
                    await checkLink(member, `/${section}/?lang=${lang}`);
                }
                await checkWidth();
                await page.keyboard.press('Tab');
                assert.equal(await member.locator('a:focus').count(), 1);
                await page.keyboard.press('Escape');
                await member.locator('a').first().waitFor({ state: 'hidden' });
                assert(await summary.evaluate(element => element === document.activeElement));
                const preferences = page.locator('.preferences');
                const alternate = preferences.locator('[data-wiki-alternate]');
                await preferences.locator('summary').focus();
                await page.keyboard.press('Enter');
                await alternate.waitFor();
                await checkWidth();
                await page.keyboard.press('Escape');
                assert(await preferences.locator('summary').evaluate(e => e === document.activeElement));
                const theme = page.getByRole('switch').and(page.locator('[data-wiki-theme]'));
                for (const checked of [false, true]) {
                    if ((await theme.isChecked()) !== checked) {
                        await theme.focus();
                        await page.keyboard.press('Space');
                    }
                    assert.equal(await theme.isChecked(), checked);
                    assert.equal((await page.reload()).status(), 200);
                    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme),
                        checked ? 'light' : 'dark');
                    assert.equal(await theme.isChecked(), checked, 'Theme after reload');
                    await checkWidth();
                    await page.goto(origin + '/' + lang + '/history/omniscenda');
                    const label = page.locator('.views [aria-current="page"]');
                    assert.match(await label.innerText(), lang === 'fr' ? /actuelle/ : /current/);
                    assert(await label.evaluate(node => {
                        const style = getComputedStyle(node);
                        return !node.closest('a, button, [role="button"]') && node.tabIndex < 0 &&
                            style.cursor !== 'pointer' && style.borderRadius === '0px' &&
                            style.borderTopWidth === '0px' && style.backgroundColor === 'rgba(0, 0, 0, 0)';
                    }), 'The displayed revision should read as text');
                    await checkWidth();
                    await page.goto(origin + wikiPath);
                }
            }
        }
        for (const [family, locale] of [['fr', 'fr-ca'], ['en', 'en-gb']]) {
            await page.setViewportSize({width: family === 'fr' ? 320 : 1440, height: 900});
            await page.goto(origin + '/' + family + '/wiki/?lang=' + locale);
            const guide = page.locator('.query-guide');
            assert.equal(await guide.evaluate(el => el.open), false);
            await guide.locator(':scope > summary').focus();
            await page.keyboard.press('Enter');
            const groups = guide.locator('.query-list details');
            assert.equal(await groups.count(), 5);
            for (const summary of await groups.locator('summary').all()) {
                await summary.click();
                await checkWidth();
            }
            const queries = (await groups.locator('a').evaluateAll(nodes => nodes.map(node => node.href)));
            assert.equal(new Set(queries).size, 34);
            const radius = family === 'fr' ? 'rayon moyen volumétrique' : 'volumetric mean radius';
            assert.equal(queries.filter(url => new URL(url).searchParams.get('q').includes(radius)).length, 2);
            assert(queries.every(url => new URL(url).searchParams.get('lang') === locale));
            await groups.nth(2).locator('summary').click();
            await groups.nth(2).locator('a').first().click();
            const choices = page.locator('.query-choices a');
            await choices.first().waitFor();
            assert.equal(await choices.count(), 2);
            await checkWidth();
            await choices.first().focus();
            await page.keyboard.press('Enter');
            await page.locator('.search-term').waitFor();
            assert.equal(new URL(page.url()).searchParams.get('lang'), locale);
            assert.match(await page.locator('input[name="q"]').inputValue(), /longueur|length/);
            await checkWidth();
        }
        console.log('PASS bilingual comparison examples, bridge clarification and regional language retention');
        const icon = await page.request.head(origin + '/omniscenda.svg');
        assert.equal(icon.status(), 200);
        assert.match(icon.headers()['content-type'], /^image\/svg\+xml/);
        await page.setViewportSize({ width: 320, height: 720 });
        await page.goto(origin + '/fr/wiki/');
        await page.locator('.project-links a[href*="/history/"]').click();
        await page.waitForURL(origin + '/fr/history/omniscenda');
        await page.locator('input[name="q"]').fill('Omniscenda');
        await page.locator('input[name="q"]').press('Enter');
        await page.waitForURL(origin + '/fr/wiki/?q=Omniscenda');

        await page.evaluate(() => {
            Storage.prototype.setItem = () => { throw new DOMException('Storage disabled'); };
        });
        await page.locator('[data-wiki-theme]').click();
        await page.locator('[data-wiki-theme-status]').waitFor();
        await page.locator('.preferences summary').click();
        await page.locator('[data-wiki-alternate]').click({ trial: true });
        await page.locator('.member summary').click();
        await page.locator('.member a[href^="/requests/"]').click();
        await page.locator('input[type="password"]').waitFor();
        assert.equal(new URL(page.url()).pathname, '/requests/');
        await checkWidth();
        console.log('PASS bilingual wiki home, keyboard menus and persistent themes at 320, 390 and 1440px');

        for (const locale of ['fr-ca', 'en-gb']) {
            const lang = locale.slice(0, 2);
            const query = 'monument > 300 invalid';
            const invalid = origin + '/' + lang + '/wiki/?' + new URLSearchParams({lang:locale, q:query});
            assert.equal((await page.goto(invalid)).status(), 400);
            const input = page.locator('form.search input[name=q]');
            assert.equal(await input.inputValue(), query);
            assert.equal(await input.getAttribute('aria-describedby'), 'query-error');
            await page.locator('#query-error').waitFor();
            await checkWidth();
            await input.fill('Omniscenda');
            await input.press('Enter');
            await page.waitForURL(url => url.searchParams.get('q') === 'Omniscenda');
            assert.equal(new URL(page.url()).searchParams.get('lang'), locale);
            await page.goto(origin + '/requests/?lang=' + lang);
            await page.locator('.sign-in input[type=password]').waitFor();
            await checkWidth();
        }
        console.log('PASS invalid height recovery and regional language retention');
    } finally {
        await browser.close();
    }
}

main().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
