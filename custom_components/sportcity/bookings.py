"""Reads the SportCity app's calendar items and decides what should happen to them.

No network and no side effects. Only items with a SportCity class link are ever returned.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from .api import GymClass
from .recommend import Visit

LESSON = re.compile(r"sc://lesson/([0-9a-fA-F-]{36})")
PIN = "X-APPLE-STRUCTURED-LOCATION"


@dataclass(frozen=True)
class Booking:
    """One booked class in a calendar. `item` is Calendar Sync's own object."""

    lesson_id: str
    name: str
    start: datetime
    end: datetime | None
    location: str
    in_source: bool
    item: Any


@dataclass(frozen=True)
class Place:
    """A club address as it stands in the calendar, with Apple's map pin if there is one."""

    text: str
    pin: Any = None


class Do(StrEnum):
    """Kinds of calendar change."""

    MOVE = "move"
    PLACE = "place"
    REMOVE_DOUBLE = "remove_double"
    REMOVE_CANCELED = "remove_canceled"


@dataclass(frozen=True)
class Action:
    """One calendar change."""

    do: Do
    booking: Booking
    gym_class: GymClass | None = None


def read(item: Any, in_source: bool) -> tuple[Booking, Place | None] | None:
    """A booking, or None if this is not a plain SportCity item."""
    events = item.ical.walk("VEVENT")
    if len(events) != 1 or "RRULE" in events[0]:
        return None
    event = events[0]
    match = next((m for k in ("DESCRIPTION", "URL") if (m := LESSON.search(str(event.get(k, ""))))), None)
    if not match:
        return None
    start = event.decoded("DTSTART")
    if not isinstance(start, datetime) or start.tzinfo is None:
        return None
    end = event.decoded("DTEND") if "DTEND" in event else None
    location = str(event.get("LOCATION", "")).strip()
    booking = Booking(
        match[1].lower(), str(event.get("SUMMARY", "")), start, end, location, in_source, item
    )
    known = Place(location, event.get(PIN)) if "sportcity" in location.casefold() else None
    return booking, known


def visits(items: list[Any]) -> list[Visit]:
    """Every class in a calendar, also the past ones, to learn what you like."""
    found = [r[0] for i in items if (r := read(i, False))]
    return [Visit(b.lesson_id, b.name, b.start, b.location) for b in found]


def split(
    source: list[Any], target: list[Any], now: datetime
) -> tuple[list[Booking], list[Place]]:
    """The upcoming bookings of both calendars, and the club addresses used so far."""
    kept = [r for i in target if (r := read(i, False))]
    new = [r for i in source if (r := read(i, True))]
    kept.sort(key=lambda r: r[0].start)
    places = [place for _, place in kept if place]
    return [b for b, _ in kept + new if b.start > now], places


def place_for(venue_name: str, places: list[Place]) -> Place:
    """The address used last for this club, or just its name if it was never used.

    SportCity calls a club "Rotterdam Conradstraat"; the address then holds "Conradstraat".
    """
    word = venue_name.split()[-1].casefold() if venue_name.split() else ""
    found = [p for p in places if len(word) > 3 and re.search(rf"\b{re.escape(word)}\b", p.text.casefold())]
    with_pin = [p for p in found if p.pin is not None]
    return (with_pin or found or [Place(f"SportCity {venue_name}")])[-1]


def with_place(ical: Any, place: Place, uid: str | None = None) -> str:
    """The same item with a location, and with another uid if one is given."""
    cal = deepcopy(ical)
    event = cal.walk("VEVENT")[0]
    for key in ("LOCATION", PIN):
        event.pop(key, None)
    event.add("LOCATION", place.text)
    if place.pin is not None:
        event[PIN] = place.pin
    if uid:
        event.pop("UID", None)
        event.add("UID", uid)
    else:
        event["SEQUENCE"] = int(event.get("SEQUENCE", 0)) + 1
    cal.pop("METHOD", None)
    return cal.to_ical().decode()


def plan(bookings: list[Booking], classes: dict[str, GymClass]) -> list[Action]:
    """List the changes. A booking whose class was not found is left alone."""
    actions: list[Action] = []
    kept: set[str] = set()
    for booking in sorted(bookings, key=lambda b: b.in_source):  # target calendar first
        found = classes.get(booking.lesson_id)
        if found and found.canceled:
            actions.append(Action(Do.REMOVE_CANCELED, booking, found))
        elif booking.lesson_id in kept:
            if booking.in_source:
                actions.append(Action(Do.REMOVE_DOUBLE, booking, found))
        elif booking.in_source:
            if found:
                kept.add(booking.lesson_id)
                actions.append(Action(Do.MOVE, booking, found))
        else:
            kept.add(booking.lesson_id)
            if found and not booking.location:
                actions.append(Action(Do.PLACE, booking, found))
    return actions
