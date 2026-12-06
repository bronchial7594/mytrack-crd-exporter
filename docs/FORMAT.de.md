# My Track: CRD-Dateiformat

[English](FORMAT.md) · [Kompatibilität und Prüfgrenzen](COMPATIBILITY.md)

Diese Beschreibung beruht auf dem untersuchten Backupformat von **My Track
6.7** von Daniel Qin, Android-Paket `com.zihua.android.mytracks`. Sie beschreibt
die beobachtete Implementierung und die Wiederherstellungsentscheidungen des
Exporters. Sie ist keine offizielle Herstellerspezifikation und keine Zusage
für die Kompatibilität mit späteren Versionen.

Ein privates Backup wurde in einem Smoke-Test erfolgreich entschlüsselt und
exportiert. Private Backups, Standortdaten, APK-Dateien und dekompilierter
Anwendungsquellcode sind nicht Bestandteil dieses Repositorys.

## Backup und Verschlüsselung

Die untersuchte Backupfunktion verschlüsselt unmittelbar die SQLite-Datenbank.
Eine solche CRD-Datei ist kein ZIP-Archiv und enthält keine Bild-, Video- oder
Audiodateien.

| Parameter | Wert |
| --- | --- |
| Schlüsselableitung | PBKDF2-HMAC-SHA1 |
| Passwortbytes | UTF-8 `PBKDF2WithHmacSHA1` |
| Saltbytes | UTF-8 `besttrackappfromdq` |
| Iterationen | 1027 |
| Schlüssellänge | 32 Bytes |
| Verschlüsselung | AES-256-ECB |
| Padding | PKCS#7 für 16-Byte-Blöcke; in der Android-Implementierung als PKCS5Padding bezeichnet |
| Entschlüsselter Inhalt | SQLite-Datenbank |

Diese Parameter sind in der untersuchten App-Version festgelegt. Ein
persönliches Passwort ist nicht erforderlich. ECB verwendet keinen
Initialisierungsvektor.

Der Exporter prüft Dateilänge, SQLite-Signatur, Padding, `PRAGMA quick_check`
und erforderliche Tabellen. Eine bereits entschlüsselte SQLite-Datei mit
passendem Schema kann ebenfalls eingelesen werden. Die Quelle wird nur zum
Lesen geöffnet; der Export arbeitet mit einer separaten Datenbankkopie.

## Touren, Punkte und Markierungen

| Daten | Tabelle oder Verknüpfung |
| --- | --- |
| Aufgezeichnete Touren | `tRoute` |
| Punkte aufgezeichneter Touren | `tPosition`, mit `beginTime <= positionTime <= endTime` |
| Importierte Touren | `tImportedRoute` |
| Importierte Punkte | `tImportedLocation.rid = tImportedRoute._id` |
| Pausen aufgezeichneter Touren | `tRoutePause.routeId = tRoute._id` |
| Markierungen aufgezeichneter Touren | `tMarker`, mit `beginTime <= makeTime < endTime` |
| Importierte Markierungen | `tImportedMarker.rid = tImportedRoute._id` |
| Veröffentlichte Fotoverweise einer exportierten Tour | `tShareRoutePhoto.sid = route.sid`, nur wenn `sid > 0` |
| Lokale Upload-Fotoverweise | `tUploadedPhoto`, mit `takeTime` innerhalb des Tourzeitraums |

`tInAppShareRoute` und weitere Share-/Group-Tabellen enthalten Community-Cache.
Sie werden nicht pauschal als eigene aufgezeichnete oder importierte Touren
exportiert. Alle Tabellen bleiben in der entschlüsselten Datenbankkopie
erhalten.

Für Trackpunkte werden `lat/lng` verwendet, nicht die alternativen Spalten
`lat1/lng1`. Markierungen aufgezeichneter Touren verwenden `lat0/lng0`,
importierte Markierungen dagegen `lat/lng`.

| Wert | Einheit oder Konvention |
| --- | --- |
| Zeitstempel | Millisekunden seit Unix-Epoche |
| Dauer | Millisekunden |
| Distanz | Meter |
| Punktgeschwindigkeit | Meter pro Sekunde |
| Durchschnittliche und maximale Tourgeschwindigkeit | Kilometer pro Stunde |
| Höhenfehlwert aufgezeichneter Punkte | `-9999` |
| Höhenfehlwert importierter Punkte | `-999`, bei importierten KML-Punkten auch `-9999` |

Andere negative Höhen sind gültig und bleiben erhalten. Die optionale
Höhenkorrektur der App liegt in Android-Preferences und lässt sich aus diesem
Datenbankbackup allein nicht rekonstruieren.

### Entscheidungen bei der Wiederherstellung

Der untersuchte GPX-Export der App verwendet Zeitbereiche. Die Kartenansicht
ordnet importierte Punkte über `rid` zu. Dieser Exporter erhält alle über
`rid` verknüpften importierten Punkte, auch wenn Zeitstempel fehlen.
`tRoute.points` wird nicht verwendet, um bei leerer Punkttabelle Ersatz für
echte GPS-Messwerte zu erfinden.

Pausen teilen Segmente, ohne Messpunkte zu löschen. Ungültige Koordinaten
werden ausgelassen, in den Berichten gezählt und führen zu einer
Segmentunterbrechung. Vorhandene Zeitstempel bleiben mit Millisekunden erhalten
und werden in UTC ausgegeben. Fehlende Zeiten, Höhen und GPS-Positionen werden
nicht erfunden.

## Zuordnung von Medien

Die untersuchte App kann Fotos dynamisch über Android MediaStore
`datetaken` im Bereich `beginTime <= datetaken < endTime` finden. Ein
Datenbank-Fotoverweis ist deshalb nicht erforderlich, damit ein Foto in der
App zusammen mit einer Tour erscheint.

Die Mediendateien müssen zusätzlich in einem lokalen Ordner bereitgestellt
werden. Der Exporter gleicht Datenbankreferenzen ab und verwendet
EXIF-Aufnahmezeiten. Zeitstempel im Dateinamen sind ein optionaler Ersatz und
werden als Annahme dokumentiert. Dateiänderungszeiten gelten nicht als
Aufnahmezeiten.

Ein eindeutiger Datenbankwert `takeTime` hat Vorrang vor EXIF. Für EXIF ohne
UTC-Versatz gilt die gewählte Foto-Zeitzone; ein expliziter EXIF-Versatz hat
Vorrang. Eine optionale Kamerazeitkorrektur wird zusätzlich angewendet.

Fehlt EXIF-GPS, kann die KMZ-Fotoposition aus dem nächstgelegenen Trackpunkt
abgeleitet werden, standardmäßig mit höchstens **300 Sekunden** Zeitabstand.
Der Bericht kennzeichnet die Positionsquelle und den Zeitunterschied. Dabei
werden keine GPS-Tags in die EXIF-Daten des Bildes geschrieben.

Zugeordnete Medien werden bytegleich kopiert. Nicht zuordenbare Dateien
bleiben im Quellordner und erscheinen im Medien-Inventarbericht. Zugeordnete
Dateien, die nicht in KMZ eingebettet werden können, bleiben im separaten
Medien-Ausgabeordner erhalten. Gespeicherte externe URLs werden nicht abgerufen.

## Exportformate

### GPX

Pro exportierter Tour entsteht eine GPX-1.1-Datei mit WGS84-Koordinaten,
`trkseg`-Segmenten und `wpt`-Markierungen. Erweiterungen erhalten
Punktgeschwindigkeit, Richtung, Genauigkeit und Quellkennungen. Zielprogramme
können Erweiterungen ignorieren. Die entschlüsselte SQLite-Kopie erhält auch
Datenbankwerte, die GPX nicht abbildet.

### KMZ für OpenTracks

Jede KMZ enthält eine Tour, `doc.kml` und gegebenenfalls eingebettete Fotos
unter `images/`. Die KML verwendet KML 2.2 sowie `gx:MultiTrack`,
`gx:Track` und `gx:coord`.

Fotoelemente stehen vor der Track-Placemark und verwenden `PhotoOverlay`,
`styleUrl=#waypoint`, `TimeStamp`, `Icon/href` und `Point/coordinates`.
Eingebettet werden nur JPG-, JPEG- und PNG-Bilder, entsprechend den vom
untersuchten OpenTracks-Importer akzeptierten Dateiendungen.

Segmentlücken verwenden leere Koordinateneinträge mit vorhandenen Pausenzeiten
oder benachbarten Messzeitpunkten. Das folgt der im untersuchten
OpenTracks-Quellcode verwendeten Konvention für Segmentgrenzen. Ein
vollständiger Importtest auf einem Android-Gerät wurde nicht durchgeführt.

Fehlt einem exportierten Punkt einer Tour ein nutzbarer Zeitstempel, entfällt
die KMZ für diese Tour; die GPX-Ausgabe bleibt erhalten.

GPX und KMZ verwenden dieselbe deterministische Track-UUID, abgeleitet aus
Quelltabelle, Tour-ID und Startzeit. Wiederholte Exporte derselben Tour
behalten dadurch ihre Kennung. Wie Duplikate behandelt werden, entscheidet
das jeweilige Zielprogramm.

## Quellen

Die Angaben zu Backup und Datenbank beruhen auf der Untersuchung von My Track
6.7. Die OpenTracks-Struktur wurde mit dem veröffentlichten Import-/Exportcode
des archivierten GitHub-Repositorys abgeglichen:

- [GPX-1.1-Spezifikation](https://www.topografix.com/GPX/1/1/)
- [OpenTracks-KML-Importer](https://github.com/OpenTracksApp/OpenTracks/blob/main/src/main/java/de/dennisguse/opentracks/io/file/importer/KMLTrackImporter.java)
- [OpenTracks-KMZ-Importer](https://github.com/OpenTracksApp/OpenTracks/blob/main/src/main/java/de/dennisguse/opentracks/io/file/importer/KMZTrackImporter.java)
- [OpenTracks-KML-Exporter](https://github.com/OpenTracksApp/OpenTracks/blob/main/src/main/java/de/dennisguse/opentracks/io/file/exporter/KMLTrackExporter.java)
- [Komoot: GPS-Dateien importieren](https://support.komoot.com/hc/de/articles/10115477099674)
- [Komoot: Hinweise zu Fotos](https://support.komoot.com/hc/de/articles/9941258898842)
- [Microsoft: BCryptDecrypt](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptdecrypt)
