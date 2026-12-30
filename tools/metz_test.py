"""Interaktive Einzeltests für Metz Classic, ohne Home Assistant."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import subprocess
import time
from ipaddress import IPv4Address
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/metz"))
from client import Client, KEYS, MetzError
import mecari as native
from mecari import FUNCTION_NAMES, UNCONFIRMED, functions
from wol import normalize_mac, wake
from stations import parse as parse_stations
if __package__:
    from .metz_archive import ArchiveError, browse, discover_directory, list_recordings
else:
    from metz_archive import ArchiveError, browse, discover_directory, list_recordings

HELP = """status       Quellen anzeigen (* = aktiv), komplette SOAP-Rohantwort
hdmi 1       HDMI-Port direkt wählen (Test, Portnummer 1–6)
quelle 16    Quelle anhand ihrer dezimalen ID wählen
+ / -        Lautstärke erhöhen / verringern
lautstärke   Aktuelle Lautstärke in Prozent abfragen (auch: vol)
voltest      Lautstärke nur lesen, Antwort nach ACK prüfen (bis 15 s)
sender       Sender-ID des Hauptbilds abfragen (Diagnose, bis 15 s)
sender 61    Hauptbild per Sender-ID wechseln (kein Programmplatz)
senderliste  Senderliste vom TV als lokale .mst50-Datei exportieren
timer        Vorhandene Timer nur auslesen
archivstatus UPnP Media Server / ContentDirectory prüfen (nur lesen)
archiv [ID]  UPnP-Archivverzeichnis nur lesend auflisten (Standard: Wurzel 0)
aufnahmen    Vorhandene Aufnahmen im MetzPVR-Archiv als Titelliste lesen
timeranlegen <Sender-ID> <+Minuten|ISO-Zeit mit Offset> <Dauer in Minuten>
             Experiment: zukünftigen Timer nach Bestätigung anlegen
timerloeschen <Timer-ID>  Experiment: ausgewählten zukünftigen Timer nach Bestätigung löschen
epginfo      Jetzt und danach im Hauptbild abfragen, ohne Menü
epginfo 61   EPG für Sender-ID 61 lesen, ohne umzuschalten
epgdetail [ID]  Jetzt und danach mit Kurz- und Langbeschreibung lesen
epgliste [ID] [Stunden]  Programm ab jetzt (Standard 6 Stunden, 1–24)
lautstärke 10  Lautstärke auf 10 % setzen (0–100, auch: vol 10)
mute         Stummschaltung umschalten
p+ / p-      Sender wechseln
ein / aus    Wake-on-LAN / Standby
boot         Einmal WoL senden, Ping und SOAP messen (aus Standby)
funktionen   Sonderfunktionen abfragen (TCP 1938)
funktion 9   Bekannte Sonderfunktion einzeln ausführen
? / q        Hilfe / Ende
Tasten: """ + " ".join(sorted(KEYS))
ALIASES = {"+": "vol_up", "-": "vol_down", "p+": "ch_up", "p-": "ch_down", "aus": "off"}


def execute(host, number):
    native.execute(host, number)
    print(f"{number} – {FUNCTION_NAMES[number]} gesendet. Wirkung am TV prüfen.")


def send_wake(mac):
    if not mac:
        raise ValueError("Zum Einschalten mit --mac starten.")
    wake(mac)
    start = time.monotonic()
    print(f"[{time.time():.6f}] Magic Packet gesendet.", flush=True)
    return start


def ping(host):
    result = subprocess.run(
        ["ping", "-n", "-c", "1", "-W", "1", host],
        capture_output=True, timeout=3, text=True,
    )
    if result.returncode not in (0, 1):
        raise OSError(result.stderr.strip() or "Ping fehlgeschlagen")
    return result.returncode == 0


def measure(label, probe, start):
    while time.monotonic() - start < 90:
        before = time.monotonic()
        try:
            if probe():
                elapsed = time.monotonic() - start
                print(f"[{time.time():.6f}] {label} nach {elapsed:.3f} s", flush=True)
                return
        except (MetzError, subprocess.TimeoutExpired):
            pass
        except OSError as exc:
            print(f"{label} nicht messbar: {exc}", flush=True)
            return
        time.sleep(max(0, 1 - (time.monotonic() - before)))
    print(f"{label}: keine erfolgreiche Antwort innerhalb von 90 s", flush=True)


def boot(tv, mac):
    start = send_wake(mac)
    with ThreadPoolExecutor(max_workers=2) as pool:
        icmp = pool.submit(measure, "Erste Ping-Antwort", lambda: ping(tv.host), start)
        soap = pool.submit(measure, "Erster SOAP-Status", tv.status, start)
        icmp.result()
        soap.result()


# Entsprechungen der Testbefehle in Home Assistant
# epg                    Öffnet die Programmübersicht am TV. HA liest keine Sendungsdaten ein.
# record                 Topas 65TY91: Aufnahmedialog mit vorausgewähltem OK.
#                        Abbruch mit exit oder right, right, ok auf „Abbrechen“.
# menu                   Öffnet das Menü.
# up/down/left/right     Navigieren im Menü, ok bestätigt die Auswahl.
# back / exit            Zurück / Menü verlassen.
# aus / ein              Mit LAN-MAC-Adresse „Fernseher ein/aus“, sonst nur „Ausschalten“.
# status                 „Status aktualisieren“ fragt auch die Quellen ab. Die Ergebnisse
#                        erscheinen im Media Player und in der Auswahl „Eingangsquelle“.
# ? / q                  Hilfe und Beenden sind nur im Terminal verfügbar.
STATION_DIR = Path(__file__).resolve().parents[1] / "Metz-Unterlagen" / "Senderlisten"


def export_stations(host):
    data = native.get_station_list(host, trace=print)
    STATION_DIR.mkdir(parents=True, exist_ok=True)
    prefix = time.strftime("Metz-%Y%m%d-%H%M%S-")
    with NamedTemporaryFile(dir=STATION_DIR, prefix=prefix, suffix=".part") as tmp:
        tmp.write(data)
        tmp.flush()
        path = Path(tmp.name).with_suffix(".mst50")
        path.hardlink_to(tmp.name)
    print(f"Senderliste gespeichert ({len(data)} Bytes): {path}")


def show_station(station):
    print(f"Sender-ID: {station}")
    try:
        latest = max(STATION_DIR.glob("*.mst50"), key=lambda p: p.stat().st_mtime, default=None)
        if latest:
            for kind, title, slot, uid, name in parse_stations(latest.read_bytes()):
                if uid == station:
                    print(f"{title} · Platz {slot} · {name} (lokaler Export)")
                    break
    except (OSError, ValueError) as exc:
        print(f"Lokale Senderliste nicht lesbar: {exc}")


def show_schedule(host, station, hours):
    show_station(station)
    start = int(time.time())
    end = start + hours * 3600
    events = native.get_epg_events(host, station, start, end, trace=print)
    begin_window = datetime.fromtimestamp(start)
    end_window = datetime.fromtimestamp(end)
    print(f"{len(events)} Sendungen im Zeitfenster "
          f"{begin_window:%d.%m. %H:%M} bis {end_window:%d.%m. %H:%M}")
    for event in events:
        begin = datetime.fromtimestamp(event.start_utc)
        finish = datetime.fromtimestamp(event.end_utc)
        subtitle = f" – {event.short}" if event.short and event.short != event.title else ""
        marker = "▶" if event.start_utc <= start < event.end_utc else " "
        print(f"{marker} {begin:%d.%m. %H:%M}–{finish:%H:%M}  {event.title}{subtitle}")


def show_epg(host, station, *, details=False):
    show_station(station)
    info = native.get_now_next(host, station, trace=print)

    def clock(timestamp):
        return datetime.fromtimestamp(timestamp).strftime("%d.%m.%Y %H:%M")

    start = info.start_utc
    now = clock(start) if start else "Uhrzeit unbekannt"
    # The TV supplies only the current start time and both durations.
    following = (f"ca. {clock(start + info.minutes * 60)}"
                 if start and info.minutes else "Uhrzeit unbekannt")
    print(f"Jetzt    {now}  {info.title or '–'} ({info.minutes} min)")
    print(f"Danach   {following}  {info.next_title or '–'} ({info.next_minutes} min)")
    if details:
        desc = native.get_epg_details(host, station, trace=print)
        for label, short, long_text in (
            ("Jetzt", desc.short, desc.long),
            ("Danach", desc.next_short, desc.next_long),
        ):
            print(f"{label} · Kurzinfo: {short or '–'}")
            print(f"{label} · Langinfo: {long_text or '–'}")


def _timer_start(value):
    if value.startswith("+") and value[1:].isascii() and value[1:].isdecimal():
        return int(time.time()) + int(value[1:]) * 60
    try:
        start = datetime.fromisoformat(value.upper())
    except ValueError as exc:
        raise ValueError("Start als +Minuten oder ISO-Zeit mit UTC-Offset angeben.") from exc
    if start.tzinfo is None or start.microsecond:
        raise ValueError("ISO-Zeit mit UTC-Offset und ohne Sekundenbruchteile angeben.")
    return int(start.timestamp())


def create_test_timer(host, station, start, duration):
    if not (1 <= station <= 65535 and 1 <= duration <= 65535
            and time.time() < start <= 0xFFFFFFFF - duration * 60):
        raise ValueError("Gültige Sender-ID, zukünftigen Start und positive Dauer angeben.")
    before = {timer.timer_id for timer in native.get_timers(host)}
    show_station(station)
    print(f"Start {datetime.fromtimestamp(start):%d.%m.%Y %H:%M:%S}, Dauer {duration} min")
    if input("Timer wirklich anlegen? [ja/N] ").strip().lower() != "ja":
        print("Abgebrochen.")
        return
    if start <= time.time():
        raise ValueError("Startzeit liegt nicht mehr in der Zukunft.")
    try:
        timer_id = native.create_timer(host, station, start, duration, trace=print)
    except (MetzError, OSError) as exc:
        raise MetzError(f"{exc}. Timerliste prüfen, nicht blind erneut anlegen.") from exc
    print(f"TV meldet Timer-ID {timer_id}. Prüfe Timerliste …")
    if timer_id in before:
        print("Diese ID war schon vorhanden; kein neuer Timer nachgewiesen.")
        return
    try:
        after = native.get_timers(host)
    except (MetzError, OSError) as exc:
        raise MetzError(f"Timer-ID {timer_id} gemeldet, Kontrolle fehlgeschlagen: {exc}. "
                        "Mit timer prüfen, nicht erneut anlegen.") from exc
    match = next((timer for timer in after if timer.timer_id == timer_id), None)
    if match is None:
        print("Timer noch nicht in der Liste bestätigt. Mit timer erneut prüfen.")
        return
    print(f"Timer {match.timer_id} vorhanden: {match.title or '–'} "
          f"(Programm {match.program}, {datetime.fromtimestamp(match.start):%d.%m. %H:%M:%S} "
          f"bis {datetime.fromtimestamp(match.end):%d.%m. %H:%M:%S}).")
    if (match.start, match.end) != (start, start + duration * 60):
        print("Zeitfenster weicht vom Auftrag ab; Vor-/Nachlauf oder Rundung prüfen.")


def delete_test_timer(host, timer_id):
    if not 1 <= timer_id <= 0xFFFFFFFF:
        raise ValueError("Ungültige Timer-ID")
    before = native.get_timers(host)
    timer = next((entry for entry in before if entry.timer_id == timer_id), None)
    if timer is None or timer.start <= time.time():
        raise ValueError("Nur vorhandene, zukünftige Timer können mit diesem Testbefehl gelöscht werden.")
    print(f"Timer {timer_id}: {timer.title or '–'} · Programm {timer.program} · "
          f"{datetime.fromtimestamp(timer.start):%d.%m.%Y %H:%M:%S}")
    if input("Diesen Timer wirklich löschen? [ja/N] ").strip().lower() != "ja":
        print("Abgebrochen.")
        return
    # Re-check the exact entry after the operator confirms; never stop a live recording.
    current = native.get_timers(host)
    if timer not in current or timer.start <= time.time():
        raise ValueError("Timer hat sich geändert oder bereits begonnen; das Löschen ist gesperrt.")
    try:
        native.delete_timer(host, timer_id, trace=print)
    except (MetzError, OSError) as exc:
        raise MetzError(f"{exc}. Timerliste prüfen, nicht blind erneut löschen.") from exc
    try:
        after = native.get_timers(host)
    except (MetzError, OSError) as exc:
        raise MetzError(f"Löschen vom TV bestätigt, Kontrolle fehlgeschlagen: {exc}. "
                        "Mit timer prüfen, nicht erneut löschen.") from exc
    if any(entry.timer_id == timer_id for entry in after):
        print("Timer weiterhin in der Liste; Ergebnis noch nicht bestätigt.")
    else:
        print(f"Timer {timer_id} ist nicht mehr in der Timerliste.")


def command(tv, mac, line):
    cmd = line.lower().split()
    if not cmd:
        return
    if cmd == ["?"]:
        print(HELP)
    elif cmd == ["status"]:
        def show_raw(body):
            stamp = datetime.now().astimezone().isoformat(timespec="seconds")
            print(f"[{stamp}] SOAP-Rohantwort GetDeviceList ({len(body)} Bytes):")
            print(body.decode("utf-8", errors="backslashreplace"))

        state = tv.status(on_response=show_raw)
        print(f"PowerState={state.power}   ActiveDevice={state.active}")
        for number, name in state.sources.items():
            print("*" if number == state.active else " ", number, name)
    elif cmd[0] == "epgliste":
        if len(cmd) > 3 or not all(item.isdecimal() for item in cmd[1:]):
            raise ValueError("Verwendung: epgliste [Sender-ID] [Stunden]")
        hours = int(cmd[2]) if len(cmd) == 3 else 6
        if not 1 <= hours <= 24:
            raise ValueError("Bitte 1 bis 24 Stunden angeben.")
        station = int(cmd[1]) if len(cmd) > 1 else native.get_station_id(tv.host)
        show_schedule(tv.host, station, hours)
    elif cmd[0] in ("epginfo", "epgdetail"):
        if len(cmd) == 1:
            station = native.get_station_id(tv.host)
        elif len(cmd) == 2 and cmd[1].isdecimal():
            station = int(cmd[1])
        else:
            raise ValueError(f"Verwendung: {cmd[0]} [Sender-ID]")
        show_epg(tv.host, station, details=cmd[0] == "epgdetail")
    elif cmd[0] == "timeranlegen":
        if len(cmd) != 4 or not all(cmd[i].isascii() and cmd[i].isdecimal() for i in (1, 3)):
            raise ValueError("Verwendung: timeranlegen <Sender-ID> <+Minuten|ISO-Zeit> <Dauer Minuten>")
        create_test_timer(tv.host, int(cmd[1]), _timer_start(cmd[2]), int(cmd[3]))
    elif cmd[0] in ("timerloeschen", "timerlöschen"):
        if len(cmd) != 2 or not (cmd[1].isascii() and cmd[1].isdecimal()):
            raise ValueError("Verwendung: timerloeschen <Timer-ID>")
        delete_test_timer(tv.host, int(cmd[1]))
    elif cmd == ["aufnahmen"]:
        directory = discover_directory(tv.host)
        recordings = list_recordings(tv.host, directory)
        print(f"{len(recordings)} Aufnahmen im MetzPVR-Archiv")
        for folder, entry in recordings:
            date = entry.date.replace("T", " ", 1) if entry.date else "–"
            print(f"{date} · {entry.duration or '–'} · {entry.title} ({folder})")
    elif cmd == ["archivstatus"]:
        directory = discover_directory(tv.host)
        print("Media Server verfügbar:", directory.service_type)
    elif cmd[0] == "archiv":
        if len(cmd) > 2:
            raise ValueError("Verwendung: archiv [ID]")
        directory = discover_directory(tv.host)
        # Object IDs are case-sensitive and taken from the original argument.
        object_id = line.split(maxsplit=1)[1] if len(cmd) == 2 else "0"
        entries = browse(tv.host, directory, object_id)
        print(f"{len(entries)} Einträge in Archiv-ID {object_id}")
        for entry in entries:
            prefix = "Ordner" if entry.kind == "container" else "Datei"
            extra = " · ".join(value for value in (entry.date, entry.duration) if value)
            print(f"{prefix} [{entry.object_id}]: {entry.title}" + (f" · {extra}" if extra else ""))
    elif cmd == ["timer"]:
        timers = native.get_timers(tv.host, trace=print)
        if not timers:
            print("Keine Timer hinterlegt.")
        for timer in timers:
            start = datetime.fromtimestamp(timer.start)
            end = datetime.fromtimestamp(timer.end)
            print(f"Timer {timer.timer_id} · {start:%d.%m.%Y %H:%M} bis {end:%d.%m.%Y %H:%M}"
                  f" · Programm {timer.program} · Event-ID {timer.event_id}")
            if timer.logo:
                print(f"  Sender: {timer.logo} (vom TV gemeldet)")
            print(f"  {timer.title or '–'}" + (f" – {timer.short}" if timer.short else ""))
    elif cmd == ["senderliste"]:
        export_stations(tv.host)
    elif cmd == ["sender"]:
        station = native.get_station_id(tv.host, trace=print)
        print(f"Sender-ID im Hauptbild: {station} (0x{station:04X})")
    elif cmd[0] == "sender":
        if len(cmd) != 2 or not cmd[1].isdecimal():
            raise ValueError("Verwendung: sender oder sender <Sender-ID>")
        target = int(cmd[1])
        native.tune_station(tv.host, target)
        print(f"TV hat die Wahl von ID {target} bestätigt. Prüfe Hauptbild …")
        time.sleep(2)
        actual = native.get_station_id(tv.host)
        show_station(actual)
        if actual != target:
            print("Ziel noch nicht bestätigt. Mit sender erneut prüfen.")
    elif cmd == ["voltest"]:
        print(f"Lautstärke: {native.get_volume(tv.host, trace=print)} %")
    elif cmd[0] in ("lautstärke", "lautstaerke", "vol"):
        if len(cmd) == 1:
            print(f"Lautstärke: {native.get_volume(tv.host)} %")
        elif len(cmd) == 2 and cmd[1].isdecimal():
            target = int(cmd[1])
            actual = native.set_volume(tv.host, target)
            print(f"Angefordert: {target} %, TV meldet: {actual} %")
        else:
            raise ValueError("Verwendung: vol oder vol <0–100>")
    elif cmd == ["funktionen"]:
        for number in functions(tv.host):
            label = FUNCTION_NAMES.get(number, "unbekannt (gesperrt)")
            if number in UNCONFIRMED:
                label += " (noch nicht am Gerät bestätigt)"
            print(f"{number:2}  {label}")
    elif len(cmd) == 2 and cmd[0] == "funktion" and cmd[1].isdecimal():
        execute(tv.host, int(cmd[1]))
    elif cmd == ["ein"]:
        send_wake(mac)
    elif cmd == ["boot"]:
        boot(tv, mac)
    elif len(cmd) == 2 and cmd[0] == "hdmi":
        if cmd[1] not in ("1", "2", "3", "4", "5", "6"):
            raise ValueError("HDMI-Port 1–6 angeben, z. B. hdmi 1.")
        port = int(cmd[1])
        reply = native.mecari(tv.host, 0x00E4, bytes([port]), trace=print)
        if len(reply) != 9:
            raise MetzError("Unerwartete Länge der HDMI-Antwort")
        if reply[7:] != bytes(2):
            raise MetzError(f"HDMI-Wahl abgelehnt (Status {reply[7:].hex(' ')})")
        print(f"TV bestätigt HDMI {port}. Einschalten des Zuspielers am Gerät prüfen.")
    elif len(cmd) == 2 and cmd[0] == "quelle" and cmd[1].isdecimal():
        number = int(cmd[1])
        if number not in tv.status().sources:
            raise ValueError("Unbekannte Quelle. Mit status die IDs anzeigen.")
        tv.select(number)
        print("Quellenwahl gesendet.")
    elif len(cmd) == 1 and ALIASES.get(cmd[0], cmd[0]) in KEYS:
        tv.key(ALIASES.get(cmd[0], cmd[0]))
        print("Taste gesendet.")
    else:
        print("Unbekannte Eingabe. Hilfe mit ?")


# Im Projektverzeichnis mit den LAN-Adressen des Fernsehers starten, z. B.:
# python3 tools/metz_test.py 192.0.2.1 --mac 02:00:00:00:00:01
# Ohne --mac entfällt Wake-on-LAN. Der Start selbst sendet keine Befehle.
# Mit „status“ die Quellen prüfen. Beim Topas wählt „quelle 16“ HDMI 1
# und „quelle 0“ wechselt zurück zum internen Tuner.
# „funktionen“ liest die IDs über TCP-Port 1938 aus, ohne sie auszuführen.
# „funktion 9“ öffnet das Bildformat-Menü. Nur bekannte und vom TV gemeldete IDs sind zulässig.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip", type=IPv4Address)
    parser.add_argument("--mac", type=normalize_mac)
    args = parser.parse_args()
    if sys.stdin.isatty():
        try:
            import readline  # Enables editing and session history for input().
        except ImportError:
            pass
        else:
            print("↑/↓ Befehlsverlauf dieser Sitzung · ←/→ Bearbeiten · Enter ausführen")
    tv = Client(args.ip)
    print(HELP)
    while True:
        try:
            line = input("Metz> ").strip()
            if line.lower() == "q":
                break
            command(tv, args.mac, line)
        except (MetzError, ArchiveError, OSError, ValueError) as exc:
            print("Fehler:", exc)
        except (KeyboardInterrupt, EOFError):
            print()
            break


if __name__ == "__main__":
    main()
