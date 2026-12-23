/* Service Worker — Pokémon SH Arbitrage (Zero CDN / Offline-First Shanghai PWA) */
const CACHE_NAME = 'pkm-sh-v15';
const DATA_TIMEOUT_MS = 3000;

const CARD_IDS = [
  'cs5bc-suicune-v',
  'cs6ac-raikou-v',
  'cs6ac-entei-v',
  'cs5bc-lucario-vstar',
  'cs6ac-zamazenta-v',
  '151c-172-pikachu-gengar',
  '151c-171-pikachu-hope',
  '151c-170-pikachu-journey',
  '151c-173-pikachu-gather',
  'cs4ac-173-umbreon-vmax',
  'cs4bc-165-rayquaza-vmax',
  'cs6bc-150-giratina-v',
  'csv95c-234-sylveon-ex',
  'svp-024-magikarp',
  'svp-098-charmander',
  'cbb7c-307-mistys-psyduck',
  'cbb3c-02-meowth',
  '30thp-001-bulbasaur',
  '30thp-002-charmander',
  '30thp-003-squirtle',
  'cbb2c-01-eevee',
  'cbb2c-07-leafeon',
  'cbb2c-09-sylveon',
  'cbb3c-03-gengar',
  'cbb3c-15-ceruledge',
  'svp-001-pikachu-gym'
];

const CORE_ASSETS = [
  './',
  './index.html',
  './styles.css',
  './app.js',
  './manifest.json',
  './data.json',
  './assets/icons/icon-192.svg',
  './assets/icons/icon-512.svg'
];

const CARD_ASSETS = [
  './assets/cards/cs5bc-suicune-v.webp',
  './assets/cards/cs6ac-raikou-v.webp',
  './assets/cards/cs6ac-entei-v.webp',
  './assets/cards/cs5bc-lucario-vstar.webp',
  './assets/cards/cs6ac-zamazenta-v.webp',
  './assets/cards/151c-172-pikachu-gengar.webp',
  './assets/cards/151c-171-pikachu-hope.webp',
  './assets/cards/151c-170-pikachu-journey.webp',
  './assets/cards/151c-173-pikachu-gather.webp',
  './assets/cards/cs4ac-173-umbreon-vmax.webp',
  './assets/cards/cs4bc-165-rayquaza-vmax.webp',
  './assets/cards/cs6bc-150-giratina-v.webp',
  './assets/cards/csv95c-234-sylveon-ex.webp',
  './assets/cards/svp-024-magikarp.webp',
  './assets/cards/svp-098-charmander.webp',
  './assets/cards/cbb7c-307-mistys-psyduck.webp',
  './assets/cards/cbb3c-02-meowth.webp',
  './assets/cards/30thp-001-bulbasaur.webp',
  './assets/cards/30thp-002-charmander.webp',
  './assets/cards/30thp-003-squirtle.webp',
  './assets/cards/cbb2c-01-eevee.webp',
  './assets/cards/cbb2c-07-leafeon.webp',
  './assets/cards/cbb2c-09-sylveon.webp',
  './assets/cards/cbb3c-03-gengar.webp',
  './assets/cards/cbb3c-15-ceruledge.webp',
  './assets/cards/svp-001-pikachu-gym.webp'
];
const JIHUANSHE_ASSETS = [
  './assets/jihuanshe/cs6ac-raikou-v.webp',
  './assets/jihuanshe/cs5bc-lucario-vstar.webp',
  './assets/jihuanshe/cs5bc-suicune-v.webp',
  './assets/jihuanshe/cs6ac-entei-v.webp',
  './assets/jihuanshe/cs6ac-zamazenta-v.webp',
  './assets/jihuanshe/svp-001-pikachu-gym.webp',
  './assets/jihuanshe/cbb3c-15-ceruledge.webp'
];

const PRECACHE_URLS = [...CORE_ASSETS, ...CARD_ASSETS, ...JIHUANSHE_ASSETS];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then(async (cache) => {
      await Promise.allSettled(
        PRECACHE_URLS.map(async (url) => {
          try {
            const req = new Request(url, { cache: 'reload' });
            const res = await fetch(req);
            if (res && res.ok) {
              await cache.put(url, res);
            }
          } catch (_) {
            // Asset non disponible au moment de l'install : toléré pour ne pas bloquer le SW
          }
        })
      );
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

async function networkFirstWithTimeout(request, timeoutMs) {
  const cache = await caches.open(CACHE_NAME);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const networkResponse = await fetch(request, {
      cache: 'no-store',
      signal: controller.signal
    });
    clearTimeout(timer);
    if (networkResponse && networkResponse.ok) {
      cache.put(request, networkResponse.clone()).catch(() => {});
      return networkResponse;
    }
  } catch (_) {
    clearTimeout(timer);
  }

  const cached = await cache.match(request, { ignoreSearch: true });
  if (cached) {
    return cached;
  }

  return new Response(JSON.stringify({ error: 'offline_no_cache' }), {
    status: 503,
    headers: { 'Content-Type': 'application/json; charset=utf-8' }
  });
}

async function cacheFirst(request) {
  const cache = await caches.open(CACHE_NAME);
  const cached = await cache.match(request, { ignoreSearch: true });
  if (cached) {
    return cached;
  }

  try {
    const networkResponse = await fetch(request);
    if (networkResponse && networkResponse.ok) {
      cache.put(request, networkResponse.clone()).catch(() => {});
    }
    return networkResponse;
  } catch (_) {
    if (request.mode === 'navigate') {
      const fallback = await cache.match('./index.html');
      if (fallback) return fallback;
    }
    return new Response('Offline', { status: 503, statusText: 'Offline' });
  }
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Stratégie Network-First (timeout 3s) pour data.json (cotes fraîches + fallback offline instantané)
  if (url.pathname.endsWith('/data.json') || url.pathname === '/data.json') {
    event.respondWith(networkFirstWithTimeout(request, DATA_TIMEOUT_MS));
    return;
  }

  // Stratégie Cache-First pour l'app shell, CSS, JS, icônes et visuels de cartes
  event.respondWith(cacheFirst(request));
});
