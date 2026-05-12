/**
 * sw.js  —  Service Worker mínimo
 *
 * Habilita a instalação do PWA na tela inicial do Android.
 * O cache offline é simples: guarda o shell da aplicação na instalação
 * e serve a versão em cache quando a rede falhar.
 */

const CACHE = "onibus-sp-v1";
const SHELL = ["/", "/index.html", "/manifest.json"];

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE)
      .then(cache => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", event => {
  // Remove caches de versões anteriores
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);

  // Chamadas à API sempre vão para a rede (nunca servir do cache)
  if (url.pathname.startsWith("/api/")) {
    event.respondWith(fetch(event.request));
    return;
  }

  // Para o shell: tenta rede primeiro; cai no cache se offline
  event.respondWith(
    fetch(event.request)
      .then(resp => {
        const clone = resp.clone();
        caches.open(CACHE).then(c => c.put(event.request, clone));
        return resp;
      })
      .catch(() => caches.match(event.request))
  );
});
