# Implements: REQ-1, REQ-2, REQ-3, REQ-4, REQ-5, REQ-7, REQ-8, REQ-9, REQ-10, REQ-13, REQ-17, REQ-19, REQ-20, REQ-21, CLS-ChoreCli
'''Entry point: python src/app/main.py <command> [--file PATH] [options].'''

import os
import sys

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
_SRC_DIR = os.path.dirname(_APP_DIR)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from app.chore_cli import ChoreCli  # noqa: E402


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    return ChoreCli().run(arguments)


if __name__ == '__main__':
    sys.exit(main())
