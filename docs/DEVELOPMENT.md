# Development guide

This guide describes the existing implementation. The converter consists of three Python modules in the project root, a Windows launcher, and `unittest` suites. It runs directly from the source directory. Packaging in `pyproject.toml` provides an optional console entry point; there is no plugin registry.

**Deutsch:** Hier findest du Einrichtung, Tests, Zuständigkeiten der drei Module und Ansatzpunkte für Erweiterungen. Die Benutzeranleitung steht in [README.de.md](../README.de.md), Regeln für Beiträge in [CONTRIBUTING.md](../CONTRIBUTING.md).

## Set up a test environment

Use Python **3.10 or newer**. Run the following commands from the project root. They create a separate environment and install the development dependency used to generate encrypted test fixtures.

### Windows

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### macOS and Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest discover -s tests -v
```

The environment does not need to be activated when using these explicit Python paths. The `cryptography` dependency is required for decryption on macOS and is also used to generate encrypted test fixtures on every platform. Windows uses BCrypt; Linux uses an available OpenSSL library with `cryptography` as a fallback. macOS does not probe or load the generic system `libcrypto`, which can abort the process before Python can handle an exception.

### Optional editable installation

Instead of installing `requirements-dev.txt`, you can install the project and its development extra in that environment:

```powershell
# Windows
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\mytrack-crd-exporter.exe --help
```

```bash
# macOS/Linux
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/mytrack-crd-exporter --help
```

The console command calls `mytrack_export.main()`. Source edits take effect without reinstalling. The base package declares `cryptography` as a runtime dependency only on macOS, using a platform marker. The `crypto` extra, `.[crypto]`, also installs it on other platforms. Windows and Linux have no mandatory third-party runtime dependencies. Direct calls such as `python mytrack_export.py` continue to work when their platform requirements are installed in the selected environment. Use the same `unittest` command above with either setup.

Tkinter is imported only by `launch_gui()`. A headless machine can run the tests and CLI without it. To try the German GUI, use the same Python environment with `mytrack_export.py --gui` and a working graphical display.

For a reproducible manual export, follow the [synthetic example instructions](../examples/README.md). [generate_demo.py](../examples/generate_demo.py) creates demonstration inputs; no personal backup is needed.

## Code map

| Module | Responsibility | Main classes and functions |
|---|---|---|
| [mytrack_export.py](../mytrack_export.py) | CLI, GUI, SQLite queries, media matching, GPX/KMZ output and reports | `Options`, `main()`, `launch_gui()`, `run_export()`, `inspect_schema()`, `point_query()`, `MediaIndex`, `prepare_media()`, `export_route()` |
| [crd_crypto.py](../crd_crypto.py) | Read and decrypt a CRD, or copy a plaintext SQLite input, into a new destination | `decrypt_database()`, `self_test()`, `_new_aes()`, `_WindowsAES`, `_OpenSSLAES`, `_CryptographyAES` |
| [media_info.py](../media_info.py) | Read local capture-time/GPS metadata and apply documented time fallbacks | `exif_block()`, `decode_tiff()`, `parse_timezone()`, `read_media_info()`, `FILENAME_DATE` |

### Entry points and export flow

`main(argv=None)` parses CLI arguments. With `--gui` or no source argument, it calls `launch_gui()`; otherwise it creates an `Options` instance and calls `run_export()`.

`Options` contains the source and output paths, optional media directory, photo timezone and time shift, filename-time fallback, KMZ/imported-track switches and maximum photo-to-trackpoint time gap. The GUI builds the same object. Its worker thread sends log and progress messages through a queue; Tkinter updates stay in the GUI's polling callback.

`run_export(options, log=print, progress=None, cancelled=None)` creates a new output directory, calls `decrypt_database()`, opens the copied database read-only, checks SQLite integrity and inspects its schema. It enumerates `tRoute` and, when enabled, `tImportedRoute`, constructs a `MediaIndex`, and calls `export_route()` for each track. Finally it writes CSV/JSON reports and returns the export summary dictionary.

The callbacks are simple callables: `log(message)`, `progress(percent, message)` and `cancelled()` returning a boolean. Cancellation raises `ExportCancelled` at checkpoints. A failed export retains its marked partial output folder; a failure during decryption removes only the incomplete database created by that operation.

### Database and media handling

`inspect_schema()` discovers tables and columns. `point_query()` builds the point query for recorded or imported tracks; `route_pauses()` and `route_markers()` handle pauses and markers. The exact table relationships and time boundaries are documented in [FORMAT.md](FORMAT.md).

`MediaIndex` scans the selected directory, excluding symlinks and recognized export directories. `resolve()` matches database references to local files; it does not fetch stored URLs. `for_route()` combines time-window matches with database references. `prepare_media()` selects available positions, optionally uses `nearest_point()` for a reported approximation, and copies matched files without modifying their contents.

`export_route()` writes GPX and KML, packages eligible photos into KMZ, and returns per-track/media report data. `write_gpx_waypoint()` and `write_kml_marker()` handle marker serialization. The XML helpers and namespace constants live in the same module.

### Decryption and metadata

`decrypt_database(source, destination, progress=None)` streams its input in bounded chunks. It validates the SQLite header, page alignment and encrypted padding, refuses an existing destination, and returns backend and checksum information. SQLite integrity and application-schema checks happen later in `run_export()`.

`_new_aes()` selects only `cryptography` on macOS. Windows selects BCrypt and Linux selects OpenSSL, each with an installed `cryptography` backend as a fallback. `_OpenSSLAES` rejects macOS before library discovery or loading, so a missing `cryptography` installation produces an actionable Python error rather than falling back to an unsafe library load. These are internal classes with `decrypt()` and `close()` methods, not dynamically loaded plugins. `self_test()` checks the selected backend against a NIST AES vector. No backend downloads or installs software.

`exif_block()` extracts bounded metadata from JPEG, TIFF, PNG and WebP containers. `decode_tiff()` interprets the EXIF/TIFF fields. `read_media_info()` combines the result with optional filename-time inference and timezone/time-shift handling. It never uses file modification time as capture time.

## Where to make changes

| Change | Start here | Related checks |
|---|---|---|
| Support another My Track database layout | `inspect_schema()`, `point_query()`, `route_pauses()`, `route_markers()` and `MediaIndex.for_route()` | Add a synthetic schema/track case in `tests/test_export.py`; document the new layout in `FORMAT.md`. |
| Support different backup encryption | Format constants and `decrypt_database()` in `crd_crypto.py` | Add independent encrypted fixtures in `tests/test_crypto.py`. A schema change alone does not imply a new encryption format. |
| Change GPX/KML/KMZ output | `export_route()`, waypoint/marker writers and XML namespace constants | Check coordinates, times, segments, UUIDs and archive image references in `tests/test_export.py`; update `COMPATIBILITY.md`. |
| Add EXIF tags or a metadata container | `decode_tiff()` or `exif_block()` in `media_info.py` | Use generated TIFF/container bytes in `tests/test_media.py`, including malformed metadata. |
| Add a media extension or filename pattern | `MEDIA_EXTENSIONS`, `KMZ_IMAGE_EXTENSIONS`, `FILENAME_DATE` | Adding an extension does not implement metadata decoding or media conversion. Check the target app before extending KMZ image support. |
| Add an option or change the interface | `Options`, `main()` and `launch_gui()` | Keep CLI and GUI behavior consistent; document defaults in both READMEs. |
| Set the exporter release version | `VERSION` in `mytrack_export.py`; `pyproject.toml` reads this value dynamically | Keep release notes and packaged documentation consistent. This is separate from the supported My Track app version. |

There is no automatic My Track version-dispatch system. Compatibility is determined by the implemented backup format and table checks. Extend these deliberately when evidence of another format is available.

## Important behavior to preserve

- Read original inputs without changing them; create new destinations rather than replacing earlier exports.
- Keep processing local. A media reference that looks like a URL is not permission to download it.
- Preserve valid coordinates, timestamps and negative elevations. Distinguish documented sentinel values from real measurements.
- Keep gaps and pauses visible. Missing point timestamps must not become invented recording times; affected tracks remain GPX-only.
- Preserve the stable track UUID behavior unless a deliberate compatibility change requires otherwise. It is generated in `export_route()` from `UUID_NAMESPACE`, source table, track ID and start time.
- Report inferred photo times/locations and omissions. Do not write inferred GPS data into original image files.

## Tests and useful reproductions

| Suite | Coverage |
|---|---|
| [test_crypto.py](../tests/test_crypto.py) | AES reference vector, synthetic CRD round trips, macOS backend selection without system-library loading, chunk boundaries, invalid input, destination protection and cancellation cleanup. |
| [test_media.py](../tests/test_media.py) | Generated EXIF containers, capture times, offsets, GPS fields, filename fallback and malformed metadata. Helpers include `make_tiff()` and `make_jpeg()`. |
| [test_export.py](../tests/test_export.py) | Synthetic SQLite tracks, pauses, missing values, GPX/KMZ content, media copying and export reports. |

For a focused check, add `-p test_media.py` to `unittest discover -s tests -v`, using the relevant filename. Read any skipped-test messages: some fixture tests need `cryptography`, and the local-timezone test requires `time.tzset`, which is not available on every platform.

Tests of file structure do not prove that a particular Android app version imports every field. Record actual device-import observations separately in [COMPATIBILITY.md](COMPATIBILITY.md).

For bug reports and pull requests, prefer the [demo generator](../examples/generate_demo.py) or a minimal synthetic fixture over a real backup. Keep personal locations, images, database dumps, APKs and decompiled application code out of commits and issue attachments. A short explanation of the failure, expected output and relevant checks is sufficient; see [CONTRIBUTING.md](../CONTRIBUTING.md).
