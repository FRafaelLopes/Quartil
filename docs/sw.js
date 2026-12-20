/* Quartil: service worker do app instalável.
   Sempre tenta a rede primeiro (ofertas e código novos aparecem na hora);
   só usa a cópia guardada quando a internet falha. */
const CACHE = "quartil-v27";
const SHELL = ["./", "index.html", "style.css", "app.js", "brilho.js", "origem.js", "manifest.webmanifest", "assets/logo-mark.svg", "assets/app-192.png", "assets/fonts/schibsted-grotesk-400.woff2", "assets/fonts/schibsted-grotesk-500.woff2", "assets/fonts/schibsted-grotesk-600.woff2"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL.map((path) => new Request(path, { cache: "no-cache" })))).then(() => self.skipWaiting()));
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
  /* O GitHub Pages deixa o navegador guardar tudo por 10 minutos: página, código e manifesto
     sempre perguntam ao servidor se mudaram, para a versão nova aparecer já na próxima visita. */
  const fresh = request.mode === "navigate" || ["script", "style", "manifest"].includes(request.destination);
  event.respondWith(
    (fresh ? fetch(request, { cache: "no-cache" }) : fetch(request))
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