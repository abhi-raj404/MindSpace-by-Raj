"""Vercel Python Serverless Function entrypoint for MindSpace."""

from __future__ import annotations

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import db  # noqa: E402
from server import MindSpaceHandler  # noqa: E402

db.init_db()


class handler(MindSpaceHandler):
    """Vercel expects a `handler` class subclassing BaseHTTPRequestHandler."""
    pass
