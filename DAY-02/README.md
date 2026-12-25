# Day 02: Tiny Web Server

A small web server that shares a folder with your browser, written with raw **sockets** instead of a framework or Python's built-in `http.server`.

It shows what happens between typing an address and seeing a page.

## Features

- Serves HTML, CSS, JavaScript, images and any other file
- Handles many visitors at once, one thread each
- Blocks path traversal (`/../secret.txt`) and links that lead outside the folder
- Hides files and folders that start with a dot, such as `.env` and `.git`
- Answers bad requests with the correct HTTP status code
- Listens on `127.0.0.1` only, so other computers cannot connect

## Tech stack

Python 3.9+ (standard library only) and `unittest`. The demo page uses HTML, CSS and JavaScript.

## Installation

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-02
```

There are no packages to install.

## Usage

Share the demo page, then open <http://127.0.0.1:8000>:

```bash
python3 tiny_server.py
```

Share another folder or use another port:

```bash
python3 tiny_server.py path/to/website --port 9000
```

Press `Ctrl+C` to stop. The terminal shows each request:

```text
200  GET /
200  GET /style.css
200  GET /requests.js
404  GET /missing.html
```

To see the raw conversation, run this in a second terminal:

```bash
curl -v http://127.0.0.1:8000/
```

| Status | Meaning |
| --- | --- |
| 200 | Here is the file |
| 301 | The folder's address needs a final `/` |
| 400 | The request is not valid HTTP |
| 403 | The file exists but cannot be opened |
| 404 | Not found, hidden or outside the folder |
| 405 | Only `GET` and `HEAD` are supported |
| 431 | The headers are too large |

## Tests

```bash
python3 -m unittest -v
```

The 18 tests start a real server on a free port and talk to it over sockets. They cover normal pages, errors, path traversal, hidden files, split requests and slow visitors.

## How it works

1. Listen on a port and accept a connection.
2. Start a thread, so other visitors do not wait.
3. Read until the blank line that ends the request headers.
4. Take the method and path from the first line.
5. Work out the real file and check that it is inside the shared folder.
6. Send a status line, headers and the file, then close the connection.

## Limitations

- It is for learning and local previews, not for the public internet.
- There is no HTTPS, caching or limit on the number of threads.
- Every request uses a new connection. Real servers reuse them.
- The timeout restarts whenever data arrives, so a visitor sending one byte at a time can keep a thread busy.

## Learning outcomes

- Opening, reading and closing TCP sockets
- Understanding the text format of HTTP requests and replies
- Handling several connections with threads
- Preventing path traversal by checking where a path really leads
- Testing a network program with real connections

## Future improvements

- Reuse connections with `keep-alive`
- Use a thread pool to limit how many threads run at once
- Let the browser cache files that have not changed

Built with Claude as a coding mentor.
