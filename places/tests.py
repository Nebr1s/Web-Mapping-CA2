"""Tests. Run: `docker compose exec web python manage.py test`.
Django creates a separate empty test database (with PostGIS) and deletes it afterwards, so real data is safe.
The Overpass API is always mocked: tests never touch the network.
"""
import json
from io import StringIO
from unittest import mock

from django.contrib.gis.geos import MultiPolygon, Polygon
from django.core.management import call_command
from django.test import TestCase

from places import overpass
from places.models import FetchedArea, Neighbourhood, Place

NO_RESULTS = json.dumps({"elements": []}).encode()


class PwaTests(TestCase):
    def test_service_worker_served_from_root(self):
        res = self.client.get("/sw.js")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res["Content-Type"], "application/javascript")
        self.assertIn(b"/static/app.js", res.content)

    def test_page_links_manifest(self):
        self.assertContains(self.client.get("/"), 'rel="manifest"')


class NearestTests(TestCase):
    """The seed migration also runs in the test database, so these use the seeded Dublin places."""
    URL = "/api/places/nearest/"

    def setUp(self):
        self.post = self.enterContext(mock.patch("places.overpass.post", return_value=NO_RESULTS))
        overpass._paused_until = 0.0

    def test_closest_first_with_distance(self):
        # standing at the front gate of Trinity College
        res = self.client.get(self.URL, {"lat": 53.3444, "lng": -6.2592, "limit": 3})
        self.assertEqual(res.status_code, 200)
        features = res.json()["features"]
        self.assertEqual(len(features), 3)
        distances = [f["properties"]["distance_m"] for f in features]
        self.assertEqual(distances, sorted(distances))
        self.assertEqual(features[0]["properties"]["name"], "Trinity College Dublin")
        self.assertLess(distances[0], 400)

    def test_radius_excludes_far_places(self):
        # Phoenix Park is ~5 km from Trinity, so a 1 km radius around Trinity must not return it
        res = self.client.get(self.URL, {"lat": 53.3438, "lng": -6.2546, "radius": 1000, "limit": 50})
        names = [f["properties"]["name"] for f in res.json()["features"]]
        self.assertNotIn("Phoenix Park", names)
        self.assertTrue(all(f["properties"]["distance_m"] <= 1000 for f in res.json()["features"]))

    def test_bad_parameters_rejected(self):
        self.assertEqual(self.client.get(self.URL).status_code, 400)
        self.assertEqual(self.client.get(self.URL, {"lat": 95, "lng": 0}).status_code, 400)

    def test_list_is_geojson(self):
        data = self.client.get("/api/places/").json()
        self.assertEqual(data["type"], "FeatureCollection")
        self.assertIsNone(data["features"][0]["properties"]["distance_m"])

    def test_bbox_filter(self):
        # small box around Trinity College: contains Trinity, not Phoenix Park
        data = self.client.get("/api/places/", {"in_bbox": "-6.26,53.34,-6.25,53.35"}).json()
        names = {f["properties"]["name"] for f in data["features"]}
        self.assertIn("Trinity College Dublin", names)
        self.assertNotIn("Phoenix Park", names)

    def test_places_read_only(self):
        self.assertEqual(self.client.post("/api/places/", {}).status_code, 403)


class OverpassImportTests(TestCase):
    URL = "/api/places/nearest/"
    AT_TRINITY = {"lat": 53.3438, "lng": -6.2546, "radius": 1000, "limit": 50}
    ELEMENTS = {"elements": [
        {"type": "node", "id": 1, "lat": 53.3440, "lon": -6.2550, "tags": {"amenity": "pub", "name": "Test Pub"}},
        # ways/relations come with a "center" instead of lat/lon
        {"type": "way", "id": 2, "center": {"lat": 53.3445, "lon": -6.2540}, "tags": {"leisure": "park", "name": "Test Park"}},
        # an OSM copy of a seed place: skipped, the seed already has a description
        {"type": "node", "id": 3, "lat": 53.3412, "lon": -6.2598, "tags": {"amenity": "pub", "name": "Kehoe's"}},
    ]}

    def setUp(self):
        self.post = self.enterContext(mock.patch("places.overpass.post", return_value=json.dumps(self.ELEMENTS).encode()))
        overpass._paused_until = 0.0

    def test_imports_osm_places(self):
        names = [f["properties"]["name"] for f in self.client.get(self.URL, self.AT_TRINITY).json()["features"]]
        self.assertIn("Test Pub", names)
        self.assertIn("Test Park", names)
        self.assertEqual(names.count("Kehoe's"), 1)
        self.assertEqual(Place.objects.get(osm_id="way/2").category, "park")

    def test_area_is_cached(self):
        self.client.get(self.URL, self.AT_TRINITY)
        # a smaller circle inside the first one is served from the database
        self.client.get(self.URL, {**self.AT_TRINITY, "radius": 500})
        self.assertEqual(self.post.call_count, 1)
        # a bigger one is not covered, so it is fetched, and re-imports update instead of duplicating
        self.client.get(self.URL, {**self.AT_TRINITY, "radius": 3000})
        self.assertEqual(self.post.call_count, 2)
        self.assertEqual(Place.objects.filter(osm_id="node/1").count(), 1)

    def test_overpass_down_still_answers(self):
        self.post.side_effect = OSError("HTTP Error 504")
        res = self.client.get(self.URL, self.AT_TRINITY)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["features"])  # the seed places
        self.assertFalse(FetchedArea.objects.exists())  # not cached, so it is retried later
        self.client.get(self.URL, self.AT_TRINITY)
        self.assertEqual(self.post.call_count, 1)  # ...but not straight away (back-off)


class GeofenceTests(TestCase):
    URL = "/api/neighbourhoods/at/"

    def setUp(self):
        # a box around Trinity College
        Neighbourhood.objects.create(
            name="Trinity", osm_id=1, boundary=MultiPolygon(Polygon.from_bbox((-6.26, 53.34, -6.25, 53.35)))
        )

    def test_inside(self):
        res = self.client.get(self.URL, {"lat": 53.3438, "lng": -6.2546})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["properties"]["name"], "Trinity")

    def test_outside_is_404(self):
        self.assertEqual(self.client.get(self.URL, {"lat": 53.6, "lng": -6.19}).status_code, 404)

    def test_bad_parameters_rejected(self):
        self.assertEqual(self.client.get(self.URL, {"lat": "x", "lng": 0}).status_code, 400)


def osm_xml(boxes):
    """A tiny OSM XML file: one closed-way boundary relation per (name, minx, miny, maxx, maxy) box."""
    nodes, ways, rels = [], [], []
    for i, (name, x0, y0, x1, y1) in enumerate(boxes):
        ids = [i * 10 + k + 1 for k in range(4)]
        # +10: GDAL's OSM reader drops nodes at exactly lat/lon 0
        corners = [(x + 10, y + 10) for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]]
        nodes += [f'<node id="{n}" lat="{y}" lon="{x}"/>' for n, (x, y) in zip(ids, corners)]
        refs = "".join(f'<nd ref="{n}"/>' for n in ids + ids[:1])
        ways.append(f'<way id="{i + 1}">{refs}</way>')
        rels.append(
            f'<relation id="{i + 100}"><member type="way" ref="{i + 1}" role="outer"/>'
            f'<tag k="type" v="boundary"/><tag k="boundary" v="administrative"/>'
            f'<tag k="admin_level" v="9"/><tag k="name" v="{name}"/></relation>'
        )
    return f'<?xml version="1.0"?><osm version="0.6">{"".join(nodes + ways + rels)}</osm>'.encode()


class LoadNeighbourhoodsTests(TestCase):
    def test_load_cleans_names_and_drops_overlaps(self):
        xml = osm_xml([
            ("Foo DED 1986", 0, 0, 1, 1),
            ("Foo Ward 1986", 0, 0, 1, 1),  # older edition of the same area: dropped by name
            ("Bar ED", 0, 0, 2, 2),  # bigger area, 25% covered by Foo: dropped as an overlap
            ("Baz Electoral Division", 1, 0, 2, 1),  # touches Foo, doesn't overlap: kept
        ])
        with mock.patch("places.management.commands.load_neighbourhoods.post", return_value=xml):
            call_command("load_neighbourhoods", stdout=StringIO())
        self.assertEqual(set(Neighbourhood.objects.values_list("name", flat=True)), {"Foo", "Baz"})
        # already loaded: a second run is skipped without downloading
        with mock.patch("places.management.commands.load_neighbourhoods.post") as post:
            call_command("load_neighbourhoods", stdout=StringIO())
        post.assert_not_called()
