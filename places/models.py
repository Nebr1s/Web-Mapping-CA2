"""GeoDjango models. The app's spatial data lives here (PostGIS)."""
from django.contrib.gis.db import models


class Place(models.Model):
    """A point of interest in Dublin, e.g. a pub or museum. Seeded by migration 0002, plus imports from OpenStreetMap."""

    class Category(models.TextChoices):
        CAFE = "cafe", "Café"
        PUB = "pub", "Pub"
        RESTAURANT = "restaurant", "Restaurant"
        MUSEUM = "museum", "Museum"
        PARK = "park", "Park"
        LANDMARK = "landmark", "Landmark"

    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=Category.choices)
    description = models.TextField(blank=True)
    # geography=True: PostGIS measures distances in metres on the earth's surface (needed for ST_DWithin in metres).
    # Django adds a GiST spatial index automatically.
    location = models.PointField(geography=True, srid=4326)
    # "node/123" / "way/456" for places imported from OpenStreetMap (OSM ids are only unique per element type).
    # Empty for the hand-made seed places. Unique, so re-imports update rows instead of duplicating them.
    osm_id = models.CharField(max_length=30, unique=True, null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Neighbourhood(models.Model):
    """An electoral division of County Dublin, loaded from OpenStreetMap by `manage.py load_neighbourhoods`.
    Used as a geofence: the app tells the user which one they are in (PostGIS ST_Contains)."""
    name = models.CharField(max_length=120)
    osm_id = models.BigIntegerField(unique=True)  # OSM relation id
    # Plain geometry (not geography): point-in-polygon needs no metre measurements. GiST-indexed by default.
    boundary = models.MultiPolygonField(srid=4326)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class FetchedArea(models.Model):
    """A circle already imported from the Overpass API, so the same area isn't downloaded again on every request."""
    center = models.PointField(geography=True, srid=4326)
    radius = models.PositiveIntegerField()  # metres
    fetched_at = models.DateTimeField(auto_now_add=True)
