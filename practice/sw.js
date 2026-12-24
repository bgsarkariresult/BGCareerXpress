// Offline: पहली बार सब सेव; net हो तो नया लाओ, न हो (या बहुत धीमा हो) तो सेव वाला दो।
const CACHE = 'bgcx-practice-v1';
const FILES = ['./', 'data.json', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png',
  '../assets/fonts/baloo-2-devanagari-500-normal.woff2',
  '../assets/fonts/baloo-2-devanagari-800-normal.woff2'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const saved = await cache.match(e.request, {ignoreSearch: true});
    const fresh = fetch(e.request).then(async r => {
      if (r.ok) await cache.put(e.request, r.clone());
      return r;
    });
    if (!saved) return fresh;
    e.waitUntil(fresh.catch(() => {}));
    const slow = new Promise(done => setTimeout(() => done(saved), 4000));
    return Promise.race([fresh.then(r => r.ok ? r : saved), slow]).catch(() => saved);
  })());
});
