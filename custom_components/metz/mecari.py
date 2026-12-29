"""Metz native commands. See LICENSE."""
from itertools import count
import socket
import struct
from time import monotonic
from typing import NamedTuple

if __package__:
    from .client import MetzError
else:
    from client import MetzError


def frame(stream):
    def read(size):
        data = stream.read(size)
        if len(data) != size:
            raise MetzError("Unvollständige Antwort auf Port 1938")
        return data

    size = int.from_bytes(read(4), "big")
    if not 0 < size <= 65536:
        raise MetzError(f"Unerwartete Nachrichtenlänge: {size}")
    return read(size)


# Original shortcuts from metz-desktop-remote, extended with on-device tests.
FUNCTION_NAMES = {
    9: "Bildformat", 11: "Sleep-Timer", 22: "Bildschirm aus",
    28: "Toneinstellungen", 31: "Equalizer", 39: "Bildeinstellungen",
    43: "Lautsprechermenü", 44: "Demo-Menü",
    1: "Mediaplayer – Videos", 2: "Mediaplayer – Fotos",
    3: "Mediaplayer – Musik", 4: "Aufnahme-Archiv", 5: "Mediaplayer – Alle Medien",
    6: "Aufnahmetimer", 8: "Dateimanager", 10: "Untertitel",
    12: "Automatische Einschaltzeit", 13: "Automatische Ausschaltzeit",
    14: "Kindersicherung", 15: "TV-Betrieb", 16: "DVB-Radio",
    17: "Internetradio", 18: "AV-Anschlüsse", 19: "USB-Gerät abmelden",
    20: "Bedienungsanleitung", 24: "CEC-Gerätemenü", 25: "CEC-Einstellungen",
    26: "CEC-Medienmenü", 27: "CEC-Kontextmenü", 30: "Server-Standby",
    32: "3D-Konfiguration", 37: "OLED-Klartextdisplay ein/aus",
}

# Topas 65TY91, V2.33A: 26/27 had no visible effect on Google TV,
# 30 returned 01 04 in TV mode, 32 had no visible effect.
# A successful reply alone does not establish support on the HDMI device.
UNCONFIRMED = frozenset({26, 27, 30, 32})

_counter = count(1)


def _trace_reply(sock, stream, trace, *, limit=65536, timeout=15):
    start = monotonic()
    data = bytearray()
    needed = 4
    try:
        while len(data) < needed:
            remaining = timeout - (monotonic() - start)
            if remaining <= 0:
                raise TimeoutError
            sock.settimeout(remaining)
            chunk = stream.read1(needed - len(data))
            if not chunk:
                raise MetzError("TV hat die Verbindung geschlossen")
            data.extend(chunk)
            if len(data) == 4:
                size = int.from_bytes(data, "big")
                if not 0 < size <= limit:
                    raise MetzError(f"Unerwartete Nachrichtenlänge: {size}")
                needed += size
        return bytes(data[4:])
    finally:
        trace(f"Nach ACK: {len(data)} von {needed} Bytes in "
              f"{monotonic() - start:.3f} s (inkl. Längenfeld), Hex: {data[:32].hex(' ') or '–'}")


def mecari(host, code, payload=b"", *, trace=None):
    sequence = next(_counter) & 0xFFFF
    tag = struct.pack(">HBH", sequence, 1, code)
    request = bytes([1, 0x47]) + tag + payload
    stage = "Verbindungsaufbau"
    try:
        with socket.create_connection((host, 1938), timeout=4) as sock:
            stage = "Senden"
            sock.sendall(struct.pack(">I", len(request)) + request)
            with sock.makefile("rb") as stream:
                stage = "Empfangsbestätigung (ACK)"
                ack = frame(stream)
                if ack == bytes([1, 0xFE]) + tag:
                    raise MetzError(f"TV lehnt Befehl 0x{code:04X} ab (NACK)")
                if ack != bytes([1, 0xFD]) + tag:
                    raise MetzError(f"Unerwartete Bestätigung: {ack[:16].hex(' ')}")
                stage = "Antwort nach erfolgreichem ACK"
                if code in (0x00EA, 0x0099):
                    label = "Senderliste" if code == 0x00EA else "EPG-Programm"
                    stage = f"{label} nach ACK"
                    log = trace or (lambda message: None)
                    log(f"ACK erhalten. Empfange {label} (maximal 30 s) …")
                    reply = _trace_reply(sock, stream, log, limit=8 * 1024**2, timeout=30)
                elif trace is None:
                    reply = frame(stream)
                else:
                    trace(f"ACK erhalten, Zähler {sequence}. Warte bis zu 15 s auf Antwort …")
                    reply = _trace_reply(sock, stream, trace)
                if not reply.startswith(bytes([1, 0x11]) + tag):
                    raise MetzError(f"Unerwartete Antwort: {reply[:16].hex(' ')}")
                return reply
    except TimeoutError as exc:
        raise MetzError(
            f"Timeout bei {stage} (TCP 1938, Befehl 0x{code:04X}, Zähler {sequence})"
        ) from exc


class NowNext(NamedTuple):
    title: str
    minutes: int
    start_utc: int
    next_title: str
    next_minutes: int


class EpgDetails(NamedTuple):
    short: str
    long: str
    next_short: str
    next_long: str


def _epg_data(host, station_id, *, code, trace, window=b""):
    if type(station_id) is not int or not 1 <= station_id <= 65535:
        raise ValueError("Sender-ID muss zwischen 1 und 65535 liegen.")
    fmt = ">HH" if code == 0x0095 else ">BH"
    reply = mecari(host, code, struct.pack(fmt, 1, station_id) + window, trace=trace)
    if len(reply) < 9:
        raise MetzError("Unvollständige EPG-Antwort")
    if reply[7:9] != bytes(2):
        raise MetzError(f"EPG für Sender-ID {station_id}: TV meldet Fehler "
                        f"(Befehl 0x{code:04X}, Status {reply[7:9].hex(' ')})")
    if len(reply) < 10 or reply[9] != 1:
        raise MetzError("Fehlende oder unbekannte EPG-Formatversion")
    if len(reply) == 10:
        raise MetzError("Keine EPG-Daten für diesen Sender")
    if reply[10:12] != struct.pack(">H", station_id):
        raise MetzError("Fehlende oder abweichende Sender-ID in EPG-Antwort")
    return reply[12:]


class EpgEvent(NamedTuple):
    event_id: int
    start_utc: int
    end_utc: int
    flags: int
    themes: bytes
    title: str
    short: str
    long: str


def get_epg_events(host, station_id, start, end, *, trace=None):
    """Read a time window in Unix seconds without switching channels."""
    if not (type(start) is int and type(end) is int and 0 <= start < end <= 0xFFFFFFFF):
        raise ValueError("Ungültiges EPG-Zeitfenster")
    data = _epg_data(host, station_id, code=0x0099, trace=trace, window=struct.pack(">II", start, end))
    header = struct.Struct(">HIIB8s")
    events = []
    pos = 0
    while pos < len(data):
        if len(data) - pos < header.size:
            raise MetzError(f"Unvollständiger EPG-Eintrag bei Byte {pos}")
        values = header.unpack_from(data, pos)
        pos += header.size
        texts = []
        for _ in range(3):
            stop = data.find(b"\0", pos)
            if stop < 0:
                raise MetzError(f"Unvollständiger EPG-Text bei Byte {pos}")
            texts.append(data[pos:stop].decode("utf-8", "replace").strip())
            pos = stop + 1
        # The Topas also returns earlier programmes. Keep overlapping events
        # with their original start and end times, including the current one.
        event = EpgEvent(*values, *texts)
        if event.start_utc < end and event.end_utc > start:
            events.append(event)
    return sorted(events, key=lambda event: event.start_utc)


def get_epg_details(host, station_id, *, trace=None):
    data = _epg_data(host, station_id, code=0x0097, trace=trace)
    fields = data.split(b"\0")
    if len(fields) != 5 or fields[-1]:
        raise MetzError(f"Unerwartetes EPG-Detailformat ({len(data)} Bytes)")
    return EpgDetails(*(field.decode("utf-8", "replace").strip() for field in fields[:4]))


def get_now_next(host, station_id, *, trace=None):
    """Query one station by unique ID without tuning the TV."""
    data = _epg_data(host, station_id, code=0x0095, trace=trace)
    now, sep, rest = data.partition(b"\0")
    if not sep or len(rest) < 6:
        raise MetzError("Unvollständige EPG-Daten zur laufenden Sendung")
    minutes, start = struct.unpack_from(">HI", rest)
    following, sep, tail = rest[6:].partition(b"\0")
    if not sep or len(tail) != 2:
        raise MetzError(f"Unerwartetes EPG-Ende: {data[-16:].hex(' ')}")
    return NowNext(now.decode("utf-8", "replace"), minutes, start,
                   following.decode("utf-8", "replace"), int.from_bytes(tail, "big"))


class TimerEntry(NamedTuple):
    timer_id: int
    event_id: int
    start: int
    end: int
    program: int
    logo: str
    themes: bytes
    title: str
    short: str


def get_timers(host, *, trace=None):
    """Read existing timers, including the Topas empty-list response."""
    data = mecari(host, 0x00F5, trace=trace)[7:]
    # Observed on Topas 65TY91 V2.33A before and after a direct recording.
    # Only match the complete two-byte reply for this command.
    if data == b"\x01\xff":
        if trace:
            trace("Timerstatus 01 ff (als leere Liste interpretiert)")
        return []
    # Topas V2.33A prefixes successful lists with two status bytes.
    # Other versions may start directly with the format version.
    if data.startswith(b"\x00\x00"):
        data = data[2:]
    if data[:1] != b"\x01":
        raise MetzError(f"Unbekanntes Timerformat ({len(data)} Datenbytes)")
    header = struct.Struct(">IHIIH")
    pos = 1
    timers = []

    def read_text():
        nonlocal pos
        end = data.find(b"\0", pos)
        if end < 0:
            raise MetzError(f"Unvollständiger Timertext bei Byte {pos}")
        value = data[pos:end].decode("utf-8", "replace")
        pos = end + 1
        return value

    while pos < len(data):
        if len(data) - pos < header.size:
            raise MetzError(f"Unvollständiger Timer bei Byte {pos}")
        fields = header.unpack_from(data, pos)
        pos += header.size
        logo = read_text()
        themes = data[pos:pos + 8]
        if len(themes) != 8:
            raise MetzError("Unvollständige Timer-Themencodes")
        pos += 8
        timers.append(TimerEntry(*fields, logo, themes, read_text(), read_text()))
    return sorted(timers, key=lambda timer: timer.start)


def _timer_response(reply, length, action):
    """Check the status and exact payload length, not just the transport ACK."""
    data = reply[7:]
    if len(data) < 2:
        raise MetzError(f"{action}: unvollständige Timerantwort")
    if data[:2] != bytes(2):
        raise MetzError(f"{action}: TV meldet Fehler (Status {data[:2].hex(' ')})")
    if len(data) != length:
        raise MetzError(f"{action}: unerwartete Timerantwort ({len(data)} Datenbytes)")
    return data[2:]


def create_timer(host, station_id, start_utc, duration_minutes, *, trace=None):
    """Create one timer (MGF6XX V1.1.10, 4.11, 0x0098).

    A timeout is ambiguous: consult get_timers before attempting a retry.
    """
    if not (type(station_id) is int and 1 <= station_id <= 0xFFFF):
        raise ValueError("Ungültige Sender-ID")
    if not (type(start_utc) is int and 1 <= start_utc <= 0xFFFFFFFF):
        raise ValueError("Ungültiger UTC-Startzeitpunkt")
    if not (type(duration_minutes) is int and 1 <= duration_minutes <= 0xFFFF
            and start_utc + duration_minutes * 60 <= 0xFFFFFFFF):
        raise ValueError("Ungültige Aufnahmedauer")
    payload = struct.pack(">BHIH", 1, station_id, start_utc, duration_minutes)
    reply = mecari(host, 0x0098, payload, trace=trace)
    return int.from_bytes(_timer_response(reply, 6, "Timer anlegen"), "big")


def delete_timer(host, timer_id, *, trace=None):
    """Delete the specifically selected timer (MGF6XX V1.1.10, 4.14, 0x009B)."""
    if not (type(timer_id) is int and 1 <= timer_id <= 0xFFFFFFFF):
        raise ValueError("Ungültige Timer-ID")
    reply = mecari(host, 0x009B, struct.pack(">BI", 1, timer_id), trace=trace)
    _timer_response(reply, 2, "Timer löschen")


def get_station_list(host, *, trace=None):
    """Export the TV's MST50 file without changing the tuned station."""
    reply = mecari(host, 0x00EA, trace=trace)
    if len(reply) < 9:
        raise MetzError("Unvollständige Antwort beim Senderlistenexport")
    if reply[7] or reply[8]:
        raise MetzError(f"Senderlistenexport abgelehnt (Status {reply[7:9].hex(' ')})")
    if len(reply) == 9:
        raise MetzError("TV meldet Erfolg, liefert aber keine Senderlistendaten")
    return reply[9:]


def _volume_reply(reply, code):
    # Use the declared frame length. The manual's byte numbering has gaps.
    if len(reply) != 9 or reply[:2] != bytes([1, 0x11]) or reply[4:7] != struct.pack(">BH", 1, code):
        raise MetzError(f"Unerwartete Lautstärkeantwort ({len(reply)} Bytes): {reply[:16].hex(' ')}")
    percent, error = reply[7:]
    if error:
        raise MetzError(f"Lautstärke: TV meldet Fehler 0x{error:02X}")
    if percent > 100:
        raise MetzError(f"Ungültige Lautstärke vom TV: {percent} %")
    return percent


def get_volume(host, *, trace=None):
    """Return the current volume in percent without changing it."""
    return _volume_reply(mecari(host, 0x0004, trace=trace), 0x0004)


def set_volume(host, percent):
    """Return the volume reported by the TV after the request."""
    if type(percent) is not int or not 0 <= percent <= 100:
        raise ValueError("Lautstärke muss eine ganze Zahl von 0 bis 100 sein.")
    return _volume_reply(mecari(host, 0x0003, bytes([percent])), 0x0003)


def tune_station(host, station_id):
    """Request a main-picture change using the TV's unique station ID."""
    if type(station_id) is not int or not 1 <= station_id <= 65535:
        raise ValueError("Sender-ID muss zwischen 1 und 65535 liegen.")
    reply = mecari(host, 0x0096, struct.pack(">H", station_id))
    if len(reply) != 9:
        raise MetzError(f"Unerwartete Antwort zur Senderwahl: {reply[:16].hex(' ')}")
    if reply[7:] != bytes(2):
        raise MetzError(f"Senderwahl für ID {station_id} abgelehnt (Status {reply[7:].hex(' ')})")


def get_station_id(host, *, trace=None):
    """Read the main picture's unique station ID, not its channel number."""
    reply = mecari(host, 0x009A, trace=trace)
    data = reply[7:]
    if len(data) < 2:
        raise MetzError("Unvollständige Senderantwort")
    if data[0] or data[1]:
        raise MetzError(f"Senderabfrage: TV meldet Fehler ({data[:2].hex(' ')})")
    if len(data) < 4:
        raise MetzError("TV meldet Erfolg, aber keine vollständige Sender-ID")
    # No reliable mode field is specified. Keep any extra bytes for diagnostics.
    if trace and len(data) > 4:
        trace(f"Zusatzdaten (noch nicht zugeordnet): {data[4:20].hex(' ')}")
    return int.from_bytes(data[2:4], "big")


def functions(host):
    reply = mecari(host, 0x006D)
    if len(reply) < 9 or (len(reply) - 9) % 4:
        raise MetzError(f"Unerwartetes Antwortformat ({len(reply)} Bytes)")
    return [value for value, in struct.iter_unpack(">I", reply[9:])]


def execute(host, number):
    if number not in FUNCTION_NAMES:
        raise MetzError("Unbekannte Funktions-ID gesperrt.")
    # Vor jedem Aufruf die vom TV über TCP-Port 1938 gemeldeten IDs prüfen.
    if number not in functions(host):
        raise MetzError("Diese Funktion wird vom TV nicht gemeldet.")
    # Bei Menüaufrufen bestätigt die Antwort keine Änderung der Einstellung.
    reply = mecari(host, 0x006C, struct.pack(">I", number))
    if len(reply) != 9:
        raise MetzError("Unerwartete Antwort zur Sonderfunktion")
    if reply[7:] != bytes(2):
        reason = {2: "nicht unterstützt", 4: "im aktuellen Betriebszustand nicht verfügbar"}
        raise MetzError(f"Funktion {number}: {reason.get(reply[8], 'TV meldet Fehler')} "
                        f"(Status {reply[7:].hex(' ')})")
