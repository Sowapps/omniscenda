'use strict';

// Build an offline index beside the captures. Only generated file names become links.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

function escape(value) {
    return String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;').replaceAll('"', '&quot;');
}

function board(root, index) {
    const html = ['<!doctype html><html lang="en"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\' file:; style-src \'unsafe-inline\'">',
        '<title>Reader and office examples</title><style>',
        'body{margin:1rem;font:1rem/1.35 system-ui;color:#162832;background:#f1f5f6}',
        'a{color:#006672;text-underline-offset:.2em}nav{display:flex;flex-wrap:wrap;gap:.7rem 1rem}',
        'section{display:none}section:target{display:block}main:not(:has(:target)) section:first-child{display:block}',
        'article{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(224px,100%),1fr));gap:.6rem}',
        'figure{margin:0;min-width:0;background:white}figcaption{padding:.35rem;overflow-wrap:anywhere;font-size:.86rem}',
        '.issue{border:2px solid #ae4210}strong{display:block;color:#9e3608}',
        'figure a{display:block;height:19rem;overflow:hidden}img{display:block;width:100%}',
        'a:focus-visible{outline:3px solid #1661c5;outline-offset:1px}</style>',
        '<header id="top"><h1>Reader and office examples</h1>',
        '<p>Private test data. Open a preview to inspect the full page. Capture status is independent of manual review.</p>',
        '<nav>'];
    const sheets = [];
    for (const lang of index.languages) for (const width of index.widths) for (const theme of index.themes) {
        const key = escape([lang, width, theme].join('-'));
        const title = escape([lang.toUpperCase(), width + ' px', theme].join(' · '));
        html.push('<a href="#' + key + '">' + title + '</a>');
        sheets.push('<section id="' + key + '"><h2>' + title + '</h2><article>');
        for (const state of index.states.filter(item => item.lang === lang)) {
            const shot = state.captures.find(item => item.width === width && item.theme === theme);
            const label = escape(state.id.replace(/^registered:/, ''));
            const warning = [...(shot?.flags ?? [])];
            if (state.outcome !== 'captured' || !shot) warning.push(state.stage || 'Incomplete');
            sheets.push('<figure' + (warning.length ? ' class="issue"' : '') + '><figcaption>' + label +
                (warning.length ? '<strong>' + escape(warning.join(' · ')) + '</strong>' : '') + '</figcaption>');
            if (shot) {
                const file = shot.file;
                assert.match(file, /^\d+-[a-z]+-\d+-[a-z]+\.jpg$/);
                assert.ok(file.endsWith('-' + key + '.jpg'));
                assert.ok(fs.lstatSync(path.join(root, file)).isFile());
                sheets.push('<a href="' + file + '"><img loading="lazy" src="' + file +
                    '" alt="Open ' + label + ' at full size"></a>');
            }
            sheets.push('</figure>');
        }
        sheets.push('</article><p><a href="#top">Back to controls</a></p></section>');
    }
    return [...html, '</nav></header><main>', ...sheets, '</main></html>'].join('\n');
}

function writeBoard(directory, data) {
    const file = path.join(directory, 'index.html');
    const page = board(directory, data);
    const tmp = fs.mkdtempSync(path.join(directory, '.board-'));
    const output = path.join(tmp, 'index.html');
    try {
        fs.writeFileSync(output, page, {mode:0o600, flag:'wx'});
        fs.renameSync(output, file);
    } finally {
        fs.rmSync(output, {force:true});
        fs.rmdirSync(tmp);
    }
}

if (require.main === module) {
    const root = process.argv[2];
    assert.ok(root, 'Supply a private visual run directory');
    writeBoard(root, JSON.parse(fs.readFileSync(path.join(root, 'index.json'), 'utf8')));
}
module.exports = writeBoard;
