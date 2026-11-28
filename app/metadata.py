"""Deterministic, rule-based metadata observations. These are CONTEXT, never proof of forgery."""
from __future__ import annotations

import io
import re
from datetime import datetime, timedelta, timezone

IMAGE_EDITORS = ("photoshop", "gimp", "canva", "pixlr", "paint.net", "affinity", "snapseed", "lightroom", "picsart")
PDF_EDITORS = ("acrobat", "pdfescape", "sejda", "smallpdf", "ilovepdf", "foxit", "nitro", "canva", "illustrator", "pdf-xchange")

CONTEXT_NOTE = (
    "Software names in metadata are common in legitimate documents (documents are routinely exported, "
    "scanned, compressed or edited). This is context for a human reviewer, not evidence of forgery."
)

_PDF_DATE = re.compile(r"D?:?(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Zz+-])?(\d{2})?'?(\d{2})?")


def parse_pdf_date(value):
    if not value or not isinstance(value, str):
        return None
    m = _PDF_DATE.match(value.strip())
    if not m:
        return None
    y, mo, d, h, mi, s, sign, oh, om = m.groups()
    try:
        tz = timezone.utc
        if sign in ("+", "-") and oh:
            delta = timedelta(hours=int(oh), minutes=int(om or 0))
            tz = timezone(delta if sign == "+" else -delta)
        return datetime(int(y), int(mo or 1), int(d or 1), int(h or 0), int(mi or 0), int(s or 0), tzinfo=tz)
    except ValueError:
        return None


def _obs(oid, label, value, severity, explanation):
    return {"id": oid, "label": label, "value": value, "severity": severity, "explanation": explanation}


def _editor_hit(text: str, names) -> str | None:
    t = (text or "").lower()
    return next((n for n in names if n in t), None)


def pdf_observations(meta: dict, now: datetime | None = None) -> list:
    now = now or datetime.now(timezone.utc)
    out = []
    creator, producer = (meta.get("creator") or "").strip(), (meta.get("producer") or "").strip()
    created, modified = parse_pdf_date(meta.get("creationDate")), parse_pdf_date(meta.get("modDate"))
    if not any([creator, producer, created, modified]):
        out.append(_obs("no_metadata", "Metadata", "none present", "info",
                        "No PDF metadata found. Many legitimate tools and services strip metadata; this alone means little."))
        return out
    if creator:
        out.append(_obs("creator", "Creator application", creator, "info", "Application recorded as creating the file."))
    if producer:
        out.append(_obs("producer", "Producer", producer, "info", "Library or tool recorded as producing the PDF."))
    for label, text in (("creator", creator), ("producer", producer)):
        hit = _editor_hit(text, PDF_EDITORS + IMAGE_EDITORS)
        if hit:
            out.append(_obs(f"editor_{label}", "Editing/design software named", f"{text}", "note", CONTEXT_NOTE))
    if created:
        out.append(_obs("created", "Creation date", created.isoformat(), "info", "As recorded in file metadata; can be set or changed by software."))
    if modified:
        out.append(_obs("modified", "Modification date", modified.isoformat(), "info", "As recorded in file metadata; can be set or changed by software."))
    if created and modified:
        if modified < created:
            out.append(_obs("mod_before_create", "Date ordering", "modified before created", "note",
                            "The modification date precedes the creation date. This can come from clock or tool quirks, "
                            "but is worth noting for a reviewer."))
        elif modified - created > timedelta(days=1):
            days = (modified - created).days
            out.append(_obs("modified_later", "Modified after creation", f"{days} day(s) later", "info",
                            "Documents are often legitimately revised after creation."))
    for oid, label, dt in (("future_created", "Creation date", created), ("future_modified", "Modification date", modified)):
        if dt and dt > now + timedelta(days=1):
            out.append(_obs(oid, label + " in the future", dt.isoformat(), "note", "Date is later than the current date; may indicate a wrong clock or altered metadata."))
    return out


def image_observations(exif: dict, now: datetime | None = None) -> list:
    """exif: {'software':str,'datetime':str,'datetime_original':str} (all optional)."""
    now = now or datetime.now(timezone.utc)
    out = []
    software = (exif.get("software") or "").strip()
    if not any(exif.values()):
        return [_obs("no_exif", "EXIF metadata", "none present", "info",
                     "No EXIF data found. Screenshots, messaging apps and many scanners strip it; this alone means little.")]
    if software:
        hit = _editor_hit(software, IMAGE_EDITORS)
        out.append(_obs("software", "Software tag", software, "note" if hit else "info", CONTEXT_NOTE if hit else "Software recorded by the capturing or saving application."))

    def parse(v):
        try:
            return datetime.strptime(v.strip(), "%Y:%m:%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError):
            return None

    dt, dto = parse(exif.get("datetime")), parse(exif.get("datetime_original"))
    if dto:
        out.append(_obs("dt_original", "Capture date", dto.isoformat(), "info", "Recorded by the device at capture time; can be edited."))
    if dt:
        out.append(_obs("dt_modified", "File modified date", dt.isoformat(), "info", "Last-saved timestamp stored in EXIF."))
    if dt and dto and abs(dt - dto) > timedelta(days=1):
        out.append(_obs("dt_mismatch", "Capture vs. save date", f"{abs(dt - dto).days} day(s) apart", "note",
                        "The image was saved or edited well after capture. Common for legitimate processing; context only."))
    for oid, v in (("future_dt", dt), ("future_dto", dto)):
        if v and v > now + timedelta(days=1):
            out.append(_obs(oid, "Date in the future", v.isoformat(), "note", "Date is later than the current date."))
    return out


def extract_metadata(data: bytes, kind: str) -> list:
    try:
        if kind == "pdf":
            try:
                import pymupdf as fitz
            except ImportError:
                import fitz

            doc = fitz.open(stream=data, filetype="pdf")
            try:
                return pdf_observations(dict(doc.metadata or {}))
            finally:
                doc.close()
        from PIL import Image

        img = Image.open(io.BytesIO(data))
        ex = img.getexif()
        sub = ex.get_ifd(0x8769) if hasattr(ex, "get_ifd") else {}
        return image_observations({
            "software": str(ex.get(305, "") or ""),
            "datetime": str(ex.get(306, "") or ""),
            "datetime_original": str(sub.get(36867, "") or ""),
        })
    except Exception:
        return [_obs("unreadable", "Metadata", "could not be read", "info", "Metadata extraction failed; this has no bearing on authenticity.")]
