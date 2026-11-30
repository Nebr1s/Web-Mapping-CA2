# Dublin Spots – Location-Based Services PWA (CA2)

A location-based services app for Dublin: a Leaflet map backed by Django, Django REST Framework and PostGIS, delivered as an installable Progressive Web App and deployed to the cloud with Docker.

CA2 reuses the CA1 project set-up (Docker stack, Django, login, security settings). The CA1 sample data and features were removed so CA2 starts from a clean base.

## CA2 plan

1. [x] PWA: web app manifest, icons, service worker (offline app shell, cached API data), install prompt
2. [x] GPS: "Near me" nearest-places query from the device position, live location marker
3. [x] Geofencing: tell the user which neighbourhood they are in, notify on entering a new one (PostGIS `ST_Contains`)
4. [x] External data: OpenStreetMap Overpass API points of interest, proxied and cached by Django
5. [ ] Spatial analytics: neighbourhood choropleth (place count / density per km²)
6. [ ] Cloud deployment of the Docker stack with HTTPS (needed for service workers and GPS)
7. [ ] Optional: Cordova Android build (APK) pointing at the cloud API
8. [ ] Tests, README, screenshots, demo script

## Features

- Full-screen Leaflet/OpenStreetMap map with zoom, pan and scale bar
- **Near me (GPS)**: the browser's Geolocation API tracks the device live (position marker + accuracy circle) and PostGIS returns the places within a range you set with a slider (0.5–10 km, drawn as a dashed circle), closest first, with distances. The list refreshes automatically after you move 100 m
- **Real places from OpenStreetMap**: the first "Near me" search of an area makes Django query the Overpass API for named cafés, pubs, restaurants, museums, parks and landmarks there and save them in PostGIS (upsert by OSM id). The area is then served from the database for 7 days. If Overpass is down, the app keeps working with what is already stored
- 24 hand-written Dublin places with descriptions, seeded so the app works before any import
- **Geofencing**: while tracking, a badge shows which of Dublin's 300 neighbourhoods (electoral divisions) you are in and outlines it on the map. Crossing into another one shows "You entered …" plus a system notification (PostGIS `ST_Contains`)
- Places in view (zoom 14+) are loaded with a bounding-box query as you pan, drawn on a canvas so hundreds stay smooth
- **Companion admin site**: add/edit places and browse neighbourhoods on a map widget at `/admin/`
- **Installable PWA**: web app manifest, app icons and an "Install app" button
- **Works offline**: a service worker caches the app shell, API responses and the map tiles you have viewed, and an offline badge is shown when the connection drops
- Log in / log out with Django's built-in authentication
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

On start the `web` container automatically runs migrations, collects static files and creates the superuser from `.env`. The first start also downloads Dublin's neighbourhood boundaries from OpenStreetMap in the background (about a minute). If Overpass was down at the time, run it by hand:

```bash
docker compose exec web python manage.py load_neighbourhoods          # add --force to reload
```

**Test credentials:** the username and password in `DJANGO_SUPERUSER_USERNAME` / `DJANGO_SUPERUSER_PASSWORD` in `.env` (`demo` by default).

Run the tests:

```bash
docker compose exec web python manage.py test
```

Stop with `docker compose down`. Data is kept in the `db_data` volume, so it survives restarts. Use `docker compose down -v` to wipe it.

## User guide

1. Open http://localhost:8080 in Chrome or Edge.
2. Click **Install app** in the top bar (or the install icon in the address bar) to install it as an app.
3. Once the page has loaded once, it still opens without a connection; an **Offline** badge appears.
4. Click **Near me** and allow location (and notification) access. A blue dot marks you, and a panel lists the places within the range set by the slider. Click one to open its popup on the map. The first search in a new area can take a few seconds while it is fetched from OpenStreetMap.
5. The badge at the top shows your neighbourhood. Walk (or fake a move) into another one and you get a "You entered …" message and notification. Click **Stop** or × to stop tracking.
   To fake a location, use Chrome DevTools > More tools > Sensors > Location (e.g. Trinity College `53.3438, -6.2546`, then Phoenix Park `53.3559, -6.3298`).
6. **Log in** (top right) with the test credentials. Staff can manage places in the admin.

## REST API

| Endpoint | Description |
|---|---|
| `GET /api/places/?in_bbox=minLng,minLat,maxLng,maxLat` | Places as a GeoJSON FeatureCollection, optionally only those in a bounding box |
| `GET /api/places/<id>/` | One place (GeoJSON Feature) |
| `GET /api/places/nearest/?lat=&lng=&radius=2000&limit=5` | Imports the circle from OpenStreetMap if not cached, then returns places within `radius` metres (max 50 000, `limit` max 50), closest first, each with `distance_m` |
| `GET /api/neighbourhoods/` | All neighbourhoods (GeoJSON polygons) |
| `GET /api/neighbourhoods/at/?lat=&lng=` | The neighbourhood containing the point, 404 outside County Dublin |

Bad parameters return 400 with the field errors. All endpoints are read-only; places are edited in the admin.

Spatial queries, all through GeoDjango (no raw SQL) and all using GiST spatial indexes:

- nearest: `dwithin` + `Distance` become PostGIS `ST_DWithin` and `ST_Distance`. `Place.location` is a `geography` column, so both work in metres.
- geofence: `boundary__contains` becomes `ST_Contains(boundary, point)`.
- map view: `in_bbox` becomes the `&&` bounding-box operator.
- Overpass cache: an area counts as fetched if an earlier circle contains it, i.e. `ST_Distance(centre, here) <= its radius - radius`.

### External data (OpenStreetMap)

- **Places**: `places/overpass.py` sends an Overpass QL `around` query for the user's circle and upserts the results (`bulk_create(update_conflicts=True)` on `osm_id`). Each fetched circle is saved as a `FetchedArea`. If `overpass-api.de` fails, it tries a mirror, and if both fail it pauses imports for 60 s so users aren't kept waiting.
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

## Security

- Secrets and credentials come from `.env`, which is git-ignored. `.env.example` holds the template only.
- `DEBUG=False` by default, `ALLOWED_HOSTS` is set from the environment, and Gunicorn serves the app instead of the dev server.
- The container runs as a non-root user. The database port is not exposed to the host.
- CSRF protection on all writes, HTTP-only session cookies, `X-Frame-Options: DENY`, `nosniff`, and the Nginx version is hidden.

## Known issues / limitations

- HTTP only (no TLS). That is fine for local deployment, but a real deployment would add HTTPS in Nginx and set `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE`.
- No user sign-up page. Users are created in the Django admin.
- The public Overpass servers are sometimes overloaded (HTTP 429/502/504 or timeouts). Then new areas aren't imported until they recover, and "Near me" shows the places already stored.
- Neighbourhoods cover County Dublin only. Elsewhere the badge says "Outside County Dublin".
- Place names from OpenStreetMap are matched against the seed places by name only, to avoid showing duplicates.
