"""DRF serializers: Place as GeoJSON, plus validation of the "nearest" query parameters."""
from rest_framework import serializers
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from .models import Place


class PlaceSerializer(GeoFeatureModelSerializer):
    # Only present when the queryset was annotated with a distance (the nearest endpoint)
    distance_m = serializers.SerializerMethodField()

    class Meta:
        model = Place
        geo_field = "location"
        fields = ["id", "name", "category", "description", "distance_m"]

    def get_distance_m(self, obj):
        d = getattr(obj, "distance", None)
        return round(d.m) if d is not None else None


class NearestQuerySerializer(serializers.Serializer):
    """?lat=&lng=&radius=&limit= — the device position from the browser's Geolocation API."""
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    radius = serializers.IntegerField(min_value=1, max_value=50_000, default=2000)  # metres
    limit = serializers.IntegerField(min_value=1, max_value=50, default=5)
