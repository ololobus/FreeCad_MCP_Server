"""Profile preflight must not trust missing, duplicate or escaping paths."""

import tempfile
import unittest
from pathlib import Path

from isolated_freecad import PROFILE_PATHS, validate_profile


class ProfileValidationTests(unittest.TestCase):
    def test_complete_isolated_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            output = "\n".join(f"{key}={root / key}" for key in PROFILE_PATHS)
            validate_profile(root, output)
            for key in PROFILE_PATHS:
                with self.subTest(key=key):
                    with self.assertRaises(RuntimeError):
                        validate_profile(root, output.replace(f"{key}={root / key}", f"{key}={root.parent / key}"))
                    with self.assertRaises(RuntimeError):
                        validate_profile(root, output.replace(f"{key}={root / key}", ""))
                    with self.assertRaises(RuntimeError):
                        validate_profile(root, output + f"\n{key}={root / key}")
