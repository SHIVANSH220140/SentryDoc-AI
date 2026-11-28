import tempfile
import time
import unittest
from pathlib import Path

from app.db import Database
from app.security import RateLimiter, check_otp, generate_otp, hash_otp, hash_token, normalize_email
from app.store import DocStore, TooManyDocuments


class SecurityTests(unittest.TestCase):
    def test_otp_format_and_randomness(self):
        codes = {generate_otp() for _ in range(200)}
        self.assertTrue(all(len(c) == 6 and c.isdigit() for c in codes))
        self.assertGreater(len(codes), 150)

    def test_otp_hash_is_keyed_and_bound_to_email(self):
        h = hash_otp("k1", "a@b.co", "123456")
        self.assertNotIn("123456", h)
        self.assertTrue(check_otp("k1", "a@b.co", "123456", h))
        self.assertFalse(check_otp("k1", "a@b.co", "123457", h))
        self.assertFalse(check_otp("k2", "a@b.co", "123456", h))
        self.assertFalse(check_otp("k1", "x@b.co", "123456", h))

    def test_email_normalisation(self):
        self.assertEqual(normalize_email("  Foo@Example.COM "), "foo@example.com")
        for bad in ["", "a", "a@b", "a b@c.com", "@c.com", "a@@c.com", "x" * 300 + "@a.com"]:
            self.assertIsNone(normalize_email(bad), bad)

    def test_rate_limiter(self):
        r = RateLimiter()
        self.assertTrue(all(r.allow("k", 3, 10, now=100) for _ in range(3)))
        self.assertFalse(r.allow("k", 3, 10, now=101))
        self.assertTrue(r.allow("k", 3, 10, now=111))
        self.assertTrue(r.allow("other", 3, 10, now=101))


class DbTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(Path(tempfile.mkdtemp()) / "t.db")

    def test_otp_one_time_and_attempts(self):
        self.db.put_otp("a@b.co", "h", time.time() + 60, time.time())
        self.assertEqual(self.db.bump_attempts("a@b.co"), 1)
        self.assertEqual(self.db.bump_attempts("a@b.co"), 2)
        self.assertTrue(self.db.delete_otp("a@b.co"))
        self.assertFalse(self.db.delete_otp("a@b.co"))  # second consumer loses
        self.assertIsNone(self.db.get_otp("a@b.co"))

    def test_new_otp_replaces_old_and_resets_attempts(self):
        now = time.time()
        self.db.put_otp("a@b.co", "h1", now + 60, now)
        self.db.bump_attempts("a@b.co")
        self.db.put_otp("a@b.co", "h2", now + 60, now)
        row = self.db.get_otp("a@b.co")
        self.assertEqual((row["code_hash"], row["attempts"]), ("h2", 0))

    def test_session_expiry_and_account_deletion(self):
        now = time.time()
        u = self.db.upsert_user("a@b.co", now, "v1")
        self.db.create_session(hash_token("tok"), u["id"], "csrf", now, now + 100)
        self.assertIsNotNone(self.db.get_session(hash_token("tok"), now + 50))
        self.assertIsNone(self.db.get_session(hash_token("tok"), now + 101))
        self.db.put_otp("a@b.co", "h", now + 60, now)
        self.db.delete_user(u["id"])
        self.assertIsNone(self.db.get_user(u["id"]))
        self.assertIsNone(self.db.get_session(hash_token("tok"), now + 50))
        self.assertIsNone(self.db.get_otp("a@b.co"))

    def test_consent_version_updates(self):
        u = self.db.upsert_user("a@b.co", 1.0, "v1")
        u2 = self.db.upsert_user("a@b.co", 2.0, "v2")
        self.assertEqual((u2["id"], u2["terms_version"], u2["terms_accepted_at"]), (u["id"], "v2", 2.0))


class StoreTests(unittest.TestCase):
    def test_isolation_expiry_delete(self):
        st = DocStore(ttl=100, max_per_user=2)
        a = st.create(1, [b"x"], [], {})
        self.assertIsNotNone(st.get(a.id, 1))
        self.assertIsNone(st.get(a.id, 2))  # other user: same as missing
        self.assertFalse(st.delete(a.id, 2))
        self.assertTrue(st.delete(a.id, 1))
        self.assertIsNone(st.get(a.id, 1))

    def test_limit_expiry_purge_and_wipe(self):
        st = DocStore(ttl=100, max_per_user=1)
        a = st.create(1, [b"x"], [], {})
        with self.assertRaises(TooManyDocuments):
            st.create(1, [b"y"], [], {})
        pages = a.pages
        a.expires = time.time() - 1
        self.assertEqual(st.purge(), 1)
        self.assertEqual(pages, [])  # page bytes released
        self.assertIsNotNone(st.create(1, [b"z"], [], {}))
        self.assertEqual(st.delete_user(1), 1)


if __name__ == "__main__":
    unittest.main()
