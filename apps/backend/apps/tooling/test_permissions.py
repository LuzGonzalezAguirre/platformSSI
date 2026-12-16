"""Regression tests for access checks before any storage or database action."""
from unittest.mock import patch
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from apps.permissions.drf import HasMappedModulePermission
from . import views, file_views, write_views, area_views, assembly_views

CASES = [
    (assembly_views.AssemblyDownloadView, "GET", "tooling", "view", {"fixture_id": 1}),
    (views.ComponentListView, "GET", "tooling", "view", {"fixture_id": 1}),
    (views.ComponentPreviewView, "GET", "tooling", "view", {"fixture_id": 1}),
    (write_views.CreateComponentView, "POST", "tooling", "create", {"fixture_id": 1}),
    (area_views.AreaSourceView, "GET", "administration", "edit", {}),
    (area_views.AreaCatalogView, "GET", "tooling", "view", {}),
    (area_views.AdminAreasView, "GET", "administration", "edit", {}),
    (area_views.AdminAreasView, "POST", "administration", "edit", {}),
    (area_views.AdminAreaDetailView, "PATCH", "administration", "edit", {"area_id": 1}),
    (area_views.NamingConfigView, "GET", "administration", "edit", {}),
    (area_views.NamingConfigView, "PATCH", "administration", "edit", {}),
    (area_views.NamingConfigPreviewView, "POST", "administration", "edit", {}),
    (views.FixtureListView, "GET", "tooling", "view", {}),
    (views.FixtureDetailView, "GET", "tooling", "view", {"fixture_id": 1}),
    (views.FixtureActivityView, "GET", "tooling", "view", {"fixture_id": 1}),
    (views.SummaryView, "GET", "tooling", "view", {}),
    (views.BusinessUnitsView, "GET", "tooling", "view", {}),
    (views.PartNumbersView, "GET", "tooling", "view", {}),
    (views.NamingPreviewView, "GET", "tooling", "view", {}),
    (write_views.CreateFixtureView, "POST", "tooling", "create", {}),
    (write_views.UpdateFixtureView, "PUT", "tooling", "edit", {"fixture_id": 1}),
    (write_views.CreateRevisionView, "POST", "tooling", "edit", {"fixture_id": 1}),
    (views.FixtureActivationView, "POST", "tooling", "edit", {"fixture_id": 1}),
    (file_views.ReferenceImagesView, "POST", "tooling", "edit", {"fixture_id": 1}),
    (file_views.ReferenceImageRemoveView, "POST", "tooling", "edit", {"fixture_id": 1, "image_id": 1}),
    (file_views.ReferenceImageContentView, "GET", "tooling", "view", {"fixture_id": 1, "image_id": 1}),
    (file_views.RevisionFileDownloadView, "GET", "tooling", "view", {"fixture_id": 1, "revision_id": 1, "file_id": 1}),
    (file_views.RevisionZipDownloadView, "GET", "tooling", "view", {"fixture_id": 1, "revision_id": 1}),
    (views.SettingsView, "GET", "administration", "edit", {}),
    (views.SettingsView, "PATCH", "administration", "edit", {}),
    (views.SettingsPreviewView, "POST", "administration", "edit", {}),
    (views.SettingsStorageTestView, "POST", "administration", "edit", {}),
    (views.SettingsNetworkTestView, "POST", "administration", "edit", {}),
]

class User:
    is_authenticated = True

class ToolingPermissionTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()

    def request(self, method, user=None):
        request = getattr(self.factory, method.lower())("/")
        if user is not None:
            force_authenticate(request, user=user)
        return request

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=False)
    def test_all_endpoints_reject_unauthorized_user(self, check):
        user = User()
        for view, method, module, action, kwargs in CASES:
            with self.subTest(view=view.__name__, method=method):
                response = view.as_view()(self.request(method, user), **kwargs)
                self.assertEqual(response.status_code, 403)
                check.assert_called_with(user, module, action)

    @patch("apps.permissions.drf.PermissionService.has_permission")
    def test_all_endpoints_require_authentication(self, check):
        for view, method, _, _, kwargs in CASES:
            with self.subTest(view=view.__name__, method=method):
                response = view.as_view()(self.request(method), **kwargs)
                self.assertIn(response.status_code, (401, 403))
        check.assert_not_called()

    @patch("apps.permissions.drf.PermissionService.has_permission")
    def test_role_permission_matrix(self, check):
        from types import SimpleNamespace
        for grants in ({}, {"tooling.view"}, {"tooling.view","tooling.create","tooling.edit"}, {"tooling.view","tooling.create","tooling.edit","administration.edit"}):
            check.side_effect = lambda user, module, action: f"{module}.{action}" in grants
            for view, method, module, action, _ in CASES:
                with self.subTest(grants=grants, view=view.__name__, method=method):
                    self.assertIn(HasMappedModulePermission, view.permission_classes)
                    request = SimpleNamespace(user=User(), method=method)
                    self.assertEqual(HasMappedModulePermission().has_permission(request, view()), f"{module}.{action}" in grants)

    @patch("apps.permissions.drf.PermissionService.has_permission", return_value=True)
    def test_no_hard_delete_even_with_all_permissions(self, check):
        for view, _, _, _, kwargs in CASES:
            with self.subTest(view=view.__name__):
                response = view.as_view()(self.request("DELETE", User()), **kwargs)
                self.assertEqual(response.status_code, 403)
        check.assert_not_called()
