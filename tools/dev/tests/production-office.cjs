const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const chromium = require('./browser.cjs');
const {origin, inspector, member, operator, plan, captures, after, editor, research} = JSON.parse(fs.readFileSync(0, 'utf8'));

async function exerciseResearch(browser) {
    const app = path.resolve(__dirname, '../../../app');
    const fixtureOrigin = 'http://127.0.0.1';
    const assets = {
        '/office/office.js': 'text/javascript', '/office/programmes.js': 'text/javascript',
        '/office/office.css': 'text/css', '/omniscenda.svg': 'image/svg+xml'
    };
    const setup = Object.fromEntries(['views', 'operations'].map(name =>
        [name, JSON.parse(fs.readFileSync(path.join(app, 'config', name + '.json'), 'utf8'))]));
    const counts = {calls:3, limit:8, sources:5, origins:2, questions:7, completed:4};
    const signal = (category, severity, count) => ({category, severity, count});
    const marker = 'private-fixture-marker';
    const fixtures = {
        research: {calls:0, sources:0, origins:0, completed:0, signals:[]},
        review: {questionsWithBasis:3, editorialCoverage:{required:5, author:3, reviewer:0, validator:null}, signals:[signal('coverage', 'warning', 2), signal('sources', 'info', 1), signal('conflict', 'warning', 1)]},
        held: {calls:8, blockers:["capacity", "originalsChecked", marker], signals:[signal('rights', 'error', 2), signal('provider', 'warning', 1)]},
        published: {completed:7, signals:[]},
        reconcile: {signals:[signal('interruption', 'error', 1), signal('instructions', 'warning', 2),
                              signal('tools', 'info', 3), signal('other', 'info', 1)]},
        unknown: {phase:'__proto__', calls:marker, limit:-1,
                  signals:[{category:marker, severity:'constructor', count:marker, reason:marker}, null, 'ignored'],
                  transcript:marker},
        partial: {phase:'research', signals:null}
    };
    const expected = {
        research: {phase:['Recherche en cours', 'Research in progress'], metrics:['0 / 8', '0', '0', '0 / 7']},
        review: {phase:['En cours de relecture', 'Under review'], metrics:['3 / 8', '5', '2', '3 / 7'],
                 categories:[['Couverture', 'Sources', 'Contradiction'], ['Coverage', 'Sources', 'Conflict']]},
        held: {phase:['En suspens', 'On hold'], metrics:['8 / 8', '5', '2', '4 / 7'],
               categories:[['Droits d’utilisation', 'Fournisseur'], ['Usage rights', 'Provider']]},
        published: {phase:['Publié', 'Published'], metrics:['3 / 8', '5', '2', '7 / 7']},
        reconcile: {phase:['Rapprochement requis', 'Reconciliation required'], metrics:['3 / 8', '5', '2', '4 / 7'],
                    categories:[['Interruption', 'Instructions', 'Outils', 'Autre'], ['Interruption', 'Instructions', 'Tools', 'Other']]},
        unknown: {phase:['Phase inconnue', 'Unknown phase'], metrics:['— / —', '5', '2', '4 / 7'],
                  categories:[['Catégorie inconnue'], ['Unknown category']]},
        partial: {phase:['Recherche en cours', 'Research in progress'], metrics:['— / —', '—', '—', '— / —']}
    };
    const page = await browser.newPage({baseURL:fixtureOrigin, serviceWorkers:'block'});
    page.setDefaultTimeout(7500);
    await page.addInitScript(() => localStorage.setItem('os-wiki-light',
        String(new URL(location.href).searchParams.get('fixtureTheme') === 'light')));
    const errors = [];
    const unexpected = [];
    let inspection = false;
    page.on('pageerror', error => errors.push(error.message));
    await page.route('**/*', route => {
        const url = new URL(route.request().url());
        const pathname = url.pathname;
        if (url.origin === fixtureOrigin && route.request().method() === 'GET') {
            if (Object.hasOwn(assets, pathname)) return route.fulfill({
                path:path.join(app, 'public', pathname.slice(1)), contentType:assets[pathname]
            });
            if (pathname.startsWith('/admin/acquisitions/')) return route.fulfill({
                path:path.join(app, 'public/office/index.html'), contentType:'text/html; charset=utf-8'
            });
            if (pathname === '/office/views.json') return route.fulfill({json:{...setup, public:true}});
            if (pathname === '/v1/me') return route.fulfill({json:inspection ?
                {id:'inspector', kind:'agent', supervisor:true, sessionMode:'inspection', actions:['A03']} :
                {id:'member', kind:'human', actions:['A03', 'A11']}});
            const id = pathname.split('/').pop();
            if (pathname === '/v1/acquisition-plans/' + id && (Object.hasOwn(fixtures, id) || id === 'legacy')) {
                const revision = Number(url.searchParams.get('revision') ?? 2);
                const payload = {
                    plan:{id, revision, topic:'Observatoire fictif', scope:'Inventaire de la coupole', status:'approved',
                          owner:'author', recurrence:'once', timeZone:'UTC', limits:{perRun:8}},
                    currentRevision:2, costCeiling:8, progress:{completed:1}
                };
                if (id !== 'research') {
                    payload.coverage = {available:true, counts:{covered:3, optional:1}, resultId:'synthetic-result'};
                    if (!inspection) payload.coverage.questions = [{status:'optional', question:'Qui entretient la coupole ?',
                        findings:[{role:'reviewer', status:'optional', reason:'Contexte complémentaire.'}]}];
                }
                if (revision === 2 && Object.hasOwn(fixtures, id)) {
                    payload.research = id === 'partial' ? fixtures[id] : {...counts, phase:id, ...fixtures[id]};
                }
                return route.fulfill({json:payload});
            }
        }
        unexpected.push(route.request().method() + ' ' + url.href);
        return route.abort();
    });

    const report = page.locator('.research-report');
    const widths = [320, 768, 1366];
    for (const [index, id] of [...Object.keys(fixtures), 'legacy'].entries()) {
        for (const [language, lang] of ['fr', 'en'].entries()) {
            const width = widths[(index + language) % widths.length];
            const light = (index + language) % 2 === 1;
            inspection = id === 'reconcile' || (id === 'legacy' && lang === 'fr');
            await page.setViewportSize({width, height:900});
            await page.goto('/admin/acquisitions/' + id + '?lang=' + lang + '&fixtureTheme=' + (light ? 'light' : 'dark'));
            if (id !== 'research') {
                await page.getByRole('heading', {name:language ? 'Latest result coverage' : 'Couverture du dernier résultat'}).waitFor();
                assert.deepEqual(await page.locator('.coverage-counts dd').allTextContents(), ['3', '1']);
                assert.equal(await page.getByRole('link', {name:language ? 'View result' : 'Voir le résultat'}).count(), inspection ? 0 : 1);
            }
            if (id === 'legacy') {
                assert.equal(await report.count(), 0);
            } else {
                const check = expected[id];
                await page.getByRole('region', {name:language ? 'Research' : 'Recherche', exact:true}).waitFor();
                if (id === 'held') await report.getByText(language ? 'Original sources need verification' : 'Sources originales à vérifier').waitFor();
                if (id === 'research') assert.equal(await page.locator('.coverage-counts').count(), 0);
                await report.getByRole('heading', {name:language ? 'Signals and end reasons' : 'Signaux et motifs de fin'}).waitFor();
                assert.deepEqual(await report.locator('dd').allTextContents(), [check.phase[language], ...check.metrics,
                    ...(id === 'review' ? ['3 / 5', '0 / 5', language ? 'Pending' : 'En attente'] : [])]);
                assert.deepEqual(await report.locator('li strong').allTextContents(), check.categories?.[language] ?? []);
                if (id === 'held') assert.deepEqual(await report.locator('li span').allTextContents(),
                    language ? ['Error', '2 signals', 'Warning', '1 signal'] : ['Erreur', '2 signaux', 'Avertissement', '1 signal']);
                if (id === 'research' || id === 'published') await report.getByText(language ? 'No signals reported.' : 'Aucun signal rapporté.').waitFor();
                if (id === 'partial') await report.getByText(language ? 'Signals unavailable.' : 'Signaux indisponibles.').waitFor();
                if (id === 'unknown') {
                    await report.getByText(language ? 'Unknown severity' : 'Gravité inconnue').waitFor();
                    await report.getByText(language ? 'Unknown count' : 'Nombre inconnu').waitFor();
                    assert(!new RegExp(marker + '|__proto__|constructor').test(await page.content()));
                }
            }
            assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).colorScheme), light ? 'light' : 'dark');
            assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${id} ${lang} ${width}`);
            assert.equal(await page.locator('#status').textContent(), '');
            await page.screenshot({fullPage:true, path:path.join(captures, `${id}-${lang}-${width}-${light ? 'light' : 'dark'}.png`)});
        }
    }
    await page.goto('/admin/acquisitions/review?lang=en');
    await report.getByText('Under review').waitFor();
    await page.getByRole('spinbutton', {name:'Revision', exact:true}).fill('1');
    await page.getByRole('button', {name:'Show version', exact:true}).click();
    await page.getByText('Historical revision is read-only.').waitFor();
    assert.equal(await report.count(), 0);
    assert.deepEqual(await page.locator('.coverage-counts dd').allTextContents(), ['3', '1']);
    await page.getByRole('spinbutton', {name:'Revision', exact:true}).fill('2');
    await page.getByRole('button', {name:'Show version', exact:true}).click();
    await report.getByText('Under review').waitFor();
    await page.locator('.coverage-findings summary').press('Enter');
    await page.getByText('Contexte complémentaire.').waitFor();
    assert.deepEqual(errors, []);
    assert.deepEqual(unexpected, []);
    console.log('PASS 16 Office research captures, coverage, historical revision, and safe fallbacks');
}

async function exercise(browser) {
    const page = await browser.newPage({baseURL: origin, viewport: {width: 1366, height: 900}});
    page.setDefaultTimeout(7500);
    const errors = [];
    page.on('pageerror', e => errors.push(e.name));
    await page.route('**/*', route => new URL(route.request().url()).origin === origin
        ? route.continue() : route.abort());
    async function capture(name) {
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name);
        await page.screenshot({path: path.join(captures, name + '.png')});
    }
    async function login(url, credential) {
        await page.goto(url);
        const form = page.locator('.sign-in');
        await form.locator('input').fill(credential);
        await Promise.all([page.waitForNavigation(), form.locator('button').click()]);
    }
    async function post(url, data) {
        return page.evaluate(async ([url, body]) => (await fetch(url, {
            method:'POST', headers:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},
            body: JSON.stringify(body)
        })).status, [url, data]);
    }
    if (after) {
        const route = '/admin/acquisitions/' + plan;
        const question = 'Qui entretient la coupole ?';
        await login('/office/inspection', inspector);
        await page.goto(route);
        await page.getByText('Couverture du dernier résultat').waitFor();
        assert.equal(await page.getByText(question, {exact:false}).count(), 0);
        await capture('shared-counts');
        assert.equal(await post('/v1/session/logout', {}), 200);
        await login('/admin/acquisitions', editor);
        for (const [lang, width] of [['fr',1366], ['en',320]]) {
            await page.setViewportSize({width, height:850});
            await page.goto(route + '?lang=' + lang);
            await page.getByText(lang === 'fr' ? 'Couverture du dernier résultat' : 'Latest result coverage').waitFor();
            const summary = page.locator('summary').filter({hasText:question});
            await summary.click();
            await summary.scrollIntoViewIfNeeded();
            assert.equal(await page.getByText(/Contexte complémentaire/).count(), 3);
            await capture('coverage-' + lang);
            await page.getByRole('link', {name:lang === 'fr' ? 'Voir le résultat' : 'View result', exact:true}).click();
            await page.locator('summary').filter({hasText:question}).waitFor();
        }
        assert.deepEqual(errors, []);
        return;
    }
    for (const [lang, width] of [['fr',1366], ['en',375], ['fr',320]]) {
        await page.setViewportSize({width, height:850});
        await page.goto('/' + lang + '/wiki/');
        const input = page.locator('form.search input[name=q]');
        await input.fill('montagne');
        await input.press('Enter');
        await page.locator('#search-summary').waitFor();
        assert(await page.locator('main h1').innerText().then(s => s.includes('montagne')));
        assert(await page.locator('main .destinations > li').count() >= 2);
        await capture(lang + '-search-' + width);
        await page.goto('/' + lang + '/wiki/?q=montagne&cursor=invalid');
        const restart = page.locator('main h1 + p a');
        assert.equal(await restart.getAttribute('href'), '/' + lang + '/wiki/');
        assert.equal(await input.inputValue(), 'montagne');
        await restart.focus();
        await restart.press('Enter');
        await page.waitForURL(origin + '/' + lang + '/wiki/');
    }
    await login('/office/inspection', inspector);
    await page.locator('#inspection-indicator').waitFor();
    await page.goto('/admin/acquisitions');
    await page.getByText('Observatoire fictif', {exact:false}).first().waitFor();
    await page.getByText('À lancer', {exact:true}).first().waitFor();
    await capture('shared-agenda');
    const window = await page.evaluate(async id =>
        (await (await fetch('/v1/occurrences?planIds=' + id)).json()).items[0], plan);
    assert.equal(window.canSubmit, false);
    await page.goto('/admin/acquisitions/' + plan);
    await page.getByText('À lancer', {exact:true}).first().waitFor();
    assert.equal(await page.getByRole('button', {name:/Lancer cette échéance/}).count(), 0);
    await page.setViewportSize({width:1366, height:900});
    await capture('shared-plan');
    assert.equal(await post('/v1/acquisition-plans/' + plan + '/pauses',
        {revision:2, reason:'Inspection must not modify a plan.'}), 403);
    assert.equal(await post('/v1/session/logout', {}), 200);
    await login('/requests/', member);
    await page.getByText('Les dépôts sont fermés.', {exact:true}).first().waitFor();
    assert.equal(await post('/v1/knowledge-requests', {text:'Question', locale:'fr'}), 403);
    await capture('closed-submissions');
    assert.equal(await post('/api/submit', {}), 403);
    assert.equal(await post('/v1/session/logout', {}), 200);
    await login('/admin/acquisitions', operator);
    await page.goto('/admin/acquisitions/' + plan);
    const launch = page.getByRole('button', {name:'Lancer cette échéance'});
    await launch.click();
    await page.getByText('Enregistrée', {exact:true}).first().waitFor();
    assert.equal(await launch.count(), 0);
    await capture('recorded');
    assert.deepEqual(errors, []);
    console.log('PASS rendered results, shared inspection, denied mutation, logout and closed submissions');
}

(async () => {
    const browser = await chromium.launch();
    try { await (research ? exerciseResearch : exercise)(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error.message.slice(0, 360)); process.exitCode = 1; });
