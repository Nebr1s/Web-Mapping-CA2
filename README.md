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
8. **Popups:** each place shows its type, today's opening hours (e.g. "10am–8pm") and how far away it is.

## Features

- **Near me:** follows your location live and lists the places within a chosen distance (0.5–10 km).
- **Neighbourhood alerts (geofencing):** knows which of Dublin's 300 neighbourhoods you're in and tells you when you
  cross into a new one.
- **Directions with detours:** a walking route plus the places close to it, so you can stop on the way.
- **Search** by name, closest results first.
- **Density map:** neighbourhoods coloured by how many places they have per km².
- **Real data:** about 4,700 Dublin venues are downloaded from OpenStreetMap when the server starts. Today's opening
  hours come from the same data.
- **Accounts:** sign up, log in, and add, edit or delete your own places. The admin site is at `/admin/`.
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
| **Colour scheme** | Top of the `<style>` in `templates/places/index.html` (`--pink`, `--magenta`, `--slate`, `--slate-2`; the button roles are `--ui`, `--ui-press`, `--ui-on`). The same colours appear at the top of `app.js`; dot colours are in `COLOURS`, density colours in `SHADES` | — |
| **Dark map** | The `<filter id="slate">` in `index.html` recolours the map images | — |
| **Page layout** (search bar, side buttons, pop-up panels) | `templates/places/index.html` | `index` in `places/views.py` |
| **List of server addresses** (`/api/...`) | — | `places/urls.py` |
| **Places on the map** | `loadView()`; dots made in `placesLayer()`; popup text in `popupHtml()` | `PlaceViewSet` in `places/views.py` |
| **Near me** | The `nearBtn` click handler starts following your location; `onPosition()` moves your dot; `showNearest()` asks the server; `stopTracking()` | `PlaceViewSet.nearest` |
| **Neighbourhood alert** | `checkGeofence()`; `notify()` shows the message | `NeighbourhoodViewSet.at` |
| **Directions** | `directionsTo()` and `startFrom()` (popup buttons); `showRoute()` asks the server and draws the route and list; `closeRoute()` | `PlaceViewSet.route`; the route itself is fetched in `places/routing.py` |
| **Search** | `search()`; `goToPlace()` moves the map to the result | `PlaceViewSet.search` |
| **Density map** | `showDensity()`; colour groups in `quartileBreaks()`; key in `densityLegend()` | `NeighbourhoodViewSet.stats` |
| **Saving places** (add, edit, delete) | `onAddClick()` → `placeForm()` → `sendPlace()`; `deletePlace()` | `PlaceViewSet`: `perform_create()` records who added it, `IsOwnerOrReadOnly` stops others editing it, `validate_location()` in `places/serializers.py` checks it's in Dublin. The table is the `Place` model in `places/models.py` |
| **Opening hours** | shown by `popupHtml()` | `today_hours()` in `places/opening_hours.py` |
| **Downloading venues from OpenStreetMap** | — | `places/overpass.py`; start-up commands in `places/management/commands/` |
| **Login and sign-up** | `templates/registration/` | `signup` in `places/views.py` |
| **Offline and install** | PWA section of `app.js`; offline storage rules in `templates/sw.js`; app name and icon in `static/manifest.json` | — |
| **Android app** | `mobile/config.xml` (settings); `mobile/www/index.html` (asks for location, then opens the website) | — |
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
