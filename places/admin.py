"""Companion admin site: add/edit places and view neighbourhoods on an OpenStreetMap widget at /admin/."""
from django.contrib.gis import admin

from .models import Neighbourhood, Place


@admin.register(Place)
class PlaceAdmin(admin.GISModelAdmin):
    list_display = ["name", "category", "added_by", "osm_id"]
    list_filter = ["category"]
    search_fields = ["name", "description"]


@admin.register(Neighbourhood)
class NeighbourhoodAdmin(admin.GISModelAdmin):
    list_display = ["name", "osm_id"]
    search_fields = ["name"]
