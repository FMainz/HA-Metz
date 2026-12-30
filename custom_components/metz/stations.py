"""MST50 station lists shared by HA and the offline export tool."""
from struct import unpack_from


def parse(data):
    """Read the observed layout, rejecting incomplete or unfamiliar records."""
    pos = 0

    def take(size):
        nonlocal pos
        end = pos + size
        if end > len(data):
            raise ValueError(f"Unvollständige Datei bei Byte {pos}")
        result = data[pos:end]
        pos = end
        return result

    def number():
        return int.from_bytes(take(2), "little")

    def name():
        length = take(1)[0]
        return take(length).rstrip(b"\0").decode("latin-1")

    if take(2) != b"\x00\x05":
        raise ValueError("Unbekannte Dateiversion")
    groups = []
    for kind, marker in (("TV", 3), ("Radio", 8)):
        stations = {}
        count = number()
        take(2)
        for _ in range(count):
            if take(3)[1:] != bytes((5, marker)):
                raise ValueError(f"Unbekannter {kind}-Eintrag bei Byte {pos - 3}")
            label = name()
            record = take(99)
            uid = unpack_from("<I", record, 95)[0]
            name()  # Zweiter Name im Export
            take(15)
            if uid in stations:
                raise ValueError(f"Doppelte {kind}-ID {uid}")
            stations[uid] = label
        groups.append((kind, stations))

    rows = []
    for kind, stations in groups:
        for _ in range(number()):
            title = name()
            count = number()
            take(2)
            # Der erste Eintrag ist im beobachteten Format Platz 0.
            for slot in range(count):
                uid = number()
                if not uid:
                    continue
                if uid not in stations:
                    raise ValueError(f"{title}, Platz {slot}: unbekannte ID {uid}")
                rows.append((kind, title, slot, uid, stations[uid]))
    if pos != len(data):
        raise ValueError(f"Unerwartete Zusatzdaten bei Byte {pos}")
    return rows
