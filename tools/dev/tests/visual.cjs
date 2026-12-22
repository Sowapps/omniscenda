// Driven only by checkout.py with disposable identities and a loopback installation.
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const chromium = require('./browser.cjs');
const inspect = require('./layout.cjs');
const directory = process.argv[2];
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const origin = 'http://127.0.0.1:' + Number(process.env.OS_PRIVATE_PORT);
let cases = 0;
let failures = 0;

function localUrl(route) {
    const url = new URL(route, origin);
    assert.equal(url.origin, origin);
    return url.href;
}

async function capture(page, label, lang, office, matrix = true) {
    const number = ++cases;
    for (const width of [320, 768, 1440]) {
        await page.setViewportSize({width, height: 840});
        for (const light of [false, true]) {
            if (office) {
                const isLight = () => page.evaluate(() => document.documentElement.classList.contains('light'));
                if (await isLight() !== light) await page.locator('#options button').first().click();
                assert.equal(await isLight(), light);
            } else {
                const toggle = page.locator('[data-wiki-theme]');
                if (await toggle.count()) {
                    await toggle.evaluate((input, checked) => {
                        input.checked = checked;
                        input.dispatchEvent(new Event('change', {bubbles: true}));
                    }, light);
                    assert.equal(await toggle.isChecked(), light);
                }
            }
            const result = await page.evaluate(inspect);
            const theme = light ? 'light' : 'dark';
            if (result.scheme !== theme) result.flags.push('theme not applied');
            const name = [number, lang, width, theme].join('-');
            if (result.flags.length) {
                console.error('Layout', name, label, result.flags);
                ++failures;
            }
            const record = {name, label, lang, width, theme, ...result};
            if (matrix || (width === (lang === 'fr' ? 320 : 1440) && light === (lang === 'en')) || result.flags.length) {
                record.capture = name + '.jpg';
                await page.screenshot({path: path.join(directory, record.capture), fullPage: true,
                    type: 'jpeg', quality: 78, animations: 'disabled', timeout: 15000});
            }
            fs.appendFileSync(path.join(directory, 'results.jsonl'), JSON.stringify(record) + '\n');
        }
    }
}

async function reader(page, lang) {
    const root = '/' + lang + '/wiki/';
    const query = value => root + '?' + new URLSearchParams({q: value});
    const locale = lang === 'fr' ? 'fr-ca' : 'en-gb';
    const {url: outage, body, stale} = data.recovery[lang];
    const retry = outage + '&cursor=';
    const bare = root + '?cursor=invalid';
    const states = [
        [root, 200], [query('Omniscenda'), 200], [query('absent-seed-7654321'), 200],
        [query('monument > 300 invalid'), 400], [query('bridge length > 100 foo'), 400],
        [query('pont > 20 m'), 200], [root + 'unavailable-example', 404],
        ['/' + lang + '/history/omniscenda?to=0', 400], ['/' + lang + '/help/reading', 200],
        [root + 'omniscenda', 200], [root + 'omniscenda/technical', 200],
        [root + 'omniscenda/markdown', 200], [root + 'omniscenda/markdown/raw', 200],
        ['/' + lang + '/history/omniscenda', 200],
        [retry + 'invalid', 400], [retry + stale, 409], [outage, 503], [bare, 400]
    ];
    for (const [url, expected] of states) {
        if (url === outage) {
            await page.route(localUrl(url), route => route.fulfill({
                status: 503, contentType: 'text/html; charset=utf-8', body
            }), {times: 1});
        }
        assert.equal((await page.goto(localUrl(url))).status(), expected, url);
        const recover = expected >= 400 && (url.includes('?q=') || url === bare);
        const form = page.locator('form.search[role="search"][method="get"]');
        const field = form.locator('input[name="q"]');
        if (recover) {
            assert.equal(await form.getAttribute('action'), root);
            assert.ok(await field.isEditable());
            assert.equal(await field.inputValue(), new URL(localUrl(url)).searchParams.get('q') ?? '');
            const submit = form.locator('button[type="submit"]');
            assert.ok(await submit.isVisible() && await submit.isEnabled());
            const explanation = page.locator('main > h1 + p');
            assert.ok(await explanation.isVisible() && (await explanation.innerText()).trim());
            if (url === bare) {
                assert.equal(await form.locator('input[name="lang"],input[name="cursor"]').count(), 0);
            } else if (url.startsWith(retry) || url === outage) {
                assert.equal(await form.locator('input[name="lang"]').inputValue(), locale);
                assert.equal(await form.locator('input[name="cursor"]').count(), 0);
            } else {
                assert.equal(await field.getAttribute('aria-invalid'), 'true');
                assert.equal(await field.getAttribute('aria-describedby'), 'query-error');
                assert.equal(await explanation.getAttribute('id'), 'query-error');
            }
        }
        await capture(page, url, lang, false);
        if (recover) {
            await field.fill('Omniscenda');
            const [response] = await Promise.all([
                page.waitForResponse(r => r.request().isNavigationRequest()), field.press('Enter')
            ]);
            assert.equal(response.status(), 200);
            const target = new URL(response.url());
            assert.equal(target.pathname, root);
            assert.equal(target.searchParams.get('q'), 'Omniscenda');
            assert.equal(target.searchParams.get('lang'), url.includes('lang=') ? locale : null);
            assert.ok(!target.searchParams.has('cursor'));
            await page.waitForLoadState('load');
        }
    }
    const seen = new Set(states.map(([url]) => url));
    for (const [kind, url, expected] of data.readings[lang] || []) {
        if (seen.has(url)) continue;
        seen.add(url);
        assert.equal((await page.goto(localUrl(url))).status(), expected, url);
        await capture(page, url, lang, false, false);
        if (seen.size % 100 === 0) console.log(lang, seen.size, kind);
    }
}

async function office(page, lang) {
    const failed = [];
    const onResponse = response => {
        if (response.status() >= 400) failed.push(response.status());
    };
    page.on('response', onResponse);
    for (const view of data.views) {
        const route = data.routes[view.path] || view.path;
        assert.ok(!route.includes('{'), view.path);
        const url = new URL(localUrl(route));
        url.searchParams.set('lang', lang);
        const response = await page.goto(url.href);
        assert.equal(response.status(), 200, view.path);
        await page.getByRole('heading', {name: view[lang], level: 1, exact: true}).waitFor();
        await page.locator('#content > *, #status.error').first().waitFor({state: 'attached'});
        await page.waitForLoadState('networkidle');
        assert.equal(await page.locator('#status.error, .sign-in').count(), 0, view.path);
        assert.ok((await page.locator('#content').innerText()).trim(), view.path);
        assert.deepEqual(failed, [], view.path);
        await capture(page, view.path, lang, true);
    }
    page.off('response', onResponse);
    console.log('PASS', lang, data.views.length, 'registered views rendered');
}

async function run() {
    const browser = await chromium.launch();
    try {
        const page = await browser.newPage({serviceWorkers: 'block'});
        page.setDefaultTimeout(15000);
        page.on('pageerror', () => { console.error('Unhandled error at case', cases); ++failures; });
        await page.route('**/*', route => new URL(route.request().url()).origin === origin
            ? route.continue() : route.abort());
        for (const lang of ['fr', 'en']) {
            await reader(page, lang);
            await page.goto(localUrl('/requests/?lang=' + lang));
            await page.locator('.sign-in input').fill('invalid-test-only');
            await page.locator('.sign-in button').click();
            await page.locator('#status.error').waitFor();
            await capture(page, 'sign-in refusal', lang, true);
        }
        const response = await page.request.post(origin + '/v1/session', {
            headers: {Origin: origin, Authorization: 'Bearer ' + data.auth.trim()},
            data: {}, maxRedirects: 0
        });
        delete data.auth;
        assert.equal(response.status(), 200);
        for (const lang of ['fr', 'en']) await office(page, lang);
        assert.equal(failures, 0, 'Inspect flagged captures');
        console.log('PASS visual checks for', cases, 'page states');
    } finally {
        await browser.close();
    }
}

run().catch(error => {
    console.error(error.message.slice(0, 320));
    process.exitCode = 1;
});
