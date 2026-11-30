# Dublin Spots – Location-Based Services PWA (CA2)

A location-based services app for Dublin: a Leaflet map backed by Django, Django REST Framework and PostGIS, delivered as an installable Progressive Web App and deployed to the cloud with Docker.

CA2 reuses the CA1 project set-up (Docker stack, Django, login, security settings). The CA1 sample data and features were removed so CA2 starts from a clean base.

## CA2 plan

1. [x] PWA: web app manifest, icons, service worker (offline app shell, cached API data), install prompt
2. [x] GPS: "Near me" nearest-places query from the device position, live location marker
3. [ ] Geofencing: tell the user which neighbourhood they are in, notify on entering a new one (PostGIS `ST_Contains`)
4. [ ] External data: OpenStreetMap Overpass API points of interest, proxied and cached by Django
5. [ ] Spatial analytics: neighbourhood choropleth (place count / density per km²)
6. [ ] Cloud deployment of the Docker stack with HTTPS (needed for service workers and GPS)
7. [ ] Optional: Cordova Android build (APK) pointing at the cloud API
8. [ ] Tests, README, screenshots, demo script

## Features

- Full-screen Leaflet/OpenStreetMap map with zoom, pan and scale bar
- **Near me (GPS)**: the browser's Geolocation API tracks the device live (position marker + accuracy circle) and PostGIS returns the places within a range you set with a slider (0.5–10 km, drawn as a dashed circle), closest first, with distances. The list refreshes automatically after you move 100 m
- 24 seeded Dublin places (pubs, cafés, museums, parks, landmarks) as colour-coded markers with popups
- **Companion admin site**: add/edit places on a map widget at `/admin/`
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

On start the `web` container automatically runs migrations, collects static files and creates the superuser from `.env`.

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
4. Click **Near me** and allow location access. A blue dot marks you, and a panel lists the nearest places. Click one to open its popup on the map. Click **Stop** or × to stop tracking.
   To test without being in Dublin, use Chrome DevTools > More tools > Sensors > Location (e.g. lat `53.3438`, lng `-6.2546`).
5. **Log in** (top right) with the test credentials. Staff can manage places in the admin.

## REST API

| Endpoint | Description |
|---|---|
| `GET /api/places/` | All places as a GeoJSON FeatureCollection |
| `GET /api/places/<id>/` | One place (GeoJSON Feature) |
| `GET /api/places/nearest/?lat=&lng=&radius=2000&limit=5` | Places within `radius` metres (max 50 000), closest first, each with `distance_m`. Bad parameters return 400 |

The nearest query uses GeoDjango's `dwithin` lookup and `Distance` function. These become PostGIS `ST_DWithin` (which uses the GiST spatial index) and `ST_Distance`. `Place.location` is a `geography` column, so both work in metres.

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>Bootstrap + Leaflet] -->|HTTP :8080| N[Nginx<br/>reverse proxy + static files]
    B -->|map tiles| OSM[(OpenStreetMap tiles)]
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

MVC mapping in Django: **Model** = `places/models.py` (GeoDjango `Place`, seeded by migration `0002_seed_places`), **View** = `templates/` + `static/app.js`, **Controller** = `places/views.py` (DRF `PlaceViewSet`), `places/serializers.py` and `places/urls.py`.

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
