"""Reads SportCity's public class schedule. No member login is involved.

This is the unofficial server behind the SportCity app, so it can change at any time.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp

BASE = "https://electrolyte.sportcity.nl/v1"
TZ = ZoneInfo("Europe/Amsterdam")
FIRST_APP_VERSION = "6.34.0"
STATUS_CANCELED = "CANCELED"
STATUS_AVAILABLE = "AVAILABLE"


class SportCityError(Exception):
    """The schedule could not be read."""


@dataclass(frozen=True)
class GymClass:
    """One class in the schedule."""

    id: str
    name: str
    start: datetime
    end: datetime
    venue_id: str
    venue_name: str
    status: str
    spots: int | None
    capacity: int | None
    instructor: str | None
    room: str | None
    kind: str

    @property
    def canceled(self) -> bool:
        return self.status == STATUS_CANCELED

    @property
    def in_club(self) -> bool:
        """Whether you attend it in the club together: not online and not one on one."""
        return not self.kind.startswith("virtual") and (self.capacity or 0) != 1

    @property
    def open(self) -> bool:
        """Whether there is a free spot. Canceled classes still list free spots."""
        return self.status == STATUS_AVAILABLE and (self.spots or 0) > 0


def parse_class(raw: dict[str, Any]) -> GymClass:
    """Turn one schedule entry into a GymClass."""
    start = datetime.fromisoformat(raw["startTime"])
    if start.tzinfo is None:
        start = start.replace(tzinfo=TZ)
    return GymClass(
        id=raw["id"].lower(),
        name=raw["activity"]["name"],
        start=start,
        end=start + timedelta(seconds=raw.get("durationSeconds") or 3600),
        venue_id=raw["venueId"],
        venue_name=raw.get("venueName") or "",
        status=raw.get("status") or "",
        spots=raw.get("spotsAvailable"),
        capacity=raw.get("capacity"),
        instructor=raw.get("instructor") or None,
        room=raw.get("roomname") or None,
        kind=raw.get("classType") or "",
    )


class SportCityApi:
    """Small client for the public schedule."""

    def __init__(self, session: aiohttp.ClientSession, device_id: str, base: str = BASE) -> None:
        self._session = session
        self._device_id = device_id
        self._base = base
        self._token: str | None = None
        self._app_version = FIRST_APP_VERSION

    async def _send(self, method: str, path: str, params: dict[str, str] | None) -> tuple[int, Any]:
        headers = {
            "Accept": "application/json",
            "App-Version": self._app_version,
            "Api-Version": "100.a",
            "Device-Id": self._device_id,
            "User-Agent": "okhttp/4.12.0",
        }
        if self._token and path != "/session":
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            async with self._session.request(
                method,
                self._base + path,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=20),
            ) as resp:
                try:
                    body = await resp.json(content_type=None)
                except ValueError:
                    body = None
                return resp.status, body
        except (aiohttp.ClientError, TimeoutError) as err:
            raise SportCityError(f"SportCity is not reachable: {type(err).__name__}") from err

    async def _request(self, method: str, path: str, params: dict[str, str] | None = None) -> Any:
        status, body = await self._send(method, path, params)
        if status == 426 and self._raise_version(body):
            status, body = await self._send(method, path, params)
        if status == 401 and path != "/session":
            await self._login()
            status, body = await self._send(method, path, params)
        if status >= 400 or body is None:
            raise SportCityError(f"SportCity answered {path} with status {status}")
        return body

    def _raise_version(self, body: Any) -> bool:
        """Adopt the minimum app version that the server asks for."""
        wanted = body.get("valid_app_versions") if isinstance(body, dict) else None
        match = re.search(r"\d+\.\d+\.\d+", wanted or "")
        if not match:
            return False

        def key(version: str) -> tuple[int, ...]:
            return tuple(int(part) for part in version.split("."))

        if key(match[0]) <= key(self._app_version):
            return False
        self._app_version = match[0]
        return True

    async def _login(self) -> None:
        """Start an anonymous session."""
        self._token = None
        body = await self._request("POST", "/session")
        fields = {k.lower().replace("_", ""): v for k, v in body.items()} if isinstance(body, dict) else {}
        self._token = fields.get("sessionid")
        if not self._token:
            raise SportCityError("SportCity gave no session")

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        if not self._token:
            await self._login()
        return await self._request("GET", path, params)

    async def venues(self) -> dict[str, str]:
        """All clubs, as id -> name."""
        body = await self._get("/venues")
        if not isinstance(body, list):
            raise SportCityError("Unexpected list of clubs")
        return {v["id"]: v["name"] for v in body}

    async def classes(self, venue_id: str, day: date) -> list[GymClass]:
        """All classes at one club on one day."""
        midnight = datetime(day.year, day.month, day.day, tzinfo=TZ)
        body = await self._get(
            "/scheduled_classes",
            {
                "venues": venue_id,
                "exclude_fully_booked": "false",
                "date": midnight.isoformat(timespec="milliseconds"),
                "category": "all",
            },
        )
        try:
            return [parse_class(raw) for raw in body["scheduled_classes"]]
        except (KeyError, TypeError, ValueError) as err:
            raise SportCityError("Unexpected class data") from err
