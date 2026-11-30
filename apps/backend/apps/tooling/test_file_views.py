import io
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from django.test import SimpleTestCase
from rest_framework.exceptions import PermissionDenied, ValidationError
from .file_views import checked_image, ensure_active, private_response


class FileViewTests(SimpleTestCase):
    def test_inactive_download_denied(self):
        with self.assertRaises(PermissionDenied):
            ensure_active(SimpleNamespace(is_active=False))
        ensure_active(SimpleNamespace(is_active=True))

    def test_reference_image_validated(self):
        stream = io.BytesIO()
        Image.new("RGB", (4, 4)).save(stream, format="PNG")
        stream.seek(0)
        self.assertEqual(checked_image(stream), ".png")
        self.assertEqual(stream.tell(), 0)

    def test_reference_image_invalid(self):
        with self.assertRaises(ValidationError):
            checked_image(io.BytesIO(b"not an image"))

    def test_private_attachment_headers(self):
        response = private_response(io.BytesIO(b"data"), "design.STL", "application/octet-stream")
        try:
            self.assertIn("attachment", response["Content-Disposition"])
            self.assertEqual(response["Cache-Control"], "private, no-store")
            self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        finally:
            response.close()
