import io
import unittest

from PIL import Image

from app.files import FileError, process_upload, sniff
from tests.helpers import HAS_FITZ, jpeg_bytes, png_bytes, tmp_settings


class FileTests(unittest.TestCase):
    def setUp(self):
        self.s = tmp_settings()

    def err(self, data, name, ct=None):
        with self.assertRaises(FileError) as c:
            process_upload(data, name, ct, self.s)
        return c.exception

    def test_valid_png_and_jpeg(self):
        self.assertEqual(len(process_upload(png_bytes(), "a.png", "image/png", self.s).pages), 1)
        self.assertEqual(process_upload(jpeg_bytes(), "a.JPG", "image/jpeg", self.s).kind, "jpeg")

    def test_empty_and_unsupported(self):
        self.assertEqual(self.err(b"", "a.png").status, 422)
        self.assertEqual(self.err(b"MZ\x90\x00" + b"0" * 100, "a.exe").status, 415)
        self.assertEqual(self.err(b"PK\x03\x04" + b"0" * 100, "a.zip").status, 415)

    def test_extension_signature_mime_mismatch(self):
        self.assertEqual(self.err(b"MZ\x90\x00" + b"0" * 100, "evil.png").status, 415)  # exe renamed
        self.assertEqual(self.err(png_bytes(), "a.pdf").status, 415)
        self.assertEqual(self.err(png_bytes(), "a.png", "application/x-msdownload").status, 415)

    def test_oversize(self):
        s = tmp_settings(max_upload_bytes=1000)
        with self.assertRaises(FileError) as c:
            process_upload(png_bytes() + b"0" * 2000, "a.png", "image/png", s)
        self.assertEqual(c.exception.status, 413)

    def test_corrupted_image(self):
        self.assertEqual(self.err(png_bytes()[:60], "a.png").status, 422)

    def test_exif_rotation_applied(self):
        img = Image.new("RGB", (200, 100), (10, 10, 10))
        ex = Image.Exif()
        ex[274] = 6  # rotate 90 CW => portrait
        out = io.BytesIO()
        img.save(out, "JPEG", exif=ex)
        page = Image.open(io.BytesIO(process_upload(out.getvalue(), "r.jpg", "image/jpeg", self.s).pages[0]))
        self.assertEqual(page.size, (100, 200))

    def test_transparency_flattened_to_white(self):
        data = png_bytes((50, 50), (0, 0, 0, 0), mode="RGBA")
        page = Image.open(io.BytesIO(process_upload(data, "t.png", "image/png", self.s).pages[0]))
        self.assertEqual(page.mode, "RGB")
        self.assertEqual(page.getpixel((5, 5)), (255, 255, 255))

    def test_large_image_resized(self):
        s = tmp_settings(max_image_side=300)
        page = Image.open(io.BytesIO(process_upload(png_bytes((900, 600)), "a.png", "image/png", s).pages[0]))
        self.assertEqual(max(page.size), 300)

    def test_sniff(self):
        self.assertEqual(sniff(b"%PDF-1.7"), "pdf")
        self.assertIsNone(sniff(b"hello"))

    @unittest.skipUnless(HAS_FITZ, "PyMuPDF not installed")
    def test_pdf_pages_limits_and_corruption(self):
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz

        doc = fitz.open()
        for i in range(3):
            doc.new_page().insert_text((72, 72), f"Page {i}")
        data = doc.tobytes()
        self.assertEqual(len(process_upload(data, "d.pdf", "application/pdf", self.s).pages), 3)
        s = tmp_settings(max_pages=2)
        with self.assertRaises(FileError) as c:
            process_upload(data, "d.pdf", "application/pdf", s)
        self.assertEqual(c.exception.status, 413)
        self.assertEqual(self.err(b"%PDF-1.4 garbage not a pdf", "d.pdf").status, 422)


if __name__ == "__main__":
    unittest.main()
