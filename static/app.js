// Dublin Spots front-end: Leaflet map + PWA set-up.
// Plain JS, no build step. Loaded last in index.html, so Leaflet (L) is already defined.
// Remember: GeoJSON coordinates are [lng, lat], Leaflet LatLngs are [lat, lng].

// ---------- map setup ----------

const map = L.map('map').setView([53.345, -6.262], 13); // centre on Dublin, zoom 13
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    crossOrigin: true, // CORS tiles can be cached by the service worker (opaque responses waste storage quota)
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
L.control.scale().addTo(map);

// ---------- PWA ----------

// Register templates/sw.js (served at /sw.js). Browsers only allow this on https:// or localhost.
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(err => console.warn('Service worker failed:', err));
}

// Offline badge: cached pages / data still work, anything new needs a connection
function updateOnline() {
    document.getElementById('offlineBadge').classList.toggle('d-none', navigator.onLine);
}
window.addEventListener('online', updateOnline);
window.addEventListener('offline', updateOnline);
updateOnline();

// The browser fires beforeinstallprompt when the manifest + service worker make the app installable (Chrome/Edge only;
// iOS has no install prompt, users use Share > Add to Home Screen). We save the event and show our own button.
let installPrompt = null;
const installBtn = document.getElementById('installBtn');
window.addEventListener('beforeinstallprompt', e => {
    e.preventDefault(); // hide the browser's default mini-infobar
    installPrompt = e;
    installBtn.classList.remove('d-none');
});
installBtn.addEventListener('click', async () => {
    installPrompt.prompt();
    await installPrompt.userChoice;
    installPrompt = null;
    installBtn.classList.add('d-none');
});
