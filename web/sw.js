// 只缓存「壳」（页面/图标/manifest），让加到主屏幕后像 APP 一样能开。
// 任何 /api/ 请求一律不拦、不缓存：消息、真身记忆、口令都不落本机缓存。
const CACHE = 'agentchat-shell-v2';
const SHELL = ['./index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(
    ks.filter(k => k !== CACHE).map(k => caches.delete(k))
  )).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin ||
      u.pathname.indexOf('/api/') !== -1) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
