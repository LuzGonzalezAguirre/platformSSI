import io
import os
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from django.core.exceptions import ValidationError
from openpyxl import load_workbook
from .models import ToolingSettings, ToolingSequence
from .revision_service import create_fixture, create_component, create_revision
from .services import set_fixture_active
from .assembly_export import export_assembly


class AssemblyExportTests(TransactionTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"TOOLING_DESIGN_MOUNT": temp.name})
        env.start()
        self.addCleanup(env.stop)
        ToolingSettings.objects.update_or_create(pk=1, defaults={"design_root": temp.name})
        ToolingSequence.objects.update_or_create(pk=1, defaults={"last_value": 0})
        self.user = get_user_model().objects.create_user(employee_id="assembly-export")
        app = {"customer_key": "", "customer_name": "All Clients", "all_clients": True, "part_numbers": [], "station": "", "equipment_code": ""}
        self.root = create_fixture(name="Root", description="=1+1", applications=[app], actor=self.user, uploads=[], grouping=True)

    def child(self, parent, qty=2, grouping=False):
        return create_component(parent_id=parent.pk, name="Child", description="Design", quantity=qty,
            actor=self.user, uploads=[] if grouping else [("native/Part.SLDPRT", io.BytesIO(b"original"))], grouping=grouping)

    def export(self, fixture):
        stream, filename = export_assembly(fixture.pk, self.user)
        self.addCleanup(stream.close)
        archive = zipfile.ZipFile(stream)
        self.addCleanup(archive.close)
        return archive, filename

    def test_nested_latest_revisions_bom_and_exclusion(self):
        child = self.child(self.root, 2, True)
        nested = self.child(child, 4)
        inactive = self.child(self.root)
        self.child(inactive)
        set_fixture_active(fixture_id=inactive.pk, active=False, actor=self.user)
        create_revision(fixture_id=nested.pk, base_revision=1, reason="Updated", actor=self.user,
            uploads=[("native/Part.SLDPRT", io.BytesIO(b"latest"))], exclude_paths=[])
        archive, filename = self.export(self.root)
        self.assertEqual(filename, self.root.code + "_rev.1_assembly.zip")
        expected = f"{self.root.code}_rev.1/{child.code}_rev.1/{nested.code}_rev.2/native/Part.SLDPRT"
        self.assertEqual(archive.read(expected), b"latest")
        self.assertEqual(len([name for name in archive.namelist() if "/Design/" in name or "/Components/" in name]), 0)
        self.assertFalse(any(inactive.code in name for name in archive.namelist()))
        book = load_workbook(io.BytesIO(archive.read("BOM.xlsx")))
        self.addCleanup(book.close)
        rows = list(book.active.values)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[3][:8], (2, nested.code, child.code, "Child", "Design", "rev.2", 4, 8))
        self.assertEqual(book.active["E2"].data_type, "s")
        self.assertEqual(rows[3][9], f"{self.root.code}_rev.1/{child.code}_rev.1/{nested.code}_rev.2")
        self.assertEqual(self.root.activity.filter(action="ASSEMBLY_DOWNLOADED").first().details["nodes"], 3)

    def test_subassembly_quantities_are_relative_to_selected_node(self):
        child = self.child(self.root, 3, True)
        self.child(child, 4)
        archive, _ = self.export(child)
        book = load_workbook(io.BytesIO(archive.read("BOM.xlsx")))
        self.addCleanup(book.close)
        rows = list(book.active.values)
        self.assertEqual(rows[1][6:8], (1, 1))
        self.assertEqual(rows[2][6:8], (4, 4))

    def test_grouping_only_export(self):
        archive, _ = self.export(self.root)
        self.assertIn("BOM.xlsx", archive.namelist())
        self.assertEqual(len(archive.namelist()), 2)

    def test_blocked_export(self):
        child = self.child(self.root)
        set_fixture_active(fixture_id=self.root.pk, active=False, actor=self.user)
        with self.assertRaises(ValidationError):
            export_assembly(child.pk, self.user)
        self.assertFalse(child.activity.filter(action="ASSEMBLY_DOWNLOADED").exists())

    def test_corrupt_file_fails_without_audit(self):
        child = self.child(self.root)
        revision = child.revisions.first()
        path = Path(revision.storage_root) / revision.relative_directory / "native/Part.SLDPRT"
        path.write_bytes(b"damaged")
        with self.assertRaises(OSError):
            export_assembly(self.root.pk, self.user)
        self.assertFalse(self.root.activity.filter(action="ASSEMBLY_DOWNLOADED").exists())

    def test_conflicting_native_folder_rejected(self):
        child = self.child(self.root)
        create_revision(fixture_id=self.root.pk, base_revision=1, reason="Native folder", actor=self.user,
            uploads=[(f"{child.code.upper()}_REV.1/part.stl", io.BytesIO(b"parent design"))], exclude_paths=[])
        with self.assertRaises(ValidationError):
            export_assembly(self.root.pk, self.user)
        self.assertFalse(self.root.activity.filter(action="ASSEMBLY_DOWNLOADED").exists())
