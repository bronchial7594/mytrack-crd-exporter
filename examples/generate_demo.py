"""Generate small, entirely artificial My Track fixtures; never read user data.

Run from the repository root: python examples/generate_demo.py
SQLite and the PNG image use only the standard library. Optional CRD encryption
uses the test dependency cryptography and the format key from crd_crypto.py.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import datetime as dt
import json
from pathlib import Path
import sqlite3
import struct
import sys
import zlib


PROJECT_ROOT = Path(__file__).resolve().parents[1]
START = dt.datetime(2020, 1, 2, 12, 0, tzinfo=dt.timezone.utc)
START_MS = int(START.timestamp() * 1000)
SCHEMA = """
CREATE TABLE tRoute (_id INTEGER PRIMARY KEY, sid INTEGER, routeName TEXT,
 routeDesc TEXT, routeType INTEGER, beginTime INTEGER, endTime INTEGER,
 duration INTEGER, distance REAL, photos INTEGER);
CREATE TABLE tPosition (_id INTEGER PRIMARY KEY, lat REAL, lng REAL, alt REAL,
 speed REAL, bearing REAL, accuracy REAL, positionTime INTEGER);
CREATE TABLE tRoutePause (_id INTEGER PRIMARY KEY, routeId INTEGER,
 fromTime INTEGER, toTime INTEGER);
CREATE TABLE tMarker (_id INTEGER PRIMARY KEY, lat0 REAL, lng0 REAL,
 markerDesc TEXT, makeTime INTEGER);
CREATE TABLE tShareRoutePhoto (_id INTEGER PRIMARY KEY, sid INTEGER, path TEXT,
 lat REAL, lng REAL, takeTime INTEGER, makeTime INTEGER);
CREATE TABLE tImportedRoute (_id INTEGER PRIMARY KEY, routeName TEXT,
 routeDesc TEXT, beginTime INTEGER, endTime INTEGER, distance REAL);
CREATE TABLE tImportedLocation (_id INTEGER PRIMARY KEY, rid INTEGER,
 lat REAL, lng REAL, alt REAL, positionTime INTEGER);
"""


def create_database(path: Path) -> None:
    """Minimal relevant schema; all coordinates and times are invented."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(SCHEMA)
        connection.execute("INSERT INTO tRoute VALUES (?,?,?,?,?,?,?,?,?,?)", (
            1, 101, "Demo - eigene Route", "Künstliche Daten nahe 0,0.",
            10, START_MS, START_MS + 60000, 40000, 500.0, 1,
        ))
        # Two groups of two points, separated by the 20-to-40-second pause.
        points = [
            (0, 0.001, 0.001, -9999),
            (10, 0.001, 0.002, -12.5),
            (50, 0.002, 0.003, 0.0),
            (60, 0.003, 0.004, 8.5),
        ]
        connection.executemany("INSERT INTO tPosition VALUES (?,?,?,?,?,?,?,?)", [
            (index, lat, lon, alt, 1.2, 90.0, 5.0, START_MS + seconds * 1000)
            for index, (seconds, lat, lon, alt) in enumerate(points, 1)
        ])
        connection.execute("INSERT INTO tRoutePause VALUES (1,1,?,?)",
                           (START_MS + 20000, START_MS + 40000))
        connection.execute("INSERT INTO tMarker VALUES (1,0.001,0.002,?,?)",
                           ("Demo-Marker", START_MS + 10000))
        # No photo reference is needed: the exporter can match EXIF capture time.
        connection.execute("INSERT INTO tImportedRoute VALUES (2,?,?,0,0,300)", (
            "Demo - Import ohne Uhrzeit", "Drei künstliche Punkte ohne Zeitstempel.",
        ))
        connection.executemany("INSERT INTO tImportedLocation VALUES (?,?,?,?,?,0)", [
            (1, 2, -0.001, 0.001, -999),
            (2, 2, -0.002, 0.002, 3.0),
            (3, 2, -0.003, 0.003, -9999),
        ])


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(kind + data)))


def create_demo_png(path: Path) -> None:
    """Write a valid 16x16 RGB checkerboard with TIFF/EXIF inside PNG eXIf."""
    date = (START + dt.timedelta(seconds=10)).strftime("%Y:%m:%d %H:%M:%S").encode("ascii") + b"\0"
    offset = b"+00:00\0"
    exif_ifd = 8 + 2 + 12 + 4
    payload = exif_ifd + 2 + 2 * 12 + 4
    tiff = (
        b"II" + struct.pack("<HI", 42, 8)
        + struct.pack("<H", 1)
        + struct.pack("<HHII", 0x8769, 4, 1, exif_ifd)
        + struct.pack("<I", 0)
        + struct.pack("<H", 2)
        + struct.pack("<HHII", 0x9003, 2, len(date), payload)
        + struct.pack("<HHII", 0x9011, 2, len(offset), payload + len(date))
        + struct.pack("<I", 0) + date + offset
    )
    rows = b"".join(
        b"\0" + b"".join(b"\x00\x99\xcc" if (x // 4 + y // 4) % 2 else b"\xff\xcc\x33"
                         for x in range(16))
        for y in range(16)
    )
    image = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0))
        + png_chunk(b"eXIf", tiff)
        + png_chunk(b"tEXt", b"Description\0Artificial demo checkerboard; not a photograph")
        + png_chunk(b"IDAT", zlib.compress(rows))
        + png_chunk(b"IEND", b"")
    )
    with path.open("xb") as stream:
        stream.write(image)


def create_crd(database: Path, destination: Path) -> None:
    """Encrypt this small fixture, not arbitrary large databases."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    sys.path.insert(0, str(PROJECT_ROOT))
    import crd_crypto

    # Keep this example aligned with the repository's existing format definition.
    # _KEY is an internal constant, not a separately supported public API.
    encryptor = Cipher(algorithms.AES(crd_crypto._KEY), modes.ECB()).encryptor()
    data = database.read_bytes()
    pad = 16 - len(data) % 16
    with destination.open("xb") as stream:
        stream.write(encryptor.update(data + bytes([pad]) * pad) + encryptor.finalize())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Erzeugt ausschließlich künstliche Demo-Tracks und ein PNG-Testbild.",
        epilog="Vorhandene Zielordner werden abgelehnt. Kein Upload, keine echten GPS-Daten.",
    )
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "private_data" / "demo",
                        help="Neuer Zielordner (Standard: private_data/demo im Projekt)")
    parser.add_argument("--crd", action="store_true",
                        help="Zusätzlich demo.crd erzeugen; benötigt cryptography aus requirements-dev.txt")
    args = parser.parse_args(argv)
    if args.crd:
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher  # noqa: F401
        except ImportError:
            parser.error("--crd benötigt cryptography: python -m pip install -r requirements-dev.txt")
    output = args.output.expanduser().absolute()
    try:
        output.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"Ziel existiert bereits: {output}. Bitte einen neuen --output-Ordner wählen.")
    try:
        photos = output / "photos"
        photos.mkdir()
        database = output / "demo.sqlite"
        create_database(database)
        create_demo_png(photos / "demo.png")
        if args.crd:
            create_crd(database, output / "demo.crd")
        expected = {
            "note": "Ausschließlich künstliche Daten. Erwartung bei Export mit photos/ und Standardoptionen.",
            "routes_total": 2, "gpx_files": 2, "kmz_files": 1, "points": 7,
            "invalid_points": 0, "media_files_scanned": 1, "media_files_matched": 1,
            "media_copies": 1, "kmz_photos": 1, "missing_media_references": 0,
            "recorded_route": {"points": 4, "segments": 2, "markers": 1,
                               "start_utc": "2020-01-02T12:00:00.000Z",
                               "pause_utc": ["2020-01-02T12:00:20.000Z", "2020-01-02T12:00:40.000Z"]},
            "imported_route": {"points": 3, "missing_times": 3, "kmz": False},
            "photo_time_utc": "2020-01-02T12:00:10.000Z",
        }
        with (output / "expected.json").open("x", encoding="utf-8") as stream:
            json.dump(expected, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except Exception as error:
        print(f"FEHLER: {error}\nTeilweise erzeugte Demo liegt in: {output}", file=sys.stderr)
        return 1
    print(f"Demo erstellt: {output}")
    print("Eingabe: demo.sqlite" + (" oder demo.crd" if args.crd else ""))
    print("Medienordner: photos | Erwartete Exportergebnisse: expected.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
