"""Frozen EXE / module entry — opens the GUI by default."""

from __future__ import annotations

import sys


def main() -> None:
    # Double-click EXE → GUI. With CLI args, behave like the console entrypoint.
    if len(sys.argv) > 1:
        from iphonephotosync.cli import main as cli_main

        raise SystemExit(cli_main())
    from iphonephotosync.gui import run_gui

    run_gui()


if __name__ == "__main__":
    main()
