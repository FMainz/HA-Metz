# Versionsverlauf

## 0.2.0-alpha.8 – 22. Dezember 2026

- Die Integration liefert die Dashboard-Karte „Metz Fernbedienung“ mit und lädt sie automatisch. Der grafische Editor bietet Geräteauswahl und optionale Beschriftung.
- Die Karte zeigt Sender, Sendung und Quellen. Ziffern und Funktionstasten sind anfangs eingeklappt. Das Ein/Aus-Symbol zeigt den Betriebszustand farbig an.
- Bei neuen Geräten ist die Fernsteuerung standardmäßig aktiviert. Nach einem Update muss sie gegebenenfalls einmalig aktiviert werden.

## 0.2.0-alpha.7 – 21. Dezember 2026

- Die Navigation bleibt nach dem Ausschaltbefehl für den HDMI-CEC-Dialog verfügbar, solange der TV eingeschaltet bleibt.
- Die Tasten heißen jetzt „Exit – Menü verlassen“ und „EPG – Programmübersicht“.
- Die README beschreibt die Praxistests am Topas zu Fernbedienung, Wiedergabe, Aufnahmen und HDMI-CEC.

## 0.2.0-alpha.6 – 20. Dezember 2026

- Bild-in-Bild, Videotext, F1 bis F3, Home und Portal sind als eigene Tasten standardmäßig aktiviert.
- Beide EPG-Aktionen zeigen den Schalter „Nur Sender mit EPG-Daten“ direkt an. Er ist standardmäßig ausgeschaltet.

## 0.2.0-alpha.5 – 20. Dezember 2026

- Mehrfachabfragen im EPG liefern eine Zusammenfassung. „Nur Sender mit EPG-Daten“ blendet leere Ergebnisse und Fehler aus.
- Bei EPG-Fehlern erscheinen Sendername und Programmplatz, soweit bekannt.
- Die Aktion `metz.get_timers` liest Aufnahmetimer ohne Menüeinblendung aus. Der Zeitstatus bestätigt keine laufende Aufnahme.

## 0.2.0-alpha.4 – 20. Dezember 2026

- Beide EPG-Aktionen bieten einzelne, mehrere oder alle TV-Sender zur Auswahl an. Die Sender-ID bleibt für Skripte verfügbar.
- Die Senderliste wird auch bei HDMI geladen. Hinweise zur Senderauswahl erscheinen auf Deutsch und Englisch.
- Bei mehreren Sendern werden die Anfragen nacheinander ausgeführt.

## 0.2.0-alpha.3 – 20. Dezember 2026

- Die Aktionen `metz.epg_details` und `metz.epg_schedule` liefern Sendungsbeschreibungen und bis zu 24 Stunden Programm auf Anfrage.
- Der Media Player zeigt Programmplatz und Sendername des Hauptbilds sowie den laufenden Sendungstitel, soweit verfügbar. Die nächste Sendung ist über Attribute abrufbar.
- Der Programmspeicherplatz folgt dem Senderwechsel anhand der ersten belegten TV- oder Radioliste.
- Wiedergabe, Pause, Stopp, Aufnahme, Vorwärts und Rückwärts stehen als eigene Tasten bereit.
- Die vier Farbtasten sind bei einer Neueinrichtung aktiviert. Mit MAC-Adresse sind 45 Entitäten aktiviert und 20 deaktiviert.

Nach dem Update Home Assistant neu starten. Bereits deaktivierte Farbtasten bei Bedarf einzeln aktivieren.

## 0.1.0 – 19. Dezember 2026

Erste reguläre Veröffentlichung von HA-Metz für den Marketplace und HACS. Das Installationspaket heißt `ha-metz.zip`.

- „OLED-Klartextdisplay ein/aus“ bezeichnet die kleine Anzeige für Uhrzeit oder Sendernamen unter dem Bildschirm.
- Eigene Symbole unterscheiden die Tasten für den Fernseher und den Bildschirm sowie die Eingangsquelle und die AV-Anschlüsse.
- Die Standardbelegung der Beta 2 bleibt erhalten. Bei einer Neueinrichtung mit MAC-Adresse sind 35 Entitäten aktiviert und 24 deaktiviert. Das Demo-Menü ist standardmäßig deaktiviert.

Nach der Installation Home Assistant neu starten. Wer Beta 2 bereits eingerichtet hat, kann den bestehenden Eintrag weiterverwenden.

## 0.1.0-beta.2 – 19. Dezember 2026

### Neu in Home Assistant

- 22 neue Tasten für Medien, Aufnahmeplanung, TV und Radio, Untertitel, AV-Anschlüsse und weitere Gerätemenüs. Zehn davon sind standardmäßig aktiviert. Die README nennt die Belegung für jede Taste.
- „Statusanzeige ein/aus“ blendet die Anzeige am Gehäuse ein oder aus. Das Fernsehbild bleibt unverändert.
- Die Fernsteuerung unterstützt jetzt auch `f1`, `f2`, `f3`, `portal`, `help`, `pip`, `text`, `rewind`, `forward` und `record`.
- Die Diagnose unterscheidet bekannte Funktionen von unbekannten IDs. Unbekannte Funktionen bleiben gesperrt.

### Hinweise zum Testen

Die vier optionalen CEC-Tasten setzen ein eingeschaltetes HDMI-Gerät voraus. Beim getesteten Chromeplayer öffneten sich der Startbildschirm und die Schnelleinstellungen. Medien- und Kontextmenü zeigten keine sichtbare Wirkung.

Bitte prüfe nach dem Update die neuen Tasten sowie den Wechsel zwischen TV, Radio und HDMI. Gib bei Rückmeldungen Modell und Firmwareversion an. Referenzgerät ist der Metz Topas 65TY91 mit Firmware V2.33A.

### Nur in der Testkonsole

Die Konsole bietet jetzt einen Befehlsverlauf, Senderwahl per ID, Senderlistenexport, EPG- und Timerabfragen. Die experimentellen Lautstärkebefehle lieferten am Referenzgerät keine verwertbare Antwort.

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
