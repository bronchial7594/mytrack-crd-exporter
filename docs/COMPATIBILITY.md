# Compatibility and verification

This page distinguishes implemented support from checks actually performed.
Version **1.0.0** is distributed as Python source with a Windows launcher.
There is **no standalone Windows executable**.

The release ZIP includes the complete source, regression tests, developer
documentation, and a synthetic example generator. See
[DEVELOPMENT.md](DEVELOPMENT.md), [EXTENDING.md](EXTENDING.md),
[CONTRIBUTING.md](../CONTRIBUTING.md), and
[examples/README.md](../examples/README.md). Including these materials does
not expand the verified platforms or app versions listed below.

## Source application

| Input | Status |
| --- | --- |
| My Track 6.7, `com.zihua.android.mytracks`, by Daniel Qin | Backup format and database relationships inspected; a private backup was decrypted and exported successfully |
| Later or earlier My Track releases | Not verified; compatibility must not be inferred from the `.crd` extension alone |
| Already decrypted SQLite with the expected My Track schema | Supported by the exporter |
| Google My Tracks, other apps named myTracks, Carlson/other CRD formats | Outside the supported format |

See [FORMAT.md](FORMAT.md) or [FORMAT.de.md](FORMAT.de.md) for the observed
encryption parameters, schema, and media behaviour.

## Runtime requirements and platform status

Python **3.10 or later** is required. The graphical interface additionally
requires Tkinter/Tcl/Tk; command-line use does not require Tkinter.

| Platform | Implementation | Verification |
| --- | --- | --- |
| Linux | Local OpenSSL library or installed `cryptography`; optional Tkinter GUI | Automated tests and a private-backup export were executed under Linux |
| Windows | Windows BCrypt through Python's standard library; `Start_Windows.cmd` launcher | Native Windows execution and the Windows GUI have not been independently tested |
| macOS | Local OpenSSL library or installed `cryptography`; optional Tkinter GUI | Native macOS execution has not been tested |

The Windows crypto backend checks an AES reference vector before use. This
runtime check is not a substitute for testing the complete application on
Windows. Ordinary Windows use does not require extra Python packages.

The included tests use `cryptography` for some synthetic encrypted fixtures.
Install that package when running the complete test suite; it is not an
additional requirement for normal Windows exports.

For the v1.0.0 release preparation, **43 of 43 tests passed** under Linux with
Python **3.12.16** and `cryptography` **50.0.0**. The prepared GitHub Actions
matrix targets Ubuntu with Python 3.10/3.12, Windows with Python 3.12, and macOS
with Python 3.12. That workflow has not yet run on GitHub, so it does not add
verified platforms to the table above.

There is also a report of successful use, but its operating system and
downstream import destination were not independently verified.

## Output verification

| Output | Checks performed | Remaining limit |
| --- | --- | --- |
| SQLite | Successful decryption of a private backup; SQLite integrity check; source SHA-256 unchanged after export | No coverage claim for every historical database schema |
| GPX 1.1 | Smoke-test output validated against the official schema; exported coordinates, timestamps, and elevations compared with the database | No end-to-end import test in Komoot or OpenTracks |
| KMZ | ZIP checksums, KML structure, coordinate/time pairing, and the published OpenTracks importer conventions checked | No end-to-end import test in a running Android app |
| Automated regression tests | 43 of 43 tests passed under Linux during release preparation; synthetic fixtures cover crypto, export, and media behaviour | Synthetic fixtures do not establish compatibility with every real-world backup or camera |

The executable regression suite is included in the release ZIP and the
repository's [tests/ directory](../tests/). To run it from the extracted
project root:

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

The included example generator was also checked under Linux: both its plain
SQLite input and its encrypted CRD input exported successfully, each producing
two GPX tracks with seven points in total, one KMZ, and one copied PNG. These
artificial examples are separate from the 43-test regression suite. Editable
package installation and the console entry point were also checked under
Linux.

The private smoke-test backup is not distributed. The checks above describe
local validation, not certification by My Track, OpenTracks, or Komoot.

## Media and import limits

- The inspected CRD format contains the database, **not media file contents**.
  Supply photos and other media separately.
- EXIF is read from JPEG, TIFF, PNG, and WebP when present. HEIC/HEIF, AVIF,
  video, and audio association relies on database references or optional
  filename timestamps; these formats are not transcoded.
- Only JPG, JPEG, and PNG photos are embedded in OpenTracks-oriented KMZ.
  Other associated files remain in the separate media output.
- An inferred KMZ photo position does not change the original image's EXIF.
  Photo placement in another application may therefore differ.
- EXIF without a timezone needs a timezone interpretation. Camera clock
  errors and travel between timezones can affect matching.
- Routes with missing point timestamps retain their GPX export, but do not
  receive a KMZ export. Invalid coordinates are reported and omitted.
- Receiving applications may ignore GPX extensions, markers, or other
  metadata. Keep the decrypted SQLite copy if these values matter.
- OpenTracks compatibility is based on the published source examined for this
  release. Behaviour of other or future importer versions is unverified.

## Kurz auf Deutsch

Untersucht wurde **My Track 6.7**. Neuere und ältere App-Versionen sind nicht
bestätigt. Der Export und **43 erfolgreich abgeschlossene Tests** liefen unter **Linux**;
Windows, macOS und die Windows-Oberfläche wurden nicht separat ausgeführt.
Ein privates Backup wurde erfolgreich exportiert, die Originaldatei blieb
unverändert. GPX wurde gegen das Schema geprüft, KMZ gegen Dateistruktur und
veröffentlichten OpenTracks-Importcode. Ein vollständiger Android-Importtest
fehlt. Fotos müssen separat vorliegen. Das Downloadpaket enthält vollständigen
Python-Quellcode, Tests, Entwicklerdokumentation, einen Generator für künstliche
Beispieldaten und einen Windows-Starter, **keine eigenständige EXE**.
