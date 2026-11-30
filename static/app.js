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

// ---------- places ----------

// One colour per Place.Category (places/models.py). Circle markers are drawn as SVG, so no icon images to cache offline.
const COLOURS = {cafe: '#8d5524', pub: '#198754', restaurant: '#dc3545', museum: '#6f42c1', park: '#20c997', landmark: '#fd7e14'};
const markers = {}; // place id -> Leaflet marker, so the "Near me" list can open a place's popup

function popupHtml(f) {
    const div = document.createElement('div'); // textContent escapes the text, so place names can't inject HTML
    div.innerHTML = '<strong></strong><br><span class="text-muted"></span><br><span></span>';
    const [name, cat, desc] = div.querySelectorAll('strong, span');
    name.textContent = f.properties.name;
    cat.textContent = f.properties.category;
    desc.textContent = f.properties.description;
    return div;
}

async function loadPlaces() {
    const res = await fetch('/api/places/');
    L.geoJSON(await res.json(), {
        pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            radius: 7, weight: 2, color: '#fff', fillColor: COLOURS[f.properties.category], fillOpacity: 0.9,
        }),
        onEachFeature: (f, layer) => {
            layer.bindPopup(popupHtml(f));
            markers[f.id] = layer;
        },
    }).addTo(map);
}
loadPlaces().catch(err => console.warn('Could not load places:', err));

// ---------- GPS: live location + "Near me" ----------

// Browsers only allow geolocation on https:// or localhost (same rule as service workers).
const nearBtn = document.getElementById('nearBtn');
const nearPanel = document.getElementById('nearPanel');
const nearList = document.getElementById('nearList');
const radiusRange = document.getElementById('radiusRange');
const radiusLabel = document.getElementById('radiusLabel');
const REQUERY_M = 100; // re-run the nearest query once the user has moved this far
const LIMIT = 50; // the API's maximum, so the slider's range is what decides how many places show
let watchId = null, me = null, accuracy = null, rangeCircle = null, lastQuery = null;

function formatDistance(m) {
    return m < 1000 ? `${m} m` : `${+(m / 1000).toFixed(1)} km`; // + drops a trailing .0
}

async function showNearest(latlng) {
    lastQuery = latlng;
    const radius = Number(radiusRange.value);
    rangeCircle.setLatLng(latlng).setRadius(radius);
    const params = new URLSearchParams({lat: latlng.lat.toFixed(5), lng: latlng.lng.toFixed(5), radius, limit: LIMIT});
    const res = await fetch(`/api/places/nearest/?${params}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const {features} = await res.json();
    nearList.replaceChildren(...features.map(f => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'list-group-item list-group-item-action d-flex justify-content-between';
        item.append(f.properties.name, Object.assign(document.createElement('span'), {
            className: 'text-muted ms-2', textContent: formatDistance(f.properties.distance_m),
        }));
        item.addEventListener('click', () => markers[f.id]?.openPopup());
        return item;
    }));
    if (!features.length) nearList.replaceChildren(Object.assign(document.createElement('div'), {
        className: 'px-3 py-2 text-muted', textContent: `No places within ${formatDistance(radius)}. Try a bigger range.`,
    }));
    nearPanel.classList.remove('d-none');
}

function onPosition({coords}) {
    const latlng = L.latLng(coords.latitude, coords.longitude);
    if (!me) {
        // first fix: create the markers and fly there
        accuracy = L.circle(latlng, {radius: coords.accuracy, weight: 1, fillOpacity: 0.1}).addTo(map);
        // dashed outline of the search range chosen with the slider
        rangeCircle = L.circle(latlng, {radius: Number(radiusRange.value), weight: 2, dashArray: '6 6', fill: false})
            .addTo(map);
        me = L.circleMarker(latlng, {radius: 8, color: '#fff', weight: 3, fillColor: '#0d6efd', fillOpacity: 1})
            .bindTooltip('You are here').addTo(map);
        map.flyToBounds(rangeCircle.getBounds());
    }
    me.setLatLng(latlng);
    accuracy.setLatLng(latlng).setRadius(coords.accuracy);
    if (!lastQuery || latlng.distanceTo(lastQuery) > REQUERY_M) {
        showNearest(latlng).catch(err => console.warn('Nearest query failed:', err));
    }
}

function stopTracking() {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
    me?.remove();
    accuracy?.remove();
    rangeCircle?.remove();
    me = accuracy = rangeCircle = lastQuery = null;
    nearPanel.classList.add('d-none');
    nearBtn.textContent = 'Near me';
}

nearBtn.addEventListener('click', () => {
    if (watchId !== null) return stopTracking(); // the button toggles tracking off again
    if (!('geolocation' in navigator)) return alert('Your browser does not support geolocation.');
    // watchPosition keeps reporting as the device moves, which drives the live marker
    watchId = navigator.geolocation.watchPosition(onPosition, err => {
        alert(`Could not get your location: ${err.message}`);
        stopTracking();
    }, {enableHighAccuracy: true, maximumAge: 10000, timeout: 20000});
    nearBtn.textContent = 'Stop';
});
document.getElementById('nearClose').addEventListener('click', stopTracking);

// Range slider: label and circle follow while dragging; on release, zoom to fit the circle and re-run the query
// (one request per release, not dozens while dragging)
radiusRange.addEventListener('input', () => {
    radiusLabel.textContent = formatDistance(Number(radiusRange.value));
    rangeCircle?.setRadius(Number(radiusRange.value));
});
radiusRange.addEventListener('change', () => {
    if (!me) return;
    // zoom out only if the circle no longer fits; zooming every time would make it look the same size
    if (!map.getBounds().contains(rangeCircle.getBounds())) map.fitBounds(rangeCircle.getBounds());
    showNearest(me.getLatLng()).catch(err => console.warn('Nearest query failed:', err));
});
