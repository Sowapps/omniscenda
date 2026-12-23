'use strict';

const assert = require('node:assert/strict');

// A screen-specific witness under #content. A title, a back link or a sign-in
// form alone does not demonstrate that the registered screen rendered.
const officeWitnesses = {
    '/admin/workers': 'select:has(option[value=running])',
    '/admin/roles': 'section dl',
    '/admin/sources': '[aria-live] section h2',
    '/explore/': '[aria-live] article',
    '/proposals/': 'section form',
    '/reader/versions': '[aria-live] li',
    '/reader/history/{id}': '[aria-live] article',
    '/sources/{id}/{edition}': '[aria-live] section li',
    '/exports/': 'section input[type=file]',
    '/contribute/new': 'form textarea',
    '/contribute/{id}/relations': 'fieldset input[type=checkbox]',
    '/contribute/{id}/composition': '[data-revision] ~ div [data-source] select',
    '/contribute/{id}/edit': 'article dl',
    '/contribute/': 'article a[href*="/contribute/"]',
    '/requests/': 'article a[href*="/requests/"]',
    '/requests/{id}': 'details summary',
    '/admin/requests': 'article textarea',
    '/contribute/{id}': 'article dl',
    '/inbox/': 'form select',
    '/admin/': 'dl',
    '/admin/reviews': 'article a[href*="/admin/reviews/"]',
    '/admin/reviews/{id}': 'section dl',
    '/admin/decisions': 'article a[href*="/admin/decisions/"]',
    '/admin/decisions/{id}': 'section dl',
    '/admin/batches': 'section input',
    '/admin/samples': 'section form',
    '/admin/acquisitions': 'a[href*="/admin/acquisitions/"]',
    '/admin/acquisitions/{id}': 'section dl',
    '/admin/results/{id}': 'section dl',
    '/admin/discoveries/new': 'section form',
    '/admin/imports': 'section form',
    '/admin/evidence/{id}': 'section dl',
    '/admin/capacity': 'section form',
    '/admin/jobs': 'section input',
    '/admin/actors': 'article dl',
    '/admin/grants': 'article dl',
    '/admin/policies/{id}': 'section dl',
    '/admin/audit': 'article dl',
    '/admin/status': 'section dl',
    '/docs': 'details > summary'
};

function registered(views, routes) {
    return views.map(({path, session, group, ops}) => {
        const route = routes[path] ?? (path.includes('{') ? null : path);
        return {
            id: 'registered:' + path, label: path, route, registeredPath: path, group, ops,
            access: session ? 'personal-session' : 'anonymous', surface: 'office', status: 200,
            input: path === '/reader/history/{id}' || path === '/sources/{id}/{edition}' || !session
                ? 'bundled or built-in development data' : 'disposable instance and synthetic workflow',
            witness: officeWitnesses[path] ?? null
        };
    });
}

function reader(lang, {url: outage, stale}) {
    const root = '/' + lang + '/wiki/';
    const query = value => root + '?' + new URLSearchParams({q: value});
    const history = '/' + lang + '/history/';
    const locale = lang === 'fr' ? 'fr-ca' : 'en-gb';
    const retry = outage + '&cursor=';
    const states = [
        ['wiki-home', root, 200, '.project .project-links a'],
        ['search-results', query('Omniscenda'), 200, '.destinations a'],
        ['search-empty', query('absent-seed-7654321'), 200, '#search-summary'],
        ['invalid-search', query('monument > 300 invalid'), 400, '#query-error'],
        ['invalid-comparison-unit', query('bridge length > 100 foo'), 400, '#query-error'],
        ['measurement-choices', query('pont > 20 m'), 200, '.query-choices a'],
        ['measurement-comparison', query('montagnes de plus de 4 000 m'), 200, '.destinations a'],
        ['missing-page', root + 'unavailable-example', 404, 'h1'],
        ['invalid-history', history + 'omniscenda?to=0', 400, 'h1'],
        ['reading-help', '/' + lang + '/help/reading', 200, 'article .reading'],
        ['article', root + 'omniscenda', 200, 'article .reading'],
        ['technical', root + 'omniscenda/technical', 200, '.reading .technical'],
        ['calendar-year', root + '1776', 200, '.calendar-method'],
        ['source-edition', null, 200, 'article .endmatter'],
        ['markdown', root + 'omniscenda/markdown', 200, '[data-markdown-mode=formatted]'],
        ['markdown-raw', root + 'omniscenda/markdown/raw', 200, '[data-markdown-mode=raw] pre'],
        ['history', history + 'omniscenda', 200, '.views strong[aria-current=page]'],
        ['missing-revision', history + 'omniscenda?to=99999', 404, 'h1'],
        ['invalid-cursor', retry + 'invalid', 400, 'h1 + p'],
        ['stale-edition', retry + stale, 409, 'h1 + p'],
        ['edition-outage', outage, 503, 'h1 + p'],
        ['cursor-without-query', root + '?cursor=invalid', 400, 'h1 + p'],
        ['member-open', root, 200, '.project-links a'],
        ['member-focus', root, 200, '.project-links a'],
        ['member-hover', root, 200, '.project-links a'],
        ['preferences-open', root, 200, '.project-links a']
    ];
    // Both subjects have a distributed previous and current revision.
    for (const [subject, id] of [
        ['tahoe', 'article-00e8452b19f42e4a210ca7cb'],
        ['willis', 'article-f4adc17e547b8edb75143952']
    ]) {
        for (const revision of [1, 2]) {
            states.push([subject + '-revision-' + revision, history + id + '?' +
                new URLSearchParams({lang: locale, to: revision}), 200, '.views strong[aria-current=page]']);
        }
    }
    return states.map(([id, route, status, witness]) => ({
        id, label: route ?? id, route, status, witness, surface: 'wiki', access: 'anonymous',
        input: id === 'edition-outage' ? 'application 503 HTML from simulated edition failure'
            : 'bundled data or synthetic request parameters'
    }));
}

async function menu(page, state, lang) {
    const preferences = state === 'preferences-open';
    const panel = page.locator(preferences ? '.preferences' : '.member');
    const summary = panel.locator('summary');
    const first = panel.locator('a').first();
    // Open native details using keyboard or pointer events after the width and
    // theme have been selected. Keep the requested state during the screenshot.
    if (state === 'member-focus') {
        await summary.focus();
        await summary.press('Enter');
        await page.keyboard.press('Tab');
        assert.equal(await panel.locator('a:focus-visible').count(), 1);
    } else {
        await summary.click();
        if (state === 'member-hover') {
            await first.hover();
            assert.ok(await first.evaluate(el => el.matches(':hover')));
        } else {
            await page.mouse.move(0, 0);
        }
    }
    await first.waitFor();
    assert.equal(await panel.getAttribute('open'), '');
    if (preferences) {
        const alternate = panel.locator('[data-wiki-alternate]');
        const other = lang === 'fr' ? 'en' : 'fr';
        assert.equal(await alternate.getAttribute('hreflang'), other);
        return async theme => {
            await alternate.click();
            await page.waitForURL(url => url.pathname === '/' + other + '/wiki/');
            assert.equal(await page.locator('html').getAttribute('lang'), other);
            assert.equal(await page.locator('[data-wiki-theme]').isChecked(), theme === 'light');
            await page.goBack();
            await page.waitForURL(url => url.pathname === '/' + lang + '/wiki/');
            if (await panel.getAttribute('open') !== null) await summary.click();
        };
    }

    assert.deepEqual((await panel.locator('a').evaluateAll(links => links.map(link =>
        new URL(link.href).pathname + new URL(link.href).search))).sort(),
    ['/contribute/', '/inbox/', '/requests/'].map(path => path + '?lang=' + lang));
    return async () => {
        if (state !== 'member-focus') await summary.focus();
        await page.keyboard.press('Escape');
        await first.waitFor({state: 'hidden'});
        assert.ok(await summary.evaluate(el => el === document.activeElement));
    };
}

module.exports = {menu, reader, registered};
