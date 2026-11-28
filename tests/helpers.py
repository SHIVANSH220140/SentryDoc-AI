import importlib.util
import io
import tempfile
from pathlib import Path

from PIL import Image

HAS_PYDANTIC = importlib.util.find_spec("pydantic") is not None
HAS_FASTAPI = importlib.util.find_spec("fastapi") is not None and importlib.util.find_spec("httpx") is not None
HAS_FITZ = importlib.util.find_spec("pymupdf") is not None or importlib.util.find_spec("fitz") is not None


def png_bytes(size=(200, 120), color=(255, 255, 255), mode="RGB"):
    out = io.BytesIO()
    Image.new(mode, size, color).save(out, "PNG")
    return out.getvalue()


def jpeg_bytes(size=(200, 120), exif=None):
    out = io.BytesIO()
    img = Image.new("RGB", size, (200, 200, 200))
    img.save(out, "JPEG", **({"exif": exif} if exif else {}))
    return out.getvalue()


def tmp_settings(**kw):
    from app.config import load_settings

    d = tempfile.mkdtemp()
    return load_settings(env="development", data_dir=Path(d), email_provider="dev", **kw)


VALID_REPORT = {
    "document_type": "Invoice", "extracted_fields": [{"name": "Total", "value": "1,000", "page": 1}],
    "risk_score": 62, "risk_category": "elevated", "image_quality": "good",
    "findings": [{"id": 1, "page": 1, "title": "Font mismatch", "severity": "medium", "category": "typography",
                  "description": "Total uses a different font.", "evidence": "Total: 1,000", "bbox": [100, 100, 200, 400]}],
    "limitations": ["Single page"], "summary": "Some inconsistencies.", "next_steps": ["Verify with issuer"],
}
