"""Walking routes from OSRM (Open Source Routing Machine) on the FOSSGIS servers, the same routing service that
openstreetmap.org's directions use. No API key; their usage policy asks for light use and an identifying User-Agent.
Routes are cached, so moving the "venues along the route" slider doesn't ask OSRM again."""
import json
import logging
import urllib.request

from django.contrib.gis.geos import GEOSGeometry
from django.core.cache import cache

log = logging.getLogger(__name__)

URL = "https://routing.openstreetmap.de/routed-foot/route/v1/foot/{from_lng},{from_lat};{to_lng},{to_lat}?overview=full&geometries=geojson"
HEADERS = {"User-Agent": "DublinSpots-CA2/1.0"}  # generic app name, no personal details
CACHE_SECONDS = 60 * 60


class RoutingError(Exception):
    """OSRM is unreachable, or found no route between the two points."""


def fetch(url):
    """GET a URL and return the parsed JSON. Separate so tests can mock it."""
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=10) as res:
        return json.load(res)


def walking_route(from_lat, from_lng, to_lat, to_lng):
    """The walking route as (LineString in EPSG:4326, distance in m, duration in s). Raises RoutingError."""
    # Points come rounded to 5 decimals (about 1 m) by the API, so the same trip hits the same cache key.
    # shortcut: Django's default cache is per Gunicorn worker (local memory), fine here; use Redis if it ever matters
    key = f"route:{from_lat},{from_lng}:{to_lat},{to_lng}"
    cached = cache.get(key)
    if cached:
        return GEOSGeometry(cached["geometry"], srid=4326), cached["distance"], cached["duration"]

    try:
        data = fetch(URL.format(from_lat=from_lat, from_lng=from_lng, to_lat=to_lat, to_lng=to_lng))
    except (OSError, ValueError) as err:  # network/timeout/HTTP error, or not JSON
        log.warning("OSRM request failed: %s", err)
        raise RoutingError("The routing service is not responding, try again in a moment") from err
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RoutingError("No walking route found between these points")

    route = data["routes"][0]
    result = {"geometry": json.dumps(route["geometry"]), "distance": route["distance"], "duration": route["duration"]}
    cache.set(key, result, CACHE_SECONDS)
    return GEOSGeometry(result["geometry"], srid=4326), result["distance"], result["duration"]
