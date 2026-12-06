"""Offline decoder for the My Track 6.7 CRD database backup format.

No additional Python packages are needed on Windows: AES uses Windows BCrypt.
Linux uses the system's OpenSSL library or an installed ``cryptography`` package.
macOS uses ``cryptography`` exclusively: loading Apple's generic libcrypto can
abort the process before Python can handle an exception. Nothing is downloaded
or installed by this module.

Format, verified against the application's backup/restore code:
    PBKDF2-HMAC-SHA1, password=b"PBKDF2WithHmacSHA1",
    salt=b"besttrackappfromdq", 1027 iterations, 32-byte key;
    AES-256-ECB with PKCS7 padding around a complete SQLite database.

This module reads the source only. The destination must be a new file.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import hashlib
import os
import sys
import threading
from pathlib import Path
from typing import Callable


SQLITE_MAGIC = b"SQLite format 3\x00"
CHUNK_SIZE = 4 * 1024 * 1024  # Always a multiple of the AES block size.
_KEY = hashlib.pbkdf2_hmac(
    "sha1", b"PBKDF2WithHmacSHA1", b"besttrackappfromdq", 1027, dklen=32
)
_SELF_TEST_LOCK = threading.Lock()
_TESTED_BACKENDS: set[str] = set()


class CRDFormatError(ValueError):
    """The input is not a supported, complete My Track database backup."""


class AESUnavailableError(RuntimeError):
    """No functioning local AES implementation is available."""


class _WindowsAES:
    """Raw AES-256-ECB through BCrypt; padding is checked by the caller."""

    name = "Windows BCrypt"

    def __init__(self, key: bytes):
        self._alg = ctypes.c_void_p()
        self._key = ctypes.c_void_p()
        self._key_object = None
        self._dll = ctypes.WinDLL("bcrypt.dll")  # type: ignore[attr-defined]
        d = self._dll
        handle = ctypes.c_void_p
        ulong = ctypes.c_uint32
        status = ctypes.c_int32
        p_ulong = ctypes.POINTER(ulong)
        signatures = {
            "BCryptOpenAlgorithmProvider": (
                [ctypes.POINTER(handle), ctypes.c_wchar_p, ctypes.c_wchar_p, ulong],
                status,
            ),
            "BCryptSetProperty": (
                [handle, ctypes.c_wchar_p, ctypes.c_void_p, ulong, ulong], status
            ),
            "BCryptGetProperty": (
                [handle, ctypes.c_wchar_p, ctypes.c_void_p, ulong, p_ulong, ulong],
                status,
            ),
            "BCryptGenerateSymmetricKey": (
                [handle, ctypes.POINTER(handle), ctypes.c_void_p, ulong,
                 ctypes.c_void_p, ulong, ulong], status
            ),
            "BCryptDecrypt": (
                [handle, ctypes.c_void_p, ulong, ctypes.c_void_p,
                 ctypes.c_void_p, ulong, ctypes.c_void_p, ulong, p_ulong, ulong],
                status,
            ),
            "BCryptDestroyKey": ([handle], status),
            "BCryptCloseAlgorithmProvider": ([handle, ulong], status),
        }
        for name, (args, result) in signatures.items():
            function = getattr(d, name)
            function.argtypes = args
            function.restype = result
        try:
            self._check(d.BCryptOpenAlgorithmProvider(
                ctypes.byref(self._alg), "AES", None, 0
            ), "BCryptOpenAlgorithmProvider")
            # The property is a UTF-16 string, including its terminating NUL.
            mode = ctypes.create_unicode_buffer("ChainingModeECB")
            self._check(d.BCryptSetProperty(
                self._alg, "ChainingMode", ctypes.cast(mode, ctypes.c_void_p),
                ctypes.sizeof(mode), 0
            ), "BCryptSetProperty")
            object_length, written = ulong(), ulong()
            self._check(d.BCryptGetProperty(
                self._alg, "ObjectLength", ctypes.byref(object_length),
                ctypes.sizeof(object_length), ctypes.byref(written), 0
            ), "BCryptGetProperty")
            if written.value != 4 or not 1 <= object_length.value <= 16 * 1024 * 1024:
                raise AESUnavailableError("BCrypt lieferte eine ungueltige Pufferlaenge.")
            self._key_object = ctypes.create_string_buffer(object_length.value)
            key_buffer = ctypes.create_string_buffer(key, len(key))
            self._check(d.BCryptGenerateSymmetricKey(
                self._alg, ctypes.byref(self._key), self._key_object,
                object_length.value, key_buffer, len(key), 0
            ), "BCryptGenerateSymmetricKey")
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _check(status: int, operation: str) -> None:
        if status < 0:
            raise AESUnavailableError(
                f"{operation} ist fehlgeschlagen (0x{status & 0xFFFFFFFF:08X})."
            )

    def decrypt(self, data: bytes) -> bytes:
        if not data or len(data) % 16:
            raise ValueError("AES benoetigt vollstaendige 16-Byte-Bloecke.")
        source = ctypes.create_string_buffer(data, len(data))
        target = ctypes.create_string_buffer(len(data))
        written = ctypes.c_uint32()
        self._check(self._dll.BCryptDecrypt(
            self._key, source, len(data), None, None, 0,
            target, len(data), ctypes.byref(written), 0
        ), "BCryptDecrypt")
        if written.value != len(data):
            raise AESUnavailableError("BCrypt lieferte eine unerwartete Datenlaenge.")
        return target.raw

    def close(self) -> None:
        if self._key.value:
            self._dll.BCryptDestroyKey(self._key)
            self._key = ctypes.c_void_p()
        if self._alg.value:
            self._dll.BCryptCloseAlgorithmProvider(self._alg, 0)
            self._alg = ctypes.c_void_p()
        self._key_object = None


class _OpenSSLAES:
    """Raw AES-256-ECB using the stable OpenSSL EVP interface."""

    name = "OpenSSL (Systembibliothek)"

    def __init__(self, key: bytes):
        self._ctx = None
        # Apple's generic libcrypto may terminate the entire process on load.
        # Do not probe it, even when this private backend is called directly.
        if sys.platform == "darwin":
            raise AESUnavailableError(
                "Generische OpenSSL-Bibliotheken werden unter macOS nicht geladen; "
                "bitte das cryptography-Backend verwenden."
            )
        library = ctypes.util.find_library("crypto")
        if not library:
            raise AESUnavailableError("Keine lokale OpenSSL-libcrypto gefunden.")
        self._dll = ctypes.CDLL(library)
        d = self._dll
        signatures = {
            "EVP_CIPHER_CTX_new": ([], ctypes.c_void_p),
            "EVP_CIPHER_CTX_free": ([ctypes.c_void_p], None),
            "EVP_aes_256_ecb": ([], ctypes.c_void_p),
            "EVP_DecryptInit_ex": (
                [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                 ctypes.c_void_p, ctypes.c_void_p], ctypes.c_int
            ),
            "EVP_CIPHER_CTX_set_padding": (
                [ctypes.c_void_p, ctypes.c_int], ctypes.c_int
            ),
            "EVP_DecryptUpdate": (
                [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int),
                 ctypes.c_void_p, ctypes.c_int], ctypes.c_int
            ),
        }
        for name, (args, result) in signatures.items():
            function = getattr(d, name)
            function.argtypes = args
            function.restype = result
        try:
            self._ctx = d.EVP_CIPHER_CTX_new()
            if not self._ctx:
                raise AESUnavailableError("OpenSSL konnte keinen AES-Kontext anlegen.")
            key_buffer = ctypes.create_string_buffer(key, len(key))
            if d.EVP_DecryptInit_ex(
                self._ctx, d.EVP_aes_256_ecb(), None, key_buffer, None
            ) != 1:
                raise AESUnavailableError("OpenSSL konnte AES-256-ECB nicht initialisieren.")
            if d.EVP_CIPHER_CTX_set_padding(self._ctx, 0) != 1:
                raise AESUnavailableError("OpenSSL konnte Padding nicht deaktivieren.")
        except BaseException:
            self.close()
            raise

    def decrypt(self, data: bytes) -> bytes:
        if not data or len(data) % 16:
            raise ValueError("AES benoetigt vollstaendige 16-Byte-Bloecke.")
        source = ctypes.create_string_buffer(data, len(data))
        target = ctypes.create_string_buffer(len(data) + 16)
        written = ctypes.c_int()
        if self._dll.EVP_DecryptUpdate(
            self._ctx, target, ctypes.byref(written), source, len(data)
        ) != 1:
            raise AESUnavailableError("OpenSSL konnte einen AES-Datenblock nicht lesen.")
        if written.value != len(data):
            raise AESUnavailableError("OpenSSL lieferte eine unerwartete Datenlaenge.")
        return target.raw[:written.value]

    def close(self) -> None:
        if self._ctx:
            self._dll.EVP_CIPHER_CTX_free(self._ctx)
            self._ctx = None


class _CryptographyAES:
    name = "cryptography (bereits installiert)"

    def __init__(self, key: bytes):
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        self._decryptor = Cipher(algorithms.AES(key), modes.ECB()).decryptor()

    def decrypt(self, data: bytes) -> bytes:
        if not data or len(data) % 16:
            raise ValueError("AES benoetigt vollstaendige 16-Byte-Bloecke.")
        return self._decryptor.update(data)

    def close(self) -> None:
        if self._decryptor is not None:
            self._decryptor.finalize()
            self._decryptor = None


def _new_aes(key: bytes):
    if len(key) != 32:
        raise ValueError("AES-256 benoetigt einen 32-Byte-Schluessel.")
    if sys.platform == "darwin":
        # Never fall back to generic libcrypto on macOS, including when
        # cryptography is missing or broken. SIGABRT cannot be caught here.
        backends = [_CryptographyAES]
        help_text = (
            "macOS benoetigt das Python-Paket 'cryptography'. Installation im "
            "verwendeten Python: python3 -m pip install cryptography==50.0.0. "
        )
    else:
        backends = [_WindowsAES] if os.name == "nt" else [_OpenSSLAES]
        backends.append(_CryptographyAES)
        help_text = (
            "Windows bringt BCrypt mit; Linux benoetigt OpenSSL oder das "
            "Python-Paket 'cryptography'. "
        )
    errors = []
    for backend in backends:
        try:
            return backend(key)
        except (OSError, ImportError, AttributeError, AESUnavailableError) as error:
            errors.append(f"{backend.name}: {error}")
    raise AESUnavailableError(
        "Keine funktionierende lokale AES-Bibliothek verfuegbar. "
        + help_text + "Es wird nichts automatisch installiert. "
        + " | ".join(errors)
    )


def self_test() -> dict:
    """Check the selected AES backend against the NIST AES-256-ECB vector."""
    key = bytes.fromhex(
        "603deb1015ca71be2b73aef0857d7781"
        "1f352c073b6108d72d9810a30914dff4"
    )
    ciphertext = bytes.fromhex(
        "f3eed1bdb5d2a03c064b5a7e3db181f8"
        "591ccb10d410ed26dc5ba74a31362870"
        "b6ed21b99ca6f4f9f153e7b1beafed1d"
        "23304b7a39f9f3ff067d8d8f9e24ecc7"
    )
    plaintext = bytes.fromhex(
        "6bc1bee22e409f96e93d7e117393172a"
        "ae2d8a571e03ac9c9eb76fac45af8e51"
        "30c81c46a35ce411e5fbc1191a0a52ef"
        "f69f2445df4f9b17ad2b417be66c3710"
    )
    with _SELF_TEST_LOCK:
        backend = _new_aes(key)
        name = backend.name
        try:
            if name not in _TESTED_BACKENDS:
                # Exercise consecutive, differently sized block-aligned calls.
                actual = backend.decrypt(ciphertext[:16]) + backend.decrypt(ciphertext[16:])
                if actual != plaintext:
                    raise AESUnavailableError(f"AES-Selbsttest fehlgeschlagen: {name}.")
                _TESTED_BACKENDS.add(name)
        finally:
            backend.close()
    return {"backend": name, "nist_aes256_ecb": "ok"}


def _validate_header(data: bytes) -> int:
    if len(data) < 100 or not data.startswith(SQLITE_MAGIC):
        raise CRDFormatError(
            "Die Datei ist kein lesbares My-Track-CRD-Backup dieser Version. "
            "Der SQLite-Dateikopf fehlt nach der Entschluesselung. "
            "Moeglicherweise ist die Datei beschaedigt oder verwendet ein anderes Format."
        )
    page_size = int.from_bytes(data[16:18], "big")
    if page_size == 1:
        page_size = 65536
    if (
        page_size < 512 or page_size > 65536 or page_size & (page_size - 1)
        or data[18] not in (1, 2) or data[19] not in (1, 2)
        or data[21:24] != b"\x40\x20\x20"
    ):
        raise CRDFormatError("Der SQLite-Dateikopf ist ungueltig oder beschaedigt.")
    return page_size


def decrypt_database(
    source: Path,
    destination: Path,
    progress: Callable[[int, int], None] | None = None,
) -> dict:
    """Decrypt/copy a database to a NEW destination, using bounded memory.

    ``progress(processed_input_bytes, total_input_bytes)`` may raise to cancel;
    the incomplete destination is then removed. The function also removes it
    after any other error, but never deletes a file that existed beforehand.

    Return keys include backend, mode, input_bytes, output_bytes, sha256 (of
    plaintext), and source_sha256. SQLite integrity/schema checks are left to
    the converter; header, page alignment and PKCS7 padding are verified here.
    """
    source = Path(source).expanduser().resolve(strict=True)
    # Keep the final destination component unresolved: even a dangling symlink
    # counts as an existing destination and must never be followed for writing.
    destination = Path(os.path.abspath(Path(destination).expanduser()))
    if source == destination.resolve(strict=False):
        raise ValueError("Quelldatei und Zieldatei muessen verschieden sein.")
    if not source.is_file():
        raise ValueError("Die Quelldatei ist keine regulaere Datei.")
    if os.path.lexists(destination):
        raise FileExistsError(f"Die Zieldatei existiert bereits: {destination}")
    created = False
    backend = None
    try:
        with source.open("rb") as incoming:
            initial_stat = os.fstat(incoming.fileno())
            total = initial_stat.st_size
            header = incoming.read(16)
            plain_input = header == SQLITE_MAGIC
            if total < 512 or (not plain_input and total % 16):
                raise CRDFormatError(
                    "Die Datei ist zu kurz oder abgeschnitten "
                    "(CRD-Daten muessen vollstaendige 16-Byte-Bloecke enthalten)."
                )
            incoming.seek(0)
            if not plain_input:
                self_test()
                backend = _new_aes(_KEY)
            label = "SQLite (unverschluesselte Kopie)" if plain_input else backend.name
            if progress:
                progress(0, total)
            first = incoming.read(CHUNK_SIZE)
            if not plain_input and len(first) % 16:
                raise CRDFormatError("Die CRD-Datei wurde waehrend des Lesens veraendert.")
            decoded = first if plain_input else backend.decrypt(first)
            page_size = _validate_header(decoded)
            output_hash, source_hash = hashlib.sha256(), hashlib.sha256()
            source_hash.update(first)
            processed = len(first)
            written = 0
            tail = b""
            with destination.open("xb") as outgoing:
                created = True

                def write(data: bytes) -> None:
                    nonlocal written
                    outgoing.write(data)
                    output_hash.update(data)
                    written += len(data)

                while True:
                    if plain_input:
                        write(decoded)
                    else:
                        combined = tail + decoded
                        write(combined[:-16])
                        tail = combined[-16:]
                    if progress:
                        progress(processed, total)
                    chunk = incoming.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    if not plain_input and len(chunk) % 16:
                        raise CRDFormatError("Die CRD-Datei ist abgeschnitten.")
                    source_hash.update(chunk)
                    processed += len(chunk)
                    decoded = chunk if plain_input else backend.decrypt(chunk)
                if not plain_input:
                    padding = tail[-1] if tail else 0
                    if not 1 <= padding <= 16 or tail[-padding:] != bytes([padding]) * padding:
                        raise CRDFormatError(
                            "Die CRD-Datei ist beschaedigt oder unvollstaendig "
                            "(ungueltiges AES-Padding)."
                        )
                    write(tail[:-padding])
                final_stat = os.fstat(incoming.fileno())
                if (
                    processed != total
                    or final_stat.st_size != initial_stat.st_size
                    or final_stat.st_mtime_ns != initial_stat.st_mtime_ns
                ):
                    raise CRDFormatError("Die Quelldatei wurde waehrend des Lesens veraendert.")
                if written < page_size or written % page_size:
                    raise CRDFormatError(
                        "Die entschluesselte Datenbank ist abgeschnitten "
                        "(ungueltige SQLite-Seitenlaenge)."
                    )
        return {
            "backend": label,
            "mode": "sqlite-copy" if plain_input else "aes-256-ecb-pkcs7",
            "input_bytes": total,
            "output_bytes": written,
            "sha256": output_hash.hexdigest(),
            "source_sha256": source_hash.hexdigest(),
        }
    except BaseException:
        if created:
            try:
                destination.unlink()
            except OSError:
                pass
        raise
    finally:
        if backend is not None:
            backend.close()


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="My Track CRD: lokale AES-Pruefung")
    parser.add_argument("--self-test", action="store_true", help="AES-NIST-Selbsttest ausfuehren")
    options = parser.parse_args()
    if options.self_test:
        print(json.dumps(self_test(), ensure_ascii=False))
    else:
        parser.print_help()
