"""Pixel helpers for the review tool, standard library only. Nothing here writes a file."""
import math
import struct
import zlib

PX_PER_HUNDREDTH = 96 / 7200.0          # the page image is 96 dpi; positions are hundredths of a point


def png_gray(width, height, samples):
    """An 8-bit gray PNG, in memory, from rows of pixels given top to bottom."""
    if len(samples) != width * height:
        raise ValueError("samples do not match the size")

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    rows = b"".join(b"\x00" + samples[y * width:(y + 1) * width] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def thumbnail(width, height, samples, divisor):
    """(width, height, samples) of a coarse copy: every divisor-th pixel of every divisor-th row."""
    rows = [samples[y * width:(y + 1) * width:divisor] for y in range(0, height, divisor)]
    return len(rows[0]) if rows else 0, len(rows), b"".join(rows)


def dark_mask(samples, level):
    """One byte per pixel: 1 where the pixel is darker than level, else 0."""
    return samples.translate(bytes(1 if value < level else 0 for value in range(256)))


def box_pixels(x0, y0, x1, y1, width, height):
    """A box in hundredths of a point as whole pixels inside the image, at least one pixel wide and high."""
    px0 = min(max(int(math.floor(x0 * PX_PER_HUNDREDTH)), 0), max(width - 1, 0))
    py0 = min(max(int(math.floor(y0 * PX_PER_HUNDREDTH)), 0), max(height - 1, 0))
    px1 = min(max(int(math.ceil(x1 * PX_PER_HUNDREDTH)), px0 + 1), width)
    py1 = min(max(int(math.ceil(y1 * PX_PER_HUNDREDTH)), py0 + 1), height)
    return px0, py0, px1, py1


def dark_share(mask, width, box):
    """Share of the pixels in a pixel box that are dark."""
    px0, py0, px1, py1 = box
    total = (px1 - px0) * (py1 - py0)
    if total <= 0:
        return 0.0
    return sum(mask.count(1, y * width + px0, y * width + px1) for y in range(py0, py1)) / total
