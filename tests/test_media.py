"""Synthetic media metadata tests; no personal files or third-party modules."""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media_info


def make_tiff(*, exif=None, gps=None, main=None, order="<"):
    """Build small independent TIFF fixtures with real IFD pointers."""
    main = dict(main or {})
    if exif is not None:
        main[0x8769] = (4, [0])
    if gps is not None:
        main[0x8825] = (4, [0])
    main_offset = 8
    exif_offset = main_offset + 2 + len(main) * 12 + 4
    gps_offset = exif_offset + (2 + len(exif) * 12 + 4 if exif is not None else 0)
    payload_offset = gps_offset + (2 + len(gps) * 12 + 4 if gps is not None else 0)
    if exif is not None:
        main[0x8769] = (4, [exif_offset])
    if gps is not None:
        main[0x8825] = (4, [gps_offset])
    data = bytearray(payload_offset)
    data[:8] = (b"II" if order == "<" else b"MM") + struct.pack(order + "HI", 42, 8)

    def write_ifd(offset, entries):
        struct.pack_into(order + "H", data, offset, len(entries))
        for i, (tag, (kind, values)) in enumerate(sorted(entries.items())):
            if kind == 2:
                raw = values.encode("ascii") + b"\0"
                count = len(raw)
            elif kind == 5:
                count = len(values)
                raw = b"".join(struct.pack(order + "II", *pair) for pair in values)
            else:
                count = len(values)
                raw = struct.pack(order + {1: "B", 3: "H", 4: "I"}[kind] * count, *values)
            here = offset + 2 + 12 * i
            struct.pack_into(order + "HHI", data, here, tag, kind, count)
            if len(raw) <= 4:
                data[here + 8:here + 12] = raw.ljust(4, b"\0")
            else:
                struct.pack_into(order + "I", data, here + 8, len(data))
                data.extend(raw)
                if len(data) % 2:
                    data.append(0)
        struct.pack_into(order + "I", data, offset + 2 + 12 * len(entries), 0)

    write_ifd(main_offset, main)
    if exif is not None:
        write_ifd(exif_offset, exif)
    if gps is not None:
        write_ifd(gps_offset, gps)
    return bytes(data)


def make_jpeg(tiff):
    payload = b"Exif\0\0" + tiff
    # APP0 and a non-EXIF APP1 ensure the scanner reaches the actual EXIF block.
    return (b"\xff\xd8\xff\xe0\x00\x02"
            + b"\xff\xe1\x00\x06test"
            + b"\xff\xe1" + struct.pack(">H", len(payload) + 2)
            + payload + b"\xff\xd9")


def timestamp_ms(year, month, day, hour, minute, second, *, offset=0, microsecond=0):
    value = dt.datetime(year, month, day, hour, minute, second, microsecond,
                        tzinfo=dt.timezone(dt.timedelta(minutes=offset)))
    return round(value.timestamp() * 1000)


def valid_gps():
    return {
        1: (2, "N"), 2: (5, [(53, 1), (30, 1), (30, 1)]),
        3: (2, "E"), 4: (5, [(10, 1), (15, 1), (45, 1)]),
    }


class MediaMetadataTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, name, data=b"not an image"):
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_jpeg_original_offset_subseconds_gps_and_source_unchanged(self):
        tiff = make_tiff(exif={
            0x9003: (2, "2021:10:31 12:34:56"),
            0x9011: (2, "+02:30"), 0x9291: (2, "125"),
            0x9004: (2, "2020:01:01 00:00:00"),
        }, gps=valid_gps(), main={0x112: (3, [6])})
        path = self.write("IMG_20300101_010203.jpg", make_jpeg(tiff))
        original = path.read_bytes()
        info = media_info.read_media_info(path, timezone="-08:00")
        self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 34, 56,
                                                     offset=150, microsecond=125000))
        self.assertEqual(info["time_source"], "EXIF DateTimeOriginal")
        self.assertFalse(info["timezone_assumed"])
        self.assertAlmostEqual(info["lat"], 53 + 30 / 60 + 30 / 3600)
        self.assertAlmostEqual(info["lon"], 10 + 15 / 60 + 45 / 3600)
        self.assertEqual(info["orientation"], 6)
        self.assertEqual(info["error"], "")
        self.assertEqual(path.read_bytes(), original)

    def test_south_west_gps_and_big_endian_tiff(self):
        gps = valid_gps()
        gps[1], gps[3] = (2, "S"), (2, "W")
        path = self.write("photo.tif", make_tiff(gps=gps, order=">"))
        info = media_info.read_media_info(path)
        self.assertAlmostEqual(info["lat"], -(53 + 30 / 60 + 30 / 3600))
        self.assertAlmostEqual(info["lon"], -(10 + 15 / 60 + 45 / 3600))
        self.assertIsNone(info["time_ms"])

    def test_gps_utc_time_does_not_use_assumed_timezone(self):
        gps = valid_gps()
        gps[7] = (5, [(12, 1), (34, 1), (113, 2)])
        gps[0x1D] = (2, "2021:10:31")
        path = self.write("photo.jpg", make_jpeg(make_tiff(gps=gps)))
        info = media_info.read_media_info(path, timezone="-11:00")
        self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 34, 56,
                                                     microsecond=500000))
        self.assertEqual(info["time_source"], "EXIF GPS UTC")
        self.assertFalse(info["timezone_assumed"])

    def test_invalid_gps_components_are_not_normalized_into_valid_location(self):
        for invalid in [(53, 120, 0), (53, 0, 60), (90, 1, 0)]:
            with self.subTest(invalid=invalid):
                gps = valid_gps()
                gps[2] = (5, [(x, 1) for x in invalid])
                gps[7] = (5, [(12, 1), (0, 1), (0, 1)])
                gps[0x1D] = (2, "2021:10:31")
                path = self.write("photo.jpg", make_jpeg(make_tiff(gps=gps)))
                info = media_info.read_media_info(path)
                self.assertIsNone(info["lat"])
                self.assertIsNone(info["lon"])
                # Bad coordinates must not destroy independently valid UTC time.
                self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 0, 0))

    def test_zero_denominator_gps_rational_is_ignored(self):
        gps = valid_gps()
        gps[4] = (5, [(10, 0), (15, 1), (45, 1)])
        path = self.write("photo.jpg", make_jpeg(make_tiff(gps=gps)))
        info = media_info.read_media_info(path)
        self.assertIsNone(info["lat"])
        self.assertIsNone(info["lon"])

    def test_invalid_gps_time_does_not_roll_into_another_day(self):
        for h, m, s in [(25, 0, 0), (12, 61, 0), (12, 0, 70), (12, 0, 60)]:
            with self.subTest(time=(h, m, s)):
                gps = {7: (5, [(h, 1), (m, 1), (s, 1)]), 0x1D: (2, "2021:10:31")}
                path = self.write("photo.jpg", make_jpeg(make_tiff(gps=gps)))
                self.assertIsNone(media_info.read_media_info(path)["time_ms"])

    def test_filename_fallback_and_fixed_timezone(self):
        for name in ["IMG_20211031_123456.jpg", "2021-10-31T12-34-56.mp4"]:
            with self.subTest(name=name):
                info = media_info.read_media_info(self.write(name), timezone="+02:00")
                self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 34, 56, offset=120))
                self.assertEqual(info["time_source"], "Dateiname (Annahme)")
                self.assertTrue(info["timezone_assumed"])

    def test_filename_opt_out_retains_exif_but_disables_filename_guess(self):
        path = self.write("IMG_20211031_123456.jpg")
        self.assertIsNone(media_info.read_media_info(path, filename_times=False)["time_ms"])
        path.write_bytes(make_jpeg(make_tiff(exif={0x9003: (2, "2021:10:31 12:34:56")})))
        info = media_info.read_media_info(path, timezone="UTC", filename_times=False)
        self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 34, 56))
        self.assertEqual(info["time_source"], "EXIF DateTimeOriginal")

    def test_no_file_mtime_fallback(self):
        path = self.write("photo_without_date.jpg")
        mtime = timestamp_ms(2021, 10, 31, 12, 34, 56) / 1000
        os.utime(path, (mtime, mtime))
        info = media_info.read_media_info(path, timezone="UTC")
        self.assertIsNone(info["time_ms"])
        self.assertEqual(info["time_source"], "")

    def test_bad_tiff_pointer_reports_error_and_allows_filename_fallback(self):
        tiff = b"II" + struct.pack("<HI", 42, 0xFFFFFFF0)
        path = self.write("IMG_20211031_123456.jpg", make_jpeg(tiff))
        info = media_info.read_media_info(path, timezone="UTC")
        self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 34, 56))
        self.assertIn("Metadaten nicht lesbar", info["error"])

    def test_invalid_calendar_date_is_not_used(self):
        path = self.write("IMG_20211331_123456.jpg",
                          make_jpeg(make_tiff(exif={0x9003: (2, "2021:02:31 12:00:00")})))
        self.assertIsNone(media_info.read_media_info(path)["time_ms"])

    def test_invalid_original_date_falls_back_to_digitized(self):
        path = self.write("photo.jpg", make_jpeg(make_tiff(exif={
            0x9003: (2, "broken"), 0x9004: (2, "2021:10:31 12:34:56"),
            0x9012: (2, "-03:00"),
        })))
        info = media_info.read_media_info(path, timezone="UTC")
        self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 34, 56, offset=-180))
        self.assertEqual(info["time_source"], "EXIF DateTimeDigitized")

    def test_malformed_and_truncated_data_never_produces_a_timestamp(self):
        for blob in [b"", b"\xff\xd8\xff\xe1\x00", b"II*\0",
                     b"II*\0\x08\0\0\0\xff\x07",
                     b"MM\0*\0\0\0\x08\0\x01"]:
            with self.subTest(blob=blob):
                path = self.write("broken.jpg", make_jpeg(blob))
                self.assertIsNone(media_info.read_media_info(path)["time_ms"])

    def test_png_and_webp_exif_metadata(self):
        tiff = make_tiff(exif={0x9003: (2, "2021:10:31 12:34:56"), 0x9011: (2, "+00:00")})
        kind = b"eXIf"
        png = (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", len(tiff)) + kind + tiff
               + struct.pack(">I", zlib.crc32(kind + tiff)))
        for prefix in [b"", b"Exif\0\0"]:
            payload = prefix + tiff
            chunk = b"EXIF" + struct.pack("<I", len(payload)) + payload + b"\0" * (len(payload) % 2)
            webp = b"RIFF" + struct.pack("<I", len(chunk) + 4) + b"WEBP" + chunk
            path = self.write("photo.webp", webp)
            self.assertEqual(media_info.read_media_info(path)["time_ms"],
                             timestamp_ms(2021, 10, 31, 12, 34, 56))
        path = self.write("photo.png", png)
        self.assertEqual(media_info.read_media_info(path)["time_ms"],
                         timestamp_ms(2021, 10, 31, 12, 34, 56))

    def test_explicit_clock_shift(self):
        path = self.write("IMG_20211031_123456.mp4")
        info = media_info.read_media_info(path, timezone="UTC", shift_minutes=-30)
        self.assertEqual(info["time_ms"], timestamp_ms(2021, 10, 31, 12, 4, 56))

    @unittest.skipUnless(hasattr(time, "tzset"), "OS does not expose tzset")
    def test_local_timezone_uses_historical_daylight_saving(self):
        old = os.environ.get("TZ")
        try:
            # POSIX TZ string avoids depending on installed IANA timezone data.
            os.environ["TZ"] = "EST5EDT,M3.2.0/2,M11.1.0/2"
            time.tzset()
            for name, month, offset in [("IMG_20210115_120000.jpg", 1, -300),
                                        ("IMG_20210715_120000.jpg", 7, -240)]:
                with self.subTest(name=name):
                    info = media_info.read_media_info(self.write(name), timezone="local")
                    self.assertEqual(info["time_ms"], timestamp_ms(2021, month, 15, 12, 0, 0, offset=offset))
                    self.assertTrue(info["timezone_assumed"])
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()

    def test_timezone_validation(self):
        self.assertIsNone(media_info.parse_timezone("local"))
        self.assertEqual(media_info.parse_timezone("UTC"), dt.timezone.utc)
        self.assertEqual(media_info.parse_timezone("+0530").utcoffset(None), dt.timedelta(hours=5, minutes=30))
        for value in ["+14:01", "+25:00", "+02:60", "Berlin", "+2:00"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                media_info.parse_timezone(value)


if __name__ == "__main__":
    unittest.main()
