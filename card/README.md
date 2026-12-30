# Metz-Fernbedienung für Home Assistant

In HA-Metz ab 0.2.0-alpha.8 enthalten. Zum Ausprobieren im Projektordner `card/vorschau.html` öffnen. Die Vorschau zeigt Beispielwerte und protokolliert Tastendrücke ohne Verbindung zu Home Assistant oder zum TV. Mit `#test` am Ende der Adresse läuft ein kurzer Funktionstest.

Der Bereich „Ziffern & Funktionen“ ist beim Laden geschlossen und bleibt während der Bedienung so, wie du ihn zuletzt aufgeklappt oder zugeklappt hast. Die Quellenwahl übernimmt die Liste des Media Players einschließlich individueller Namen. Die Vorschau simuliert die sieben Eingänge des getesteten Topas. Ein Wechsel über „Quelle“ sendet nur die direkte Quellenwahl. Zum Aufwecken des Chromeplayers am getesteten Topas weiterhin AV und dann OK drücken.

## Einbindung

> [!IMPORTANT]
> **Fernsteuerung für die Karte aktivieren**
>
> Bei neu eingerichteten Fernsehern ist die Entität **Fernsteuerung** ab Alpha 8 standardmäßig aktiv. Ist bei eingeschaltetem Fernseher der Schiebeschalter „Tasten freigeben“ ausgegraut, öffne **Einstellungen → Geräte & Dienste → Entitäten** und suche nach „Fernsteuerung“. Aktiviere die Entität deines Metz-Fernsehers in den Entitätseinstellungen und lade das Dashboard neu.
>
> Der Schalter **Fernsteuerung** und **Tasten freigeben** auf der Karte steuern dieselbe Tastensperre. Auch bei ausgeschaltetem Schalter können Automatisierungen weiterhin über `remote.send_command` Tasten senden.

Die Integration lädt die Karte automatisch mit dem Home-Assistant-Frontend. Nach dem Neustart die Seite neu laden. Unter **Dashboard bearbeiten → Karte hinzufügen → Metz Fernbedienung** Gerät und optionalen Titel wählen. Keine zusätzliche JavaScript-Ressource anlegen.

Alternativ per YAML. Die Karte ermittelt die Fernsteuerung über die Gerätezuordnung. Eine explizite Angabe von `remote` bleibt möglich.

```yaml
type: custom:metz-remote-card
entity: media_player.metz_classic_wohnzimmer
# remote: remote.deine_metz_fernsteuerung
# name: Metz Topas
```

Standardmäßig steht „Metz Classic“ über der Fernbedienung. Für einen eigenen Titel das Kommentarzeichen vor `name` entfernen und den Text anpassen. Der Gerätename in Home Assistant bleibt unverändert.

Die Ein-/Aus-Taste nutzt den Media Player. Einschalten setzt eingerichtetes Wake-on-LAN voraus. Alle anderen Tasten senden einzelne Befehle über `remote.send_command`. AV und OK bleiben getrennt, damit die Auswahl im TV-Menü vor dem Bestätigen geprüft werden kann. Die Aufnahmetaste öffnet den kontextabhängigen TV-Dialog.

## Protokollrecherche

Metz MGF6XX Public Network Control-API V1.1.10, Abschnitte 4.11, 4.14, 4.31 und 4.34.

- `0x0098` legt Timer mit Unique ID, UTC-Start und Dauer in Minuten an. Die Zuordnung der Unique ID muss vor einem Schreibtest geprüft werden.
- `0x009B` löscht einen Timer anhand der Timer-ID. Die Wirkung bei laufenden Aufnahmen ist offen.
- `0x00F5` liefert die Timerliste. Das Zeitfenster allein belegt keine laufende Aufnahme.
- `0x00E4` wählt einen HDMI-Port. Beim Topas weckte das den Chromeplayer nicht auf. Die Sonderfunktionen 24–27 betreffen CEC-Menüs. Ein eigener CEC-Aufweckbefehl ist in der untersuchten Spezifikation nicht dokumentiert.

## Metz Programmübersicht (Beta)

Die EPG-Karte wird zusammen mit der Integration geladen. Mit
`type: custom:metz-epg-card` kann sie auch per YAML hinzugefügt werden.
Die lokale Vorschau mit simulierten Programmdaten:

```bash
xdg-open card/epg-vorschau.html
```

Die serverseitige Senderauswahl, Aktualisierung und Offline-Anzeige
sind im [Handbuch](../HANDBUCH.md#metz-programmübersicht-epg-karte-beta)
beschrieben. Die lokale Vorschau schaltet keinen TV ein.
