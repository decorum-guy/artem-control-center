// The registration URL contains the current JS filename. Keep the last complete
// shell across worker upgrades, including a change of that filename.
const shell = "/remote/";
const cacheName = "control-center-tv-shell-v2";
const extras = ["/remote/manifest.webmanifest", "/remote/icon-192.png", "/remote/icon-512.png"];
const asset = /^\/assets\/[\w.-]+\.(?:css|js|woff2)$/;
let updating;

function isShell(request, origin) {
  const url = new URL(request.url);
  return request.method === "GET" && url.origin === origin && !url.search &&
    (url.pathname === shell || extras.includes(url.pathname) || asset.test(url.pathname));
}

function assets(html) {
  return [...new Set([...html.matchAll(/(?:src|href)="(\/assets\/[^"]+)"/g)]
    .map(match => match[1]).filter(path => asset.test(path)))];
}

async function download(path, signal) {
  const response = await fetch(path, { cache: "no-store", redirect: "error", signal });
  const mime = response.headers.get("content-type") || "";
  const type = path === shell ? /^text\/html/i : path.endsWith(".js") ? /javascript/i :
    path.endsWith(".css") ? /^text\/css/i : path.endsWith(".png") ? /^image\/png/i :
    path.endsWith(".woff2") ? /woff|octet-stream/i : /json/i;
  if (response.status !== 200 || !type.test(mime)) throw new Error("Invalid remote resource");
  return response;
}

async function refresh(cache, signal) {
  const response = await download(shell, signal);
  const html = await response.clone().text();
  const files = assets(html);
  if (!html.includes("data-tv-pwa") || !files.some(x => x.endsWith(".js")) ||
      !files.some(x => x.endsWith(".css"))) throw new Error("Invalid remote page");

  const previous = await cache.match(shell);
  const old = previous && await previous.text();
  const existing = new Set((await cache.keys()).map(key => new URL(key.url).pathname));
  const changed = old !== html;
  // Vite gives JS, CSS and fonts immutable names. Do not replace the entry
  // point until every required file of the new build is available.
  await Promise.all(files.filter(file => !existing.has(file)).map(async file => {
    const result = await download(file, signal);
    await cache.put(file, result);
  }));
  if (changed) await cache.put(shell, response);

  // Icons and fonts are optional. Keep the previous page's hashed resources
  // for windows still opening during this update.
  const keep = new Set([...files, ...assets(old || "")]);
  const optional = new Set(extras);
  for (const file of keep) {
    if (!file.endsWith(".css")) continue;
    const css = await cache.match(file);
    if (!css) continue;
    for (const [, font] of (await css.text()).matchAll(/url\(["']?(\/assets\/[\w.-]+\.woff2)/g)) {
      optional.add(font);
    }
  }
  await Promise.allSettled([...optional].map(async file => {
    if (!existing.has(file) || (changed && extras.includes(file))) {
      await cache.put(file, await download(file, signal));
    }
  }));
  if (changed && old) {
    for (const file of existing) {
      if (asset.test(file) && !keep.has(file) && !optional.has(file)) await cache.delete(file);
    }
  }
}

function update(cache) {
  if (!updating) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    updating = refresh(cache, controller.signal).finally(() => {
      clearTimeout(timeout);
      updating = undefined;
    });
  }
  return updating;
}

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    if (!(await cache.match(shell))) await update(cache);
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    await self.clients.claim();
    for (const key of await caches.keys()) {
      if (/^control-center-tv-tvRemote-[\w-]+\.js$/.test(key)) await caches.delete(key);
    }
  })());
});

self.addEventListener("fetch", event => {
  const request = event.request;
  if (!isShell(request, self.location.origin)) return;
  const page = new URL(request.url).pathname === shell;
  const lookup = (async () => {
    const cache = await caches.open(cacheName);
    return { cache, hit: await cache.match(request) };
  })().catch(() => ({}));
  // Register waitUntil synchronously. A failed refresh never blocks the
  // cached response. On a cold miss use the network even if storage failed.
  event.respondWith(lookup.then(({ hit }) => hit || fetch(request)));
  if (page) event.waitUntil(lookup.then(({ cache }) => cache && update(cache)).catch(() => {}));
});
