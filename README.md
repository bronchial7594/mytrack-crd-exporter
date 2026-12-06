# My Track CRD Exporter

[Deutsch](README.de.md) · [Download](https://github.com/bronchial7594/mytrack-crd-exporter/releases/latest) · [Report an issue](https://github.com/bronchial7594/mytrack-crd-exporter/issues)

Export **My Track** backups to **GPX** for Komoot and other GPS apps, or **KMZ** with photos for OpenTracks. Everything runs locally on your computer. The tool reads your backup and media files without changing them and has no network functionality.

This project supports the backup format of **My Track by Daniel Qin**, Android package `com.zihua.android.mytracks`, as identified in version **6.7**. It is not a general-purpose converter for every file ending in `.crd`.

**This is a Python application with a German-language GUI and a command-line interface. There is no standalone EXE.**

## Quick start on Windows

1. Download `mytrack-crd-exporter-v1.0.1.zip` from the [latest release](https://github.com/bronchial7594/mytrack-crd-exporter/releases/latest) and extract the whole folder.
2. Install [Python 3.10 or newer](https://www.python.org/downloads/windows/) with **Tcl/Tk** and the **Python launcher**, if needed.
3. Double-click `Start_Windows.cmd`.
4. Choose your `.crd` backup and an output folder. Optionally select a folder containing photos or other media copied from your phone; subfolders are included.
5. Click **Export starten**. When finished, click **Ergebnisordner öffnen**.

You can also drag a CRD file onto `Start_Windows.cmd`. Windows needs no additional Python packages, APK, Android installation or backup password.

### macOS

Use Python **3.10+**. macOS decryption requires the Python package `cryptography`; the exporter does not load the generic system `libcrypto`. From the extracted project folder, create an environment and install the dependency once:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install cryptography==50.0.0
.venv/bin/python mytrack_export.py --gui
```

Use `.venv/bin/python` for subsequent exports. The GUI additionally needs Tkinter; command-line exports work without it. Installing the project with `python -m pip install .` in your chosen environment installs the macOS dependency automatically. The exporter itself does not download or install packages.

### Linux

Use Python **3.10+** and a local OpenSSL library, or install `cryptography` in the Python environment used to run the exporter. For a separate environment, the macOS setup commands above also work on Linux.

```bash
python3 mytrack_export.py --gui
```

The GUI additionally needs Tkinter; the command-line interface does not.

## What is exported?

Each run creates a new `MyTrack_Export_DATE_TIME` subfolder. Existing exports are not overwritten.

| Folder | Contents |
|---|---|
| `GPX/` | One GPX 1.1 file per track, including available elevations, timestamps, markers and pause segments. |
| `KMZ/` | One KMZ per track with timestamps, structured for OpenTracks, with eligible JPG/PNG photo markers. |
| `Medien/` | Matched original media, copied without alteration and grouped by track. |
| `Datenbank/` | The complete decrypted SQLite database, including data not represented in GPX/KMZ. |
| `Berichte/` | Export log, track inventory and media-matching reports. |

Recorded tracks and previously imported tracks are included by default. Community-cache entries are not exported as your own tracks. Invalid coordinates are reported and skipped, with a segment break. Imported tracks without point timestamps remain available as GPX; no KMZ is generated for those tracks and recording times are not invented.

GPX extensions retain available speed, bearing and accuracy. GPX and KMZ use the same stable track identifier. The receiving app decides which fields it retains.

## Photos and other media

**A standard My Track CRD contains the database, not the photo or video files.** Copy those files from your phone separately, for example from `DCIM/Camera`, and select that folder during export. A CRD alone cannot recover missing photos.

Media are matched using available database references and capture times. The tool reads EXIF metadata from JPEG, TIFF, PNG and WebP files. Optional filename timestamps, such as `IMG_20211031_123456.jpg`, provide a documented fallback. File modification times are never used as capture times.

- For EXIF timestamps without an offset, the default `local` means your computer's local timezone, including its daylight-saving rules. For travel photos, select the camera's UTC offset at the time, such as `+02:00`, if appropriate.
- Explicit EXIF offsets take precedence over the selected timezone. A configured time correction still applies. Unambiguous database `takeTime` values take precedence over EXIF.
- When a photo has no EXIF GPS location, its KMZ marker may use the nearest trackpoint within **300 seconds** by default. The report identifies this approximation. The original photo and its EXIF data are not changed.
- JPG/JPEG/PNG can be embedded in KMZ. HEIC/HEIF, AVIF, video and audio files are matched only through available references or supported filename timestamps and remain separate. No media conversion takes place.

Overlapping tracks can receive the same photo. `Berichte/medien.csv` explains matches, missing files and position sources; `Berichte/medien_quellen.csv` also lists media that could not be assigned. Unmatched files stay in the source folder.

## Import into another app

**Komoot:** Import a file from `GPX/` using Komoot's GPS-file import. Add photos separately. A photo position stored inside KMZ does not add GPS metadata to the original photo.

**OpenTracks:** Copy a file from `KMZ/` to your Android device and import it in OpenTracks. Use KMZ when you want the included photo markers; GPX alone does not carry the images.

The OpenTracks structure was checked against its published importer source. **We have not verified these exports by importing them into a running Android app.** See [compatibility and validation](docs/COMPATIBILITY.md) for scope and limitations.

## Command line

Run from the extracted project folder. On Windows:

```powershell
py -3 mytrack_export.py "D:\Backups\MyTracks.crd" --output "D:\Tracks-Export"
```

With media and an explicit photo timezone:

```powershell
py -3 mytrack_export.py "D:\Backups\MyTracks.crd" --output "D:\Tracks-Export" --photos "D:\PhonePhotos" --photo-timezone "+02:00"
```

On Linux, replace `py -3` with `python3` and use your local paths. For the macOS environment above, use `.venv/bin/python` instead.

| Option | Effect |
|---|---|
| `--gui` | Open the GUI; an optional source path preselects the backup. |
| `--no-kmz` | Export GPX, media and database without KMZ. |
| `--no-imported` | Export only tracks recorded in My Track. |
| `--no-filename-times` | Disable capture-time inference from filenames. |
| `--photo-time-shift 60` | Move media capture times forward by 60 minutes. |
| `--photo-max-gap 300` | Set the maximum time gap, in seconds, for an inferred photo position. |
| `--help` | Show all options. |

An already decrypted SQLite database can also be supplied as the source.

## Limitations and troubleshooting

- **Version support:** The format was identified from My Track 6.7. Other app versions or unrelated CRD formats may differ. The app's altitude correction stored in Android preferences cannot be recovered from this backup.
- **Missing tracks or photos:** Start with `Berichte/touren.csv` and the media reports. Check that the selected media folder contains the originals and that the photo timezone and camera clock are correct.
- **Failed or cancelled export:** A partial output folder remains with `UNVOLLSTAENDIG.txt`; see `Berichte/export.log`. An unfinished decrypted database is removed. Retrying creates a new export folder.
- **Disk space:** Allow space for the decrypted database, track files and media copies. Embedded photos are stored both in the media folder and in each applicable KMZ.

The output includes personal location data and a readable database. Keep it private. When [reporting an issue](https://github.com/bronchial7594/mytrack-crd-exporter/issues), describe the app version, operating system and error; remove personal paths and location data from any log excerpts.

## Development

The release ZIP contains the full source, tests, documentation, packaging script and synthetic-demo generator. You can run and modify the tool directly from the extracted folder or use a checkout of [this repository](https://github.com/bronchial7594/mytrack-crd-exporter). The tests generate synthetic databases and media. In your development environment, run:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

`cryptography` is used by the tests and is a runtime requirement on macOS. Normal Windows use needs no additional Python packages. An optional editable installation with `python -m pip install -e ".[dev]"` also provides the `mytrack-crd-exporter` command.

- [Contributing](CONTRIBUTING.md): report problems, improve the project or reuse the code.
- [Development guide](docs/DEVELOPMENT.md): environment setup, architecture and extension points.
- [Synthetic examples](examples/README.md): try an export without personal data.
- [Documented CRD format](docs/FORMAT.md) and [compatibility and validation](docs/COMPATIBILITY.md).

## License

[MIT](LICENSE). This is an independent community tool and is not affiliated with My Track, Komoot or OpenTracks.
