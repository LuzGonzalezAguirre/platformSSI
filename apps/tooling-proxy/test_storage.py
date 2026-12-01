import tempfile
import unittest
from pathlib import Path
from storage import probe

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

if __name__ == "__main__":
    unittest.main()
