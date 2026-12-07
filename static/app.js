// Dublin Spots front-end: Leaflet map, places, GPS "Near me", geofencing and PWA set-up.
// Plain JS, no build step. Loaded last in index.html, so Leaflet (L) is already defined.
// Remember: GeoJSON coordinates are [lng, lat], Leaflet LatLngs are [lat, lng].

// ---------- map setup ----------

// preferCanvas: draw markers on one <canvas> instead of an SVG element each, so hundreds of places stay smooth
const map = L.map('map', {preferCanvas: true, zoomControl: false}).setView([53.345, -6.262], 13); // centre on Dublin, zoom 13
// Zoom buttons go in the top-right column under account/install, so they move down when the install button appears
// (hidden on phones: pinch)
document.getElementById('rightCol').append(L.control.zoom().addTo(map).getContainer());
// The colour scheme (also in index.html's CSS): slate map/surfaces, lighter slate, magenta and pink accents, light text
const SLATE = '#2a3843', SLATE_2 = '#4f6172', MAGENTA = '#f2088a', PINK = '#ff096c', LIGHT = '#e8eef3';

// Rail buttons (index.html) have an icon and a label: switch them on/off and relabel without touching the icon
function setRail(btn, active, label) {
    btn.classList.toggle('active', active);
    btn.querySelector('span').textContent = label;
}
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
// One colour per Place.Category: bright enough for the dark map, and clear of the magenta/pink used for the UI
const COLOURS = {cafe: '#f4b860', pub: '#3ecf8e', restaurant: '#4dabf7', supermarket: '#dee2e6'};
const CATEGORY_NAMES = {cafe: 'Café', pub: 'Pub', restaurant: 'Restaurant', supermarket: 'Supermarket'};
const USER = document.body.dataset.user; // logged-in username ('' when logged out), for Edit/Delete on your places
const MIN_ZOOM = 14; // below this a view can hold thousands of imported OSM places, too many to draw

function popupHtml(f) {
    const div = document.createElement('div'); // textContent escapes the text, so place names can't inject HTML
    div.innerHTML = '<strong></strong><br><span class="text-muted"></span><br><span></span>';
    const [name, cat, desc] = div.querySelectorAll('strong, span');
    name.textContent = f.properties.name;
    cat.textContent = CATEGORY_NAMES[f.properties.category] ?? f.properties.category;
    desc.textContent = f.properties.description;
    if (f.properties.hours_today) { // from OpenStreetMap's opening_hours, worked out for today on the server
        cat.after(document.createElement('br'), Object.assign(document.createElement('span'), {textContent: `🕒 Today: ${f.properties.hours_today}`}));
    }
    // Directions to this place (from your location, or from the place picked with "Start here")
    const buttons = Object.assign(document.createElement('div'), {className: 'd-flex gap-1 mt-2'});
    const button = (text, cls, onClick) => Object.assign(document.createElement('button'), {
        type: 'button', className: `btn btn-sm ${cls}`, textContent: text, onclick: onClick,
    });
    buttons.append(button('Directions', 'btn-primary', () => directionsTo(f)), button('Start here', 'btn-outline-secondary', () => startFrom(f)));
    div.append(buttons);
    if (f.properties.added_by) {
        div.append(Object.assign(document.createElement('div'), {className: 'small text-muted mt-1', textContent: `Added by ${f.properties.added_by}`}));
    }
    if (USER && f.properties.added_by === USER) { // your own place: the API only lets you change these
        const own = Object.assign(document.createElement('div'), {className: 'd-flex gap-1 mt-1'});
        own.append(button('Edit', 'btn-outline-primary', () => placeForm(featureLatLng(f), f)), button('Delete', 'btn-outline-danger', () => deletePlace(f)));
        div.append(own);
    }
    return div;
}

// A GeoJSON layer of colour-coded place markers with popups. `size` lets the nearest results stand out.
function placesLayer(size, onEach = () => {}) {
    return L.geoJSON(null, {
        pointToLayer: (f, latlng) => L.circleMarker(latlng, {
            radius: size, weight: 2, color: SLATE, fillColor: COLOURS[f.properties.category], fillOpacity: 0.95,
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
// Colour key for the dots, shown when they are (zoom 14+). Bottom right, above the Density legend when both are on.
const dotLegend = L.control({position: 'bottomright'});
dotLegend.onAdd = () => {
    const div = L.DomUtil.create('div', 'card shadow-sm px-2 py-1 small');
    // only our own constants go into this HTML, so innerHTML is safe here
    div.innerHTML = Object.entries(CATEGORY_NAMES).map(([key, name]) =>
        `<div><span style="display:inline-block;width:12px;height:12px;border-radius:50%;background:${COLOURS[key]};border:2px solid ${SLATE}"></span> ${name}</div>`
    ).join('');
    return div;
};
const toggleDotLegend = () => map.getZoom() >= MIN_ZOOM ? dotLegend.addTo(map) : dotLegend.remove();
map.on('zoomend', toggleDotLegend);
toggleDotLegend();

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
    if (!trip) nearPanel.classList.remove('d-none'); // the route panel takes this spot while a route is shown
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
        style: {color: LIGHT, weight: 2, opacity: 0.8, fill: false}, interactive: false,
    }).addTo(map);
    hoodBadge.textContent = feature ? `📍 ${feature.properties.name}` : '📍 Outside County Dublin';
    hoodBadge.classList.remove('d-none');
    if (entered) notify(feature ? `You entered ${feature.properties.name}` : 'You left County Dublin');
}

function onPosition({coords}) {
    const latlng = L.latLng(coords.latitude, coords.longitude);
    if (!me) {
        // first fix: create the markers and fly there
        accuracy = L.circle(latlng, {radius: coords.accuracy, color: PINK, weight: 1, fillOpacity: 0.1, interactive: false}).addTo(map);
        // dashed outline of the search range chosen with the slider. Not interactive (nor is the accuracy circle):
        // a canvas circle catches clicks anywhere inside it, even unfilled, hiding the places and areas below.
        rangeCircle = L.circle(latlng, {radius: Number(radiusRange.value), color: LIGHT, weight: 2, dashArray: '6 6', fill: false, interactive: false})
            .addTo(map);
        me = L.circleMarker(latlng, {radius: 9, color: '#fff', weight: 3, fillColor: PINK, fillOpacity: 1, pane: 'me',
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
    setRail(nearBtn, false, 'Near me');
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
    setRail(nearBtn, true, 'Stop');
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
const SHADES = ['#6a5a7e', '#a0408a', '#d0168a', '#ff096c']; // slate-purple to hot pink: the busier, the pinker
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
    return v === 0 ? SLATE_2 : shadesFor(breaks)[breaks.filter(b => v > b).length];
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
        const rows = [[SLATE_2, '0'], ...shadesFor(breaks).map((c, i) => [c, labels[i]])];
        // only numbers go into this HTML, so innerHTML is safe here
        div.innerHTML = '<strong>Places / km²</strong>' + rows.map(([c, label]) =>
            `<div><span style="display:inline-block;width:12px;height:12px;background:${c};border:2px solid ${SLATE};border-radius:3px"></span> ${label}</div>`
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
        style: f => ({fillColor: shade(f.properties.density, breaks), fillOpacity: 0.6, color: '#8696a4', weight: 0.8}),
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
    if (map.getZoom() > 13) map.setZoom(12); // it compares neighbourhoods: up close you'd only see the one you're in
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

// ---------- Directions + venues along the route ----------

// "Directions" in a place's popup draws a walking route to it (OSRM, via /api/places/route/) and lists the venues
// within the slider's distance of the route, in the order you pass them, for detours on the way.
// The route starts at your GPS position, or at a place picked with "Start here".
const routePanel = document.getElementById('routePanel');
const routeTitle = document.getElementById('routeTitle');
const routeSummary = document.getElementById('routeSummary');
const routeList = document.getElementById('routeList');
const bufferRange = document.getElementById('bufferRange');
const bufferLabel = document.getElementById('bufferLabel');
let routeStart = null; // {name, latlng} from "Start here"; null = start at your location
let trip = null; // {from, to, fromName, toName} of the route on the map, null when there is none
const routeCorridor = L.layerGroup().addTo(map); // dashed outline of the slider's distance, under the line
const routeLine = L.layerGroup().addTo(map);
const alongMarkers = {}; // place id -> marker, so the list can open a place's popup
const alongLayer = placesLayer(8, (f, layer) => { alongMarkers[f.id] = layer; });

const featureLatLng = f => L.latLng(f.geometry.coordinates[1], f.geometry.coordinates[0]);

function routeMessage(text) {
    routeList.replaceChildren(Object.assign(document.createElement('div'), {className: 'px-3 py-2 text-muted', textContent: text}));
}

// The live GPS position if "Near me" is on, otherwise ask the browser once
function myLocation() {
    if (me) return Promise.resolve(me.getLatLng());
    return new Promise((resolve, reject) => {
        if (!('geolocation' in navigator)) return reject(new Error('no geolocation'));
        navigator.geolocation.getCurrentPosition(
            ({coords}) => resolve(L.latLng(coords.latitude, coords.longitude)), reject,
            {enableHighAccuracy: true, timeout: 15000, maximumAge: 30000});
    });
}

function startFrom(f) {
    map.closePopup();
    routeStart = {name: f.properties.name, latlng: featureLatLng(f)};
    showToast(`Start: ${f.properties.name}. Now tap your destination and choose Directions.`);
}

async function directionsTo(f) {
    map.closePopup();
    const to = featureLatLng(f);
    let from = routeStart?.latlng, fromName = routeStart?.name;
    if (!from) {
        showToast('Finding your location…');
        try {
            from = await myLocation();
        } catch {
            return showToast('Allow location access, or tap "Start here" on another place to route from there.');
        }
        fromName = 'Your location';
        toast.classList.add('d-none'); // hide "Finding your location…"
    }
    if (from.distanceTo(to) < 20) return showToast('You are already there. Pick a different destination.');
    trip = {from, to, fromName, toName: f.properties.name};
    routeLine.clearLayers(); // a new trip: draw its line once it arrives
    routeCorridor.clearLayers();
    routeList.replaceChildren();
    routeSummary.textContent = '';
    showRoute().catch(err => routeMessage(err.message));
}

async function showRoute() {
    routeTitle.textContent = `${trip.fromName} → ${trip.toName}`;
    routePanel.classList.remove('d-none');
    nearPanel.classList.add('d-none'); // same spot on screen; it comes back when the route is closed
    if (!routeList.querySelector('button')) routeMessage('Finding a walking route…');
    const t = trip;
    const params = new URLSearchParams({
        from_lat: t.from.lat.toFixed(5), from_lng: t.from.lng.toFixed(5),
        to_lat: t.to.lat.toFixed(5), to_lng: t.to.lng.toFixed(5), buffer: bufferRange.value,
    });
    const res = await fetch(`/api/places/route/?${params}`);
    if (!res.ok) throw new Error(res.status === 503 ? (await res.json()).detail : 'Could not get a route. Check your connection.');
    const {route, corridor, places} = await res.json();
    if (trip !== t) return; // closed or replaced while loading

    // The area searched for venues, dashed like the "Near me" range circle; redrawn when the slider changes
    routeCorridor.clearLayers().addLayer(L.geoJSON(corridor, {
        style: {color: MAGENTA, weight: 1.5, dashArray: '4 6', fillColor: MAGENTA, fillOpacity: 0.03}, interactive: false,
    }));

    const newRoute = !routeLine.getLayers().length;
    if (newRoute) {
        // Dotted pink line on a dark casing. Not interactive, so places under it stay clickable.
        const line = style => L.geoJSON(route, {style, interactive: false});
        routeLine.addLayer(line({color: '#141d24', weight: 9, opacity: 0.9}))
            .addLayer(line({color: PINK, weight: 5, dashArray: '1 9', lineCap: 'round'}));
    }
    map.removeLayer(viewLayer); // only the venues along the route are shown, the rest come back on close
    const {distance_m, duration_s} = route.properties;
    routeSummary.textContent = `${formatDistance(distance_m)} walk · ${Math.max(1, Math.round(duration_s / 60))} min`;

    alongLayer.clearLayers().addData(places);
    routeList.replaceChildren(...places.features.map(f => {
        const item = document.createElement('button');
        item.type = 'button';
        item.className = 'list-group-item list-group-item-action d-flex justify-content-between';
        item.append(f.properties.name, Object.assign(document.createElement('span'), {
            className: 'text-muted ms-2 text-nowrap',
            textContent: `after ${formatDistance(f.properties.along_m)} · ${formatDistance(f.properties.distance_m)} off`,
        }));
        item.addEventListener('click', () => alongMarkers[f.id].openPopup());
        return item;
    }));
    if (!places.features.length) routeMessage(`No venues within ${formatDistance(Number(bufferRange.value))} of the route. Widen the range.`);

    if (newRoute) {
        // Zoom to the route, clear of the panel (measured now that its list is filled): beside it on wide screens,
        // above it on phones
        const panel = routePanel.getBoundingClientRect(), wide = map.getSize().x > 700;
        map.fitBounds(routeLine.getLayers()[0].getBounds(), {
            paddingTopLeft: wide ? [panel.width + 40, 40] : [30, 70], // 70: below the search box
            paddingBottomRight: wide ? [40, 40] : [30, panel.height + 40],
        });
    }
}

function closeRoute() {
    trip = routeStart = null;
    routeLine.clearLayers();
    routeCorridor.clearLayers();
    alongLayer.clearLayers();
    routeList.replaceChildren();
    routeSummary.textContent = '';
    routePanel.classList.add('d-none');
    viewLayer.addTo(map);
    if (watchId !== null) nearPanel.classList.remove('d-none'); // give "Near me" its panel back
}
document.getElementById('routeClose').addEventListener('click', closeRoute);

// Range slider: the label follows while dragging, the list reloads on release (the route itself is cached server-side)
bufferRange.addEventListener('input', () => { bufferLabel.textContent = formatDistance(Number(bufferRange.value)); });
bufferRange.addEventListener('change', () => { if (trip) showRoute().catch(err => routeMessage(err.message)); });

// ---------- Logged-in users: add, edit and delete your own places ----------

// "+ Add" -> tap the map -> fill in the popup form -> POST /api/places/ (stored in PostGIS, shown to everyone).
// Your own places get Edit/Delete in their popup. The server checks you are logged in, that the place is yours,
// and that it lies inside County Dublin (ST_Contains with the neighbourhoods).
const addBtn = document.getElementById('addBtn'); // only on the page when logged in
let adding = false;

// Django rejects writes without the CSRF token; it's in the csrftoken cookie (set by the index view)
const csrfToken = () => document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1] ?? '';

async function sendPlace(method, url, body) {
    const res = await fetch(url, {
        method, headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrfToken()}, body: body && JSON.stringify(body),
    });
    if (res.ok) return res.status === 204 ? null : res.json();
    const errors = await res.json().catch(() => ({})); // DRF: {"field": ["message", ...]} or {"detail": "..."}
    throw new Error(Object.values(errors).flat().join(' ') || `Could not save (HTTP ${res.status})`);
}

function stopAdding() {
    adding = false;
    setRail(addBtn, false, 'Add');
    map.getContainer().style.cursor = '';
    map.off('click', onAddClick);
}

function onAddClick(e) {
    if (map.getZoom() < 16) { // too far out to place it precisely: zoom in on the tap first
        map.setView(e.latlng, 17);
        return showToast('Now tap the exact spot.');
    }
    stopAdding();
    placeForm(e.latlng);
}

// The add/edit form, in a popup at the place. `f` is the place being edited, or undefined for a new one.
function placeForm(latlng, f) {
    const form = document.createElement('form');
    form.style.minWidth = '220px';
    form.innerHTML = `
        <strong class="d-block mb-2"></strong>
        <input name="name" class="form-control form-control-sm mb-2" placeholder="Name" maxlength="120" required>
        <select name="category" class="form-select form-select-sm mb-2"></select>
        <textarea name="description" class="form-control form-control-sm mb-2" placeholder="Description (optional)" maxlength="500" rows="2"></textarea>
        <div class="text-danger small mb-2" role="alert"></div>
        <div class="d-flex gap-1"><button class="btn btn-sm btn-success">Save</button>
        <button type="button" class="btn btn-sm btn-outline-secondary">Cancel</button></div>`;
    form.querySelector('strong').textContent = f ? 'Edit place' : 'New place';
    form.elements.category.append(...Object.entries(CATEGORY_NAMES).map(([value, label]) => new Option(label, value)));
    // values set as properties, not in the HTML string, so names can't inject markup
    form.elements.name.value = f?.properties.name ?? '';
    form.elements.category.value = f?.properties.category ?? 'cafe';
    form.elements.description.value = f?.properties.description ?? '';
    form.querySelector('[type=button]').onclick = () => map.closePopup();
    form.onsubmit = async e => {
        e.preventDefault();
        const props = {name: form.elements.name.value.trim(), category: form.elements.category.value, description: form.elements.description.value.trim()};
        try {
            const saved = f
                ? await sendPlace('PATCH', `/api/places/${f.id}/`, {type: 'Feature', properties: props})
                : await sendPlace('POST', '/api/places/', {type: 'Feature', properties: props,
                    geometry: {type: 'Point', coordinates: [latlng.lng, latlng.lat]}});
            reloadView();
            L.popup().setLatLng(featureLatLng(saved)).setContent(popupHtml(saved)).openOn(map);
            showToast(f ? 'Place updated.' : `${saved.properties.name} added to the map.`);
        } catch (err) {
            form.querySelector('[role=alert]').textContent = err.message;
        }
    };
    L.popup({closeOnClick: false}).setLatLng(latlng).setContent(form).openOn(map);
    form.elements.name.focus();
}

async function deletePlace(f) {
    if (!confirm(`Delete "${f.properties.name}"?`)) return;
    try {
        await sendPlace('DELETE', `/api/places/${f.id}/`);
        map.closePopup();
        reloadView();
        showToast(`${f.properties.name} deleted.`);
    } catch (err) {
        showToast(err.message);
    }
}

addBtn?.addEventListener('click', () => {
    if (adding) return stopAdding(); // the button toggles to "Cancel"
    adding = true;
    setRail(addBtn, true, 'Cancel');
    map.getContainer().style.cursor = 'crosshair';
    map.closePopup();
    map.on('click', onAddClick);
    showToast('Tap the map where the place is.');
});
