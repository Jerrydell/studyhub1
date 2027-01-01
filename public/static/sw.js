// Only shows a friendly page when offline. Nothing private is ever cached.
const OFFLINE = '<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<title>Offline</title><body style="font-family:system-ui;text-align:center;padding:3rem 1rem">'
    + '<h1>📚 You are offline</h1><p>Reconnect to keep studying.</p>';
self.addEventListener('fetch', event => {
    if (event.request.mode !== 'navigate') return;
    event.respondWith(fetch(event.request).catch(
        () => new Response(OFFLINE, {headers: {'Content-Type': 'text/html; charset=utf-8'}})));
});
