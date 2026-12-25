#!/usr/bin/env python3
"""Tiny Web Server: share a folder over HTTP using only raw sockets.

Usage:
    python3 tiny_server.py [folder] [--port 8000]

Then open http://127.0.0.1:8000 in a browser. Press Ctrl+C to stop.
"""

import argparse
import mimetypes
import socket
import sys
import threading
from http import HTTPStatus
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, unquote

HOST = "127.0.0.1"  # this computer only: nobody else on the Wi-Fi can connect
MAX_HEADER_SIZE = 16_384  # bytes
MAX_LEFTOVER = 1_000_000  # bytes of an unwanted request body we will throw away
TIMEOUT = 5  # seconds to wait for a silent browser


class HTTPError(Exception):
    """Raised when a request should be answered with an error page."""

    def __init__(self, status):
        super().__init__(status)
        self.status = HTTPStatus(status)


class Request(NamedTuple):
    method: str
    path: str


def read_head(connection):
    """Read from the socket until the blank line that ends the headers."""
    data = b""
    # TCP is a stream: one recv may return half a request, so keep reading.
    while b"\r\n\r\n" not in data:
        if len(data) > MAX_HEADER_SIZE:
            raise HTTPError(431)
        chunk = connection.recv(4096)
        if not chunk:  # an empty result means the browser hung up
            if data:
                raise HTTPError(400)
            return None  # it connected but never asked for anything
        data += chunk
    return data.split(b"\r\n\r\n", 1)[0]


def parse_request(head):
    """Turn b'GET /a%20b?x=1 HTTP/1.1...' into Request('GET', '/a b')."""
    first_line = head.split(b"\r\n", 1)[0].decode("latin-1")
    parts = first_line.split(" ")
    if len(parts) != 3 or not parts[2].startswith("HTTP/1."):
        raise HTTPError(400)
    method, target, _version = parts
    if not target.startswith("/"):
        raise HTTPError(400)
    # Drop the ?query first, then decode, because %3F is a "?" in a file name.
    path = unquote(target.split("?", 1)[0])
    if "\0" in path:
        raise HTTPError(400)
    return Request(method, path)


def find_file(root, url_path):
    """Return the real file or folder for a URL path, or raise a 404."""
    root = root.resolve()
    try:
        # resolve() works out every ".." and follows links, so we compare
        # where the path really leads, not what it looks like.
        target = (root / url_path.lstrip("/")).resolve()
    except (OSError, RuntimeError):
        raise HTTPError(404) from None
    if not target.is_relative_to(root):
        raise HTTPError(404)

    # Names starting with a dot (.env, .git) are private. Check the name that
    # was asked for and the real one, since a link can have a different name.
    names = [*url_path.split("/"), *target.relative_to(root).parts]
    if any(name.startswith(".") for name in names):
        raise HTTPError(404)

    try:
        exists = target.exists()
    except OSError:  # for example, a name that is too long
        exists = False
    if not exists:
        raise HTTPError(404)
    return target


def build_head(status, headers):
    """Create the status line and headers, ending with a blank line."""
    lines = [f"HTTP/1.1 {status.value} {status.phrase}"]
    lines += [f"{name}: {value}" for name, value in headers.items()]
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1")


def send_message(connection, status, send_body=True, **extra):
    """Send a short HTML page, used for errors and redirects."""
    body = f"<h1>{status.value} {status.phrase}</h1>\n".encode()
    headers = {
        "Content-Type": "text/html; charset=utf-8",
        "Content-Length": len(body),
        "Connection": "close",
        **extra,
    }
    connection.sendall(build_head(status, headers) + (body if send_body else b""))


def send_file(connection, path, send_body):
    """Send a file without loading all of it into memory."""
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if content_type.startswith("text/"):
        content_type += "; charset=utf-8"
    try:
        file = path.open("rb")
    except OSError:
        raise HTTPError(403) from None
    with file:
        headers = {
            "Content-Type": content_type,
            # The browser needs the exact size to know when the file ends.
            "Content-Length": path.stat().st_size,
            "Connection": "close",
        }
        connection.sendall(build_head(HTTPStatus.OK, headers))
        if send_body:
            connection.sendfile(file)


def respond(connection, root, request):
    """Answer one valid request and return the status that was sent."""
    if request.method not in ("GET", "HEAD"):
        raise HTTPError(405)
    send_body = request.method == "GET"  # HEAD asks for the headers only
    target = find_file(root, request.path)

    if target.is_dir():
        if not request.path.endswith("/"):
            # Without the final "/", links inside the page would break. The
            # address is rebuilt from the real folder, so it stays on this site.
            folder = target.relative_to(root.resolve()).as_posix()
            status = HTTPStatus.MOVED_PERMANENTLY
            send_message(connection, status, send_body, Location=f"/{quote(folder)}/")
            return status
        target = find_file(root, request.path + "index.html")

    if not target.is_file():
        raise HTTPError(404)
    send_file(connection, target, send_body)
    return HTTPStatus.OK


def finish(connection):
    """Say "no more data", then let the browser finish what it was sending.

    Closing while its data is still arriving can destroy our own reply.
    """
    connection.shutdown(socket.SHUT_WR)
    leftover = 0
    while leftover < MAX_LEFTOVER:
        chunk = connection.recv(4096)
        if not chunk:
            break
        leftover += len(chunk)


def handle_connection(connection, root, log=print):
    """Read one request, answer it and close. Runs in its own thread."""
    label = "(unreadable request)"
    with connection:
        connection.settimeout(TIMEOUT)
        try:
            try:
                head = read_head(connection)
                if head is None:
                    return
                request = parse_request(head)
                # ascii() stops a strange path from writing control codes
                # into the terminal.
                label = ascii(f"{request.method} {request.path}")[1:-1]
                status = respond(connection, root, request)
            except HTTPError as error:
                status = error.status
                extra = {"Allow": "GET, HEAD"} if status == 405 else {}
                is_head = label.startswith("HEAD ")
                send_message(connection, status, not is_head, **extra)
            log(f"{status.value}  {label}")
            finish(connection)
        except OSError:
            pass  # the browser went silent or left: nothing more to send


def serve(listener, root, log=print):
    """Accept connections for ever, giving each one its own thread."""
    while True:
        try:
            connection, _address = listener.accept()
        except OSError:
            return  # the listening socket was closed
        threading.Thread(
            target=handle_connection, args=(connection, root, log), daemon=True
        ).start()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Share a folder over HTTP.")
    parser.add_argument("folder", nargs="?", default="site", help="folder to share")
    parser.add_argument("--port", type=int, default=8000, help="default: 8000")
    args = parser.parse_args(argv)

    root = Path(args.folder)
    if not root.is_dir():
        print(f"Error: {root} is not a folder", file=sys.stderr)
        return 2
    try:
        listener = socket.create_server((HOST, args.port))
    except (OSError, OverflowError) as error:
        print(f"Error: cannot use port {args.port}: {error}", file=sys.stderr)
        return 2

    with listener:
        port = listener.getsockname()[1]
        print(f"Sharing {root.resolve()}", flush=True)
        print(f"Open http://{HOST}:{port}  (Ctrl+C to stop)", flush=True)
        try:
            serve(listener, root, log=lambda line: print(line, flush=True))
        except KeyboardInterrupt:
            print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
