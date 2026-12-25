"""Tests for Tiny Web Server. Run with: python3 -m unittest -v

Each test starts a real server on a free port and talks to it over a socket.
"""

import contextlib
import io
import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path

import tiny_server


class ServerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        (base / "secret.txt").write_text("outside")
        # Its name starts with the shared folder's name, to catch a weak check.
        (base / "site-private").mkdir()
        (base / "site-private" / "secret.txt").write_text("outside")

        self.root = base / "site"
        (self.root / "docs").mkdir(parents=True)
        (self.root / "index.html").write_text("<p>home</p>")
        (self.root / "docs" / "index.html").write_text("<p>docs</p>")
        (self.root / "my file.txt").write_text("spaces work")
        (self.root / ".env").write_text("private")

        self.log = []
        # Port 0 asks the operating system for any free port.
        self.listener = socket.create_server((tiny_server.HOST, 0))
        self.address = self.listener.getsockname()
        threading.Thread(
            target=tiny_server.serve,
            args=(self.listener, self.root, self.log.append),
            daemon=True,
        ).start()
        self.addCleanup(self.stop)

    def stop(self):
        # On Linux, shutdown wakes up accept() so the server thread can end.
        # Elsewhere the thread is a daemon and ends with the tests.
        with contextlib.suppress(OSError):
            self.listener.shutdown(socket.SHUT_RDWR)
        self.listener.close()

    def connect(self):
        client = socket.create_connection(self.address, timeout=5)
        self.addCleanup(client.close)
        return client

    def read_reply(self, client):
        """Return (status, headers, body)."""
        data = b""
        while chunk := client.recv(4096):
            data += chunk
        head, body = data.split(b"\r\n\r\n", 1)
        first, *lines = head.decode().split("\r\n")
        return int(first.split()[1]), dict(x.split(": ", 1) for x in lines), body

    def ask(self, path, method="GET", body=b""):
        client = self.connect()
        client.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode() + body)
        return self.read_reply(client)

    # Normal pages

    def test_home_page(self):
        status, headers, body = self.ask("/")
        self.assertEqual((status, body), (200, b"<p>home</p>"))
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(headers["Content-Length"], str(len(body)))

    def test_encoded_name_and_query(self):
        self.assertEqual(self.ask("/my%20file.txt?v=2")[2], b"spaces work")

    def test_large_binary_file_arrives_unchanged(self):
        data = os.urandom(3_000_000)
        (self.root / "photo.png").write_bytes(data)
        status, headers, body = self.ask("/photo.png")
        self.assertEqual((status, headers["Content-Type"]), (200, "image/png"))
        self.assertTrue(body == data)

    def test_head_sends_headers_only(self):
        status, headers, body = self.ask("/", method="HEAD")
        self.assertEqual((status, headers["Content-Length"], body), (200, "11", b""))
        self.assertEqual(self.ask("/nope", method="HEAD")[2], b"")

    def test_folder_redirects_to_final_slash(self):
        status, headers, _ = self.ask("/docs")
        self.assertEqual((status, headers["Location"]), (301, "/docs/"))
        self.assertEqual(self.ask("/docs/")[2], b"<p>docs</p>")

    def test_redirect_cannot_leave_the_site(self):
        self.assertEqual(self.ask("//docs")[1]["Location"], "/docs/")

    # Errors

    def test_missing_page(self):
        self.assertEqual(self.ask("/nope.html")[0], 404)
        self.assertEqual(self.ask("/" + "a" * 5000)[0], 404)

    def test_other_methods_are_refused(self):
        status, headers, _ = self.ask("/", method="POST", body=b"x" * 200_000)
        self.assertEqual((status, headers["Allow"]), (405, "GET, HEAD"))

    def test_nonsense_is_a_bad_request(self):
        client = self.connect()
        client.sendall(b"hello\r\n\r\n")
        self.assertEqual(self.read_reply(client)[0], 400)

    def test_endless_headers_are_refused(self):
        client = self.connect()
        client.sendall(b"GET / HTTP/1.1\r\nX: " + b"a" * 20_000)
        self.assertEqual(self.read_reply(client)[0], 431)

    # Security

    def test_path_traversal_is_blocked(self):
        for path in (
            "/../secret.txt",
            "/%2e%2e/secret.txt",
            "/..%2fsecret.txt",
            "/docs/../../secret.txt",
            "/../site-private/secret.txt",
            "/" + quote_all(str(self.root.parent / "secret.txt")),
        ):
            with self.subTest(path=path):
                status, _, body = self.ask(path)
                self.assertEqual(status, 404)
                self.assertNotIn(b"outside", body)

    def test_links_out_of_the_folder_are_blocked(self):
        (self.root / "link.txt").symlink_to(self.root.parent / "secret.txt")
        self.assertEqual(self.ask("/link.txt")[0], 404)

    def test_hidden_files_are_private(self):
        (self.root / "settings.txt").symlink_to(self.root / ".env")
        for path in ("/.env", "/%2eenv", "/settings.txt"):
            self.assertEqual(self.ask(path)[0], 404, path)

    # Sockets and threads

    def test_request_split_into_pieces(self):
        client = self.connect()
        for piece in (b"GE", b"T / HTTP/1.1\r", b"\nHost: x\r\n\r", b"\n"):
            client.sendall(piece)
            threading.Event().wait(0.02)  # give each piece time to arrive alone
        self.assertEqual(self.read_reply(client)[0], 200)

    def test_silent_visitor_does_not_block_others(self):
        self.connect()  # connects, then says nothing
        self.assertEqual(self.ask("/")[0], 200)

    def test_log_escapes_control_codes(self):
        self.ask("/%1b[31mred")
        self.assertEqual(self.log, ["404  GET /\\x1b[31mred"])


class CommandTests(unittest.TestCase):
    def run_main(self, *args):
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            return tiny_server.main(list(args)), errors.getvalue()

    def test_missing_folder_returns_two(self):
        self.assertEqual(self.run_main("no-such-folder")[0], 2)

    def test_busy_port_returns_two(self):
        with socket.create_server((tiny_server.HOST, 0)) as other:
            port = str(other.getsockname()[1])
            code, errors = self.run_main(".", "--port", port)
        self.assertEqual(code, 2)
        self.assertIn("cannot use port", errors)


def quote_all(text):
    """Percent-encode every character, including "/"."""
    return "".join(f"%{byte:02x}" for byte in text.encode())


if __name__ == "__main__":
    unittest.main()
