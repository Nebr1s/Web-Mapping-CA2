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
        # standing outside The Temple Bar pub
        res = self.client.get(self.URL, {"lat": 53.3456, "lng": -6.2641, "limit": 3})
        self.assertEqual(res.status_code, 200)
        features = res.json()["features"]
        self.assertEqual(len(features), 3)
        distances = [f["properties"]["distance_m"] for f in features]
        self.assertEqual(distances, sorted(distances))
        self.assertEqual(features[0]["properties"]["name"], "The Temple Bar")
        self.assertLess(distances[0], 50)

    def test_radius_excludes_far_places(self):
        # The Brazen Head is ~1.5 km from Trinity College, so a 1 km radius around Trinity must not return it
        res = self.client.get(self.URL, {"lat": 53.3438, "lng": -6.2546, "radius": 1000, "limit": 50})
        names = [f["properties"]["name"] for f in res.json()["features"]]
        self.assertIn("Kehoe's", names)
        self.assertNotIn("The Brazen Head", names)
        self.assertTrue(all(f["properties"]["distance_m"] <= 1000 for f in res.json()["features"]))

    def test_bad_parameters_rejected(self):
        self.assertEqual(self.client.get(self.URL).status_code, 400)
        self.assertEqual(self.client.get(self.URL, {"lat": 95, "lng": 0}).status_code, 400)

    def test_list_is_geojson(self):
        data = self.client.get("/api/places/").json()
        self.assertEqual(data["type"], "FeatureCollection")
        self.assertIsNone(data["features"][0]["properties"]["distance_m"])

    def test_bbox_filter(self):
        # small box around Trinity College: contains Kehoe's, not The Brazen Head
        data = self.client.get("/api/places/", {"in_bbox": "-6.26,53.34,-6.25,53.35"}).json()
        names = {f["properties"]["name"] for f in data["features"]}
        self.assertIn("Kehoe's", names)
        self.assertNotIn("The Brazen Head", names)

    def test_places_read_only(self):
        self.assertEqual(self.client.post("/api/places/", {}).status_code, 403)


class OverpassImportTests(TestCase):
    URL = "/api/places/nearest/"
    AT_TRINITY = {"lat": 53.3438, "lng": -6.2546, "radius": 1000, "limit": 50}
    ELEMENTS = {"elements": [
        {"type": "node", "id": 1, "lat": 53.3440, "lon": -6.2550, "tags": {"amenity": "pub", "name": "Test Pub"}},
        # ways/relations come with a "center" instead of lat/lon
        {"type": "way", "id": 2, "center": {"lat": 53.3445, "lon": -6.2540}, "tags": {"amenity": "fast_food", "name": "Test Chipper"}},
        {"type": "way", "id": 5, "center": {"lat": 53.3436, "lon": -6.2548}, "tags": {"shop": "supermarket", "name": "Test Supermarket"}},
        # not a venue (in case a server returns more than asked): ignored
        {"type": "way", "id": 4, "center": {"lat": 53.3439, "lon": -6.2545}, "tags": {"leisure": "park", "name": "Test Park"}},
        # an OSM copy of a seed place: skipped, the seed already has a description
        {"type": "node", "id": 3, "lat": 53.3412, "lon": -6.2598, "tags": {"amenity": "pub", "name": "Kehoe's"}},
    ]}

    def setUp(self):
        self.post = self.enterContext(mock.patch("places.overpass.post", return_value=json.dumps(self.ELEMENTS).encode()))
        overpass._paused_until = 0.0

    def test_imports_osm_places(self):
        names = [f["properties"]["name"] for f in self.client.get(self.URL, self.AT_TRINITY).json()["features"]]
        self.assertIn("Test Pub", names)
        self.assertIn("Test Chipper", names)
        self.assertNotIn("Test Park", names)
        self.assertEqual(names.count("Kehoe's"), 1)
        self.assertEqual(Place.objects.get(osm_id="way/2").category, "restaurant")
        self.assertEqual(Place.objects.get(osm_id="way/5").category, "supermarket")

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


class DensityStatsTests(TestCase):
    """The choropleth data. The seed migration puts Kehoe's (and other city-centre venues) in the box."""

    def test_counts_area_and_density(self):
        box = Polygon.from_bbox((-6.26, 53.34, -6.25, 53.35))
        Neighbourhood.objects.create(name="Trinity", osm_id=1, boundary=MultiPolygon(box))
        Neighbourhood.objects.create(name="Empty", osm_id=2, boundary=MultiPolygon(Polygon.from_bbox((10, 10, 10.01, 10.01))))
        res = self.client.get("/api/neighbourhoods/stats/")
        self.assertEqual(res.status_code, 200)
        props = {f["properties"]["name"]: f["properties"] for f in res.json()["features"]}
        expected = Place.objects.filter(location__coveredby=box).count()
        self.assertGreater(expected, 0)
        self.assertEqual(props["Trinity"]["place_count"], expected)
        # 0.01° x 0.01° at 53.3° N ≈ 0.665 km x 1.113 km ≈ 0.74 km²
        self.assertAlmostEqual(props["Trinity"]["area_km2"], 0.74, delta=0.02)
        self.assertAlmostEqual(props["Trinity"]["density"], expected / props["Trinity"]["area_km2"], delta=0.1)
        self.assertEqual(props["Empty"]["place_count"], 0)
        self.assertEqual(props["Empty"]["density"], 0)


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


class LoadVenuesTests(TestCase):
    ELEMENTS = {"elements": [
        {"type": "node", "id": 10, "lat": 53.3395, "lon": -6.2375, "tags": {"amenity": "cafe", "name": "Dock Café"}},
    ]}

    def test_load_then_searches_use_the_database(self):
        body = json.dumps(self.ELEMENTS).encode()
        with mock.patch("places.overpass.post", return_value=body) as post:
            call_command("load_venues", stdout=StringIO())
            self.assertEqual(Place.objects.get(osm_id="node/10").name, "Dock Café")
            # a "Near me" search at Grand Canal Dock is inside the county circle: no live Overpass call
            overpass._paused_until = 0.0
            res = self.client.get("/api/places/nearest/", {"lat": 53.3395, "lng": -6.2375, "radius": 1000})
            self.assertIn("Dock Café", [f["properties"]["name"] for f in res.json()["features"]])
            # and a second load is skipped while the first is fresh
            call_command("load_venues", stdout=StringIO())
        self.assertEqual(post.call_count, 1)


def fake_response(content_type, body=b""):
    res = mock.MagicMock()
    res.__enter__.return_value = res
    res.headers.get_content_type.return_value = content_type
    res.read.return_value = body
    return res


class OverpassPostTests(TestCase):
    def test_html_error_page_falls_back_to_next_server(self):
        # a broken mirror answers 200 with an HTML "runtime error" page: treat it as a failure, try the next server
        responses = [fake_response("text/html"), fake_response("application/json", b'{"elements": []}')]
        with mock.patch("urllib.request.urlopen", side_effect=responses) as urlopen:
            self.assertEqual(overpass.post("query", timeout=5), b'{"elements": []}')
        self.assertEqual(urlopen.call_count, 2)


class SearchTests(TestCase):
    URL = "/api/places/search/"

    def test_name_match_closest_first(self):
        Place.objects.create(name="Tesco Far", category="supermarket", location="POINT(-6.40 53.40)")
        Place.objects.create(name="tesco near", category="supermarket", location="POINT(-6.26 53.345)")
        res = self.client.get(self.URL, {"q": "TESCO", "lat": 53.3438, "lng": -6.2546})
        self.assertEqual(res.status_code, 200)
        names = [f["properties"]["name"] for f in res.json()["features"]]
        self.assertEqual(names, ["tesco near", "Tesco Far"])

    def test_bad_parameters_rejected(self):
        self.assertEqual(self.client.get(self.URL, {"q": "t", "lat": 53.3, "lng": -6.2}).status_code, 400)  # too short
        self.assertEqual(self.client.get(self.URL, {"q": "tesco"}).status_code, 400)  # no position


class RouteTests(TestCase):
    """OSRM is mocked: a straight 'route' from Kehoe's (off Grafton St) to The Temple Bar pub, about 580 m."""
    URL = "/api/places/route/"
    TRIP = {"from_lat": 53.3412, "from_lng": -6.2598, "to_lat": 53.3455, "to_lng": -6.2643}
    OSRM = {"code": "Ok", "routes": [{"distance": 580.0, "duration": 420.0, "geometry": {
        "type": "LineString", "coordinates": [[-6.2598, 53.3412], [-6.2643, 53.3455]]}}]}

    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # routes are cached between requests
        self.fetch = self.enterContext(mock.patch("places.routing.fetch", return_value=self.OSRM))

    def test_route_and_places_along_it_in_order(self):
        res = self.client.get(self.URL, {**self.TRIP, "buffer": 50})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["route"]["properties"], {"distance_m": 580, "duration_s": 420})
        places = data["places"]["features"]
        names = [f["properties"]["name"] for f in places]
        self.assertEqual(names[0], "Kehoe's")  # at the start
        self.assertEqual(names[-1], "The Temple Bar")  # at the end
        self.assertNotIn("The Brazen Head", names)  # ~1 km away
        along = [f["properties"]["along_m"] for f in places]
        self.assertEqual(along, sorted(along))
        self.assertTrue(all(f["properties"]["distance_m"] <= 50 for f in places))
        # the dashed corridor drawn on the map: the line buffered by 50 m, so it contains every place found
        from django.contrib.gis.geos import GEOSGeometry
        corridor = GEOSGeometry(json.dumps(data["corridor"]), srid=4326)
        self.assertEqual(corridor.geom_type, "Polygon")
        self.assertTrue(all(corridor.contains(GEOSGeometry(json.dumps(f["geometry"]))) for f in places))

    def test_route_is_cached(self):
        self.client.get(self.URL, {**self.TRIP, "buffer": 50})
        self.client.get(self.URL, {**self.TRIP, "buffer": 300})  # slider moved: same trip, no new OSRM call
        self.assertEqual(self.fetch.call_count, 1)

    def test_routing_down_is_503(self):
        self.fetch.side_effect = OSError("timed out")
        self.assertEqual(self.client.get(self.URL, self.TRIP).status_code, 503)

    def test_bad_parameters_rejected(self):
        self.assertEqual(self.client.get(self.URL, {"from_lat": 53.3}).status_code, 400)
        self.assertEqual(self.client.get(self.URL, {**self.TRIP, "buffer": 5000}).status_code, 400)


class UserPlacesTests(TestCase):
    """Logged-in users add places on the map; only the user who added a place can edit or delete it."""
    URL = "/api/places/"

    def setUp(self):
        from django.contrib.auth.models import User
        # County Dublin for the "inside Dublin" check: a box around the city centre
        Neighbourhood.objects.create(name="Centre", osm_id=1, boundary=MultiPolygon(Polygon.from_bbox((-6.30, 53.33, -6.23, 53.36))))
        self.alice = User.objects.create_user("alice", password="pw-alice-123")
        self.bob = User.objects.create_user("bob", password="pw-bob-123")

    def feature(self, lng=-6.26, lat=53.345, **props):
        return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lng, lat]},
                "properties": {"name": "Alice's Café", "category": "cafe", "description": "Test", **props}}

    def post(self, data):
        return self.client.post(self.URL, data, content_type="application/json")

    def test_logged_out_cannot_add(self):
        self.assertEqual(self.post(self.feature()).status_code, 403)

    def test_add_edit_delete_own_place(self):
        self.client.force_login(self.alice)
        res = self.post(self.feature())
        self.assertEqual(res.status_code, 201)
        place = Place.objects.get(pk=res.json()["id"])
        self.assertEqual((place.added_by, place.name, round(place.location.x, 3)), (self.alice, "Alice's Café", -6.26))
        self.assertEqual(res.json()["properties"]["added_by"], "alice")
        # shows up for everyone in the map view
        self.client.logout()
        names = [f["properties"]["name"] for f in self.client.get(self.URL, {"in_bbox": "-6.27,53.34,-6.25,53.35"}).json()["features"]]
        self.assertIn("Alice's Café", names)
        self.client.force_login(self.alice)
        patch = self.client.patch(f"{self.URL}{place.pk}/", {"type": "Feature", "properties": {"name": "Renamed"}}, content_type="application/json")
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(self.client.delete(f"{self.URL}{place.pk}/").status_code, 204)
        self.assertFalse(Place.objects.filter(pk=place.pk).exists())

    def test_cannot_change_other_peoples_or_osm_places(self):
        place = Place.objects.create(name="Alice's", category="pub", location="POINT(-6.26 53.345)", added_by=self.alice)
        seed = Place.objects.get(name="Kehoe's")  # from the seed migration, nobody owns it
        self.client.force_login(self.bob)
        for p in (place, seed):
            self.assertEqual(self.client.delete(f"{self.URL}{p.pk}/").status_code, 403)
            self.assertEqual(self.client.patch(f"{self.URL}{p.pk}/", {"type": "Feature", "properties": {"name": "x"}},
                                               content_type="application/json").status_code, 403)

    def test_must_be_inside_dublin_and_valid(self):
        self.client.force_login(self.alice)
        res = self.post(self.feature(lng=-8.47, lat=51.90))  # Cork
        self.assertEqual(res.status_code, 400)
        self.assertIn("County Dublin", json.dumps(res.json()))
        self.assertEqual(self.post(self.feature(category="nightclub")).status_code, 400)
        self.assertEqual(self.post(self.feature(name="")).status_code, 400)


class SignupTests(TestCase):
    def test_signup_logs_in(self):
        from django.contrib.auth.models import User
        res = self.client.post("/accounts/signup/", {"username": "newuser", "password1": "a-Long-pass-9876", "password2": "a-Long-pass-9876"})
        self.assertRedirects(res, "/")
        self.assertTrue(User.objects.filter(username="newuser").exists())
        self.assertContains(self.client.get("/"), 'data-user="newuser"')

    def test_bad_signup_shows_errors(self):
        res = self.client.post("/accounts/signup/", {"username": "x", "password1": "123", "password2": "456"})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "invalid-feedback")


class OpeningHoursTests(TestCase):
    """Real opening_hours tags from Dublin venues on OpenStreetMap. 2026-12-07 is a Monday."""

    def hours(self, spec, weekday):
        from datetime import datetime
        from places.opening_hours import today_hours
        return today_hours(spec, datetime(2026, 12, 7 + weekday, 12))

    def test_common_forms(self):
        self.assertEqual(self.hours("Mo-Su 10:00-20:00", 0), "10am–8pm")
        self.assertEqual(self.hours("Tu-Th 12:00-14:30, 17:00-22:00", 1), "12pm–2:30pm, 5pm–10pm")  # two slots
        self.assertEqual(self.hours("Mo-Su 07:00-24:00", 2), "7am–midnight")
        self.assertEqual(self.hours("24/7", 3), "Open 24 hours")

    def test_rules_days_and_overnight(self):
        spec = "Mo-Th 12:00-23:30, Fr-Sa 12:00-01:30, Su 12:00-23:00"  # rules separated by "," before a day
        self.assertEqual(self.hours(spec, 4), "12pm–1:30am")  # Friday, past midnight
        self.assertEqual(self.hours(spec, 6), "12pm–11pm")
        self.assertEqual(self.hours("Mo-Sa 09:00-17:00; Su off", 6), "Closed today")
        self.assertEqual(self.hours("Mo-Fr 09:00-17:00", 5), "Closed today")  # days not mentioned are closed
        self.assertEqual(self.hours("Fr-Mo 18:00-23:00", 0), "6pm–11pm")  # day range wrapping over Sunday
        self.assertEqual(self.hours("PH,Mo-Su 07:00-19:00", 5), "7am–7pm")  # public-holiday code ignored
        self.assertEqual(self.hours("Mo-Th 16:00-22:00+; Sa,Su 14:00-22:00+", 5), "2pm–10pm")  # open end
        self.assertEqual(self.hours("Mo-Fr 12:00-24:00, Fr,Sa 11:00-02:00", 4), "11am–2am")  # later rule wins
        self.assertEqual(self.hours("Mo-Fr 09:00-20:00; Sa, Su 09:00-21:00", 6), "9am–9pm")  # space in day list

    def test_unreadable_is_none(self):
        for spec in ["sunrise-sunset", "Jan-Mar Mo-Fr 09:00-17:00", "Mo-Fr", 'Mo-Fr 09:00-17:00 "by appointment"']:
            self.assertIsNone(self.hours(spec, 0), spec)

    def test_api_returns_hours_today(self):
        Place.objects.create(name="Always Open", category="cafe", location="POINT(-6.26 53.345)", opening_hours="24/7")
        res = self.client.get("/api/places/search/", {"q": "Always Open", "lat": 53.345, "lng": -6.26})
        self.assertEqual(res.json()["features"][0]["properties"]["hours_today"], "Open 24 hours")
        kehoes = self.client.get("/api/places/search/", {"q": "Kehoe", "lat": 53.345, "lng": -6.26}).json()
        self.assertIsNone(kehoes["features"][0]["properties"]["hours_today"])  # seed place, no hours
