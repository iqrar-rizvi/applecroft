#!/usr/bin/env python3
"""Serves the page on this computer only: python serve.py, then open http://localhost:8000"""
import functools
import http.server
from pathlib import Path

handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(Path(__file__).resolve().parent / "site"))
print("Serving site/ at http://localhost:8000  (Ctrl+C to stop)")
http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()
