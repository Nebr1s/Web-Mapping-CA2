"""Tests. Run: `docker compose exec web python manage.py test`.
Django creates a separate empty test database (with PostGIS) and deletes it afterwards, so real data is safe.
"""
from django.test import TestCase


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

    def test_places_read_only(self):
        self.assertEqual(self.client.post("/api/places/", {}).status_code, 403)
