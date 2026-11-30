"""Views: the single-page app shell and the REST API for places."""
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import D
from django.shortcuts import render
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Place
from .serializers import NearestQuerySerializer, PlaceSerializer


def index(request):
    """The app shell (templates/places/index.html). The map itself is drawn by static/app.js."""
    return render(request, "places/index.html")


class PlaceViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/places/ (all places, GeoJSON), /api/places/<id>/, /api/places/nearest/?lat=&lng="""
    queryset = Place.objects.all()
    serializer_class = PlaceSerializer

    @action(detail=False)
    def nearest(self, request):
        """Places within `radius` metres of the user, closest first.
        ST_DWithin uses the spatial index to filter, ST_Distance gives the exact distance to sort by."""
        params = NearestQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)  # 400 with field errors on bad input
        p = params.validated_data
        here = Point(p["lng"], p["lat"], srid=4326)  # Point takes (x=lng, y=lat)
        places = (
            Place.objects.filter(location__dwithin=(here, D(m=p["radius"])))
            .annotate(distance=Distance("location", here))
            .order_by("distance")[: p["limit"]]
        )
        return Response(self.get_serializer(places, many=True).data)
