"""Meaningful format/streaming tests; cryptography is needed ONLY by these tests.

Run from the tool's directory: python -m unittest discover -s tests -p test_crypto.py -v
The test fixtures are synthetic and contain no user data.
"""

from __future__ import annotations

from contextlib import closing
import hashlib
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import crd_crypto

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except ImportError:
    Cipher = None


def encrypt(data: bytes, bad_padding: bool = False) -> bytes:
    padding = 16 - (len(data) % 16)
    padded = data + bytes([padding]) * padding
    if bad_padding:
        padded = padded[:-1] + b"\x00"
    key = hashlib.pbkdf2_hmac(
        "sha1", b"PBKDF2WithHmacSHA1", b"besttrackappfromdq", 1027, dklen=32
    )
    encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return encryptor.update(padded) + encryptor.finalize()


class CryptoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "original.sqlite"
        with closing(sqlite3.connect(self.database)) as con, con:
            con.execute("CREATE TABLE fixture (id INTEGER PRIMARY KEY, text TEXT, body BLOB)")
            con.execute("INSERT INTO fixture (text) VALUES (?)", ("Grüße & <GPS>",))
        self.original = self.database.read_bytes()
        self.destination = self.root / "decoded.sqlite"

    def tearDown(self):
        self.temp.cleanup()

    def make_crd(self, data=None, bad_padding=False):
        if Cipher is None:
            self.skipTest("cryptography is required to build independent encrypted fixtures")
        result = self.root / "input.crd"
        result.write_bytes(encrypt(self.original if data is None else data, bad_padding))
        return result

    def test_nist_vector_on_selected_backend(self):
        result = crd_crypto.self_test()
        self.assertEqual(result["nist_aes256_ecb"], "ok")
        if os.name == "nt":
            # A working test-only cryptography install must not hide a BCrypt failure.
            self.assertEqual(result["backend"], "Windows BCrypt")

    def test_roundtrip_exact_database_and_original_unchanged(self):
        source = self.make_crd()
        before = source.read_bytes()
        progress = []
        receipt = crd_crypto.decrypt_database(source, self.destination, lambda a, b: progress.append((a, b)))
        self.assertEqual(self.destination.read_bytes(), self.original)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(receipt["sha256"], hashlib.sha256(self.original).hexdigest())
        self.assertEqual(receipt["source_sha256"], hashlib.sha256(before).hexdigest())
        self.assertEqual(receipt["mode"], "aes-256-ecb-pkcs7")
        self.assertEqual(progress[0], (0, len(before)))
        self.assertEqual(progress[-1], (len(before), len(before)))
        with closing(sqlite3.connect(self.destination)) as con, con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("SELECT text FROM fixture").fetchone()[0], "Grüße & <GPS>")

    def test_stream_boundary_larger_than_one_chunk(self):
        with closing(sqlite3.connect(self.database)) as con, con:
            con.execute("UPDATE fixture SET body = zeroblob(?)", (crd_crypto.CHUNK_SIZE + 8193,))
        expected = self.database.read_bytes()
        source = self.make_crd(expected)
        calls = []
        receipt = crd_crypto.decrypt_database(source, self.destination, lambda a, b: calls.append((a, b)))
        self.assertEqual(self.destination.read_bytes(), expected)
        self.assertGreater(len(calls), 2)
        self.assertEqual(receipt["output_bytes"], len(expected))

    def test_plaintext_copy_without_aes_backend(self):
        with mock.patch.object(crd_crypto, "_new_aes", side_effect=AssertionError("Must not use AES")):
            receipt = crd_crypto.decrypt_database(self.database, self.destination)
        self.assertEqual(self.destination.read_bytes(), self.original)
        self.assertEqual(receipt["mode"], "sqlite-copy")

    def test_existing_destination_is_untouched(self):
        self.destination.write_bytes(b"do not overwrite")
        with self.assertRaises(FileExistsError):
            crd_crypto.decrypt_database(self.database, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"do not overwrite")

    def test_same_file_is_rejected(self):
        with self.assertRaises(ValueError):
            crd_crypto.decrypt_database(self.database, self.database)
        self.assertEqual(self.database.read_bytes(), self.original)

    def test_existing_dangling_symlink_is_not_followed(self):
        target = self.root / "must_not_create.sqlite"
        try:
            self.destination.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable")
        with self.assertRaises(FileExistsError):
            crd_crypto.decrypt_database(self.database, self.destination)
        self.assertTrue(self.destination.is_symlink())
        self.assertFalse(target.exists())

    def test_truncated_aes_block_is_rejected(self):
        source = self.make_crd()
        source.write_bytes(source.read_bytes()[:-1])
        with self.assertRaises(crd_crypto.CRDFormatError):
            crd_crypto.decrypt_database(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_missing_full_padding_block_is_rejected(self):
        source = self.make_crd()
        source.write_bytes(source.read_bytes()[:-16])
        with self.assertRaises(crd_crypto.CRDFormatError):
            crd_crypto.decrypt_database(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_invalid_padding_is_rejected_and_partial_file_removed(self):
        source = self.make_crd(bad_padding=True)
        with self.assertRaisesRegex(crd_crypto.CRDFormatError, "Padding"):
            crd_crypto.decrypt_database(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_arbitrary_file_is_rejected_before_destination_is_created(self):
        source = self.root / "junk.crd"
        source.write_bytes(b"x" * (2 * crd_crypto.CHUNK_SIZE))
        with self.assertRaises(crd_crypto.CRDFormatError):
            crd_crypto.decrypt_database(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_wrong_sqlite_header_is_rejected(self):
        modified = bytearray(self.original)
        modified[16:18] = b"\x00\x03"
        source = self.make_crd(bytes(modified))
        with self.assertRaises(crd_crypto.CRDFormatError):
            crd_crypto.decrypt_database(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_non_page_aligned_plaintext_is_rejected(self):
        source = self.make_crd(self.original + b"x")
        with self.assertRaisesRegex(crd_crypto.CRDFormatError, "Seitenlaenge"):
            crd_crypto.decrypt_database(source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_cancellation_removes_partial_output(self):
        source = self.make_crd()

        def cancel(processed, total):
            if processed:
                raise InterruptedError("cancelled")

        with self.assertRaises(InterruptedError):
            crd_crypto.decrypt_database(source, self.destination, cancel)
        self.assertFalse(self.destination.exists())
        self.assertTrue(source.exists())

    def test_source_change_is_detected(self):
        source = self.make_crd()

        def change(processed, total):
            if processed:
                stat = source.stat()
                os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1000000000))

        with self.assertRaisesRegex(crd_crypto.CRDFormatError, "veraendert"):
            crd_crypto.decrypt_database(source, self.destination, change)
        self.assertFalse(self.destination.exists())


if __name__ == "__main__":
    unittest.main()
