from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Fixture, ToolingArea
from .hierarchy import allocate_child_identity, effectively_active, root_fixture


class HierarchyTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(employee_id="tooling-hierarchy")
        self.root = self.make("JD-001", 1)

    def make(self, code, sequence, **kwargs):
        return Fixture.objects.create(code=code, sequence=sequence, name=code,
            description="Test", revision_template="rev.{revision}", created_by=self.user, **kwargs)

    def child(self, parent, quantity=1):
        with transaction.atomic():
            number, code, template = allocate_child_identity(parent.pk)
            return self.make(code, number, parent=parent, quantity=quantity)

    def test_multilevel_and_scoped_sequences(self):
        child = self.child(self.root, 4)
        nested = self.child(child)
        second = self.child(self.root)
        self.assertEqual((child.code, nested.code, second.code),
                         ("JD-001-01", "JD-001-01-01", "JD-001-02"))
        self.assertEqual(root_fixture(nested), self.root)
        self.assertEqual(child.quantity, 4)
        self.assertEqual(nested.sequence, child.sequence)

    def test_area_scopes(self):
        jd = ToolingArea.objects.create(name="John Deere", prefix="JD")
        vol = ToolingArea.objects.create(name="Volvo", prefix="VOL")
        self.make("JD-AREA-001", 1, area=jd, uses_area_sequence=True)
        self.make("VOL-001", 1, area=vol, uses_area_sequence=True)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make("OTHER-001", 1, area=jd, uses_area_sequence=True)

    def test_constraints(self):
        for code, number, kwargs in [
            ("ROOT-DUP", 1, {}),
            ("ZERO", 2, {"quantity": 0}),
            ("ROOT-QTY", 2, {"quantity": 2}),
            ("NO-AREA", 2, {"uses_area_sequence": True}),
            ("jd-001", 2, {}),
        ]:
            with self.subTest(code=code), self.assertRaises(IntegrityError), transaction.atomic():
                self.make(code, number, **kwargs)
        self.child(self.root)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.make("OTHER-CHILD", 1, parent=self.root)

    def test_immutable_identity(self):
        child = self.child(self.root)
        child.parent = None
        with self.assertRaises(ValidationError):
            child.save()
        child.refresh_from_db()
        child.code = "OTHER"
        with self.assertRaises(ValidationError):
            child.save()

    def test_inactive_ancestor_and_no_reuse(self):
        child = self.child(self.root)
        nested = self.child(child)
        self.root.is_active = False
        self.root.save(update_fields=["is_active"])
        nested.refresh_from_db()
        self.assertFalse(effectively_active(nested))
        with self.assertRaises(ValidationError):
            allocate_child_identity(child.pk)
        self.root.is_active = True
        self.root.save(update_fields=["is_active"])
        child.is_active = False
        child.save(update_fields=["is_active"])
        self.assertEqual(self.child(self.root).code, "JD-001-02")

    def test_allocation_rollback(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            allocate_child_identity(self.root.pk)
            raise RuntimeError("Registration failed")
        self.assertEqual(self.child(self.root).sequence, 1)
