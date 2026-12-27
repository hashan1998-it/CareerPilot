"""The photo for the CV. Whatever is uploaded becomes a small round picture without metadata."""

from typing import Any

import pymupdf

from careerpilot.errors import AppError
from careerpilot.profile.extract import pdf_lock

SIZE = 480
MAX_PIXELS = 50_000_000
_TYPES = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")


def round_photo(data: bytes) -> bytes:
    problem = AppError(422, "unsupported_photo", "Choose a JPG or PNG picture.")
    if not data.startswith(_TYPES):
        raise problem
    with pdf_lock:
        try:
            width, height = _pixels(data)
            if not width or not height or width * height > MAX_PIXELS:
                raise problem
            # Drawing it like a page also applies the camera's rotation.
            with pymupdf.open(stream=data, filetype="png" if data[0] == 0x89 else "jpg") as image:
                page: Any = image[0]
                side = min(page.rect.width, page.rect.height)
                left = page.rect.x0 + (page.rect.width - side) / 2
                top = page.rect.y0 + (page.rect.height - side) / 4  # Faces are above the middle.
                scale = SIZE / side
                picture = page.get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale),
                    clip=pymupdf.Rect(left, top, left + side, top + side),
                    colorspace=pymupdf.csRGB,
                )
            picture = pymupdf.Pixmap(picture, 1)  # With room for transparency.
            picture.set_alpha(_circle(picture.width, picture.height))
            return bytes(picture.tobytes("png"))
        except AppError:
            raise
        except Exception as exc:
            raise problem from exc


def _pixels(data: bytes) -> tuple[int, int]:
    """Read from the file's header, so that a huge picture is refused before it is unpacked."""
    if data[0] == 0x89:
        return int.from_bytes(data[16:20]), int.from_bytes(data[20:24])
    position = 2
    while position + 9 < len(data) and data[position] == 0xFF:
        marker = data[position + 1]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            size = data[position + 5 : position + 9]
            return int.from_bytes(size[2:]), int.from_bytes(size[:2])
        position += 2 + int.from_bytes(data[position + 2 : position + 4])
    return 0, 0


def _circle(width: int, height: int) -> bytes:
    x0, y0, radius = (width - 1) / 2, (height - 1) / 2, min(width, height) / 2
    return bytes(
        max(0, min(255, round((radius - ((x - x0) ** 2 + (y - y0) ** 2) ** 0.5) * 255)))
        for y in range(height)
        for x in range(width)
    )
