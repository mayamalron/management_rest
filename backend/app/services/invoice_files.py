"""Uploaded invoice files: check what they really are, and turn every page into an image."""

import io
from dataclasses import dataclass

import pillow_heif
import pypdfium2 as pdfium
from PIL import Image, ImageOps, UnidentifiedImageError

pillow_heif.register_heif_opener()

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 20
MAX_PIXELS = 100_000_000  # refuses images that decompress to something huge
PAGE_SIDE = 2200  # pixels on the long side: readable small print, for people and for the AI
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "HEIF": "image/heic"}
EXTENSIONS = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/heic": "heic",
}


class InvalidFile(Exception):
    """``code``: file_type_unsupported, file_damaged or file_too_many_pages."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class InvoiceFile:
    media_type: str  # detected from the content; the name and declared type aren't trusted
    pages: list[bytes]  # JPEG, upright


def read_file(data: bytes) -> InvoiceFile:
    if b"%PDF-" in data[:1024]:
        return InvoiceFile("application/pdf", _pdf_pages(data))
    return _image(data)


def _jpeg(image: Image.Image) -> bytes:
    image.thumbnail((PAGE_SIDE, PAGE_SIDE))
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=88)
    return out.getvalue()


def _image(data: bytes) -> InvoiceFile:
    try:
        with Image.open(io.BytesIO(data), formats=list(IMAGE_TYPES)) as image:
            media_type = IMAGE_TYPES[image.format]
            if image.width * image.height > MAX_PIXELS:
                raise InvalidFile("file_damaged")
            return InvoiceFile(media_type, [_jpeg(ImageOps.exif_transpose(image))])
    except UnidentifiedImageError:
        raise InvalidFile("file_type_unsupported") from None
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise InvalidFile("file_damaged") from None


def _pdf_pages(data: bytes) -> list[bytes]:
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError:  # broken, or locked with a password
        raise InvalidFile("file_damaged") from None
    try:
        if not len(pdf):
            raise InvalidFile("file_damaged")
        if len(pdf) > MAX_PAGES:
            raise InvalidFile("file_too_many_pages")
        pages = []
        for page in pdf:
            scale = PAGE_SIDE / max(*page.get_size(), 1)
            pages.append(_jpeg(page.render(scale=min(scale, 4)).to_pil()))
        return pages
    except pdfium.PdfiumError:
        raise InvalidFile("file_damaged") from None
    finally:
        pdf.close()
