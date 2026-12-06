# Roadmap

These are possible directions for contributors, not promised features or a
release schedule. Current support and test results are recorded in
[COMPATIBILITY.md](docs/COMPATIBILITY.md).

## Compatibility evidence

- Verify native Windows and macOS execution, including the GUI and crypto
  backends.
- Test GPX imports in named versions of OpenTracks and Komoot, and KMZ/photo
  imports in OpenTracks.
- Document additional My Track versions using schema comparisons and
  synthetic regression fixtures.
- Expand representative media-metadata cases and timezone coverage.

## Usability and packaging

- Add an English GUI and a maintainable way to translate interface/report text.
- Improve explanations of skipped routes, missing media, and approximate photo
  positions.
- Evaluate a standalone Windows executable with a reproducible build and
  native validation. The current release still requires Python.

## Additional formats

- Consider more local metadata readers, such as HEIC/HEIF or video capture
  times, with explicit dependency and timezone handling.
- Add output formats when their data mappings and a target importer can be
  tested. Preserve the original database and document values that cannot be
  represented.

## Possible browser edition

A browser edition would be a separate port, covering local file reading,
decryption, SQLite access, media metadata, and GPX/KMZ generation. It would need
its own correctness, memory-use, and browser-compatibility checks against the
same synthetic fixtures. Keeping backup and media processing on the device is
a design goal for such a port.

No browser edition or hosted conversion service is included in this release.

To propose or implement an improvement, see [CONTRIBUTING.md](CONTRIBUTING.md)
and [EXTENDING.md](docs/EXTENDING.md).
