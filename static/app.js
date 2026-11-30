// Dublin Spots front-end: Leaflet map, places, GPS "Near me", geofencing and PWA set-up.
// Plain JS, no build step. Loaded last in index.html, so Leaflet (L) is already defined.
// Remember: GeoJSON coordinates are [lng, lat], Leaflet LatLngs are [lat, lng].

// ---------- map setup ----------

// preferCanvas: draw markers on one <canvas> instead of an SVG element each, so hundreds of places stay smooth
const map = L.map('map', {preferCanvas: true}).setView([53.345, -6.262], 13); // centre on Dublin, zoom 13
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    crossOrigin: true, // CORS tiles can be cached by the service worker (opaque responses waste storage quota)
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);
L.control.scale().addTo(map);
// Own pane for the user's position, above the place markers (overlayPane is z-index 400), so the dot is never hidden
map.createPane('me').style.zIndex = 450;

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

// One colour per Place.Category (places/models.py). Circle markers need no icon images, so nothing extra to cache.
const COLOURS = {cafe: '#8d5524', pub: '#198754', restaurant: '#dc3545', museum: '#6f42c1', park: '#20c997', landmark: '#fd7e14'};
const MIN_ZOOM = 14; // below this a view can hold thousands of imported OSM places, too many to draw

function popupHtml(f) {
    const div = document.createElement('div'); // textContent escapes the text, so place names can't inject HTML
    div.innerHTML = '<strong></strong><br><span class="text-muted"></span><br><span></span>';
    const [name, cat, desc] = div.querySelectorAll('strong, span');
    name.textContent = f.properties.name;
    cat.textContent = f.properties.category;
    desc.textContent = f.properties.description;
    return div;
}

// A GeoJSON layer of colour-coded place markers with popups. `size` lets the nearest results stand out.
function placesLayer(size, onEach = () => {}) {
    return L.geoJSON(null, {
        pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            radius: size, weight: 2, color: '#fff', fillColor: COLOURS[f.properties.category], fillOpacity: 0.9,
        }),
        onEachFeature: (f, layer) => {
            layer.bindPopup(popupHtml(f));
            onEach(f, layer);
        },
    }).addTo(map);
}

// Places in the current view, reloaded after every pan/zoom (?in_bbox= becomes a PostGIS && bounding-box query)
const viewLayer = placesLayer(6);
let viewRequest = null;
async function loadView() {
    viewRequest?.abort(); // a newer pan/zoom replaces a request still in flight
    if (map.getZoom() < MIN_ZOOM) return viewLayer.clearLayers();
    viewRequest = new AbortController();
    const res = await fetch(`/api/places/?in_bbox=${map.getBounds().toBBoxString()}`, {signal: viewRequest.signal});
    viewLayer.clearLayers().addData(await res.json());
}
const reloadView = () => loadView().catch(err => err.name !== 'AbortError' && console.warn('Could not load places:', err));
map.on('moveend', reloadView);
reloadView();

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
const nearMarkers = {}; // place id -> marker of the current results, so the list can open a place's popup
const nearLayer = placesLayer(9, (f, layer) => { nearMarkers[f.id] = layer; });

function formatDistance(m) {
    return m < 1000 ? `${m} m` : `${+(m / 1000).toFixed(1)} km`; // + drops a trailing .0
}

function listMessage(text) {
    nearList.replaceChildren(Object.assign(document.createElement('div'), {className: 'px-3 py-2 text-muted', textContent: text}));
}

async function showNearest(latlng) {
    lastQuery = latlng;
    const radius = Number(radiusRange.value);
    rangeCircle.setLatLng(latlng).setRadius(radius);
    nearPanel.classList.remove('d-none');
    // The first search of an area imports it from OpenStreetMap, which can take a few seconds.
    // Only shown when there is no list yet, so the list doesn't flash while walking.
    if (!nearList.querySelector('button')) listMessage('Searching…');
    const params = new URLSearchParams({lat: latlng.lat.toFixed(5), lng: latlng.lng.toFixed(5), radius, limit: LIMIT});
    const res = await fetch(`/api/places/nearest/?${params}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    nearLayer.clearLayers().addData(data);
    nearList.replaceChildren(...data.features.map(f => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'list-group-item list-group-item-action d-flex justify-content-between';
        item.append(f.properties.name, Object.assign(document.createElement('span'), {
            className: 'text-muted ms-2 text-nowrap', textContent: formatDistance(f.properties.distance_m),
        }));
        item.addEventListener('click', () => nearMarkers[f.id].openPopup());
        return item;
    }));
    if (!data.features.length) listMessage(`No places within ${formatDistance(radius)}. Try a bigger range.`);
}

function searchNearest(latlng) {
    showNearest(latlng).catch(err => {
        console.warn('Nearest query failed:', err);
        listMessage('Could not load places. Check your connection.');
    });
}

// ---------- Geofencing: which neighbourhood am I in? ----------

const hoodBadge = document.getElementById('hoodBadge');
const toast = document.getElementById('toast');
const GEOFENCE_M = 30; // re-check the neighbourhood after moving this far
let hood, hoodOutline = null, lastFence = null, toastTimer = null; // hood: undefined = not checked yet, null = outside

function showToast(text) {
    toast.textContent = text;
    toast.classList.remove('d-none');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.add('d-none'), 5000);
}

// In-app toast, plus a system notification so it also reaches the user while the app is in the background.
// Shown through the service worker: Android Chrome doesn't allow `new Notification()` from a page.
async function notify(text) {
    showToast(text);
    if (window.Notification?.permission === 'granted' && 'serviceWorker' in navigator) {
        const reg = await navigator.serviceWorker.ready;
        reg.showNotification('Dublin Spots', {body: text, icon: '/static/icons/icon-192.png', tag: 'geofence'});
    }
}

// Ask the server (PostGIS ST_Contains) which neighbourhood polygon contains the user; notify when it changes
async function checkGeofence(latlng) {
    lastFence = latlng;
    const res = await fetch(`/api/neighbourhoods/at/?lat=${latlng.lat.toFixed(5)}&lng=${latlng.lng.toFixed(5)}`);
    if (!res.ok && res.status !== 404) throw new Error(`HTTP ${res.status}`);
    const feature = res.ok ? await res.json() : null; // 404 = outside County Dublin
    if (hood !== undefined && feature?.id === hood?.id) return; // still in the same one
    const entered = hood !== undefined; // first check: just say where you are, no notification
    hood = feature;
    hoodOutline?.remove();
    hoodOutline = feature && L.geoJSON(feature, {
        style: {color: '#6610f2', weight: 2, fillOpacity: 0.05}, interactive: false,
    }).addTo(map);
    hoodBadge.textContent = feature ? `📍 ${feature.properties.name}` : '📍 Outside County Dublin';
    hoodBadge.classList.remove('d-none');
    if (entered) notify(feature ? `You entered ${feature.properties.name}` : 'You left County Dublin');
}

function onPosition({coords}) {
    const latlng = L.latLng(coords.latitude, coords.longitude);
    if (!me) {
        // first fix: create the markers and fly there
        accuracy = L.circle(latlng, {radius: coords.accuracy, weight: 1, fillOpacity: 0.1}).addTo(map);
        // dashed outline of the search range chosen with the slider
        rangeCircle = L.circle(latlng, {radius: Number(radiusRange.value), weight: 2, dashArray: '6 6', fill: false})
            .addTo(map);
        me = L.circleMarker(latlng, {radius: 8, color: '#fff', weight: 3, fillColor: '#0d6efd', fillOpacity: 1, pane: 'me'})
            .bindTooltip('You are here').addTo(map);
        map.flyToBounds(rangeCircle.getBounds());
    }
    me.setLatLng(latlng);
    accuracy.setLatLng(latlng).setRadius(coords.accuracy);
    if (!lastQuery || latlng.distanceTo(lastQuery) > REQUERY_M) searchNearest(latlng);
    if (!lastFence || latlng.distanceTo(lastFence) > GEOFENCE_M) {
        checkGeofence(latlng).catch(err => console.warn('Geofence check failed:', err));
    }
}

function stopTracking() {
    navigator.geolocation.clearWatch(watchId);
    watchId = null;
    [me, accuracy, rangeCircle, hoodOutline].forEach(layer => layer?.remove());
    me = accuracy = rangeCircle = hoodOutline = lastQuery = lastFence = null;
    hood = undefined;
    nearLayer.clearLayers();
    nearList.replaceChildren();
    nearPanel.classList.add('d-none');
    hoodBadge.classList.add('d-none');
    nearBtn.textContent = 'Near me';
}

nearBtn.addEventListener('click', () => {
    if (watchId !== null) return stopTracking(); // the button toggles tracking off again
    if (!('geolocation' in navigator)) return alert('Your browser does not support geolocation.');
    // Ask now: browsers only show the notification prompt in response to a click
    if (window.Notification?.permission === 'default') Notification.requestPermission();
    // watchPosition keeps reporting as the device moves, which drives the live marker and the geofence
    watchId = navigator.geolocation.watchPosition(onPosition, err => {
        // Timeouts / "position unavailable" are temporary (weak GPS signal, indoors): keep watching.
        // Only a denied permission is final.
        if (err.code !== err.PERMISSION_DENIED) return console.warn('Location temporarily unavailable:', err.message);
        alert('Location access was denied. Allow it in the browser settings to use Near me.');
        stopTracking();
    }, {enableHighAccuracy: true, maximumAge: 10000, timeout: 20000});
    nearBtn.textContent = 'Stop';
});
document.getElementById('nearClose').addEventListener('click', stopTracking);

// Range slider: label and circle follow while dragging; on release, re-run the query
// (one request per release, not dozens while dragging)
radiusRange.addEventListener('input', () => {
    radiusLabel.textContent = formatDistance(Number(radiusRange.value));
    rangeCircle?.setRadius(Number(radiusRange.value));
});
radiusRange.addEventListener('change', () => {
    if (!me) return;
    // zoom out only if the circle no longer fits; zooming every time would make it look the same size
    if (!map.getBounds().contains(rangeCircle.getBounds())) map.fitBounds(rangeCircle.getBounds());
    searchNearest(me.getLatLng());
});
