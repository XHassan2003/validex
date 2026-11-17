// Runs inside the page. Returns everything the Python checks need in one call.
() => {
  const out = {};
  const visible = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && s.opacity !== '0'; };
  const sel = e => {
    if (e.id && document.querySelectorAll('#' + CSS.escape(e.id)).length === 1) return '#' + CSS.escape(e.id);
    const parts = [];
    while (e && e.nodeType === 1 && e !== document.body && parts.length < 5) {
      let p = e.tagName.toLowerCase();
      if (e.id) { parts.unshift('#' + CSS.escape(e.id) + (parts.length ? '' : '')); break; }
      const cls = typeof e.className === 'string' ? e.className.trim().split(/\s+/).filter(c => c && !c.includes(':'))[0] : '';
      if (cls) p += '.' + CSS.escape(cls);
      const par = e.parentElement;
      if (par) { const same = [...par.children].filter(c => c.tagName === e.tagName); if (same.length > 1) p += ':nth-of-type(' + (same.indexOf(e) + 1) + ')'; }
      parts.unshift(p); e = par;
    }
    return parts.join(' > ');
  };
  const snip = e => e.outerHTML.replace(/\s+/g, ' ').slice(0, 160);
  const item = (e, extra) => ({selector: sel(e), snippet: snip(e), ...(extra || {})});
  const named = e => ((e.innerText || '').trim() || e.getAttribute('aria-label') || e.getAttribute('title') || e.getAttribute('aria-labelledby')
                      || e.querySelector('img[alt]:not([alt=""]),svg[aria-label],[aria-label]'));

  // ---------- head / SEO
  const meta = n => (document.querySelector(`meta[name="${n}"]`) || {}).content || '';
  const prop = n => (document.querySelector(`meta[property="${n}"]`) || {}).content || '';
  out.title = document.title.trim();
  out.lang = document.documentElement.getAttribute('lang') || '';
  out.description = meta('description');
  out.robots = meta('robots');
  out.viewport = meta('viewport');
  out.canonical = (document.querySelector('link[rel=canonical]') || {}).href || '';
  out.og = !!(prop('og:title') || prop('og:description') || prop('og:image'));
  out.h1 = [...document.querySelectorAll('h1')].map(h => h.innerText.trim().slice(0, 80));
  out.headings = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].map(h => ({level: +h.tagName[1], text: h.innerText.trim().slice(0, 60), selector: sel(h)}));

  // ---------- accessibility (built-in rules; axe-core replaces these when available)
  const a = {};
  a['image-alt'] = [...document.images].filter(i => !i.hasAttribute('alt') && i.getAttribute('role') !== 'presentation').map(i => item(i));
  const fields = [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]),select,textarea')];
  a['label'] = fields.filter(el => !((el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]')) || el.closest('label')
      || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.getAttribute('title'))).map(e => item(e));
  a['button-name'] = [...document.querySelectorAll('button,[role=button],input[type=submit],input[type=button]')]
      .filter(b => !(named(b) || (b.value || '').trim())).map(e => item(e));
  a['link-name'] = [...document.querySelectorAll('a[href]')].filter(l => visible(l) && !named(l)).map(e => item(e));
  a['html-has-lang'] = out.lang ? [] : [{selector: 'html', snippet: '<html>'}];
  a['heading-order'] = [];
  out.headings.forEach((h, i) => { if (i && h.level > out.headings[i - 1].level + 1)
      a['heading-order'].push({selector: h.selector, snippet: `h${out.headings[i - 1].level} → h${h.level}: ${h.text}`}); });
  const ids = {}; document.querySelectorAll('[id]').forEach(e => (ids[e.id] = ids[e.id] || []).push(e));
  a['duplicate-id'] = Object.entries(ids).filter(([, l]) => l.length > 1).map(([id, l]) => ({selector: '#' + id, snippet: `id="${id}" used ${l.length} times`}));
  a['empty-heading'] = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(h => !h.innerText.trim() && !h.querySelector('img[alt]')).map(e => item(e));
  a['landmark-main'] = document.querySelector('main,[role=main]') ? [] : [{selector: 'body', snippet: 'No <main> element'}];
  a['tabindex'] = [...document.querySelectorAll('[tabindex]')].filter(e => +e.getAttribute('tabindex') > 0).map(e => item(e));

  // colour contrast
  const rgb = c => { const m = c.match(/[\d.]+/g); return m ? m.map(Number) : [0, 0, 0, 1]; };
  const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
                               return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const bgOf = e => { for (let n = e; n; n = n.parentElement) { const s = getComputedStyle(n);
      if (s.backgroundImage !== 'none') return null; const c = rgb(s.backgroundColor); if ((c[3] ?? 1) > 0.9) return c; } return [255, 255, 255, 1]; };
  a['color-contrast'] = [];
  let looked = 0;
  for (const e of document.querySelectorAll('body *')) {
    if (looked > 400 || a['color-contrast'].length > 25) break;
    if (!['P','SPAN','A','LI','TD','TH','LABEL','BUTTON','H1','H2','H3','H4','H5','H6','DIV','SMALL','STRONG','EM'].includes(e.tagName)) continue;
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1) || !visible(e)) continue;
    looked++;
    const s = getComputedStyle(e), fg = rgb(s.color), bg = bgOf(e);
    if (!bg || (fg[3] ?? 1) < 0.5) continue;
    const L1 = lum(fg), L2 = lum(bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const size = parseFloat(s.fontSize), large = size >= 24 || (size >= 18.66 && +s.fontWeight >= 700);
    if (ratio < (large ? 3 : 4.5)) a['color-contrast'].push(item(e, {snippet: `${ratio.toFixed(2)}:1 (needs ${large ? 3 : 4.5}:1) “${e.innerText.trim().slice(0, 50)}”`}));
  }
  out.a11y = a;

  // ---------- images, links, forms, buttons
  out.images = [...document.images].map(i => ({src: i.currentSrc || i.src, broken: !!(i.getAttribute('src') && i.complete && i.naturalWidth === 0),
      natural: [i.naturalWidth, i.naturalHeight], shown: [Math.round(i.getBoundingClientRect().width), Math.round(i.getBoundingClientRect().height)], selector: sel(i)}));
  out.links = [...document.querySelectorAll('a[href]')].map(l => ({href: l.href, text: (l.innerText || l.getAttribute('aria-label') || '').trim().slice(0, 60), selector: sel(l)}))
      .filter(l => /^https?:/.test(l.href));
  out.forms = [...document.forms].map((f, i) => ({index: i, selector: sel(f), action: f.action, method: (f.method || 'get').toLowerCase(),
      fields: [...f.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),select,textarea')].map(e => (e.name || e.id || e.type || e.tagName).toLowerCase()),
      types: [...f.querySelectorAll('input')].map(e => (e.type || '').toLowerCase()),
      required: f.querySelectorAll('[required]').length, visible: visible(f)}));
  out.buttons = [...document.querySelectorAll('button,[role=button],input[type=button]')]
      .filter(b => visible(b) && !(b.closest('form') && b.type !== 'button') && !b.disabled)
      .map(b => ({selector: sel(b), text: (b.innerText || b.value || b.getAttribute('aria-label') || '').trim().slice(0, 40)}));
  out.insecure = location.protocol === 'https:' ? [...document.querySelectorAll('[src],link[rel=stylesheet][href]')]
      .map(e => e.getAttribute('src') || e.getAttribute('href')).filter(u => u && u.startsWith('http://')) : [];

  // ---------- performance
  const nav = performance.getEntriesByType('navigation')[0];
  const res = performance.getEntriesByType('resource');
  const size = r => r.transferSize || r.encodedBodySize || 0;
  out.perf = {
    ttfb: nav ? Math.round(nav.responseStart) : null,
    dom: nav ? Math.round(nav.domContentLoadedEventEnd) : null,
    load: nav ? Math.round(nav.loadEventEnd) : null,
    requests: res.length + 1,
    bytes: res.reduce((n, r) => n + size(r), 0) + (nav ? size(nav) : 0),
    heaviest: res.map(r => ({url: r.name, bytes: size(r), type: r.initiatorType})).sort((x, y) => y.bytes - x.bytes).slice(0, 5),
  };
  return out;
}
