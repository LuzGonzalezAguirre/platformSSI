from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from .area_views import AdminAreasView, AdminAreaDetailView, AreaSourceView
from .models import ToolingArea


class AreaSourceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(employee_id="tooling-area-source")
        self.factory = APIRequestFactory()
        self.addCleanup(patch.stopall)
        patch("apps.permissions.drf.PermissionService.has_permission", return_value=True).start()
        patch("apps.tooling.catalog.business_units", return_value=[{"bu_id": 5, "bu_name": "John Deere"}]).start()

    def call(self, view, method, data=None, **kwargs):
        request = getattr(self.factory, method)("/", data or {}, format="json")
        force_authenticate(request, user=self.user)
        return view.as_view()(request, **kwargs)

    def test_source_mapping(self):
        self.assertEqual(self.call(AreaSourceView, "get").data["data"][0]["bu_id"], 5)
        response = self.call(AdminAreasView, "post", {"qwall_bu_id": 5, "prefix": "jd", "name": "Wrong"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["name"], "John Deere")
        self.assertEqual(response.data["prefix"], "JD")
        self.assertEqual(self.call(AdminAreasView, "post", {"qwall_bu_id": 5, "prefix": "OTHER"}).status_code, 400)

    def test_unknown_source(self):
        self.assertEqual(self.call(AdminAreasView, "post", {"qwall_bu_id": 999, "prefix": "JD"}).status_code, 400)

    def test_legacy_mapping_keeps_counter(self):
        area = ToolingArea.objects.create(name="Legacy", prefix="JD", last_value=7)
        response = self.call(AdminAreaDetailView, "patch", {"qwall_bu_id": 5, "prefix": "JD"}, area_id=area.pk)
        self.assertEqual(response.status_code, 200)
        area.refresh_from_db()
        self.assertEqual((area.qwall_bu_id, area.name, area.last_value), (5, "John Deere", 7))
        self.assertEqual(self.call(AdminAreaDetailView, "patch", {"qwall_bu_id": 6}, area_id=area.pk).status_code, 400)
