# Dublin Spots (CA2)

A map app for finding food and drink in Dublin: cafés, pubs, restaurants and supermarkets. It shows places near you,
walking directions with places along the way, and how busy each neighbourhood is. You can also add your own places.

Built with Django and a PostGIS database (PostgreSQL with map features), a Leaflet map using OpenStreetMap, and Docker.
It runs online on a Microsoft Azure server. It also installs as an app (a "Progressive Web App") and as an Android app
(built with Cordova).

## Try it

1. **Website:** https://dublinspots-ca2.swedencentral.cloudapp.azure.com/
   Allow location when asked, then tap **Near me**. To add places, tap the account button (top right) → **Create account**.
2. **Android app:** download [`mobile/DublinSpots-1.0.1.apk`](mobile/DublinSpots-1.0.1.apk) on an Android phone and
   open it (allow "Install unknown apps" when asked).
3. **On your own computer:** see [Run it locally](#run-it-locally).

## Demo script

1. **Install:** tap the download button (top right, Chrome or Edge) to install it as an app. After one visit it also
   opens with no internet, and an **Offline** badge appears.
2. **Near me:** tap **Near me** and allow location. Your position is the pink dot, and a list shows the places within
   the distance on the slider, closest first. The list updates as you walk.
3. **Neighbourhood alert:** the badge at the top says which neighbourhood you're in. Walking into another one shows
   "You entered …" and a phone notification.
   To fake a move on a laptop: Chrome DevTools → More tools → Sensors → Location. Try Trinity College
   `53.3438, -6.2546`, then Phoenix Park `53.3559, -6.3298`.
4. **Directions:** tap a place → **Directions**. A walking route appears with a dashed band around it, and a list of
   places within that distance of the route, in the order you pass them ("after 600 m · 40 m off"). Move the slider to
   widen or narrow the band. **Start here** on one place, then **Directions** on another, routes between two places.
5. **Search:** type a name (e.g. "Brazen") in the search bar and pick a result.
6. **Density:** tap **Density** to colour the neighbourhoods by places per km². Tap one for its numbers.
7. **Add a place:** log in, tap **Add**, tap the map, fill in the form and **Save**. Only you can **Edit** or
   **Delete** your own places. Places outside County Dublin are refused.
8. **Popups:** each place shows its type and how far away it is, and today's opening hours when OpenStreetMap has
   them (about a third of venues). For example, search "The Perch" or "Coffee Angel": the popup shows a line like
   "🕒 Today: 8am–6pm". Places with no hours listed just leave that line out.
9. **Admin site:** open https://dublinspots-ca2.swedencentral.cloudapp.azure.com/admin/ (or
   http://localhost:8080/admin/ locally) and log in with the admin account from `.env` (accounts made with sign-up
   can't get in). Open **Places** to search, filter by category, and edit any place; the location is a map where you click to
   move the point. Saved changes show on the main map straight away. **Neighbourhoods** shows each area's outline,
   and **Users** lists the accounts people created.
10. **The app's own API (Django REST Framework):** the map gets all its data from these addresses, and you can open
    them in a browser to show the raw data:
    - Places within 500 m of Trinity College, closest first:
      https://dublinspots-ca2.swedencentral.cloudapp.azure.com/api/places/nearest/?lat=53.3438&lng=-6.2546&radius=500&limit=5
    - Search by name: https://dublinspots-ca2.swedencentral.cloudapp.azure.com/api/places/search/?q=perch&lat=53.3438&lng=-6.2546
    - Which neighbourhood a point is in: https://dublinspots-ca2.swedencentral.cloudapp.azure.com/api/neighbourhoods/at/?lat=53.3438&lng=-6.2546
    - All the addresses: https://dublinspots-ca2.swedencentral.cloudapp.azure.com/api/
11. **Outside services the app uses:** all are free OpenStreetMap services, and none needs a key.
    - **Overpass** (`overpass-api.de`) supplies the venues: every café, pub, restaurant and supermarket in Dublin. Code:
      `places/overpass.py`.
    - **OpenStreetMap routing** (`routing.openstreetmap.de`) supplies the walking routes for Directions. Code:
      `places/routing.py`.
    - **OpenStreetMap map images** (`tile.openstreetmap.org`) are the map itself. Code: `L.tileLayer(...)` near the
      top of `static/app.js`.

## Features

- **Near me:** follows your location live and lists the places within a chosen distance (0.5–10 km).
- **Neighbourhood alerts (geofencing):** knows which of Dublin's 300 neighbourhoods you're in and tells you when you
  cross into a new one.
- **Directions with detours:** a walking route plus the places close to it, so you can stop on the way.
- **Search** by name, closest results first.
- **Density map:** neighbourhoods coloured by how many places they have per km².
- **Real data:** about 4,700 Dublin venues are downloaded from OpenStreetMap when the server starts. Today's opening
  hours come from the same data.
- **Accounts:** sign up, log in, and add, edit or delete your own places. The admin site is at https://dublinspots-ca2.swedencentral.cloudapp.azure.com/admin/.
- **Works offline and installs as an app**, on the web and on Android.
- **Colour scheme:** slate map `#2a3843`; pink buttons `#ff096c`, which turn magenta `#f2088a` while pressed and
  lighter slate `#4f6172` while switched on.

## How the map questions are answered (database)

All the map questions are answered inside the PostGIS database, so the browser only gets back the answer:

| Feature | What the database does |
|---|---|
| Near me | finds places within a distance of you and sorts them by distance (`ST_DWithin`, `ST_Distance`) |
| Neighbourhood alert | finds the neighbourhood shape that contains your position (`ST_Contains`) |
| Directions | finds places within a distance of the route line, and how far along the route each one is (`ST_DWithin`, `ST_LineLocatePoint`) |
| Density | counts the places inside each neighbourhood and works out its area in km² (`ST_CoveredBy`, `ST_Area`) |
| Places on screen | loads only the places inside the visible part of the map (bounding box) |
| Adding a place | refuses points outside County Dublin (`ST_Contains`) |

The walking route itself comes from the free OpenStreetMap routing service at `routing.openstreetmap.de`. The venues
come from OpenStreetMap's Overpass service.

## Where to find things in the code

Most of the browser code is in `static/app.js`, split into sections marked `// ---------- name ----------`. Search the
file for a function name to jump to it. Each feature follows the same pattern: a function in `app.js` asks the server
for data, and a function in `places/views.py` answers it.

| What | Browser side | Server side |
|---|---|---|
| **Database: PostgreSQL with PostGIS** | — | The `db` service in `docker-compose.yml` (the `postgis/postgis` image); connected in `DATABASES` in `config/settings.py` (the PostGIS engine); tables in `places/models.py` (points for places, shapes for neighbourhoods) |
| **Middle tier: Django with Django REST Framework** | — | Django settings in `config/settings.py`. Django REST Framework is switched on there (`rest_framework` in `INSTALLED_APPS`, defaults in `REST_FRAMEWORK`). It's used in `places/views.py` (the `PlaceViewSet` and `NeighbourhoodViewSet` classes answer the app), `places/serializers.py` (turns places into map data, checks what's sent in) and `places/urls.py` (makes the `/api/...` addresses) |
| **Companion Django admin website** | Log in at https://dublinspots-ca2.swedencentral.cloudapp.azure.com/admin/ | `places/admin.py`: places and neighbourhoods, shown on a map for editing |
| **Front end: installable web app (PWA)** | `static/manifest.json` (name, icon, colours), `templates/sw.js` (offline storage), PWA section of `app.js` (install button, offline badge) | — |
| **Working with no internet (offline caching)** | `templates/sw.js`, the service worker, registered near the top of `app.js` (`navigator.serviceWorker.register`). When it installs it saves the app's own files (`SHELL_FILES`: the page, `app.js`, the icon, and Leaflet and Bootstrap from their CDNs) in the browser's Cache Storage. After that, every request goes through its `fetch` handler, which picks one of two ways per request: **network first** (`networkFirst()`) for the page and `/api/...` data, so you get fresh data online and the last saved copy offline (the newest 200 data answers are kept); **cache first** (`cacheFirst()`) for the app files and OpenStreetMap map images, which rarely change (the newest 500 map images are kept, so areas you've already looked at still show). Sending things (POST, log in, admin) is never cached. `VERSION` at the top of `sw.js` is bumped on each update, and old caches are then deleted. The **Offline** badge in `app.js` (`updateOnline()`) shows when there's no connection. In the Android app, `mobile/www/offline.html` is shown only if the very first launch has no internet; after that the service worker takes over | Served at `/sw.js` (not `/static/`) so it covers the whole site; the server side has its own caching: Overpass areas are kept in PostGIS for 7 days (`places/overpass.py`) and walking routes for an hour (`places/routing.py`) |
| **Front end: Android app in Cordova** | `mobile/config.xml` (settings); `mobile/www/index.html` (asks for location, then opens the website); `mobile/DublinSpots-1.0.1.apk` (the built app) | — |
| **Mapping: Leaflet with OpenStreetMap** | Leaflet is loaded at the top and bottom of `templates/places/index.html`; the map is created at the top of `app.js` (`L.map(...)`, and the OpenStreetMap map images with `L.tileLayer(...)`) | — |
| **Layout: Bootstrap** | Loaded at the top of `templates/places/index.html`; its classes (`btn`, `card`, `list-group`, `form-control`) are used in the page and in `app.js` | — |
| **Client-side framework (Angular, React, …)** | **None.** The browser code is plain JavaScript (`static/app.js`), with no build step. Leaflet draws the map and Bootstrap does the styling | — |
| **Colour scheme** | Top of the `<style>` in `templates/places/index.html` (`--pink`, `--magenta`, `--slate`, `--slate-2`; the button roles are `--ui`, `--ui-press`, `--ui-on`). The same colours appear at the top of `app.js`; dot colours are in `COLOURS`, density colours in `SHADES` | — |
| **Dark map** | The `<filter id="slate">` in `index.html` recolours the map images | — |
| **Page layout** (search bar, side buttons, pop-up panels) | `templates/places/index.html` | `index` in `places/views.py` |
| **List of server addresses** (`/api/...`) | — | `places/urls.py` |
| **Places on the map** | `loadView()`; dots made in `placesLayer()`; popup text in `popupHtml()` | `PlaceViewSet` in `places/views.py` |
| **Near me** | The `nearBtn` click handler starts following your location; `onPosition()` moves your dot; `showNearest()` asks the server; `stopTracking()` | `PlaceViewSet.nearest` |
| **Neighbourhood alert** | While "Near me" is on, `onPosition()` calls `checkGeofence()` each time you move more than `GEOFENCE_M` (30 m). `checkGeofence()` sends your position to `/api/neighbourhoods/at/`, outlines the neighbourhood you're in and shows its name in the badge; if it changed since last time, `notify()` shows a message in the app and a phone notification (through the service worker) | `NeighbourhoodViewSet.at` in `places/views.py` finds the neighbourhood shape that contains your point (`ST_Contains`, using the spatial index), or answers 404 outside County Dublin. The shapes are County Dublin's electoral divisions, downloaded from OpenStreetMap by `load_neighbourhoods` in `places/management/commands/`. Tested by `GeofenceTests` and `LoadNeighbourhoodsTests` in `places/tests.py` |
| **Directions** | `directionsTo()` (popup's Directions button) starts from your GPS position (`myLocation()`), or from a place picked with `startFrom()` ("Start here"). `showRoute()` sends both points and the slider distance to `/api/places/route/`, then draws the route line, the dashed search area around it and the list of venues on the way; moving the slider (`bufferRange`) calls it again. `closeRoute()` clears it all | `PlaceViewSet.route` in `places/views.py`: `walking_route()` in `places/routing.py` gets the walking route from OSRM (Open Source Routing Machine: open-source software that finds the shortest path along OpenStreetMap's streets and footpaths) on `routing.openstreetmap.de` (free, no key) and remembers it for an hour. PostGIS then finds the places within the slider distance of the route (`ST_DWithin`), how far off it each one is (`ST_Distance`) and how far along it (`ST_LineLocatePoint`), sorted in the order you pass them. The dashed search area is the route buffered in metres (EPSG:2157). Tested by `RouteTests` in `places/tests.py` |
| **Search** | `search()`; `goToPlace()` moves the map to the result | `PlaceViewSet.search` |
| **Density map** | All in the density section of `static/app.js`. The **Density** button (`densityBtn` click handler) turns it on and off, and zooms out to level 12 if you're closer than 13 so you can compare neighbourhoods. `showDensity()` fetches `/api/neighbourhoods/stats/` and draws each neighbourhood with `L.geoJSON` as a filled shape (60% opacity, thin grey border), placed underneath the place dots so those stay clickable. How it's shown: densities are rounded to whole places per km² (`perKm2()`, anything above 0 counts as at least 1); `quartileBreaks()` splits the non-zero densities into up to 4 colour groups at the quartiles, so the colours spread evenly whatever the data; `shade()` picks each area's colour from `SHADES` (slate-purple → hot pink, the busier the pinker), and areas with 0 places get the background grey (`SLATE_2`). Tapping an area opens `densityPopup()`: name, number of places, area in km² and places / km². `densityLegend()` adds a key in the bottom-right corner ("Places / km²", with rows like `0`, `1–2`, `3–5`, `6+` made by `legendLabels()`). If loading fails, a message pops up ("Could not load the density map.") and the button turns off | `NeighbourhoodViewSet.stats` in `places/views.py` does it all in one PostGIS query: counts the places inside each neighbourhood (`ST_CoveredBy`), works out its area in m² (`ST_Area` after converting to Irish Transverse Mercator, EPSG:2157) and simplifies the outline to ~10 m. `NeighbourhoodStatsSerializer` in `places/serializers.py` turns the area into km² (`get_area_km2()`) and divides the count by it to get places per km² (`get_density()`, sent as the `density` field, 0 if the area is 0). The neighbourhood shapes are County Dublin's electoral divisions, downloaded from OpenStreetMap by `load_neighbourhoods` in `places/management/commands/`. Tested by `DensityStatsTests` in `places/tests.py` |
| **Saving places** (add, edit, delete) | `onAddClick()` → `placeForm()` → `sendPlace()`; `deletePlace()` | `PlaceViewSet`: `perform_create()` records who added it, `IsOwnerOrReadOnly` stops others editing it, `validate_location()` in `places/serializers.py` checks it's in Dublin. The table is the `Place` model in `places/models.py` |
| **Opening hours** | shown by `popupHtml()` | `today_hours()` in `places/opening_hours.py` |
| **Where the places come from** (OpenStreetMap's Overpass service: free, no key needed) | — | `places/overpass.py`: the service addresses are in `URLS` (`overpass-api.de`, with `overpass.private.coffee` as a backup); `places_query()` writes the request ("every café, pub, restaurant and supermarket within this distance"); `TAG_CATEGORIES` decides which OpenStreetMap types count as which category; `post()` sends it and tries the backup if the first server fails; `fetch_places()` saves the results in the database. `load_venues` in `places/management/commands/` downloads all of County Dublin when the server starts |
| **Where the walking routes come from** (OpenStreetMap's routing service: free, no key needed) | — | `places/routing.py`: the address is in `URL` (`routing.openstreetmap.de`); `walking_route()` asks for the route and remembers it for an hour |
| **Login and sign-up** | `templates/registration/` | `signup` in `places/views.py` |
| **What you can do logged in / logged out** | Logged out, you can look at the map, search, use Near me, Density and Directions, but can't add or change places. The page only shows what you're allowed to use: `templates/places/index.html` shows the **Add** button only when `user.is_authenticated`, and the account menu shows Log in / Create account or Log out. `USER` at the top of `app.js` holds your username, and `popupHtml()` shows **Edit** / **Delete** only on places you added (`added_by === USER`). Hiding the buttons is only for convenience; the server is what actually enforces the rules | The rules are in three places. **1.** `REST_FRAMEWORK` in `config/settings.py` (line 103) sets `IsAuthenticatedOrReadOnly` as the default for the whole API: anyone can read, only logged-in users can write. It applies to any view that doesn't set its own. **2.** `PlaceViewSet` in `places/views.py` (line 78) sets its own `permission_classes = [IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]`. This replaces the default rather than adding to it, which is why `IsAuthenticatedOrReadOnly` is listed again. `IsOwnerOrReadOnly` (defined in `places/views.py`, line 55) means only the user who added a place can edit or delete it (seed and OpenStreetMap places have no owner, so nobody can change them through the app). `perform_create()` records you as the owner. **3.** `NeighbourhoodViewSet` in `places/views.py` (line 148) is a `ReadOnlyModelViewSet`, so it has no add, edit or delete addresses at all; that, not the setting, is what makes neighbourhoods read-only for everyone. The admin site (`/admin/`) is only for staff accounts (the admin from `.env`); accounts made with sign-up can't get in, and admins can edit any place there |
| **Tests** | — | `places/tests.py` |

## Project structure

```text
CA2/
├── config/              Django settings and top-level web addresses
├── places/              The app
│   ├── models.py        Database tables: Place, Neighbourhood, FetchedArea (areas already downloaded)
│   ├── views.py         Server functions that answer the app (near me, search, route, density, ...)
│   ├── serializers.py   Turns places into map data and checks incoming values
│   ├── urls.py          Server addresses
│   ├── overpass.py      Downloads venues from OpenStreetMap
│   ├── routing.py       Gets walking routes
│   ├── opening_hours.py Works out today's opening hours
│   ├── tests.py         Automated tests
│   └── management/commands/   Start-up downloads of neighbourhoods and venues
├── templates/
│   ├── places/index.html      The main page and its colour scheme
│   ├── registration/          Login and sign-up pages
│   └── sw.js                  Offline storage (service worker)
├── static/
│   ├── app.js           All the browser code
│   ├── manifest.json    App name, icon and colours for installing
│   └── icons/
├── mobile/              Android app (Cordova), including the ready-built .apk
├── nginx/               Web server settings (local and online)
├── docker-compose.yml        Starts the database, Django, web server and pgAdmin
└── docker-compose.prod.yml   Extra settings for the online server (https, certificates)
```

## Run it locally

Needs Docker Desktop.

```bash
cp .env.example .env        # then change the passwords and secret key
docker compose up -d --build
```

- App: http://localhost:8080 (log in with the username and password set in `.env`, `demo` by default)
- Admin site: http://localhost:8080/admin/
- pgAdmin (database viewer): http://localhost:5051 (server `db`, port `5432`, login from `.env`)

The first start downloads the neighbourhoods and venues in the background (one to two minutes). If OpenStreetMap was
busy, run them again:

```bash
docker compose exec web python manage.py load_neighbourhoods
docker compose exec web python manage.py load_venues
```

Tests: `docker compose exec web python manage.py test`. Stop: `docker compose down` (add `-v` to delete the data).

## Online server (Azure)

The same Docker setup runs on an Ubuntu virtual machine on Azure (free student credit, Sweden Central).
`docker-compose.prod.yml` adds https with a free Let's Encrypt certificate, which renews itself. Location and offline
features only work over https.

**Update the live site** after pushing to GitHub:

```bash
ssh -i ~/.ssh/dublin-spots-ca2_key.pem azureuser@dublinspots-ca2.swedencentral.cloudapp.azure.com
cd ~/Web-Mapping-CA2 && git pull && docker compose up -d --build
```

Then reload the page twice, so the browser picks up the new version.

<details>
<summary>Setting up a new server from scratch</summary>

1. In the Azure portal create a virtual machine: Ubuntu Server 24.04, size Standard_B2als_v2 (or B2s), SSH key login,
   ports 22, 80 and 443 open. Give it a DNS name on its overview page (e.g. `dublinspots-ca2`).
2. On the server:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && exit          # log in again afterwards
git clone https://github.com/Nebr1s/Web-Mapping-CA2.git && cd Web-Mapping-CA2
cp .env.example .env
nano .env   # new passwords and secret key, DJANGO_ALLOWED_HOSTS=<domain>,
            # and un-comment COMPOSE_FILE=... and DOMAIN=<domain>
docker compose run --rm -p 80:80 --entrypoint certbot certbot certonly --standalone \
    -d <domain> -m <email> --agree-tos --no-eff-email
docker compose up -d --build
```

Student accounts only allow some regions; Sweden Central works. Stop the virtual machine in the portal when it isn't
needed, to save credit.
</details>

## Android app

`mobile/` is a Cordova project. The app opens a small start page inside the app, which asks Android for location
permission and then opens the live website. The app and the website therefore run the same code. Links to other sites
open in the phone's browser, and a "Try again" page shows if there's no internet.

Rebuild it (needs Node.js, Java 17+ and the Android SDK):

```powershell
cd mobile
npm install
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
npx cordova build android    # -> platforms/android/app/build/outputs/apk/debug/app-debug.apk
```

Raise `version` in `mobile/config.xml` for each new build. If a Samsung phone gets stuck on "Installing", uninstall the
old app, restart the phone and try again.

## Known limitations

- The free OpenStreetMap services are sometimes busy. Dublin's venues are stored in advance, so this only affects
  Directions (a message shows) and areas outside Dublin.
- Opening hours come from OpenStreetMap volunteers, so some are missing or out of date. Public holidays are ignored.
- The density map reflects how well an area is mapped on OpenStreetMap, as well as how many venues it has.
- Neighbourhoods cover County Dublin only.
