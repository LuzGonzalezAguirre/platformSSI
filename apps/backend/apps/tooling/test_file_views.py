import io
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from django.test import SimpleTestCase
from rest_framework.exceptions import PermissionDenied, ValidationError
from .file_views import checked_image, ensure_active, private_response, individual_download_name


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

    def test_individual_export_download_names(self):
        for name in ("Base.STL", "part.3mf", "guide.STEP", "guide.stp", "part.IGS", "part.iges"):
            with self.subTest(name=name):
                self.assertEqual(individual_download_name("fix_SSI_001", "rev.2", "sub/" + name),
                                 "fix_SSI_001_rev.2_" + name)

    def test_native_and_unknown_names_are_preserved(self):
        for name in ("Base.SLDPRT", "Assembly.sldasm", "Drawing.SLDDRW", "mesh.obj", "mesh.mtl", "custom.xyz"):
            with self.subTest(name=name):
                self.assertEqual(individual_download_name("fix_SSI_001", "rev.2", name), name)

    def test_download_header_exposed(self):
        response = private_response(io.BytesIO(b"data"), "fix_SSI_001_rev.2_Base.STL", "application/octet-stream")
        try:
            self.assertIn("fix_SSI_001_rev.2_Base.STL", response["Content-Disposition"])
            self.assertEqual(response["Access-Control-Expose-Headers"], "Content-Disposition")
        finally:
            response.close()
