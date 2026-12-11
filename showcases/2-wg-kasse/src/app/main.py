# Implements: REQ-1, REQ-2, REQ-3, CLS-Server
"""Entry point: python3 src/app/main.py"""

import os
import sys

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

try:  # pragma: no cover - depends on whether this runs as a script or a module
    from .server import Server
except ImportError:  # pragma: no cover
    from server import Server


if __name__ == "__main__":
    Server.main()
