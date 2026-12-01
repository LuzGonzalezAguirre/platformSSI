import io
import os
import tempfile
from unittest.mock import patch
from pathlib import Path
from django.test import SimpleTestCase
from django.core.exceptions import ValidationError
from .revision_service import checked_uploads
from .storage import copy_and_hash, allowed_root


class StorageTests(SimpleTestCase):
    def test_duplicate_case_insensitive_paths(self):
        with self.assertRaises(ValidationError):
            checked_uploads([("Base.STL", io.BytesIO(b"a")), ("base.stl", io.BytesIO(b"b"))])

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "test.stl"
            size, digest = copy_and_hash(io.BytesIO(b"abc"), target)
            self.assertEqual(size, 3)
            self.assertEqual(len(digest), 64)
            with self.assertRaises(FileExistsError):
                copy_and_hash(io.BytesIO(b"new"), target)
            self.assertEqual(target.read_bytes(), b"abc")

    def test_mount_boundary(self):
        with tempfile.TemporaryDirectory() as mount, tempfile.TemporaryDirectory() as outside:
            with patch.dict(os.environ, {"TOOLING_DESIGN_MOUNT": mount}):
                self.assertEqual(allowed_root(mount, "TOOLING_DESIGN_MOUNT"), Path(mount).resolve())
                with self.assertRaises(ValidationError):
                    allowed_root(outside, "TOOLING_DESIGN_MOUNT")
