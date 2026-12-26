const CACHE_NAME = 'mastery-pwa-v15';          // rolling cache (replaced every version)
const OFFLINE_CACHE = 'mastery-offline-v1';   // filled by the in-app "Download for offline" button
const EXT_CACHE = 'mastery-ext-v1';           // CDN libraries + fonts, kept across versions
const VOICE_CACHE = 'mastery-voice-v1';       // recorded conversation voices, kept across versions
const KEEP = [CACHE_NAME, OFFLINE_CACHE, EXT_CACHE, VOICE_CACHE];
const EXT_HOSTS = ['cdn.tailwindcss.com', 'cdn.jsdelivr.net', 'fonts.googleapis.com', 'fonts.gstatic.com'];

// Must all be cached or the install fails, so a half-installed worker never takes over
// and serves a missing Thai app.
const APP_SHELL_REQUIRED = [
  './thai.html',
  './thai_reading_path_adaptive_mastery_engine.html',
  './firebase_sync.js'
];
// Nice to have: a failure here does not block the install.
// (street_data.json / hebrew_street_data.json are no longer precached: no page fetches them at
// runtime. The in-app "Download for offline" button still stores them.)
const APP_SHELL_OPTIONAL = [
  './',
  './index.html',
  './hebrew.html',
  './hebrew_reading_path_adaptive_mastery_engine.html',
  './audio/manifest.js',
  './manifest_thai.json',
  './manifest_hebrew.json'
];

// Bypass the browser's HTTP cache so a new worker version always stores fresh files
const fresh = url => new Request(url, { cache: 'reload' });

self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache =>
        cache.addAll(APP_SHELL_REQUIRED.map(fresh))
          .then(() => Promise.allSettled(APP_SHELL_OPTIONAL.map(url => cache.add(fresh(url)))))
      )
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => !KEEP.includes(k)).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isCacheable(res) {
  return res && (res.ok || res.type === 'opaque');
}

// Newest copy first: the rolling cache, then the offline download, then anything else.
// (A bare caches.match() searches caches in creation order and could return an older copy.)
async function matchAppFile(req) {
  const rolling = await caches.open(CACHE_NAME);
  let hit = await rolling.match(req);
  if (!hit) hit = await rolling.match(req, { ignoreSearch: true }); // ?query links work offline
  if (hit) return hit;
  const offline = await caches.open(OFFLINE_CACHE);
  hit = await offline.match(req, { ignoreSearch: true });
  if (hit) return hit;
  return caches.match(req, { ignoreSearch: true });
}

function refreshAppFile(req) {
  return fetch(req).then(res => {
    if (res && res.ok) {
      const clone = res.clone();
      caches.open(CACHE_NAME).then(cache => cache.put(req, clone)).catch(() => {});
    }
    return res;
  });
}

// iPhone asks for sound in pieces (Range requests) and refuses a plain full answer,
// so a saved clip is cut to the piece it asked for.
async function serveVoice(req) {
  const cache = await caches.open(VOICE_CACHE);
  let res = await cache.match(req.url);
  if (!res) {
    res = await fetch(req.url);
    if (!res.ok) return res;
    cache.put(req.url, res.clone()).catch(() => {});
  }
  const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.get('range') || '');
  if (!range || (!range[1] && !range[2])) return res;
  const buf = await res.arrayBuffer();
  const size = buf.byteLength;
  const start = range[1] ? +range[1] : Math.max(0, size - +range[2]);
  const end = range[1] && range[2] ? Math.min(+range[2], size - 1) : size - 1;
  if (start >= size || start > end) return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${size}` } });
  return new Response(buf.slice(start, end + 1), {
    status: 206,
    headers: {
      'Content-Type': 'audio/mpeg',
      'Accept-Ranges': 'bytes',
      'Content-Range': `bytes ${start}-${end}/${size}`,
      'Content-Length': String(end - start + 1)
    }
  });
}

self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // CDN libraries & fonts: cache-first, refresh in background when online
  if (EXT_HOSTS.includes(url.hostname)) {
    event.respondWith(
      caches.open(EXT_CACHE).then(async cache => {
        const cached = await cache.match(req);
        const refresh = fetch(req).then(res => {
          if (isCacheable(res)) cache.put(req, res.clone()).catch(() => {});
          return res;
        });
        if (cached) { refresh.catch(() => {}); return cached; }
        return refresh;
      })
    );
    return;
  }

  if (url.origin !== self.location.origin) return;

  if (/\/audio\/[^?]*\.mp3$/.test(url.pathname)) {
    event.respondWith(serveVoice(req).catch(() => Response.error()));
    return;
  }

  // Pages and scripts: newest copy first, so a new version shows on the very next launch.
  // If the network has not answered in 3 seconds (weak or no signal), the cached copy opens
  // instead and the download carries on in the background.
  const wantsFresh = req.mode === 'navigate' || /\.(html|js)$/.test(url.pathname);
  if (wantsFresh) {
    event.respondWith((async () => {
      const cached = await matchAppFile(req);
      const live = refreshAppFile(req);
      if (!cached) {
        try { return await live; } catch (e) { return Response.error(); }
      }
      event.waitUntil(live.catch(() => {}));
      const timeout = new Promise(resolve => setTimeout(() => resolve(null), 3000));
      try {
        const res = await Promise.race([live, timeout]);
        if (res && res.ok) return res;
      } catch (e) { /* offline: fall through to the cached copy */ }
      return cached;
    })());
    return;
  }

  // Other app files: answer from cache at once and refresh the cached copy in the background.
  event.respondWith((async () => {
    const cached = await matchAppFile(req);
    if (cached) {
      event.waitUntil(refreshAppFile(req).catch(() => {}));
      return cached;
    }
    try {
      return await refreshAppFile(req);
    } catch (e) {
      return Response.error();
    }
  })());
});
