"""The gate's guard on the Python floor (docs/DESIGN.md D12).

Every Python file in the repository must parse as Python 3.9. This catches
syntax such as ``match`` on the sandbox's newer Python; CI runs the suite on
3.9 itself, which also catches library features.
"""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLOOR = (3, 9)
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "build", "dist"}


def python_files(root):
    for path in sorted(root.rglob("*.py")):
        if not SKIP_DIRS.intersection(path.relative_to(root).parts):
            yield path


def parses_at_floor(source, filename="<source>"):
    """Return None if source parses as Python 3.9, else the SyntaxError."""
    try:
        ast.parse(source, filename=filename, feature_version=FLOOR)
    except SyntaxError as exc:
        return exc
    return None


class PythonFloorTest(unittest.TestCase):
    def test_every_file_parses_as_python_3_9(self):
        files = list(python_files(ROOT))
        self.assertIn(Path(__file__).resolve(), files)
        failures = []
        for path in files:
            err = parses_at_floor(path.read_text(encoding="utf-8"), str(path))
            if err is not None:
                failures.append(f"{path.relative_to(ROOT)}:{err.lineno}: {err.msg}")
        self.assertEqual(failures, [], "files that do not parse as Python 3.9")

    def test_guard_rejects_syntax_newer_than_3_9(self):
        newer = "match x:\n    case 1:\n        pass\n"
        self.assertIsNotNone(parses_at_floor(newer))
        self.assertIsNone(parses_at_floor("x = 1\n"))


if __name__ == "__main__":
    unittest.main()
