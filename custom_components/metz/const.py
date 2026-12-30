"""Shared constants for the Metz integration."""
from homeassistant.const import Platform

DOMAIN = "metz"
PLATFORMS = [Platform.MEDIA_PLAYER, Platform.REMOTE, Platform.BUTTON, Platform.SELECT, Platform.NUMBER]

# Native station IDs and EPG action defaults.
STATION_ID_MIN = 1
STATION_ID_MAX = 0xFFFF
EPG_DEFAULT_HOURS = 6
EPG_MIN_HOURS = 1
EPG_MAX_HOURS = 24
EPG_DEFAULT_ONLY_WITH_DATA = False
