"""Constants for the SportCity integration."""

from datetime import timedelta

DOMAIN = "sportcity"

# The integration that keeps the calendars up to date.
CALENDAR_SYNC = "calendar_sync"
CALENDAR_SYNC_CHANGED = "calendar_sync_changed"

CONF_SOURCE = "source_calendar"
CONF_TARGET = "target_calendar"
CONF_VENUES = "venues"
CONF_BUSY = "busy_calendars"
CONF_MARGIN = "margin_minutes"
DEFAULT_MARGIN = 30

RECOMMEND_DAYS = 13  # as many as the widget shows per club

SCAN_INTERVAL = timedelta(minutes=5)

# SportCity publishes 14 days of classes. Stay inside that, so a class that is not
# published yet is never mistaken for one that disappeared.
HORIZON = timedelta(days=12)
# How many checks in a row a known class must be absent before we say so.
MISSES_BEFORE_WARNING = 3

# Everything that can start an automation goes over this one event, with a "type".
EVENT = "sportcity_event"
SPOT_OPENED = "spot_opened"
CLASS_CANCELED = "class_canceled"
CLASS_MISSING = "class_missing"
BOOKING_ADDED = "booking_added"
EVENT_TYPES = (SPOT_OPENED, CLASS_CANCELED, CLASS_MISSING, BOOKING_ADDED)

CARD_URL = "/sportcity/sportcity-card.js"
