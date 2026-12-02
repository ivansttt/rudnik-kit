// The board's service worker (spec 322): a push is a notification, and a tap on it opens the board at its url.
const said = (v, or) => (typeof v === "string" && v ? v : or);  // a field that is no non-empty string takes its default
self.addEventListener("push", (e) => {
  let d = null;
  try { d = e.data ? e.data.json() : null; } catch { d = null; }
  if (!d || typeof d !== "object" || Array.isArray(d)) d = { body: e.data ? e.data.text() : "" };
  const url = said(d.url, "/");
  const shown = { body: said(d.body, ""), tag: url, data: { url } };
  e.waitUntil(self.registration.showNotification(said(d.title, "rudnik"), shown));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const home = `${self.location.origin}/`;
  let at = null;
  try { at = new URL(said(e.notification.data?.url, "/"), home); } catch { at = null; }
  const url = at && at.origin === self.location.origin ? at.href : home;
  e.waitUntil(clients.matchAll({ type: "window", includeUncontrolled: true }).then((ws) => {
    const w = ws.find((c) => c.url.startsWith(home));
    const open = () => clients.openWindow(url);
    return w ? w.navigate(url).then((c) => (c || w).focus()).catch(open) : open();
  }));
});
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(clients.claim()));
