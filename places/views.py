"""Views: the single-page app shell and the REST API for places and neighbourhoods."""
import json

from django.contrib.gis.db.models import GeometryField, PointField
from django.contrib.gis.db.models.functions import Area, Distance, GeoFunc, LineLocatePoint, Transform
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.db.models import Func, OuterRef, Subquery
from django.db.models.functions import Cast
from django.http import Http404
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework_gis.filters import InBBoxFilter

from . import overpass, routing
from .models import Neighbourhood, Place
from .serializers import (NearestQuerySerializer, NeighbourhoodSerializer, NeighbourhoodStatsSerializer,
                          PlaceSerializer, PointQuerySerializer, RoutePlaceSerializer, RouteQuerySerializer,
                          SearchQuerySerializer)


class RoutingUnavailable(APIException):
    status_code = 503
    default_detail = "The routing service is not available"


class SimplifyPreserveTopology(GeoFunc):
    """PostGIS ST_SimplifyPreserveTopology(geom, tolerance). GeoDjango has no built-in simplify function."""
    function = "ST_SimplifyPreserveTopology"
    output_field = GeometryField(srid=4326)


@ensure_csrf_cookie  # app.js sends this cookie back as X-CSRFToken when adding/editing/deleting places
def index(request):
    """The app shell (templates/places/index.html). The map itself is drawn by static/app.js."""
    return render(request, "places/index.html")


def signup(request):
    """Create an account (Django's UserCreationForm: username + password twice, with the password validators from
    settings), log in straight away, and go back to the map."""
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.save())
        return redirect("index")
    return render(request, "registration/signup.html", {"form": form})


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Anyone can read a place; only the user who added it can change or delete it (seed/OSM places: nobody)."""

    def has_object_permission(self, request, view, obj):
        return request.method in permissions.SAFE_METHODS or obj.added_by_id == request.user.id


def query_point(request, serializer_class):
    """Validate ?lat=&lng=... (400 with field errors on bad input) and return (params, Point)."""
    params = serializer_class(data=request.query_params)
    params.is_valid(raise_exception=True)
    p = params.validated_data
    return p, Point(p["lng"], p["lat"], srid=4326)  # Point takes (x=lng, y=lat)


class PlaceViewSet(viewsets.ModelViewSet):
    """GET /api/places/ (GeoJSON; ?in_bbox=minLng,minLat,maxLng,maxLat for the map view), /api/places/<id>/,
    POST /api/places/ (logged in), PATCH/DELETE /api/places/<id>/ (only the user who added it),
    /api/places/nearest/?lat=&lng=&radius=&limit=, /api/places/search/?q=&lat=&lng= and
    /api/places/route/?from_lat=&from_lng=&to_lat=&to_lng=&buffer="""
    queryset = Place.objects.select_related("added_by")
    serializer_class = PlaceSerializer
    # settings.py default (IsAuthenticatedOrReadOnly: log in to write) + only your own places
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    filter_backends = [InBBoxFilter]
    bbox_filter_field = "location"
    bbox_filter_include_overlapping = True  # "bboverlaps" (&&), the bbox lookup that works on geography columns

    @action(detail=False)
    def nearest(self, request):
        """Places within `radius` metres of the user, closest first. First imports real places in that circle
        from OpenStreetMap (cached per area, see overpass.py).
        ST_DWithin uses the spatial index to filter, ST_Distance gives the exact distance to sort by."""
        p, here = query_point(request, NearestQuerySerializer)
        overpass.import_places(p["lat"], p["lng"], p["radius"])
        places = (
            Place.objects.filter(location__dwithin=(here, D(m=p["radius"])))
            .annotate(distance=Distance("location", here))
            .order_by("distance")[: p["limit"]]
        )
        return Response(self.get_serializer(places, many=True).data)

    def perform_create(self, serializer):
        serializer.save(added_by=self.request.user)

    @action(detail=False)
    def search(self, request):
        """Places whose name contains `q` (case-insensitive), closest to lat/lng (the map centre) first, max 10.
        Searches the database only, no Overpass import."""
        p, here = query_point(request, SearchQuerySerializer)
        places = (
            Place.objects.filter(name__icontains=p["q"])
            .annotate(distance=Distance("location", here))
            .order_by("distance")[:10]
        )
        return Response(self.get_serializer(places, many=True).data)

    @action(detail=False)
    def route(self, request):
        """A walking route (from OSRM, see routing.py) plus the places within `buffer` metres of it, in the order you
        pass them. ST_DWithin(place, route line) finds them with the spatial index, ST_Distance gives how far off the
        route each one is, and ST_LineLocatePoint how far along it (as a fraction of the line)."""
        params = RouteQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        p = {k: round(v, 5) if isinstance(v, float) else v for k, v in params.validated_data.items()}
        try:
            line, length, duration = routing.walking_route(p["from_lat"], p["from_lng"], p["to_lat"], p["to_lng"])
        except routing.RoutingError as err:
            raise RoutingUnavailable(str(err))
        places = (
            Place.objects.filter(location__dwithin=(line, D(m=p["buffer"])))
            .annotate(
                distance=Distance("location", line),
                # LineLocatePoint needs plain geometry; location is a geography column, hence the cast
                along=LineLocatePoint(line, Cast("location", PointField(srid=4326))),
            )
            .order_by("along")[:100]
        )
        # The search corridor, drawn dashed on the map: the line buffered by `buffer` metres. Buffered in Irish
        # Transverse Mercator (EPSG:2157, units = metres), then back to lat/lng for Leaflet.
        corridor = line.transform(2157, clone=True).buffer(p["buffer"], quadsegs=4)
        corridor.transform(4326)
        return Response({
            "route": {
                "type": "Feature",
                "geometry": json.loads(line.geojson),
                "properties": {"distance_m": round(length), "duration_s": round(duration)},
            },
            "corridor": json.loads(corridor.geojson),
            "places": RoutePlaceSerializer(places, many=True, context={"route_length": length}).data,
        })


class NeighbourhoodViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/neighbourhoods/, /api/neighbourhoods/<id>/ and /api/neighbourhoods/at/?lat=&lng= (geofence)"""
    queryset = Neighbourhood.objects.all()
    serializer_class = NeighbourhoodSerializer

    @action(detail=False)
    def at(self, request):
        """The neighbourhood containing the point (ST_Contains, using the spatial index); 404 outside County Dublin."""
        _, here = query_point(request, PointQuerySerializer)
        # .first(): neighbourhoods may overlap slightly at their edges (see load_neighbourhoods)
        hood = Neighbourhood.objects.filter(boundary__contains=here).first()
        if hood is None:
            raise Http404("Not inside a Dublin neighbourhood")
        return Response(self.get_serializer(hood).data)

    @action(detail=False)
    def stats(self, request):
        """Spatial analytics for the choropleth: each neighbourhood with its place count, area and density,
        all computed by PostGIS in one query:
        - place_count: correlated subquery ST_CoveredBy(place, boundary), which uses the places' GiST index
        - area: ST_Area in Irish Transverse Mercator (EPSG:2157), so it comes out in m²
        - boundary simplified to ~10 m (ST_SimplifyPreserveTopology): plenty for colouring, a fraction of the size"""
        places_inside = Place.objects.filter(location__coveredby=OuterRef("boundary")).order_by().values("pk")
        hoods = Neighbourhood.objects.annotate(
            place_count=Subquery(places_inside.annotate(c=Func("pk", function="COUNT")).values("c")),
            area=Area(Transform("boundary", 2157)),
            outline=SimplifyPreserveTopology("boundary", 0.0001),  # tolerance in degrees, ~10 m in Dublin
        )
        return Response(NeighbourhoodStatsSerializer(hoods, many=True).data)
