"""Local media metadata, without downloads or third-party packages.

Reads EXIF in JPEG, TIFF, PNG and WebP. Other formats can still be matched by
an existing database reference or by a date in their filename. Never uses the
file modification time as a recording time. Original files are never changed.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import struct
from pathlib import Path

MEDIA_EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".tif", ".tiff", ".webp",
    ".heic", ".heif", ".avif", ".mp4", ".mov", ".m4v", ".3gp", ".mkv",
    ".avi", ".wav", ".m4a", ".mp3", ".ogg", ".aac", ".flac",
}
KMZ_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def parse_timezone(value: str):
    value = value.strip()
    if value.lower() in {"local", "lokal", "pc-ortszeit"}:
        return None  # datetime.timestamp() applies OS historical local DST.
    if value.upper() in {"UTC", "Z", "+00:00"}:
        return dt.timezone.utc
    match = re.fullmatch(r"([+-])(\d{2}):?(\d{2})", value)
    if not match:
        raise ValueError("Foto-Zeitzone muss local, UTC oder z. B. +02:00 sein.")
    hours, minutes = int(match[2]), int(match[3])
    if hours > 14 or minutes > 59 or (hours == 14 and minutes):
        raise ValueError("Ungültiger UTC-Versatz der Foto-Zeitzone.")
    delta = dt.timedelta(hours=hours, minutes=minutes)
    return dt.timezone(delta if match[1] == "+" else -delta)


def exif_block(path: Path) -> bytes:
    """Return bounded TIFF metadata only, not the image/video payload."""
    with path.open("rb") as stream:
        first = stream.read(12)
        stream.seek(0)
        if first[:2] == b"\xff\xd8":
            stream.read(2)
            for _ in range(4096):
                lead = stream.read(1)
                if lead != b"\xff":
                    return b""
                marker = stream.read(1)
                while marker == b"\xff":
                    marker = stream.read(1)
                if marker in {b"", b"\xda", b"\xd9"}:
                    return b""
                if marker == b"\x01" or (marker and 0xD0 <= marker[0] <= 0xD7):
                    continue
                raw_size = stream.read(2)
                if len(raw_size) != 2:
                    return b""
                size = int.from_bytes(raw_size, "big") - 2
                if size < 0:
                    return b""
                if marker == b"\xe1":
                    data = stream.read(size)
                    if data.startswith(b"Exif\0\0"):
                        return data[6:]
                else:
                    stream.seek(size, 1)
                if stream.tell() > 64 * 1024 * 1024:
                    return b""
        elif first[:4] in {b"II*\0", b"MM\0*"}:
            return stream.read(4 * 1024 * 1024)
        elif first[:8] == b"\x89PNG\r\n\x1a\n":
            stream.read(8)
            for _ in range(4096):
                header = stream.read(8)
                if len(header) != 8:
                    return b""
                size, kind = int.from_bytes(header[:4], "big"), header[4:]
                if kind == b"eXIf" and size <= 1024 * 1024:
                    return stream.read(size)
                if kind == b"IEND":
                    return b""
                stream.seek(size + 4, 1)
        elif first[:4] == b"RIFF" and first[8:12] == b"WEBP":
            stream.read(12)
            end = int.from_bytes(first[4:8], "little") + 8
            for _ in range(4096):
                header = stream.read(8)
                if len(header) != 8 or stream.tell() > end:
                    return b""
                size = int.from_bytes(header[4:], "little")
                if header[:4] == b"EXIF" and size <= 1024 * 1024:
                    data = stream.read(size)
                    return data[6:] if data.startswith(b"Exif\0\0") else data
                stream.seek(size + (size % 2), 1)
    return b""


def decode_tiff(data: bytes) -> dict:
    if len(data) < 8 or data[:2] not in {b"II", b"MM"}:
        return {}
    order = "<" if data[:2] == b"II" else ">"

    def unpack(fmt, offset):
        size = struct.calcsize(order + fmt)
        if offset < 0 or offset + size > len(data):
            raise ValueError("EXIF-Offset außerhalb des Datenblocks")
        return struct.unpack_from(order + fmt, data, offset)

    if unpack("H", 2)[0] != 42:
        return {}
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}

    def ifd(offset):
        if not isinstance(offset, int) or offset <= 0:
            return {}
        count = unpack("H", offset)[0]
        if count > 2048:
            return {}
        result = {}
        for i in range(count):
            here = offset + 2 + i * 12
            tag, typ, n = unpack("HHI", here)
            size = sizes.get(typ, 0) * n
            if not size or size > len(data):
                continue
            pointer = here + 8 if size <= 4 else unpack("I", here + 8)[0]
            if pointer < 0 or pointer + size > len(data):
                continue
            raw = data[pointer:pointer + size]
            if typ == 2:
                value = raw.split(b"\0", 1)[0].decode("ascii", errors="replace").strip()
            elif typ in {1, 7}:
                value = raw[0] if n == 1 else raw
            elif typ in {3, 4, 9}:
                values = struct.unpack(order + {3: "H", 4: "I", 9: "i"}[typ] * n, raw)
                value = values[0] if n == 1 else values
            else:
                values = struct.unpack(order + ("I" if typ == 5 else "i") * (2 * n), raw)
                ratios = tuple(values[j] / values[j + 1] if values[j + 1] else float("nan")
                               for j in range(0, len(values), 2))
                value = ratios[0] if n == 1 else ratios
            result[tag] = value
        return result

    main = ifd(unpack("I", 4)[0])
    exif = ifd(main.get(0x8769, 0))
    gps = ifd(main.get(0x8825, 0))
    result = {"orientation": main.get(0x112)}
    for tag, offset_tag, subsec_tag, name, table in [
        (0x9003, 0x9011, 0x9291, "EXIF DateTimeOriginal", exif),
        (0x9004, 0x9012, 0x9292, "EXIF DateTimeDigitized", exif),
        (0x132, 0x9010, 0x9290, "EXIF DateTime", main),
    ]:
        raw = table.get(tag)
        if isinstance(raw, str) and raw:
            try:
                value = dt.datetime.strptime(raw[:19], "%Y:%m:%d %H:%M:%S")
                subsec = exif.get(subsec_tag, "")
                if isinstance(subsec, str) and subsec.isdigit():
                    value = value.replace(microsecond=int((subsec + "000000")[:6]))
                offset = exif.get(offset_tag)
                if isinstance(offset, str) and offset:
                    value = value.replace(tzinfo=parse_timezone(offset))
                result.update(datetime=value, time_source=name, datetime_raw=raw)
                break
            except (ValueError, OverflowError):
                continue
    def gps_degrees(values, reference, positive, negative, limit):
        if (not isinstance(values, tuple) or len(values) != 3
                or reference not in {positive, negative}):
            return None
        degrees, minutes, seconds = values
        if (not all(math.isfinite(x) for x in values)
                or not 0 <= degrees <= limit
                or not 0 <= minutes < 60 or not 0 <= seconds < 60):
            return None
        value = degrees + minutes / 60 + seconds / 3600
        if value > limit:
            return None
        return -value if reference == negative else value

    try:
        lat = gps_degrees(gps.get(2), gps.get(1), "N", "S", 90)
        lon = gps_degrees(gps.get(4), gps.get(3), "E", "W", 180)
        if lat is not None and lon is not None:
            result.update(lat=lat, lon=lon)
    except (ValueError, TypeError, OverflowError):
        pass
    try:
        if "datetime" not in result and isinstance(gps.get(0x1D), str):
            h, m, s = gps[7]
            if (not all(math.isfinite(x) for x in (h, m, s))
                    or not 0 <= h < 24 or not 0 <= m < 60 or not 0 <= s < 61
                    or (s >= 60 and (h != 23 or m != 59))):
                raise ValueError("Ungültige EXIF-GPS-Uhrzeit")
            value = dt.datetime.strptime(gps[0x1D], "%Y:%m:%d").replace(tzinfo=dt.timezone.utc)
            value += dt.timedelta(hours=h, minutes=m, seconds=s)
            result.update(datetime=value, time_source="EXIF GPS UTC", datetime_raw=value.isoformat())
    except (ValueError, TypeError, KeyError, OverflowError):
        pass
    return result


FILENAME_DATE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})[-_]?(\d{2})[-_]?(\d{2})[T _-]?"
    r"(\d{2})[-_:]?(\d{2})[-_:]?(\d{2})(?!\d)"
)


def read_media_info(path: Path, timezone="local", filename_times=True, shift_minutes=0) -> dict:
    tz = parse_timezone(timezone)
    result = {"path": path, "time_ms": None, "time_source": "", "lat": None,
              "lon": None, "timezone_assumed": False, "error": ""}
    try:
        result.update(decode_tiff(exif_block(path)))
    except (OSError, ValueError, struct.error, OverflowError, TypeError) as error:
        result["error"] = "Metadaten nicht lesbar: " + str(error)
    value = result.pop("datetime", None)
    if value is None and filename_times:
        match = FILENAME_DATE.search(path.stem)
        if match:
            try:
                value = dt.datetime(*map(int, match.groups()))
                result.update(time_source="Dateiname (Annahme)", datetime_raw=match.group(0))
            except ValueError:
                pass
    if value is not None:
        try:
            if value.tzinfo is None:
                result["timezone_assumed"] = True
                value = value.replace(tzinfo=tz)
            timestamp = round((value.timestamp() + float(shift_minutes) * 60) * 1000)
            if timestamp > 0:
                result["time_ms"] = timestamp
        except (ValueError, OverflowError, OSError):
            result["error"] = "Aufnahmezeit ungültig oder außerhalb des unterstützten Bereichs"
    return result
