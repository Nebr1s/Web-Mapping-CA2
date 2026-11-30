"""Views: the single-page app shell and the REST API for places and neighbourhoods."""
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.http import Http404
from django.shortcuts import render
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework_gis.filters import InBBoxFilter

from . import overpass
from .models import Neighbourhood, Place
from .serializers import NearestQuerySerializer, NeighbourhoodSerializer, PlaceSerializer, PointQuerySerializer


def index(request):
    """The app shell (templates/places/index.html). The map itself is drawn by static/app.js."""
    return render(request, "places/index.html")


def query_point(request, serializer_class):
    """Validate ?lat=&lng=... (400 with field errors on bad input) and return (params, Point)."""
    params = serializer_class(data=request.query_params)
    params.is_valid(raise_exception=True)
    p = params.validated_data
    return p, Point(p["lng"], p["lat"], srid=4326)  # Point takes (x=lng, y=lat)


class PlaceViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/places/ (GeoJSON; ?in_bbox=minLng,minLat,maxLng,maxLat for the map view),
    /api/places/<id>/ and /api/places/nearest/?lat=&lng=&radius=&limit="""
    queryset = Place.objects.all()
    serializer_class = PlaceSerializer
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
