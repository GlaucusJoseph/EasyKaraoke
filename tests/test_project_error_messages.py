"""Tests for project error localization helper."""

import unittest

from src.core.project_errors import ProjectError, ProjectErrorCode
from src.ui.project_error_messages import format_project_error


class TestFormatProjectError(unittest.TestCase):
    def test_none_is_unknown(self):
        self.assertEqual(format_project_error(lambda s: s, None), "Unknown error")

    def test_dir_not_found_includes_path(self):
        err = ProjectError(ProjectErrorCode.DIR_NOT_FOUND, {"path": "/tmp/x"})
        msg = format_project_error(lambda s: s, err)
        self.assertIn("/tmp/x", msg)
        self.assertIn("does not exist", msg)

    def test_version_too_old(self):
        err = ProjectError(
            ProjectErrorCode.VERSION_TOO_OLD,
            {"version": "0.5", "min_version": "1.0"},
        )
        msg = format_project_error(lambda s: s, err)
        self.assertIn("0.5", msg)
        self.assertIn("1.0", msg)


if __name__ == "__main__":
    unittest.main()
