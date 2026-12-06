# Auf GitHub veröffentlichen

Repository: https://github.com/bronchial7594/mytrack-crd-exporter

## 1. Dateien hochladen

1. Das Paket mit dem Repository-Inhalt auf dem PC entpacken.
2. Im Repository **Add file → Upload files** öffnen.
3. Den **Inhalt** des entpackten Projektordners hochladen: alle Dateien und die Ordner `docs`, `tests`, `examples`, `scripts` und `.github`. Die Dateien mit Punkt am Anfang gehören ebenfalls dazu.
4. `README.md`, die drei Programmdateien und `Start_Windows.cmd` müssen direkt im Stammverzeichnis des Repositorys liegen. Keinen zusätzlichen Projekt-Unterordner erzeugen und nicht einfach die ZIP als Quelldatei hochladen.
5. Die beim Anlegen erzeugte README und `.gitignore` durch die vorbereiteten Dateien ersetzen. Eine bereits vorhandene MIT-Lizenz mit deiner gewünschten Namensangabe kann bestehen bleiben; das Paket enthält ebenfalls die MIT-Lizenz unter deinem GitHub-Namen.
6. Commit-Nachricht: **Add MyTrack CRD Exporter v1.0.0**. Änderungen bestätigen.

Die Programmoberfläche ist deutsch, die Haupt-README englisch. Die deutsche Anleitung ist oben verlinkt.

## 2. Automatische Tests ansehen

Unter **Actions → Tests** sollte nach dem Commit die Testmatrix starten. Sie prüft die vorhandenen synthetischen Testfälle auf Linux, Windows und macOS. Ergebnisse dieser GitHub-Läufe sind erst bekannt, wenn sie in deinem Repository abgeschlossen sind. Ein grüner Lauf ist kein manueller Test des Windows-Fensters oder des Android-Imports.

## 3. Ersten Release anlegen

1. **Releases → Create a new release** beziehungsweise **Draft a new release** öffnen.
2. Tag **v1.0.0** neu anlegen und den Branch mit den hochgeladenen Dateien wählen, üblicherweise `main`.
3. Titel: **v1.0.0 – Local CRD export with GUI and CLI**.
4. Den Inhalt von [RELEASE_NOTES_v1.0.0.md](RELEASE_NOTES_v1.0.0.md) in das Beschreibungsfeld kopieren.
5. **mytrack-crd-exporter-v1.0.0.zip** und **mytrack-crd-exporter-v1.0.0.zip.sha256** als Dateien anhängen. Das Benutzer-ZIP unverändert hochladen; es gehört zu den Release-Downloads.
6. Den Release veröffentlichen und als neuesten Release markieren. Danach funktioniert der Link **Download latest release** in der README.

Der Download benötigt Python 3.10 oder neuer. Er enthält den vollständigen Quellcode, Tests, den Generator für künstliche Beispieldaten und die Entwicklerdokumentation. Eine eigenständige Windows-EXE ist in dieser Version nicht enthalten.

## 4. About-Bereich

**Description:**

> Export encrypted My Track backups (.CRD) to GPX, KMZ and SQLite. Runs locally, with optional photo matching.

**Topics:** `mytrack`, `crd`, `gpx`, `kmz`, `gps`, `backup`, `converter`, `python`, `offline`

Als Website kann der Release-Bereich verwendet werden:
https://github.com/bronchial7594/mytrack-crd-exporter/releases

## Downloadpaket später neu erstellen

Im Projektverzeichnis ausführen:

```text
python scripts/build_release.py
```

Das erstellt ZIP und SHA-256-Datei unter `dist/`. Das Skript verwendet eine feste Dateiliste; persönliche Backups, Fotos und Exporte werden nicht eingesammelt. Neue öffentliche Projektdateien müssen dieser Liste hinzugefügt werden. Vor einer neuen Veröffentlichung Versionsnummer und Änderungsübersicht aktualisieren.

## Offizielle GitHub-Anleitungen

- [Dateien hinzufügen](https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository)
- [Releases verwalten](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)
