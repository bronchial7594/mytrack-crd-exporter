# Changelog

## 1.0.0 — Initial release

### Added

- Local decryption of the CRD backup format inspected in My Track 6.7
  (`com.zihua.android.mytracks`), plus support for already decrypted SQLite
  input with the expected schema.
- A graphical interface, command-line options, and a Windows launcher.
- One GPX 1.1 file per recorded or imported route, including available
  timestamps, elevations, markers, segments, and point metadata extensions.
- OpenTracks-oriented KMZ output with JPG/JPEG/PNG photo markers and
  deterministic track IDs shared with GPX.
- Media matching from database references, EXIF capture times, and optional
  filename timestamps, with configurable timezone and clock correction.
- A complete decrypted database copy, original media copies, CSV reports, and
  an export log.
- Chunked decryption and streamed point export, separate output directories
  for repeated runs, and explicit reporting of incomplete exports.
- Synthetic regression tests and English/German format documentation.
- A complete source distribution with the tests, a synthetic example
  generator, contributor/development instructions, a code-oriented extension
  guide, and a roadmap of possible improvements.

### Verification and limits

- All 43 synthetic regression tests passed under Linux during release
  preparation. A private-backup smoke test checked exported data and source
  preservation.
- The example generator's SQLite and encrypted CRD outputs were exported
  successfully under Linux. Editable package installation and the console
  entry point were also checked there.
- The inspected backup contains no media files. Media must be supplied
  separately.
- Routes with missing point timestamps keep their GPX output; KMZ is skipped
  for those routes.
- Native Windows/macOS execution and end-to-end Android imports remain
  unverified. Later My Track formats are not covered by the format inspection.
- This release contains Python source and a Windows launcher, not a standalone
  executable.

See [compatibility and verification](docs/COMPATIBILITY.md) for details.
