"""Build packaging/plumbdoctor.ico from the mark in assets/logo.png.

Standard library only. The banner is too wide for an icon, so the rounded
square mark is cut out of it and resampled to each icon size.
"""

import os
import struct
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PNG_PATH = os.path.join(ROOT, "assets", "logo.png")
ICO_PATH = os.path.join(ROOT, "packaging", "plumbdoctor.ico")
SIZES = (16, 32, 48, 64, 128, 256)
# The mark sits left of this column; the title text starts after it.
MARK_LIMIT_X = 160
# Colour distance below which a pixel still counts as banner background.
TOLERANCE = 24
_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_png(path):
    """Return the rows of an 8-bit, non-interlaced RGB PNG as lists of tuples."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != _SIGNATURE:
        raise ValueError("not a PNG file")
    position, header, compressed = 8, None, b""
    while position < len(data):
        length, kind = struct.unpack_from(">I4s", data, position)
        body = data[position + 8 : position + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            compressed += body
        position += 12 + length
    if header is None or (header[2], header[3], header[6]) != (8, 2, 0):
        raise ValueError("expected an 8-bit non-interlaced RGB PNG")
    width, height = header[:2]
    raw = zlib.decompress(compressed)
    stride = width * 3
    previous = bytearray(stride)
    rows = []
    for y in range(height):
        start = y * (stride + 1)
        method = raw[start]
        line = bytearray(raw[start + 1 : start + 1 + stride])
        for i in range(stride):
            left = line[i - 3] if i >= 3 else 0
            up = previous[i]
            corner = previous[i - 3] if i >= 3 else 0
            if method == 0:
                predicted = 0
            elif method == 1:
                predicted = left
            elif method == 2:
                predicted = up
            elif method == 3:
                predicted = (left + up) // 2
            elif method == 4:
                guess = left + up - corner
                predicted = min(
                    (left, up, corner), key=lambda value: abs(guess - value)
                )
            else:
                raise ValueError("unknown PNG filter")
            line[i] = (line[i] + predicted) & 0xFF
        rows.append([tuple(line[i : i + 3]) for i in range(0, stride, 3)])
        previous = line
    return rows


def cut_mark(rows):
    """Return the mark as a square RGBA image with a transparent surround."""
    background = rows[0][0]

    def is_background(pixel):
        return max(abs(a - b) for a, b in zip(pixel, background)) <= TOLERANCE

    points = [
        (x, y)
        for y, row in enumerate(rows)
        for x in range(MARK_LIMIT_X)
        if not is_background(row[x])
    ]
    left, right = min(x for x, _ in points), max(x for x, _ in points)
    top, bottom = min(y for _, y in points), max(y for _, y in points)
    width, height = right - left + 1, bottom - top + 1
    side = max(width, height)
    offset_x, offset_y = (side - width) // 2, (side - height) // 2

    # Any padding starts as background, so the fill below clears it too.
    image = [[background + (255,)] * side for _ in range(side)]
    for y in range(height):
        for x in range(width):
            image[y + offset_y][x + offset_x] = rows[top + y][left + x] + (255,)

    # Clear only background reachable from the edge, so the dark pulse line
    # inside the mark stays opaque.
    pending = [(i, edge) for i in range(side) for edge in (0, side - 1)]
    pending += [(edge, i) for i, edge in pending]
    while pending:
        x, y = pending.pop()
        if not (0 <= x < side and 0 <= y < side):
            continue
        r, g, b, alpha = image[y][x]
        if alpha and is_background((r, g, b)):
            image[y][x] = (0, 0, 0, 0)
            pending += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return image


def resample(image, size):
    """Area-average a square RGBA image to size x size, weighting by alpha."""
    side = len(image)
    scale = side / size

    def spans(index):
        start, end = index * scale, (index + 1) * scale
        return [
            (i, min(end, i + 1) - max(start, i))
            for i in range(int(start), side)
            if i < end
        ]

    axis = [spans(i) for i in range(size)]
    result = []
    for y in range(size):
        row = []
        for x in range(size):
            totals = [0.0, 0.0, 0.0]
            alpha = area = 0.0
            for source_y, weight_y in axis[y]:
                for source_x, weight_x in axis[x]:
                    r, g, b, a = image[source_y][source_x]
                    weight = weight_x * weight_y
                    area += weight
                    alpha += a * weight
                    totals[0] += r * a * weight
                    totals[1] += g * a * weight
                    totals[2] += b * a * weight
            if alpha:
                colour = tuple(round(total / alpha) for total in totals)
                row.append(colour + (round(alpha / area),))
            else:
                row.append((0, 0, 0, 0))
        result.append(row)
    return result


def write_png(image):
    """Encode a square RGBA image as PNG bytes."""

    def chunk(kind, body):
        checksum = zlib.crc32(kind + body)
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", checksum)

    size = len(image)
    raw = b"".join(b"\x00" + bytes(v for pixel in row for v in pixel) for row in image)
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        _SIGNATURE
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def make_ico(source=PNG_PATH, target=ICO_PATH):
    mark = cut_mark(read_png(source))
    images = [(size, write_png(resample(mark, size))) for size in SIZES]
    offset = 6 + 16 * len(images)
    directory = struct.pack("<HHH", 0, 1, len(images))
    for size, data in images:
        edge = size % 256  # 0 stands for 256
        directory += struct.pack(
            "<BBBBHHII", edge, edge, 0, 0, 1, 32, len(data), offset
        )
        offset += len(data)
    with open(target, "wb") as f:
        f.write(directory + b"".join(data for _, data in images))


if __name__ == "__main__":
    make_ico()
