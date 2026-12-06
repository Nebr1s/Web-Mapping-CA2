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
// The map area resizes when the navbar wraps or unwraps on a phone (e.g. "Install app" appears, "Near me" becomes
// "Stop"). Leaflet only measures its container on load, so tell it to re-measure, or it leaves grey gaps.
new ResizeObserver(() => map.invalidateSize()).observe(document.getElementById('map'));
// Own pane for the user's position, above the place markers (overlayPane is z-index 400), so the dot is never hidden.
// With preferCanvas the pane gets its own full-map canvas, which would swallow every click meant for the markers and
// neighbourhoods underneath, so the pane ignores the mouse.
const mePane = map.createPane('me');
mePane.style.zIndex = 450;
mePane.style.pointerEvents = 'none';

// ---------- PWA ----------

// Register templates/sw.js (served at /sw.js). Browsers only allow this on https:// or localhost.
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(err => console.warn('Service worker failed:', err));
    // After an update the page is fresh (network first) but this script came from the old cache. Reload once when
    // the new worker takes over so both match. Skipped on the very first visit (no old worker, nothing stale).
    const hadWorker = !!navigator.serviceWorker.controller;
    let reloaded = false;
    navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (hadWorker && !reloaded) {
            reloaded = true;
            location.reload();
        }
    });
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
const COLOURS = {cafe: '#8d5524', pub: '#198754', restaurant: '#dc3545', supermarket: '#fd7e14'};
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
        accuracy = L.circle(latlng, {radius: coords.accuracy, weight: 1, fillOpacity: 0.1, interactive: false}).addTo(map);
        // dashed outline of the search range chosen with the slider. Not interactive (nor is the accuracy circle):
        // a canvas circle catches clicks anywhere inside it, even unfilled, hiding the places and areas below.
        rangeCircle = L.circle(latlng, {radius: Number(radiusRange.value), weight: 2, dashArray: '6 6', fill: false, interactive: false})
            .addTo(map);
        me = L.circleMarker(latlng, {radius: 8, color: '#fff', weight: 3, fillColor: '#0d6efd', fillOpacity: 1, pane: 'me',
            interactive: false}).addTo(map); // the pane ignores the mouse, so a hover tooltip could never show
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

// ---------- Spatial analytics: neighbourhood density choropleth ----------

// Each neighbourhood coloured by places per km² (place count and area come from PostGIS, see NeighbourhoodViewSet.stats).
// Densities are shown as whole numbers. Classes are quartiles of the non-zero densities, so the colours spread evenly
// whatever the data; 0 gets its own class. With sparse data some quartiles coincide, and then there are fewer classes.
const densityBtn = document.getElementById('densityBtn');
const SHADES = ['#fee5d9', '#fcae91', '#fb6a4a', '#cb181d']; // light to dark red, one per class
let densityLayer = null, legend = null;

// Whole places per km². Anything above 0 counts as at least 1, so 0 always means "no places".
const perKm2 = d => d > 0 ? Math.max(1, Math.round(d)) : 0;

// Upper bounds of every class but the last: distinct quartiles, below the maximum so the top class is never empty
function quartileBreaks(densities) {
    const sorted = densities.map(perKm2).filter(v => v > 0).sort((a, b) => a - b);
    const quartiles = [0.25, 0.5, 0.75].map(q => sorted[Math.floor(q * (sorted.length - 1))]);
    return [...new Set(quartiles)].filter(b => b < sorted.at(-1));
}

// The darkest shades are kept for the top classes, so the busiest areas are dark red however many classes there are
const shadesFor = breaks => SHADES.slice(SHADES.length - breaks.length - 1);

function shade(density, breaks) {
    const v = perKm2(density);
    return v === 0 ? '#f8f9fa' : shadesFor(breaks)[breaks.filter(b => v > b).length];
}

function densityPopup(p) {
    const div = document.createElement('div'); // textContent: names come from OpenStreetMap, never trust them as HTML
    div.append(Object.assign(document.createElement('strong'), {textContent: p.name}), document.createElement('br'),
        `${p.place_count} places · ${p.area_km2} km²`, document.createElement('br'), `${perKm2(p.density)} places / km²`);
    return div;
}

// Legend rows like "0", "1–2", "3–5", "6+" (a single number when a class holds just one value)
function legendLabels(breaks) {
    let lo = 1;
    const labels = breaks.map(b => {
        const label = lo === b ? `${b}` : `${lo}–${b}`;
        lo = b + 1;
        return label;
    });
    return [...labels, `${lo}+`];
}

function densityLegend(breaks) {
    const control = L.control({position: 'bottomright'});
    control.onAdd = () => {
        const div = L.DomUtil.create('div', 'card shadow-sm p-2 small');
        const labels = legendLabels(breaks);
        const rows = [['#f8f9fa', '0'], ...shadesFor(breaks).map((c, i) => [c, labels[i]])];
        // only numbers go into this HTML, so innerHTML is safe here
        div.innerHTML = '<strong>Places / km²</strong>' + rows.map(([c, label]) =>
            `<div><span style="display:inline-block;width:12px;height:12px;background:${c};border:1px solid #999"></span> ${label}</div>`
        ).join('');
        return div;
    };
    return control;
}

async function showDensity() {
    const res = await fetch('/api/neighbourhoods/stats/');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const breaks = quartileBreaks(data.features.map(f => f.properties.density));
    densityLayer = L.geoJSON(data, {
        style: f => ({fillColor: shade(f.properties.density, breaks), fillOpacity: 0.6, color: '#666', weight: 1}),
        onEachFeature: (f, layer) => layer.bindPopup(densityPopup(f.properties)),
    }).addTo(map).bringToBack(); // same canvas as the markers, drawn underneath them so they stay clickable
    legend = densityLegend(breaks).addTo(map);
}

densityBtn.addEventListener('click', () => {
    if (densityLayer === true) return; // still loading
    const on = !densityLayer;
    densityBtn.classList.toggle('active', on);
    densityBtn.setAttribute('aria-pressed', on);
    if (!on) {
        densityLayer.remove();
        legend.remove();
        densityLayer = legend = null;
        return;
    }
    densityLayer = true; // placeholder while loading, replaced by the layer in showDensity
    showDensity().catch(err => {
        console.warn('Density map failed:', err);
        densityLayer = null;
        densityBtn.classList.remove('active');
        densityBtn.setAttribute('aria-pressed', false);
        showToast('Could not load the density map.');
    });
});

// ---------- Search places by name ----------

// Type at least 2 letters: /api/places/search/ returns up to 10 name matches, closest to the map centre first.
// Picking one flies there and opens its popup. Enter picks the first match, Escape closes the list.
const searchBox = document.getElementById('searchBox');
const searchInput = document.getElementById('searchInput');
const searchResults = document.getElementById('searchResults');
let searchRequest = null, searchTimer = null;

function closeSearch() {
    searchResults.classList.add('d-none');
    searchResults.replaceChildren();
}

function goToPlace(f) {
    const [lng, lat] = f.geometry.coordinates;
    closeSearch();
    searchInput.blur(); // hides the keyboard on phones
    map.flyTo([lat, lng], Math.max(map.getZoom(), 17));
    L.popup().setLatLng([lat, lng]).setContent(popupHtml(f)).openOn(map);
}

async function search(q) {
    searchRequest?.abort(); // a newer keystroke replaces a request still in flight
    searchRequest = new AbortController();
    const {lat, lng} = map.getCenter();
    const params = new URLSearchParams({q, lat: lat.toFixed(5), lng: lng.toFixed(5)});
    const res = await fetch(`/api/places/search/?${params}`, {signal: searchRequest.signal});
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const {features} = await res.json();
    searchResults.replaceChildren(...features.map(f => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'list-group-item list-group-item-action d-flex justify-content-between';
        item.append(f.properties.name, Object.assign(document.createElement('span'), {
            className: 'text-muted ms-2 text-nowrap', textContent: formatDistance(f.properties.distance_m),
        }));
        item.addEventListener('click', () => goToPlace(f));
        return item;
    }));
    if (!features.length) {
        searchResults.append(Object.assign(document.createElement('div'), {className: 'list-group-item text-muted', textContent: 'No places found'}));
    }
    searchResults.classList.remove('d-none');
}

// Wait until typing pauses for 250 ms, so a word is one request instead of one per letter
searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    const q = searchInput.value.trim();
    if (q.length < 2) return closeSearch();
    searchTimer = setTimeout(() => search(q).catch(err => err.name !== 'AbortError' && console.warn('Search failed:', err)), 250);
});
searchBox.addEventListener('submit', e => {
    e.preventDefault(); // Enter: go to the first match instead of reloading the page
    searchResults.querySelector('button')?.click();
});
searchInput.addEventListener('keydown', e => { if (e.key === 'Escape') closeSearch(); });
map.on('click', closeSearch);
