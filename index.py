"""Vercel entrypoint for the Memory Allocation Visualizer.

Vercel's Python runtime looks for a top-level ``app`` object in a root-level
``index.py``/``app.py``/``main.py`` (and a few other names). The real FastAPI
application lives in ``backend/main.py``; this module only puts that folder on
``sys.path`` so its flat ``from simulation import ...`` import resolves, then
re-exports the app unchanged.
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from main import app  # noqa: E402

__all__ = ["app"]
