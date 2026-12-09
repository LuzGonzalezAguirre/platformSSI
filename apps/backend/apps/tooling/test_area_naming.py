from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import transaction
from django.contrib.auth import get_user_model
from .models import ToolingSettings, ToolingArea, ToolingSequence, Fixture
from .area_naming import root_identity, area_code
from .hierarchy import allocate_child_identity


class AreaNamingTests(TestCase):
    def setUp(self):
        self.settings = ToolingSettings.objects.get(pk=1)
        self.jd = ToolingArea.objects.create(name="JD", prefix="JD")
        self.vol = ToolingArea.objects.create(name="Volvo", prefix="VOL")
        self.user = get_user_model().objects.create_user(employee_id="tooling-naming")

    def create(self, area=None):
        number, code, template, selected, scoped = root_identity(self.settings, area.pk if area else None, reserve=True)
        return Fixture.objects.create(sequence=number, code=code, revision_template=template, area=selected,
            uses_area_sequence=scoped, name=code, description="Test", created_by=self.user)

    def test_global_and_area_modes(self):
        self.assertEqual(self.create().code, "fix_SSI_001")
        self.settings.naming_mode = "area"
        self.assertEqual(self.create(self.jd).code, "JD-001")
        self.assertEqual(self.create(self.vol).code, "VOL-001")
        self.settings.naming_mode = "combined"
        self.assertEqual(self.create(self.jd).code, "fix_JD_002")
        self.settings.naming_mode = "global"
        self.assertEqual(self.create(self.vol).code, "fix_SSI_002")

    def test_preview_does_not_reserve(self):
        self.settings.naming_mode = "area"
        self.assertEqual(root_identity(self.settings, self.jd.pk)[1], "JD-001")
        self.jd.refresh_from_db()
        self.assertEqual(self.jd.last_value, 0)

    def test_inactive_area_and_missing(self):
        self.settings.naming_mode = "area"
        self.jd.is_active = False
        self.jd.save()
        for value in (None, self.jd.pk):
            with self.assertRaises(ValidationError):
                root_identity(self.settings, value)

    def test_templates(self):
        for template in ("{area.__class__}-{sequence}", "{area}-{sequence!r}", "{sequence}", "../{area}-{sequence}", "{area:20}-{sequence}"):
            with self.subTest(template=template), self.assertRaises(ValidationError):
                area_code(template, "JD", 1)

    def test_prefix_changes_preserve_old_code(self):
        self.settings.naming_mode = "area"
        first = self.create(self.jd)
        self.jd.prefix = "DEERE"
        self.jd.save()
        self.jd.refresh_from_db()
        self.assertEqual(self.jd.last_value, 1)
        self.assertEqual(self.create(self.jd).code, "DEERE-002")
        first.refresh_from_db()
        self.assertEqual(first.code, "JD-001")

    def test_child_width(self):
        self.settings.child_digits = 3
        self.settings.save()
        root = self.create()
        self.assertEqual(allocate_child_identity(root.pk)[1], "fix_SSI_001-001")

    def test_rollback(self):
        self.settings.naming_mode = "area"
        with self.assertRaises(RuntimeError), transaction.atomic():
            self.create(self.jd)
            raise RuntimeError("rollback")
        self.assertEqual(self.create(self.jd).code, "JD-001")

    def test_allocator_recovers_stale_counter(self):
        self.settings.naming_mode = "area"
        self.assertEqual(self.create(self.jd).code, "JD-001")
        ToolingArea.objects.filter(pk=self.jd.pk).update(last_value=0, prefix="DEERE")
        self.assertEqual(self.create(self.jd).code, "DEERE-002")

    def test_area_serializer_preserves_counter(self):
        from .area_views import AreaSerializer
        self.settings.naming_mode = "area"
        self.create(self.jd)
        serializer = AreaSerializer(self.jd, data={"prefix": "DEERE"}, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()
        self.jd.refresh_from_db()
        self.assertEqual(self.jd.last_value, 1)
        self.assertEqual(self.create(self.jd).code, "DEERE-002")
