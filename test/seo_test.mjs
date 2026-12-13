// Crawlable pages from tools/build_seo.js match the catalogue and carry real facts as text.
import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';
const INDEX = JSON.parse(readFileSync('projects/index.json'));
const sitemap = readFileSync('sitemap.xml', 'utf8');
// .vercelignore is an allow-list: anything not named here 404s in production.
const deployed = readFileSync('.vercelignore', 'utf8');
for (const path of ['/bto', '/404.html', '/robots.txt', '/sitemap.xml']) assert.ok(deployed.includes(`!${path}\n`), `${path} not deployed`);
assert.match(readFileSync('robots.txt', 'utf8'), /Sitemap: https:\/\/singapore-housing-lab\.vercel\.app\/sitemap\.xml/);
assert.equal(sitemap.match(/<loc>/g).length, INDEX.length + 5);   // /web/, weather, future, about, /bto/
assert.ok(sitemap.includes('/web/weather.html</loc>'));
assert.ok(sitemap.includes('/web/future.html</loc>'));
for (const p of INDEX) assert.ok(Number.isFinite(p.lat) && Number.isFinite(p.lon), `${p.id}: no coordinates for the weather map`);
const titles = new Set(), descs = new Set();
for (const p of INDEX) {
  const h = readFileSync(`bto/${p.id}/index.html`, 'utf8');
  const title = h.match(/<title>(.*?)<\/title>/)[1], desc = h.match(/name="description" content="(.*?)"/)[1];
  titles.add(title); descs.add(desc);
  assert.ok(desc.includes(p.launch), `${p.id}: description lacks "${p.launch}"`);
  assert.ok(desc.length <= 200, `${p.id}: description ${desc.length} chars`);
  assert.ok(sitemap.includes(`/bto/${p.id}/</loc>`), p.id);
  assert.ok(h.includes(`rel="canonical" href="https://singapore-housing-lab.vercel.app/bto/${p.id}/"`), p.id);
  assert.ok(h.includes(`href="/web/?p=${encodeURIComponent(p.id)}"`), p.id);
  assert.equal(JSON.parse(h.match(/ld\+json">(.*?)<\/script>/)[1]).numberOfAccommodationUnits, p.units);
  assert.ok(h.includes(`og:image" content="https://singapore-housing-lab.vercel.app/projects/${encodeURIComponent(p.id)}/og.jpg"`), `${p.id}: no og:image`);
  assert.ok(statSync(`projects/${p.id}/og.jpg`).size < 300_000, `${p.id}: og.jpg missing or over 300 KB (WhatsApp skips it)`);
  assert.ok(!/undefined|NaN|null/.test(h.replace(/<script[\s\S]*?<\/script>/, '')), `${p.id}: bad value in page`);
}
assert.equal(titles.size, INDEX.length); assert.equal(descs.size, INDEX.length);       // no duplicate titles or descriptions
const launched = INDEX.find(p => p.status === 'launched'), up = INDEX.find(p => p.status === 'upcoming');
assert.match(readFileSync(`bto/${launched.id}/index.html`, 'utf8'), /HDB launch prices/);
if (up) assert.match(readFileSync(`bto/${up.id}/index.html`, 'utf8'), /releases prices and the site plan at the sales launch/);
// flat types are named in words, and codes sharing a legend category (4RM, 4RMB) keep their own names
const hill = readFileSync('bto/toa-payoh-caldecott-nov-2026/index.html', 'utf8');
assert.match(hill, /Toa Payoh Hillside/); assert.match(hill, /4-room with balcony \(4RMB\)/); assert.match(hill, /Community Care Apartment \(CCA\)/);
assert.ok(!/<td>2RF1 \(2RF1\)/.test(hill), 'raw code as a flat name');
// link previews on the app's own pages, and the branded 404 that links back
for (const f of ['index', 'future', 'weather', 'build']) {
  const h = readFileSync(`web/${f}.html`, 'utf8');
  for (const k of ['og:title', 'og:description', 'og:url']) assert.match(h, new RegExp(`property="${k}" content="[^"]+"`), `${f}.html: ${k}`);
  assert.ok(h.includes('og:image" content="https://singapore-housing-lab.vercel.app/web/og.jpg"') && h.includes('twitter:card'), `${f}.html: og:image`);
}
assert.ok(statSync('web/og.jpg').size < 300_000);
const nf = readFileSync('404.html', 'utf8');
assert.ok(nf.includes('href="/web/"') && nf.includes('href="/bto/"') && nf.includes('noindex'));
// Nov 2026 projects: new ids only in the sitemap, old URLs 301 to them (issue 45)
assert.ok(!/-oct-2026/.test(sitemap), 'sitemap still lists an -oct-2026 URL');
const redirects = JSON.parse(readFileSync('vercel.json', 'utf8')).redirects;
for (const p of INDEX.filter(p => p.id.endsWith('-nov-2026'))) {
  for (const d of ['bto', 'projects'])
    assert.ok(redirects.some(r => r.source === `/${d}/${p.id.replace('-nov-', '-oct-')}/:path*` && r.destination === `/${d}/${p.id}/:path*` && r.statusCode === 301), `no 301 for ${d}/${p.id}`);
  // the old pages were linked as /bto/<id>/, which :path* doesn't match on Vercel
  assert.ok(redirects.some(r => r.source === `/bto/${p.id.replace('-nov-', '-oct-')}/` && r.destination === `/bto/${p.id}/` && r.statusCode === 301), `no trailing-slash 301 for ${p.id}`);
}

// every page links to About and feedback (issue 46)
for (const f of ['web/index.html', 'web/future.html', 'web/weather.html', 'web/build.html', '404.html', 'bto/index.html', `bto/${INDEX[0].id}/index.html`]) {
  const h = readFileSync(f, 'utf8');
  assert.ok(/href="(\/web\/)?about\.html[#"]/.test(h) && /feedback/i.test(h), `${f}: no About/feedback link`);
}
assert.match(readFileSync('web/about.html', 'utf8'), /id="feedback"[\s\S]*issues\/new[\s\S]*id="privacy"/);
console.log('ok');
