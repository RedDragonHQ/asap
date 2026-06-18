#!/usr/bin/env python3
"""Compatibility launcher for the ASAP Band mesh.

Use `python -m asap.run_local_case` for local capability smoke tests, or this
module / `python -m asap.run_band_mesh` to start configured Band agents.
"""
from __future__ import annotations

from asap.run_band_mesh import main


if __name__ == "__main__":
    main()
