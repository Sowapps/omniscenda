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
module.exports = require(playwright()).chromium;
