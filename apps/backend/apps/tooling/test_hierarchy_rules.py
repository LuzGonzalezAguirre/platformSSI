from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from .models import Fixture, FixtureApplication
from .hierarchy import child_preview
from .services import set_fixture_active
from .revision_service import update_fixture, update_component
from .serializers import FixtureDetailSerializer
from .views import FixtureActivationView, ComponentListView
from .write_views import UpdateFixtureView
from .file_views import RevisionZipDownloadView


class HierarchyRulesTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(employee_id="hierarchy-rules")
        self.root = self.make("ROOT-001", 1)
        self.child = self.make("ROOT-001-01", 1, self.root)
        self.nested = self.make("ROOT-001-01-01", 1, self.child)
        self.inactive = self.make("ROOT-001-02", 2, self.root, False)
        self.factory = APIRequestFactory()

    def make(self, code, sequence, parent=None, active=True):
        return Fixture.objects.create(code=code, sequence=sequence, parent=parent, is_active=active,
            name=code, description="Test", revision_template="rev.{revision}", created_by=self.user)

    def toggle(self, obj, active):
        return set_fixture_active(fixture_id=obj.pk, active=active, actor=self.user)

    def call(self, view, method, data=None, **kwargs):
        request = getattr(self.factory, method)("/", data or {}, format="json")
        force_authenticate(request, user=self.user)
        with patch("apps.permissions.drf.PermissionService.has_permission", return_value=True):
            return view.as_view()(request, **kwargs)

    def test_block_and_restore_preserves_own_flags(self):
        self.toggle(self.root, False)
        self.child.refresh_from_db()
        self.assertTrue(self.child.is_active)
        self.assertEqual(FixtureDetailSerializer(self.child).data["blocked_by"]["code"], self.root.code)
        self.assertTrue(self.child.activity.filter(action="ANCESTOR_BLOCKED").exists())
        self.assertEqual(self.root.activity.first().details["affected_descendants"], 2)
        self.toggle(self.root, True)
        self.child.refresh_from_db()
        self.inactive.refresh_from_db()
        self.assertTrue(FixtureDetailSerializer(self.child).data["effective_active"])
        self.assertFalse(self.inactive.is_active)
        self.assertTrue(self.child.activity.filter(action="ANCESTOR_UNBLOCKED").exists())
        self.assertFalse(self.inactive.activity.exists())

    def test_nearest_blocker_and_api_reject_toggle(self):
        self.toggle(self.child, False)
        self.toggle(self.root, False)
        response = self.call(FixtureActivationView, "post", {"is_active": True}, fixture_id=self.child.pk)
        self.assertEqual(response.status_code, 400)
        rows = self.call(ComponentListView, "get", {"tree": "1"}, fixture_id=self.root.pk).data
        nested = next(row for row in rows if row["id"] == self.nested.pk)
        self.assertEqual(nested["blocked_by"]["code"], self.child.code)
        self.toggle(self.root, True)
        self.nested.refresh_from_db()
        self.assertFalse(FixtureDetailSerializer(self.nested).data["effective_active"])

    def test_root_application_change_inherited_and_audited(self):
        application = {"customer_key": "5", "customer_name": "Cummins", "all_clients": False,
            "part_numbers": [{"pn_id": 1, "ssiPN": "35494.2"}], "station": "Final", "equipment_code": "THM-1"}
        update_fixture(fixture_id=self.root.pk, name=self.root.name, description="Test", applications=[application], actor=self.user)
        data = FixtureDetailSerializer(self.nested).data["applications"][0]
        self.assertEqual(data["station"], "Final")
        self.assertEqual(data["equipment_code"], "THM-1")
        self.assertEqual(data["part_numbers"], application["part_numbers"])
        self.assertEqual(FixtureApplication.objects.filter(fixture=self.nested).count(), 0)
        self.assertTrue(self.nested.activity.filter(action="INHERITED_APPLICATIONS_UPDATED").exists())

    def test_identity_and_inherited_applications_rejected(self):
        for payload in ({"parent_id": self.root.pk}, {"code": "OTHER"}, {"applications": []}):
            response = self.call(UpdateFixtureView, "put", {"name": "Child", "description": "Test", "quantity": 1, **payload}, fixture_id=self.child.pk)
            self.assertEqual(response.status_code, 400)
        self.child.refresh_from_db()
        self.child.revision_template = "other.{revision}"
        with self.assertRaises(ValidationError):
            self.child.save()

    def test_counter_uses_existing_sequences_and_never_decreases(self):
        self.assertEqual(child_preview(self.root, 2)[0], 3)
        self.root.last_child_sequence = 8
        self.root.save(update_fields=["last_child_sequence"])
        stale = Fixture.objects.get(pk=self.root.pk)
        stale.last_child_sequence = 2
        stale.name = "Changed"
        stale.save()
        self.root.refresh_from_db()
        self.assertEqual(self.root.last_child_sequence, 8)
        self.assertEqual(child_preview(self.root, 2)[0], 9)

    def test_blocked_download_rejected_before_storage(self):
        self.toggle(self.root, False)
        response = self.call(RevisionZipDownloadView, "get", fixture_id=self.child.pk, revision_id=1)
        self.assertEqual(response.status_code, 403)

    def test_quantity_change_audited_on_parent(self):
        update_component(fixture_id=self.child.pk, name=self.child.name, description="Test", quantity=4, actor=self.user)
        self.assertEqual(self.root.activity.filter(action="COMPONENT_QUANTITY_UPDATED").first().details["after"], 4)
