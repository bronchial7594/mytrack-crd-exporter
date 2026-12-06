# Künstliche Demo und Ausgangspunkt für Erweiterungen

[English quick start](#english-quick-start)

`generate_demo.py` erzeugt ausschließlich erfundene Daten nahe 0° Breite und
0° Länge sowie ein kleines Schachbrettbild. Es liest keine Backups, Fotos oder
Standortdaten ein. Schema, Punkte und Bildaufbau stehen direkt im Skript und
können für eigene Experimente verändert werden. Das Schema ist ein kleines,
für diese Beispiele ausreichendes Teilmodell der App-Datenbank.

Alle folgenden Befehle werden im Hauptordner des Projekts ausgeführt.
Unter Windows kann `python` durch `py -3`, unter macOS/Linux durch `python3`
ersetzt werden. Python 3.10 oder neuer genügt.

## Ohne zusätzliche Pakete ausprobieren

```sh
python examples/generate_demo.py
python mytrack_export.py private_data/demo/demo.sqlite --output private_data/demo/export-sqlite --photos private_data/demo/photos --photo-timezone UTC --no-filename-times
```

Der Generator schreibt `demo.sqlite`, `photos/demo.png` und `expected.json`
nach `private_data/demo`. Dieser Bereich ist im Repository per `.gitignore`
ausgeschlossen. Ein vorhandener Zielordner wird abgelehnt; für weitere
Beispiele einen neuen Ordner angeben:

```sh
python examples/generate_demo.py --output private_data/demo-zwei
```

## Mit grafischer Oberfläche

```sh
python mytrack_export.py private_data/demo/demo.sqlite --gui
```

In der Oberfläche `private_data/demo/photos` als Medienordner und einen
Ausgabeordner wählen. Anschließend den Export starten. Für die Oberfläche
wird Tkinter benötigt; die Befehlszeilenversion benötigt es nicht.

## Zusätzlich ein verschlüsseltes CRD-Beispiel

Nur für die Erzeugung des verschlüsselten Beispiels ist die Testabhängigkeit
`cryptography` erforderlich:

```sh
python -m pip install -r requirements-dev.txt
python examples/generate_demo.py --output private_data/demo-crd --crd
python mytrack_export.py private_data/demo-crd/demo.crd --output private_data/demo-crd/export-crd --photos private_data/demo-crd/photos --photo-timezone UTC --no-filename-times
```

`--crd` erzeugt neben SQLite und Bild eine formatkompatible `demo.crd` mit
AES-256-ECB und PKCS7-Padding. Der Generator verwendet die vorhandene interne
Schlüsselkonstante aus `crd_crypto.py`; dies ist keine zusätzliche öffentliche
API. Das Beispiel prüft den Exporter und ist kein Restore-Paket für Android.

## Was im Export zu erwarten ist

| Inhalt | Erwartung |
| --- | --- |
| Eigene Demo-Route | 4 Punkte, 2 Segmente, ein Marker |
| Zeitraum | 02.01.2020, 12:00:00 bis 12:01:00 UTC |
| Pause | 12:00:20 bis 12:00:40 UTC |
| Importierte Demo-Route | 3 Punkte ohne Zeitstempel |
| GPX | 2 Dateien mit insgesamt 7 Trackpunkten |
| KMZ | 1 Datei für die eigene Route, einschließlich Testbild |
| Medien | 1 bytegleiche Bildkopie; zusätzlich dasselbe Bild im KMZ |

Die importierte Route bleibt ohne erfundene Zeiten im GPX. Für sie entsteht
kein KMZ; der entsprechende Hinweis im Bericht ist hier beabsichtigt.
Die eigene Route enthält eine gültige negative Höhe von −12,5 m. Die
Fehlwerte −9999 beziehungsweise −999 beim Import bleiben ohne Höhenangabe.

Das PNG ist ein vollständiges 16×16-Pixel-RGB-Bild mit EXIF-Aufnahmezeit
`2020-01-02 12:00:10 +00:00`, ohne EXIF-GPS. Die Aufnahmezeit ordnet es der
eigenen Route zu; die Fotoposition stammt vom zeitgleichen Trackpunkt und
wird im Bericht als Näherung bezeichnet. Der Marker und der Foto-Wegpunkt
sind zusätzlich zu den sieben Trackpunkten vorhanden.

**Fotos liegen separat.** Weder die SQLite-Datei noch ihre verschlüsselte
CRD-Kopie enthält Bilddateien. Ohne `--photos` werden keine Bilder kopiert
oder in die KMZ eingebettet.

`expected.json` enthält die bekannten Sollwerte zum Vergleichen mit
`Berichte/ergebnis.json` im jeweiligen Export-Unterordner. Die Quellen
bleiben beim Export unverändert. Hilfe zum Generator:

```sh
python examples/generate_demo.py --help
```

## English quick start

This example generates invented tracks near latitude/longitude 0,0 and a
16×16 checkerboard PNG. It does not read personal files. Run these commands
from the project root (use `py -3` on Windows or `python3` on macOS/Linux
if that is how your Python installation is named):

```sh
python examples/generate_demo.py
python mytrack_export.py private_data/demo/demo.sqlite --output private_data/demo/export-sqlite --photos private_data/demo/photos --photo-timezone UTC --no-filename-times
```

The default SQLite example needs only the Python standard library. To create
an encrypted CRD example as well, install the development dependency and use
a new output directory:

```sh
python -m pip install -r requirements-dev.txt
python examples/generate_demo.py --output private_data/demo-crd --crd
python mytrack_export.py private_data/demo-crd/demo.crd --output private_data/demo-crd/export-crd --photos private_data/demo-crd/photos --photo-timezone UTC --no-filename-times
```

Expected output: **2 GPX files, 7 trackpoints, 1 KMZ and 1 matched photo**.
The recorded track has four points, two segments and a marker; the imported
track has three untimed points and intentionally produces no KMZ. The PNG's
EXIF time matches a point in the recorded track. Its approximate location is
stored in KMZ without modifying the original image. See `expected.json` in
the generated directory for the machine-readable expectations.

The generator refuses existing output directories. Use `--output` with a
new path for each variant. Images are separate from SQLite/CRD. The generated
backup is a minimal exporter fixture, not a backup intended for restoring
into the Android app. The schema and values can be edited directly in the
generator when developing new features.
