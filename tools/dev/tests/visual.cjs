// Driven only by checkout.py with disposable identities and a loopback installation.
'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const chromium = require('./browser.cjs');
const inspect = require('./layout.cjs');
const examples = require('./visual-examples.cjs');
const directory = process.argv[2];
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const port = Number(process.env.OS_PRIVATE_PORT);
assert.ok(Number.isInteger(port) && port > 0 && port < 65536, 'Missing disposable listener port');
const origin = 'http://127.0.0.1:' + port;
const languages = ['fr', 'en'];
const widths = [320, 768, 1440];
const themes = ['dark', 'light'];
const indexFile = path.join(directory, 'index.json');
const resultsFile = path.join(directory, 'results.jsonl');
const inventory = examples.registered(data.views, data.routes);
const index = {
    version: 1, widths, themes, languages, results: 'results.jsonl',
    additionalReadings: {count: 0, failures: 0}, issues: [], states: []
};
let cases = 0;
let layoutFailures = 0;
let browserErrors = 0;

function localUrl(route) {
    assert.ok(typeof route === 'string' && route.startsWith('/') && !route.startsWith('//'));
    const url = new URL(route, origin);
    assert.equal(url.origin, origin);
    return url;
}

function relative(url) {
    const {pathname, search} = new URL(url, origin);
    return pathname + search;
}

function writeIndex() {
    fs.writeFileSync(indexFile + '.tmp', JSON.stringify(index, null, 2) + '\n', {mode: 0o600});
    fs.renameSync(indexFile + '.tmp', indexFile);
}

function plan(example, lang) {
    return { ...example, lang, review: 'pending', outcome: 'missing', stage: 'not run', captures: [] };
}

for (const lang of languages) {
    index.states.push(...examples.reader(lang, data.recovery[lang]).map(example => plan(example, lang)));
    for (const id of ['sign-in-required', 'sign-in-refused']) {
        index.states.push(plan({id, label: id, route: '/requests/?lang=' + lang,
            status: 200, access: 'anonymous', surface: 'office', input: 'synthetic sign-in attempt'}, lang));
    }
    index.states.push(...inventory.map(example => plan(example, lang)));
    const exports = inventory.find(example => example.registeredPath === '/exports/');
    if (exports) {
        index.states.push(plan({...exports, id: 'export-prepared', route: '/exports/', apiStatus: 200}, lang));
        index.states.push(plan({...exports, id: 'export-unavailable',
            route: '/exports/?id=unavailable-example', apiStatus: 404}, lang));
    }
}

if (new Set(inventory.map(view => view.registeredPath)).size !== inventory.length) {
    index.issues.push('Duplicate registered paths');
}

// Keep failure output independent of response bodies, browser dumps and credentials.
async function attempt(state, work, extra = false) {
    const number = ++cases;
    try {
        state.stage = 'navigation';
        await work(number);
        state.outcome = 'captured';
        delete state.stage;
    } catch {
        console.error('Missing or incomplete example', state.lang, state.id, state.stage);
        state.outcome = state.captures.length ? 'incomplete' : 'missing';
        if (extra) {
            ++index.additionalReadings.failures;
            record({id: state.id, lang: state.lang, route: state.route, outcome: state.outcome, stage: state.stage});
        }
    }
    if (!extra) writeIndex();
}

function record(result) {
    fs.appendFileSync(resultsFile, JSON.stringify(result) + '\n', {mode: 0o600});
}

async function theme(page, surface, light) {
    if (surface === 'office') {
        const isLight = () => page.locator('html').evaluate(el => el.classList.contains('light'));
        if (await isLight() !== light) await page.locator('#options button').first().click();
        assert.equal(await isLight(), light);
    } else {
        const toggle = page.locator('[data-wiki-theme]');
        if (await toggle.isChecked() !== light) await page.locator('label.theme-switch').click();
        assert.equal(await toggle.isChecked(), light);
    }
}

async function capture(page, state, number, matrix = true) {
    const rejected = state.id === 'sign-in-refused' || state.apiStatus >= 400;
    const message = rejected ? page.locator('#status.error') : null;
    const feedback = message ? (await message.innerText()).trim() : '';
    if (message) assert.ok(feedback);
    for (const width of widths) {
        await page.setViewportSize({width, height: 840});
        for (const appearance of themes) {
            state.stage = 'theme at ' + width + ' ' + appearance;
            const light = appearance === 'light';
            await theme(page, state.surface, light);
            await page.mouse.move(0, 0);
            state.stage = 'interaction or screenshot at ' + width + ' ' + appearance;
            const interactive = /^(member-|preferences-open)/.test(state.id);
            const finish = interactive ? await examples.menu(page, state.id, state.lang) : null;
            if (message) {
                state.stage = 'visible refusal at ' + width + ' ' + appearance;
                assert.ok(await message.isVisible());
                assert.equal((await message.innerText()).trim(), feedback);
            }
            const result = await page.evaluate(inspect);
            if (result.scheme !== appearance) result.flags.push('theme not applied');
            const name = [number, state.lang, width, appearance].join('-');
            if (result.flags.length) {
                console.error('Layout', name, state.id, result.flags);
                ++layoutFailures;
            }
            const entry = {name, id: state.id, label: state.registeredPath ?? state.route ?? state.id,
                route: state.route, lang: state.lang, width, theme: appearance, ...result};
            if (matrix || (width === (state.lang === 'fr' ? 320 : 1440) && light === (state.lang === 'en')) ||
                result.flags.length) {
                entry.capture = name + '.jpg';
                await page.screenshot({path: path.join(directory, entry.capture), fullPage: true,
                    type: 'jpeg', quality: 78, animations: 'disabled', timeout: 15000});
                state.captures.push({width, theme: appearance, file: entry.capture, flags: result.flags});
            }
            record(entry);
            if (finish) {
                state.stage = 'menu dismissal or language switch at ' + width + ' ' + appearance;
                await finish(appearance);
            }
        }
    }
}

async function open(page, state) {
    const url = localUrl(state.route);
    const response = await page.goto(url.href);
    state.stage = 'HTTP status and final address';
    assert.equal(response.status(), state.status);
    assert.match(response.headers()['content-type'], /^text\/html\b/);
    assert.equal(new URL(page.url()).origin, origin);
    assert.equal(relative(page.url()), relative(url));
    state.finalRoute = relative(page.url());
}

async function visibleContent(page, witness, region) {
    const body = page.locator(region);
    assert.ok(await body.locator(witness).filter({visible: true}).first().isVisible());
    assert.ok((await body.innerText()).trim().length > 0);
}

async function language(page, lang) {
    assert.equal((await page.locator('html').getAttribute('lang')).slice(0, 2), lang);
}

async function reader(page, lang) {
    const root = '/' + lang + '/wiki/';
    const locale = lang === 'fr' ? 'fr-ca' : 'en-gb';
    const {url: outage, body} = data.recovery[lang];
    const seen = new Set();
    let source;
    for (const state of index.states.filter(state => state.lang === lang && state.surface === 'wiki')) {
        await attempt(state, async number => {
            if (state.id === 'source-edition') {
                state.stage = 'no source link in the bundled technical view';
                assert.ok(source);
                state.route = source;
            }
            seen.add(state.route);
            if (state.id === 'edition-outage') {
                await page.route(localUrl(outage).href, route => route.fulfill({
                    status: 503, contentType: 'text/html; charset=utf-8', body
                }), {times: 1});
            }
            await open(page, state);
            state.stage = 'reader content and language';
            await language(page, lang);
            await visibleContent(page, state.witness, 'main');
            assert.equal(await page.locator('.sign-in').count(), 0);
            if (/^(willis|tahoe)-revision-/.test(state.id)) {
                state.stage = 'requested edition and its measurement';
                const revision = Number(localUrl(state.route).searchParams.get('to'));
                const version = await page.locator('.views strong[aria-current=page]').innerText();
                assert.equal(Number(version.match(/\d+/)?.[0]), revision);
                const value = state.id.startsWith('willis') ? '442 m' : '501 m';
                const text = (await page.locator('main li').allInnerTexts()).join(' ').replace(/\s+/g,' ');
                assert.ok(text.includes(value));
                assert.equal(text.includes('environ ' + value), revision === 2);
            }
            if (state.id === 'technical') {
                const link = page.locator('main a[href^="/' + lang + '/sources/"]').first();
                if (await link.count()) source = await link.getAttribute('href');
            }
            if (state.id === 'search-empty') {
                assert.equal(await page.locator('main .destinations li').count(), 0);
            }

            const form = page.locator('form.search[role="search"][method="get"]');
            const field = form.locator('input[name="q"]');
            const recover = state.status >= 400 && (state.route.includes('?q=') ||
                state.id === 'cursor-without-query');
            if (recover) {
                state.stage = 'search recovery form';
                assert.equal(await form.getAttribute('action'), root);
                assert.ok(await field.isEditable());
                assert.equal(await field.inputValue(), localUrl(state.route).searchParams.get('q') ?? '');
                const submit = form.locator('button[type="submit"]');
                assert.ok(await submit.isVisible() && await submit.isEnabled());
                const explanation = page.locator('main > h1 + p');
                assert.ok(await explanation.isVisible() && (await explanation.innerText()).trim());
                assert.equal(await form.locator('input[name="cursor"]').count(), 0);
                if (state.id === 'cursor-without-query') {
                    assert.equal(await form.locator('input[name="lang"]').count(), 0);
                } else if (state.route.includes('lang=')) {
                    assert.equal(await form.locator('input[name="lang"]').inputValue(), locale);
                } else {
                    assert.equal(await field.getAttribute('aria-invalid'), 'true');
                    assert.equal(await field.getAttribute('aria-describedby'), 'query-error');
                    assert.equal(await explanation.getAttribute('id'), 'query-error');
                }
            }
            await capture(page, state, number);
            if (recover) {
                state.stage = 'keyboard search recovery';
                await field.fill('Omniscenda');
                const [response] = await Promise.all([
                    page.waitForResponse(r => r.request().isNavigationRequest()), field.press('Enter')
                ]);
                assert.equal(response.status(), 200);
                const target = new URL(response.url());
                assert.equal(target.pathname, root);
                assert.equal(target.searchParams.get('q'), 'Omniscenda');
                assert.equal(target.searchParams.get('lang'), state.route.includes('lang=') ? locale : null);
                assert.ok(!target.searchParams.has('cursor'));
                await page.waitForLoadState('load');
            }
        });
    }

    for (const [kind, route, status, title] of data.readings[lang] || []) {
        if (seen.has(route)) continue;
        seen.add(route);
        ++index.additionalReadings.count;
        const state = plan({id: 'reading:' + kind, route, status, surface: 'wiki'}, lang);
        await attempt(state, async number => {
            await open(page, state);
            state.stage = 'additional reading content and language';
            await language(page, lang);
            await visibleContent(page, state.status === 200 ? 'article' : 'h1', 'main');
            if (status === 200 && title) {
                state.stage = 'expected title for the selected reading';
                const heading = await page.locator('main h1').innerText();
                assert.ok(heading === title || (kind === 'page' && heading.startsWith(title + ' — ')));
            }
            await capture(page, state, number, false);
        }, true);
        if (seen.size % 100 === 0) console.log(lang, seen.size, kind);
    }
}

function matchesRegistration(pattern, route) {
    const parts = pattern.split('/');
    const actual = localUrl(route).pathname.split('/');
    return actual.length === parts.length && parts.every((part, i) =>
        /^\{\w+\}$/.test(part) ? /^[a-zA-Z0-9_.:-]{1,128}$/.test(decodeURIComponent(actual[i])) : part === actual[i]);
}

async function office(page, lang, access) {
    const states = index.states.filter(state => state.lang === lang && state.access === access && state.registeredPath);
    for (const state of states) {
        const failed = [];
        let authenticated = false;
        const onResponse = response => {
            const url = new URL(response.url());
            if (url.pathname === '/v1/me') {
                if (response.status() === 200) authenticated = true;
                if (response.status() === 401 && access === 'anonymous') return;
            }
            if (response.status() >= 400) failed.push(response.status());
        };
        page.on('response', onResponse);
        try {
            await attempt(state, async number => {
                state.stage = 'missing or mismatched concrete route';
                assert.ok(state.route && matchesRegistration(state.registeredPath, state.route));
                state.stage = 'missing screen-specific witness';
                assert.ok(state.witness);
                const url = localUrl(state.route);
                url.searchParams.set('lang', lang);
                state.route = relative(url);
                await open(page, state);
                await page.waitForLoadState('networkidle');
                state.stage = 'office language';
                await language(page, lang);
                state.stage = 'unexpected sign-in or application error';
                assert.equal(await page.locator('#status.error, .sign-in').count(), 0);
                assert.deepEqual(failed, []);
                state.stage = 'office session';
                if (access === 'personal-session') {
                    assert.ok(authenticated && await page.locator('#sign-out').isVisible());
                } else {
                    assert.ok(!authenticated && await page.locator('#sign-out').count() === 0);
                }
                state.stage = 'missing screen-specific content';
                await visibleContent(page, state.witness, '#content');
                if (state.apiStatus) {
                    state.stage = 'submit an export request';
                    const submit = page.locator('#content form:has(select option[value="3"]) button[type=submit]');
                    const [response] = await Promise.all([
                        page.waitForResponse(response => relative(response.url()) === '/v1/exports' &&
                            response.request().method() === 'POST'),
                        submit.click()
                    ]);
                    assert.equal(response.status(), state.apiStatus);
                    if (state.apiStatus === 200) {
                        const downloads = page.locator('#content a[download][href^="blob:"]');
                        await downloads.first().waitFor();
                        assert.equal(await downloads.count(), 2);
                        assert.deepEqual(failed, []);
                    } else {
                        await page.locator('#status.error').waitFor();
                        assert.equal(await page.locator('#content a[download]').count(), 0);
                        assert.deepEqual(failed, [state.apiStatus]);
                    }
                }
                await capture(page, state, number);
            });
        } finally {
            page.off('response', onResponse);
        }
    }
}

async function signInStates(page, lang) {
    const states = index.states.filter(state => state.lang === lang && state.id.startsWith('sign-in-'));
    for (const state of states) {
        await attempt(state, async number => {
            await open(page, state);
            state.stage = 'protected entry or rejected sign-in';
            await page.locator('#content .sign-in input[type=password]').waitFor();
            await visibleContent(page, '.sign-in input[type=password]', '#content');
            await language(page, lang);
            assert.equal(await page.locator('#sign-out').count(), 0);
            if (state.id === 'sign-in-refused') {
                const field = page.locator('.sign-in input');
                await field.fill('invalid-test-only');
                const [response] = await Promise.all([
                    page.waitForResponse(response => relative(response.url()) === '/v1/session' &&
                        response.request().method() === 'POST'),
                    field.press('Enter')
                ]);
                assert.ok([401, 403].includes(response.status()));
                await page.locator('#status.error').waitFor();
                assert.equal(await field.inputValue(), '');
            }
            await capture(page, state, number);
        });
    }
}

async function followMenu(page, authenticated) {
    for (const lang of languages) {
        for (const target of ['requests', 'contribute', 'inbox']) {
            const route = '/' + target + '/?lang=' + lang;
            await page.goto(origin + '/' + lang + '/wiki/');
            await page.locator('.member summary').click();
            await page.locator('.member a[href="' + route + '"]').click();
            await page.waitForURL(origin + route);
            await page.locator(authenticated ? '#sign-out' : '#content .sign-in').waitFor();
            await language(page, lang);
        }
    }
}

async function run() {
    writeIndex();
    const browser = await chromium.launch();
    try {
        const page = await browser.newPage({serviceWorkers: 'block', acceptDownloads: false});
        page.setDefaultTimeout(15000);
        page.on('pageerror', () => { console.error('Unhandled error at case', cases); ++browserErrors; });
        await page.route('**/*', route => new URL(route.request().url()).origin === origin
            ? route.continue() : route.abort());
        const registry = await page.request.get(origin + '/office/views.json', {maxRedirects: 0});
        assert.equal(registry.status(), 200);
        const live = await registry.json();
        if (JSON.stringify(live.views) !== JSON.stringify(data.views)) {
            index.issues.push('Served view inventory differs from the checkout inventory');
        }
        for (const lang of languages) {
            await reader(page, lang);
            await signInStates(page, lang);
            await office(page, lang, 'anonymous');
        }
        await followMenu(page, false);
        try {
            const response = await page.request.post(origin + '/v1/session', {
                headers: {Origin: origin, Authorization: 'Bearer ' + data.auth.trim()},
                data: {}, maxRedirects: 0
            });
            assert.equal(response.status(), 200);
        } finally {
            delete data.auth;
        }
        await followMenu(page, true);
        for (const lang of languages) await office(page, lang, 'personal-session');
    } finally {
        await browser.close();
        const missing = index.states.filter(state => state.outcome !== 'captured').length;
        index.summary = {registeredViews: inventory.length, representativeStates: index.states.length,
            missingOrIncomplete: missing, layoutFailures, browserErrors};
        writeIndex();
        require('./view-board.cjs')(directory, index);
    }
    console.log('Visual summary', JSON.stringify(index.summary), JSON.stringify(index.additionalReadings));
    if (index.summary.missingOrIncomplete || index.issues.length || index.additionalReadings.failures ||
        layoutFailures || browserErrors) process.exitCode = 1;
}

run().catch(() => {
    console.error('Visual run stopped. See index.json for cases reached before the failure.');
    process.exitCode = 1;
});
