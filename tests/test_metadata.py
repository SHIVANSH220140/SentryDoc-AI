import unittest
from datetime import datetime, timezone

from app.metadata import extract_metadata, image_observations, parse_pdf_date, pdf_observations
from tests.helpers import jpeg_bytes, png_bytes

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)


def ids(obs):
    return {o["id"] for o in obs}


class MetadataTests(unittest.TestCase):
    def test_parse_pdf_date(self):
        d = parse_pdf_date("D:20240131120000+05'30'")
        self.assertEqual((d.year, d.month, d.day, d.hour), (2024, 1, 31, 12))
        self.assertEqual(d.utcoffset().total_seconds(), 5.5 * 3600)
        self.assertIsNone(parse_pdf_date("garbage"))
        self.assertIsNone(parse_pdf_date(None))

    def test_editor_is_note_with_context_not_verdict(self):
        obs = pdf_observations({"creator": "Adobe Photoshop", "producer": "Skia/PDF", "creationDate": "D:20240101000000Z"}, NOW)
        note = next(o for o in obs if o["id"] == "editor_creator")
        self.assertEqual(note["severity"], "note")
        self.assertIn("not evidence of forgery", note["explanation"])
        self.assertNotIn("fraud", " ".join(o["explanation"] for o in obs).lower())

    def test_date_rules(self):
        obs = pdf_observations({"creationDate": "D:20240102000000Z", "modDate": "D:20240101000000Z"}, NOW)
        self.assertIn("mod_before_create", ids(obs))
        obs = pdf_observations({"creationDate": "D:20240101000000Z", "modDate": "D:20240301000000Z"}, NOW)
        self.assertIn("modified_later", ids(obs))
        obs = pdf_observations({"creationDate": "D:20300101000000Z"}, NOW)
        self.assertIn("future_created", ids(obs))

    def test_no_metadata_is_info_only(self):
        obs = pdf_observations({}, NOW)
        self.assertEqual([o["severity"] for o in obs], ["info"])

    def test_image_rules(self):
        obs = image_observations({"software": "GIMP 2.10", "datetime": "2024:05:01 10:00:00", "datetime_original": "2023:01:01 10:00:00"}, NOW)
        self.assertIn("dt_mismatch", ids(obs))
        self.assertEqual(next(o for o in obs if o["id"] == "software")["severity"], "note")
        self.assertEqual(ids(image_observations({}, NOW)), {"no_exif"})

    def test_extract_from_real_files(self):
        from PIL import Image

        ex = Image.Exif()
        ex[305] = "Adobe Photoshop 25"
        self.assertIn("software", ids(extract_metadata(jpeg_bytes(exif=ex.tobytes()), "jpeg")))
        self.assertEqual(ids(extract_metadata(png_bytes(), "png")), {"no_exif"})


if __name__ == "__main__":
    unittest.main()
