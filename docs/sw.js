/* Quartil: service worker do app instalável.
   Sempre tenta a rede primeiro (ofertas e código novos aparecem na hora);
   só usa a cópia guardada quando a internet falha. */
const CACHE = "quartil-v1";
const SHELL = ["./", "index.html", "style.css", "app.js", "manifest.webmanifest", "assets/logo-mark.svg", "assets/app-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  /* Só cuida de leituras do próprio site; Shopee, GitHub e imagens externas passam direto. */
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          const key = url.origin + url.pathname; /* ignora ?t=... usado para evitar cache */
          caches.open(CACHE).then((cache) => cache.put(key, copy));
        }
        return response;
      })
      .catch(() => caches.match(url.origin + url.pathname).then((cached) => cached || caches.match("index.html"))),
  );
});