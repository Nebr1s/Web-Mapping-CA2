"""`python manage.py load_neighbourhoods`: load County Dublin's electoral divisions from OpenStreetMap (Overpass API)
into the Neighbourhood table. Runs on container start (docker-compose.yml) and does nothing if already loaded."""
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from django.contrib.gis.geos import GEOSGeometry, MultiPolygon
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from places.models import Neighbourhood
from places.overpass import post

# Relations, then (">") their ways and nodes. Plain `out body` sorts by id, which GDAL's OSM driver needs.
QUERY = """[out:xml][timeout:120];
area["name"="County Dublin"]["admin_level"=6]->.dublin;
(rel(area.dublin)["boundary"="administrative"]["admin_level"=9];>;);
out body;"""
# OSM also keeps older editions of the same areas (1970s divisions, 1986 wards); the current ones are the rest
OLD_EDITION = re.compile(r"\bWard( 1986)?$|\bD?ED 19(70|71|76)$")
# "Balbriggan Urban DED 1986" -> "Balbriggan Urban"
SUFFIX = re.compile(r"(\s+(Electoral Division|DED|ED))?(\s+19\d\d)?$")


class Command(BaseCommand):
    help = "Load Dublin electoral divisions from OpenStreetMap as neighbourhoods"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="reload even if neighbourhoods already exist")

    def download(self, attempts=3):
        """The query is heavy (~8 MB), so busy servers fail it often: retry a few times before giving up."""
        for attempt in range(1, attempts + 1):
            try:
                return post(QUERY, timeout=180)
            except OSError as err:
                if attempt == attempts:
                    raise CommandError(f"Overpass unavailable, try again later: {err}")
                self.stdout.write(f"Overpass busy ({err}), retrying in 30 s...")
                time.sleep(30)

    def handle(self, *args, force=False, **options):
        if Neighbourhood.objects.exists() and not force:
            self.stdout.write("Neighbourhoods already loaded, skipping (use --force to reload)")
            return

        self.stdout.write("Downloading electoral divisions from Overpass (about a minute)...")
        with tempfile.TemporaryDirectory() as tmp:
            osm, geojson = Path(tmp, "eds.osm"), Path(tmp, "eds.geojson")
            osm.write_bytes(self.download())
            # GDAL's OSM driver assembles each relation's ways into (multi)polygons, fiddly to do by hand.
            # Django's DataSource can't read the OSM driver (it reports -1 features), hence ogr2ogr to GeoJSON.
            subprocess.run(
                ["ogr2ogr", "-f", "GeoJSON", geojson, osm, "multipolygons",
                 "-where", "admin_level='9'", "-select", "osm_id,name"],
                check=True, capture_output=True,
            )
            features = json.loads(geojson.read_text())["features"]

        areas = []
        for f in features:
            name, geom = f["properties"]["name"], GEOSGeometry(json.dumps(f["geometry"]))
            if name and not OLD_EDITION.search(name) and geom.valid:
                if geom.geom_type == "Polygon":
                    geom = MultiPolygon(geom)
                areas.append((SUFFIX.sub("", name), int(f["properties"]["osm_id"]), geom))

        # The remaining editions still overlap in places. Take the smallest areas first and drop any polygon that is
        # more than 10% covered by ones already kept, so every point is in at most one neighbourhood.
        kept, covered = [], None
        for name, osm_id, geom in sorted(areas, key=lambda a: a[2].area):
            if covered is None or geom.intersection(covered).area < 0.1 * geom.area:
                kept.append(Neighbourhood(name=name, osm_id=osm_id, boundary=geom))
                covered = geom if covered is None else covered.union(geom)

        with transaction.atomic():
            Neighbourhood.objects.all().delete()
            Neighbourhood.objects.bulk_create(kept)
        self.stdout.write(self.style.SUCCESS(f"Loaded {len(kept)} neighbourhoods ({len(features) - len(kept)} skipped)"))
