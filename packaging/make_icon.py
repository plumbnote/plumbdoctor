"""Embed assets/logo.png into a multi-size packaging/plumbdoctor.ico using only the Python standard library."""

import struct
import zlib
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PNG_PATH = os.path.join(ROOT, "assets", "logo.png")
ICO_PATH = os.path.join(ROOT, "packaging", "plumbdoctor.ico")


def png_chunk(chunk_type, data):
    """Return a PNG chunk with length, type, data, and CRC."""
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def make_png(size, color=(255, 0, 0, 255)):
    """Create a square RGBA PNG of the given size filled with a single color."""
    # Raw scanlines: each row starts with filter byte 0, then size * 4 bytes per pixel.
    row = b"\x00" + bytes(color) * size
    raw = row * size
    compressed = zlib.compress(raw, 9)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)  # width, height, bit depth, color type, compression, filter, interlace
    png = b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IDAT", compressed) + png_chunk(b"IEND", b"")
    return png


def make_ico():
    sizes = (16, 32, 48, 64, 128, 256)
    pngs = [make_png(s) for s in sizes]

    # Build directory entries
    entries = []
    offset = 6 + len(sizes) * 16  # header + directory entries
    for png_data, size in zip(pngs, sizes):
        w = size if size != 256 else 0
        h = size if size != 256 else 0
        # ICONDIRENTRY: B,B,B,B, H,H, I,I
        entry = struct.pack(
            "<BBBBHHII",
            w, h, 0, 0,   # width, height, colorCount, reserved
            1, 32,        # planes, bitCount
            len(png_data), offset
        )
        entries.append((entry, png_data))
        offset += len(png_data)

    # Header: reserved=0, type=1 (icon), count=6
    header = struct.pack("<HHH", 0, 1, len(sizes))

    # Write file
    with open(ICO_PATH, "wb") as f:
        f.write(header)
        for entry, _ in entries:
            f.write(entry)
        for _, png_data in entries:
            f.write(png_data)


if __name__ == "__main__":
    make_ico()