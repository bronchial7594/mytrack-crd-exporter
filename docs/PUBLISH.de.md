# Auf GitHub veröffentlichen

Repository: https://github.com/bronchial7594/mytrack-crd-exporter

## 1. Quellcode für v1.0.1 aktualisieren

1. Das Paket mit dem Repository-Inhalt auf dem PC entpacken.
2. Im Repository **Add file → Upload files** öffnen.
3. Die geänderten Dateien und Ordner aus dem Projektordner hochladen. `README.md`, die drei Programmdateien und `Start_Windows.cmd` liegen direkt im Stammverzeichnis; `docs`, `tests`, `examples`, `scripts` und `.github` behalten ihre Unterordner.
4. Keinen zusätzlichen Projekt-Unterordner erzeugen und nicht einfach die ZIP als Quelldatei hochladen. Vorhandene Projektdateien durch die zugehörigen neuen Dateien ersetzen.
5. Falls GitHub einen Punkt-Ordner wie `.github` beim Upload mit **This file is hidden** ablehnt: **Add file → Create new file** verwenden, den vollständigen Dateipfad wie `.github/workflows/tests.yml` eintragen und den Inhalt der lokalen Datei einfügen. GitHub erzeugt die Unterordner beim Speichern. Bei einem vorhandenen Pfad die bestehende Datei bearbeiten.
6. Commit-Nachricht: **Fix macOS crypto loading for v1.0.1**. Die Änderungen auf `main` bestätigen.

Die Programmoberfläche ist deutsch, die Haupt-README englisch. Die deutsche Anleitung ist oben verlinkt.

## 2. Automatische Tests ansehen

Unter **Actions → Tests** startet nach dem Commit die Testmatrix. Sie prüft die synthetischen Testfälle auf Linux, Windows und macOS. Vor der Veröffentlichung den Lauf für den neuen Commit abwarten. Bei einem fehlgeschlagenen Lauf zuerst die Ursache beheben. Ein grüner Lauf ist kein manueller Test des Windows-Fensters oder des Android-Imports.

## 3. Neuen Release v1.0.1 anlegen

1. **Releases → Create a new release** beziehungsweise **Draft a new release** öffnen.
2. Über **Choose a tag → Create new tag** den neuen Tag **v1.0.1** anlegen. Als **Target** den vollständigen und geprüften Stand von `main` wählen.
3. Titel: **v1.0.1 – Fix macOS crypto loading**.
4. Den Inhalt von [RELEASE_NOTES_v1.0.1.md](RELEASE_NOTES_v1.0.1.md) in das Beschreibungsfeld kopieren.
5. **mytrack-crd-exporter-v1.0.1.zip** und **mytrack-crd-exporter-v1.0.1.zip.sha256** als Dateien anhängen. Beide müssen aus demselben Paketierungslauf stammen. Das ZIP mit Repository-Inhalten ist ein separates Hilfspaket für den Quellcode-Upload und gehört nicht an die Stelle des Benutzer-ZIP.
6. Den Release veröffentlichen und als neuesten Release markieren. Die README verweist über **Download** auf diesen neuesten Release.

Der bestehende Tag und Release **v1.0.0** bleiben als Versionshistorie erhalten. Für diese Fehlerkorrektur wird **v1.0.1** neu veröffentlicht.

GitHubs automatisch angebotene **Source code**-Archive enthalten den Stand des jeweiligen Tags. Deshalb den Tag erst anlegen, nachdem alle Änderungen gespeichert sind; ein späterer Upload auf `main` aktualisiert einen bestehenden Tag nicht.

Der Download benötigt Python 3.10 oder neuer. Unter macOS wird zusätzlich `cryptography` benötigt; die Einrichtung steht in der README. Das ZIP enthält den vollständigen Quellcode, Tests, den Generator für künstliche Beispieldaten und die Entwicklerdokumentation. Eine eigenständige Windows-EXE ist nicht enthalten.

## 4. About-Bereich

**Description:**

> Export encrypted My Track backups (.CRD) to GPX, KMZ and SQLite. Runs locally, with optional photo matching.

**Topics:** `mytrack`, `crd`, `gpx`, `kmz`, `gps`, `backup`, `converter`, `python`, `offline`

Als Website kann der Release-Bereich verwendet werden:
https://github.com/bronchial7594/mytrack-crd-exporter/releases

## Downloadpaket neu erstellen

Im Projektverzeichnis ausführen:

```text
python scripts/build_release.py
```

Das erstellt ZIP und SHA-256-Datei unter `dist/`. Das Skript verwendet eine feste Dateiliste; persönliche Backups, Fotos und Exporte werden nicht eingesammelt. Neue öffentliche Projektdateien müssen dieser Liste hinzugefügt werden. Vor einer neuen Veröffentlichung Versionsnummer und Änderungsübersicht aktualisieren.

## Offizielle GitHub-Anleitungen

- [Dateien hinzufügen](https://docs.github.com/en/repositories/working-with-files/managing-files/adding-a-file-to-a-repository)
- [Dateien direkt anlegen](https://docs.github.com/en/repositories/working-with-files/managing-files/creating-new-files)
- [Releases verwalten](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)
