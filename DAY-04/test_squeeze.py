"""Tests for Squeeze. Run with: python3 -m unittest -v"""

import contextlib
import io
import itertools
import os
import random
import tempfile
import unittest
from collections import Counter

import squeeze
from squeeze import SqueezeError, compress, decompress


def codes_as_text(data):
    codes = squeeze.canonical_codes(squeeze.code_lengths(data))
    return {chr(b): f"{code:0{n}b}" for b, (code, n) in codes.items()}


class CodeTests(unittest.TestCase):
    def test_banana_matches_the_example_worked_by_hand(self):
        self.assertEqual(codes_as_text(b"banana"), {"a": "0", "b": "10", "n": "11"})

    def test_banana_packs_into_the_expected_bits(self):
        codes = squeeze.canonical_codes(squeeze.code_lengths(b"banana"))
        # 10 0 11 0 11 0, then seven zeros to fill the second byte
        self.assertEqual(squeeze.pack_bits(b"banana", codes),
                         bytes([0b10011011, 0b00000000]))

    def test_common_bytes_never_get_longer_codes(self):
        data = b"the quick brown fox jumps over the lazy dog, then the end"
        counts, lengths = Counter(data), squeeze.code_lengths(data)
        for a, b in itertools.permutations(counts, 2):
            if counts[a] > counts[b]:
                self.assertLessEqual(lengths[a], lengths[b])

    def test_no_code_is_the_start_of_another(self):
        rng = random.Random(1)
        for _ in range(50):
            data = bytes(int(rng.expovariate(0.1)) % 256 for _ in range(500))
            for a, b in itertools.permutations(codes_as_text(data).values(), 2):
                self.assertFalse(b.startswith(a))

    def test_nothing_shorter_exists(self):
        """Try every possible set of code lengths for small alphabets."""
        rng = random.Random(2)
        for _ in range(60):
            counts = [rng.randint(1, 30) for _ in range(rng.randint(2, 5))]
            data = b"".join(bytes([i]) * n for i, n in enumerate(counts))
            lengths = squeeze.code_lengths(data)
            ours = sum(n * lengths[i] for i, n in enumerate(counts))
            best = min(
                sum(n * length for n, length in zip(counts, choice))
                for choice in itertools.product(range(1, 6), repeat=len(counts))
                if sum(2 ** (5 - length) for length in choice) <= 2 ** 5
            )
            self.assertEqual(ours, best)

    def test_average_is_within_one_bit_of_the_entropy(self):
        rng = random.Random(3)
        for _ in range(50):
            data = bytes(int(rng.expovariate(0.05)) % 256 for _ in range(1000))
            limit, used = squeeze.entropy(data), squeeze.average_bits(data)
            self.assertLessEqual(limit, used + 1e-9)
            self.assertLess(used, limit + 1)


class RoundTripTests(unittest.TestCase):
    def check(self, data):
        self.assertEqual(decompress(compress(data)), data)

    def test_edge_cases(self):
        for data in (b"", b"a", b"aaaaaaaa", b"a" * 10_000, b"ab", bytes(range(256)),
                     bytes(range(256)) * 20, b"\x00\xff" * 500):
            with self.subTest(data=data[:8], size=len(data)):
                self.check(data)

    def test_bangla_text(self):
        self.check("আমি প্রতিদিন নতুন কিছু শিখি। ".encode() * 40)

    def test_every_length_so_every_padding_is_used(self):
        for size in range(400):
            self.check((b"mississippi river " * 30)[:size])

    def test_random_files(self):
        rng = random.Random(4)
        for _ in range(200):
            alphabet = rng.randint(1, 256)
            self.check(bytes(rng.randrange(alphabet)
                             for _ in range(rng.randint(0, 1500))))

    def test_very_uneven_counts_make_long_codes(self):
        # Fibonacci counts give the deepest possible tree.
        a, b, data = 1, 1, b""
        for byte in range(22):
            data += bytes([byte]) * a
            a, b = b, a + b
        self.assertEqual(max(squeeze.code_lengths(data).values()), 21)
        self.check(data)


class SizeTests(unittest.TestCase):
    def test_text_gets_smaller(self):
        data = b"Compression works because some letters are more common. " * 50
        self.assertLess(len(compress(data)), len(data) * 0.6)

    def test_random_data_only_grows_by_the_header(self):
        data = random.Random(5).randbytes(5000)
        self.assertEqual(len(compress(data)), len(data) + squeeze.HEADER.size)


class DamageTests(unittest.TestCase):
    def setUp(self):
        self.blob = compress(b"she sells sea shells by the sea shore " * 5)
        self.assertEqual(self.blob[4], squeeze.HUFFMAN)

    def test_every_single_flipped_bit_is_noticed(self):
        for position in range(len(self.blob)):
            for bit in range(8):
                damaged = bytearray(self.blob)
                damaged[position] ^= 1 << bit
                with self.subTest(position=position, bit=bit):
                    with self.assertRaises(SqueezeError):
                        decompress(bytes(damaged))

    def test_every_cut_is_noticed(self):
        for blob in (self.blob, compress(b"tiny")):
            for size in range(len(blob)):
                with self.subTest(size=size), self.assertRaises(SqueezeError):
                    decompress(blob[:size])

    def test_extra_bytes_are_noticed(self):
        for blob in (self.blob, compress(b"tiny"), compress(b"")):
            with self.assertRaises(SqueezeError):
                decompress(blob + b"\x00")

    def test_impossible_code_tables_are_refused(self):
        for lengths in ({97: 1, 98: 1, 99: 1}, {97: 2, 98: 2}, {97: 0}, {97: 2}):
            table = bytes([len(lengths) - 1])
            for pair in lengths.items():
                table += bytes(pair)
            with self.subTest(lengths=lengths):
                with self.assertRaisesRegex(SqueezeError, "table is damaged"):
                    squeeze.read_table(table + b"\x00")

    def test_random_rubbish_only_raises_our_error(self):
        rng = random.Random(6)
        for _ in range(2000):
            rubbish = rng.randbytes(rng.randint(0, 60))
            head = squeeze.HEADER.pack(squeeze.MAGIC, 1, rng.randint(0, 99), 0)
            with self.assertRaises(SqueezeError):
                decompress(head + rubbish)


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.path = os.path.join(self.folder, "notes.txt")
        self.data = b"hello compression world\n" * 40
        self.write(self.path, self.data)

    def write(self, path, data):
        with open(path, "wb") as file:
            file.write(data)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = squeeze.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_compress_then_decompress(self):
        self.assertEqual(self.run_cli("compress", self.path)[0], 0)
        os.remove(self.path)
        code, out, _ = self.run_cli("decompress", self.path + ".sqz")
        self.assertEqual(code, 0)
        self.assertIn("checksum OK", out)
        self.assertEqual(squeeze.read_file(self.path), self.data)

    def test_existing_files_are_not_replaced_without_force(self):
        self.run_cli("compress", self.path)
        self.write(self.path, b"newer work")
        code, _, err = self.run_cli("decompress", self.path + ".sqz")
        self.assertEqual(code, 2)
        self.assertIn("--force", err)
        self.assertEqual(squeeze.read_file(self.path), b"newer work")
        code, _, _ = self.run_cli("decompress", self.path + ".sqz", "--force")
        self.assertEqual(code, 0)
        self.assertEqual(squeeze.read_file(self.path), self.data)

    def test_damaged_file_writes_nothing(self):
        bad, out_path = self.path + ".sqz", os.path.join(self.folder, "out")
        self.write(bad, compress(self.data)[:-1])
        code, _, err = self.run_cli("decompress", bad, "-o", out_path)
        self.assertEqual(code, 1)
        self.assertIn("Error", err)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["notes.txt", "notes.txt.sqz"])

    def test_missing_file_and_missing_suffix(self):
        self.assertEqual(self.run_cli("compress", "no-such-file")[0], 2)
        self.assertEqual(self.run_cli("decompress", self.path)[0], 2)

    def test_codes_and_compare(self):
        code, out, _ = self.run_cli("codes", self.path)
        self.assertEqual(code, 0)
        self.assertIn("Entropy", out)
        empty = os.path.join(self.folder, "empty")
        self.write(empty, b"")
        self.assertEqual(self.run_cli("codes", empty)[0], 0)
        code, out, _ = self.run_cli("compare", self.path, empty)
        self.assertEqual(code, 0)
        self.assertIn("notes.txt", out)


if __name__ == "__main__":
    unittest.main()
