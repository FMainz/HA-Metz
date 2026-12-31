# Versionsverlauf

## 0.3.0-beta.3

- Hassfest-Konformität: Integration wird ausschließlich über Konfigurationseinträge eingerichtet; die optionalen HTTP- und Frontend-Abhängigkeiten sind im Manifest deklariert.

- Scrollposition auch bei verzögerten Dashboard-Layoutänderungen erhalten; bei Benutzereingaben wird die Sicherung sofort beendet. Identische Kartenkonfigurationen lösen keinen Neuaufbau aus.

- Timerzuordnung anhand der eindeutigen Sender-ID bzw. des Sendernamens. Der Topas kann für dieselbe Aufnahme eine andere Programmplatznummer melden als die Senderliste; doppelte Timer und fehlende Aufnahmemarkierungen werden damit vermieden. Mehrdeutige Zuordnungen werden nicht geraten.

- Timer-Prüfung: EPG-Abfragefenster um je eine Stunde erweitern, weil der Topas bei kurzen, exakt begrenzten Abfragen passende Sendungen auslassen kann. Die genaue Event-ID, Start- und Endzeit bleiben unverändert Voraussetzung für eine Aufnahme.

- Praxistest am Topas 65TY91 (V2.33A): Futurama-Aufnahme im Archiv bestätigt, vorhandene Timer korrekt markiert und gegen erneute Programmierung gesperrt; Scrollposition beim Anwählen und Scrollen bestätigt. 204 Python-Tests und beide Chromium-Kartentests erfolgreich; EPG-Scrolltests zuvor auch in Firefox bestanden.
- Experimenteller, ausschließlich lesender PVR-Archivzugriff im lokalen Konsolentool (Media Server muss aktiviert sein); noch nicht Teil der Home-Assistant-Integration.

## 0.3.0-beta.2

- Interne Neuordnung: Coordinator, Dienste und gemeinsame Konstanten aus der Integrationseinrichtung ausgegliedert; EPG-Aktionsfelder vereinheitlicht, Typannotationen und Modul-Logger ergänzt.
- IP- und MAC-Adresse desselben Fernsehers über „Neu konfigurieren“ ändern, ohne die Geräte- und Entitätskennungen zu ändern. Automatisiert getestet; Änderung der Adresse an einer laufenden HA-Installation noch zu prüfen.
- Abbruch und Entladen bei laufenden TV-Befehlen abgesichert: begonnene Schreibvorgänge werden nicht wiederholt, Status und Sperren werden zuverlässig bereinigt; automatische und manuelle EPG-Aktualisierungen bleiben getrennt.
- SOAP-Antworten und Eingaben robuster geprüft; beschädigte EPG-Cache-Einträge werden aussortiert, gültige Daten bleiben erhalten. Kanalnummern, Wiederholungen und Verzögerungen werden validiert. Bei unklarer Zuordnung eines bereits vorhandenen Timers wird keine mögliche Doppelaufnahme programmiert.
- Beide Karten schützen vor Aktionen bei fehlenden Entitäten oder unklarem TV-Zustand. Veraltete oder ungültige EPG-Auswahlen werden verworfen. Bestätigungen für Aufnahme und Einschalten erfolgen jetzt direkt in der EPG-Karte statt über Browser-Popups; separate Status- und Fehlermeldungen.
- EPG-Cache-Abrufe und das Öffnen/Schließen von Sendungsdetails bewahren die Scrollposition des Dashboards. Senderzeilen und Bedienelemente werden gezielt aktualisiert statt vollständig ersetzt. Ein Zahnrad kennzeichnet die Sender- und Vorschau-Einstellungen.
- Wake-on-LAN-Buttons bei fehlender MAC-Adresse gesperrt; kleinere Korrekturen an Parser, Beschriftungen und CSS.
- Praxistest am Topas 65TY91 (V2.33A): beide Karten, Scrollposition bei langen Senderlisten sowie Aufnahmeprogrammierung mit vorübergehendem Einschalten und automatischer Rückkehr in Standby bestätigt. 191 Python-Tests und EPG-Browsertests in Firefox und Chromium bestanden. Andere Geräte und Wake-on-WLAN bleiben Gegenstand des Beta-Tests.

## 0.3.0-beta.1

- Erste öffentliche Testversion der EPG-Programmübersicht mit frei wählbaren Sendern, persistentem Cache, Zeitnavigation, Jetzt-Linie und direktem Senderwechsel.
- Aufnahmen direkt aus der Programmübersicht anlegen, am TV bestätigen und kennzeichnen; bei Bedarf den TV vorübergehend wecken.
- Topas 65TY91, V2.33A: EPG-Abruf, Senderwahl, Wake-on-LAN, Timerprogrammierung und abgeschlossene Aufnahme aus Standby live bestätigt.
- Bei laufenden oder in den nächsten 30 Minuten geplanten Aufnahmen bleibt die vorsichtige Standby-Schutzregel bestehen. Automatische Rückkehr bei weiter entfernten Timern und Löschen über die HA-Aktion noch live zu prüfen.
- Dokumentation für Beta-Tester aktualisiert. Andere Modelle und Wake-on-WLAN noch nicht verifiziert.
- Präziser Hinweis zur Aktualisierungszeit bei vielen Sendern.

## 0.3.0-alpha.10

- Bestätigte Aufnahmetimer in der Programmübersicht mit rotem Punkt und gesperrtem Aufnahmebutton markieren. Timerliste bei erreichbarem TV lesend abgleichen und zuletzt bestätigte Daten im Standby erhalten.

## 0.3.0-alpha.9

- Aufnahmetimer auch aus Standby: TV nur nach Bestätigung wecken, EPG-Sendung und Timerliste überprüfen und sofern sicher wieder in Standby versetzen. Bereits eingeschaltete TV bleiben an.

## 0.3.0-alpha.8

- Keine feste Senderanzahl mehr; sechs Sender nur als Startvorschlag. Auswahl frei anhand der tatsächlichen Senderliste, mit „Alle auswählen“ und „Auswahl leeren“.
- Fortschrittsanzeige und gebündelte Speicheraktualisierungen bei großen Senderlisten.

## 0.3.0-alpha.7

- Zeitfenster beginnt 15–30 Minuten vor jetzt; gestrichelte Jetzt-Linie markiert die aktuelle Uhrzeit.
- Kürzlich abgelaufene, zuvor gespeicherte Sendungen bis 30 Minuten nach Ende grau sichtbar; keine historische Abfrage.

## 0.3.0-alpha.6

- Sehr schmale EPG-Sendungskacheln bleiben innerhalb ihres Zeitfensters und lassen sich für Details öffnen. Play steht dort im Infobereich zur Verfügung.
- Konsolentool zeigt bei status die SOAP-Rohantwort mit Zeitstempel.

## 0.3.0-alpha.5

- Zeitfenster weiterhin drei Stunden, Pfeilnavigation mit 30 Minuten Überlappung.
- Rückwärtsnavigation endet beim aktuellen halbstündigen Zeitraster; keine EPG-Historie.

## 0.3.0-alpha.4

- Aktuell am TV laufendes Programm in der EPG-Karte grün hinterlegt.
- Play-Symbol für den bereits gewählten Sender entfällt; im Infobereich steht „Läuft bereits“.
- Die Markierung folgt der bestätigten Sender-ID, auch nach Senderwechsel über eine andere Bedienung.

## 0.3.0-alpha.3

- Play-Button bei laufenden Sendungen: TV bei Bedarf einschalten, TV-Eingang und Sender-ID wählen und jeweils Statusantwort abwarten.
- Keine automatische Standby-Rückkehr beim Ansehen; andere Bedienbefehle brechen die wartende Senderwahl ab.
- Manuelle Aktualisierung während der TV-Startphase gesperrt; deutsche EPG-Fehlermeldungen.

## 0.3.0-alpha.2

- Erstaktualisierung ohne vorherige Senderauswahl möglich: bei Bedarf den TV vorübergehend wecken, die ersten sechs TV-Sender laden und Auswahl speichern.
- Die eingelesene TV-Senderliste wird mit dem EPG-Cache dauerhaft gespeichert.

## 0.3.0-alpha.1

- Neue Dashboard-Karte „Metz Programmübersicht“ mit Zeitachse, Tagesnavigation und Sendungsdetails direkt unter dem ausgewählten Sender.
- Dauerhafter EPG-Speicher pro TV für bis zu zwölf ausgewählte Sender und ein gewünschtes Zeitfenster von 1–7 Tagen (Standard 3).
- Automatische Abfrage bei erreichbarem TV, auch im natürlichen EPG-Standby; bereits gespeicherte Sendungen bleiben bei ausgeschaltetem Fernseher und nach HA-Neustart verfügbar.
- Manuelle Aktualisierung kann nach ausdrücklicher Bestätigung einen zuvor ausgeschalteten TV vorübergehend wecken; Standby-Rückkehr nur unter sicheren Bedingungen. Bereits erreichbare Geräte werden nicht ausgeschaltet.
- Aufnahme über die EPG-Karte und neue HA-Aktionen zum Anlegen sowie Löschen zukünftiger Timer. Bestätigung über die Timerliste, keine automatischen Wiederholungen.
- Native Timerbefehle und mehrtägiger EPG-Abruf im EPG-Standby am Topas 65TY91 geprüft; HA-Live-Test und Benachrichtigungsfunktion stehen noch aus.

## 0.2.0

- Fernbedienungskarte mit synchronisierter Tastensperre integriert.
- Senderanzeige, EPG-Abfragen und Aufnahmetimer ergänzt.
- Kontrast von „Tasten freigeben“ im hellen Theme korrigiert.
- **Update von 0.1.0** – TV über `media_player.turn_on` und `media_player.turn_off` schalten.
  `remote.turn_on` und `remote.turn_off` steuern die Tastensperre.

## 0.2.0-beta.1

- **Umstellung** – `remote.turn_on` und `remote.turn_off` steuern jetzt die Tastensperre.
- TV ein-/ausschalten über `media_player.turn_on` und `media_player.turn_off`.
- Tastensperre auf allen Karten synchronisiert. `remote.send_command` bleibt nutzbar.
- Symbole für Zurück und Stumm vereinheitlicht. Tooltips ergänzt.
- README um Karteneinrichtung und Update-Hinweise ergänzt.
- [Handbuch](HANDBUCH.md) mit Entitäten und Automatisierungsbeispielen ergänzt.

## 0.2.0-alpha.8

- Dashboard-Karte „Metz Fernbedienung“ integriert. Automatisches Laden.
- Layout der Fernbedienung von ChatGPT erstellt.
- Grafischer Editor für Geräteauswahl und Kartentitel.
- Sender, Sendung, Quellenwahl und farbige Betriebsanzeige.
- Ziffern und Funktionstasten standardmäßig eingeklappt.
- Fernsteuerung bei Neueinrichtung aktiv. Nach Updates ggf. manuell aktivieren.

## 0.2.0-alpha.7

- Navigation im HDMI-CEC-Dialog nach Ausschaltbefehl möglich.
- Tasten umbenannt in „Exit – Menü verlassen“ und „EPG – Programmübersicht“.

## 0.2.0-alpha.6

- PiP, Videotext, F1–F3, Home und Portal standardmäßig aktiviert.
- „Nur Sender mit EPG-Daten“ in beiden EPG-Aktionen sichtbar, standardmäßig aus.

## 0.2.0-alpha.5

- Zusammenfassung für EPG-Mehrfachabfragen ergänzt.
- EPG-Filter blendet leere Ergebnisse und Fehler aus.
- EPG-Fehler mit Sendername und Programmplatz, sofern bekannt.
- `metz.get_timers` liest Aufnahmetimer ohne TV-Menü aus.
- Timerstatus allein bestätigt keine laufende Aufnahme.

## 0.2.0-alpha.4

- EPG-Abfragen für einzelne, mehrere oder alle Sender. Sender-ID für Skripte.
- Senderliste auch bei HDMI verfügbar.
- Mehrfachabfragen auf sequenzielle Verarbeitung umgestellt.

## 0.2.0-alpha.3

- `metz.epg_details` für Sendungsbeschreibungen ergänzt.
- `metz.epg_schedule` für bis zu 24 Stunden Programm ergänzt.
- Media Player zeigt Programmplatz, Sender und laufende Sendung des Hauptbilds.
- Nächste Sendung als Attribut verfügbar.
- Programmplatz folgt der ersten belegten TV- oder Radioliste.
- Tasten für Wiedergabe, Pause, Stopp, Aufnahme und Spulen ergänzt.
- Farbtasten bei Neueinrichtung aktiv. Mit MAC-Adresse 45 Entitäten aktiv, 20 inaktiv.

## 0.1.0

- Erste stabile Version für Marketplace und HACS.
- Eigene Symbole für TV, Bildschirm, Eingangsquelle und AV-Anschlüsse.
- Belegung aus Beta 2 übernommen. Mit MAC-Adresse 35 Entitäten aktiv, 24 inaktiv.

## 0.1.0-beta.2

### Home Assistant

- 22 Tasten für Medien, Timer, TV/Radio, Untertitel, AV und Menüs ergänzt.
- Davon 10 standardmäßig aktiviert.
- Statusanzeige am Gehäuse unabhängig vom TV-Bild schaltbar.
- Neue Befehle für `remote.send_command`
  - `f1`, `f2`, `f3`, `portal`, `help`, `pip`, `text`
  - `rewind`, `forward`, `record`
- Diagnose kennzeichnet unbekannte Funktions-IDs. Aufruf bleibt gesperrt.

### Testkonsole

- Befehlsverlauf, Senderwahl per ID und Senderlistenexport ergänzt.
- EPG- und Timerabfragen ergänzt.
- Keine verwertbare Lautstärkerückmeldung am Referenzgerät.

## 0.1.0-beta.1

- Erste Beta für Home Assistant. Getestet am Metz Topas 65TY91 mit Firmware V2.33A.
- Mute-Taste zeigt den zuletzt ermittelten Zustand. Änderungen am TV können abweichen.
- Farbtasten, Demo- und Lautsprechermenü optional verfügbar.
- Separate Tasten für Bildschirm ein/aus ergänzt.
- Separate TV-Ein-/Aus-Tasten bei hinterlegter MAC-Adresse verfügbar.
- Diagnose „Sonderfunktionen abfragen“ zeigt Anzahl, IDs und unbekannte IDs.
- README um Einrichtung, Standardbelegung, Sonderfunktionen und Befehlsfolgen ergänzt.
