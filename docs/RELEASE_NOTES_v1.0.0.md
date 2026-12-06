# MyTrack CRD Exporter v1.0.0

Export local backups from **My Track by Daniel Qin**
(`com.zihua.android.mytracks`) to GPX, OpenTracks-oriented KMZ, and a
decrypted SQLite database.

## Download

Download **mytrack-crd-exporter-v1.0.0.zip** from the release assets and extract
the complete archive.

The package contains the complete Python source, a Windows launcher,
regression tests, developer documentation, a synthetic example generator, and
the MIT license. **Python 3.10 or later is required; this is not a standalone
EXE.**

On Windows, install Python with Tcl/Tk and the Python launcher, then
double-click `Start_Windows.cmd`. Command-line use is also available on
Windows, Linux, and macOS; see the repository README for setup.

## What this release provides

- Decryption of the CRD format inspected in **My Track 6.7**, using fixed
  format parameters; no personal backup password or APK is required.
- **GPX:** one file per recorded or imported route, with available timestamps,
  elevations, markers, and segment boundaries.
- **KMZ:** one route per archive, with supported photo markers in the layout
  used by the inspected OpenTracks importer.
- **SQLite:** a complete decrypted database copy, including data not mapped to
  GPX or KMZ.
- **Media and reports:** byte-for-byte copies of associated local media,
  documented matching decisions, missing-file reports, and an export log.
- Local processing without network requests. Each run creates a separate
  output directory; source backups and media are opened for reading.

## Media

**The inspected CRD backup stores the database, not photo or video files.**
Select a separately copied media folder to include available files.

Matching uses database references, EXIF capture times, and optional filename
timestamps. An approximate KMZ photo position may be taken from a nearby track
point and is identified in the report. Original EXIF data are not changed.
Only JPG, JPEG, and PNG photos are embedded in KMZ; other associated media are
preserved separately.

## Verification

All **43 synthetic regression tests passed under Linux** during release
preparation, using Python 3.12.16 and `cryptography` 50.0.0. A private backup
was also exported successfully. GPX was validated against the GPX 1.1 schema;
exported coordinates, times, and elevations were compared with the database.
KMZ structure, coordinate/time pairing, and ZIP checksums were checked. The
source backup remained unchanged.

The example generator's plain SQLite and encrypted CRD outputs were also
exported successfully under Linux. Editable package installation and the
console entry point were checked there as well.

The OpenTracks layout was checked against published importer source.
**A complete import on an Android device was not tested.** Native Windows and
macOS execution are also unverified. The Windows crypto backend includes a
reference-vector check before use.

## Known limits

- The inspected source format is My Track **6.7**. Other versions are
  unverified.
- This format is specific to the stated Android package. Other products named
  My Tracks and other CRD formats are outside its scope.
- Missing media cannot be recovered from the database backup.
- Routes lacking point timestamps keep their GPX output, but receive no KMZ.
  Invalid coordinates are omitted and reported.
- Destination apps may ignore GPX extensions or other metadata. Keep the
  SQLite copy for the complete database contents.

See `docs/COMPATIBILITY.md`, `docs/FORMAT.md`, and `docs/FORMAT.de.md`
in the download for details.

## For contributors

The same ZIP includes `CONTRIBUTING.md`, `docs/DEVELOPMENT.md`,
`docs/EXTENDING.md`, `ROADMAP.md`, and `examples/README.md`. These explain
the code layout, how to generate artificial sample data, and where to add
schema variants, media readers, or output formats. No private backup or APK
is needed to start working with the examples.

The format documentation includes the observed encryption parameters and
database relationships. Extensions are ordinary source changes; no plugin
framework is implied.

## Kurz auf Deutsch

**MyTrack CRD Exporter 1.0.0** entschlüsselt lokale Backups von My Track
(`com.zihua.android.mytracks`) und erzeugt GPX, KMZ für die untersuchte
OpenTracks-Struktur sowie eine vollständige SQLite-Kopie.

**Download:** `mytrack-crd-exporter-v1.0.0.zip`. Das Paket vollständig
entpacken. Es enthält den vollständigen Python-Quellcode, Tests,
Entwicklerdokumentation, einen Generator für künstliche Beispieldaten und
`Start_Windows.cmd`, **keine eigenständige EXE**. Python 3.10 oder neuer wird
benötigt.

Fotos und Videos müssen separat vorhanden sein; sie stecken nicht in der
untersuchten CRD. Der Export arbeitet lokal, erhält Originaldateien und
protokolliert Medienzuordnungen.

Geprüft wurden Linux-Ausführung, 43 erfolgreich abgeschlossene Tests und ein privater
Backup-Export. Die Formatgrundlage ist My Track 6.7. Andere App-Versionen,
native Windows-/macOS-Ausführung und ein vollständiger Android-Import sind
nicht bestätigt.
