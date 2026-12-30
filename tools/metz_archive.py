"""Read-only UPnP ContentDirectory discovery and metadata browsing for Metz TVs.

Experimental console tool; never opens or downloads a media resource.
"""
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
import socket
from time import monotonic
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

MAX_XML = 2 * 1024**2
PAGE_SIZE = 100
MAX_PAGES = 30
CD_PREFIX = "urn:schemas-upnp-org:service:ContentDirectory:"
MS_PREFIX = "urn:schemas-upnp-org:device:MediaServer:"
SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
DC_NS = "http://purl.org/dc/elements/1.1/"
UPNP_NS = "urn:schemas-upnp-org:metadata-1-0/upnp/"
DIDL_NS = "urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"


class ArchiveError(RuntimeError):
    """The TV archive is unavailable or returned invalid metadata."""


@dataclass(frozen=True)
class Directory:
    service_type: str
    control_url: str


@dataclass(frozen=True)
class Entry:
    object_id: str
    title: str
    kind: str
    date: str = ""
    duration: str = ""
    media_class: str = ""


def _local_url(url, host):
    u = urlsplit(url)
    if u.scheme != "http" or u.hostname != host or u.username or u.password or u.fragment:
        raise ArchiveError("Abweichende UPnP-Adresse verworfen.")
    return u


def _xml(raw):
    if len(raw) > MAX_XML:
        raise ArchiveError("UPnP-Antwort zu groß.")
    forbidden = b"<!DOCTYPE" if isinstance(raw, bytes) else "<!DOCTYPE"
    if forbidden in raw.upper():
        raise ArchiveError("XML-Dokumenttyp nicht zulässig.")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ArchiveError("Ungültige UPnP-XML-Antwort.") from exc


def _http(host, url, method="GET", body=None, headers=None):
    u = _local_url(url, host)
    conn = HTTPConnection(host, u.port or 80, timeout=5)
    try:
        conn.request(method, (u.path or "/") + ("?" + u.query if u.query else ""),
                     body=body, headers=headers or {})
        response = conn.getresponse()
        raw = response.read(MAX_XML + 1)
        if len(raw) > MAX_XML:
            raise ArchiveError("UPnP-Antwort zu groß.")
        if response.status != 200:
            raise ArchiveError(f"UPnP meldet HTTP {response.status}.")
        return raw
    except (OSError, HTTPException, ValueError) as exc:
        raise ArchiveError(f"UPnP-Anfrage fehlgeschlagen: {exc}") from exc
    finally:
        conn.close()


def discover_locations(host, timeout=4):
    """Discover only this TV's SSDP responses; never trust a different peer."""
    host = str(IPv4Address(host))
    locations = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((host, 1900))
            local = route.getsockname()[0]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind((local, 0))
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(local))
            for dest in (host, "239.255.255.250"):
                request = (f"M-SEARCH * HTTP/1.1\r\nHOST: {dest}:1900\r\n"
                           'MAN: "ssdp:discover"\r\nMX: 2\r\nST: ssdp:all\r\n\r\n')
                sock.sendto(request.encode("ascii"), (dest, 1900))
            deadline = monotonic() + timeout
            while (remaining := deadline - monotonic()) > 0:
                sock.settimeout(remaining)
                try:
                    data, peer = sock.recvfrom(8192)
                except TimeoutError:
                    break
                if peer[0] != host:
                    continue
                for line in data.decode("latin1").splitlines():
                    key, _, value = line.partition(":")
                    if key.lower() == "location":
                        try:
                            _local_url(value.strip(), host)
                        except (ArchiveError, ValueError):
                            continue
                        locations.add(value.strip())
    except OSError as exc:
        raise ArchiveError(f"UPnP-Suche fehlgeschlagen: {exc}") from exc
    return sorted(locations)


def directory_from_description(data, location, host):
    root = _xml(data)
    base = root.findtext("{*}URLBase") or location
    for device in root.iterfind(".//{*}device"):
        if not (device.findtext("{*}deviceType") or "").startswith(MS_PREFIX):
            continue
        for service in device.findall("./{*}serviceList/{*}service"):
            kind = service.findtext("{*}serviceType") or ""
            control = service.findtext("{*}controlURL") or ""
            if kind.startswith(CD_PREFIX) and kind[len(CD_PREFIX):].isdecimal() and control:
                url = urljoin(base, control)
                _local_url(url, host)
                return Directory(kind, url)
    return None


def discover_directory(host):
    """Return a real ContentDirectory service or fail without waking the TV."""
    host = str(IPv4Address(host))
    locations = discover_locations(host)
    if not locations:
        raise ArchiveError("Keine UPnP-Antwort vom TV. TV möglicherweise im Standby.")
    readable = False
    for location in locations:
        try:
            directory = directory_from_description(_http(host, location), location, host)
        except (ArchiveError, ValueError):
            continue
        readable = True
        if directory is not None:
            return directory
    if not readable:
        raise ArchiveError("Keine UPnP-Gerätebeschreibung lesbar.")
    raise ArchiveError("Kein Media Server verfügbar. Am TV unter Netzwerk / Lokale Dienste / Media Server aktivieren.")


def _browse_body(directory, object_id, index):
    envelope = ET.Element(f"{{{SOAP_NS}}}Envelope")
    body = ET.SubElement(envelope, f"{{{SOAP_NS}}}Body")
    action = ET.SubElement(body, f"{{{directory.service_type}}}Browse")
    for tag, value in (("ObjectID", object_id), ("BrowseFlag", "BrowseDirectChildren"),
                       ("Filter", "*"), ("StartingIndex", str(index)),
                       ("RequestedCount", str(PAGE_SIZE)), ("SortCriteria", "")):
        ET.SubElement(action, tag).text = value
    return ET.tostring(envelope, encoding="utf-8", xml_declaration=True)


def parse_browse(raw):
    root = _xml(raw)
    result = root.findtext(".//{*}Result")
    if result is None:
        raise ArchiveError("UPnP Browse enthält keine Metadaten.")
    try:
        returned = int(root.findtext(".//{*}NumberReturned"))
        total = int(root.findtext(".//{*}TotalMatches"))
    except (ValueError, TypeError) as exc:
        raise ArchiveError("Ungültige Anzahl in UPnP Browse.") from exc
    if not 0 <= returned <= total:
        raise ArchiveError("Widersprüchliche Anzahl in UPnP Browse.")
    entries = []
    for node in _xml(result) if result.strip() else []:
        tag = node.tag.rsplit("}", 1)[-1]
        if tag not in ("container", "item") or not node.get("id"):
            raise ArchiveError("Unbekannter UPnP-Archiveintrag.")
        resource = node.find(f"{{{DIDL_NS}}}res")
        entries.append(Entry(node.get("id"), node.findtext(f"{{{DC_NS}}}title") or "–", tag,
                             node.findtext(f"{{{DC_NS}}}date") or "",
                             resource.get("duration", "") if resource is not None else "",
                             node.findtext(f"{{{UPNP_NS}}}class") or ""))
    if len(entries) != returned:
        raise ArchiveError("UPnP Browse: Anzahl stimmt nicht mit Metadaten überein.")
    return entries, returned, total


def browse(host, directory, object_id="0"):
    """Browse one container in bounded pages, returning metadata only."""
    if not isinstance(object_id, str) or not object_id or len(object_id) > 1024:
        raise ArchiveError("Ungültige Archiv-ID.")
    entries = []
    for _ in range(MAX_PAGES):
        raw = _http(host, directory.control_url, "POST", _browse_body(directory, object_id, len(entries)),
                    {"Content-Type": 'text/xml; charset="utf-8"',
                     "SOAPAction": f'"{directory.service_type}#Browse"'})
        page, count, total = parse_browse(raw)
        entries.extend(page)
        if len(entries) >= total:
            return entries
        if not count:
            raise ArchiveError("UPnP Browse liefert unvollständiges Archiv.")
    raise ArchiveError("UPnP-Archiv überschreitet die Abfragegrenze.")


def list_recordings(host, directory):
    """List metadata only below recognised MetzPVR roots, not TV/Radio."""
    roots = [entry for entry in browse(host, directory)
             if entry.kind == "container" and entry.title.strip().casefold().startswith("metzpvr")]
    if not roots:
        raise ArchiveError("Kein MetzPVR-Ordner gefunden. Verzeichnisse mit 'archiv' prüfen.")
    pending = [(entry.object_id, entry.title, 0) for entry in roots]
    visited = set()
    recordings = []
    while pending:
        object_id, path, depth = pending.pop()
        if object_id in visited:
            continue
        if len(visited) >= 100 or depth > 8:
            raise ArchiveError("MetzPVR-Verzeichnisstruktur überschreitet die Abfragegrenze.")
        visited.add(object_id)
        for entry in browse(host, directory, object_id):
            if entry.kind == "container":
                pending.append((entry.object_id, path + " / " + entry.title, depth + 1))
            else:
                recordings.append((path, entry))
    return sorted(recordings, key=lambda record: (record[1].date, record[1].title), reverse=True)
