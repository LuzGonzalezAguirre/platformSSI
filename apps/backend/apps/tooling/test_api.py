from unittest.mock import patch
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from apps.tooling.views import BusinessUnitsView, PartNumbersView, SettingsView


class FakeUser:
    is_authenticated = True


class CatalogAPITests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=True)
    @patch("apps.tooling.catalog.business_units", return_value=[{"bu_id": 1, "bu_name": "Example"}])
    def test_bu_catalog(self, catalog_mock, permission_mock):
        request = self.factory.get("/")
        force_authenticate(request, user=FakeUser())
        response = BusinessUnitsView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"][0]["bu_id"], 1)
        permission_mock.assert_called_with(request.user if hasattr(request, "user") else response.renderer_context["request"].user, "tooling", "view")

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=True)
    def test_pn_requires_bu(self, _):
        request = self.factory.get("/")
        force_authenticate(request, user=FakeUser())
        self.assertEqual(PartNumbersView.as_view()(request).status_code, 400)

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=False)
    def test_settings_forbidden(self, permission_mock):
        request = self.factory.get("/")
        user = FakeUser()
        force_authenticate(request, user=user)
        self.assertEqual(SettingsView.as_view()(request).status_code, 403)
        permission_mock.assert_called_with(user, "administration", "edit")
