{% load static %}// Dublin Spots service worker. Served from /sw.js (not /static/) so its scope covers the whole site.

// shortcut: bump this when the app shell changes, or users keep the old cached files until then
const VERSION = 'v25';
const SHELL = `shell-${VERSION}`;
const DATA = `data-${VERSION}`;
const TILES = 'tiles';
const MAX_TILES = 500;
const MAX_DATA = 200; // every map pan is a new ?in_bbox= URL, so the API cache needs a cap too

// Files needed to open the app offline. Add any new static file / CDN library here too (and bump VERSION).
const SHELL_FILES = [
    '/',
    '{% static "app.js" %}',
    '{% static "manifest.json" %}',
    '{% static "icons/icon-192.png" %}',
    'https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css',
    'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css',
    'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js',
];

self.addEventListener('install', event => {
    // cache: 'reload' skips the browser's HTTP cache, otherwise a new version can be filled with stale files
    const fresh = SHELL_FILES.map(url => new Request(url, {cache: 'reload'}));
    event.waitUntil(caches.open(SHELL).then(cache => cache.addAll(fresh)).then(() => self.skipWaiting()));
});

// Delete caches left over from older versions
self.addEventListener('activate', event => {
    const keep = [SHELL, DATA, TILES];
    event.waitUntil(
        caches.keys()
            .then(keys => Promise.all(keys.filter(k => !keep.includes(k)).map(k => caches.delete(k))))
            .then(() => self.clients.claim())
    );
});

// Keep only the newest maxEntries responses (cache.keys() lists them oldest first)
async function trim(cache, maxEntries) {
    const keys = await cache.keys();
    await Promise.all(keys.slice(0, keys.length - maxEntries).map(k => cache.delete(k)));
}

// Network first, falling back to the cache when offline. Used for pages and API data so they are always fresh online.
async function networkFirst(request, cacheName, maxEntries) {
    const cache = await caches.open(cacheName);
    try {
        const response = await fetch(request);
        if (response.ok) {
            await cache.put(request, response.clone());
            if (maxEntries) await trim(cache, maxEntries);
        }
        return response;
    } catch (err) {
        const cached = await cache.match(request);
        if (cached) return cached;
        throw err;
    }
}

// Cache first. Used for static files and map tiles, which rarely change.
async function cacheFirst(request, cacheName, maxEntries) {
    const cache = await caches.open(cacheName);
    const cached = await cache.match(request);
    if (cached) return cached;
    const response = await fetch(request);
    if (response.ok) {
        await cache.put(request, response.clone());
        if (maxEntries) await trim(cache, maxEntries);
    }
    return response;
}

self.addEventListener('fetch', event => {
    const {request} = event;
    if (request.method !== 'GET') return; // writes always go straight to the network
    const url = new URL(request.url);

    if (url.hostname === 'tile.openstreetmap.org') {
        event.respondWith(cacheFirst(request, TILES, MAX_TILES));
    } else if (url.origin === location.origin && url.pathname.startsWith('/api/')) {
        event.respondWith(networkFirst(request, DATA, MAX_DATA));
    } else if (request.mode === 'navigate' && url.pathname === '/') {
        event.respondWith(networkFirst(request, SHELL));
    } else if (SHELL_FILES.includes(url.pathname) || SHELL_FILES.includes(url.href)) {
        event.respondWith(cacheFirst(request, SHELL));
    }
    // anything else (admin, login, browsable API pages) is left to the browser
});
