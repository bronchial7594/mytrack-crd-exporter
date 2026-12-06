"""Independent end-to-end checks with synthetic GPS databases and images.

Run: python -m unittest discover -s tests -p test_export.py -v
The encryption fixture uses cryptography only for test-data creation.
"""
from __future__ import annotations

from contextlib import closing
import datetime as dt
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mytrack_export as app
from test_media import make_jpeg, make_tiff

try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except ImportError:
    Cipher = None


NS = {"g": "http://www.topografix.com/GPX/1/1",
      "k": "http://www.opengis.net/kml/2.2",
      "gx": "http://www.google.com/kml/ext/2.2"}
START = int(dt.datetime(2021, 10, 31, 12, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
SCHEMA = """
CREATE TABLE tRoute (_id INTEGER PRIMARY KEY, sid INTEGER, routeName TEXT,
 routeDesc TEXT, routeType INTEGER, beginTime INTEGER, endTime INTEGER,
 duration INTEGER, distance REAL, photos INTEGER, points TEXT);
CREATE TABLE tPosition (_id INTEGER PRIMARY KEY, lat REAL, lng REAL, lat1 REAL,
 lng1 REAL, alt REAL DEFAULT -9999, speed REAL DEFAULT -1,
 bearing REAL DEFAULT -1, accuracy REAL DEFAULT -1, positionTime INTEGER);
CREATE TABLE tRoutePause (_id INTEGER PRIMARY KEY, routeId INTEGER,
 fromTime INTEGER, toTime INTEGER);
CREATE TABLE tMarker (_id INTEGER PRIMARY KEY, lat0 REAL, lng0 REAL,
 markerDesc TEXT, makeTime INTEGER);
CREATE TABLE tShareRoutePhoto (_id INTEGER PRIMARY KEY, sid INTEGER, path TEXT,
 lat REAL, lng REAL, takeTime INTEGER, makeTime INTEGER);
CREATE TABLE tInAppShareRoute (_id INTEGER PRIMARY KEY, sid INTEGER,
 routeName TEXT, beginTime INTEGER, endTime INTEGER, points TEXT);
CREATE TABLE tImportedRoute (_id INTEGER PRIMARY KEY, routeName TEXT,
 routeDesc TEXT, beginTime INTEGER, endTime INTEGER, distance REAL);
CREATE TABLE tImportedLocation (_id INTEGER PRIMARY KEY, rid INTEGER,
 lat REAL, lng REAL, alt REAL DEFAULT -999, positionTime INTEGER);
"""


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "synthetic.sqlite"
        self.out = self.root / "output"
        self.media = self.root / "pictures"
        self.media.mkdir()
        with closing(sqlite3.connect(self.db)) as con, con:
            con.executescript(SCHEMA)

    def sql(self, command, values=()):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute(command, values)

    def route(self, rid=1, start=START, end=START + 10000, sid=101,
              name='Küste & <Wald> "Möwe"', description="Über Öland & <Meer>"):
        self.sql("INSERT INTO tRoute VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                 (rid, sid, name, description, 10, start, end, end - start,
                  1234.5, 0, "original raw route payload"))

    def point(self, seconds, lat=53.12345678901234, lon=10.98765432109876,
              alt=-9999, pid=None):
        self.sql("INSERT INTO tPosition (_id,lat,lng,lat1,lng1,alt,positionTime) VALUES (?,?,?,?,?,?,?)",
                 (pid, lat, lon, lat + .123 if lat is not None else None,
                  lon + .123 if lon is not None else None, alt,
                  START + seconds * 1000))

    def export(self, source=None, **options):
        return app.run_export(app.Options(
            source=Path(source or self.db), output=self.out,
            media=options.pop("media", None), photo_timezone="UTC",
            filename_times=False, **options), log=lambda message: None)

    def metadata(self, result):
        path = Path(result["output"]) / "Berichte" / "routen_metadaten.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def gpx(self, result, index=0):
        path = sorted((Path(result["output"]) / "GPX").glob("*.gpx"))[index]
        return ET.parse(path).getroot()

    def kml_segments(self, result):
        path = next((Path(result["output"]) / "KMZ").glob("*.kmz"))
        with zipfile.ZipFile(path) as archive:
            document = ET.fromstring(archive.read("doc.kml"))
        segments = document.findall(".//gx:Track", NS)
        for segment in segments:
            times = segment.findall("k:when", NS)
            coords = segment.findall("gx:coord", NS)
            self.assertEqual(len(times), len(coords))
            self.assertGreaterEqual(len(coords), 3)
            self.assertFalse((coords[0].text or "").strip())
            self.assertFalse((coords[-1].text or "").strip())
            self.assertTrue(all((coord.text or "").strip() for coord in coords[1:-1]))
        return segments

    def test_encrypted_recording_preserves_inclusive_wgs84_times_altitudes_and_metadata(self):
        if Cipher is None:
            self.skipTest("cryptography needed to create independent encrypted fixture")
        self.route()
        self.point(-1, lat=1, lon=2)
        self.point(0, alt=-9999)
        self.point(1, lat=53.22345678901234, alt=-14.25)
        self.point(10, lat=53.32345678901234, alt=12.5)
        self.point(11, lat=3, lon=4)
        original_db = self.db.read_bytes()
        key = hashlib.pbkdf2_hmac("sha1", b"PBKDF2WithHmacSHA1", b"besttrackappfromdq", 1027, 32)
        encryptor = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
        pad = 16 - len(original_db) % 16
        source = self.root / "synthetic.crd"
        source.write_bytes(encryptor.update(original_db + bytes([pad]) * pad) + encryptor.finalize())
        original_crd = source.read_bytes()
        result = self.export(source)
        self.assertEqual((result["routes_total"], result["gpx_files"], result["points"]), (1, 1, 3))
        gpx = self.gpx(result)
        points = gpx.findall("g:trk/g:trkseg/g:trkpt", NS)
        self.assertEqual([float(p.get("lat")) for p in points],
                         [53.12345678901234, 53.22345678901234, 53.32345678901234])
        self.assertEqual([p.findtext("g:time", namespaces=NS) for p in points],
                         ["2021-10-31T12:00:00.000Z", "2021-10-31T12:00:01.000Z", "2021-10-31T12:00:10.000Z"])
        self.assertIsNone(points[0].find("g:ele", NS))
        self.assertEqual(points[1].findtext("g:ele", namespaces=NS), "-14.25")
        self.assertEqual(gpx.findtext("g:trk/g:name", namespaces=NS), 'Küste & <Wald> "Möwe"')
        self.assertEqual(gpx.findtext("g:trk/g:desc", namespaces=NS), "Über Öland & <Meer>")
        metadata = self.metadata(result)[0]
        self.assertEqual(metadata["route"]["points"], "original raw route payload")
        self.assertEqual(source.read_bytes(), original_crd)
        self.assertEqual(self.db.read_bytes(), original_db)
        self.assertEqual((Path(result["output"]) / "Datenbank/mytracks.sqlite").read_bytes(), original_db)
        self.assertFalse((Path(result["output"]) / "UNVOLLSTAENDIG.txt").exists())

    def test_pauses_and_invalid_points_break_segments_without_deleting_valid_points(self):
        self.route()
        for seconds in range(7):
            self.point(seconds, lat=100 if seconds == 5 else 53 + seconds / 1000)
        self.sql("INSERT INTO tRoutePause VALUES (1,1,?,?)", (START + 2000, START + 4000))
        result = self.export()
        segments = self.gpx(result).findall("g:trk/g:trkseg", NS)
        self.assertEqual([len(s.findall("g:trkpt", NS)) for s in segments], [2, 2, 1, 1])
        self.assertEqual(result["points"], 6)
        self.assertEqual(result["invalid_points"], 1)
        report = self.metadata(result)[0]["export"]
        self.assertEqual(report["pauses"], [[START + 2000, START + 4000]])
        self.assertEqual(report["segments"], 4)
        kml_segments = self.kml_segments(result)
        self.assertEqual(len(kml_segments), 4)
        # Invalid point at t=5 breaks the drawing at the adjacent real points.
        self.assertEqual(kml_segments[2].findall("k:when", NS)[-1].text,
                         "2021-10-31T12:00:04.000Z")
        self.assertEqual(kml_segments[3].findall("k:when", NS)[0].text,
                         "2021-10-31T12:00:06.000Z")

    def test_kml_pause_sentinels_use_real_pause_boundaries_between_samples(self):
        self.route()
        for seconds in (0, 1, 6, 7):
            self.point(seconds, lat=53 + seconds / 1000)
        self.sql("INSERT INTO tRoutePause VALUES (1,1,?,?)", (START + 2500, START + 5500))
        result = self.export()
        segments = self.kml_segments(result)
        self.assertEqual(len(segments), 2)
        when = [[entry.text for entry in segment.findall("k:when", NS)] for segment in segments]
        self.assertEqual(when, [
            ["2021-10-31T12:00:00.000Z", "2021-10-31T12:00:00.000Z",
             "2021-10-31T12:00:01.000Z", "2021-10-31T12:00:02.500Z"],
            ["2021-10-31T12:00:05.500Z", "2021-10-31T12:00:06.000Z",
             "2021-10-31T12:00:07.000Z", "2021-10-31T12:00:07.000Z"],
        ])
        self.assertEqual(result["points"], 4)

    def test_untimed_imported_points_remain_in_gpx_and_no_partial_kmz(self):
        self.sql("INSERT INTO tImportedRoute VALUES (7,?,?,?,?,?)",
                 ("Import ohne Uhrzeit", "ungeplant", 0, 0, 50))
        self.sql("INSERT INTO tImportedLocation VALUES (1,7,53.1,10.1,-999,0)")
        self.sql("INSERT INTO tImportedLocation VALUES (2,7,53.2,10.2,-25,0)")
        self.sql("INSERT INTO tImportedLocation VALUES (3,7,53.3,10.3,-9999,0)")
        self.sql("INSERT INTO tImportedLocation VALUES (4,8,1,2,100,0)")
        result = self.export()
        self.assertEqual((result["gpx_files"], result["kmz_files"], result["points"]), (1, 0, 3))
        points = self.gpx(result).findall("g:trk/g:trkseg/g:trkpt", NS)
        self.assertTrue(all(p.find("g:time", NS) is None for p in points))
        self.assertIsNone(points[0].find("g:ele", NS))
        self.assertEqual(points[1].findtext("g:ele", namespaces=NS), "-25")
        self.assertIsNone(points[2].find("g:ele", NS))
        self.assertEqual(self.metadata(result)[0]["export"]["missing_times"], 3)
        self.assertTrue(self.metadata(result)[0]["export"]["warnings"])

    def test_only_own_photo_references_export_byte_exact_and_opentracks_kmz_links_resolve(self):
        self.route()
        self.point(0)
        self.point(10)
        image_bytes = make_jpeg(make_tiff(main={0x112: (3, [6])}))
        own = self.media / "own & photo.jpg"
        own.write_bytes(image_bytes)
        (self.media / "community.jpg").write_bytes(image_bytes)
        self.sql("INSERT INTO tShareRoutePhoto VALUES (1,101,?,?,?,?,?)",
                 ("/storage/emulated/0/DCIM/Camera/own & photo.jpg", 53.25, 10.25, START + 4000, START + 4000))
        self.sql("INSERT INTO tShareRoutePhoto VALUES (2,999,?,?,?,?,?)",
                 ("/storage/emulated/0/DCIM/Camera/community.jpg", 54, 11, START + 4000, START + 4000))
        self.sql("INSERT INTO tShareRoutePhoto VALUES (3,101,?,?,?,?,?)",
                 ("/storage/emulated/0/DCIM/missing.jpg", 53, 10, START + 2000, START + 2000))
        self.sql("INSERT INTO tInAppShareRoute VALUES (99,999,'Community cache',?,?,?)",
                 (START, START + 10000, "not our route"))
        result = self.export(media=self.media)
        self.assertEqual((result["routes_total"], result["media_copies"], result["kmz_photos"]), (1, 1, 1))
        self.assertEqual(result["missing_media_references"], 1)
        copies = list((Path(result["output"]) / "Medien").rglob("*.jpg"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), image_bytes)
        self.assertEqual(own.read_bytes(), image_bytes)
        archive_path = next((Path(result["output"]) / "KMZ").glob("*.kmz"))
        with zipfile.ZipFile(archive_path) as archive:
            self.assertIsNone(archive.testzip())
            document = ET.fromstring(archive.read("doc.kml")).find("k:Document", NS)
            photos = document.findall("k:PhotoOverlay", NS)
            self.assertEqual(len(photos), 1)
            photo = photos[0]
            self.assertEqual(photo.findtext("k:styleUrl", namespaces=NS), "#waypoint")
            self.assertEqual(photo.findtext("k:name", namespaces=NS), "own & photo.jpg")
            href = photo.findtext("k:Icon/k:href", namespaces=NS)
            self.assertIn(href, archive.namelist())
            self.assertEqual(archive.read(href), image_bytes)
            track = next(p for p in document.findall("k:Placemark", NS)
                         if p.findtext("k:styleUrl", namespaces=NS) == "#track")
            self.assertLess(list(document).index(photo), list(document).index(track))
            self.assertEqual(len([c for c in track.findall(".//gx:coord", NS)
                                  if (c.text or "").strip()]), 2)
            self.assertEqual(track.findtext('k:ExtendedData/k:Data[@name="type"]/k:value', namespaces=NS), "Hiking")
        segments = self.kml_segments(result)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0].findall("k:when", NS)[0].text, "2021-10-31T12:00:00.000Z")
        self.assertEqual(segments[0].findall("k:when", NS)[-1].text, "2021-10-31T12:00:10.000Z")

    def test_repeated_export_creates_new_directory_and_preserves_previous_files(self):
        self.route()
        self.point(0)
        first = self.export()
        first_root = Path(first["output"])
        previous = {p.relative_to(first_root): p.read_bytes() for p in first_root.rglob("*") if p.is_file()}
        sentinel = first_root / "do_not_touch.txt"
        sentinel.write_text("existing output", encoding="utf-8")
        second = self.export()
        self.assertNotEqual(first["output"], second["output"])
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "existing output")
        for name, data in previous.items():
            self.assertEqual((first_root / name).read_bytes(), data, str(name))

    def test_existing_media_destination_is_never_deleted_after_copy_refusal(self):
        self.route()
        self.point(0)
        self.point(10)
        (self.media / "own.jpg").write_bytes(make_jpeg(make_tiff()))
        self.sql("INSERT INTO tShareRoutePhoto VALUES (1,101,?,?,?,?,?)",
                 ("/DCIM/own.jpg", 53, 10, START + 4000, START + 4000))
        options = app.Options(self.db, self.out, self.media,
                              photo_timezone="UTC", filename_times=False)
        directory = self.root / "existing_media"
        directory.mkdir()
        target = directory / "0001_own.jpg"
        target.write_bytes(b"existing unrelated file")
        index = app.MediaIndex(self.media, self.out, options,
                               lambda message: None, lambda: None)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.row_factory = sqlite3.Row
            schema = app.inspect_schema(con)
            route = dict(con.execute("SELECT * FROM tRoute WHERE _id=1").fetchone())
            route.update(source_table="tRoute", key="tRoute:1")
            items, _ = app.prepare_media(con, schema, route, index, directory,
                                         options, lambda message: None, lambda: None)
        self.assertEqual(target.read_bytes(), b"existing unrelated file")
        self.assertEqual(len(items), 1)
        self.assertFalse(items[0]["copied"])
        self.assertIn("fehlgeschlagen", items[0]["status"])

    def test_export_folder_inside_media_is_not_scanned_again_on_second_run(self):
        self.route()
        self.point(0)
        self.point(10)
        (self.media / "own.jpg").write_bytes(make_jpeg(make_tiff()))
        self.sql("INSERT INTO tShareRoutePhoto VALUES (1,101,?,?,?,?,?)",
                 ("/DCIM/own.jpg", 53, 10, START + 4000, START + 4000))
        self.out = self.media / "exports"
        first = self.export(media=self.media)
        second = self.export(media=self.media)
        self.assertEqual(first["media_files_scanned"], 1)
        self.assertEqual(second["media_files_scanned"], 1)
        self.assertEqual(second["media_copies"], 1)

    def test_empty_database_and_route_without_points_have_explicit_report(self):
        result = self.export()
        self.assertEqual((result["routes_total"], result["gpx_files"]), (0, 0))
        self.route()
        result = self.export()
        self.assertEqual((result["routes_total"], result["gpx_files"]), (1, 0))
        self.assertIn("Keine gültigen GPS-Punkte", self.metadata(result)[0]["export"]["status"])

    def test_required_missing_position_columns_are_reported_without_fake_success(self):
        self.route()
        self.sql("DROP TABLE tPosition")
        self.sql("CREATE TABLE tPosition (_id INTEGER PRIMARY KEY, lat REAL, positionTime INTEGER)")
        result = self.export()
        self.assertEqual(result["gpx_files"], 0)
        report = self.metadata(result)[0]["export"]
        self.assertTrue(report["status"].startswith("Nicht exportiert:"))
        self.assertIn("GPS-Spalten", report["status"])

    def test_corrupt_sqlite_is_rejected_and_marked_incomplete(self):
        self.route()
        damaged = bytearray(self.db.read_bytes())
        damaged[100] = 0xFF  # Invalid page-1 B-tree type, outside the file header.
        self.db.write_bytes(damaged)
        original = self.db.read_bytes()
        with self.assertRaises((sqlite3.DatabaseError, app.ExportError)):
            self.export()
        self.assertEqual(self.db.read_bytes(), original)
        unfinished = list(self.out.rglob("UNVOLLSTAENDIG.txt"))
        self.assertEqual(len(unfinished), 1)
        self.assertIn("nicht abgeschlossen", unfinished[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
