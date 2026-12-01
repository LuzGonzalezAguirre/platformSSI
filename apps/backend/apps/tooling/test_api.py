from unittest.mock import patch
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from apps.tooling.views import BusinessUnitsView, PartNumbersView, SettingsView, SettingsPreviewView, SettingsStorageTestView, probe_storage
import os
import tempfile
from pathlib import Path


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

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=False)
    def test_settings_actions_forbidden(self, permission_mock):
        for view in (SettingsPreviewView, SettingsStorageTestView):
            request = self.factory.post("/", {}, format="json")
            user = FakeUser()
            force_authenticate(request, user=user)
            self.assertEqual(view.as_view()(request).status_code, 403)
            permission_mock.assert_called_with(user, "administration", "edit")

    def test_storage_probe_and_cleanup(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            with patch.dict(os.environ, {"TOOLING_DESIGN_MOUNT": root}):
                self.assertEqual(probe_storage(root, "TOOLING_DESIGN_MOUNT")["status"], "ok")
                self.assertEqual(list(Path(root).iterdir()), [])
                self.assertEqual(probe_storage(outside, "TOOLING_DESIGN_MOUNT")["status"], "inaccessible")
                self.assertEqual(probe_storage("", "TOOLING_DESIGN_MOUNT")["status"], "unconfigured")


    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=False)
    def test_network_diagnostics_forbidden(self, permission_mock):
        from apps.tooling.views import SettingsNetworkTestView
        request = self.factory.post("/", {}, format="json")
        force_authenticate(request, user=FakeUser())
        self.assertEqual(SettingsNetworkTestView.as_view()(request).status_code, 403)

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=True)
    @patch("apps.tooling.proxy_client.network_diagnostics", return_value={"design": {"status": "ok"}, "images": {"status": "ok"}})
    def test_network_diagnostics(self, diagnostic_mock, permission_mock):
        from apps.tooling.views import SettingsNetworkTestView
        request = self.factory.post("/", {}, format="json")
        force_authenticate(request, user=FakeUser())
        response = SettingsNetworkTestView.as_view()(request)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["design"]["status"], "ok")
        diagnostic_mock.assert_called_once_with()

    def test_proxy_unconfigured(self):
        from apps.tooling.proxy_client import network_diagnostics, StorageProxyUnavailable
        with patch.dict(os.environ, {"TOOLING_PROXY_URL": "", "TOOLING_PROXY_TOKEN": ""}):
            with self.assertRaises(StorageProxyUnavailable):
                network_diagnostics()
