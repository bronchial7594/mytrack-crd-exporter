# My Track CRD Exporter

[English](README.md) · [Download](https://github.com/bronchial7594/mytrack-crd-exporter/releases/latest) · [Problem melden](https://github.com/bronchial7594/mytrack-crd-exporter/issues)

Backups von **My Track** lokal als **GPX** für Komoot und andere GPS-Apps oder als **KMZ** mit Fotos für OpenTracks exportieren. Das Tool läuft auf deinem Computer, verändert weder Backup noch Originalmedien und enthält keine Netzwerkfunktion.

Unterstützt wird das Backupformat von **My Track von Daniel Qin**, Android-Paket `com.zihua.android.mytracks`, wie es in Version **6.7** ermittelt wurde. Andere Dateien mit der Endung `.crd` können ein völlig anderes Format haben.

**Das Tool ist eine Python-Anwendung mit deutscher Oberfläche und Kommandozeile. Eine eigenständige EXE gibt es bisher nicht.**

## Schnellstart unter Windows

1. `mytrack-crd-exporter-v1.0.1.zip` aus dem [aktuellen Release](https://github.com/bronchial7594/mytrack-crd-exporter/releases/latest) herunterladen und den gesamten Ordner entpacken.
2. Falls nötig, [Python 3.10 oder neuer](https://www.python.org/downloads/windows/) mit **Tcl/Tk** und **Python-Launcher** installieren.
3. `Start_Windows.cmd` doppelklicken.
4. Die `.crd` und einen Ausgabeordner auswählen. Optional einen vom Handy kopierten Foto-/Medienordner auswählen; Unterordner werden mit durchsucht.
5. **Export starten** anklicken. Anschließend **Ergebnisordner öffnen**.

Du kannst eine CRD auch auf `Start_Windows.cmd` ziehen. Unter Windows sind keine zusätzlichen Python-Pakete, keine APK, keine Android-Installation und kein Backup-Passwort erforderlich.

### macOS

Benötigt werden Python **3.10+** und das Python-Paket `cryptography`. Die allgemeine Systembibliothek `libcrypto` wird unter macOS nicht geladen. Im entpackten Projektordner einmalig eine Umgebung anlegen und die Abhängigkeit installieren:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install cryptography==50.0.0
.venv/bin/python mytrack_export.py --gui
```

Für weitere Exporte ebenfalls `.venv/bin/python` verwenden. Die Oberfläche benötigt zusätzlich Tkinter; die Kommandozeile funktioniert ohne Tkinter. Eine Paketinstallation mit `python -m pip install .` innerhalb deiner gewählten Umgebung installiert die macOS-Abhängigkeit automatisch. Das Exportprogramm selbst lädt und installiert keine Pakete.

### Linux

Benötigt werden Python **3.10+** und eine lokale OpenSSL-Bibliothek oder `cryptography` in der verwendeten Python-Umgebung. Für eine separate Umgebung funktionieren auch die oben angegebenen macOS-Befehle unter Linux.

```bash
python3 mytrack_export.py --gui
```

Für die Oberfläche muss zusätzlich Tkinter vorhanden sein; die Kommandozeile benötigt es nicht.

## Was wird exportiert?

Jeder Lauf legt einen neuen Unterordner `MyTrack_Export_DATUM_UHRZEIT` an. Vorhandene Exporte werden nicht überschrieben.

| Ordner | Inhalt |
|---|---|
| `GPX/` | Eine GPX-1.1-Datei pro Tour mit vorhandenen Höhen, Zeitstempeln, Markierungen und Pausensegmenten. |
| `KMZ/` | Eine KMZ pro Tour mit Zeitstempeln, strukturell auf OpenTracks abgestimmt und mit geeigneten JPG-/PNG-Fotomarkierungen. |
| `Medien/` | Zugeordnete Originalmedien, unverändert kopiert und nach Touren zusammengefasst. |
| `Datenbank/` | Die vollständige entschlüsselte SQLite-Datenbank, einschließlich der nicht in GPX/KMZ abbildbaren Daten. |
| `Berichte/` | Exportprotokoll, Tourübersicht und Berichte zur Medienzuordnung. |

Eigene Aufzeichnungen und zuvor importierte Touren werden standardmäßig exportiert. Der Community-Cache wird nicht als eigene Tourensammlung ausgegeben. Ungültige Koordinaten werden protokolliert und ausgelassen; an dieser Stelle wird das Segment unterbrochen. Importierte Touren ohne Punktzeitstempel bleiben als GPX erhalten. Für sie entsteht keine KMZ; Aufnahmezeiten werden nicht erfunden.

Vorhandene Geschwindigkeit, Richtung und Genauigkeit bleiben als GPX-Erweiterungen erhalten. GPX und KMZ verwenden dieselbe stabile Tour-ID. Welche Werte übernommen werden, hängt von der Ziel-App ab.

## Fotos und andere Medien

**Ein Standard-CRD-Backup enthält die Datenbank, aber keine Bild- oder Videodateien.** Kopiere die Medien zusätzlich vom Handy, beispielsweise aus `DCIM/Camera`, und wähle diesen Ordner beim Export aus. Aus der CRD allein lassen sich fehlende Fotos nicht wiederherstellen.

Die Zuordnung erfolgt über vorhandene Datenbankreferenzen und Aufnahmezeiten. Das Tool liest EXIF-Metadaten aus JPEG, TIFF, PNG und WebP. Optional dienen Zeitstempel im Dateinamen, etwa `IMG_20211031_123456.jpg`, als dokumentierter Ersatz. Dateiänderungszeiten werden nicht als Aufnahmezeiten verwendet.

- Bei EXIF-Zeiten ohne UTC-Versatz bedeutet `local` die Ortszeit deines Computers einschließlich seiner Sommerzeitregeln. Für Reisefotos kann der damalige UTC-Versatz der Kamera, zum Beispiel `+02:00`, erforderlich sein.
- Explizite EXIF-UTC-Versätze haben Vorrang vor der gewählten Zeitzone. Eine zusätzliche Zeitkorrektur wird dennoch angewendet. Eindeutige `takeTime`-Werte aus Datenbankreferenzen haben Vorrang vor EXIF.
- Fehlt EXIF-GPS, kann die KMZ-Fotomarkierung die Position des nächsten Trackpunkts übernehmen, standardmäßig höchstens **300 Sekunden** entfernt. Der Bericht kennzeichnet diese Näherung. Originalfoto und EXIF bleiben unverändert.
- JPG/JPEG/PNG können in KMZ eingebettet werden. HEIC/HEIF, AVIF, Video und Audio werden nur anhand vorhandener Referenzen oder unterstützter Dateinamen-Zeitstempel zugeordnet und separat abgelegt. Es findet keine Medienkonvertierung statt.

Bei überlappenden Touren kann dasselbe Foto mehreren Touren zugeordnet sein. `Berichte/medien.csv` erklärt Zuordnungen, fehlende Dateien und die Herkunft der Positionen. `Berichte/medien_quellen.csv` listet auch nicht zugeordnete Medien. Diese bleiben im Quellordner.

## Import in eine andere App

**Komoot:** Eine Datei aus `GPX/` über den GPS-Dateiimport einlesen. Fotos anschließend separat hinzufügen. Eine in KMZ gespeicherte Fotoposition ergänzt keine GPS-Metadaten im Originalfoto.

**OpenTracks:** Eine Datei aus `KMZ/` auf dein Android-Gerät kopieren und in OpenTracks importieren. Für die enthaltenen Fotomarkierungen die KMZ verwenden; GPX allein enthält keine Bilder.

Die OpenTracks-Struktur wurde mit dem veröffentlichten Importcode abgeglichen. **Ein Importtest dieser Exporte in einer laufenden Android-App wurde von uns nicht durchgeführt.** Details stehen unter [Kompatibilität und Prüfung](docs/COMPATIBILITY.md).

## Kommandozeile

Im entpackten Projektordner unter Windows:

```powershell
py -3 mytrack_export.py "D:\Backups\MeineTracks.crd" --output "D:\Tracks-Export"
```

Mit Medien und fester Foto-Zeitzone:

```powershell
py -3 mytrack_export.py "D:\Backups\MeineTracks.crd" --output "D:\Tracks-Export" --photos "D:\Handyfotos" --photo-timezone "+02:00"
```

Unter Linux `python3` statt `py -3` und passende lokale Pfade verwenden. Für die oben eingerichtete macOS-Umgebung stattdessen `.venv/bin/python` nutzen.

| Option | Wirkung |
|---|---|
| `--gui` | Oberfläche öffnen; ein optionaler Quellpfad wählt die Backupdatei vor. |
| `--no-kmz` | GPX, Medien und Datenbank ohne KMZ exportieren. |
| `--no-imported` | Nur selbst in My Track aufgezeichnete Touren exportieren. |
| `--no-filename-times` | Keine Aufnahmezeiten aus Dateinamen ableiten. |
| `--photo-time-shift 60` | Medien-Aufnahmezeiten um 60 Minuten nach vorn korrigieren. |
| `--photo-max-gap 300` | Maximalen Zeitabstand für eine abgeleitete Fotoposition in Sekunden festlegen. |
| `--help` | Alle Optionen anzeigen. |

Als Quelle wird auch eine bereits entschlüsselte SQLite-Datenbank akzeptiert.

## Grenzen und Fehlerbehebung

- **Versionsunterstützung:** Das Format wurde anhand von My Track 6.7 ermittelt. Andere App-Versionen oder fremde CRD-Formate können abweichen. Die in Android-Einstellungen gespeicherte Höhenkorrektur der App lässt sich aus dem Backup nicht rekonstruieren.
- **Fehlende Touren oder Fotos:** Zuerst `Berichte/touren.csv` und die Medienberichte prüfen. Enthält der ausgewählte Medienordner die Originaldateien? Stimmen Foto-Zeitzone und Kamerauhr?
- **Abgebrochener Export:** Der Teilordner bleibt mit `UNVOLLSTAENDIG.txt` erhalten; Details stehen in `Berichte/export.log`. Ein noch unvollständiges Entschlüsselungsergebnis wird entfernt. Ein neuer Versuch erzeugt einen neuen Exportordner.
- **Speicherplatz:** Platz für Datenbank, Tourdateien und Medienkopien einplanen. Eingebettete Fotos liegen sowohl im Medienordner als auch in jeder zugehörigen KMZ.

Die Ausgabe enthält persönliche Bewegungsdaten und eine lesbare Datenbank. Bewahre sie privat auf. Gib bei einer [Fehlermeldung](https://github.com/bronchial7594/mytrack-crd-exporter/issues) App-Version, Betriebssystem und Fehlertext an; entferne persönliche Pfade und Standortdaten aus beigefügten Protokollauszügen.

## Entwicklung

Das Release-ZIP enthält den vollständigen Quellcode, Tests, Dokumentation, das Paketierungsskript und den Generator für künstliche Beispieldaten. Du kannst das Tool direkt im entpackten Ordner oder in einem Checkout [dieses Repositorys](https://github.com/bronchial7594/mytrack-crd-exporter) weiterentwickeln. Die Tests erzeugen künstliche Datenbanken und Medien. In deiner Entwicklungsumgebung ausführen:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

`cryptography` wird für die Tests und unter macOS auch zur normalen Entschlüsselung benötigt. Für die normale Windows-Nutzung sind keine zusätzlichen Python-Pakete erforderlich. Optional stellt eine editierbare Installation mit `python -m pip install -e ".[dev]"` auch den Befehl `mytrack-crd-exporter` bereit.

- [Mitwirken](CONTRIBUTING.md): Fehler melden, das Projekt verbessern oder den Code weiterverwenden.
- [Entwicklerdokumentation](docs/DEVELOPMENT.md): Einrichtung, Architektur und Ansatzpunkte für Erweiterungen.
- [Künstliche Beispieldaten](examples/README.md): einen Export ohne persönliche Daten ausprobieren.
- [Dokumentiertes CRD-Format](docs/FORMAT.md) und [Kompatibilität und Prüfung](docs/COMPATIBILITY.md).

## Lizenz

[MIT](LICENSE). Dies ist ein unabhängiges Community-Werkzeug ohne Verbindung zu den Anbietern von My Track, Komoot oder OpenTracks.
