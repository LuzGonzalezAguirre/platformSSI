from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from .naming import fixture_code, revision_label
from .storage import relative_file_path


class NamingTests(SimpleTestCase):
    def test_default_naming(self):
        self.assertEqual(fixture_code("fix_SSI_{sequence:03d}", 1), "fix_SSI_001")
        self.assertEqual(fixture_code("fix_SSI_{sequence:03d}", 1000), "fix_SSI_1000")
        self.assertEqual(revision_label("rev.{revision}", 2), "rev.2")

    def test_invalid_templates(self):
        for value in ["constant", "{sequence.__class__}", "../{sequence}", "{sequence}{sequence}", "{sequence!r}"]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                fixture_code(value, 1)

    def test_relative_names(self):
        self.assertEqual(str(relative_file_path("sub/Base.SLDPRT")), "sub/Base.SLDPRT")
        for value in ["../x", "/x", "a\\b", "C:/x", "a//b", "CON.txt", "x:stream"]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                relative_file_path(value)
