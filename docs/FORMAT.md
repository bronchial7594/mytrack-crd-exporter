# My Track CRD format

[Deutsch](FORMAT.de.md) · [Compatibility and verification](COMPATIBILITY.md)

These notes describe the backup format inspected in **My Track 6.7** by
Daniel Qin, Android package `com.zihua.android.mytracks`. They document the
observed implementation and the exporter's recovery choices. They are not an
official vendor specification or a promise of compatibility with later versions.

A private backup was successfully decrypted and exported in a smoke test. No
private backup, location data, APK, or decompiled application source is included
in this repository.

## Backup container and encryption

The inspected backup operation encrypts the SQLite database directly. The CRD
is not a ZIP archive and contains no photo, video, or audio file contents.

| Parameter | Value |
| --- | --- |
| Key derivation | PBKDF2-HMAC-SHA1 |
| Password bytes | UTF-8 `PBKDF2WithHmacSHA1` |
| Salt bytes | UTF-8 `besttrackappfromdq` |
| Iterations | 1027 |
| Derived key length | 32 bytes |
| Encryption | AES-256-ECB |
| Padding | PKCS#7 for 16-byte blocks; named PKCS5Padding by the Android implementation |
| Decrypted payload | SQLite database |

These parameters are fixed in the inspected app version; a personal password is
not required. ECB has no initialization vector.

The exporter checks the input length, decrypted SQLite signature, padding,
`PRAGMA quick_check`, and required tables. An already decrypted SQLite file
with the expected schema can also be supplied. The source is opened for reading;
the database used for export is a separate output copy.

## Routes, points, and markers

| Data | Table or association |
| --- | --- |
| Recorded routes | `tRoute` |
| Recorded route points | `tPosition`, where `beginTime <= positionTime <= endTime` |
| Imported routes | `tImportedRoute` |
| Imported route points | `tImportedLocation.rid = tImportedRoute._id` |
| Recorded route pauses | `tRoutePause.routeId = tRoute._id` |
| Recorded route markers | `tMarker`, where `beginTime <= makeTime < endTime` |
| Imported route markers | `tImportedMarker.rid = tImportedRoute._id` |
| Published photo references for an exported route | `tShareRoutePhoto.sid = route.sid`, only when `sid > 0` |
| Local uploaded-photo references | `tUploadedPhoto`, using `takeTime` within the route's time interval |

`tInAppShareRoute` and other share/group tables contain community cache data.
They are not automatically treated as the owner's recorded or imported routes.
All tables remain available in the decrypted database copy.

Point coordinates use `lat/lng`, rather than the alternative `lat1/lng1`
columns. Recorded markers use `lat0/lng0`; imported markers use `lat/lng`.

| Value | Stored unit or convention |
| --- | --- |
| Timestamps | Milliseconds since the Unix epoch |
| Duration | Milliseconds |
| Distance | Metres |
| Point speed | Metres per second |
| Route average and maximum speed | Kilometres per hour |
| Missing elevation, recorded points | `-9999` |
| Missing elevation, imported points | `-999`, or `-9999` for imported KML points |

Other negative elevations are valid and are retained. The app's optional
altitude correction is stored in Android preferences, so it cannot be recovered
from this database backup alone.

### Recovery choices

The inspected app's GPX exporter uses time ranges. Its map view associates
imported points through `rid`. This exporter retains all points linked to an
imported route by `rid`, including points without timestamps. A route's
`tRoute.points` field is not used to invent replacement GPS measurements when
the point table is empty.

Pauses split segments without removing recorded points. Invalid coordinates
are omitted, counted in the reports, and cause a segment break. Existing
timestamps retain millisecond precision and are written in UTC. Missing
timestamps, elevations, or GPS positions are not fabricated.

## Media association

The inspected app can find photos dynamically through Android MediaStore
`datetaken`, within `beginTime <= datetaken < endTime`. A database photo
reference is therefore not necessary for a photo to appear alongside a route in
the app.

Media files must be supplied separately in a local directory. The exporter
matches database references and uses capture times from EXIF. Filename
timestamps are an optional fallback and are reported as an assumption.
Filesystem modification times are not treated as capture times.

An unambiguous database `takeTime` takes precedence over EXIF. For EXIF without
a UTC offset, the selected photo timezone supplies the interpretation; an
explicit EXIF offset takes precedence. An optional camera-time adjustment is
applied separately.

When a photo lacks EXIF GPS, its KMZ position may be approximated by the nearest
track point, with a default maximum time difference of **300 seconds**. The
report records the position's source and time difference. This does not add GPS
tags to the image's EXIF.

Associated media are copied without changing their bytes. Media that cannot be
assigned to a route remain in the source directory and are listed in the media
inventory report. Associated files that cannot be embedded in KMZ remain in the
separate media output. Saved remote URLs are never fetched.

## Export formats

### GPX

One GPX 1.1 file is written per exported route, using WGS84 coordinates,
`trkseg` segments, and `wpt` markers. Extensions retain point speed, bearing,
accuracy, and source identifiers. Receiving applications may ignore extensions.
The decrypted SQLite copy preserves database values that GPX does not represent.

### KMZ for OpenTracks

Each KMZ contains one route, `doc.kml`, and any embedded photos under
`images/`. The KML uses KML 2.2 plus `gx:MultiTrack`, `gx:Track`, and
`gx:coord`.

Photo elements precede the track placemark and use `PhotoOverlay`,
`styleUrl=#waypoint`, `TimeStamp`, `Icon/href`, and `Point/coordinates`.
Only JPG, JPEG, and PNG images are embedded, matching the inspected OpenTracks
importer's accepted image extensions.

Segment gaps use empty coordinate entries paired with available pause times
or neighbouring measurement times. This follows the segment-boundary
convention in the inspected OpenTracks source. It has not been verified by an
end-to-end import on an Android device.

If any exported point in a route lacks a usable timestamp, KMZ is skipped for
that route; its GPX export is retained.

GPX and KMZ use the same deterministic track UUID, derived from the source
table, route ID, and start time. Repeated exports of the same route therefore
retain their identity; duplicate handling remains the receiving application's
responsibility.

## References

The backup and database findings above come from inspection of My Track 6.7.
The OpenTracks layout was compared with the published importer/exporter source
in its archived GitHub repository:

- [GPX 1.1 specification](https://www.topografix.com/GPX/1/1/)
- [OpenTracks KML importer](https://github.com/OpenTracksApp/OpenTracks/blob/main/src/main/java/de/dennisguse/opentracks/io/file/importer/KMLTrackImporter.java)
- [OpenTracks KMZ importer](https://github.com/OpenTracksApp/OpenTracks/blob/main/src/main/java/de/dennisguse/opentracks/io/file/importer/KMZTrackImporter.java)
- [OpenTracks KML exporter](https://github.com/OpenTracksApp/OpenTracks/blob/main/src/main/java/de/dennisguse/opentracks/io/file/exporter/KMLTrackExporter.java)
- [Komoot GPS-file import guidance](https://support.komoot.com/hc/de/articles/10115477099674)
- [Komoot photo guidance](https://support.komoot.com/hc/de/articles/9941258898842)
- [Microsoft BCryptDecrypt documentation](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptdecrypt)
