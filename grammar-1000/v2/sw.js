const CACHE='tocfl-bandb-v2-20261226-r1';
const ASSETS=['./index.html','./v1.html','./manifest.webmanifest','./icon-192.png','./icon-512.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k.startsWith('tocfl-bandb-v2-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{const r=e.request;if(r.method!=='GET'||new URL(r.url).origin!==self.location.origin)return;if(r.mode==='navigate'){e.respondWith(fetch(r).then(resp=>{if(resp.ok){const clone=resp.clone();caches.open(CACHE).then(c=>c.put(r,clone)).catch(()=>{})}return resp}).catch(async()=>{const c=await caches.open(CACHE);return await c.match(r)||await c.match(r.url.includes('v1.html')?'./v1.html':'./index.html')}));return}e.respondWith(caches.match(r).then(x=>x||fetch(r)));});
