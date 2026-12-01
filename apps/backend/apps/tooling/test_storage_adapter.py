import hashlib
import io
from unittest.mock import patch, MagicMock
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from .storage_adapter import configured_root, is_network, open_file, write_file, begin_snapshot
from .views import probe_storage

ROOT = "//server/share/designs"

def response(data):
    obj = MagicMock()
    obj.__enter__.return_value = obj
    obj.json.return_value = data
    return obj

class NetworkStorageTests(SimpleTestCase):
    @patch("apps.tooling.storage_adapter.network_diagnostics")
    def test_network_root_allowlist(self, diagnose):
        diagnose.return_value = {"design": {"path": ROOT, "status": "ok"}}
        self.assertTrue(is_network(ROOT))
        self.assertEqual(configured_root(ROOT.upper(), "design"), ROOT)
        with self.assertRaises(ValidationError):
            configured_root("//server/share/other", "design")

    @patch("apps.tooling.storage_adapter.transfer_request")
    def test_upload_integrity(self, request):
        digest = hashlib.sha256(b"abc").hexdigest()
        request.return_value = response({"size_bytes":3,"sha256":digest})
        self.assertEqual(write_file(ROOT, "design", "fixture/rev1/file.STL", io.BytesIO(b"abc"), "a"*32), (3,digest))
        request.return_value = response({"size_bytes":3,"sha256":"0"*64})
        with self.assertRaises(OSError):
            write_file(ROOT, "design", "fixture/rev1/file.STL", io.BytesIO(b"abc"), "a"*32)

    @patch("apps.tooling.storage_adapter.transfer_request")
    def test_download_integrity(self, request):
        obj = response({})
        obj.iter_content.return_value = [b"abc"]
        request.return_value = obj
        with open_file(ROOT, "design", "fixture/rev1/file.STL", 3, hashlib.sha256(b"abc").hexdigest()) as stream:
            self.assertEqual(stream.read(), b"abc")
        with self.assertRaises(OSError):
            open_file(ROOT, "design", "fixture/rev1/file.STL", 4, None)

    @patch("apps.tooling.storage_adapter.transaction.on_commit")
    @patch("apps.tooling.storage_adapter.operation_request")
    def test_snapshot_lifecycle(self, request, on_commit):
        cleanup = []
        operation = begin_snapshot(ROOT, "fixture/rev1", cleanup)
        request.assert_called_once_with("begin", ROOT, "fixture/rev1", operation)
        on_commit.call_args.args[0]()
        request.assert_called_with("finish", ROOT, "fixture/rev1", operation)
        cleanup[0]()
        request.assert_called_with("abort", ROOT, "fixture/rev1", operation)

    @patch("apps.tooling.views.network_diagnostics")
    def test_probe_network_paths(self, diagnose):
        diagnose.return_value = {"design":{"path":ROOT,"configured":True,"readable":True,"writable":True,"status":"ok"}}
        self.assertEqual(probe_storage(ROOT,"TOOLING_DESIGN_MOUNT")["status"],"ok")
        self.assertEqual(probe_storage("//server/share/other","TOOLING_DESIGN_MOUNT")["status"],"inaccessible")
