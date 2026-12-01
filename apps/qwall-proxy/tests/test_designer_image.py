"""Regression tests for the Q-Wall Designer binary image signature check."""
import base64
import os
import sys
import types
import unittest
from unittest.mock import patch

from fastapi import HTTPException

sys.modules.setdefault("pyodbc", types.ModuleType("pyodbc"))
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

with patch.dict(os.environ, {
    "QWALL_PROXY_TOKEN": "test-token",
    "QWALL_DB_CONN_STR": "test-connection",
}):
    from designer_router import picture


class PictureTests(unittest.TestCase):
    def test_accepts_jpeg_and_png_signatures(self):
        for raw in (bytes.fromhex("ffd8ffe000"), bytes.fromhex("89504e470d0a1a0a00")):
            with self.subTest(raw=raw):
                self.assertEqual(picture(base64.b64encode(raw).decode()), raw)

    def test_rejects_unsupported_format_and_escaped_signatures(self):
        for raw in (b"GIF89a", b"\\xff\\xd8\\xff", b"\\x89PNG\\r\\n\\x1a\\n"):
            with self.subTest(raw=raw):
                with self.assertRaises(HTTPException) as error:
                    picture(base64.b64encode(raw).decode())
                self.assertEqual(error.exception.status_code, 422)
                self.assertEqual(error.exception.detail, "Only JPEG or PNG images are supported")

    def test_rejects_invalid_base64(self):
        with self.assertRaises(HTTPException) as error:
            picture("not valid base64!")
        self.assertEqual(error.exception.status_code, 422)
        self.assertEqual(error.exception.detail, "Invalid base64 image")

    def test_rejects_empty_and_oversized_images(self):
        for raw in (b"", bytes.fromhex("ffd8ff") + b"x" * (15 * 1024 * 1024)):
            with self.subTest(length=len(raw)):
                with self.assertRaises(HTTPException) as error:
                    picture(base64.b64encode(raw).decode())
                self.assertEqual(error.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
