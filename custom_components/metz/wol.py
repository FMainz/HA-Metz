"""Standalone Wake-on-LAN sender for the local broadcast domain."""
import argparse
import re
import socket


def normalize_mac(value):
    compact = value.strip().replace(":", "").replace("-", "")
    if not re.fullmatch(r"[a-fA-F0-9]{12}", compact):
        raise ValueError("Invalid MAC address")
    address = bytes.fromhex(compact)
    if not any(address) or address[0] & 1:
        raise ValueError("Expected a unicast MAC address")
    return address.hex(":")


def wake(mac):
    address = bytes.fromhex(normalize_mac(mac).replace(":", ""))
    packet = b"\xff" * 6 + address * 16
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, ("255.255.255.255", 9))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Metz Wake-on-LAN")
    parser.add_argument("mac", type=normalize_mac)
    args = parser.parse_args()
    try:
        wake(args.mac)
    except OSError as exc:
        parser.exit(1, f"Wake-on-LAN: {exc}\n")
    print("Magic Packet gesendet. Einschalten am Fernseher prüfen.")
