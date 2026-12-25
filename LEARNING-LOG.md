# Learning Log

## Day 01: Push Guard (2026-12-24)

**Project:** [A command-line tool that finds secrets before they are pushed](DAY-01/)

**New topics:** Python, regular expressions, automated tests, exit codes, Git hooks

**Key ideas**

- A regular expression describes the shape of text, so one pattern can find many different keys.
- An exit code tells other programs what happened. Git cancels a commit when a pre-commit hook returns anything except 0.
- The staged copy of a file can differ from the copy on disk, so a commit check must read the staged one.
- A security tool should report where a secret is without printing it.

**Questions to review**

1. Why does `--staged` read files through Git instead of opening them from disk?
2. What would go wrong if the tool always returned exit code 0?
3. Why do the tests build fake keys from smaller pieces?

## Day 02: Tiny Web Server (2026-12-25)

**Project:** [A web server built from raw sockets](DAY-02/)

**New topics:** Networking, TCP sockets, HTTP, threads, path traversal

**Key ideas**

- TCP delivers a stream of bytes, not messages. One read may return half a request, so keep reading until the blank line that ends the headers.
- HTTP is structured text: a first line, headers, a blank line and then the body.
- A thread for each connection stops one slow visitor from blocking everyone else.
- Check where a path really leads, not what it looks like. `/site-private` starts with `/site` but is a different folder.

**Link to Day 01:** Push Guard stops secrets from reaching GitHub. This server refuses to share files such as `.env`.

**Questions to review**

1. Why does the server read in a loop instead of calling `recv` once?
2. What would the browser do if `Content-Length` were too large?
3. Why is `path.startswith(root)` not a safe way to check a folder?
