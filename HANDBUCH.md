# HA-Metz – Handbuch

HA-Metz ist eine benutzerdefinierte Integration zur lokalen Steuerung von Metz-Classic-Fernsehern über Home Assistant. Als Protokollreferenz diente [metz-desktop-remote](https://github.com/solaris256/metz-desktop-remote/blob/main/metz_api.py). Die Integration wurde mit einem Metz Topas 65TY91 mit der Firmware V2.33A getestet.

Über den Media Player kannst du den Fernseher ein- und ausschalten, die Eingangsquelle auswählen, die Lautstärke verändern, den Ton stummschalten und zwischen den Sendern wechseln.

Zum Einschalten über Wake-on-LAN muss die MAC-Adresse des LAN-Anschlusses hinterlegt sein.

*Nerdwissen: Wake-on-LAN funktioniert nur, wenn UDP-Broadcasts auf Port 9 den Fernseher erreichen.*

## Metz Fernbedienung im Dashboard

> [!IMPORTANT]
> **Fernsteuerung für die Karte aktivieren**
>
> Bei neu eingerichteten Fernsehern ist die Entität **Fernsteuerung** ab Alpha 8 standardmäßig aktiv. Ist bei eingeschaltetem Fernseher der Schiebeschalter „Tasten freigeben“ ausgegraut, öffne **Einstellungen → Geräte & Dienste → Entitäten** und suche nach „Fernsteuerung“. Aktiviere die Entität deines Metz-Fernsehers in den Entitätseinstellungen und lade das Dashboard neu.
>
> Der Schalter **Fernsteuerung** und **Tasten freigeben** auf der Karte steuern dieselbe Tastensperre. Auch bei ausgeschaltetem Schalter können Automatisierungen weiterhin über `remote.send_command` Tasten senden.

Ab 0.2.0-alpha.8 gehört die Karte zur Integration. Nach dem Neustart von Home Assistant das Dashboard neu laden und über **Dashboard bearbeiten → Karte hinzufügen → Metz Fernbedienung** den Fernseher auswählen. Bei einem einzelnen Metz-Gerät ist es bereits ausgewählt. Ohne eigene Beschriftung erscheint „Metz Classic“. Das Ein/Aus-Symbol ist grün im Betrieb, rot im Standby und grau bei unbekanntem Status.

Wer die frühere Vorschau manuell als Dashboard-Ressource installiert hat, sollte den alten Ressourceneintrag entfernen und den Browser neu laden. [Weitere Hinweise und YAML](card/README.md)

## Entitäten

Zusätzlich zum Media Player stehen folgende Entitäten zur Verfügung:

| Entität | Funktion | Standard |
| --- | --- | --- |
| Aufnahme | Öffnet den Aufnahmedialog oder die Verwaltung laufender Aufnahmen. | Aktiviert |
| Aufnahme-Archiv | Öffnet das Archiv der gespeicherten Aufnahmen. | Aktiviert |
| Aufnahmetimer | Öffnet die Aufnahmeplanung. | Aktiviert |
| Ausschalten | Sendet den Ausschaltbefehl. Bei HDMI-CEC kann eine Auswahl erscheinen. | Ohne MAC-Adresse aktiviert, sonst deaktiviert |
| Automatische Ausschaltzeit | Öffnet die Einstellungen für Ausschaltzeit und Wiederholung. | Deaktiviert |
| Automatische Einschaltzeit | Öffnet die Einstellungen für Einschaltzeit und Wiederholung. | Deaktiviert |
| AV-Anschlüsse | Öffnet die Auswahl der HDMI- und Cinch-Anschlüsse. | Aktiviert |
| Bedienungsanleitung | Öffnet die Anleitung wie die Taste `help`. Zurück oder Exit schließt sie auch auf Unterseiten. | Aktiviert |
| Bild-in-Bild (PiP) | Wechselt zwischen kleinem Zweitbild, zwei Bildern nebeneinander und Einzelbild. | Aktiviert |
| Bildeinstellungen | Öffnet das Menü für Helligkeit, Bildprofil und weitere Bildeinstellungen. | Aktiviert |
| Bildformat | Öffnet die Auswahl für das Bildformat, etwa Automatik, Vollbild oder 4:3. | Aktiviert |
| Bildschirm aus | Schaltet nur das Bild aus. Der Ton läuft weiter. | Deaktiviert |
| Bildschirm ein | Aktiviert das Bild mit der Exit-Taste. Diese kann auch ein geöffnetes Menü schließen. | Deaktiviert |
| Bildschirm ein/aus | Schaltet das Bild aus und wieder ein. Der Ton läuft weiter. | Aktiviert |
| CEC-Einstellungen | Öffnet bei Google TV die Schnelleinstellungen. | Deaktiviert |
| CEC-Gerätemenü | Ruft das Gerätemenü auf, bei Google TV den Startbildschirm. | Deaktiviert |
| CEC-Kontextmenü | Fordert das Kontextmenü an. Bei Google TV war keine Wirkung sichtbar. | Deaktiviert |
| CEC-Medienmenü | Fordert das Medienmenü an. Bei Google TV war keine Wirkung sichtbar. | Deaktiviert |
| Dateimanager | Öffnet den Dateimanager zum Kopieren, Verschieben oder Löschen von Dateien. | Deaktiviert |
| Demo-Menü | Öffnet die Auswahl „Ja“ oder „Nein“ für den Demomodus. | Deaktiviert |
| DVB-Radio | Schaltet auf DVB-Radio um. Beim Topas wird das Bild nach einigen Sekunden dunkel. | Aktiviert |
| Eingangsquelle | Zeigt die aktive Quelle an und wechselt zwischen Metz-TV und den verfügbaren externen Eingängen. | Aktiviert |
| Einschalten | Schaltet den Fernseher per Wake-on-LAN ein. Nur mit hinterlegter LAN-MAC-Adresse verfügbar. | Deaktiviert |
| Equalizer | Öffnet den Equalizer zur Einstellung der einzelnen Frequenzbänder. | Aktiviert |
| Exit – Menü verlassen | Schließt das Menü. | Aktiviert |
| EPG – Programmübersicht | Öffnet die elektronische Programmzeitschrift auf dem Fernseher. | Aktiviert |
| F1 | Ruft die am Fernseher für F1 hinterlegte Funktion auf. | Aktiviert |
| F2 | Ruft die am Fernseher für F2 hinterlegte Funktion auf. | Aktiviert |
| F3 | Ruft die am Fernseher für F3 hinterlegte Funktion auf. | Aktiviert |
| Farbtaste Blau | Ruft die im aktuellen Menü blau markierte Funktion auf. | Aktiviert |
| Farbtaste Gelb | Ruft die im aktuellen Menü gelb markierte Funktion auf. | Aktiviert |
| Farbtaste Grün | Ruft die im aktuellen Menü grün markierte Funktion auf. | Aktiviert |
| Farbtaste Rot | Ruft die im aktuellen Menü rot markierte Funktion auf. | Aktiviert |
| Fernseher ein/aus | Schaltet den Fernseher ein oder ruft die Abschaltung auf. Bei HDMI-CEC kann eine Auswahl erscheinen. Nur mit hinterlegter LAN-MAC-Adresse verfügbar. | Aktiviert |
| Fernsteuerung | Sendet Tasten für die Dashboard-Karte, Automatisierungen und Skripte. | Aktiviert |
| Home | Öffnet und schließt die Funktionsübersicht. | Aktiviert |
| Internetradio | Öffnet die Senderauswahl des Internetradios. | Aktiviert |
| Kindersicherung | Öffnet das Menü der Kindersicherung. | Deaktiviert |
| Lauter | Erhöht die Lautstärke um eine Stufe. | Aktiviert |
| Lautsprechermenü | Öffnet die Auswahl „Ein“ oder „Aus“ für die Lautsprecher. | Deaktiviert |
| Leiser | Verringert die Lautstärke um eine Stufe. | Aktiviert |
| Mediaplayer – Alle Medien | Zeigt alle Medientypen an. | Aktiviert |
| Mediaplayer – Fotos | Öffnet die Fotoübersicht. | Deaktiviert |
| Mediaplayer – Musik | Öffnet die Musikliste. | Deaktiviert |
| Mediaplayer – Videos | Öffnet die Videoliste. | Deaktiviert |
| Menü | Öffnet das Fernsehmenü. | Aktiviert |
| Mute | Schaltet den Ton stumm oder wieder ein. | Aktiviert |
| Nach links | Bewegt die Auswahl nach links. | Aktiviert |
| Nach oben | Bewegt die Auswahl nach oben. | Aktiviert |
| Nach rechts | Bewegt die Auswahl nach rechts. | Aktiviert |
| Nach unten | Bewegt die Auswahl nach unten. | Aktiviert |
| Nächster Sender | Wechselt bei „Metz-TV“ zum nächsten Sender. | Aktiviert |
| OK | Bestätigt die aktuelle Auswahl. | Aktiviert |
| OLED-Klartextdisplay ein/aus | Schaltet die kleine OLED-Anzeige für Uhrzeit oder Sendernamen unterhalb des Bildschirms ein oder aus. Das Fernsehbild bleibt unverändert. | Aktiviert |
| Pause | Pausiert die Archivwiedergabe oder setzt sie fort. | Aktiviert |
| Portal | Öffnet das Internetportal. Erneutes Drücken lädt es neu. Exit führt zum TV-Bild zurück. | Aktiviert |
| Programmspeicherplatz | Zeigt den ermittelten Programmplatz und wählt bei „Metz-TV“ einen Sender über seine Nummer (1–9999). | Aktiviert |
| Rückwärts | Springt im Archiv zurück, zuerst 5 Sekunden, bei direkter Wiederholung jeweils 1 Minute. | Aktiviert |
| Sleep-Timer | Öffnet das Menü für die automatische Abschaltung. | Aktiviert |
| Sonderfunktionen abfragen | Zeigt unter „Diagnose“ die Anzahl und IDs der unterstützten Funktionen als Attribute an. | Deaktiviert |
| Status aktualisieren | Fragt den Betriebszustand, die verfügbaren Eingänge und die aktive Quelle erneut ab. | Aktiviert |
| Stopp | Beendet die Archivwiedergabe und kehrt ins Archiv zurück. Bei laufender Aufnahme öffnet sich das Auswahlmenü. | Aktiviert |
| Toneinstellungen | Öffnet das Menü für Sprachverständlichkeit, Tonmodus, Tonspur und weitere Toneinstellungen. | Aktiviert |
| TV-Betrieb | Wechselt zurück zum zuletzt gesehenen TV-Sender. | Aktiviert |
| Untertitel | Öffnet kurz die Auswahl für Sprache oder „Aus“. | Aktiviert |
| USB-Gerät abmelden | Öffnet den Abmeldedialog. Ohne USB-Gerät lässt sich der Hinweis mit OK oder Exit schließen. | Deaktiviert |
| Videotext | Schaltet den Videotext ein oder aus. | Aktiviert |
| Vorheriger Sender | Wechselt bei „Metz-TV“ zum vorherigen Sender. | Aktiviert |
| Vorwärts | Springt im Archiv vorwärts, zuerst 5 Sekunden, bei direkter Wiederholung jeweils 1 Minute. | Aktiviert |
| Wiedergabe | Startet oder setzt die Wiedergabe fort. Bei gespeicherter Position kann der Fernseher nach dem Startpunkt fragen. | Aktiviert |
| Zurück | Geht im Menü eine Ebene zurück. | Aktiviert |

Die Spalte „Standard“ gilt bei der ersten Einrichtung. Bereits gespeicherte Einstellungen bleiben bei einem Update erhalten. Um eine optionale Entität zu aktivieren, öffne **Einstellungen → Geräte & Dienste → Entitäten**, filtere nach deaktivierten Entitäten und wähle die gewünschte Entität deines Fernsehers aus. Aktiviere sie in den Entitätseinstellungen.

## Installation über den Home Assistant Marketplace

[![HA-Metz im Marketplace oder HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=FMainz&repository=HA-Metz&category=integration)

1. Öffne den Link und wähle deine Home-Assistant-Instanz. Ab Home Assistant 2026.11 öffnet sich der Marketplace, bei älteren Versionen das installierte HACS.
2. Verbinde bei Bedarf GitHub und bestätige das Hinzufügen von `FMainz/HA-Metz` als Integration. Alternativ kannst du im Marketplace die Option „Über Link hinzufügen“ auswählen und die Adresse https://github.com/FMainz/HA-Metz eingeben.
3. Installiere HA-Metz und starte Home Assistant neu.
4. Schalte den Fernseher ein und wähle unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** den Eintrag **Metz Classic**. Gib die IPv4-Adresse und für Wake-on-LAN die MAC-Adresse des LAN-Anschlusses ein.
> [!Note]
> Die MAC-Adresse findest du unter **TV-Menü → Netzwerk → Verbindung → Netzwerkparameter**.
>
> Zum Einschalten über Home Assistant muss Wake-on-LAN am Fernseher aktiviert sein. Die Einstellung findest du unter **Home → Menü → Netzwerk → Lokale Geräte → Wake On LAN Geräte**.

> [!TIP]
> Wenn nach einem Update und dem Neustart von Home Assistant noch alte Symbole oder Beschriftungen erscheinen, lade die Seite in Firefox mit **Strg + Umschalt + R** neu.

## Manuelle Installation (Alternative)

Entpacke alternativ zur Installation über den Marketplace die Datei `ha-metz.zip` aus dem gewünschten [Release](https://github.com/FMainz/HA-Metz/releases) direkt nach `/config/custom_components/metz/`. Bei Verwendung des Quellcodes gilt folgende Anleitung.

Kopiere den vollständigen Ordner `custom_components/metz` einschließlich aller Unterordner nach `/config/custom_components/metz`. Starte Home Assistant anschließend neu und suche unter Einstellungen → Geräte & Dienste → Integration hinzufügen nach Metz Classic.

Verwende möglichst eine feste IPv4-Adresse oder eine DHCP-Reservierung.

### IP- oder MAC-Adresse ändern (ab v0.3.0-beta.2)

Wenn sich die Adresse desselben Fernsehers ändert, kannst du in **Einstellungen → Geräte & Dienste → Metz Classic** das Menü des vorhandenen Konfigurationseintrags öffnen und **Neu konfigurieren** wählen. Schalte den Fernseher ein und gib die neue IPv4-Adresse ein; die MAC-Adresse lässt sich ebenfalls ändern oder entfernen. Nach erfolgreicher Verbindungsprüfung wird der vorhandene Eintrag neu geladen, ohne seine Geräte- und Entitätskennungen zu ändern. Automatisierungen, Dashboard-Verknüpfungen und individuelle Entitätsnamen bleiben erhalten.

Die Funktion ist für denselben Fernseher gedacht, nicht zum Austausch gegen ein anderes Gerät. Die Rekonfiguration ist automatisiert getestet; ein Praxistest mit geänderter Adresse steht noch aus. Die lokale Metz-Schnittstelle benötigt keine Zugangsdaten, daher gibt es keinen erneuten Anmeldevorgang (Reauthentifizierung). Erstelle vor einem Wechsel auf eine ältere HA-Metz-Version eine Sicherung: Frühere Versionen verwenden die aktuelle IP wieder als Entitätskennung und können nach einer Adressänderung neue Entitäten anlegen.

## Direkte Bedienung

### HDMI-CEC und Ausschalten

Bei aktivem HDMI-Gerät kann „Fernseher ein/aus“ einen Auswahldialog öffnen. Mit den Pfeiltasten „Nur CEC-Gerät abschalten“ wählen und mit OK bestätigen. Im Test mit dem Konsolentool ging das HDMI-Gerät in den Standby und der Topas kehrte zum vorherigen TV-Programm zurück. HA-Metz prüft nach dem Ausschaltbefehl kurzzeitig im Sekundentakt den Betriebszustand. Die Navigation bleibt bei eingeschaltetem TV verfügbar.

Automatischer Start vom HDMI-Gerät bei entsprechender Quellenauswahl, funktioniert (noch) nicht.

### Senderwahl

Die Auswahlliste „Eingangsquelle“ und der Media Player zeigen die aktuell ausgewählte Eingangsquelle an.

Für den Senderwechsel über den internen Tuner muss vorher „Metz-TV“ als Eingangsquelle ausgewählt sein.

## Sender und Programmvorschau

Bei „Metz-TV“ zeigt der Media Player den Sender des Hauptbilds und, soweit verfügbar, den Titel der laufenden Sendung. Ohne Programminformationen dient der Sendername als Titel. Bei externen Eingängen und im Standby entfallen diese Angaben.

Die Integration liest die Senderliste direkt vom Fernseher und hält sie für eine Stunde im Arbeitsspeicher. Ein manueller Export ist nicht erforderlich. Der Programmplatz bezieht sich auf die erste belegte TV- bzw. Radioliste. Bei Favoritenlisten kann die Nummer abweichen. Fehlt die Zuordnung, bleibt das Eingabefeld leer. Die Senderwahl über Ziffern bleibt möglich.

Nach dem Umschalten kann es etwa 15 Sekunden dauern, bis die Anzeige folgt. Die EPG-Daten werden beim Senderwechsel, zum errechneten Sendungsende und ansonsten etwa einmal pro Minute abgefragt. Für erkannte Radiosender entfällt die EPG-Abfrage.

Unter **Entwicklerwerkzeuge → Zustände** findest du beim Media Player je nach Verfügbarkeit folgende Attribute für Automationen.

| Attribut | Bedeutung |
| --- | --- |
| `media_content_type`, `media_channel` | Bei Senderempfang `channel` und die Senderanzeige mit Programmplatz, z. B. „4 · kabel eins“ |
| `station_id`, `station_name` | Interne Sender-ID und Sendername |
| `station_list`, `channel_number` | Referenzliste und Programmplatz |
| `media_title`, `programme_start`, `programme_minutes` | Titel, Beginn in UTC und Dauer in Minuten |
| `next_title`, `next_start_estimated`, `next_minutes` | Folgesendung, geschätzter Beginn in UTC und Dauer in Minuten |

### EPG auf Anfrage

Wähle unter **Entwicklerwerkzeuge → Aktionen** den Metz Media Player als Ziel. Beide Aktionen lesen nur Daten vom eingeschalteten Fernseher. Sie öffnen kein Menü. Im Feld **TV-Sender** lassen sich ein oder mehrere Sender nach Namen auswählen. **Alle TV-Sender** hat Vorrang und umfasst alle eindeutigen TV-Sender der eingelesenen Listen. Die Senderliste wird auch bei HDMI geladen. Falls die Auswahl nach dem Start noch leer ist, lade die HA-Seite nach dem Einlesen neu.

Alternativ kannst du die interne `station_id` eingeben. Verwende nur eines der beiden Felder. Ohne Auswahl gilt im TV-Betrieb der Sender des Hauptbilds. Bei HDMI ist eine Auswahl oder ID erforderlich.

Bei Einzelauswahl bleibt das bisherige Antwortformat erhalten. Mehrfachauswahl und „Alle“ liefern pro Gerät eine Liste `stations` mit Ergebnissen oder Fehlern je Sender und die Anzahl `remaining` der nicht abgefragten Sender. Die Abfragen laufen nacheinander. Bei vielen Sendern kann die Antwort groß werden und lange dauern. Teste zunächst mit wenigen Sendern und einem kurzen Zeitraum.

- `metz.epg_details` liefert `current` und `next` mit Titel, Dauer in Minuten, Kurztext und Langtext. Der nächste Beginn ist eine Schätzung.
- `metz.epg_schedule` liefert `events` für 1 bis 24 Stunden ab jetzt (Standard 6). Die laufende Sendung behält ihre ursprüngliche Startzeit.

Beispiel für ein Skript. Ersetze die Entitäts-ID und Sender-ID durch deine Werte.

```yaml
sequence:
  - action: metz.epg_schedule
    target:
      entity_id: media_player.metz_topas
    data:
      station_id: 61
      hours: 12
    response_variable: epg
```

Die Antwort ist nach Entitäts-ID gegliedert. Eine Sendung enthält `event_id`, `start`, `end`, `title`, `short` und `long`. Zeitangaben sind in UTC. Bei fehlenden EPG-Daten kann der Fernseher die Anfrage ablehnen.

**Nur Sender mit EPG-Daten** (`only_with_data: true`) blendet bei Mehrfachauswahl und „Alle“ Fehler und leere Einträge aus. Die Anzahl der Abfragen bleibt gleich. Die Zusammenfassung `summary` enthält `requested` (angefordert), `with_data` (mit Programmdaten), `empty` (erfolgreich, aber leer) und `failed` (fehlgeschlagen). Zusammen mit `remaining` ergeben die letzten drei Werte die angeforderte Anzahl. Bei Fehlern bleiben Sendername und Programmplatz sichtbar, soweit bekannt. Der TV-Status `01 ff` zählt beim EPG als Fehler, da seine Ursache unklar ist.

### Metz Programmübersicht (EPG-Karte, Beta)

Die zusätzliche Dashboard-Karte **Metz Programmübersicht** wird wie
die Fernbedienung automatisch als Karte angeboten. In der Karte unter
**Aktualisieren** lädt bei der ersten Verwendung auch ohne vorherige
Senderauswahl die Senderliste und die ersten bis zu sechs TV-Sender.
Unter **⚙ Sender** die Anzahl der ersten Sender direkt auswählen oder
individuell per Checkbox zusammenstellen (keine feste Anzahlbegrenzung), Vorschauzeitraum
(1–7 Tage, Standard 3) einstellen und Auswahl speichern. Die Senderliste,
die Einstellung und die
letzten Programmdaten werden pro Fernseher in Home Assistant dauerhaft
gespeichert, nicht im Browser. Mehrere Karten desselben TV nutzen diese
gemeinsame Senderauswahl.

Bei erreichbarem TV werden die gewählten Sender im Hintergrund
nacheinander abgefragt (beim Einschalten bzw. neu erkannten EPG-Standby und
ungefähr stündlich nach Abschluss des vorherigen Abrufs). Die Karte zeigt bei längeren Aktualisierungen den Fortschritt an. Automatische Aktualisierungen wecken den TV nicht
und schalten keinen Sender um. Der Topas 65TY91 meldete am 29.12.2026
während seiner eigenen EPG-Aktualisierung trotz ausgeschaltetem Bildschirm
`PowerState=0` und `ActiveDevice=0`. Der native EPG-Abruf funktionierte
in diesem Zustand. Ein 72-Stunden-Abruf für Das Erste HD lieferte 78
Sendungen und rund 71 Stunden tatsächliche Vorschau, bis 01.01.2027
19:00 Uhr (Ortszeit). Keine Power- oder Senderbefehle waren erforderlich.
Die verfügbare Reichweite ist geräte- und senderabhängig.

Bestätigungen für Aufnahmen oder das Einschalten aus Standby erscheinen ab Beta.2 direkt in der EPG-Karte. Mit **Abbrechen** wird kein TV-Befehl ausgelöst. Ändert sich der TV-Zustand oder die ausgewählte Sendung während der Bestätigung, muss die Aktion erneut ausgewählt werden.

**Aktualisieren** prüft vorher den TV-Zustand erneut. War der TV bereits
erreichbar (auch während seiner eigenen EPG-Aktualisierung), bleibt sein
Zustand unverändert. Bei einem zuvor nicht erreichbaren, als Standby
erkannten TV wird nach ausdrücklicher Bestätigung und mit konfigurierter
MAC-Adresse vorübergehend Wake-on-LAN ausgelöst. Nach Ende der Abfrage
wird nur dann die Standby-Rückkehr versucht, wenn kein HA-Bedienbefehl
erfolgte, der TV unverändert auf demselben internen TV-Sender steht und
keine laufende oder in den nächsten 30 Minuten anstehende Aufnahme aus der Timerliste
erkennbar ist. Bei HDMI/CEC, unklarer Rückmeldung oder Benutzereingriff
bleibt der TV an; auf der Karte erscheint ein Hinweis. **TV anlassen**
hebt die automatische Standby-Rückkehr auf, solange noch kein
Ausschaltbefehl gesendet wurde. Physische Bedienung am gleichen Sender ist
über die Schnittstelle nicht zuverlässig feststellbar. Der automatische
Power-Zyklus zur manuellen EPG-Aktualisierung wurde am Topas mit Home Assistant erfolgreich ausprobiert.

Bei ausgeschaltetem Fernseher bleiben die vorhandenen, noch zukünftigen
Programmdaten sowie kürzlich abgelaufene Sendungen auch nach einem HA-Neustart nutzbar. Die Karte kennzeichnet
ältere Daten und zeigt je Sender das Ende des tatsächlich vorhandenen
Programms. Fehler oder leere Antworten löschen keine noch gültigen
Daten aus dem letzten erfolgreichen Abruf. Wenn die Daten abgelaufen
sind, bleibt das Zeitfenster leer statt fiktiver Sendungen.

Mit den Pfeilen und Tagesbuttons durch die Zeitachse navigieren. Die drei
Stunden breite Ansicht verschiebt sich je Pfeilklick um zweieinhalb Stunden,
dadurch bleiben 30 Minuten sichtbar. Rückwärts endet die Navigation 15–30 Minuten vor der aktuellen Uhrzeit.
Eine gestrichelte Jetzt-Linie durch alle Sender markiert die aktuelle Zeit.
Kürzlich beendete Sendungen bleiben, sofern bereits im Cache vorhanden, bis
30 Minuten nach ihrem Ende in Grau sichtbar. Es werden keine historischen
Sendungen nachträglich abgerufen. Eine
Sendung anklicken: Kurz-/Langbeschreibung und Sendezeit erscheinen
direkt unter der ausgewählten Senderzeile, nicht am Ende der Liste. Die Scrollposition bleibt dabei erhalten. Mit **Aufnehmen** und Bestätigung wird
ein zukünftiger Aufnahmetimer auf dem Gerät angelegt. Ist der TV im Standby,
wird er nach Bestätigung vorübergehend geweckt und danach nur unter
sicheren Bedingungen wieder ausgeschaltet. Bereits erreichbare TV bleiben
an. Auch ältere EPG-Daten werden vor der Programmierung anhand der Sendungs-ID
und Sendezeiten am TV überprüft.
Die Dauer wird nötigenfalls auf volle Minuten aufgerundet. Bestätigte
Aufnahmen werden mit rotem Punkt und deaktiviertem Button „Aufnahme programmiert“
markiert. Bei erreichbarem TV wird die Timerliste regelmäßig ausgelesen;
im Standby bleiben zuletzt bestätigte Daten sichtbar. Eine extern geänderte
Timerliste wird erst bei erneuter Erreichbarkeit erkannt.
Aktuell laufende Sendungen haben zusätzlich **▶ Jetzt ansehen**. Bei
sehr schmalen Sendungskacheln erscheint Play nur im Infobereich, damit
die Kachel anklickbar bleibt und benachbarte Sendungen nicht überdeckt.
Die bereits auf dem TV gewählte laufende Sendung wird grün hinterlegt,
hat kein Play-Symbol in der Übersicht und zeigt im Infobereich den
deaktivierten Button **Läuft bereits**. Die Markierung folgt der
gemeldeten Sender-ID. Die
Aktion `metz.watch_station` weckt einen ausgeschalteten TV nach
Bestätigung über Wake-on-LAN, wartet auf die bestätigte Erreichbarkeit,
wählt bei Bedarf die Eingangsquelle Metz-TV und wartet auf deren
Bestätigung. Erst dann wird der Sender über seine interne ID gewählt
und die Sender-ID des Hauptbilds geprüft. Es gibt keine feste
Einschaltwartezeit; die Aktualisierungen sind zeitlich begrenzt.
Der Fernseher bleibt eingeschaltet. Eine andere HA-TV-Bedienung stoppt
die noch wartende Senderwahl. Während natürlichem EPG-Standby kann
`PowerState=0` auch bei ausgeschaltetem Bildschirm erscheinen; die
Schnittstelle bestätigt dann den Sender, jedoch nicht den Bildschirmstatus.
Der Ablauf wurde am Topas mit Home Assistant bestätigt: der TV startete aus Standby und wechselte zum gewünschten Sender.
Erinnerungen und eine eigene Timerverwaltung in der Karte sind noch geplant.

YAML-Alternative:

```yaml
type: custom:metz-epg-card
entity: media_player.metz_topas
title: Metz Programmübersicht
```

Die Offline-Vorschau in `card/epg-vorschau.html` verwendet ausschließlich
simulierte Programmdaten und HA-Aktionen. Die EPG-Karte wurde am Topas mit Home Assistant einschließlich der Auswahl von zehn Sendern live getestet.

### Aufnahmetimer auslesen

Unter **Entwicklerwerkzeuge → Aktionen → Aufnahmetimer auslesen** den Metz Media Player als Ziel wählen. Die Aktion `metz.get_timers` fragt den eingeschalteten Fernseher einmalig ab. Sie öffnet kein Menü und verändert keine Timer. Die Taste „Aufnahmetimer“ öffnet weiterhin das Menü am Gerät.

Die Antwort pro Media Player enthält `count` und die nach Beginn sortierte Liste `timers`. Jeder Eintrag enthält `timer_id`, `event_id`, `channel_number` (Programmplatz), `title`, `short`, `start` und `end` in UTC. `window_state` vergleicht die aktuelle Uhrzeit mit dem Timerzeitraum.

- `scheduled` – Beginn liegt in der Zukunft.
- `in_window` – Beginn erreicht, Ende noch offen. Ob die Aufnahme tatsächlich läuft, lässt sich daraus nicht ableiten.
- `elapsed` – Ende erreicht.

### Aufnahmen am Fernseher

„Aufnahme“ öffnet den Dialog mit den Daten der laufenden Sendung. OK bestätigte im Test die Aufnahme. Bei laufender Aufnahme öffnet die Taste „Aufnahme starten/beenden“. Dort lassen sich Aufnahmen beenden oder eine weitere Direktaufnahme starten. „Abbrechen“ war vorausgewählt. Vor dem Beenden den Titel prüfen.

Für spätere Sendungen in der EPG-Liste nach links zum Kalender wechseln, darunter das Zeitfenster wählen und die Sendung zur Aufnahme auswählen. Im Aufnahmetimer (Funktion 6) öffnet Grün die globalen Einstellungen „Aufnahmen/EPG“, Gelb die Programmvorschau und Blau die Anleitung. Am Testgerät waren Vorlauf und AR-Nachlauf aus und fünf Minuten Nachlauf eingestellt.

Beim Senderwechsel lief die erste Aufnahme weiter. `metz.get_timers` zeigte zwei parallele Aufnahmen mit eigenen Timer- und Ereignis-IDs. Nach dem manuellen Beenden beider Aufnahmen war die Liste leer. Bei einer verspätet gestarteten Direktaufnahme entsprachen Anfang und Ende den EPG-Zeiten ohne Nachlauf. Ob der Timer während des Nachlaufs sichtbar bleibt, ist noch offen.

Beim Topas mit Firmware V2.33A wird die reine Timerantwort `01 ff` als leere Liste behandelt. Ein Verbindungsfehler wird als Fehler gemeldet.

### Aufnahmetimer anlegen und löschen (Beta)

Die Aktionen `metz.create_timer` und `metz.delete_timer` stehen im
Beta-Stand bereit. Sie richten sich an genau den gewünschten Metz Media Player und wechseln nicht den Sender. Beim Anlegen kann optional `wake_if_off: true` den TV vorübergehend wecken; ohne diese Option muss er erreichbar sein. Löschen benötigt einen erreichbaren TV und weckt ihn nicht.
Die Sender-ID muss einem TV-Sender der eingelesenen Senderliste entsprechen.

Beispiel für einen zukünftigen Timer (Entitäts-ID, Sender-ID und Datum anpassen):

```yaml
action: metz.create_timer
target:
  entity_id: media_player.metz_topas
data:
  station_id: 90
  start: "2027-01-01T20:15:00+01:00"
  duration_minutes: 60
```

Der Beginn ist ein ISO-Zeitstempel in UTC oder mit explizitem UTC-Offset.
Aufnahmebeginn muss in der Zukunft liegen; die Dauer wird als ganze
Minuten angegeben. Optional liefert eine Aktion mit `response_variable`
die tatsächlich in der Timerliste gefundenen Daten (`created`,
`timer` mit Timer-ID, Titel, Zeitfenster usw.). Ein exakt gleicher
Timer des bekannten Programmplatzes wird nicht erneut angelegt.
Bei abweichenden Sendezeiten gelten die vom Fernseher gemeldeten Zeiten.

Zum Löschen zunächst die Timerliste mit `metz.get_timers` lesen und die
gewünschte Timer-ID verwenden:

```yaml
action: metz.delete_timer
target:
  entity_id: media_player.metz_topas
data:
  timer_id: 16793150  # Beispiel: durch die ID des eigenen Timers ersetzen
```

Die Aktion erlaubt nur Timer, deren Startzeit noch in der Zukunft liegt.
Das Zeitfenster ist keine Garantie für tatsächliche Aufnahmeaktivität,
insbesondere bei konfiguriertem Vorlauf. Bei Zweifeln den TV-Timer prüfen.
Die optionale Antwort enthält `deleted: true` und `timer_id`, sobald
die Timer-ID nicht mehr in der Liste steht. Bei unklarer Rückmeldung
nicht erneut anlegen oder löschen, sondern zuerst die Timerliste lesen.
Am Topas wurde das Anlegen über die HA-EPG-Karte aus Standby und die anschließende vollständige Aufnahme mit dunklem Bildschirm erfolgreich geprüft (29.–30.12.2026). Wegen des Schutzfensters von 30 Minuten blieb der TV bei dem kurz bevorstehenden Timer zunächst an und wurde danach manuell in Standby versetzt. Die automatische Rückkehr bei einem weiter in der Zukunft liegenden Timer und das Löschen über die HA-Aktion sind noch live zu prüfen; der native Löschbefehl wurde bereits erfolgreich am Gerät getestet. Während der Aufnahme kann der TV erreichbar sein und `PowerState=0` melden, obwohl der Bildschirm dunkel ist.

### Direkte Timerprogrammierung in der Testkonsole

Die Metz-Protokollspezifikation MGF6XX V1.1.10 dokumentiert das Anlegen
(`0x0098`, Abschnitt 4.11) mit Sender-ID, UTC-Start und Dauer in Minuten
sowie das Löschen (`0x009B`, Abschnitt 4.14) anhand der Timer-ID.
Die Befehle und Antwortprüfungen wurden mit simulierten Nachrichten
(109 Tests bestanden) und am 29.12.2026 auf Topas 65TY91 mit V2.33A
erfolgreich geprüft. Der TV legte einen fünfminütigen Testtimer für
Sender-ID 90 (Das Erste HD, Programmplatz 1) an, meldete eine neue
Timer-ID, ordnete den EPG-Titel zu und übernahm das angeforderte
Zeitfenster sekundengenau. Der Timer wurde vor Beginn über dieselbe ID
gelöscht und war anschließend nicht mehr in der Liste. Die
HA-Aktionen verwenden dieselben Protokollbefehle.

Der Konsolenbefehl `status` zeigt zur Diagnose zusätzlich die unveränderte
SOAP-Antwort mit Zeitstempel an. Es erfolgt nur eine lesende GetDeviceList-Abfrage;
ob besondere TV-Hinweise darin gemeldet werden, ist noch offen.

Wenn der Fernseher ohnehin eingeschaltet ist, kann in `tools/metz_test.py`
zunächst `timer` die vorhandene Liste lesen. Ein Beispiel für einen
bewusst in der Zukunft geplanten, kurzen Testtimer (Sender-ID vorher prüfen):

```text
timeranlegen 61 +60 5
```

Der Befehl zeigt Sender, Start in einer Stunde und fünf Minuten Dauer;
erst die Eingabe `ja` sendet den Schreibbefehl. Die zurückgemeldete
Timer-ID anschließend mit `timer` und dem Aufnahmetimer am TV überprüfen.
Alternativ ist eine absolute ISO-Zeit mit UTC-Offset möglich, beispielsweise
`2026-12-29T20:15+01:00` (eine zukünftige Zeit wählen).
Den bestätigten, eigenen Testtimer vor Beginn wieder entfernen:

```text
timerloeschen <Timer-ID>
```

Der Testbefehl prüft die Timerliste, zeigt den ausgewählten Eintrag und
verlangt eine erneute ausdrückliche Bestätigung. Er löscht keine bereits
begonnene Aufnahme. Bei Timeout oder unklarem Resultat zuerst die Timerliste
prüfen, nicht blind wiederholen. Keine bestehenden Timer für den Test löschen.

## Sonderfunktionen

Die optionale Diagnose „Sonderfunktionen abfragen“ liest die verfügbaren Funktionen aus. Unter **Entwicklerwerkzeuge → Zustände** findest du beim Button die Anzahl (`function_count`), alle IDs (`function_ids`) und die noch unbekannten IDs (`unknown_ids`).

Die nachfolgende Tabelle enthält die vom getesteten Metz Topas 65TY91 gemeldeten Sonderfunktionen. Je nach Gerätemodell und Firmwareversion können die verfügbaren Funktionen abweichen.

Für die CEC-Menüs muss der passende HDMI-Eingang ausgewählt und das angeschlossene Gerät eingeschaltet sein. Welche Menüs sich öffnen, hängt vom Gerät ab. Beim getesteten Chromeplayer reichte die Eingangsumschaltung über Home Assistant zum Aufwecken nicht aus.

| Funktionsnummer | Funktionsbeschreibung |
| ---: | --- |
| 1 | Mediaplayer – Videos |
| 2 | Mediaplayer – Fotos |
| 3 | Mediaplayer – Musik |
| 4 | Aufnahme | Öffnet den Aufnahmedialog oder die Verwaltung laufender Aufnahmen. | Aktiviert |
| Aufnahme-Archiv |
| 5 | Mediaplayer – Alle Medien |
| 6 | Aufnahmetimer |
| 8 | Dateimanager |
| 9 | Öffnet das Menü für das Bildformat. |
| 10 | Untertitel |
| 11 | Öffnet den Sleep-Timer. |
| 12 | Automatische Einschaltzeit |
| 13 | Automatische Ausschaltzeit |
| 14 | Kindersicherung |
| 15 | TV-Betrieb |
| 16 | DVB-Radio |
| 17 | Internetradio |
| 18 | AV-Anschlüsse |
| 19 | USB-Gerät abmelden |
| 20 | Bedienungsanleitung |
| 22 | Schaltet das Bild aus. Der Ton läuft weiter. |
| 24 | CEC-Gerätemenü |
| 25 | CEC-Einstellungen |
| 26 | CEC-Medienmenü |
| 27 | CEC-Kontextmenü |
| 28 | Öffnet die Toneinstellungen. |
| 30 | Server-Standby (im TV-Betrieb nicht verfügbar). |
| 31 | Öffnet den 7-Band-Equalizer. |
| 32 | 3D-Konfiguration (am Topas ohne sichtbare Wirkung). |
| 33 | unbekannt |
| 37 | OLED-Klartextdisplay ein/aus |
| 38 | unbekannt |
| 39 | Öffnet die Bildeinstellungen. |
| 40 | unbekannt |
| 41 | unbekannt |
| 42 | unbekannt |
| 43 | Öffnet das Lautsprechermenü (Ein/Aus). |
| 44 | Öffnet das Demo-Menü (Ja/Nein). |
| 45 | unbekannt |
| 46 | unbekannt |

## Fernsteuerung

Bei neuen Einrichtungen ist die Fernsteuerung ab Alpha 8 aktiv. Bei bestehenden Geräten bleibt die bisherige Einstellung erhalten.

Zum Aktivieren öffne **Einstellungen → Geräte & Dienste → Entitäten** und suche nach „Fernsteuerung“. Wähle die Entität deines Metz-Fernsehers aus und aktiviere sie in den Entitätseinstellungen.

**Ein** gibt die Tasten auf allen Fernbedienungskarten dieses Fernsehers frei. **Aus** sperrt sie wieder. Der Schiebeschalter **Tasten freigeben** auf der Karte zeigt denselben Zustand an. Beim Neuladen des Dashboards bleibt die Einstellung erhalten. Im Standby und beim Neustart der Integration werden die Tasten wieder gesperrt. Die Ein/Aus-Taste des Fernsehers und die Quellenwahl bleiben von der Sperre unabhängig.

Auch bei ausgeschaltetem Schalter kannst du mit `remote.send_command` einzelne Tasten oder ganze Befehlssequenzen senden. Lass die Entität dafür in den Einstellungen aktiviert. Zum Ein- und Ausschalten des Fernsehers verwendest du `media_player.turn_on` und `media_player.turn_off`.

Das folgende Beispiel öffnet das Menü, navigiert zwei Einträge nach unten und bestätigt die Auswahl mit OK. Zwischen den einzelnen Tastendrücken liegt jeweils eine halbe Sekunde. Welcher Menüpunkt ausgewählt wird, hängt von der Ausgangsposition ab.

Ersetze `remote.metz_classic_remote` durch die Entitäts-ID deiner Fernsteuerung. Du findest sie auf der Geräteseite des Fernsehers in den Einstellungen der Entität.

```yaml
action: remote.send_command
target:
  entity_id: remote.metz_classic_remote
data:
  command:
    - menu
    - down
    - down
    - ok
  delay_secs: 0.5
```

Für `remote.send_command` stehen folgende Tastennamen zur Verfügung.

- **Ein- und Ausschalten** – `power`, `off`
- **Menüs und Eingangsquelle** – `home`, `menu`, `epg`, `av`, `help`, `portal`, `text`, `pip`
- **Funktionstasten** – `f1`, `f2`, `f3`
- **Navigation** – `up`, `down`, `left`, `right`, `ok`, `back`, `exit`
- **Lautstärke und Stummschaltung** – `vol_up`, `vol_down`, `mute`
- **Senderwechsel** – `ch_up`, `ch_down`
- **Zifferntasten** – `0`, `1`, `2`, `3`, `4`, `5`, `6`, `7`, `8`, `9`
- **Wiedergabe und Aufnahme** – `play`, `pause`, `stop`, `rewind`, `forward`, `record`
- **Farbtasten** – `red`, `green`, `yellow`, `blue`

Bei der Archivwiedergabe pausiert `pause` die Wiedergabe und setzt sie beim nächsten Drücken fort.

Die Tasten `mute` und `power` schalten jeweils um. Zum gezielten Ausschalten verwende `off`. Gedrückthalten wird noch nicht unterstützt.

## Lizenz

HA-Metz steht unter der [MIT-Lizenz](LICENSE). Copyright © 2026 Frank Mainz. Für übernommene Bestandteile von [metz-desktop-remote](https://github.com/solaris256/metz-desktop-remote) gilt ebenfalls die MIT-Lizenz.
