// Chrome ต้องมีไฟล์นี้จึงจะยอมขึ้นกล่องติดตั้ง
// เน็ตมาก่อนเสมอ จึงได้เวอร์ชันล่าสุดทุกครั้ง ของที่เก็บไว้ใช้เฉพาะตอนเน็ตหลุด ไม่เก็บภาพแผนที่
const CACHE = 'gps-v1', HOSTS = [location.host, 'cdn.jsdelivr.net', 'fonts.googleapis.com', 'fonts.gstatic.com'];
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(clients.claim()));
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || !HOSTS.includes(url.host)) return;
  const home = req.mode === 'navigate' && url.pathname === new URL('./', location).pathname, key = home ? './' : req;
  e.respondWith((async () => {
    try {
      const res = await fetch(home ? new Request(req.url, { cache: 'no-cache' }) : req);
      if (res.ok || res.type === 'opaque') { const copy = res.clone(); e.waitUntil(caches.open(CACHE).then(c => c.put(key, copy))); }
      return res;
    } catch (err) {
      const hit = await caches.match(key);
      if (hit) return hit;
      throw err;
    }
  })());
});
