# HA-Metz – Metz Classic in Home Assistant

[![Paketdownloads](https://img.shields.io/github/downloads/FMainz/HA-Metz/total?style=flat-square&color=red&label=Paketdownloads)](https://github.com/FMainz/HA-Metz/releases)

Mit HA-Metz steuerst du deinen Metz-Classic-Fernseher direkt im Heimnetz. Du kannst die Lautstärke ändern, Sender wechseln und zwischen Fernsehen und HDMI umschalten. Beim Fernsehen siehst du auch, was gerade läuft und was als Nächstes kommt, sofern der Sender diese Informationen liefert.
Die Fernbedienungskarte fürs Home Assistant Dashboard ist auch dabei. Ab der Testversion 0.3.0-beta.1 steht zusätzlich eine [EPG-Programmübersicht mit Aufnahmetimern](HANDBUCH.md#metz-programmübersicht-epg-karte-beta) zum Testen bereit.

Getestet mit einem **Metz Topas 65TY91** mit Firmware **V2.33A**.

Was momentan nicht geht: Anzeige der aktuell eingestellten Lautstärke, direktes Setzen der Lautstärke auf einen bestimmten Wert und direktes Einschalten von CEC-Geräten durch Anwahl eines HDMI-Eingangs.

## Installation und Einrichtung

[![HA-Metz im Marketplace oder HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=FMainz&repository=HA-Metz&category=integration)

1. Öffne den Link und wähle deine Home-Assistant-Instanz. Bestätige bei Bedarf das Hinzufügen von **FMainz/HA-Metz** als Integration.
2. Installiere HA-Metz und starte Home Assistant neu.
3. Schalte den Fernseher ein. Öffne in Home Assistant **Einstellungen → Geräte & Dienste → Integration hinzufügen** und suche nach **Metz Classic**.
4. Gib die IP-Adresse des Fernsehers ein. Möchtest du ihn auch über Home Assistant einschalten, hinterlege zusätzlich die MAC-Adresse des LAN-Anschlusses.

Am Topas findest du die MAC-Adresse unter **TV-Menü → Netzwerk → Verbindung → Netzwerkparameter**. Aktiviere zum Einschalten über das Netzwerk auch **Home → Menü → Netzwerk → Lokale Geräte → Wake On LAN Geräte**.

[Anleitung zur manuellen Installation](HANDBUCH.md#manuelle-installation-alternative)

## Beta-Version ausprobieren

Die [Releases](https://github.com/FMainz/HA-Metz/releases) enthalten die Vorabversion 0.3.0-beta.3. Die stabile Version 0.2.0 bleibt verfügbar. In HACS bei der Integration die Vorabversion auswählen oder das ZIP-Paket nach der manuellen Installationsanleitung installieren. Vor dem Update eine Sicherung anlegen. Nach dem Neustart das Dashboard neu laden und die Karte **Metz Programmübersicht** hinzufügen.

Beta.2 verbessert vor allem die Robustheit und Wartbarkeit der Integration. Die EPG-Karte behält auch bei langen Senderlisten ihre Scrollposition; das Zahnrad öffnet die Sender- und Vorschau-Einstellungen. Neu sind auch ein Bestätigungsdialog direkt in der EPG-Karte und die Möglichkeit, die IP- oder MAC-Adresse desselben Fernsehers ohne neue Entitäten zu [ändern](HANDBUCH.md#ip--oder-mac-adresse-ändern-ab-v030-beta2). Die Rekonfiguration wurde automatisiert getestet; ein Praxistest mit geänderter Adresse steht noch aus.

Beta.3 verbessert die Erkennung bereits programmierter Aufnahmen auch bei abweichenden Programmplatznummern, die Prüfung kurzer EPG-Sendungen und die Scrollposition bei verzögerten Dashboard-Layoutänderungen. Die beiden Karten, die Timer-Markierungen und die Doppelaufnahmesperre wurden am Topas erfolgreich getestet.

Die Programmierung und vollständige Ausführung einer Aufnahme aus Standby wurde auf dem Topas 65TY91 mit Version V2.33A bestätigt. Der Bildschirm bleibt bei einer solchen Aufnahme dunkel. Andere Modelle und WLAN/Wake-on-WLAN sind noch nicht verifiziert. Erinnerungen und eine separate Timerverwaltung in der Karte sind noch nicht enthalten.

## Aufnahmearchiv (experimentell)

Die Archivabfrage über UPnP ist zunächst nur im lokalen Konsolentool vorgesehen. Dafür muss am Metz Classic mit PVR-Festplatte unter **Menü → Netzwerk → Lokale Dienste → Media Server** der Server aktiviert sein. Die Aufnahmen werden im Heimnetz freigegeben. Das Konsolentool prüft mit `archivstatus` lesend, ob der UPnP-Mediadienst erreichbar ist; `archiv` zeigt seine Verzeichnisse als Metadaten an, `aufnahmen` listet gezielt die Inhalte der erkannten MetzPVR-Ordner mit Datum, Titel und Dauer. Kein Live-TV und keine Medien werden heruntergeladen oder verändert. Eine spätere HA-Archivfunktion soll erst nach erfolgreicher Verfügbarkeitsprüfung angeboten werden.

## Fernbedienung ins Dashboard einfügen

Das Layout der Fernbedienungskarte wurde von ChatGPT erstellt.

> [!IMPORTANT]
> **Fernsteuerung für die Karte aktivieren**
>
> Bei neu eingerichteten Fernsehern ist die Fernsteuerung bereits aktiv. Ist der Schiebeschalter „Tasten freigeben“ nach einem Update ausgegraut, öffne **Einstellungen → Geräte & Dienste → Entitäten** und suche nach „Fernsteuerung“. Öffne die Entität deines Metz-Fernsehers und aktiviere sie über das Zahnrad.

1. Lade das Dashboard neu und wähle **Dashboard bearbeiten → Karte hinzufügen → Metz Fernbedienung**.
2. Wenn du nur einen Metz-Fernseher eingerichtet hast, ist er schon ausgewählt. Bei mehreren Geräten wählst du den gewünschten Fernseher aus.
3. Lass den Titel „Metz Classic“ stehen oder gib der Karte einen eigenen Namen. Speichere die Karte.

Das Ein/Aus-Symbol ist **grün** im Betrieb, **rot** im Standby und **grau**, wenn der Zustand unbekannt ist. Tippe auf **Ziffern & Funktionen**, um weitere Tasten einzublenden.

Bei HDMI (Dropdownmenü Quelle) zeigt die Karte den gewählten Eingang an. Für die Senderwahl und den Programmspeicherplatz wähle als Quelle **Metz-TV**.

### Tastensperre

Ist die Entität **Fernsteuerung** in der Integration deaktiviert, bleiben die Tasten und der Schiebeschalter auch bei eingeschaltetem Fernseher grau. Aktiviere zuerst die Entität wie oben beschrieben.

Mit **Tasten freigeben** auf der Karte oder dem Schalter **Fernsteuerung** in Home Assistant gibst du die Tasten für alle Karten dieses Fernsehers frei. Schaltest du einen der beiden Schalter aus, sind die Tasten wieder gesperrt. Die Ein/Aus-Taste und die Quellenwahl bleiben bedienbar.

Automatisierungen und Skripte können auch bei gesperrten Tasten über `remote.send_command` Befehle senden. Dafür muss die Entität **Fernsteuerung** aktiviert bleiben. Im Standby und beim Neustart der Integration wird die Sperre wieder aktiv.

## Weitere Hilfe

- Im [Handbuch](HANDBUCH.md) findest du alle Bedienelemente, Hinweise zu HDMI-CEC und Beispiele für Automatisierungen, Programmvorschau und Aufnahmetimer.
- Die [Kartenanleitung](card/README.md) beschreibt die Einrichtung per YAML.
- Was sich geändert hat, steht im [Versionsverlauf](CHANGELOG.md).

Wenn du ein anderes Metz-Modell ausprobierst, freue ich mich über [Rückmeldung auf GitHub](https://github.com/FMainz/HA-Metz/issues). Nenne bitte Modell, Chassis, Firmware, LAN/WLAN und die Funktionen, die du getestet hast (insbesondere Wake-on-LAN/Wake-on-WLAN, EPG und Aufnahmetimer).

## Lizenz

HA-Metz steht unter der [MIT-Lizenz](LICENSE). Copyright © 2026 Frank Mainz. Für übernommene Bestandteile von [metz-desktop-remote](https://github.com/solaris256/metz-desktop-remote) gilt ebenfalls die MIT-Lizenz.
