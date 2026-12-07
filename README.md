# Dublin Spots – Location-Based Services PWA (CA2)

A location-based services app for finding food & drink in Dublin (cafés, pubs, restaurants and supermarkets): a Leaflet map backed by Django, Django REST Framework and PostGIS, delivered as an installable Progressive Web App and deployed to the cloud with Docker.

## Try it

There are three ways to use the app; the first two need nothing installed on your computer.

1. **Open the website:** **https://dublinspots-ca2.swedencentral.cloudapp.azure.com/**
   - It works in any modern browser, on a phone or a computer. It's hosted on an Azure VM (Sweden Central) with HTTPS,
     which the location and offline features need.
   - Allow location access when asked, then tap **Near me**.
   - To add your own places, tap the account button (top right), then **Create account**.
   - To install it as an app, tap the download button (top right) in Chrome or Edge, or use *Add to Home screen* on a
     phone.
2. **Android app:** download [`mobile/DublinSpots-1.0.1.apk`](mobile/DublinSpots-1.0.1.apk) to an Android phone and
   open it. Allow *Install unknown apps* for your file manager when asked. The app is a Cordova wrapper around the same
   website, so it needs an internet connection the first time it opens. See [Android app (Cordova)](#android-app-cordova).
3. **Run it locally with Docker:** see [Setup (local Docker deployment)](#setup-local-docker-deployment). This gives
   you your own copy at http://localhost:8080, with the admin site and pgAdmin.

CA2 reuses the CA1 project set-up (Docker stack, Django, login, security settings). The CA1 sample data and features were removed so CA2 starts from a clean base.

## CA2 plan

1. [x] PWA: web app manifest, icons, service worker (offline app shell, cached API data)
2. [x] GPS: "Near me" nearest-places query from the device position, live location marker
3. [x] Geofencing: tell the user which neighbourhood they are in, notify on entering a new one (PostGIS `ST_Contains`)
4. [x] External data: OpenStreetMap Overpass API points of interest, proxied and cached by Django
5. [x] Spatial analytics: neighbourhood choropleth (place count / density per km²)
6. [x] Cloud deployment of the Docker stack with HTTPS (needed for service workers and GPS)
7. [x] Optional: Cordova Android build (APK) of the cloud site
8. [ ] Tests, README, screenshots, demo script

## Features

- Full-screen Leaflet/OpenStreetMap map in a dark colour scheme: the map is slate `#2a3843`; controls (search bar, buttons) are pink `#ff096c`, turn magenta `#f2088a` while pressed or hovered, and lighter slate `#4f6172` while switched on (e.g. Near me tracking, Density shown); panels stay slate. The OSM tiles are recoloured in the browser with an SVG colour-matrix filter (light land becomes the slate, labels turn light), so the data is still OpenStreetMap's. Floating controls: a search pill at the top, a tool rail on the left (Near me, Density, Add), an account button top right. Results and directions open as bottom sheets on phones and as a floating card on wide screens
- **Near me (GPS)**: the browser's Geolocation API tracks the device live (position marker + accuracy circle) and PostGIS returns the places within a range you set with a slider (0.5–10 km, drawn as a dashed circle), closest first, with distances. The list refreshes automatically after you move 100 m
- **Real venues from OpenStreetMap**: on start-up Django imports every named café, pub/bar, restaurant/fast-food place and supermarket in County Dublin (about 4,700) from the Overpass API into PostGIS, so searches never wait on Overpass. A "Near me" search outside that area fetches it live, and the result is cached for 7 days. If Overpass is down, the app keeps working with what is already stored
- 8 hand-written Dublin venues with descriptions, seeded so the app works before any import
- **Geofencing**: while tracking, a badge shows which of Dublin's 300 neighbourhoods (electoral divisions) you are in and outlines it on the map. Crossing into another one shows "You entered …" plus a system notification (PostGIS `ST_Contains`)
- **Directions + detours**: every place's popup has **Directions** (a walking route from your location) and **Start here** (route from that place instead). The route is drawn on the map with a dashed corridor showing the search distance (like the "Near me" circle), and a panel lists the venues within that distance (25–500 m) in the order you pass them, e.g. "after 600 m · 40 m off", for detours on the way. PostGIS finds them with `ST_DWithin` on the route line and orders them with `ST_LineLocatePoint`
- **Search by name**: a search box suggests matching places as you type, closest to the map view first (PostGIS distance sort). Pick one to fly there and open its popup
- **Density map (spatial analytics)**: the **Density** button colours all 300 neighbourhoods by places per km² (a choropleth with a legend, classes are quartiles). Click a neighbourhood for its place count, area and density. PostGIS computes all of it in one query
- **Opening hours**: place popups show today's hours (e.g. "Today: 10am–8pm" or "Closed today"), worked out in Dublin time from OpenStreetMap's `opening_hours` tag (about 30% of venues have it; 97% of those are readable)
- **Colour key** for the dots (café, pub, restaurant, supermarket), shown at street-level zoom
- Places in view (zoom 14+) are loaded with a bounding-box query as you pan, drawn on a canvas so hundreds stay smooth
- **Companion admin site**: add/edit places and browse neighbourhoods on a map widget at `/admin/`
- **Installable PWA**: web app manifest, app icons and an install button (download icon, top right)
- **Works offline**: a service worker caches the app shell, API responses and the map tiles you have viewed, and an offline badge is shown when the connection drops
- **Accounts + add your own places**: create an account (sign-up page) or log in, then **+ Add** and tap the map to add a place (name, category, description). It's stored in PostGIS and shown to everyone. Your own places get **Edit** / **Delete**; nobody else can change them. New places must be inside County Dublin (checked with PostGIS `ST_Contains`)
- Fully containerised: Django + Gunicorn, PostGIS, pgAdmin 4 and Nginx reverse proxy on an isolated Docker network

## Technology stack

| Layer | Technology |
|---|---|
| Database | PostgreSQL 16 + PostGIS 3.4 (`postgis/postgis:16-3.4`), pgAdmin 4 |
| Middle tier | Django 5, GeoDjango, Django REST Framework, djangorestframework-gis, Gunicorn |
| Front end | Bootstrap 5.3 (CSS), Leaflet 1.9.4, OpenStreetMap tiles, plain JavaScript, service worker (PWA) |
| Deployment | Docker Compose, Nginx 1.27 |

## Setup (local Docker deployment)

Requires Docker Desktop.

```bash
cp .env.example .env        # then change the passwords and secret key
docker compose up -d --build
```

| Service | URL |
|---|---|
| App | http://localhost:8080 |
| Django admin | http://localhost:8080/admin/ |
| pgAdmin | http://localhost:5051 (add server: host `db`, port `5432`, user/password from `.env`) |

On start the `web` container automatically runs migrations, collects static files and creates the superuser from `.env`. The first start also downloads Dublin's neighbourhood boundaries and all Dublin venues from OpenStreetMap in the background (one to two minutes). Venues are reloaded on a restart once they are more than 7 days old. If Overpass was down at the time, run them by hand:

```bash
docker compose exec web python manage.py load_neighbourhoods          # add --force to reload
docker compose exec web python manage.py load_venues                  # add --force to reload
```

**Test credentials:** the username and password in `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_PASSWORD` in `.env` (`demo` by default).

Run the tests:

```bash
docker compose exec web python manage.py test
```

Stop with `docker compose down`. Data is kept in the `db_data` volume, so it survives restarts. Use `docker compose down -v` to wipe it.

## Cloud deployment (Azure VM, HTTPS)

The same Docker stack runs on an Ubuntu virtual machine on Microsoft Azure (free with Azure for Students).
`docker-compose.prod.yml` is layered on top of `docker-compose.yml` and changes only what the cloud needs:

- Nginx serves **HTTPS** on 443 and redirects port 80 to it (`nginx/prod.conf.template`). Browsers only allow GPS,
  service workers and installing the PWA over HTTPS. 80 and 443 are the only public ports.
- A `certbot` container renews the free Let's Encrypt certificate automatically. Nginx reloads every 6 h to pick it up.
- Django marks its cookies Secure. pgAdmin is bound to the server's localhost (use an SSH tunnel, see below).
- Every service restarts by itself after a reboot.

### 1. Create the server (Azure portal)

1. Activate Azure for Students at https://azure.microsoft.com/free/students with your TU Dublin account.
2. In https://portal.azure.com: **Create a resource > Virtual machine**:
   - Resource group: new, `dublin-spots`. Name: `dublin-spots`. Region: any allowed one in Europe (e.g. North Europe).
   - Image: **Ubuntu Server 24.04 LTS - x64**. Size: **Standard_B2s** (2 vCPU, 4 GB RAM; 1 GB sizes are too small
     for PostGIS + GDAL).
   - Authentication: **SSH public key**, username `azureuser`, generate a new key pair (download the `.pem` file when asked).
   - Inbound ports: **SSH (22), HTTP (80), HTTPS (443)**.
   - **Review + create > Create**.
3. Open the new VM. Next to **DNS name** click **Not configured**, enter a label such as `dublinspots`, and **Save**.
   The app's address is then `dublinspots.<region>.cloudapp.azure.com` (shown on the VM's overview page).
   If the portal won't save it, use Cloud Shell (`>_` in the top bar, Bash). Select the student subscription first,
   because Cloud Shell may default to another one:
   ```bash
   az account set --subscription "Azure for Students"
   az network public-ip list -o table          # name and resource group of the VM's IP
   az network public-ip update -g <group> -n <ip-name> --dns-name dublinspots --query dnsSettings.fqdn -o tsv
   ```
   Student subscriptions only allow some regions (an error says "disallowed by Azure"). Sweden Central works.

### 2. Install and start (over SSH)

```bash
# from your computer (Windows: move the .pem into C:\Users\<you>\.ssh first)
ssh -i ~/.ssh/dublin-spots_key.pem azureuser@<your-domain>

# on the server: Docker, then log out and in again so the docker group applies
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER && exit

ssh -i ~/.ssh/dublin-spots_key.pem azureuser@<your-domain>
git clone https://github.com/Nebr1s/Web-Mapping-CA2.git && cd Web-Mapping-CA2
cp .env.example .env
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # use as DJANGO_SECRET_KEY
nano .env   # new passwords + secret key, DJANGO_ALLOWED_HOSTS=<your-domain>,
            # and un-comment COMPOSE_FILE=... and DOMAIN=<your-domain>

# first certificate (once): certbot answers Let's Encrypt's check on port 80 itself
docker compose run --rm -p 80:80 --entrypoint certbot certbot certonly --standalone \
    -d <your-domain> -m <your-email> --agree-tos --no-eff-email

docker compose up -d --build
docker compose logs -f web    # wait for "Loaded ... venues" (Ctrl+C to stop watching)
```

Open `https://<your-domain>`. To deploy a new version: `git pull && docker compose up -d --build`.

pgAdmin: `ssh -i ~/.ssh/dublin-spots_key.pem -L 5051:localhost:5051 azureuser@<your-domain>`, then open
http://localhost:5051 on your computer.

### If Overpass is down when the server first starts

The neighbourhoods and venues come from Overpass on first start. If it fails (`docker compose logs web` shows
`CommandError`), either run `docker compose exec web python manage.py load_neighbourhoods` / `load_venues` again
later, or copy the data from your local stack:

```bash
# on your computer, in the project folder (local stack running)
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only -t places_place -t places_neighbourhood -t places_fetchedarea' > places.sql
scp -i ~/.ssh/dublin-spots_key.pem places.sql azureuser@<your-domain>:Web-Mapping-CA2/

# on the server
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "TRUNCATE places_place, places_neighbourhood, places_fetchedarea"'
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < places.sql
```

**Cost:** a B2s VM uses about $1 of student credit per day. Stop it in the portal when it isn't needed (a stopped VM
is not charged for compute; the data and DNS name are kept).

## Android app (Cordova)

`mobile/` is an [Apache Cordova](https://cordova.apache.org/) project that wraps the deployed site as a hybrid Android
app. The app is a native shell around Android's WebView. A small start page bundled in the APK
(`mobile/www/index.html`) opens `https://dublinspots-ca2.swedencentral.cloudapp.azure.com/` in the WebView. The app and the
website therefore run the same code. Login, the CSRF cookie and the API calls all work unchanged because they stay on the
same origin, and the service worker caches the app for offline use inside the WebView too.

- **Location:** `cordova-plugin-geolocation` adds Android's location permissions to the APK. On start-up, the start page
  calls the plugin, which shows Android's "Allow Dublin Spots to access this device's location?" prompt; then it opens
  the site. This has to happen on a page inside the app: the site, loaded over https, can't call Cordova plugins, and
  Cordova's WebView doesn't ask Android for the permission by itself, so without the start page "Near me" got no position.
- **Navigation:** only the Dublin Spots site may load inside the app (`<allow-navigation>`). Other links, such as the
  OpenStreetMap credits, open in the phone's browser (`<allow-intent>`).
- **No connection on first launch:** the bundled `mobile/www/offline.html` (`ErrorUrl`) shows a "Try again" page instead
  of Android's error page.
- **App look:** the icon is the PWA icon, and the splash screen and status bar use the map's slate colour.

Build (needs Node.js, JDK 17+, the Android SDK with platform 36, and Gradle):

```powershell
cd mobile
npm install                      # Cordova CLI and the geolocation plugin, from package.json
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
npx cordova prepare android      # creates platforms/ and plugins/ (git-ignored) from config.xml and package.json
npx cordova build android        # -> platforms/android/app/build/outputs/apk/debug/app-debug.apk
```

The ready-built APK is in the repo as `mobile/DublinSpots-1.0.1.apk` (a copy of `app-debug.apk`). Bump `version` in
`config.xml` for each new build you hand out.

Install on a phone: copy the APK to the phone and open it, allowing "Install unknown apps" for the file manager. Or,
with USB debugging on, run `npx cordova run android` from the same folder. The APK is a debug build signed with the
Android SDK's debug key, which is fine for sideloading but not for the Play Store.

If the installer keeps showing "Installing" (seen on a Samsung when installing over an older copy), uninstall the old
app, restart the phone and open the APK again.

## User guide

1. Open http://localhost:8080 in Chrome or Edge.
2. Click the **download icon** under the account button (or the install icon in the address bar) to install it as an app.
3. Once the page has loaded once, it still opens without a connection; an **Offline** badge appears.
4. Click **Near me** and allow location (and notification) access. A lime dot marks you, and a sheet lists the places within the range set by the slider. Click one to open its popup on the map. The first search in a new area can take a few seconds while it is fetched from OpenStreetMap.
5. The badge at the top shows your neighbourhood. Walk (or fake a move) into another one and you get a "You entered …" message and notification. Click **Stop** or × to stop tracking.
   To fake a location, use Chrome DevTools > More tools > Sensors > Location (e.g. Trinity College `53.3438, -6.2546`, then Phoenix Park `53.3559, -6.3298`, two different neighbourhoods).
6. Tap a place and choose **Directions** for a walking route from you (or **Start here** first, then Directions on another place). Move the slider to see venues closer to or further from the route; tap one to open it.
7. Type a name (e.g. "Brazen") in the search bar at the top and pick a result, or press Enter for the first one.
8. Click **Density** to colour the neighbourhoods by places per km²; click again to hide it.
9. Tap the **account button** (top right) to **Log in** or **Create account**. Tap **Add** in the left rail, tap the map (it zooms in first if you are far out), fill in the form and **Save**. Open your place to **Edit** or **Delete** it. The test account can also open `/admin/`.

## REST API

| Endpoint | Description |
|---|---|
| `GET /api/places/?in_bbox=minLng,minLat,maxLng,maxLat` | Places as a GeoJSON FeatureCollection, optionally only those in a bounding box |
| `POST /api/places/` | Add a place (logged in; GeoJSON Feature with a Point and `name`, `category`, `description`). 400 if outside County Dublin |
| `PATCH` / `DELETE /api/places/<id>/` | Edit or delete a place you added (403 for anyone else's, and for seed/OpenStreetMap places) |
| `GET /api/places/<id>/` | One place (GeoJSON Feature) |
| `GET /api/places/search/?q=&lat=&lng=` | Up to 10 places whose name contains `q` (at least 2 characters, case-insensitive), closest to `lat`/`lng` first, each with `distance_m` |
| `GET /api/places/route/?from_lat=&from_lng=&to_lat=&to_lng=&buffer=150` | Walking route (GeoJSON line with `distance_m`, `duration_s`) its `corridor` (the line buffered by `buffer` m, drawn dashed), and up to 100 places within `buffer` m of it (10–1000), in route order, each with `along_m` and `distance_m` (off the route). 503 if the routing service is down |
| `GET /api/places/nearest/?lat=&lng=&radius=2000&limit=5` | Imports the circle from OpenStreetMap if not cached, then returns places within `radius` metres (max 50 000, `limit` max 50), closest first, each with `distance_m` |
| `GET /api/neighbourhoods/` | All neighbourhoods (GeoJSON polygons) |
| `GET /api/neighbourhoods/at/?lat=&lng=` | The neighbourhood containing the point, 404 outside County Dublin |
| `GET /api/neighbourhoods/stats/` | All neighbourhoods (simplified outlines) with `place_count`, `area_km2` and `density` (places per km²) |

Bad parameters return 400 with the field errors. Writes need a login (Django session + CSRF token); everything else is read-only.

Spatial queries, all through GeoDjango (no raw SQL) and all using GiST spatial indexes:

- nearest: `dwithin` + `Distance` become PostGIS `ST_DWithin` and `ST_Distance`. `Place.location` is a `geography` column, so both work in metres.
- geofence: `boundary__contains` becomes `ST_Contains(boundary, point)`.
- map view: `in_bbox` becomes the `&&` bounding-box operator.
- route detours: `location__dwithin=(route_line, D(m=buffer))` becomes `ST_DWithin(place, line)` (index scan, ~70 ms for a 2.5 km city-centre route), `Distance` gives each place's distance off the route, and `LineLocatePoint` (`ST_LineLocatePoint`) its position along it, used for sorting. The dashed corridor is the line buffered by the same distance with GEOS, in Irish Transverse Mercator (EPSG:2157) so the buffer is in true metres.
- density map: a correlated subquery counts each neighbourhood's places with `ST_CoveredBy(location, boundary)` (index scan on the places), `ST_Area(ST_Transform(boundary, 2157))` gives the area in m² (Irish Transverse Mercator), and `ST_SimplifyPreserveTopology` (~10 m) plus 5-decimal coordinates cut the response from 1.7 MB to 0.3 MB (84 KB gzipped by Nginx).
- Overpass cache: an area counts as fetched if an earlier circle contains it, i.e. `ST_Distance(centre, here) <= its radius - radius`.

### External data (OpenStreetMap)

- **Places**: `places/overpass.py` sends an Overpass QL `around` query and upserts the results (`bulk_create(update_conflicts=True)` on `osm_id`). Each fetched circle is saved as a `FetchedArea`. `manage.py load_venues` fetches one 32 km circle covering all of County Dublin (about 30 s), so every search inside it is answered from PostGIS. Searches outside it fetch their own circle live. If `overpass-api.de` fails (or a mirror answers with an HTML error page), it tries the next server, and if all fail live imports pause for 60 s so users aren't kept waiting.
- **Walking routes**: `places/routing.py` asks OSRM on the FOSSGIS servers (`routing.openstreetmap.de`, foot profile; the routing behind openstreetmap.org's directions). Routes are cached for an hour, so moving the detour slider doesn't call it again.
- **Opening hours**: the import keeps each place's `opening_hours` tag. `places/opening_hours.py` reads the common forms (day ranges, several time slots, past midnight, `off`, `24/7`, `PH` ignored) and the API returns `hours_today`. Rare forms (months, sunrise, comments) are skipped, so those places show no hours.
- **Neighbourhoods**: `manage.py load_neighbourhoods` downloads County Dublin's electoral divisions (`admin_level=9`). GDAL's OSM driver (`ogr2ogr`) assembles the boundary relations into multipolygons. OSM also holds older editions of the same areas (1970s divisions, 1986 wards) that overlap the current ones, so the command drops those by name and keeps the smallest polygon wherever two overlap. That leaves 300 neighbourhoods, and every point is in at most one.

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>Bootstrap + Leaflet] -->|HTTP :8080| N[Nginx<br/>reverse proxy + static files]
    B -->|map tiles| OSM[(OpenStreetMap tiles)]
    W -->|places + boundaries,<br/>cached in PostGIS| OP[(Overpass API)]
    B -.->|offline| SW[Service worker<br/>cache]
    N -->|proxy_pass :8000| W[Django + Gunicorn<br/>REST API, templates]
    W -->|SQL / spatial queries| D[(PostGIS)]
    P[pgAdmin 4 :5051] --> D
    subgraph Docker network lbs 172.30.20.0/24
        N
        W
        D
        P
    end
```

MVC mapping in Django: **Model** = `places/models.py` (GeoDjango `Place`, `Neighbourhood`, `FetchedArea`; seeded by migration `0002_seed_places`), **View** = `templates/` + `static/app.js`, **Controller** = `places/views.py` (DRF `PlaceViewSet`, `NeighbourhoodViewSet`), `places/serializers.py`, `places/urls.py`, and `places/overpass.py` for the external API.

PWA files: `static/manifest.json`, `static/icons/`, and the service worker `templates/sw.js`, served at `/sw.js` so it controls the whole site.

Only Nginx (8080) and pgAdmin (5051) are published to the host. The database is reachable only inside the Docker network.

## Project structure

```text
CA2/
├── config/                         Django project settings
│   ├── settings.py                 All settings; secrets, DB and hosts come from environment variables (.env)
│   ├── urls.py                     Top-level URL map: /admin/, /accounts/ (login, logout, signup), everything else to places
│   └── wsgi.py                     Entry point Gunicorn uses to run the app
├── places/                         The app: models, REST API, Overpass client, tests
│   ├── models.py                   Place (point, geography), Neighbourhood (multipolygon), FetchedArea (Overpass cache)
│   ├── views.py                    App shell view + DRF viewsets: places, nearest, search, route, neighbourhoods, geofence (at), density stats
│   ├── serializers.py              GeoJSON serializers + validation of the lat/lng/radius/limit query parameters
│   ├── urls.py                     DRF router for /api/..., the page at / and the service worker at /sw.js
│   ├── overpass.py                 OpenStreetMap Overpass API client: imports places around the user, caches areas
│   ├── routing.py                  OSRM client: walking routes for Directions, cached
│   ├── opening_hours.py            Reads OSM opening_hours tags ("Mo-Fr 08:00-18:00; Su off") into today's hours
│   ├── admin.py                    Companion admin site: places and neighbourhoods on a map widget
│   ├── apps.py                     Django app config
│   ├── tests.py                    API, search, route (OSRM mocked), geofence, density stats, Overpass import (mocked) and neighbourhood loader tests
│   ├── management/commands/
│   │   ├── load_neighbourhoods.py  `manage.py load_neighbourhoods`: Dublin electoral divisions from OSM into PostGIS
│   │   └── load_venues.py          `manage.py load_venues`: all County Dublin venues from OSM into PostGIS
│   └── migrations/
│       ├── 0001_initial.py         Creates the Place table
│       ├── 0002_seed_places.py     Data migration: hand-written Dublin places (8 venues are kept by 0004)
│       ├── 0003_...osm_id.py       Neighbourhood + FetchedArea tables, Place.osm_id
│       ├── 0004_venues_only.py     Venues only: deletes museums/parks/landmarks, narrows the categories
│       ├── 0005_supermarkets.py    Adds the supermarket category, clears the Overpass cache so areas are re-fetched
│       ├── 0006_place_added_by.py  Place.added_by: the user who added a place
│       └── 0007_place_opening_hours.py  Place.opening_hours from OSM; clears the Overpass cache so Dublin is re-imported
├── templates/
│   ├── places/index.html           The single page: map, search bar, tool rail, bottom sheets, and the colour scheme (CSS)
│   ├── registration/login.html     Login form for Django's built-in auth views
│   ├── registration/signup.html    Create-account form (UserCreationForm)
│   └── sw.js                       Service worker (offline caching), served at /sw.js so it controls the whole site
├── static/
│   ├── app.js                      All front-end logic: Leaflet map, places, search, GPS tracking, geofence, density map, directions, PWA install
│   ├── manifest.json               PWA web app manifest (name, icons, colours, standalone display)
│   └── icons/                      App icons, 192 and 512 px
├── mobile/                         Cordova Android app (hybrid wrapper of the deployed site)
│   ├── config.xml                  App id/name, the site URL it opens, allowed navigation, icon, colours
│   ├── package.json                Cordova Android platform + geolocation plugin versions
│   ├── res/icon.png                App icon (the PWA icon)
│   ├── DublinSpots-1.0.1.apk       The built Android app, ready to install
│   └── www/
│       ├── index.html              Start page: asks for location permission (geolocation plugin), then opens the site
│       └── offline.html            "Can't reach Dublin Spots" page shown when there's no connection
├── nginx/
│   ├── app.conf                    Shared proxy rules: serves /static/, forwards the rest to Gunicorn, gzip, security headers
│   ├── default.conf                Local server (HTTP on :8080), includes app.conf
│   └── prod.conf.template          Cloud server: HTTPS on 443, port 80 redirects (and answers certbot), includes app.conf
├── Dockerfile                      Image for the Django service (Python 3.12 + GDAL/GEOS/PROJ, non-root user)
├── docker-compose.yml              The stack: PostGIS, pgAdmin, Django/Gunicorn, Nginx, and the start-up sequence
├── docker-compose.prod.yml         Cloud overrides: HTTPS ports, certbot renewal, Secure cookies, restart policies
├── requirements.txt                Python dependencies
├── manage.py                       Django command-line tool
├── .env.example                    Template for .env (passwords, secret key, hosts); .env itself is git-ignored
├── .dockerignore                   Keeps .env, .git and caches out of the image
└── .gitignore                      Keeps .env, caches, collected static files and .docx files out of git
```

### Where to find things

`static/app.js` is split into sections marked `// ---------- name ----------`, in the order below. Search the file for a
function name to jump to it. Every feature is a pair: browser code in `app.js` calls a REST endpoint, and the endpoint is
an `@action` on a viewset in `places/views.py`. The query parameters are checked by a serializer in
`places/serializers.py`.

| What | Browser (`static/app.js` unless noted) | Server |
|---|---|---|
| **Colour scheme** | CSS variables at the top of the `<style>` in `templates/places/index.html` (`--slate`, `--pink`, `--magenta`, `--slate-2`, and the roles `--ui`, `--ui-press`, `--ui-on`); the same colours as JS constants (`SLATE`, `PINK`, …) near the top of `app.js`; dot colours in `COLOURS`; density shades in `SHADES` | — |
| **Map tile recolouring** | SVG `<filter id="slate">` in `index.html` (the colour matrix), applied to `.leaflet-tile-pane` | — |
| **Page layout** (search bar, rail, buttons, bottom sheets) | HTML and CSS in `templates/places/index.html` | `index` view in `places/views.py` serves it |
| **API routes** (`/api/...`) | — | `places/urls.py` (DRF router: `places` → `PlaceViewSet`, `neighbourhoods` → `NeighbourhoodViewSet`) |
| **Places on the map** | `loadView()` → `GET /api/places/?in_bbox=`; markers built in `placesLayer()`; popup text in `popupHtml()` | `PlaceViewSet` (`InBBoxFilter`), `PlaceSerializer` |
| **Near me (GPS)** | `nearBtn` click handler starts `navigator.geolocation.watchPosition`; `onPosition()` moves the marker; `showNearest()` → `GET /api/places/nearest/`; `stopTracking()` | `PlaceViewSet.nearest` (`ST_DWithin` + distance order), `NearestQuerySerializer` |
| **Geofence** (which neighbourhood) | `checkGeofence()` → `GET /api/neighbourhoods/at/`; `notify()` shows the toast and system notification | `NeighbourhoodViewSet.at` (`ST_Contains`) |
| **Directions + venues along the route** | `directionsTo()` / `startFrom()` from the popup buttons; `showRoute()` → `GET /api/places/route/` and draws the line, corridor and list; `closeRoute()` | `PlaceViewSet.route` (route corridor, `ST_DWithin` + `ST_LineLocatePoint`); walking route from OSRM in `places/routing.py` (`walking_route()`) |
| **Search** | `search()` → `GET /api/places/search/`; `goToPlace()` flies to the result | `PlaceViewSet.search`, `SearchQuerySerializer` |
| **Density map** | `showDensity()` → `GET /api/neighbourhoods/stats/`; classes in `quartileBreaks()`; legend in `densityLegend()` | `NeighbourhoodViewSet.stats` (count + `ST_Area` per neighbourhood), `NeighbourhoodStatsSerializer` |
| **Saving places** (add / edit / delete) | `onAddClick()` → `placeForm()` → `sendPlace()` (`POST`/`PATCH` with the CSRF token); `deletePlace()` (`DELETE`) | `PlaceViewSet` (DRF `ModelViewSet`): `perform_create()` stores the owner, `IsOwnerOrReadOnly` guards edits, `PlaceSerializer.validate_location()` checks the point is in Dublin; stored by the `Place` model in `places/models.py` |
| **Opening hours** | shown by `popupHtml()` | `places/opening_hours.py` (`today_hours()`), used by `PlaceSerializer.get_hours_today()` |
| **Importing venues from OpenStreetMap** | — | `places/overpass.py` (`fetch_places()` on demand, `import_places()` for start-up); `manage.py load_venues` and `load_neighbourhoods` in `places/management/commands/` |
| **Login / sign-up** | `templates/registration/login.html`, `signup.html` | Django's auth views (`config/urls.py`); `signup` view in `places/views.py` |
| **Offline + install (PWA)** | service worker registration, offline badge and install button in the `PWA` section of `app.js`; caching rules in `templates/sw.js`; app name and icons in `static/manifest.json` | `/sw.js` route in `places/urls.py` |
| **Android app** | `mobile/config.xml` (site URL, permissions); `mobile/www/index.html` (location permission, then opens the site) | — |
| **Tests** | — | `places/tests.py` |

## Security

- Secrets and credentials come from `.env`, which is git-ignored. `.env.example` holds the template only.
- `DEBUG=False` by default, `ALLOWED_HOSTS` is set from the environment, and Gunicorn serves the app instead of the dev server.
- The container runs as a non-root user. The database port is not exposed to the host.
- Only the user who added a place can change or delete it (DRF object permission `IsOwnerOrReadOnly`); passwords go through Django's password validators.
- CSRF protection on all writes, HTTP-only session cookies, `X-Frame-Options: DENY`, `nosniff`, and the Nginx version is hidden.
- In the cloud: HTTPS only (Let's Encrypt, TLS 1.2/1.3), Secure cookies, and only ports 80/443 public (pgAdmin via SSH tunnel).

## Known issues / limitations

- The local stack is HTTP only (Chrome treats `localhost` as secure, so GPS and the service worker still work). The cloud deployment uses HTTPS.
- The public Overpass servers are often overloaded (HTTP 429/502/504, timeouts, or mirrors whose database is down). Dublin is preloaded so this only affects live imports outside the county, which then show the places already stored. If the start-up load fails, run `load_venues` again later.
- The density map counts the venues mapped in OpenStreetMap, so it reflects how well an area is mapped as well as how many venues it has.
- Directions use the public FOSSGIS OSRM server, meant for light use. If it is down, Directions shows a message and the rest of the app works. Routes start at your location or at a place, not at any point on the map.
- Opening hours come from OpenStreetMap volunteers, so they can be missing or out of date. Public holidays are ignored.
- Neighbourhoods cover County Dublin only. Elsewhere the badge says "Outside County Dublin".
- Place names from OpenStreetMap are matched against the seed places by name only, to avoid showing duplicates.
