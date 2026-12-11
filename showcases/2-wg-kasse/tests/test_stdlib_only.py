"""Tests that the package runs on a plain standard Python 3 installation.

REQ-27 only the standard library is used: no third-party packages, no pip install step.
"""

import ast
import sys
from pathlib import Path

import pytest

import app


APP_DIR = Path(app.__file__).resolve().parent
LOCAL_MODULES = {path.stem for path in APP_DIR.glob("*.py")} | {"app"}


def test_req_27_app_imports_only_standard_library_modules():
    """REQ-27: every top-level import of the app package resolves to the standard library or the package itself."""
    stdlib = getattr(sys, "stdlib_module_names", None)
    if stdlib is None:  # pragma: no cover - Python < 3.10
        pytest.skip("sys.stdlib_module_names is not available")

    external = {}
    for path in sorted(APP_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:  # relative import inside the package
                    continue
                names = [node.module] if node.module else []
            else:
                continue
            for name in names:
                top_level = name.split(".")[0]
                if top_level not in stdlib and top_level not in LOCAL_MODULES:
                    external.setdefault(top_level, set()).add(path.name)

    assert external == {}, "third-party imports found: %r" % (external,)


def test_req_27_all_modules_are_importable_with_the_standard_library_only():
    """REQ-27: the modules can be imported without installing anything."""
    import app.calculators  # noqa: F401
    import app.database  # noqa: F401
    import app.errors  # noqa: F401
    import app.expense_app  # noqa: F401
    import app.models  # noqa: F401
    import app.request_handler  # noqa: F401
    import app.server  # noqa: F401
