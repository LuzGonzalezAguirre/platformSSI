import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase
from .models import ToolingSettings, ToolingSequence, Fixture
from .revision_service import create_fixture, create_revision
from .services import set_fixture_active


class WorkflowTests(TransactionTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {"TOOLING_DESIGN_MOUNT": self.temp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        ToolingSettings.objects.update_or_create(pk=1, defaults={"design_root": self.temp.name})
        ToolingSequence.objects.update_or_create(pk=1, defaults={"last_value": 0})
        self.user = get_user_model().objects.create_user(employee_id="tooling-test")
        self.app = {"customer_key": "", "customer_name": "All Clients", "all_clients": True,
                    "part_numbers": [], "station": "", "equipment_code": ""}

    def create(self):
        return create_fixture(name="Test", description="Fixture test", applications=[self.app],
                              actor=self.user, uploads=[("Base.STL", io.BytesIO(b"base")), ("Sub/Support.STL", io.BytesIO(b"old"))])

    def test_history_is_immutable(self):
        fixture = self.create()
        first = fixture.revisions.get(number=1)
        second = create_revision(fixture_id=fixture.pk, base_revision=1, reason="Change", actor=self.user,
                                 uploads=[("Sub/Support.STL", io.BytesIO(b"new"))], exclude_paths=[])
        self.assertEqual(fixture.code, "fix_SSI_001")
        self.assertEqual(second.number, 2)
        self.assertEqual((Path(first.storage_root) / first.relative_directory / "Sub/Support.STL").read_bytes(), b"old")
        self.assertEqual((Path(second.storage_root) / second.relative_directory / "Sub/Support.STL").read_bytes(), b"new")
        self.assertEqual((Path(second.storage_root) / second.relative_directory / "Base.STL").read_bytes(), b"base")
        third = create_revision(fixture_id=fixture.pk, base_revision=2, reason="Exclude", actor=self.user,
                                uploads=[], exclude_paths=["Base.STL"])
        self.assertEqual(third.files.count(), 1)
        self.assertEqual(first.files.count(), 2)

    def test_inactive_rejects_revision(self):
        fixture = self.create()
        set_fixture_active(fixture_id=fixture.pk, active=False, actor=self.user)
        with self.assertRaises(ValidationError):
            create_revision(fixture_id=fixture.pk, base_revision=1, reason="Change", actor=self.user,
                            uploads=[("Base.STL", io.BytesIO(b"new"))], exclude_paths=[])
        self.assertEqual(fixture.revisions.count(), 1)

    def test_failed_registration_does_not_consume_sequence(self):
        with self.assertRaises(ValidationError):
            create_fixture(name="Test", description="Test", applications=[self.app], actor=self.user, uploads=[])
        self.assertEqual(Fixture.objects.count(), 0)
        self.assertEqual(ToolingSequence.objects.get(pk=1).last_value, 0)
