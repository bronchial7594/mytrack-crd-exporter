# MyTrack CRD Exporter v1.0.1

## macOS decryption fix

Version **1.0.1** fixes the macOS crypto-library selection that caused an
immediate process abort with `loading libcrypto in an unsafe way`
(`Abort trap: 6`, exit code 134).

On macOS, the exporter now uses the installed Python package `cryptography`
and never probes or loads the generic system `libcrypto`. A missing package
produces an installation hint. Windows continues to use BCrypt; Linux
continues to use OpenSSL with `cryptography` as a fallback.

This update also includes regression coverage for macOS backend selection,
updated setup instructions and a macOS-only runtime package dependency.
The CRD format, export formats and media matching are unchanged.

## Download and setup

Download **mytrack-crd-exporter-v1.0.1.zip** and its matching **.sha256** file
from this release. Extract the complete ZIP; it contains the source, tests,
examples and documentation. Python **3.10+** is required. There is no
standalone EXE.

**Windows:** start `Start_Windows.cmd` as before.

**macOS:** from the extracted project directory:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install cryptography==50.0.0
.venv/bin/python mytrack_export.py --gui
```

The GUI requires Tkinter. Command-line exports can use the same environment
without Tkinter. A project installation with `python -m pip install .`
automatically includes the macOS dependency. The exporter itself does not
install packages or access the network.

## Verification

All **46 synthetic regression tests passed under Linux**, including three
macOS regression cases. The new cases exercise real `cryptography`
decryption with system-library discovery/loading blocked under a simulated
macOS platform.

The published v1.0.0 test suite passed on Ubuntu with Python 3.10/3.12 and
Windows with Python 3.12. Its macOS job exposed the library-loading failure
addressed here. The corrected native macOS run is pending; consult the
[Actions results](https://github.com/bronchial7594/mytrack-crd-exporter/actions)
for the v1.0.1 commit. Simulated macOS checks do not replace native validation.
GUI sessions and end-to-end Android imports remain outside these automated
tests. See [compatibility and verification](https://github.com/bronchial7594/mytrack-crd-exporter/blob/v1.0.1/docs/COMPATIBILITY.md).

## Deutsch

**v1.0.1 behebt den macOS-Absturz beim Laden von `libcrypto`.** Auf macOS
verwendet das Tool jetzt ausschließlich das Python-Paket `cryptography`.
Bei einer fehlenden Installation gibt es einen verständlichen Hinweis.
Windows und Linux behalten ihre bisherige Bibliotheksauswahl.

Das vollständige Paket heißt **mytrack-crd-exporter-v1.0.1.zip**. Unter macOS
einmalig die oben gezeigte Python-Umgebung einrichten und `cryptography`
installieren. Für Windows bleibt der Start über `Start_Windows.cmd` gleich.
Alle **46 Tests liefen unter Linux erfolgreich**, einschließlich drei neuer
macOS-Regressionsprüfungen. Die Bestätigung des Fixes durch einen nativen
macOS-Testlauf steht noch aus; aktuelle Ergebnisse sind unter **Actions** sichtbar.
