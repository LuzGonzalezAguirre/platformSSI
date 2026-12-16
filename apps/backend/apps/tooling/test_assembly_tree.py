from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from .models import Fixture
from .views import FixtureListView, ComponentListView, SummaryView


class AssemblyTreeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(employee_id="tooling-tree")
        self.root = self.make("ROOT-001", 1)
        self.child = self.make("ROOT-001-01", 1, self.root)
        self.nested = self.make("ROOT-001-01-01", 1, self.child)
        self.other = self.make("ROOT-002", 2)
        self.factory = APIRequestFactory()

    def make(self, code, sequence, parent=None):
        return Fixture.objects.create(code=code, sequence=sequence, parent=parent, name=code,
            description="Assembly test", revision_template="rev.{revision}", created_by=self.user)

    def call(self, view, params=None, **kwargs):
        request = self.factory.get("/", params or {})
        force_authenticate(request, user=self.user)
        with patch("apps.permissions.drf.PermissionService.has_permission", return_value=True):
            response = view.as_view()(request, **kwargs)
        self.assertEqual(response.status_code, 200)
        return response.data

    def test_catalog_and_summary_roots_only(self):
        result = self.call(FixtureListView)
        rows = result["results"] if isinstance(result, dict) else result
        self.assertEqual({row["id"] for row in rows}, {self.root.pk, self.other.pk})
        self.assertEqual(self.call(SummaryView)["total"], 2)

    def test_search_descendant_returns_root(self):
        result = self.call(FixtureListView, {"search": self.nested.code})
        rows = result["results"] if isinstance(result, dict) else result
        self.assertEqual([row["id"] for row in rows], [self.root.pk])

    def test_tree_includes_descendants_and_effective_status(self):
        self.child.is_active = False
        self.child.save(update_fields=["is_active"])
        rows = self.call(ComponentListView, {"tree": "1"}, fixture_id=self.root.pk)
        self.assertEqual([row["id"] for row in rows], [self.child.pk, self.nested.pk])
        self.assertFalse(rows[0]["effective_active"])
        self.assertFalse(rows[1]["effective_active"])
        self.assertEqual(rows[1]["parent"], self.child.pk)

    def test_direct_children_api_preserved(self):
        rows = self.call(ComponentListView, fixture_id=self.root.pk)
        self.assertEqual([row["id"] for row in rows], [self.child.pk])

    def test_download_availability_uses_latest_revision(self):
        from .models import FixtureRevision, RevisionFile
        first = FixtureRevision.objects.create(fixture=self.child, number=1, label="rev.1", reason="Initial", storage_root="", relative_directory="", created_by=self.user)
        RevisionFile.objects.create(revision=first, relative_path="part.stl", path_key="part.stl", size_bytes=1, sha256="a"*64)
        rows = self.call(ComponentListView, {"tree": "1"}, fixture_id=self.root.pk)
        self.assertTrue(rows[0]["has_design_files"])
        self.assertFalse(rows[1]["has_design_files"])
        FixtureRevision.objects.create(fixture=self.child, number=2, label="rev.2", reason="Grouping", storage_root="", relative_directory="", created_by=self.user)
        rows = self.call(ComponentListView, {"tree": "1"}, fixture_id=self.root.pk)
        self.assertFalse(rows[0]["has_design_files"])

    def test_breadcrumbs_follow_parent_links(self):
        from .views import FixtureDetailView
        data = self.call(FixtureDetailView, fixture_id=self.nested.pk)
        self.assertEqual([node["id"] for node in data["breadcrumbs"]], [self.root.pk, self.child.pk, self.nested.pk])
        self.assertEqual(data["breadcrumbs"][-1]["code"], self.nested.code)
        root = self.call(FixtureDetailView, fixture_id=self.root.pk)
        self.assertEqual([node["id"] for node in root["breadcrumbs"]], [self.root.pk])

    def test_tree_includes_searchable_description(self):
        self.nested.description = "Special support"
        self.nested.save(update_fields=["description"])
        rows = self.call(ComponentListView, {"tree": "1"}, fixture_id=self.root.pk)
        self.assertEqual(rows[1]["description"], "Special support")
