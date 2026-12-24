"""Checks the bookings and watched classes, and keeps the calendar right."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from uuid import uuid4

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import TZ, GymClass, SportCityApi, SportCityError
from .bookings import Action, Booking, Do, Place, place_for, plan, split, visits, with_place
from .const import (
    BOOKING_ADDED,
    CALENDAR_SYNC,
    CLASS_CANCELED,
    CLASS_MISSING,
    CONF_BUSY,
    CONF_MARGIN,
    CONF_SOURCE,
    CONF_TARGET,
    CONF_VENUES,
    DEFAULT_MARGIN,
    DOMAIN,
    EVENT,
    HORIZON,
    MISSES_BEFORE_WARNING,
    RECOMMEND_DAYS,
    SCAN_INTERVAL,
    SPOT_OPENED,
)
from .recommend import Pick, recommend

_LOGGER = logging.getLogger(__name__)
CACHE_FOR = timedelta(minutes=2)
# Recommendations read many clubs and days, so ask less often, and least for later days.
SOON = 3
SOON_CACHE_FOR = timedelta(minutes=10)
LATER_CACHE_FOR = timedelta(minutes=30)
DAYS = ("maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag")
MONTHS = (
    "januari", "februari", "maart", "april", "mei", "juni", "juli",
    "augustus", "september", "oktober", "november", "december",
)  # fmt: skip


@dataclass
class Shown:
    """One upcoming booking for the widget."""

    booking: Booking
    gym_class: GymClass | None


@dataclass
class State:
    """What the entities show."""

    bookings: list[Shown] = field(default_factory=list)
    schedule_ok: bool = True


def day_text(start: datetime, today: date) -> str:
    """'vandaag', 'morgen' or 'dinsdag 29 december'."""
    day = start.astimezone(TZ).date()
    if day == today:
        return "vandaag"
    if day == today + timedelta(days=1):
        return "morgen"
    return f"{DAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


class SportCityCoordinator(DataUpdateCoordinator[State]):
    """Runs every few minutes, and right after a calendar changed."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self._store: Store[dict[str, Any]] = Store(hass, 1, DOMAIN)
        # lessons: class id -> {venue, start, misses, told}; watched: class id -> details.
        self._saved: dict[str, Any] = {}
        self._cache: dict[tuple[str, date], tuple[datetime, list[GymClass]]] = {}
        self._api: SportCityApi | None = None
        self.venues: dict[str, str] = {}

    async def _async_setup(self) -> None:
        self._saved = await self._store.async_load() or {}
        self._saved.setdefault("device_id", uuid4().hex)
        self._saved.setdefault("lessons", {})
        self._saved.setdefault("watched", {})
        self._api = SportCityApi(async_get_clientsession(self.hass), self._saved["device_id"])

    # --- the schedule ---------------------------------------------------------------

    async def async_classes(
        self, venue_id: str, day: date, max_age: timedelta = CACHE_FOR
    ) -> list[GymClass]:
        """The classes of one club on one day, from memory if read recently."""
        now = dt_util.utcnow()
        known = self._cache.get((venue_id, day))
        if known and now - known[0] < max_age:
            return known[1]
        assert self._api
        classes = await self._api.classes(venue_id, day)
        self._cache = {k: v for k, v in self._cache.items() if now - v[0] < LATER_CACHE_FOR}
        self._cache[(venue_id, day)] = (now, classes)
        return classes

    async def async_venues(self) -> dict[str, str]:
        """All clubs."""
        if not self.venues:
            assert self._api
            self.venues = await self._api.venues()
        return self.venues

    async def _busy(self, start: datetime, end: datetime) -> list[Any]:
        """The appointments that take up time, from the chosen calendars."""
        hub = self.hass.data.get(CALENDAR_SYNC)
        if hub is None:
            raise HomeAssistantError("Calendar Sync is not running")
        chosen = self.config_entry.data.get(CONF_BUSY)  # not set: all calendars
        found = []
        for calendar_id, name in hub.names.items():
            if chosen is None or name in chosen:
                found += await hub.async_occurrences(calendar_id, start, end)
        return [e for e in found if not e.all_day and not e.free]

    async def async_recommend(self) -> list[Pick]:
        """Classes of all chosen clubs in the coming days that fit the calendar."""
        now = dt_util.utcnow()
        today = now.astimezone(TZ).date()
        limit = asyncio.Semaphore(4)

        async def read(venue_id: str, ahead: int) -> list[GymClass]:
            max_age = SOON_CACHE_FOR if ahead < SOON else LATER_CACHE_FOR
            async with limit:
                return await self.async_classes(venue_id, today + timedelta(days=ahead), max_age)

        answers = await asyncio.gather(
            *(
                read(venue_id, ahead)
                for ahead in range(RECOMMEND_DAYS)
                for venue_id in self.config_entry.data[CONF_VENUES]
            ),
            return_exceptions=True,
        )
        classes: list[GymClass] = []
        errors = [a for a in answers if isinstance(a, BaseException)]
        if len(errors) == len(answers) or any(not isinstance(e, SportCityError) for e in errors):
            raise errors[0]
        for answer in answers:
            if not isinstance(answer, BaseException):
                classes += answer
        margin = timedelta(minutes=self.config_entry.data.get(CONF_MARGIN, DEFAULT_MARGIN))
        busy = await self._busy(now, now + timedelta(days=RECOMMEND_DAYS + 1))
        hub = self.hass.data[CALENDAR_SYNC]
        ids = [hub.id_of(self.config_entry.data[c]) for c in (CONF_SOURCE, CONF_TARGET)]
        history = [v for i in ids if i for v in visits(hub.items(i))]
        return recommend(classes, history, [(e.start, e.end) for e in busy], margin, now)

    async def async_clashes(self, classes: list[GymClass]) -> dict[str, str]:
        """Per class id the appointment at the same time, from the chosen calendars.

        All-day events, events marked as free and the class's own booking don't count.
        """
        if not classes:
            return {}
        busy = await self._busy(min(c.start for c in classes), max(c.end for c in classes))
        return {
            c.id: found.summary
            for c in classes
            if (
                found := next(
                    (
                        e
                        for e in busy
                        if e.start < c.end
                        and e.end > c.start
                        and f"sc://lesson/{c.id}" not in f"{e.description} {e.url}".lower()
                    ),
                    None,
                )
            )
        }

    async def _find(self, booking: Booking, now: datetime) -> GymClass | None:
        """Look up a booked class, and note when a known one has disappeared."""
        saved = self._saved["lessons"].setdefault(
            booking.lesson_id, {"venue": None, "misses": 0, "told": None}
        )
        saved["start"] = booking.start.isoformat()
        if booking.start > now + HORIZON:
            return None  # possibly not published yet
        day = booking.start.astimezone(TZ).date()
        clubs = [saved["venue"]] if saved["venue"] else self.config_entry.data[CONF_VENUES]
        for venue_id in clubs:
            for found in await self.async_classes(venue_id, day):
                if found.id == booking.lesson_id:
                    saved.update(venue=venue_id, misses=0, missed_at=None)
                    if saved["told"] == CLASS_MISSING or not found.canceled:
                        saved["told"] = None
                    return found
        if saved["venue"] and await self.async_classes(saved["venue"], day):
            # The day has classes, but not this one. Count real checks, not quick repeats.
            last = saved.get("missed_at")
            if last is None or now - datetime.fromisoformat(last) >= SCAN_INTERVAL * 0.8:
                saved["misses"] += 1
                saved["missed_at"] = now.isoformat()
            if saved["misses"] >= MISSES_BEFORE_WARNING and saved["told"] is None:
                saved["told"] = CLASS_MISSING
                self._fire(CLASS_MISSING, booking=booking, venue=await self._name(saved["venue"]))
        return None

    async def _name(self, venue_id: str) -> str:
        try:
            return (await self.async_venues()).get(venue_id, "")
        except SportCityError:
            return ""

    # --- one round --------------------------------------------------------------------

    async def _async_update_data(self) -> State:
        hub = self.hass.data.get(CALENDAR_SYNC)
        if hub is None:
            raise UpdateFailed("Calendar Sync is not running")
        now = dt_util.utcnow()
        source, target = (hub.id_of(self.config_entry.data[c]) for c in (CONF_SOURCE, CONF_TARGET))
        if source is None or target is None:
            raise UpdateFailed("One of the chosen calendars no longer exists")
        bookings, places = split(hub.items(source), hub.items(target), now)

        classes: dict[str, GymClass] = {}
        schedule_ok = True
        try:
            for booking in bookings:
                if booking.lesson_id not in classes and (found := await self._find(booking, now)):
                    classes[booking.lesson_id] = found
            await self._check_watched(now)
        except SportCityError as err:
            schedule_ok = False
            _LOGGER.debug("Schedule not available: %s", err)

        gone: set[str] = set()
        # A calendar that could not be refreshed may be out of date, so leave it alone then.
        if hub.last_update_success:
            for action in plan(bookings, classes):
                try:
                    await self._act(hub, action, target, places)
                except HomeAssistantError as err:
                    _LOGGER.warning(
                        "Calendar change for %s failed, trying again later: %s",
                        action.booking.name,
                        err,
                    )
                else:
                    if action.do is Do.REMOVE_CANCELED:
                        gone.add(action.booking.lesson_id)

        self._forget_past(now)
        self._store.async_delay_save(lambda: self._saved, 5)
        shown: dict[str, Shown] = {}
        for booking in sorted(bookings, key=lambda b: (b.start, b.in_source)):
            if booking.lesson_id not in gone:
                shown.setdefault(
                    booking.lesson_id, Shown(booking, classes.get(booking.lesson_id))
                )
        return State(list(shown.values()), schedule_ok)

    async def _act(self, hub: Any, action: Action, target: str, places: list[Place]) -> None:
        """Do one calendar change."""
        booking, found = action.booking, action.gym_class
        if action.do is Do.REMOVE_DOUBLE:
            await hub.async_delete(booking.item)
            return
        assert found
        if action.do is Do.REMOVE_CANCELED:
            saved = self._saved["lessons"][booking.lesson_id]
            if saved["told"] != CLASS_CANCELED:  # tell it once, also if deleting fails
                saved["told"] = CLASS_CANCELED
                self._fire(CLASS_CANCELED, found)
            await hub.async_delete(booking.item)
            return
        place = place_for(found.venue_name, places)
        if action.do is Do.PLACE:
            await hub.async_replace(booking.item, with_place(booking.item.ical, place))
            return
        # Copy first, check the copy, and only then remove the original. The fixed uid makes
        # a second try after a failure update the same copy instead of adding another.
        data = with_place(booking.item.ical, place, uid=f"sportcity-{booking.lesson_id}")
        made = await hub.async_create(target, data)
        copy = made.ical.walk("VEVENT")[0]
        if copy.decoded("DTSTART") != booking.start or booking.lesson_id not in made.data.replace(
            "\r\n ", ""
        ).lower():
            raise HomeAssistantError("The copy is not right, so the original was kept")
        self._fire(BOOKING_ADDED, found)  # before deleting: a failure there is not a new booking
        await hub.async_delete(booking.item)

    def _forget_past(self, now: datetime) -> None:
        for name in ("lessons", "watched"):
            self._saved[name] = {
                k: v
                for k, v in self._saved[name].items()
                if datetime.fromisoformat(v["start"]) > now
            }

    # --- watching full classes ----------------------------------------------------------

    @property
    def watched(self) -> dict[str, Any]:
        """The classes that are being watched for a free spot."""
        return self._saved["watched"]

    async def async_watch(self, class_id: str, venue_id: str, day: date, on: bool) -> None:
        """Start or stop watching a class."""
        if on:
            found = next(
                (c for c in await self.async_classes(venue_id, day) if c.id == class_id), None
            )
            if not found or found.canceled or found.start <= dt_util.utcnow():
                raise HomeAssistantError("This class can't be watched")
            self.watched[class_id] = {
                "venue": venue_id,
                "start": found.start.isoformat(),
                "name": found.name,
                "venue_name": found.venue_name,
                "open": found.open,
            }
        else:
            self.watched.pop(class_id, None)
        self._store.async_delay_save(lambda: self._saved, 1)
        self.async_update_listeners()

    async def _check_watched(self, now: datetime) -> None:
        for class_id, saved in list(self.watched.items()):
            start = datetime.fromisoformat(saved["start"])
            if start <= now:
                continue
            day = start.astimezone(TZ).date()
            found = next(
                (c for c in await self.async_classes(saved["venue"], day) if c.id == class_id), None
            )
            if not found:
                continue
            if found.canceled:
                self.watched.pop(class_id, None)
                continue
            if found.open and not saved["open"]:
                self._fire(SPOT_OPENED, found)
            saved["open"] = found.open

    # --- automations ------------------------------------------------------------------------

    @callback
    def _fire(
        self,
        kind: str,
        found: GymClass | None = None,
        booking: Booking | None = None,
        venue: str = "",
    ) -> None:
        """Send an event that automations can start from."""
        if found:
            class_id, name, start = found.id, found.name, found.start
            venue = found.venue_name
        else:
            assert booking
            class_id, name, start = booking.lesson_id, booking.name, booking.start
        local = start.astimezone(TZ)
        self.hass.bus.async_fire(
            EVENT,
            {
                "type": kind,
                "class_id": class_id,
                "name": name,
                "start": local.isoformat(),
                "day": day_text(start, dt_util.now(TZ).date()),
                "time": local.strftime("%H:%M"),
                "venue": venue,
                "spots": found.spots if found else None,
                "link": f"sc://lesson/{class_id}",
            },
        )
