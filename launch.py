"""Candidate entry for an authorized installation; NOT /sdcard/main.py."""

import sys


def main() -> None:
    root = "/sdcard/sixpoint_app"
    if root not in sys.path:
        sys.path.insert(0, root)
    from sixpoint.board import launch

    launch(root)


if __name__ == "__main__":
    main()
