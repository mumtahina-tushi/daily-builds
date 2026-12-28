#!/usr/bin/env python3
"""Squeeze: make files smaller with Huffman coding, and get every bit back.

Usage:
    python3 squeeze.py compress notes.txt         writes notes.txt.sqz
    python3 squeeze.py decompress notes.txt.sqz   writes notes.txt
    python3 squeeze.py codes notes.txt            show the code for each byte
    python3 squeeze.py compare FILE [FILE ...]    compare with the limit and zlib

Exit codes: 0 = success, 1 = damaged or invalid .sqz file, 2 = could not run.
"""

import argparse
import heapq
import math
import os
import struct
import sys
import tempfile
import zlib
from collections import Counter

SUFFIX = ".sqz"
MAGIC = b"SQZ1"

# Header: magic, method, original size, CRC32 of the original data.
HEADER = struct.Struct(">4sBQI")
STORED = 0  # the data is kept as it is, because Huffman would not help
HUFFMAN = 1


class SqueezeError(Exception):
    """The compressed data is damaged or is not a Squeeze file."""


# ---------------------------------------------------------------- 1. codes


def code_lengths(data):
    """Build the Huffman tree and return {byte: number of bits}."""
    counts = Counter(data)
    if len(counts) == 1:
        return {next(iter(counts)): 1}  # a lone byte still needs one bit

    # Each heap item is (count, tie_breaker, bytes in this part of the tree).
    heap = [(count, byte, [byte]) for byte, count in counts.items()]
    heapq.heapify(heap)
    lengths = dict.fromkeys(counts, 0)
    tie_breaker = 256
    while len(heap) > 1:
        count_a, _, bytes_a = heapq.heappop(heap)
        count_b, _, bytes_b = heapq.heappop(heap)
        joined = bytes_a + bytes_b
        for byte in joined:  # everything under the new parent moves down
            lengths[byte] += 1
        heapq.heappush(heap, (count_a + count_b, tie_breaker, joined))
        tie_breaker += 1
    return lengths


def canonical_codes(lengths):
    """Turn {byte: length} into {byte: (code, length)}.

    Codes are handed out in a fixed order (short first, then by byte value),
    so the lengths alone are enough to rebuild exactly the same codes later.
    """
    codes = {}
    code = previous = 0
    for length, byte in sorted((n, b) for b, n in lengths.items()):
        code <<= length - previous
        codes[byte] = (code, length)
        code += 1
        previous = length
    return codes


# ----------------------------------------------------------------- 2. bits


def pack_bits(data, codes):
    """Replace each byte with its code and pack the bits into bytes."""
    out = bytearray()
    buffer = bits = 0
    for byte in data:
        code, length = codes[byte]
        buffer = (buffer << length) | code
        bits += length
        while bits >= 8:
            bits -= 8
            out.append(buffer >> bits)
            buffer &= (1 << bits) - 1
    if bits:  # fill the last byte with zeros on the right
        out.append(buffer << (8 - bits))
    return bytes(out)


def unpack_bits(packed, codes, size):
    """Read `size` bytes back from the packed bits."""
    # A leading 1 keeps codes such as 0 and 00 apart: they become 10 and 100.
    table = {(1 << length) | code: byte for byte, (code, length) in codes.items()}
    out = bytearray()
    node = 1
    for position, value in enumerate(packed):
        for shift in range(7, -1, -1):
            node = (node << 1) | ((value >> shift) & 1)
            if node in table:
                out.append(table[node])
                node = 1
                if len(out) == size:
                    leftover = value & ((1 << shift) - 1)
                    if leftover or position != len(packed) - 1:
                        raise SqueezeError("there is extra data after the end")
                    return bytes(out)
    raise SqueezeError("the data ends too early")


# ---------------------------------------------------------- 3. file format


def compress(data):
    """Return `data` in the Squeeze format."""
    method, body = STORED, data
    if data:
        lengths = code_lengths(data)
        table = bytes([len(lengths) - 1])
        for byte, length in sorted(lengths.items()):
            table += bytes([byte, length])
        packed = table + pack_bits(data, canonical_codes(lengths))
        if len(packed) < len(data):
            method, body = HUFFMAN, packed
    return HEADER.pack(MAGIC, method, len(data), zlib.crc32(data)) + body


def read_table(body):
    """Read and check the code table. Return (lengths, packed bits)."""
    if not body:
        raise SqueezeError("the code table is missing")
    end = 1 + 2 * (body[0] + 1)
    if len(body) < end:
        raise SqueezeError("the code table is cut short")
    pairs = list(zip(body[1:end:2], body[2:end:2]))
    lengths = dict(pairs)
    if len(lengths) != len(pairs) or 0 in lengths.values():
        raise SqueezeError("the code table is damaged")

    # In a full tree the shares 1/2**length add up to exactly 1. More means
    # the codes overlap, less means some bits lead nowhere.
    longest = max(lengths.values())
    total = sum(1 << (longest - length) for length in lengths.values())
    if total != 1 << longest and list(lengths.values()) != [1]:
        raise SqueezeError("the code table is damaged")
    return lengths, body[end:]


def decompress(blob):
    """Return the original data, or raise SqueezeError."""
    if not blob.startswith(MAGIC):
        raise SqueezeError("this is not a Squeeze file")
    if len(blob) < HEADER.size:
        raise SqueezeError("the header is cut short")
    _, method, size, checksum = HEADER.unpack_from(blob)
    body = blob[HEADER.size:]

    if method == STORED:
        data = body
    elif method == HUFFMAN:
        lengths, packed = read_table(body)
        data = unpack_bits(packed, canonical_codes(lengths), size)
    else:
        raise SqueezeError("this file uses an unknown method")

    if len(data) != size or zlib.crc32(data) != checksum:
        raise SqueezeError("the checksum does not match, so the file is damaged")
    return data


# --------------------------------------------------------- 4. measurements


def entropy(data):
    """Smallest possible average bits per byte when bytes are coded one by one."""
    total = len(data)
    return sum(n / total * math.log2(total / n) for n in Counter(data).values())


def average_bits(data):
    """Average bits per byte that our Huffman codes really use."""
    lengths = code_lengths(data)
    return sum(n * lengths[byte] for byte, n in Counter(data).items()) / len(data)


# --------------------------------------------------------- 5. command line


def write_file(path, data, force):
    """Write to a temporary file first, so a crash never leaves half a file."""
    if os.path.exists(path) and not force:
        raise FileExistsError(f"{path} already exists. Use --force to replace it.")
    folder = os.path.dirname(os.path.abspath(path))
    handle, temporary = tempfile.mkstemp(dir=folder, prefix=".squeeze-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        umask = os.umask(0)
        os.umask(umask)
        os.chmod(temporary, 0o666 & ~umask)  # mkstemp makes private files
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def read_file(path):
    with open(path, "rb") as file:
        return file.read()


def change(before, after):
    """Describe a change in size in words."""
    if not before or before == after:
        return "no change in size"
    percent = abs(before - after) / before * 100
    return f"{percent:.1f}% {'smaller' if after < before else 'bigger'}"


def run_compress(args):
    data = read_file(args.file)
    blob = compress(data)
    if decompress(blob) != data:  # never trust a compressor that can't go back
        raise SqueezeError("the self-check failed, so nothing was written")
    output = args.output or args.file + SUFFIX
    write_file(output, blob, args.force)
    print(f"{output}: {len(data):,} -> {len(blob):,} bytes "
          f"({change(len(data), len(blob))})")


def run_decompress(args):
    output = args.output
    if not output:
        if not args.file.endswith(SUFFIX) or os.path.basename(args.file) == SUFFIX:
            raise ValueError(f"the name does not end in {SUFFIX}, "
                             "so choose a name with -o")
        output = args.file[: -len(SUFFIX)]
    data = decompress(read_file(args.file))
    write_file(output, data, args.force)
    print(f"{output}: {len(data):,} bytes restored, checksum OK")


def byte_name(byte):
    return repr(chr(byte)) if byte < 128 else f"0x{byte:02x}"


def run_codes(args):
    data = read_file(args.file)
    if not data:
        print("The file is empty, so there are no codes.")
        return
    counts = Counter(data)
    codes = canonical_codes(code_lengths(data))
    print(f"{'byte':>6}  {'count':>8}  bits  code")
    for byte, (code, length) in sorted(codes.items(), key=lambda c: c[1][::-1]):
        print(f"{byte_name(byte):>6}  {counts[byte]:>8,}  {length:>4}  "
              f"{code:0{length}b}")
    print(f"\nPlain file : 8.000 bits per byte\n"
          f"Huffman    : {average_bits(data):.3f}\n"
          f"Entropy    : {entropy(data):.3f} (the limit for this method)")


def run_compare(args):
    print(f"{'file':<24} {'original':>10} {'limit':>10} {'squeeze':>10} {'zlib':>10}")
    for path in args.files:
        data = read_file(path)
        limit = math.ceil(entropy(data) * len(data) / 8) if data else 0
        print(f"{os.path.basename(path)[:24]:<24} {len(data):>10,} {limit:>10,} "
              f"{len(compress(data)):>10,} {len(zlib.compress(data, 9)):>10,}")


def build_parser():
    parser = argparse.ArgumentParser(description="Compress files with Huffman coding.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (
        ("compress", run_compress, "make a file smaller"),
        ("decompress", run_decompress, "restore the original file"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("file")
        command.add_argument("-o", "--output", help="name of the new file")
        command.add_argument("--force", action="store_true",
                             help="replace the new file if it already exists")
        command.set_defaults(run=run)
    command = commands.add_parser("codes", help="show the code for each byte")
    command.add_argument("file")
    command.set_defaults(run=run_codes)
    command = commands.add_parser("compare", help="compare with the limit and zlib")
    command.add_argument("files", nargs="+")
    command.set_defaults(run=run_compare)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except SqueezeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
