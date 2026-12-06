# Changelog

## 1.0.1 — macOS crypto loading fix

### Fixed

- Select the installed `cryptography` backend on macOS without probing or
  loading the generic system `libcrypto`. That load caused an immediate
  `Abort trap: 6` / exit code 134 in the macOS GitHub Actions job.
- Refuse direct OpenSSL-backend initialization on macOS before library lookup.
  A missing `cryptography` installation produces an installation hint instead
  of trying the unsafe fallback.
- Declare `cryptography` as a macOS-only runtime package dependency and
  document setup when running from an extracted ZIP.
- Add regression coverage for macOS backend selection and decryption.

### Verification and limits

- All **46 synthetic regression tests passed under Linux**, including three
  new macOS regression cases. These exercise real `cryptography` decryption
  while library discovery/loading is blocked under a simulated macOS platform.
- The published v1.0.0 synthetic suite passed on Windows with Python 3.12
  and Ubuntu with Python 3.10/3.12. Its macOS job exposed this defect.
- The corrected macOS implementation still needs a successful native macOS
  CI run. A simulated platform check does not establish native compatibility.
- Windows BCrypt, Linux OpenSSL selection and the CRD/export formats are
  unchanged.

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
