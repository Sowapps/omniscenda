const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const chromium = require('./browser.cjs');
const {origin, inspector, member, operator, plan, captures, after, editor} = JSON.parse(fs.readFileSync(0, 'utf8'));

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
    try { await exercise(browser); } finally { await browser.close(); }
})().catch(error => { console.error(error.message.slice(0, 360)); process.exitCode = 1; });
