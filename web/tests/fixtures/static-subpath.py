"""Serve a copy of the production build under the static fallback path, on the port given."""

import signal
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory


def stop(_signal, _frame):
    raise SystemExit


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, stop)
    with TemporaryDirectory() as root:
        copytree("dist", Path(root, "every-heir"))
        handler = partial(SimpleHTTPRequestHandler, directory=root)
        with ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), handler) as server:
            server.serve_forever()
