// © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
// Newest copy first, saved copy only when offline. Never reload pages from inside activate: the reload waits for activate and hangs.
const V = 'ace-v12';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V).map(k => caches.delete(k)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  e.respondWith((async () => {
    try {
      const r = await fetch(e.request, { cache: 'no-cache' });
      if (r.ok) { const k = r.clone(); e.waitUntil(caches.open(V).then(c => c.put(e.request, k)).catch(() => {})); }
      return r;
    } catch (_) { return (await caches.match(e.request)) || Response.error(); }
  })());
});
