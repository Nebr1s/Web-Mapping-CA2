"""GeoDjango models. The app's spatial data lives here (PostGIS)."""
from django.contrib.gis.db import models


class Place(models.Model):
    """A point of interest in Dublin, e.g. a pub or museum."""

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

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
