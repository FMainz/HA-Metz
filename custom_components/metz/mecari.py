"""Metz native commands. See LICENSE."""
import socket
import struct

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


# Zuordnungen aus solaris256/metz-desktop-remote, am Topas 65TY91 geprüft.
KNOWN = {
    9: "Bildformat", 11: "Sleep-Timer", 22: "Bildschirm aus",
    28: "Toneinstellungen", 31: "Equalizer", 39: "Bildeinstellungen",
    43: "Lautsprechermenü", 44: "Demo-Menü",
}


def mecari(host, code, payload=b""):
    with socket.create_connection((host, 1938), timeout=4) as sock:
        sock.sendall(struct.pack(">I5sH", 7 + len(payload), bytes.fromhex("0147000001"), code) + payload)
        with sock.makefile("rb") as stream:
            if frame(stream)[1:2] != bytes([0xFD]):
                raise MetzError("Abfrage auf Port 1938 nicht bestätigt")
            return frame(stream)


def functions(host):
    reply = mecari(host, 0x006D)
    if len(reply) < 9 or (len(reply) - 9) % 4:
        raise MetzError(f"Unerwartetes Antwortformat ({len(reply)} Bytes)")
    return [value for value, in struct.iter_unpack(">I", reply[9:])]


def execute(host, number):
    if number not in KNOWN:
        raise MetzError("Unbekannte Funktions-ID gesperrt.")
    # Vor jedem Aufruf die vom TV über TCP-Port 1938 gemeldeten IDs prüfen.
    if number not in functions(host):
        raise MetzError("Diese Funktion wird vom TV nicht gemeldet.")
    # Bei Menüaufrufen bestätigt die Antwort keine Änderung der Einstellung.
    mecari(host, 0x006C, struct.pack(">I", number))
