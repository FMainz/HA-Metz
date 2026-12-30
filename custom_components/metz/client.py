"""Metz Classic RCRService. Protocol reference: solaris256/metz-desktop-remote."""
import argparse
import re
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException
from ipaddress import IPv4Address
from xml.etree import ElementTree as ET

SERVICE = "urn:metz.de:service:RCRService:1"
PATH = "/services/rcr/control/RCRService"
MAX_RESPONSE_BYTES = 262144
_XML_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
KEYS = {
    **{str(i): i + 1 for i in range(10)},
    "f1": 12, "f2": 13, "f3": 14,
    "off": 51, "power": 11, "home": 48, "menu": 38, "epg": 37, "text": 36,
    "up": 23, "down": 24, "left": 25, "right": 26, "ok": 39,
    "vol_up": 27, "vol_down": 28, "help": 29, "pip": 30, "back": 33, "exit": 40, "mute": 35,
    "ch_down": 47, "ch_up": 46, "record": 45, "stop": 44, "play": 43, "forward": 42, "rewind": 41, "pause": 34, 
    "red": 22, "green": 21, "portal": 20, "yellow": 19, "blue": 18, "av": 49,
}


class MetzError(Exception):
    """Transport or protocol error."""


@dataclass
class Status:
    sources: dict[int, str]
    active: int | None
    power: int | None

    @property
    def is_on(self) -> bool | None:
        """Only 0 has been observed on the powered-on Topas 65TY91."""
        return True if self.power == 0 else None


def parse_status(fields):
    items = fields.get("DeviceList", "").rstrip(";").split(";")
    if items == [""]:
        items = []
    try:
        if "DeviceList" not in fields or len(items) % 2:
            raise ValueError
        sources = {}
        for raw, name in zip(items[::2], items[1::2]):
            number = int(raw, 16 if raw.lower().startswith("0x") else 10)
            sources[number] = name.strip() or str(number)
        return Status(sources, *(
            int(fields[key]) if fields.get(key) else None
            for key in ("ActiveDevice", "PowerState")
        ))
    except ValueError as exc:
        raise MetzError("Unexpected GetDeviceList response") from exc


class Client:
    """Blocking HTTP calls. Run in the HA executor."""

    def __init__(self, host: str | IPv4Address, *, source_address: str | IPv4Address | None = None):
        self.host = str(IPv4Address(host))
        # Optional local IPv4 bind on multi-NIC hosts; None uses OS routing.
        self.source_address = (str(IPv4Address(source_address)), 0) if source_address is not None else None

    def call(self, action, *, on_response=None, **args):
        if not isinstance(action, str) or not _XML_NAME.fullmatch(action):
            raise MetzError("Invalid SOAP action name")
        if any(not _XML_NAME.fullmatch(key) for key in args):
            raise MetzError("Invalid SOAP parameter name")
        try:
            params = "".join(f"<{key}>{int(value)}</{key}>" for key, value in args.items())
        except (TypeError, ValueError, OverflowError) as exc:
            raise MetzError("Invalid SOAP parameter value") from exc
        data = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            f'<s:Body><u:{action} xmlns:u="{SERVICE}">{params}</u:{action}>'
            '</s:Body></s:Envelope>'
        ).encode()
        conn = HTTPConnection(self.host, 49200, timeout=4, source_address=self.source_address)
        try:
            conn.request("POST", PATH, data, {
                "SOAPAction": f'"{SERVICE}#{action}"',
                "Content-Type": 'text/xml; charset="utf-8"', "Connection": "close",
            })
            response = conn.getresponse()
            if response.status != 200:
                raise MetzError(f"HTTP {response.status}")
            # Read one sentinel byte beyond the limit. A complete response
            # exactly at the limit is valid; never parse a truncated prefix.
            body = response.read(MAX_RESPONSE_BYTES + 1)
            if len(body) > MAX_RESPONSE_BYTES:
                raise MetzError(f"SOAP response exceeds {MAX_RESPONSE_BYTES} bytes")
            if on_response is not None:
                on_response(body)  # Optional diagnostic: original SOAP body before parsing.
            root = ET.fromstring(body)
            result = root.find(f".//{{{SERVICE}}}{action}Response")
            if result is None:
                raise MetzError(f"Missing {action}Response")
            return {e.tag.split("}")[-1]: (e.text or "").strip() for e in result}
        except (OSError, HTTPException, ET.ParseError) as exc:
            raise MetzError(str(exc)) from exc
        finally:
            conn.close()

    def status(self, *, on_response=None):
        return parse_status(self.call("GetDeviceList", on_response=on_response))

    def key(self, name: str) -> None:
        try:
            code = KEYS[name]
        except (KeyError, TypeError) as exc:
            raise MetzError(f"Unknown key: {name!r}") from exc
        self.call("SendKeyCode", KeyCode=code, DestinationDevice=0, ButtonHold=0)

    def select(self, number):
        self.call("SendKeyCode", KeyCode=255, DestinationDevice=number, ButtonHold=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Metz TV – nur Status abrufen")
    parser.add_argument("ip", type=IPv4Address)
    options = parser.parse_args()
    try:
        fields = Client(options.ip).call("GetDeviceList")
        print(fields)
        print(parse_status(fields))
    except MetzError as error:
        parser.exit(1, f"Metz: {error}\n")
