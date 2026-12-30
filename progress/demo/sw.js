// Adds the two headers that a page needs before a browser gives it memory shared between threads; GitHub Pages cannot send them. Keeps nothing, and
// asks each time whether a file is still the same (a browser would use its copy for 10 minutes, and mix old and new ones).
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", e => {
    if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
    e.respondWith(fetch(e.request.url, { cache: "no-cache", redirect: e.request.redirect }).then(r => {
        if (!r.ok || r.type === "opaque") return r;
        const h = new Headers(r.headers);
        h.set("Cross-Origin-Opener-Policy", "same-origin");
        h.set("Cross-Origin-Embedder-Policy", "require-corp");
        h.set("Cross-Origin-Resource-Policy", "same-origin");
        return new Response(r.body, { status: r.status, statusText: r.statusText, headers: h });
    }));
});
