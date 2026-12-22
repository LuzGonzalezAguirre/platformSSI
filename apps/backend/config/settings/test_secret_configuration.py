import os
import unittest
from unittest.mock import patch

from config.settings.secret_configuration import require_env


class RequiredEnvironmentTests(unittest.TestCase):
    def test_missing_empty_and_whitespace_values_fail(self):
        for value in (None, "", "   "):
            with self.subTest(value=value):
                env = {} if value is None else {"REQUIRED_TEST_VALUE": value}
                with patch.dict(os.environ, env, clear=True):
                    with self.assertRaisesRegex(RuntimeError, "REQUIRED_TEST_VALUE"):
                        require_env("REQUIRED_TEST_VALUE")

    def test_template_placeholder_is_rejected_without_echoing_value(self):
        with patch.dict(os.environ, {"REQUIRED_TEST_VALUE": "replace-with-example"}):
            with self.assertRaises(RuntimeError) as exc:
                require_env("REQUIRED_TEST_VALUE")
            self.assertNotIn("replace-with-example", str(exc.exception))

    def test_configured_value_is_preserved(self):
        with patch.dict(os.environ, {"REQUIRED_TEST_VALUE": "configured value"}):
            self.assertEqual(require_env("REQUIRED_TEST_VALUE"), "configured value")
