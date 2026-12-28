# Day 04: Squeeze, a file compressor

A command-line tool that makes files smaller with Huffman coding, then restores them exactly, bit for bit.

The goal is to answer one question: **how can a file get smaller without losing anything?**

```text
$ python3 squeeze.py compress ../DAY-03/kotha.py -o kotha.sqz
kotha.sqz: 31,839 -> 18,045 bytes (43.3% smaller)
```

## The concept: short codes for common bytes

Normally every byte takes 8 bits, whether it is a common `e` or a rare `z`. Huffman coding gives common bytes short codes and rare bytes long ones.

Take `banana`, where `a` appears 3 times, `n` twice and `b` once:

1. Put the letters in a queue, rarest first.
2. Join the two rarest, `b` and `n`, into one group with a count of 3.
3. Join that group with `a`. Everything is now in one tree.
4. Each step down the tree adds one bit, so `a` gets 1 bit, and `b` and `n` get 2 bits each.

| Byte | Count | Code |
| --- | --- | --- |
| `a` | 3 | `0` |
| `b` | 1 | `10` |
| `n` | 2 | `11` |

`banana` becomes `10 0 11 0 11 0`: 9 bits instead of 48.

Three ideas make this work:

- **Prefix codes.** No code is the start of another, so the reader always knows where a code ends, without any separators.
- **Greedy choice.** Always joining the two smallest groups gives the best possible codes of this kind. A test checks this on small cases by trying every alternative.
- **Entropy.** This is the smallest average number of bits per byte possible when each byte is coded on its own. Huffman always lands within 1 bit of it.

## Features

- Compresses any file: text, Bangla, images or programs
- Checks that it can restore the data before it writes anything
- Finds damaged files with a checksum and strict checks
- Keeps the data as it is when Huffman would make it bigger
- Never replaces an existing file unless you add `--force`
- Shows the code for each byte, and compares the result with zlib

## Tech stack

Python 3.9+ (standard library only) and `unittest`.

## Installation

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-04
```

There are no packages to install.

## Usage

```bash
python3 squeeze.py compress notes.txt         # writes notes.txt.sqz
python3 squeeze.py decompress notes.txt.sqz   # writes notes.txt
python3 squeeze.py codes examples/banana.txt  # shows the code for each byte
python3 squeeze.py compare examples/*.txt     # compares sizes
```

Use `-o NAME` to choose the name of the new file. The original file is always kept.

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | The `.sqz` file is damaged or invalid |
| 2 | The file could not be read or written |

## Results

Sizes in bytes. "Limit" is the entropy limit, without any code table. "zlib" is the method used in ZIP and PNG files.

| File | Original | Limit | Squeeze | zlib |
| --- | --- | --- | --- | --- |
| `examples/banana.txt` | 6 | 2 | 23 | 14 |
| `examples/bangla.txt` | 600 | 269 | 371 | 241 |
| `examples/english.txt` | 445 | 231 | 313 | 263 |
| `DAY-03/kotha.py` | 31,839 | 17,715 | 18,045 | 7,983 |
| Random bytes | 20,000 | 19,980 | 20,017 | 20,016 |
| `abcdefgh` repeated | 20,000 | 7,500 | 7,534 | 61 |

What the numbers show:

- **Tiny files grow.** `banana` needs only 2 bytes of codes, but the header alone takes 17.
- **Random data cannot shrink.** Every byte is about equally common, so there are no short codes to give out.
- **zlib beats the limit.** The limit only applies when bytes are coded one by one. zlib also replaces repeated phrases with a short "copy from earlier" note, then uses Huffman coding on the result.

## Tests

```bash
python3 -m unittest -v
```

The 23 tests cover the hand-worked example, the best possible code lengths, round trips on hundreds of files, the command line, and damage: every single flipped bit and every possible cut in a sample file must be noticed.

## How it works

Everything is in [squeeze.py](squeeze.py):

1. **`code_lengths`** builds the tree with a heap, which always hands back the smallest count quickly.
2. **`canonical_codes`** turns the lengths into codes in a fixed order. The file then only needs to store the lengths, not the codes or the tree.
3. **`pack_bits`** and **`unpack_bits`** move bits in and out of bytes with shifts and masks. The last byte is filled up with zeros.
4. **`compress`** and **`decompress`** handle the file format:

| Part | Size | Purpose |
| --- | --- | --- |
| `SQZ1` | 4 bytes | Marks the file type and version |
| Method | 1 byte | 0 = kept as it is, 1 = Huffman |
| Original size | 8 bytes | Says when to stop reading |
| CRC32 | 4 bytes | Checks the restored data |
| Code table | 1 byte + 2 per distinct byte | Huffman only |
| Data | the rest | |

## Limitations

- It does not look for repeated phrases, so ZIP and gzip make most files smaller.
- The whole file is read into memory, so it is not meant for very large files.
- Files that are already compressed, such as JPG, MP4 and ZIP, will hardly shrink.
- It compresses but does not encrypt. Anyone with the program can open a `.sqz` file.

## Learning outcomes

- How Huffman coding works, and why a greedy method gives the best answer
- Using a heap as a priority queue
- Working with single bits: shifts, masks and padding
- Designing a binary file format with a header and a checksum
- What entropy means, and why nothing can compress random data

## Future improvements

- Find repeated phrases first (LZ77), as zlib does
- Work in blocks, so that large files need little memory
- Store the code table in fewer bytes

Built with Claude as a coding mentor.
