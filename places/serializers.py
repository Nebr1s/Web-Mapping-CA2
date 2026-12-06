"""DRF serializers: places and neighbourhoods as GeoJSON, plus validation of the location query parameters."""
from rest_framework import serializers
from rest_framework_gis.fields import GeometryField
from rest_framework_gis.serializers import GeoFeatureModelSerializer

from . import opening_hours
from .models import Neighbourhood, Place


class PlaceSerializer(GeoFeatureModelSerializer):
    """Read: a place as a GeoJSON Feature. Write (POST/PATCH by a logged-in user): name, category, description and
    the point geometry, e.g. {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]},
    "properties": {"name": ..., "category": ..., "description": ...}}"""
    # Only present when the queryset was annotated with a distance (the nearest endpoint)
    distance_m = serializers.SerializerMethodField()
    added_by = serializers.SlugRelatedField(slug_field="username", read_only=True)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True)
    # Today's opening hours in Dublin, e.g. "10am–8pm" or "Closed today"; null if unknown or not readable
    hours_today = serializers.SerializerMethodField()

    class Meta:
        model = Place
        geo_field = "location"
        fields = ["id", "name", "category", "description", "osm_id", "added_by", "hours_today", "distance_m"]
        read_only_fields = ["osm_id"]

    def validate_location(self, point):
        """New places must be in County Dublin: inside one of the neighbourhood polygons (PostGIS ST_Contains).
        Skipped if the neighbourhoods haven't been loaded, so adding still works then."""
        hoods = Neighbourhood.objects.all()
        if hoods.exists() and not hoods.filter(boundary__contains=point).exists():
            raise serializers.ValidationError("Places can only be added inside County Dublin.")
        return point

    def get_hours_today(self, obj):
        return opening_hours.today_hours(obj.opening_hours) if obj.opening_hours else None

    def get_distance_m(self, obj):
        d = getattr(obj, "distance", None)
        return round(d.m) if d is not None else None


class NeighbourhoodSerializer(GeoFeatureModelSerializer):
    class Meta:
        model = Neighbourhood
        geo_field = "boundary"
        fields = ["id", "name"]


class NeighbourhoodStatsSerializer(GeoFeatureModelSerializer):
    """For /api/neighbourhoods/stats/. Expects the annotations made in NeighbourhoodViewSet.stats."""
    outline = GeometryField(precision=5)  # 5 decimals ≈ 1 m, trims the JSON further
    place_count = serializers.IntegerField()
    area_km2 = serializers.SerializerMethodField()
    density = serializers.SerializerMethodField()  # places per km²

    class Meta:
        model = Neighbourhood
        geo_field = "outline"
        fields = ["id", "name", "place_count", "area_km2", "density"]

    def get_area_km2(self, obj):
        return round(obj.area.sq_km, 3)

    def get_density(self, obj):
        return round(obj.place_count / obj.area.sq_km, 2) if obj.area.sq_km else 0


class RoutePlaceSerializer(PlaceSerializer):
    """A place along a route: distance_m is how far it is off the route, along_m how far along the route it lies.
    Expects the `along` annotation (fraction 0-1 of the route) and the route length in the context."""
    along_m = serializers.SerializerMethodField()

    class Meta(PlaceSerializer.Meta):
        fields = PlaceSerializer.Meta.fields + ["along_m"]

    def get_along_m(self, obj):
        return round(obj.along * self.context["route_length"])


class PointQuerySerializer(serializers.Serializer):
    """?lat=&lng= : the device position from the browser's Geolocation API."""
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)


class SearchQuerySerializer(PointQuerySerializer):
    """?q=&lat=&lng= : name search, sorted by distance from lat/lng"""
    q = serializers.CharField(min_length=2, max_length=100)


class RouteQuerySerializer(serializers.Serializer):
    """?from_lat=&from_lng=&to_lat=&to_lng=&buffer= : a walking trip, and how far off it to look for places (m)."""
    from_lat = serializers.FloatField(min_value=-90, max_value=90)
    from_lng = serializers.FloatField(min_value=-180, max_value=180)
    to_lat = serializers.FloatField(min_value=-90, max_value=90)
    to_lng = serializers.FloatField(min_value=-180, max_value=180)
    buffer = serializers.IntegerField(min_value=10, max_value=1000, default=150)


class NearestQuerySerializer(PointQuerySerializer):
    """?lat=&lng=&radius=&limit="""
    radius = serializers.IntegerField(min_value=1, max_value=50_000, default=2000)  # metres
    limit = serializers.IntegerField(min_value=1, max_value=50, default=5)
