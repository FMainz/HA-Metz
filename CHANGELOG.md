# Versionsverlauf

## 0.1.0-beta.1 – 16. Dezember 2026

Erste Beta für Home Assistant. Als Referenzgerät dient der Metz Topas 65TY91 mit Firmware V2.33A.

### Änderungen seit 0.1.0-alpha.7

- Die Mute-Taste zeigt den zuletzt von der Integration ermittelten Stummschaltzustand an. Änderungen über die TV-Fernbedienung können davon abweichen.
- Die vier Farbtasten, das Demo-Menü, das Lautsprechermenü und separate Tasten für Bildschirm ein und aus stehen als optionale Entitäten zur Verfügung.
- Bei hinterlegter MAC-Adresse lassen sich zusätzlich zur gemeinsamen Ein/Aus-Taste separate Tasten zum Ein- und Ausschalten aktivieren.
- Die optionale Diagnose „Sonderfunktionen abfragen“ zeigt Anzahl und IDs der Funktionen sowie noch unbekannte IDs als Attribute an.
- Die README beschreibt Einrichtung, Standardbelegung, Sonderfunktionen und Befehlsfolgen für die Fernsteuerung.

### Hinweise zum Testen

Bereits gespeicherte Entitätseinstellungen bleiben beim Update erhalten. Bitte prüfe insbesondere den Wechsel zwischen Standby und Betrieb, die Quellenwahl und die Senderwahl. Gib bei Rückmeldungen Modell und Firmwareversion an.
