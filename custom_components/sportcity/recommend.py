"""Picks the classes that suit you. No network and no side effects."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from .api import TZ, GymClass

PER_DAY = 4
NEAR = 60  # minutes; a class this close to a usual time counts as a usual time


@dataclass(frozen=True)
class Visit:
    """A class you went to or booked."""

    lesson_id: str
    name: str
    start: datetime
    location: str


@dataclass(frozen=True)
class Pick:
    """A recommended class. The same class at the same time in more clubs is one pick."""

    classes: tuple[GymClass, ...]
    done: int  # how often you did this class before

    @property
    def start(self) -> datetime:
        return self.classes[0].start


def _key(name: str) -> str:
    return " ".join(name.casefold().split())


def _slot(moment: datetime) -> tuple[bool, int]:
    """Weekend or not, and the minute of the day."""
    local = moment.astimezone(TZ)
    return local.weekday() >= 5, local.hour * 60 + local.minute


def fits(found: GymClass, busy: Iterable[tuple[datetime, datetime]], margin: timedelta) -> bool:
    """Whether there is time for the class, with a margin on both sides."""
    return not any(s < found.end + margin and e > found.start - margin for s, e in busy)


def recommend(
    classes: Iterable[GymClass],
    visits: list[Visit],
    busy: list[tuple[datetime, datetime]],
    margin: timedelta,
    now: datetime,
) -> list[Pick]:
    """The best few classes per day that are open and fit, in order of time.

    What you did before counts most, then the times at which you usually go. Without any
    history every class that fits is as good as another.
    """
    names = Counter(_key(v.name) for v in visits)
    slots = [_slot(v.start) for v in visits]
    booked = {v.lesson_id for v in visits}
    most = max(names.values(), default=1)

    def score(found: GymClass) -> float:
        weekend, minute = _slot(found.start)
        usual = sum(w == weekend and abs(m - minute) <= NEAR for w, m in slots)
        return 2 * names[_key(found.name)] / most + usual / max(len(slots), 1)

    together: dict[tuple[datetime, str], list[GymClass]] = {}
    for found in classes:
        if (
            found.open
            and found.in_club
            and "introduc" not in _key(found.name)  # a one-time session, not a class
            and found.id not in booked
            and found.start > now + margin
            and fits(found, busy, margin)
            and (not visits or score(found) > 0)
        ):
            together.setdefault((found.start, _key(found.name)), []).append(found)

    def visited(found: GymClass) -> int:
        words = found.venue_name.casefold().split()
        return sum(bool(words) and words[-1] in v.location.casefold() for v in visits)

    days: dict[object, list[Pick]] = {}
    for (start, name), same in together.items():
        same.sort(key=visited, reverse=True)
        days.setdefault(start.astimezone(TZ).date(), []).append(Pick(tuple(same), names[name]))
    out = []
    for picks in days.values():
        picks.sort(key=lambda p: (-score(p.classes[0]), p.start))
        out += picks[:PER_DAY]
    return sorted(out, key=lambda p: p.start)
