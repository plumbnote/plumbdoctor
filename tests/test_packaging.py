import os
import struct
import zlib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def png_chunks(data):
    """Parse PNG chunks and return dict of chunk_type -> data."""
    sig = b"\x89PNG\r\n\x1a\n"
    assert data[:8] == sig, "Not a PNG file"
    pos = 8
    chunks = {}
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos+4])[0]
        chunk_type = data[pos+4:pos+8]
        chunk_data = data[pos+8:pos+8+length]
        crc = struct.unpack(">I", data[pos+8+length:pos+12+length])[0]
        chunks[chunk_type] = chunk_data
        pos += 12 + length
    return chunks


def ihdr_width_height(png_data):
    """Extract width and height from PNG IHDR chunk."""
    sig = b"\x89PNG\r\n\x1a\n"
    assert png_data[:8] == sig
    # IHDR is the first chunk after signature
    length = struct.unpack(">I", png_data[8:12])[0]
    chunk_type = png_data[12:16]
    assert chunk_type == b"IHDR", "First chunk should be IHDR"
    chunk_data = png_data[16:16+length]
    width = struct.unpack(">I", chunk_data[:4])[0]
    height = struct.unpack(">I", chunk_data[4:8])[0]
    return width, height


class PackagingTests(unittest.TestCase):
    def test_ico_header(self):
        ico_path = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
        with open(ico_path, "rb") as f:
            data = f.read()
        header = data[:6]
        reserved, ico_type, count = struct.unpack("<HHH", header)
        self.assertEqual(reserved, 0)
        self.assertEqual(ico_type, 1)
        self.assertEqual(count, 6)

    def test_ico_directory_count(self):
        ico_path = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
        with open(ico_path, "rb") as f:
            data = f.read()
        count = struct.unpack("<HHH", data[:6])[2]
        self.assertEqual(count, 6)

    def test_ico_directory_entries(self):
        ico_path = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
        with open(ico_path, "rb") as f:
            data = f.read()
        count = struct.unpack("<HHH", data[:6])[2]
        for i in range(count):
            off = 6 + i * 16
            entry = data[off:off+16]
            w, h, color_count, reserved, planes, bitcount, bytes_in_res, image_offset = struct.unpack(
                "<BBBBHHII", entry
            )
            self.assertGreaterEqual(image_offset, 0)
            self.assertLessEqual(image_offset + bytes_in_res, len(data))

    def test_png_ihdr_square(self):
        ico_path = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
        with open(ico_path, "rb") as f:
            data = f.read()
        count = struct.unpack("<HHH", data[:6])[2]
        for i in range(count):
            off = 6 + i * 16
            entry = data[off:off+16]
            w, h, color_count, reserved, planes, bitcount, bytes_in_res, image_offset = struct.unpack(
                "<BBBBHHII", entry
            )
            png_data = data[image_offset:image_offset+bytes_in_res]
            width, height = ihdr_width_height(png_data)
            # width and height should be square and equal the entry size (or 0 for 256)
            expected_size = 256 if (w == 0 and h == 0) else w
            self.assertEqual(width, height)
            self.assertEqual(width, expected_size)


if __name__ == "__main__":
    unittest.main()