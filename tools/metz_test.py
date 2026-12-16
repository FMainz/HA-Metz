"""Interaktive Einzeltests für Metz Classic, ohne Home Assistant."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import subprocess
import time
from ipaddress import IPv4Address
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components/metz"))
from client import Client, KEYS, MetzError
import mecari as native
from mecari import KNOWN, functions
from wol import normalize_mac, wake

HELP = """status       Quellen anzeigen (* = aktiv)
quelle 16    Quelle anhand ihrer dezimalen ID wählen
+ / -        Lautstärke erhöhen / verringern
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
    print(f"{number} – {KNOWN[number]} gesendet. Wirkung am TV prüfen.")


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
# menu                   Öffnet das Menü.
# up/down/left/right     Navigieren im Menü, ok bestätigt die Auswahl.
# back / exit            Zurück / Menü verlassen.
# aus / ein              Mit LAN-MAC-Adresse „Fernseher ein/aus“, sonst nur „Ausschalten“.
# status                 „Status aktualisieren“ fragt auch die Quellen ab. Die Ergebnisse
#                        erscheinen im Media Player und in der Auswahl „Eingangsquelle“.
# ? / q                  Hilfe und Beenden sind nur im Terminal verfügbar.
def command(tv, mac, line):
    cmd = line.lower().split()
    if not cmd:
        return
    if cmd == ["?"]:
        print(HELP)
    elif cmd == ["status"]:
        state = tv.status()
        print(f"PowerState={state.power}   ActiveDevice={state.active}")
        for number, name in state.sources.items():
            print("*" if number == state.active else " ", number, name)
    elif cmd == ["funktionen"]:
        for number in functions(tv.host):
            print(f"{number:2}  {KNOWN.get(number, 'unbekannt (gesperrt)')}")
    elif len(cmd) == 2 and cmd[0] == "funktion" and cmd[1].isdecimal():
        execute(tv.host, int(cmd[1]))
    elif cmd == ["ein"]:
        send_wake(mac)
    elif cmd == ["boot"]:
        boot(tv, mac)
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
# „funktion 9“ öffnet das Bildformat-Menü. Freigegeben sind nur die IDs
# 9, 11, 22, 28, 31, 39, 43 und 44, sofern der TV sie aktuell meldet.
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip", type=IPv4Address)
    parser.add_argument("--mac", type=normalize_mac)
    args = parser.parse_args()
    tv = Client(args.ip)
    print(HELP)
    while True:
        try:
            line = input("Metz> ").strip()
            if line.lower() == "q":
                break
            command(tv, args.mac, line)
        except (MetzError, OSError, ValueError) as exc:
            print("Fehler:", exc)
        except (KeyboardInterrupt, EOFError):
            print()
            break


if __name__ == "__main__":
    main()
