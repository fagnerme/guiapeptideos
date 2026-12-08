// Rede primeiro (conteúdo sempre atual); se estiver offline, usa o cache.
const VERSAO = "guiapeptideos-32a9458f34f353170a8a";
const BASE = ["index.html", "offline.html", "style.css", "manifest.webmanifest", "dados/data.js", "dados/data-extra.js", "dados/data-mecanismos.js", "dados/revisoes.js", "dados/aprovacoes.js", "dados/revisao-pendente.js", "dados/medicamentos.js", "dados/data-farmaco-formas.js", "js/core.js", "js/i18n.js", "js/app.js", "js/ads.js", "icons/icon-192.png", "icons/logo.svg"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(VERSAO).then(c => c.addAll(BASE.map(u => new Request(u, { cache: "reload" })))).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith("guiapeptideos-") && k !== VERSAO).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("push", e => {
  let aviso = {};
  try { aviso = e.data?.json() || {}; } catch { aviso = {}; }
  const titulo = typeof aviso.title === "string" && aviso.title ? aviso.title : "Lembrete agendado";
  const corpo = typeof aviso.body === "string" && aviso.body ? aviso.body : "Abra o app para consultar a agenda.";
  e.waitUntil(self.registration.showNotification(titulo, {
    body: corpo,
    icon: "icons/icon-192.png",
    badge: "icons/icon-192.png",
    lang: "pt-BR",
    data: { url: typeof aviso.url === "string" ? aviso.url : "meus-protocolos.html" },
  }));
});
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const base = new URL(self.registration.scope);
  let destino = new URL(e.notification.data?.url || "meus-protocolos.html", base);
  if (destino.origin !== base.origin || !destino.pathname.startsWith(base.pathname)) {
    destino = new URL("meus-protocolos.html", base);
  }
  const alvo = destino.href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(lista => {
    const aberta = lista.find(c => c.url.startsWith(alvo.split("#")[0]));
    return aberta ? aberta.focus() : self.clients.openWindow(alvo);
  }));
});
self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  if (req.mode !== "navigate") {
    e.respondWith(caches.open(VERSAO).then(async c => {
      const caminho = new URL(req.url).pathname;
      if (/\/(live-data\.json|historico\.js|revisao-pendente\.js|aprovacoes\.js|aprovacoes-formas\.js)$/.test(caminho)) {
        try {
          const res = await fetch(req, { cache: "no-cache" });
          if (res.ok) await c.put(req, res.clone());
          return res;
        } catch (erro) {
          const emCache = await c.match(req);
          if (emCache) return emCache;
          throw erro;
        }
      }
      const emCache = await c.match(req);
      if (emCache) return emCache;
      const res = await fetch(req);
      if (res.ok) await c.put(req, res.clone());
      return res;
    }));
    return;
  }
  e.respondWith(
    fetch(req).then(res => {
      if (res.ok) { const copia = res.clone(); caches.open(VERSAO).then(c => c.put(req, copia)); }
      return res;
    }).catch(() => caches.open(VERSAO).then(async c => {
      const salva = await c.match(req, { ignoreSearch: true });
      return salva || c.match("offline.html");
    }))
  );
});
