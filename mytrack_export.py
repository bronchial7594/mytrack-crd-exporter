#!/usr/bin/env python3
"""Offline My Track 6.7 CRD recovery: GPX, OpenTracks KMZ and local media.

No network operations. Source backups and photos are opened read-only.
Python 3.10+; on Windows no third-party packages are needed.
"""
from __future__ import annotations

import argparse
import bisect
import csv
import datetime as dt
import json
import math
import os
import queue
import re
import shutil
import sqlite3
import sys
import threading
import traceback
import uuid
import zipfile
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from xml.sax.saxutils import escape

from crd_crypto import decrypt_database
from media_info import (MEDIA_EXTENSIONS, KMZ_IMAGE_EXTENSIONS,
                        read_media_info, parse_timezone)

VERSION = "1.0.1"
APP_NAME = "My Track CRD Export"
GPX_NS = "http://www.topografix.com/GPX/1/1"
KML_NS = "http://www.opengis.net/kml/2.2"
GX_NS = "http://www.google.com/kml/ext/2.2"
OT_NS = "http://opentracksapp.com/xmlschemas/v1"
OWN_NS = "urn:mytrack-crd-export:1"
UUID_NAMESPACE = uuid.UUID("adc19c04-9ad5-4e98-b4c3-96b4a2d704b8")
SPORTS = {10: "Hiking", 11: "Run", 12: "Rowing", 13: "Skiing", 14: "Skating",
          15: "Horse riding", 16: "Bike", 17: "Motor", 18: "Bus", 19: "Car",
          20: "Boat", 21: "Flight", 22: "Train"}


class ExportError(Exception):
    pass


class ExportCancelled(Exception):
    pass


@dataclass
class Options:
    source: Path
    output: Path
    media: Path | None = None
    photo_timezone: str = "local"
    photo_time_shift: float = 0
    filename_times: bool = True
    kmz: bool = True
    imported: bool = True
    photo_max_gap: int = 300


def xml(value) -> str:
    value = str(value if value is not None else "")
    value = re.sub(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD\U00010000-\U0010FFFF]", "", value)
    return escape(value, {'"': "&quot;", "'": "&apos;"})


def number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def integer(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def decimal(value):
    # GPX decimal fields cannot contain exponential notation.
    text = format(Decimal(str(float(value))), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", "+0", ""} else text


def utc_time(value):
    value = integer(value)
    if value <= 0:
        return None
    try:
        return dt.datetime.fromtimestamp(value / 1000, dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError, OSError):
        return None


def coordinates(lat, lon):
    lat, lon = number(lat), number(lon)
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    # +180 and -180 are the same meridian; GPX 1.1 uses maxExclusive=180.
    return lat, -180.0 if lon == 180 else lon


def safe_name(value, limit=70):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value or "Tour"))
    value = re.sub(r"\s+", " ", value).strip(" .")[:limit].rstrip(" .") or "Tour"
    value = value.encode("utf-8")[:120].decode("utf-8", errors="ignore").rstrip(" .") or "Tour"
    if value.split(".", 1)[0].upper() in {"CON", "PRN", "AUX", "NUL", *("COM" + str(n) for n in range(10)), *("LPT" + str(n) for n in range(10))}:
        value = "_" + value
    return value


def csv_value(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return "" if value is None else value


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_value(row.get(key)) for key in fields})


def inspect_schema(connection):
    result = {}
    for row in connection.execute("SELECT name, type, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"):
        name, typ, statement = row
        if typ == "table" and not (statement or "").upper().startswith("CREATE VIRTUAL"):
            # Names come from SQLite; escape before PRAGMA identifier use.
            columns = connection.execute('PRAGMA table_info("' + name.replace('"', '""') + '")')
            result[name] = {r[1] for r in columns}
    if not any(t in result for t in ("tRoute", "tImportedRoute")):
        raise ExportError("Keine My-Track-Tabellen gefunden. Diese Datei passt nicht zum Format der untersuchten App.")
    return result


def point_query(route, schema, nearest=None):
    imported = route["source_table"] == "tImportedRoute"
    table = "tImportedLocation" if imported else "tPosition"
    required = {"lat", "lng", "positionTime"} | ({"rid"} if imported else set())
    if not required.issubset(schema.get(table, set())):
        raise ExportError(f"Tabelle {table} fehlt oder hat nicht die erwarteten GPS-Spalten.")
    parts, params = [], []
    if imported:
        parts.append("rid=?")
        params.append(route["_id"])
    else:
        start, end = integer(route.get("beginTime")), integer(route.get("endTime"))
        if not utc_time(start) or end < start:
            raise ExportError("Tour hat keinen gültigen Zeitraum; GPS-Punkte sind nicht sicher zuordenbar.")
        parts.append("positionTime>=? AND positionTime<=?")
        params.extend([start, end])
    direction = "ASC"
    if nearest:
        value, side = nearest
        parts.append("positionTime" + ("<=?" if side == "before" else ">=?"))
        params.append(value)
        parts.append("lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180 AND positionTime>0")
        direction = "DESC" if side == "before" else "ASC"
    order = "positionTime " + direction
    if "_id" in schema[table]:
        order += ", _id " + direction
    sql = f'SELECT * FROM "{table}" WHERE ' + " AND ".join(parts) + " ORDER BY " + order
    return sql + (" LIMIT 1" if nearest else ""), params


def nearest_point(connection, schema, route, timestamp):
    candidates = []
    for side in ("before", "after"):
        sql, params = point_query(route, schema, (timestamp, side))
        row = connection.execute(sql, params).fetchone()
        if row and coordinates(row["lat"], row["lng"]):
            candidates.append(dict(row))
    return min(candidates, key=lambda p: abs(integer(p["positionTime"]) - timestamp)) if candidates else None


def route_pauses(connection, schema, route):
    if route["source_table"] != "tRoute" or not {"routeId", "fromTime", "toTime"}.issubset(schema.get("tRoutePause", set())):
        return []
    start, end = integer(route.get("beginTime")), integer(route.get("endTime"))
    return [(integer(r[0]), integer(r[1])) for r in connection.execute(
        "SELECT fromTime,toTime FROM tRoutePause WHERE routeId=? ORDER BY fromTime", (route["_id"],))
        if start <= integer(r[0]) < integer(r[1]) <= end]


def route_markers(connection, schema, route):
    imported = route["source_table"] == "tImportedRoute"
    table = "tImportedMarker" if imported else "tMarker"
    lat, lon = ("lat", "lng") if imported else ("lat0", "lng0")
    required = {lat, lon, "makeTime"} | ({"rid"} if imported else set())
    if not required.issubset(schema.get(table, set())):
        return []
    if imported:
        query, params = f"SELECT * FROM {table} WHERE rid=? ORDER BY makeTime", (route["_id"],)
    else:
        query, params = f"SELECT * FROM {table} WHERE makeTime>=? AND makeTime<? ORDER BY makeTime", (route.get("beginTime", 0), route.get("endTime", 0))
    result = []
    for row in connection.execute(query, params):
        row = dict(row)
        pos = coordinates(row.get(lat), row.get(lon))
        if pos:
            result.append({"lat": pos[0], "lon": pos[1], "time_ms": row.get("makeTime"),
                           "name": row.get("markerDesc") or "Markierung", "desc": ""})
    return result


class MediaIndex:
    def __init__(self, root, excluded, options, log, check):
        self.root, self.items, self.by_name, self.used = root, [], {}, {}
        self.issues = []
        if root:
            log("Lese lokale Medien und Aufnahmezeiten …")
            def walk_error(error):
                self.issues.append(str(error))
                log("Medienordner nicht lesbar: " + str(error))
            for directory, subdirs, files in os.walk(root, followlinks=False, onerror=walk_error):
                base = Path(directory)
                def eligible_directory(name):
                    path = base / name
                    prior_export = ((path / "Berichte" / "ergebnis.json").is_file()
                                    or (path / "UNVOLLSTAENDIG.txt").is_file()) and (path / "Datenbank").is_dir()
                    return not path.is_symlink() and path.resolve() != excluded and not prior_export
                subdirs[:] = sorted(d for d in subdirs if eligible_directory(d))
                for name in sorted(files):
                    check()
                    path = base / name
                    if path.suffix.lower() not in MEDIA_EXTENSIONS or path.is_symlink():
                        continue
                    item = read_media_info(path, options.photo_timezone, options.filename_times, options.photo_time_shift)
                    item["relative"] = path.relative_to(root).as_posix()
                    self.items.append(item)
                    self.by_name.setdefault(path.name.casefold(), []).append(item)
                    if len(self.items) % 500 == 0:
                        log(f"{len(self.items)} Mediendateien geprüft …")
            log(f"{len(self.items)} Mediendateien gefunden; {sum(bool(i['time_ms']) for i in self.items)} mit lesbarer Aufnahmezeit.")
        self.timed = sorted((i for i in self.items if i["time_ms"]), key=lambda x: x["time_ms"])
        self.times = [i["time_ms"] for i in self.timed]

    def resolve(self, reference):
        normalized = str(reference).replace("\\", "/")
        try:
            normalized = urlsplit(normalized).path
        except ValueError:
            pass
        clean = unquote(normalized).casefold()
        name = clean.rstrip("/").split("/")[-1]
        candidates = self.by_name.get(name, [])
        if len(candidates) <= 1:
            return (candidates[0], "Dateiname aus Datenbank") if candidates else (None, "Datei nicht gefunden")
        suffix_matches = []
        for item in candidates:
            relative = item["relative"].casefold()
            if "/" in relative and (clean.endswith("/" + relative) or relative.endswith("/" + clean.lstrip("/"))):
                suffix_matches.append(item)
        if len(suffix_matches) == 1:
            return suffix_matches[0], "Pfad aus Datenbank"
        return None, "Dateiname mehrfach vorhanden; keine eindeutige Zuordnung"

    def for_route(self, connection, schema, route):
        found, missing = {}, []
        start, end = integer(route.get("beginTime")), integer(route.get("endTime"))
        if start > 0 and end >= start:
            left, right = bisect.bisect_left(self.times, start), bisect.bisect_left(self.times, end)
            for original in self.timed[left:right]:
                item = dict(original)
                item["match"] = "Aufnahmezeit im Tourzeitraum"
                item["ref"] = ""
                found[str(item["path"])] = item
        refs = []
        if integer(route.get("sid")) > 0 and {"sid", "path"}.issubset(schema.get("tShareRoutePhoto", set())):
            refs.extend(dict(r) for r in connection.execute("SELECT * FROM tShareRoutePhoto WHERE sid=?", (route["sid"],)))
        if {"path", "takeTime"}.issubset(schema.get("tUploadedPhoto", set())) and start > 0 and end >= start:
            refs.extend(dict(r) for r in connection.execute("SELECT * FROM tUploadedPhoto WHERE takeTime>=? AND takeTime<?", (start, end)))
        seen_refs = set()
        for ref in refs:
            reference = ref.get("path") or ""
            if not reference or reference in seen_refs:
                continue
            seen_refs.add(reference)
            original, basis = self.resolve(reference)
            if original is None:
                missing.append({"reference": reference, "status": basis,
                                "time_utc": utc_time(ref.get("takeTime"))})
                continue
            item = dict(original)
            item.update(match=basis, ref=reference)
            if utc_time(ref.get("takeTime")):
                item.update(time_ms=integer(ref["takeTime"]), time_source="Datenbank takeTime", timezone_assumed=False)
            pos = coordinates(ref.get("lat"), ref.get("lng"))
            if item.get("lat") is None and pos and pos != (0.0, 0.0):
                item.update(lat=pos[0], lon=pos[1], position_source="Datenbank")
            found[str(item["path"])] = item
        return sorted(found.values(), key=lambda i: (i.get("time_ms") or 0, str(i["path"]))), missing


def prepare_media(connection, schema, route, index, directory, options, log, check):
    items, missing = index.for_route(connection, schema, route)
    result = []
    for count, item in enumerate(items, 1):
        check()
        item = dict(item)
        item.update(copied="", kmz_entry="", status="", gps_gap_seconds=None)
        pos = coordinates(item.get("lat"), item.get("lon"))
        if pos:
            item["position_source"] = item.get("position_source", "EXIF GPS")
        elif utc_time(item.get("time_ms")):
            try:
                point = nearest_point(connection, schema, route, item["time_ms"])
            except ExportError:
                point = None
            if point:
                gap = abs(integer(point["positionTime"]) - item["time_ms"]) / 1000
                item["gps_gap_seconds"] = gap
                if gap <= options.photo_max_gap:
                    pos = coordinates(point["lat"], point["lng"])
                    item["position_source"] = "Nächster Trackpunkt (Näherung)"
        if pos:
            item["lat"], item["lon"] = pos
        else:
            item["position_source"] = "Keine sichere GPS-Zuordnung"
        filename = f"{count:04d}_" + safe_name(item["path"].stem, 65) + item["path"].suffix.lower()
        target, created_here = None, False
        try:
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / filename
            # An exclusive destination protects against accidental overwrite.
            with item["path"].open("rb") as source, target.open("xb") as output:
                created_here = True
                while True:
                    check()
                    chunk = source.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
            item["copied"] = target
            item["status"] = "Kopiert"
            index.used.setdefault(str(item["path"]), set()).add(route["key"])
            if pos and utc_time(item.get("time_ms")) and item["path"].suffix.lower() in KMZ_IMAGE_EXTENSIONS:
                item["kmz_entry"] = f"images/photo_{count:04d}" + item["path"].suffix.lower()
            elif item["path"].suffix.lower() not in KMZ_IMAGE_EXTENSIONS:
                item["status"] += "; separat erhalten (kein JPG/PNG)"
            else:
                item["status"] += "; KMZ-Markierung ohne Zeit/GPS nicht möglich"
        except OSError as error:
            if created_here and target is not None:
                target.unlink(missing_ok=True)
            item["status"] = "Kopieren fehlgeschlagen: " + str(error)
            log(item["status"])
        result.append(item)
    return result, missing


def write_gpx_waypoint(stream, marker, link=None):
    pos = coordinates(marker.get("lat"), marker.get("lon"))
    if not pos:
        return
    stream.write(f'<wpt lat="{decimal(pos[0])}" lon="{decimal(pos[1])}">')
    timestamp = utc_time(marker.get("time_ms"))
    if timestamp:
        stream.write(f"<time>{timestamp}</time>")
    stream.write(f"<name>{xml(marker.get('name', 'Foto'))}</name>")
    if marker.get("desc"):
        stream.write(f"<desc>{xml(marker['desc'])}</desc>")
    if link:
        stream.write(f'<link href="{xml(link)}"><text>{xml(marker.get("name", "Foto"))}</text></link>')
    stream.write("</wpt>\n")


def write_kml_marker(stream, marker, image_ref=None):
    pos, timestamp = coordinates(marker.get("lat"), marker.get("lon")), utc_time(marker.get("time_ms"))
    if not pos or not timestamp:
        return
    tag = "PhotoOverlay" if image_ref else "Placemark"
    stream.write(f"<{tag}><name>{xml(marker.get('name', 'Markierung'))}</name>")
    stream.write(f"<description>{xml(marker.get('desc', ''))}</description>")
    stream.write(f"<TimeStamp><when>{timestamp}</when></TimeStamp><styleUrl>#waypoint</styleUrl>")
    if image_ref:
        stream.write(f"<Icon><href>{xml(image_ref)}</href></Icon>")
        stream.write("<ViewVolume><leftFov>-60</leftFov><rightFov>60</rightFov><bottomFov>-45</bottomFov><topFov>45</topFov><near>10</near></ViewVolume>")
    stream.write(f"<Point><coordinates>{decimal(pos[1])},{decimal(pos[0])}</coordinates></Point></{tag}>\n")


def export_route(connection, schema, route, root, media, options, log, check):
    timestamp = utc_time(route.get("beginTime"))
    date = timestamp[:19].replace(":", "-") + "Z" if timestamp else "Ohne_Datum"
    name = str(route.get("routeName") or "Unbenannte Tour")
    stem = f"{date}_{'I' if route['source_table'] == 'tImportedRoute' else 'R'}{integer(route['_id'])}_{safe_name(name)}"
    result = {"key": route["key"], "name": name, "source_table": route["source_table"],
              "start_utc": timestamp, "end_utc": utc_time(route.get("endTime")),
              "distance_m": route.get("distance"), "duration_ms": route.get("duration"),
              "points": 0, "invalid_points": 0, "missing_times": 0, "segments": 0,
              "media_copied": 0, "media_missing": 0, "kmz_photos": 0, "gpx": "", "kmz": "", "status": "", "warnings": []}
    media_items, missing = prepare_media(connection, schema, route, media, root / "Medien" / stem, options, log, check)
    result["media_copied"] = sum(bool(i["copied"]) for i in media_items)
    result["media_missing"] = len(missing)
    media_rows = []
    for item in media_items:
        media_rows.append({"route": route["key"], "tour": name, "source": item["relative"],
            "reference": item.get("ref"), "status": item["status"], "match": item["match"],
            "time_utc": utc_time(item.get("time_ms")), "time_source": item.get("time_source"),
            "timezone_assumed": item.get("timezone_assumed"), "latitude": item.get("lat"),
            "longitude": item.get("lon"), "position_source": item.get("position_source"),
            "gps_gap_seconds": item.get("gps_gap_seconds"),
            "file": item["copied"].relative_to(root).as_posix() if item["copied"] else "",
            "kmz_photo": False})
    for item in missing:
        media_rows.append({"route": route["key"], "tour": name, **item})
    try:
        sql, params = point_query(route, schema)
    except ExportError as error:
        result["status"] = "Nicht exportiert: " + str(error)
        return result, media_rows
    pauses = route_pauses(connection, schema, route)
    markers = route_markers(connection, schema, route)
    boundaries = sorted({t for pause in pauses for t in pause})
    result["pauses"] = pauses
    result["markers"] = len(markers)
    gpx_path = root / "GPX" / (stem + ".gpx")
    kml_path = root / (stem + ".kml.tmp")
    sport = str(route.get("routeType2") or SPORTS.get(integer(route.get("routeType")), ""))
    description = str(route.get("routeDesc") or "")
    # Stable across repeat exports/backups of the same original track.
    track_uuid = uuid.uuid5(UUID_NAMESPACE, f"{route['source_table']}:{route['_id']}:{integer(route.get('beginTime'))}")
    with gpx_path.open("x", encoding="utf-8", newline="\n") as gpx, kml_path.open("x", encoding="utf-8", newline="\n") as kml:
        gpx.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="{APP_NAME} {VERSION}" xmlns="{GPX_NS}" xmlns:mt="{OWN_NS}" xmlns:opentracks="{OT_NS}">\n')
        gpx.write(f"<metadata><name>{xml(name)}</name>")
        if description:
            gpx.write(f"<desc>{xml(description)}</desc>")
        if timestamp:
            gpx.write(f"<time>{timestamp}</time>")
        gpx.write("</metadata>\n")
        kml.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="{KML_NS}" xmlns:gx="{GX_NS}" xmlns:opentracks="{OT_NS}"><Document>\n')
        kml.write(f"<name>{xml(name)}</name><Style id=\"waypoint\"><IconStyle/></Style><Style id=\"track\"><LineStyle><color>ffda8b18</color><width>4</width></LineStyle></Style>\n")
        for marker in markers:
            write_gpx_waypoint(gpx, marker)
            write_kml_marker(kml, marker)
        for item in media_items:
            if not item["copied"]:
                continue
            marker = {**item, "name": item["path"].name,
                      "desc": item.get("position_source", "") + "; " + item.get("time_source", "")}
            link = "../" + quote(item["copied"].relative_to(root).as_posix(), safe="/")
            write_gpx_waypoint(gpx, marker, link)
            if item["kmz_entry"]:
                write_kml_marker(kml, marker, item["kmz_entry"])
        gpx.write(f"<trk><name>{xml(name)}</name><desc>{xml(description)}</desc>")
        if sport:
            gpx.write(f"<type>{xml(sport)}</type>")
        gpx.write(f"<extensions><opentracks:trackid>{track_uuid}</opentracks:trackid><mt:source>{route['key']}</mt:source></extensions>\n")
        kml.write(f"<Placemark><name>{xml(name)}</name><description>{xml(description)}</description><opentracks:trackid>{track_uuid}</opentracks:trackid><styleUrl>#track</styleUrl>")
        if sport:
            kml.write(f'<ExtendedData><Data name="type"><value>{xml(sport)}</value></Data></ExtendedData>')
        kml.write("<gx:MultiTrack><altitudeMode>absolute</altitudeMode><gx:interpolate>0</gx:interpolate>\n")
        segment_open, last_bucket, break_segment = False, None, False
        previous_time = None
        missing_altitudes = {-999, -9999} if route["source_table"] == "tImportedRoute" else {-9999}
        for count, raw in enumerate(connection.execute(sql, params)):
            if count % 2048 == 0:
                check()
            point = dict(raw)
            pos = coordinates(point.get("lat"), point.get("lng"))
            if not pos:
                result["invalid_points"] += 1
                break_segment = True
                continue
            time_ms = integer(point.get("positionTime"))
            time_text = utc_time(time_ms)
            if not time_text:
                result["missing_times"] += 1
            bucket = bisect.bisect_right(boundaries, time_ms) if time_text else last_bucket
            if not segment_open or break_segment or bucket != last_bucket:
                resume_time = time_ms if time_text else None
                if segment_open:
                    stop_time = previous_time
                    if previous_time is not None and time_text and not break_segment:
                        starts = [a for a, b in pauses if previous_time <= a <= time_ms]
                        finishes = [b for a, b in pauses if previous_time <= b <= time_ms]
                        if starts:
                            stop_time = min(starts)
                        if finishes:
                            resume_time = max(finishes)
                    if utc_time(stop_time):
                        kml.write(f"<when>{utc_time(stop_time)}</when><gx:coord/>\n")
                    gpx.write("</trkseg>\n")
                    kml.write("</gx:Track>\n")
                gpx.write("<trkseg>\n")
                kml.write("<gx:Track>\n")
                if utc_time(resume_time):
                    kml.write(f"<when>{utc_time(resume_time)}</when><gx:coord/>\n")
                segment_open, break_segment = True, False
                result["segments"] += 1
            last_bucket = bucket
            altitude = number(point.get("alt"))
            if altitude in missing_altitudes:
                altitude = None
            gpx.write(f'<trkpt lat="{decimal(pos[0])}" lon="{decimal(pos[1])}">')
            if altitude is not None:
                gpx.write(f"<ele>{decimal(altitude)}</ele>")
            if time_text:
                gpx.write(f"<time>{time_text}</time>")
            extras = []
            for field in ("speed", "bearing", "accuracy"):
                val = number(point.get(field))
                if val is not None and val >= 0:
                    extras.append(f"<mt:{field}>{decimal(val)}</mt:{field}>")
            if extras:
                gpx.write("<extensions>" + "".join(extras) + "</extensions>")
            gpx.write("</trkpt>\n")
            # Interleaved when/coord is the layout emitted by OpenTracks itself.
            if time_text:
                kml.write(f"<when>{time_text}</when><gx:coord>{decimal(pos[1])} {decimal(pos[0])}" +
                          (" " + decimal(altitude) if altitude is not None else "") + "</gx:coord>\n")
                previous_time = time_ms
            result["points"] += 1
        if segment_open:
            if utc_time(previous_time):
                kml.write(f"<when>{utc_time(previous_time)}</when><gx:coord/>\n")
            gpx.write("</trkseg>\n")
            kml.write("</gx:Track>\n")
        gpx.write("</trk></gpx>\n")
        kml.write("</gx:MultiTrack></Placemark></Document></kml>\n")
    if result["points"]:
        result["gpx"] = gpx_path.relative_to(root).as_posix()
        result["status"] = "Exportiert"
        if options.kmz and not result["missing_times"]:
            kmz_path = root / "KMZ" / (stem + ".kmz")
            with zipfile.ZipFile(kmz_path, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=5, allowZip64=True) as archive:
                archive.write(kml_path, "doc.kml")
                for item, report in zip(media_items, media_rows):
                    check()
                    if item["copied"] and item["kmz_entry"]:
                        archive.write(item["copied"], item["kmz_entry"])
                        report["kmz_photo"] = True
                        result["kmz_photos"] += 1
            result["kmz"] = kmz_path.relative_to(root).as_posix()
        elif options.kmz:
            result["warnings"].append("Kein KMZ: Punkte ohne Zeitstempel; GPX enthält alle gültigen Koordinaten ohne erfundene Zeiten.")
    else:
        gpx_path.unlink()
        result["status"] = "Keine gültigen GPS-Punkte; Metadaten/Medien erhalten"
    kml_path.unlink()
    if result["invalid_points"]:
        result["warnings"].append(f"{result['invalid_points']} ungültige GPS-Punkte ausgelassen; Originale in SQLite erhalten.")
    if result["media_missing"]:
        result["warnings"].append(f"{result['media_missing']} Medienreferenzen ohne eindeutige lokale Datei.")
    return result, media_rows


ROUTE_FIELDS = ["key", "name", "source_table", "start_utc", "end_utc", "distance_m", "duration_ms",
                "points", "invalid_points", "missing_times", "segments", "markers", "media_copied",
                "media_missing", "kmz_photos", "gpx", "kmz", "status", "warnings"]
MEDIA_FIELDS = ["route", "tour", "source", "reference", "status", "match", "time_utc", "time_source",
                "timezone_assumed", "latitude", "longitude", "position_source", "gps_gap_seconds", "file", "kmz_photo"]


def run_export(options: Options, log=print, progress=None, cancelled=None):
    parse_timezone(options.photo_timezone)
    if not math.isfinite(float(options.photo_time_shift)):
        raise ExportError("Die Foto-Zeitkorrektur muss eine endliche Zahl sein.")
    if options.photo_max_gap < 0:
        raise ExportError("Der maximale GPS-Zeitabstand darf nicht negativ sein.")
    source = options.source.expanduser().resolve()
    output = options.output.expanduser().resolve()
    media_root = options.media.expanduser().resolve() if options.media else None
    if not source.is_file():
        raise ExportError("Die gewählte CRD-/SQLite-Datei wurde nicht gefunden.")
    if media_root and not media_root.is_dir():
        raise ExportError("Der Medienordner wurde nicht gefunden.")
    output.mkdir(parents=True, exist_ok=True)
    name = "MyTrack_Export_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    root = output / name
    for suffix in range(10000):
        try:
            root.mkdir()
            break
        except FileExistsError:
            root = output / (name + f"_{suffix + 1}")
    else:
        raise ExportError("Kein freier Ausgabeordner gefunden.")
    for directory in ("GPX", "KMZ", "Medien", "Datenbank", "Berichte"):
        (root / directory).mkdir()
    unfinished = root / "UNVOLLSTAENDIG.txt"
    unfinished.write_text("Dieser Export ist noch nicht abgeschlossen. Siehe Berichte/export.log.\n", encoding="utf-8")

    def check():
        if cancelled and cancelled():
            raise ExportCancelled("Export abgebrochen. Der gekennzeichnete Teilordner bleibt zur Kontrolle erhalten.")

    with (root / "Berichte" / "export.log").open("w", encoding="utf-8", buffering=1) as logfile:
        def emit(message):
            logfile.write(dt.datetime.now().isoformat(timespec="seconds") + " " + str(message) + "\n")
            log(str(message))
        connection = None
        try:
            emit(f"{APP_NAME} {VERSION}")
            emit("Ausgabe: " + str(root))
            emit("Entschlüssele und prüfe das Backup …")
            last_percent = -1
            def decrypt_progress(done, total):
                nonlocal last_percent
                check()
                percent = int(done / max(total, 1) * 100)
                if percent != last_percent:
                    last_percent = percent
                    if progress:
                        progress(percent * .2, "Backup lesen: " + str(percent) + "%")
            database = root / "Datenbank" / "mytracks.sqlite"
            crypto = decrypt_database(source, database, decrypt_progress)
            uri = database.as_uri() + "?mode=ro"
            connection = sqlite3.connect(uri, uri=True)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.set_progress_handler(lambda: int(bool(cancelled and cancelled())), 10000)
            checks = [r[0] for r in connection.execute("PRAGMA quick_check")]
            if checks != ["ok"]:
                raise ExportError("SQLite meldet Beschädigungen: " + "; ".join(checks[:5]))
            schema = inspect_schema(connection)
            routes = []
            for table in ("tRoute", "tImportedRoute"):
                if table not in schema or (table == "tImportedRoute" and not options.imported):
                    continue
                if "_id" not in schema[table]:
                    raise ExportError("Erforderliche ID-Spalte fehlt in " + table)
                order = "beginTime, _id" if "beginTime" in schema[table] else "_id"
                for row in connection.execute(f"SELECT * FROM {table} ORDER BY {order}"):
                    route = dict(row)
                    route.update(source_table=table, key=table + ":" + str(row["_id"]))
                    routes.append(route)
            emit(f"{len(routes)} eigene/selbst importierte Touren gefunden.")
            emit("Gespeicherte Community-Routen werden nicht als eigene Touren exportiert.")
            if not media_root:
                emit("Kein Medienordner gewählt: CRD enthält keine Bilddateien. Exportiere Tracks und vorhandene Referenzen.")
            elif options.photo_timezone == "local":
                emit("Fotos ohne Zeitzonenangabe: PC-Ortszeit. Bei Reisen ggf. Foto-Zeitzone anpassen.")
            index = MediaIndex(media_root, root.resolve(), options, emit, check)
            route_reports, media_reports = [], []
            with (root / "Berichte" / "routen_metadaten.jsonl").open("w", encoding="utf-8") as metadata:
                for count, route in enumerate(routes, 1):
                    check()
                    emit(f"Tour {count}/{len(routes)}: {route.get('routeName') or route['key']}")
                    result, media_rows = export_route(connection, schema, route, root, index, options, emit, check)
                    route_reports.append(result)
                    media_reports.extend(media_rows)
                    # The complete unchanged DB also preserves cache entries and all raw data.
                    metadata.write(json.dumps({"route": route, "export": result}, ensure_ascii=False, default=str) + "\n")
                    if result["status"] != "Exportiert" or result["warnings"]:
                        emit(result["status"] + ("; " + " ".join(result["warnings"]) if result["warnings"] else ""))
                    if progress:
                        progress(25 + 70 * count / max(len(routes), 1), f"Tour {count}/{len(routes)}")
            write_csv(root / "Berichte" / "touren.csv", route_reports, ROUTE_FIELDS)
            write_csv(root / "Berichte" / "medien.csv", media_reports, MEDIA_FIELDS)
            source_reports = []
            for item in index.items:
                source_reports.append({"source": item["relative"], "time_utc": utc_time(item.get("time_ms")),
                    "time_source": item.get("time_source"), "timezone_assumed": item.get("timezone_assumed"),
                    "latitude": item.get("lat"), "longitude": item.get("lon"), "error": item.get("error"),
                    "routes": ", ".join(sorted(index.used.get(str(item["path"]), []))),
                    "status": "Zugeordnet" if str(item["path"]) in index.used else "Nicht zugeordnet; Original bleibt im Medienordner"})
            write_csv(root / "Berichte" / "medien_quellen.csv", source_reports,
                      ["source", "time_utc", "time_source", "timezone_assumed", "latitude", "longitude", "routes", "status", "error"])
            summary = {"tool": APP_NAME, "version": VERSION, "output": str(root), "source": str(source),
                "crypto": crypto, "routes_total": len(routes), "gpx_files": sum(bool(r["gpx"]) for r in route_reports),
                "kmz_files": sum(bool(r["kmz"]) for r in route_reports),
                "points": sum(r["points"] for r in route_reports),
                "invalid_points": sum(r["invalid_points"] for r in route_reports),
                "media_files_scanned": len(index.items), "media_files_matched": len(index.used),
                "media_copies": sum(r["media_copied"] for r in route_reports),
                "kmz_photos": sum(r["kmz_photos"] for r in route_reports),
                "missing_media_references": sum(r["media_missing"] for r in route_reports),
                "media_scan_issues": index.issues,
                "photo_timezone": options.photo_timezone, "photo_time_shift_minutes": options.photo_time_shift,
                "filename_times": options.filename_times,
                "note": "Standard-CRD enthält eine Datenbank, keine Medienbytes. Fotos werden nur aus dem ausgewählten lokalen Ordner kopiert. EXIF-Daten bleiben unverändert."}
            (root / "Berichte" / "ergebnis.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
            notes = (
                f"My Track CRD Export – Ergebnis\n\n"
                f"{summary['gpx_files']} GPX-Dateien, {summary['kmz_files']} KMZ-Dateien, {summary['points']} GPS-Punkte.\n"
                f"{summary['media_files_matched']} unterschiedliche Medien zugeordnet, {summary['kmz_photos']} Fotoeinträge in KMZ.\n\n"
                "GPX: Für Komoot als abgeschlossene Tour importieren; Fotos anschließend separat hinzufügen.\n"
                "KMZ: Für OpenTracks, je Datei eine Tour mit Fotos im unterstützten JPG-/PNG-Format.\n"
                "Datenbank/mytracks.sqlite: Vollständige entschlüsselte Datenbank, einschließlich nicht exportierter Rohdaten.\n"
                "Berichte/touren.csv: Exportstatus aller Touren.\n"
                "Berichte/medien.csv: Zuordnung, fehlende Dateien und Herkunft der Fotopositionen.\n"
                "Berichte/medien_quellen.csv: Alle geprüften lokalen Medien, auch nicht zugeordnete.\n\n"
                "Fotozeiten ohne Zeitzone werden nach der gewählten Foto-Zeitzone interpretiert.\n"
                "Positionen ohne EXIF-GPS werden ggf. vom nächsten Trackpunkt übernommen (im Bericht als Näherung markiert).\n"
                "Die Bilddateien selbst werden bytegleich kopiert; EXIF-GPS wird nicht ergänzt.\n"
                "Tracks ohne Punktzeitstempel bleiben als GPX erhalten; für sie wird kein OpenTracks-KMZ erzeugt.\n"
                "Die Original-CRD und Originalmedien wurden nicht verändert.\n"
            )
            (root / "ERGEBNIS.txt").write_text(notes, encoding="utf-8-sig")
            unfinished.unlink()
            emit(f"Fertig: {summary['gpx_files']} GPX, {summary['kmz_files']} KMZ, {summary['media_files_matched']} zugeordnete Medien.")
            if progress:
                progress(100, "Export abgeschlossen")
            return summary
        except BaseException as error:
            emit("Export nicht abgeschlossen: " + str(error))
            logfile.write(traceback.format_exc())
            unfinished.write_text("Export nicht abgeschlossen: " + str(error) + "\nSiehe Berichte/export.log.\n", encoding="utf-8")
            raise
        finally:
            if connection:
                connection.close()


def open_folder(path):
    if sys.platform == "win32":
        os.startfile(str(path))
    else:
        import subprocess
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def launch_gui(initial_source=None):
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except ImportError as error:
        raise ExportError("Tkinter fehlt. Unter Windows Python von python.org mit Tcl/Tk installieren; alternativ die Kommandozeile nutzen.") from error
    window = tk.Tk()
    window.title(APP_NAME)
    window.geometry("850x740")
    window.minsize(720, 660)
    style = ttk.Style(window)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    ttk.Label(frame, text="My Track → GPX / KMZ", font=("Segoe UI", 18, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(frame, text="Lokal exportieren · Tracks und Fotos bleiben auf deinem PC", font=("Segoe UI", 10)).grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 15))
    source_var = tk.StringVar(value=str(initial_source or ""))
    output_var = tk.StringVar(value=str(Path(initial_source).resolve().parent if initial_source else Path.home() / "Downloads"))
    media_var = tk.StringVar()
    timezone_var, shift_var = tk.StringVar(value="local"), tk.StringVar(value="0")
    filename_var, kmz_var, imported_var = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=True)

    def pick_file():
        selected = filedialog.askopenfilename(title="My-Track-Backup auswählen", filetypes=[("My Track Backup", "*.crd"), ("SQLite", "*.sqlite *.db *.aol"), ("Alle Dateien", "*.*")])
        if selected:
            source_var.set(selected)
            output_var.set(str(Path(selected).parent))
    def pick_dir(var):
        selected = filedialog.askdirectory()
        if selected:
            var.set(selected)
    for row, label, var, command in [
        (2, "CRD-Datei", source_var, pick_file),
        (3, "Ausgabeordner", output_var, lambda: pick_dir(output_var)),
        (4, "Foto-/Medienordner", media_var, lambda: pick_dir(media_var)),
    ]:
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
        ttk.Entry(frame, textvariable=var).grid(row=row, column=1, sticky="ew", pady=5)
        ttk.Button(frame, text="Auswählen …", command=command).grid(row=row, column=2, padx=(8, 0), pady=5)
    ttk.Label(frame, text="Medienordner optional, z. B. eine Kopie von DCIM/Camera. Unterordner werden durchsucht.\nDie CRD dieser App enthält keine Bilddateien. Originale werden nicht verändert.", wraplength=770).grid(row=5, column=0, columnspan=3, sticky="w", pady=(5, 12))
    settings = ttk.LabelFrame(frame, text="Foto-Zuordnung", padding=10)
    settings.grid(row=6, column=0, columnspan=3, sticky="ew")
    ttk.Label(settings, text="Zeitzone für Fotos ohne UTC-Versatz:").grid(row=0, column=0, sticky="w")
    ttk.Combobox(settings, textvariable=timezone_var, values=["local", "UTC", "+01:00", "+02:00", "-05:00", "-04:00"], width=11).grid(row=0, column=1, padx=8)
    ttk.Label(settings, text="local = PC-Ortszeit; eigener Versatz möglich").grid(row=0, column=2, sticky="w")
    ttk.Label(settings, text="Zusätzliche Zeitkorrektur (Minuten):").grid(row=1, column=0, sticky="w", pady=6)
    ttk.Entry(settings, textvariable=shift_var, width=13).grid(row=1, column=1, padx=8)
    ttk.Label(settings, text="0 = unverändert; z. B. 60 = eine Stunde später").grid(row=1, column=2, sticky="w")
    ttk.Checkbutton(settings, text="Wenn EXIF-Zeit fehlt: Datum/Uhrzeit im Dateinamen verwenden", variable=filename_var).grid(row=2, column=0, columnspan=3, sticky="w")
    ttk.Checkbutton(frame, text="KMZ für OpenTracks erzeugen (inkl. zugeordneter JPG-/PNG-Fotos)", variable=kmz_var).grid(row=7, column=0, columnspan=3, sticky="w", pady=(10, 2))
    ttk.Checkbutton(frame, text="Auch die in My Track importierten Touren exportieren", variable=imported_var).grid(row=8, column=0, columnspan=3, sticky="w")
    status_var, percent_var = tk.StringVar(value="Bereit"), tk.DoubleVar(value=0)
    ttk.Progressbar(frame, maximum=100, variable=percent_var).grid(row=9, column=0, columnspan=3, sticky="ew", pady=(12, 4))
    ttk.Label(frame, textvariable=status_var).grid(row=10, column=0, columnspan=3, sticky="w")
    log_frame = ttk.Frame(frame)
    log_frame.grid(row=11, column=0, columnspan=3, sticky="nsew", pady=8)
    frame.rowconfigure(11, weight=1)
    logbox = tk.Text(log_frame, height=8, wrap="word", state="disabled", font=("Consolas", 9))
    scrollbar = ttk.Scrollbar(log_frame, command=logbox.yview)
    logbox.configure(yscrollcommand=scrollbar.set)
    logbox.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")
    controls = ttk.Frame(frame)
    controls.grid(row=12, column=0, columnspan=3, sticky="ew")
    mailbox, cancel_event = queue.Queue(), threading.Event()
    state = {"running": False, "output": None}
    def worker(options):
        try:
            result = run_export(options, log=lambda m: mailbox.put(("log", m)),
                                progress=lambda p, m: mailbox.put(("progress", (p, m))), cancelled=cancel_event.is_set)
            mailbox.put(("done", result))
        except BaseException as error:
            mailbox.put(("error", str(error)))
    def start():
        if state["running"]:
            return
        try:
            if not source_var.get().strip() or not output_var.get().strip():
                raise ValueError("Bitte CRD-Datei und Ausgabeordner auswählen.")
            options = Options(Path(source_var.get()), Path(output_var.get()),
                Path(media_var.get()) if media_var.get().strip() else None,
                timezone_var.get(), float(shift_var.get().replace(",", ".")),
                filename_var.get(), kmz_var.get(), imported_var.get())
            parse_timezone(options.photo_timezone)
        except ValueError as error:
            messagebox.showerror(APP_NAME, str(error))
            return
        state["running"], state["output"] = True, None
        cancel_event.clear()
        start_button.configure(state="disabled")
        folder_button.configure(state="disabled")
        cancel_button.configure(state="normal")
        percent_var.set(0)
        status_var.set("Export läuft …")
        threading.Thread(target=worker, args=(options,), daemon=False).start()
    start_button = ttk.Button(controls, text="Export starten", command=start)
    start_button.pack(side="left")
    cancel_button = ttk.Button(controls, text="Abbrechen", command=cancel_event.set, state="disabled")
    cancel_button.pack(side="left", padx=8)
    folder_button = ttk.Button(controls, text="Ergebnisordner öffnen", command=lambda: open_folder(state["output"]), state="disabled")
    folder_button.pack(side="right")
    def poll():
        try:
            while True:
                kind, data = mailbox.get_nowait()
                if kind == "log":
                    logbox.configure(state="normal")
                    logbox.insert("end", data + "\n")
                    logbox.see("end")
                    logbox.configure(state="disabled")
                elif kind == "progress":
                    percent_var.set(data[0])
                    status_var.set(data[1])
                else:
                    state["running"] = False
                    start_button.configure(state="normal")
                    cancel_button.configure(state="disabled")
                    if kind == "done":
                        state["output"] = data["output"]
                        folder_button.configure(state="normal")
                        status_var.set(f"Fertig: {data['gpx_files']} GPX, {data['kmz_files']} KMZ, {data['media_files_matched']} zugeordnete Medien")
                        messagebox.showinfo(APP_NAME, status_var.get() + "\n\nDetails und mögliche Auslassungen stehen im Ergebnisordner unter Berichte.")
                    else:
                        status_var.set("Export abgebrochen oder fehlgeschlagen")
                        messagebox.showerror(APP_NAME, data + "\n\nFalls ein Ausgabeordner angelegt wurde: Berichte/export.log prüfen.")
        except queue.Empty:
            pass
        window.after(100, poll)
    def close():
        if state["running"]:
            cancel_event.set()
            status_var.set("Abbruch angefordert. Bitte warten, bis der Export beendet ist.")
        else:
            window.destroy()
    window.protocol("WM_DELETE_WINDOW", close)
    window.after(100, poll)
    window.mainloop()


def main(argv=None):
    parser = argparse.ArgumentParser(description="My Track .crd lokal als GPX/KMZ exportieren")
    parser.add_argument("source", nargs="?", type=Path, help="CRD oder bereits entschlüsselte SQLite-Datei")
    parser.add_argument("--gui", action="store_true", help="Fenster öffnen")
    parser.add_argument("--output", "-o", type=Path, help="Zielordner; darin wird ein neuer Export-Unterordner angelegt")
    parser.add_argument("--photos", type=Path, help="Lokaler Medienordner, rekursiv")
    parser.add_argument("--photo-timezone", default="local", help="local, UTC oder z. B. +02:00")
    parser.add_argument("--photo-time-shift", type=float, default=0, help="Foto-Zeitkorrektur in Minuten")
    parser.add_argument("--photo-max-gap", type=int, default=300, help="Max. Abstand zum GPS-Punkt für Fotoposition, Sekunden")
    parser.add_argument("--no-filename-times", action="store_true")
    parser.add_argument("--no-kmz", action="store_true")
    parser.add_argument("--no-imported", action="store_true")
    parser.add_argument("--version", action="version", version=APP_NAME + " " + VERSION)
    args = parser.parse_args(argv)
    try:
        if args.gui or args.source is None:
            launch_gui(args.source)
            return 0
        result = run_export(Options(args.source, args.output or args.source.resolve().parent, args.photos,
            args.photo_timezone, args.photo_time_shift, not args.no_filename_times,
            not args.no_kmz, not args.no_imported, args.photo_max_gap))
        print("Ergebnisordner:", result["output"])
        return 0
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130
    except Exception as error:
        print("FEHLER:", error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
