# Implements: REQ-1, REQ-2, CLS-AppServer
"""Entry point: python3 src/app/main.py (or PYTHONPATH=src python3 -m app.main)."""

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.app_server import AppServer


def main():
    AppServer().run()


if __name__ == "__main__":
    main()
