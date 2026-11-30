"""OpenStreetMap Overpass API client: imports real places around the user into the Place table.
Results are stored in PostGIS, so each area is downloaded once per CACHE_DAYS and then served from the database."""
import json
import logging
import time
import urllib.parse
import urllib.request
from datetime import timedelta

from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.db.models import F
from django.utils import timezone

from .models import FetchedArea, Place

log = logging.getLogger(__name__)

# Main public server first, then a mirror: the main one often answers 429/502/504 when busy
URLS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
# Overpass asks clients to identify themselves; a generic app name, no personal details
HEADERS = {"User-Agent": "DublinSpots-CA2/1.0"}
CACHE_DAYS = 7
PAUSE_AFTER_FAILURE = 60  # seconds without Overpass calls once every server failed
_paused_until = 0.0  # per Gunicorn worker, that's fine for a back-off

# OSM tag -> Place.Category. Checked in order, first match wins.
TAG_CATEGORIES = [
    ("amenity", {"cafe": "cafe", "pub": "pub", "bar": "pub", "restaurant": "restaurant", "fast_food": "restaurant"}),
    ("tourism", {"museum": "museum", "gallery": "museum", "attraction": "landmark"}),
    ("historic", {"monument": "landmark", "castle": "landmark", "ruins": "landmark"}),
    ("leisure", {"park": "park"}),
]


def post(query, timeout):
    """Run an Overpass QL query and return the raw response body. Tries each server in URLS, raises the last error."""
    data = urllib.parse.urlencode({"data": query}).encode()
    for url in URLS:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=HEADERS), timeout=timeout) as res:
                return res.read()
        except OSError as err:  # URLError/HTTPError/timeouts are all OSErrors
            log.warning("Overpass server %s failed: %s", url, err)
            last = err
    raise last


def places_query(lat, lng, radius):
    """Named places of our categories within `radius` m. `out center` gives ways/relations (e.g. parks) a centre point."""
    around = f"(around:{radius},{lat},{lng})"
    parts = "".join(f'nwr{around}[{key}~"^({"|".join(values)})$"][name];' for key, values in TAG_CATEGORIES)
    return f"[out:json][timeout:20];({parts});out center tags;"


def category(tags):
    for key, values in TAG_CATEGORIES:
        if tags.get(key) in values:
            return values[tags[key]]
    return None


def import_places(lat, lng, radius):
    """Download places around a point into the Place table, unless this circle was already fetched recently.
    Overpass being down is not fatal: the caller just gets what is already in the database."""
    here = Point(lng, lat, srid=4326)
    # Already covered if an earlier circle contains this one: distance between centres + our radius <= its radius
    covered = (
        FetchedArea.objects.filter(fetched_at__gte=timezone.now() - timedelta(days=CACHE_DAYS))
        .annotate(d=Distance("center", here))
        .filter(d__lte=F("radius") - radius)
        .exists()
    )
    global _paused_until
    if covered or time.monotonic() < _paused_until:
        return

    try:
        # 8 s per server: a healthy one answers in 1-3 s, and the worst case (both fail) stays well under 60 s
        elements = json.loads(post(places_query(lat, lng, radius), timeout=8))["elements"]
    except (OSError, ValueError, KeyError) as err:  # network/timeout/HTTP 429-504, bad JSON, error reply
        log.warning("Overpass import failed, pausing imports for %s s: %s", PAUSE_AFTER_FAILURE, err)
        _paused_until = time.monotonic() + PAUSE_AFTER_FAILURE
        return

    # shortcut: seed places are matched to OSM by name only (skips OSM duplicates of them), fine for 24 seeds
    seed_names = {n.lower() for n in Place.objects.filter(osm_id__isnull=True).values_list("name", flat=True)}
    places = []
    for el in elements:
        tags = el.get("tags", {})
        cat = category(tags)
        pos = el.get("center", el)  # nodes carry lat/lon themselves, ways/relations under "center"
        if cat and "lat" in pos and tags["name"].lower() not in seed_names:
            places.append(Place(
                osm_id=f"{el['type']}/{el['id']}", name=tags["name"][:120], category=cat,
                description=tags.get("description", "")[:500], location=Point(pos["lon"], pos["lat"], srid=4326),
            ))
    # Upsert (INSERT ... ON CONFLICT (osm_id) DO UPDATE), so re-imports refresh existing rows
    Place.objects.bulk_create(
        places, update_conflicts=True, unique_fields=["osm_id"],
        update_fields=["name", "category", "description", "location"],
    )
    FetchedArea.objects.create(center=here, radius=radius)
