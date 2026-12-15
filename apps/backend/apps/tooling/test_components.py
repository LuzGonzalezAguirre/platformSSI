import io
import os
import tempfile
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase
from .models import Fixture, ToolingSettings, ToolingSequence
from .revision_service import create_fixture, create_component, create_revision, update_component
from .hierarchy import child_preview
from .services import set_fixture_active
from .serializers import FixtureDetailSerializer


class ComponentTests(TransactionTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"TOOLING_DESIGN_MOUNT": temp.name})
        env.start()
        self.addCleanup(env.stop)
        ToolingSettings.objects.update_or_create(pk=1, defaults={"design_root": temp.name})
        ToolingSequence.objects.update_or_create(pk=1, defaults={"last_value": 0})
        self.user = get_user_model().objects.create_user(employee_id="component-test")
        self.app = {"customer_key": "", "customer_name": "All Clients", "all_clients": True, "part_numbers": [], "station": "", "equipment_code": ""}
        self.root = create_fixture(name="Root", description="Root", applications=[self.app], actor=self.user, uploads=[], grouping=True)

    def child(self, parent, quantity=2, grouping=False):
        return create_component(parent_id=parent.pk, name="Child", description="Design", quantity=quantity, actor=self.user, grouping=grouping, uploads=[] if grouping else [("Part.STL", io.BytesIO(b"part"))])

    def test_hierarchy_and_quantity(self):
        child = self.child(self.root, grouping=True)
        nested = self.child(child, 4)
        self.assertEqual(nested.code, "fix_SSI_001-01-01")
        self.assertEqual(self.child(self.root).code, "fix_SSI_001-02")
        data = FixtureDetailSerializer(nested).data
        self.assertEqual(data["accumulated_quantity"], "8")
        self.assertEqual(data["applications"][0]["customer_name"], "All Clients")
        self.assertEqual(nested.applications.count(), 0)

    def test_independent_revision(self):
        child = self.child(self.root)
        create_revision(fixture_id=child.pk, base_revision=1, reason="Change", actor=self.user, uploads=[("Part.STL", io.BytesIO(b"new"))], exclude_paths=[])
        self.assertEqual(child.revisions.count(), 2)
        self.assertEqual(self.root.revisions.count(), 1)

    def test_grouping_add_files_later(self):
        self.assertEqual(self.root.revisions.first().files.count(), 0)
        revision = create_revision(fixture_id=self.root.pk, base_revision=1, reason="Design ready", actor=self.user, uploads=[("Base.STL", io.BytesIO(b"base"))], exclude_paths=[])
        self.assertEqual(revision.files.count(), 1)

    def test_preview_and_rollback(self):
        self.assertEqual(child_preview(self.root, 2)[1], "fix_SSI_001-01")
        with self.assertRaises(ValidationError):
            create_component(parent_id=self.root.pk, name="Child", description="Missing file", quantity=1, actor=self.user, uploads=[])
        self.root.refresh_from_db()
        self.assertEqual(self.root.last_child_sequence, 0)
        self.assertEqual(self.child(self.root).code, "fix_SSI_001-01")

    def test_inactive_ancestor(self):
        child = self.child(self.root)
        set_fixture_active(fixture_id=self.root.pk, active=False, actor=self.user)
        with self.assertRaises(ValidationError):
            self.child(child)
        with self.assertRaises(ValidationError):
            update_component(fixture_id=child.pk, name="Blocked", description="Blocked", quantity=3, actor=self.user)
        set_fixture_active(fixture_id=self.root.pk, active=True, actor=self.user)
        self.assertEqual(update_component(fixture_id=child.pk, name="Updated", description="Design", quantity=3, actor=self.user).quantity, 3)
        self.assertEqual(child.revisions.count(), 1)
