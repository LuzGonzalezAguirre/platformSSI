import tempfile
import unittest
from pathlib import Path
from storage import (probe, safe_path, checked_root, begin_revision, finish_revision, exclusive_upload, MARKER, valid_image_path)

class StorageTests(unittest.TestCase):
    def test_read_write_cleanup(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(probe(root)["status"], "ok")
            self.assertEqual(list(Path(root).iterdir()), [])
    def test_missing(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(probe(str(Path(root) / "missing"))["status"], "inaccessible")
    def test_unconfigured(self):
        self.assertEqual(probe("")["status"], "unconfigured")

class TransferTests(unittest.TestCase):
    def test_image_paths(self):
        for ext in ("jpg", "png", "webp", "gif"):
            self.assertTrue(valid_image_path(["fix_SSI_001", "a"*32+"."+ext]))
        self.assertFalse(valid_image_path(["fix_SSI_001", "a"*32+".exe"]))
        self.assertFalse(valid_image_path(["fix_SSI_001", "a"*32+"Xpng"]))
        self.assertFalse(valid_image_path(["fix_SSI_001", "sub", "a"*32+".png"]))

    def test_paths_stay_inside_root(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            root = Path(root)
            for invalid in ("../other", "a/../b", "/file", "a\\\\file", "CON.txt", "a/.TOOLING-INCOMPLETE", "a/file:stream"):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    safe_path(root, invalid)
            with self.assertRaises(ValueError):
                checked_root(str(root), outside)
            self.assertEqual(safe_path(root, "fixture/revision/file.STL"), root.resolve(strict=True) / "fixture/revision/file.STL")

    def test_no_overwrite_and_owner_only_rollback(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            relative = "fixture/rev1"
            operation = "a" * 32
            begin_revision(root, relative, operation)
            target = safe_path(root, relative + "/sub/file.STL")
            with exclusive_upload(target) as stream:
                stream.write(b"original")
            with self.assertRaises(FileExistsError):
                with exclusive_upload(target) as stream:
                    stream.write(b"bad")
            with self.assertRaises(ValueError):
                finish_revision(root, relative, "b" * 32, abort=True)
            self.assertEqual(target.read_bytes(), b"original")
            finish_revision(root, relative, operation)
            self.assertFalse((root / relative / MARKER).exists())
            with self.assertRaises(FileNotFoundError):
                finish_revision(root, relative, operation, abort=True)
            self.assertEqual(target.read_bytes(), b"original")

    def test_incomplete_upload_and_snapshot_cleanup(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            operation = "c" * 32
            begin_revision(root, "fixture/rev1", operation)
            target = safe_path(root, "fixture/rev1/file.STL")
            with self.assertRaises(OSError):
                with exclusive_upload(target) as stream:
                    stream.write(b"partial")
                    raise OSError("interrupted")
            self.assertFalse(target.exists())
            finish_revision(root, "fixture/rev1", operation, abort=True)
            self.assertFalse((root / "fixture/rev1").exists())

if __name__ == "__main__":
    unittest.main()
