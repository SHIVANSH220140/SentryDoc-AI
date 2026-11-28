"""Upload validation and safe rendering to page images (PyMuPDF + Pillow)."""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 60_000_000  # Pillow raises DecompressionBombError beyond 2x this

ALLOWED_EXT = {".pdf": "pdf", ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}
ALLOWED_MIME = {
    "pdf": {"application/pdf"},
    "png": {"image/png"},
    "jpeg": {"image/jpeg", "image/jpg"},
}


class FileError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


@dataclass
class Processed:
    kind: str
    pages: list  # PNG bytes, one per page


def sniff(data: bytes):
    """Identify type from magic bytes only."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    return None


def detect_kind(data: bytes, filename: str, content_type) -> str:
    if not data:
        raise FileError(422, "The file is empty.")
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise FileError(415, "Unsupported file type. Upload a PDF, PNG, JPG or JPEG.")
    kind = sniff(data)
    if kind is None:
        raise FileError(415, "The file content is not a PDF, PNG or JPEG image.")
    if ALLOWED_EXT[ext] != kind:
        raise FileError(415, "The file extension does not match its actual content.")
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct and ct != "application/octet-stream" and ct not in ALLOWED_MIME[kind]:
        raise FileError(415, "The declared file type does not match its actual content.")
    return kind


def _to_png(img: Image.Image, max_side: int) -> bytes:
    img = ImageOps.exif_transpose(img)  # orientation fix
    if img.mode in ("RGBA", "LA", "P") or "transparency" in img.info:
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))  # flatten onto white
        bg.paste(rgba, mask=rgba.getchannel("A"))
        img = bg
    else:
        img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        r = max_side / max(w, h)
        img = img.resize((max(1, round(w * r)), max(1, round(h * r))), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _render_image(data: bytes, max_side: int) -> list:
    try:
        Image.open(io.BytesIO(data)).verify()
        img = Image.open(io.BytesIO(data))
        img.load()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise FileError(413, "The image dimensions are too large.")
    except Exception:
        raise FileError(422, "The image is corrupted or cannot be read.")
    if img.size[0] < 16 or img.size[1] < 16:
        raise FileError(422, "The image is too small to analyse.")
    return [_to_png(img, max_side)]


def _render_pdf(data: bytes, max_pages: int, dpi: int, max_side: int) -> list:
    try:
        import pymupdf as fitz  # current PyMuPDF import name; imported lazily
    except ImportError:  # very old PyMuPDF only ships the legacy "fitz" name
        import fitz

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise FileError(422, "The PDF is corrupted or cannot be read.")
    try:
        if doc.needs_pass or doc.is_encrypted:
            raise FileError(422, "Password-protected PDFs are not supported.")
        n = doc.page_count
        if n == 0:
            raise FileError(422, "The PDF has no pages.")
        if n > max_pages:
            raise FileError(413, f"The PDF has {n} pages; the limit is {max_pages}.")
        pages = []
        for page in doc:
            r = page.rect
            if r.width < 1 or r.height < 1:
                raise FileError(422, "The PDF contains an empty page.")
            scale = dpi / 72
            longest = max(r.width, r.height) * scale
            if longest > max_side:
                scale *= max_side / longest  # cap pixel size => bounded memory
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            pages.append(pix.tobytes("png"))
        return pages
    except FileError:
        raise
    except Exception:
        raise FileError(422, "The PDF could not be rendered; it may be corrupted.")
    finally:
        doc.close()


def process_upload(data: bytes, filename: str, content_type, settings) -> Processed:
    if len(data) > settings.max_upload_bytes:
        raise FileError(413, f"The file is larger than {settings.max_upload_bytes // (1024 * 1024)} MB.")
    kind = detect_kind(data, filename, content_type)
    if kind == "pdf":
        pages = _render_pdf(data, settings.max_pages, settings.render_dpi, settings.max_image_side)
    else:
        pages = _render_image(data, settings.max_image_side)
    return Processed(kind, pages)
