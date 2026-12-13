#!/usr/bin/env python3
"""Local preview that rebuilds when you edit the data, so you can check everything by hand.

  python plumbing-kb/scripts/dev_server.py [--port 8000]

Open http://localhost:8000, edit any file in data/ or site/, refresh the page. Every request
checks file times and rebuilds dist/ if something changed. If validation fails, the error is
shown in the terminal and the last good build keeps being served.
"""
from __future__ import annotations

import argparse
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # plumbing-kb/
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_dist  # noqa: E402
from validate_kb import validate  # noqa: E402

WATCH = ("data", "site", "schema")
_last = {"stamp": None}


def stamp() -> float:
    return max((f.stat().st_mtime for d in WATCH for f in (ROOT / d).rglob("*") if f.is_file()), default=0.0)


def rebuild_if_changed() -> None:
    now = stamp()
    if now == _last["stamp"]:
        return
    errors, warnings = validate()
    if errors:
        print("\nVALIDATION FAILED, serving the last good build:")
        for e in errors:
            print("  ERROR", e)
        _last["stamp"] = now
        return
    build_dist.build()
    _last["stamp"] = now
    print(f"rebuilt ({len(warnings)} warning(s))")


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        rebuild_if_changed()
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):  # keep the terminal quiet
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    rebuild_if_changed()
    handler = partial(Handler, directory=str(ROOT / "dist"))
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as srv:
        print(f"Serving http://localhost:{args.port}  (edit data/ or site/, then refresh). Ctrl+C to stop.")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
