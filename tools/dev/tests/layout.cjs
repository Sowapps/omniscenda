// Runs in Chromium after each page has finished rendering.
function inspect() {
    const visible = node => node.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) && node.getClientRects().length;
    const items = selector => [...document.querySelectorAll(selector)].filter(visible);
    const describe = el => el.tagName + '.' + el.className + '#' + el.id;
    const box = el => el.getBoundingClientRect();
    const flags = new Set();
    if (document.documentElement.scrollWidth > innerWidth + 1) flags.add('viewport');
    if (!document.querySelector('main')) flags.add('main');
    const headings = items('h1');
    if (headings.length !== 1) flags.add('headings:' + headings.length);
    const heading = headings[0]?.textContent.trim();
    const controls = items('a,button,input,select,textarea,summary');
    for (const el of controls) {
        const rect = box(el);
        if (el.closest('.skip,[hidden]') || rect.width < 3 || rect.height < 3) continue;
        if ((rect.right > innerWidth+1 || rect.left < -1) && !el.closest('pre,table,[tabindex="0"]')) flags.add('edge ' + describe(el));
        if (el.matches('button,summary') && el.scrollWidth > el.clientWidth+2 && el.clientWidth) flags.add('clip ' + describe(el));
    }
    const toolbar = items('#options > *');
    if (new Set(toolbar.map(el => Math.round(box(el).top + box(el).height / 2))).size > 1) {
        flags.add('wrapped account controls');
    }
    const rows = items('button,input,select,textarea,summary,header a');
    for (let i=0; i<rows.length; ++i) {
        const a = rows[i], ar = box(a);
        for (const b of rows.slice(i+1)) {
            const br = box(b);
            if (a.contains(b) || b.contains(a)) continue;
            const x = Math.min(ar.right,br.right)-Math.max(ar.left,br.left);
            const y = Math.min(ar.bottom,br.bottom)-Math.max(ar.top,br.top);
            if (x>3 && y>3) flags.add('overlap ' + describe(a) + ' ' + describe(b));
        }
    }
    const luminance = rgb => rgb.map(c=>c/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
        .reduce((n,c,i)=>n+c*[.2126,.7152,.0722][i],0);
    const rgb = color => color.startsWith('rgb(') ? color.match(/[0-9.]+/g).map(Number) : null;
    for (const el of items('main *,header *,nav *')) {
        if (el.matches(':disabled') || ![...el.childNodes].some(n=>n.nodeType===3 && n.data.trim())) continue;
        const s=getComputedStyle(el), ink=rgb(s.color);
        if (!ink) continue;
        let bg;
        for(let parent=el; parent; parent=parent.parentElement) {
            const style=getComputedStyle(parent);
            if(style.backgroundImage!=='none' || style.opacity!=='1') break;
            bg=rgb(style.backgroundColor);
            if(bg || style.backgroundColor!=='rgba(0, 0, 0, 0)') break;
        }
        if (!bg) continue;
        const a=luminance(ink), b=luminance(bg), ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
        const large = parseFloat(s.fontSize) >= (Number(s.fontWeight)>=700?18.67:24);
        if(ratio < (large?3:4.5)) flags.add('contrast '+describe(el)+' '+ratio.toFixed(2));
    }
    for (const image of items('img')) if (!image.complete || !image.naturalWidth) flags.add('image '+describe(image));
    for (const label of items('.views strong[aria-current="page"]')) {
        const s = getComputedStyle(label);
        if (s.cursor === 'pointer' || s.backgroundColor !== 'rgba(0, 0, 0, 0)' ||
            label.closest('button,a') || label.tabIndex >= 0) flags.add('interactive history label');
    }
    const error = document.querySelector('#query-error');
    if (error && (error.tagName !== 'P' || getComputedStyle(error).fontSize !== getComputedStyle(document.body).fontSize)) {
        flags.add('query explanation');
    }
    return {heading, scheme:getComputedStyle(document.documentElement).colorScheme, flags:[...flags], height:document.documentElement.scrollHeight};
}
module.exports = inspect;
