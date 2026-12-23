// Read-only Playwright checks. Use --suggestions or --member-menu for offline journeys.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const path = require('node:path');
const chromium = require('./browser.cjs');

const fixtureOrigin = 'http://wiki-fixture.invalid';

async function routeWikiFixture(context, edition) {
    const app = path.resolve(__dirname, '../../../app');
    await context.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.origin !== fixtureOrigin) return route.abort();
        if (['/reader/wiki.css', '/reader/wiki.js'].includes(url.pathname)) {
            return route.fulfill({ path: path.join(app, 'public/visitor', path.basename(url.pathname)) });
        }
        if (!/^\/(en|fr)\/wiki\//.test(url.pathname)) return route.abort();
        const [status, body, headers] = JSON.parse(execFileSync('python3', [
            '-IB', path.join(app, 'tests/v1-wiki.py'), '--suggestion-route', edition(), url.pathname + url.search
        ], { encoding: 'utf8', timeout: 5000 }));
        return route.fulfill({ status, body, headers, contentType: 'text/html; charset=utf-8' });
    });
}

async function memberMenuJourney(browser) {
    for (const [width, height, touch] of [[320, 568, true], [390, 240, true], [768, 720, false], [1440, 900, false]]) {
        const context = await browser.newContext({
            viewport: { width, height }, hasTouch: touch, serviceWorkers: 'block'
        });
        try {
            await routeWikiFixture(context, () => 'empty');
            const page = await context.newPage();
            page.setDefaultTimeout(4500);
            const backgroundRequests = [];
            page.on('request', request => {
                if (['fetch', 'xhr'].includes(request.resourceType())) backgroundRequests.push(request.url());
            });
            const member = page.locator('.member');
            const summary = page.locator('.member summary');
            const panel = member.locator('.preferences-panel');
            const links = member.locator('a');
            const preferences = page.locator('.preferences summary');
            const alternate = page.locator('[data-wiki-alternate]');
            const theme = page.locator('[data-wiki-theme]');
            const outside = page.locator('.masthead');
            const pointer = touch ? 'tap' : 'click';
            const isFocused = locator => locator.evaluate(node => node === document.activeElement);

            for (const [lang, heading, requests] of [
                ['fr', 'Espace membre', 'Demandes de connaissances'],
                ['en', 'Member area', 'Knowledge requests']
            ]) {
                assert.equal((await page.goto(fixtureOrigin + '/' + lang + '/wiki/')).status(), 200);
                assert.equal(await summary.getAttribute('aria-label'), heading);
                assert.equal(await summary.locator('svg[aria-hidden="true"]').count(), 1);
                await panel.waitFor({ state: 'hidden' });
                for (const light of [false, true]) {
                    await theme.setChecked(light);
                    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme),
                        light ? 'light' : 'dark');
                    await summary.press(light ? 'Enter' : 'Space');
                    await panel.waitFor();
                    assert.equal(await panel.locator('strong').innerText(), heading);
                    assert.equal(await links.count(), 3);
                    assert(await panel.evaluate(node => {
                        const box = node.getBoundingClientRect();
                        return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight
                            && document.documentElement.scrollWidth <= innerWidth;
                    }), `Member panel should fit ${width}×${height} (${lang}, ${light ? 'light' : 'dark'})`);

                    const icons = new Set();
                    for (const [index, [path, label]] of [
                        ['requests', requests], ['contribute', 'Contributions'], ['inbox', 'Notifications']
                    ].entries()) {
                        const link = panel.getByRole('link', { name: label, exact: true });
                        assert.equal(await link.getAttribute('href'), `/${path}/?lang=${lang}`);
                        const icon = link.locator('svg[aria-hidden="true"] path');
                        icons.add(await icon.getAttribute('d'));
                        await page.keyboard.press('Tab');
                        assert(await isFocused(link), `Tab should focus ${label} at position ${index + 1}`);
                        assert(await link.evaluate(node => {
                            const style = getComputedStyle(node);
                            const row = node.getBoundingClientRect();
                            const container = node.parentElement.getBoundingClientRect();
                            return row.width >= 44 && row.height >= 44 && row.top >= container.top
                                && row.bottom <= container.bottom + 1 && style.textDecorationLine === 'none'
                                && style.borderBlockStartWidth === '0px' && style.borderBlockEndWidth === '0px'
                                && style.outlineStyle === 'solid' && parseFloat(style.outlineWidth) >= 2;
                        }), `Action should stay visible with a full-size target and a focus outline (${label})`);
                    }
                    assert.equal(icons.size, 3, 'Each action should have a distinct icon');
                    await page.keyboard.press('Escape');
                    await panel.waitFor({ state: 'hidden' });
                    assert(await isFocused(summary), 'Escape should restore focus to the member summary');

                    await summary[pointer]();
                    await panel.waitFor();
                    if (!touch) {
                        const first = links.first();
                        const before = await first.evaluate(node => getComputedStyle(node).backgroundColor);
                        await first.hover();
                        assert.notEqual(await first.evaluate(node => getComputedStyle(node).backgroundColor), before);
                    }
                    await outside[pointer]({ position: { x: 1, y: 1 } });
                    await panel.waitFor({ state: 'hidden' });

                    await summary.press('Enter');
                    await links.last().focus();
                    await page.keyboard.press('Tab');
                    assert(await isFocused(preferences));
                    await panel.waitFor({ state: 'hidden' });
                    await page.keyboard.press('Enter');
                    await alternate.waitFor();
                    assert.equal(await alternate.getAttribute('hreflang'), lang === 'fr' ? 'en' : 'fr');
                    await summary[pointer]();
                    await panel.waitFor();
                    await alternate.waitFor({ state: 'hidden' });
                    await summary[pointer]();
                    await panel.waitFor({ state: 'hidden' });
                }
            }
            assert.deepEqual(backgroundRequests, [], 'Member menu and preferences should not fetch account data');
        } finally {
            await context.close();
        }
    }
    console.log('PASS member menu in French and English, both themes, at 320, 390, 768 and 1440px');
}

async function suggestionJourney(browser) {
    const origin = fixtureOrigin;
    let edition = 'empty';
    const context = await browser.newContext({ serviceWorkers: 'block' });
    try {
        await routeWikiFixture(context, () => edition);
        const page = await context.newPage();
        page.setDefaultTimeout(4500);
        const checkWidth = async () => assert(
            await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), page.url());
        for (const [family, locale, width, bridge] of [
            ['fr', 'fr-ca', 320, 'pont > 100 m'],
            ['en', 'en-gb', 1440, 'bridge > 100 m']
        ]) {
            await page.setViewportSize({ width, height: 900 });
            const root = origin + '/' + family + '/wiki/';
            const home = root + '?lang=' + locale;
            const guide = page.locator('.query-guide');
            const links = guide.locator('a');
            const search = page.locator('form.search input[name=q]');
            edition = 'empty';
            assert.equal((await page.goto(home)).status(), 200);
            assert.equal(await links.count(), 0, 'No suggestion links in an empty edition');
            await search.fill('Peak Amber');
            await search.press('Enter');
            await page.waitForURL(url => url.searchParams.get('q') === 'Peak Amber');
            assert.equal(new URL(page.url()).searchParams.get('lang'), locale);
            assert.equal(await page.locator('.destinations').count(), 0);
            await checkWidth();

            edition = 'populated';
            assert.equal((await page.goto(home)).status(), 200);
            assert.equal(await guide.evaluate(el => el.open), false);
            await guide.locator(':scope > summary').focus();
            await page.keyboard.press('Enter');
            assert.equal(await guide.evaluate(el => el.open), true);
            await checkWidth();
            const groups = guide.locator('.query-list details');
            for (const summary of await groups.locator('summary').all()) {
                if (!await summary.evaluate(el => el.parentElement.open)) await summary.click();
                await checkWidth();
            }
            const urls = await links.evaluateAll(nodes => nodes.map(node => node.href));
            assert(urls.length > 0, 'Populated edition should offer search examples');
            assert.equal(new Set(urls).size, urls.length);
            for (const url of urls) {
                const target = new URL(url);
                assert.equal(target.origin + target.pathname, root);
                assert.equal(target.searchParams.get('lang'), locale);
                assert(target.searchParams.get('q')?.trim(), url);
            }
            const first = guide.locator('a:visible').first();
            const clicked = await first.evaluate(node => node.href);
            await first.focus();
            await page.keyboard.press('Enter');
            await page.waitForURL(clicked);
            let multiple = 0;
            for (const url of [clicked, ...urls.filter(url => url !== clicked)]) {
                if (url !== clicked) assert.equal((await page.goto(url)).status(), 200, url);
                const results = page.locator('.destinations > li');
                const count = await results.count();
                assert(count >= 1, url);
                if (count >= 2) multiple++;
                assert.equal(await page.locator('.query-choices').count(), 0, url);
                assert.equal(await search.inputValue(), new URL(url).searchParams.get('q'));
                await checkWidth();
            }
            assert(5 * multiple >= 4 * urls.length, `${locale}: ${multiple}/${urls.length} multi-result examples`);
            console.log(`PASS ${locale} browser suggestions: ${urls.length} with hits, ${multiple} with at least two`);

            assert.equal((await page.goto(root + '?' + new URLSearchParams({ lang: locale, q: bridge }))).status(), 200);
            const choices = page.locator('.query-choices a');
            assert.equal(await choices.count(), 2);
            await checkWidth();
            await choices.first().focus();
            await page.keyboard.press('Enter');
            await page.locator('.search-term').waitFor();
            assert.equal(new URL(page.url()).searchParams.get('lang'), locale);
            assert.match(await search.inputValue(), /longueur|length/);
            await checkWidth();

            edition = 'withdrawn';
            assert.equal((await page.goto(home)).status(), 200);
            assert.equal(await links.count(), 0, 'Withdrawn measurements should no longer supply examples');
            await search.fill('Peak Amber');
            await search.press('Enter');
            await page.locator('.destinations > li').waitFor();
        }
    } finally {
        await context.close();
    }
}

async function markdownJourney(page, origin, checkWidth) {
    const views = page.locator('.views');
    const control = name => views.getByRole('link', { name, exact: true });
    const markdown = page.locator('.markdown-view');
    const formatted = markdown.and(page.locator('[data-markdown-mode="formatted"]'));
    const raw = markdown.and(page.locator('[data-markdown-mode="raw"]')).locator('pre code');
    const moon = /^(?:Lune|Moon)$/i;

    const destination = async link => {
        const url = new URL(await link.evaluate(node => node.href));
        assert.equal(url.origin, origin, url.href);
        return url;
    };
    const follow = async (link, url) => {
        await link.click();
        await page.waitForURL(url.href);
    };

    for (const [lang, region, formattedName, rawName] of [
        ['fr', 'fr-ca', 'Formaté', 'Brut'],
        ['en', 'en-gb', 'Formatted', 'Raw']
    ]) {
        const wiki = `/${lang}/wiki/`;
        const article = wiki + 'lune';
        const excerpt = lang === 'fr' ? /satellite naturel/i : /satellite naturel|natural satellite/i;
        const readFormatted = async () => {
            await formatted.waitFor();
            await views.getByText(formattedName, { exact: true }).waitFor();
            await formatted.locator('p').filter({ hasText: excerpt }).first().waitFor();
            await checkWidth();
        };
        const readRaw = async () => {
            await raw.waitFor();
            await views.getByText(rawName, { exact: true }).waitFor();
            const source = await raw.textContent();
            assert.match(source, /^# (?:Lune|Moon)\s*$/im, page.url());
            assert.match(source, excerpt, page.url());
            assert.equal(await raw.locator('a').count(), 0, page.url());
            await checkWidth();
            return source;
        };

        for (const width of [1440, 320, 390]) {
            await page.setViewportSize({ width, height: 900 });
            const locale = width === 1440 ? lang : region;
            const start = origin + article + (locale === lang ? '' : '?lang=' + locale);
            assert.equal((await page.goto(start)).status(), 200, start);
            await page.locator('main').getByRole('heading', { level: 1, name: moon }).waitFor();
            await checkWidth();

            const articleTarget = async (link, suffix, revision = null) => {
                const url = await destination(link);
                assert.equal(url.pathname, article + suffix, url.href);
                assert.equal(url.searchParams.get('lang') ?? lang, locale, url.href);
                assert.equal(url.searchParams.get('revision'), revision, url.href);
                return url;
            };
            const entry = control('Markdown');
            const formattedUrl = await articleTarget(entry, '/markdown');
            await follow(entry, formattedUrl);
            await readFormatted();

            const earthLinks = await formatted.getByRole('link', { name: /^(?:Terre|Earth)$/i }).all();
            assert(earthLinks.length > 0, page.url());
            for (const link of earthLinks) {
                const url = await destination(link);
                assert(url.pathname.startsWith(wiki), url.href);
                assert.match(url.pathname.slice(wiki.length), /^(?:terre|earth)(?:\/markdown)?$/, url.href);
            }
            const versions = formatted.getByRole('link', { name: /^(?:Version|Révision|Revision) 1$/i });
            const versionUrls = [];
            for (const link of await versions.all()) {
                versionUrls.push(await articleTarget(link, '/markdown', '1'));
            }

            assert(versionUrls.length > 0, page.url());
            const rawControl = control(rawName);
            await follow(rawControl, await articleTarget(rawControl, '/markdown/raw'));
            const currentSource = await readRaw();
            const formattedControl = control(formattedName);
            assert.equal((await articleTarget(formattedControl, '/markdown')).href, formattedUrl.href);

            if (width === 1440) {
                await follow(formattedControl, formattedUrl);
                await follow(versions.first(), versionUrls[0]);
                await readFormatted();
                await follow(rawControl, await articleTarget(rawControl, '/markdown/raw', '1'));
                assert.notEqual(await readRaw(), currentSource, 'Moon revision 1 should have distinct source');
            }

            const back = control('Wiki');
            await follow(back, await articleTarget(back, ''));
            await page.locator('main').getByRole('heading', { level: 1, name: moon }).waitFor();
            assert.equal(await markdown.count(), 0, page.url());
            await checkWidth();
            console.log(`PASS ${locale} Markdown at ${width}px (${earthLinks.length} Earth links, ${versionUrls.length} revision 1 links)`);
        }
    }
}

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
        if (process.argv[2] !== '--suggestions') await memberMenuJourney(browser);
        if (process.argv[2] === '--member-menu') return;
        await suggestionJourney(browser);
        if (process.argv[2] === '--suggestions') return;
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
                const selection = page.locator('.atlas-examples a');
                assert(await selection.count() >= 2, 'The installed catalogue should offer two articles');
                for (const link of await selection.all()) {
                    await link.focus();
                    const target = new URL(await link.getAttribute('href'), origin);
                    await page.keyboard.press('Enter');
                    await page.waitForURL(target.href);
                    await page.goBack();
                    await page.waitForURL(origin + wikiPath);
                }
                if (lang === 'fr' && width === 320) {
                    const query = encodeURIComponent('montagnes de plus de 4 000 m');
                    assert.equal((await page.goto(origin + wikiPath + '?q=' + query)).status(), 200);
                    const hits = await page.locator('main .destinations a').evaluateAll(
                        links => links.map(link => new URL(link.href).pathname));
                    assert(hits.includes(wikiPath + 'denali-montagne'));
                    assert(hits.includes(wikiPath + 'mont-whitney'));
                    const sources = await page.locator('main .destinations .context a').allTextContents();
                    assert(sources.length >= 2);
                    for (const source of sources) {
                        assert((source.match(/Relevé documentaire du/g) || []).length <= 1, source);
                    }
                    await page.goto(origin + wikiPath);
                }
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
                    assert(await page.evaluate(() => {
                        const panel = document.querySelector('.project');
                        const selection = document.querySelector('.atlas-examples');
                        return panel.getBoundingClientRect().top > selection.getBoundingClientRect().bottom
                            && getComputedStyle(panel).backgroundColor !== getComputedStyle(selection).backgroundColor;
                    }), 'Project and catalogue should be visually separate');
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
            const heading = lang === 'fr' ? 'Recherche invalide' : 'Invalid search';
            assert.equal(await page.locator('main h1').innerText(), heading);
            assert.equal(await page.title(), heading + ' · Omniscenda');
            const help = page.locator('main p#query-error');
            assert.equal(await help.innerText(), lang === 'fr'
                ? 'La contrainte de hauteur est invalide. Essayez « monument > 300 m ».'
                : 'Invalid height constraint. Try “monument > 300 m”.');
            assert.ok(await help.evaluate(node => getComputedStyle(node).fontSize === getComputedStyle(document.body).fontSize));
            const validExample = page.locator('.query-guide[open] a').first();
            assert.ok(await validExample.isVisible());
            assert.ok(new URL(await validExample.getAttribute('href'), origin).searchParams.has('q'));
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
        await markdownJourney(page, origin, checkWidth);
    } finally {
        await browser.close();
    }
}

main().catch(error => {
    console.error(error.message);
    process.exitCode = 1;
});
