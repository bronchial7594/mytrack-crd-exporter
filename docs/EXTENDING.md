# Extending the exporter

The release ZIP contains the complete Python source, tests, developer
documentation, and a synthetic example generator. Start with
[development setup](DEVELOPMENT.md), [contribution guidance](../CONTRIBUTING.md),
and [examples](../examples/README.md).

This is a small Python application. Extensions currently require changes to
its modules; there is no plugin loader or stable third-party extension API.
The function names below are implementation entry points for contributors.

## Code map

| Area | Entry points | Regression tests |
| --- | --- | --- |
| Decryption and SQLite-file validation | [crd_crypto.py](../crd_crypto.py): `decrypt_database()`, `_new_aes()`, `_validate_header()` | [test_crypto.py](../tests/test_crypto.py) |
| Schema and route associations | [mytrack_export.py](../mytrack_export.py): `inspect_schema()`, `point_query()`, `route_pauses()`, `route_markers()` | [test_export.py](../tests/test_export.py) |
| Media metadata | [media_info.py](../media_info.py): `exif_block()`, `decode_tiff()`, `read_media_info()` | [test_media.py](../tests/test_media.py) |
| Media matching and copying | `MediaIndex`, `nearest_point()`, `prepare_media()` in `mytrack_export.py` | `test_export.py` |
| GPX/KML/KMZ and reporting | `export_route()`, `write_gpx_waypoint()`, `write_kml_marker()`, `run_export()` | `test_export.py` |
| User options | `Options`, `main()`, `launch_gui()` in `mytrack_export.py` | Targeted option and export checks |

## Supporting another My Track schema

### 1. Establish what changed

Record the app version and package name before comparing formats. Separate a
change in encryption from a change in database tables or columns.
[FORMAT.md](FORMAT.md) documents the observed crypto parameters, units,
coordinate columns, time boundaries, and media relationships. The fixed
password and salt are included there so the format can be implemented
independently.

Inspect a locally decrypted database in read-only mode. For example, run this
from the repository root, using an example database or a local copy you are
authorized to inspect:

```python
from contextlib import closing
from pathlib import Path
import sqlite3

from mytrack_export import inspect_schema

uri = Path("example.sqlite").resolve().as_uri() + "?mode=ro"
with closing(sqlite3.connect(uri, uri=True)) as connection:
    schema = inspect_schema(connection)
    for table, columns in sorted(schema.items()):
        print(table, sorted(columns))
```

This prints table and column names, not route records. Review even schema-only
output before posting it. Keep raw databases, real coordinates, account
identifiers, media, and private filenames out of public issues and fixtures.

Do not treat a familiar column name as proof of unchanged meaning. Check
timestamp units, coordinate systems, missing-value codes, foreign keys, and
whether interval endpoints are inclusive or exclusive.

### 2. Change the relevant associations

- `inspect_schema()` discovers ordinary tables and their columns. It accepts
  the presence of `tRoute` or `tImportedRoute`; it does not validate every
  relationship by itself.
- `run_export()` selects recorded/imported route tables, constructs each
  route's `source_table` and `key`, and passes it to `export_route()`.
- `point_query()` selects recorded points by the inclusive route time range
  and imported points by `rid`. Its `nearest` mode also serves photo
  positioning. Check both uses when changing it.
- `route_markers()` uses different coordinate columns for recorded and
  imported markers. Recorded marker intervals exclude the route's end time.
- `route_pauses()` accepts valid pause intervals belonging to the recorded
  route. Segment boundaries must not silently remove otherwise valid points.
- `MediaIndex.for_route()` combines capture-time matching with
  `tShareRoutePhoto` and `tUploadedPhoto` references. A new photo table
  belongs here, with an explicit association to an exported route.

Prefer an explicit, evidenced mapping for a schema variant. Keep required
column checks and clear errors for ambiguous input. If a hypothetical variant
stores seconds rather than milliseconds, normalize at its input boundary;
do not make `utc_time()` guess units from every numeric value.

### 3. Preserve the recovery rules

Keep imported points without timestamps when their `rid` association is
known. Keep valid negative elevations; remove only documented sentinel values.
Do not substitute route summaries or cached community tracks for missing
measurements. Retain the complete decrypted database so values outside the
export formats remain accessible.

Add a minimal synthetic database that demonstrates the new relationship.
Useful assertions include exact point membership, interval endpoints, marker
ownership, missing timestamps, pause segmentation, and the absence of unrelated
community data in exported routes. Extend the documented compatibility range
only after recording the evidence in [COMPATIBILITY.md](COMPATIBILITY.md) and
the format notes.

## Adding a media type or metadata reader

Adding a suffix to `MEDIA_EXTENSIONS` makes the scanner consider that type.
It does not add metadata parsing or KMZ support.

For a container carrying TIFF/EXIF, extend `exif_block()` to return the bounded
metadata block, then reuse `decode_tiff()`. For a different metadata system,
add a reader and integrate its results into `read_media_info()`. Preserve the
fields consumed by matching and reports:

| Field | Meaning |
| --- | --- |
| `path` | Local source `Path` |
| `time_ms` | Capture time in Unix milliseconds, or `None` |
| `time_source` | Explanation of where the time came from |
| `timezone_assumed` | Whether the selected timezone supplied missing information |
| `lat`, `lon` | Valid GPS coordinates, or `None` |
| `error` | Readable metadata problem, if any |

Keep explicit timezone offsets, subseconds, and missing values distinguishable.
Filesystem modification time is not a capture-time fallback. Use bounded
reads and reject invalid offsets or malformed values without changing the
source file.

`prepare_media()` performs local copying and optional track-based positioning.
Keep approximate positions labelled in reports and preserve original bytes.
`KMZ_IMAGE_EXTENSIONS` is a separate allowlist: extend it only after checking
the intended importer's support. Copying an additional format does not imply
that OpenTracks can display it.

Use the synthetic EXIF helpers in `tests/test_media.py` as examples for small
fixtures. Cover malformed metadata, missing GPS/time, explicit offsets, clock
correction, ambiguous filenames, and preservation of the source file.

## Adding an output format

`export_route()` currently writes GPX and temporary KML during the point
iteration, then packages KML and supported photos into KMZ. A new writer can be
added there or factored into a separate module. Keep point processing streamed
and preserve segment boundaries; avoid loading every point into a list just to
add another format.

Integrate the new format with:

1. `Options` and `main()` for command-line configuration, and
   `launch_gui()` if the setting should appear in the GUI.
2. `run_export()` for output directories and orchestration.
3. `export_route()` for per-route output, status, and warnings.
4. `ROUTE_FIELDS`, CSV/JSON summaries, and result text so missing or skipped
   outputs remain visible.

Reuse coordinate, timestamp, decimal, XML-escaping, and filename helpers where
appropriate. Preserve the deterministic track identity across formats. If the
new format requires values that are absent, report the limitation instead of
inventing measurements.

Follow the existing exclusive file creation, cancellation checks, and
incomplete-export reporting. Source and media paths must remain read-only;
cleanup must remove only outputs created by the current operation.

Test a small synthetic route against the target format's parser or schema, and
check media references if it supports them. Record an actual application import
separately from source inspection or schema validation.

## Fixtures and documentation

Use [the example generator](../examples/README.md) for a reproducible starting
point and the tests for smaller edge cases. Keep artificial coordinates,
timestamps, names, and media clearly labelled as synthetic. Do not publish a
real backup merely to demonstrate a schema difference.

Run the relevant regression tests and the complete suite as described in
[DEVELOPMENT.md](DEVELOPMENT.md). Document new options, dependencies, supported
variants, and verification limits. Proposed work can be discussed through
[ROADMAP.md](../ROADMAP.md); its ideas are not implemented features.
