"""`python manage.py load_venues`: import every food & drink venue in County Dublin from OpenStreetMap (Overpass API)
in one go. Runs on container start (docker-compose.yml) and does nothing while the last load is fresh (7 days).

The import is one circle that covers the county, saved as a FetchedArea like any "Near me" search. So afterwards every
search inside Dublin is answered from PostGIS without calling Overpass, which is often too busy for live queries."""
import time

from django.core.management.base import BaseCommand, CommandError

from places import overpass

# Centre of County Dublin's bounding box. 32 km reaches its corners (about 31 km away), plus a little of the next counties.
LAT, LNG, RADIUS = 53.406, -6.271, 32_000


class Command(BaseCommand):
    help = "Import all food & drink venues in County Dublin from OpenStreetMap"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="reload even if the last load is still fresh")

    def handle(self, *args, force=False, **options):
        if overpass.is_fetched(LAT, LNG, RADIUS) and not force:
            self.stdout.write("Venues already loaded, skipping (use --force to reload)")
            return

        self.stdout.write("Downloading Dublin venues from Overpass (30-60 s)...")
        attempts = 3
        for attempt in range(1, attempts + 1):
            try:
                count = overpass.fetch_places(LAT, LNG, RADIUS, timeout=180)
                break
            except (OSError, ValueError, KeyError) as err:  # busy servers fail big queries often: retry
                if attempt == attempts:
                    raise CommandError(f"Overpass unavailable, try again later: {err}")
                self.stdout.write(f"Overpass busy ({err}), retrying in 30 s...")
                time.sleep(30)
        self.stdout.write(self.style.SUCCESS(f"Loaded {count} venues"))
