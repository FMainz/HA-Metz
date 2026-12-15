# HA-Metz

Experimentelle lokale Home-Assistant-Integration für Metz Classic. Testgerät ist ein Topas 65TY91. Die Rückmeldungen des Geräts und der Betrieb unter Home Assistant müssen noch geprüft werden.

## Installation über den Home Assistant Marketplace

[![HA-Metz im Marketplace oder HACS öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=FMainz&repository=HA-Metz&category=integration)

1. Öffne den Link und wähle deine Home-Assistant-Instanz. Ab Home Assistant 2026.11 öffnet sich der Marketplace, bei älteren Versionen das installierte HACS.
2. Verbinde bei Bedarf GitHub und bestätige das Hinzufügen von `FMainz/HA-Metz` als Integration. Alternativ im Marketplace über „Über Link hinzufügen“ die Adresse `https://github.com/FMainz/HA-Metz` eintragen.
3. Installiere HA-Metz und starte Home Assistant neu.
4. Schalte den Fernseher ein und wähle unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** den Eintrag **Metz Classic**. Gib die IPv4-Adresse und für Wake-on-LAN die MAC-Adresse des LAN-Anschlusses ein.

## Verbindung prüfen

Bei eingeschaltetem TV im Projektordner ausführen und die Beispieladresse ersetzen.

```bash
python3 custom_components/metz/client.py 192.0.2.1
```

Der Aufruf sendet ausschließlich GetDeviceList über HTTP an TCP-Port 49200. Die Ausgabe enthält möglicherweise selbst vergebene Quellennamen. Nur im vertrauenswürdigen Heimnetz verwenden.

## Manuelle Installation (Alternative)

Den Ordner custom_components/metz einschließlich translations nach /config/custom_components/metz kopieren. Home Assistant neu starten und unter Einstellungen → Geräte & Dienste → Integration hinzufügen nach Metz Classic suchen. Eine feste IPv4-Adresse oder DHCP-Reservierung verwenden.

Der Media Player bietet Quellenwahl, Lautstärkeschritte und Ausschalten. Mit optionaler LAN-MAC-Adresse können Media Player, Fernsteuerung und ein eigener Button den Fernseher über Wake-on-LAN einschalten. Dazu müssen UDP-Broadcasts auf Port 9 den TV erreichen.

### Betriebszustand

Die Integration liest den Status alle 15 Sekunden. PowerState 0 bedeutet am Topas 65TY91 eingeschaltet. Das Attribut `power_state_raw` enthält den Rohwert. Nach drei aufeinanderfolgenden Verbindungsfehlern nimmt die Integration Standby an. Auch ein Netzwerkausfall kann so als ausgeschaltet erscheinen.

Das Attribut `power_phase` zeigt on, off, unknown, turning_on oder turning_off. Während der Übergänge ist der Hauptzustand unbekannt. Nach einem Ausschaltbefehl aus HA wartet die Integration auf zehn Sekunden durchgehende Ping-Stille. Jede Antwort setzt die Wartezeit zurück. Fehlt ein nutzbares Linux-ping, erfolgt nach 30 Sekunden eine SOAP-Gegenprobe. Ein währenddessen angeforderter Start wird vorgemerkt. Bleibt der TV 60 Sekunden erreichbar, verfällt der Wunsch. Nach WoL beginnt die SOAP-Prüfung nach 20 Sekunden und läuft bis etwa 60 Sekunden nach Versand. Eine laufende Abfrage kann diese Frist verlängern.

### Direkte Bedienung

„Fernseher ein/aus“ schaltet bei gemeldetem Betrieb in den Standby. Bei ausgeschaltetem oder unbekanntem Zustand sendet der Button ein Wake-on-LAN-Paket. Während des Herunterfahrens merkt er den Einschaltwunsch vor, während des Hochfahrens ist er gesperrt. Bestehende Automationen mit den bisherigen Einzeltasten bitte auf die gezielten Aktionen `media_player.turn_on` und `media_player.turn_off` umstellen.

Die Auswahlliste „Eingangsquelle“ und der Media Player verwenden dieselben vom Fernseher gemeldeten Quellen und zeigen die aktive Quelle an. Die Namen der HDMI- und Cinch-Eingänge kommen direkt vom Gerät. Die Liste ist bei ausgeschaltetem Fernseher nicht verfügbar.

Die Buttons „Nächster Sender“, „Vorheriger Sender“, „Lauter“, „Leiser“ und „Mute“ senden einzelne Fernbedienungstasten. Für den Senderwechsel am internen Tuner zuerst „Metz-TV“ wählen. „Mute“ schaltet die Stummschaltung um. Der aktuelle Tonzustand wird nicht zurückgemeldet.

| Testprogramm | Bedienung in Home Assistant |
| --- | --- |
| `epg` | Programmübersicht (EPG) am Fernseher öffnen. Sendungsdaten werden dabei nicht in Home Assistant eingelesen. |
| `menu`, `up`, `down`, `left`, `right`, `ok` | Menü, vier Richtungstasten und OK |
| `back`, `exit` | Zurück und Menü verlassen |
| `aus`, `ein` | Mit LAN-MAC-Adresse „Fernseher ein/aus“, sonst „Ausschalten“ |
| `status` | „Status aktualisieren“ fragt auch die Quellen ab. Das Ergebnis erscheint im Media Player und in der Eingangsquelle. |
| `?`, `q` | Hilfe und Ende gelten nur für das Terminalprogramm. |

### Sonderfunktionen

Die Buttons rufen Bildformat (9), Sleep-Timer (11), Bildschirm ein/aus, Toneinstellungen (28), Equalizer (31) und Bildeinstellungen (39) auf. Vor jedem Aufruf prüft die Integration die vom TV gemeldeten IDs auf TCP-Port 1938. Die Zuordnungen wurden am Topas geprüft. Menüaufrufe bestätigen keine Einstellungsänderung.

„Bildschirm ein/aus“ sendet abwechselnd Funktion 22 und die Zurück-Taste. Der erste Druck nach dem Laden der Integration oder einem erkannten Neustart des Fernsehers schaltet das Bild aus. Zwischen zwei Befehlen liegt mindestens eine Sekunde. Während der Wartezeit wird nur ein weiterer Tastendruck vorgemerkt. Der Fernseher meldet den Bildschirmzustand nicht zurück. Wurde das Bild anderweitig aktiviert, kann der nächste Druck ein Menü schließen. In diesem Fall erneut drücken.

### Fernsteuerung

Die Entität „Fernsteuerung“ ist bei der ersten Einrichtung standardmäßig deaktiviert. Wenn du Befehlssequenzen nutzen möchtest, öffne **Einstellungen → Geräte & Dienste → Entitäten** und suche nach „Fernsteuerung“. Wähle die Entität deines Metz-Fernsehers aus und aktiviere sie in den Entitätseinstellungen. Bei einem Update bleibt die bisherige Einstellung erhalten.

Mit dem Schalter „Fernsteuerung“ schaltest du den Fernseher ein und aus. Über dieselbe Entität kannst du in Automatisierungen und Skripten mit `remote.send_command` einzelne Tasten oder ganze Befehlssequenzen senden.

Das Beispiel öffnet das Menü, geht zweimal nach unten und bestätigt mit OK. Zwischen den Tastendrücken liegt jeweils eine halbe Sekunde. Welcher Menüpunkt ausgewählt wird, hängt von der Ausgangsposition ab.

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

Die verfügbaren [Tastennamen](custom_components/metz/client.py) stehen unter `KEYS`. Die Tasten `mute` und `power` schalten jeweils um. Zum gezielten Ausschalten verwende `off`. Gedrückthalten wird noch nicht unterstützt.

## Entwicklung

Protokollreferenz ist [metz-desktop-remote](https://github.com/solaris256/metz-desktop-remote/blob/main/metz_api.py). Die Komponenten verwenden RCRService über SOAP und mecari über TCP. Die Tests simulieren HTTP-Antworten und benötigen weder Fernseher noch Home Assistant.

```bash
python3 -m unittest discover -s tests
```

## Interaktiver Gerätetest

Mit den eigenen LAN-Adressen starten. Ohne das optionale Argument --mac entfällt das Einschalten per Wake-on-LAN.

```bash
python3 tools/metz_test.py 192.0.2.1 --mac 02:00:00:00:00:01
```

Der Start sendet keine Befehle. Mit `status` die Quellen anzeigen, mit `quelle 16` beispielsweise HDMI 1 wählen und mit `quelle 0` zum Tuner zurückkehren. Der Befehl `funktionen` liest über TCP 1938 die Funktions-IDs aus, ohne eine Sonderfunktion auszulösen. Weitere Eingaben zeigt `?`, mit `q` endet der Test.

Mit `funktion 9` lässt sich das Bildformat-Menü testen. Nur die bekannten IDs 9, 11, 22, 28, 31, 39, 43 und 44 sind freigegeben, sofern der Fernseher sie aktuell meldet.

Für eine Startmessung den Fernseher vollständig in den Standby wechseln lassen. Dann einmal `boot` eingeben. Dieser Befehl sendet selbst ein Magic Packet und misst parallel die Zeit bis zur ersten Ping-Antwort (Linux ping) und bis zum ersten gültigen SOAP-Status. Die Zeitstempel entsprechen dem Format von ping -D. Die Messung fragt etwa einmal pro Sekunde ab und wartet bis zu 90 Sekunden je Dienst zuzüglich laufender Abfragen. Sie erfasst die beobachtete Erreichbarkeit, nicht den Zeitpunkt des ersten Bildes.

## Lizenz

HA-Metz steht unter der [MIT-Lizenz](LICENSE). Copyright © 2026 Frank Mainz. Für übernommene Bestandteile von metz-desktop-remote gilt zusätzlich der [ursprüngliche MIT-Lizenzhinweis](https://github.com/solaris256/metz-desktop-remote/blob/main/LICENSE).
