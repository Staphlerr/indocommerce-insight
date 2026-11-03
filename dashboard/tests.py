from django.test import SimpleTestCase
from django.urls import reverse


class PageTests(SimpleTestCase):
    def test_demo_pages_render_without_database_records(self):
        for name in ("dashboard:overview", "analytics:sales", "analytics:shipping", "transactions:list"):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Demo Data")

    def test_navigation_links_are_present(self):
        response = self.client.get(reverse("dashboard:overview"))
        for name in ("dashboard:overview", "analytics:sales", "analytics:shipping", "transactions:list"):
            self.assertContains(response, reverse(name))
