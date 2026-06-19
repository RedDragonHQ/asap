"""Public CLI wrapper for the ASAP Agent Extension Kit scaffold tool."""
from __future__ import annotations

from .extension_kit.scaffold_agent import main


if __name__ == "__main__":
    raise SystemExit(main())
