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
